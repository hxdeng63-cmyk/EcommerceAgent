"""Dual-entry outer adapters (`SyncUnifiedV2Adapter`, `AsyncUnifiedV2Adapter`) & WAL storage.

Improvements over R4:
1. Principal-aware via `AuthProvider` (`dev_demo_header` loopback default + `hmac_token` ready).
2. `AsyncSubmissionStore` uses SQLite WAL mode + `(owner_subject_id, owner_role)` dual
   ownership enforcement (prevents cross-user AND cross-role leakage on `/api/v2/result/{id}`).
3. Eliminates R4's worker-thread `asyncio.run` and 10s hardcoded timeout; delegates cleanly
   through `V1DelegateBackend` (or offline runtime in unit tests).
4. Wraps outer `enforce_output_boundary` / `enforce_real_output_boundary` in `try/except
   PermissionError` -> structured `denied` (fixes R4's uncaught HTTP 500 bug!).
5. Shares an authenticated scope (subject, role, authentication mode and categories)
   between sync & async channels in real mode.
6. Optional `v2_audit.jsonl` append-only audit log (metadata only, zero secrets/restricted text).
"""

from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import threading
import time
import uuid
from collections.abc import Callable, Mapping
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any

import anyio

from services.answer_v2.auth import AuthProvider, Principal, build_auth_provider
from services.answer_v2.engine import AnswerV2Engine
from services.answer_v2.execution import Cancellation, RequestAborted, call_if_active, guard_commit
from services.answer_v2.models import VALID_SCENARIOS, make_denied_response, make_error_response
from services.answer_v2.permissions import enforce_output_boundary, enforce_real_output_boundary
from services.answer_v2.session_store import SyncRequest

_NS_V2 = uuid.UUID("9e107d9d-372b-5682-a381-01c2a9b54e20")
_LIVE_ADAPTERS_LOCK = threading.Lock()
_LIVE_ADAPTERS: dict[str, set[str]] = {}


def _db_registry_key(db_path: Path) -> str:
    return os.path.normcase(os.path.abspath(str(db_path)))


def _now_utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())


def _scoped_unified_thread_id(subject_id: str, role: str, thread_id: str, *, scenario: str = "real") -> str:
    """Deterministic UUIDv5 satisfying unified_ui_router.THREAD_RE with subject+role isolation."""
    if scenario == "real":
        return str(uuid.uuid5(_NS_V2, f"{subject_id}|{role}|{thread_id}"))
    return str(uuid.uuid5(_NS_V2, f"{subject_id}|{role}|{scenario}|{thread_id}"))


def _owner_scope(principal: Principal) -> str:
    return json.dumps([principal.auth_mode, sorted(principal.allowed_categories)], separators=(",", ":"))


def _principal_thread(principal: Principal, thread_id: str, scenario: str) -> str:
    key = json.dumps([_owner_scope(principal), scenario, thread_id.strip()])
    return _scoped_unified_thread_id(principal.subject_id, principal.role, key)


class V2AuditLog:
    """Thread-safe audit log (in-memory + optional append-only JSONL file)."""

    def __init__(self, jsonl_path: str | Path | None = None) -> None:
        self._lock = threading.Lock()
        self._entries: list[dict[str, Any]] = []
        self._request_audit_failed = threading.Event()
        self._jsonl_path = Path(jsonl_path) if jsonl_path is not None else None
        if self._jsonl_path is not None:
            self._jsonl_path.parent.mkdir(parents=True, exist_ok=True)

    def append(
        self,
        rec: dict[str, Any],
        *,
        should_abort: Callable[[], bool] | None = None,
        deadline: float | None = None,
    ) -> bool:
        written = self._write(rec, should_abort, deadline)
        if not written and deadline is None:
            self._request_audit_failed.set()
        return written

    def _write(self, rec: dict[str, Any], should_abort: Callable[[], bool] | None, deadline: float | None) -> bool:
        entry = {"ts_utc": _now_utc(), **rec}
        # A cancelled worker must leave a contended audit lock even when its
        # requester has already disconnected. Shutdown uses its own deadline.
        while True:
            timeout = 0.05 if deadline is None else max(0.0, deadline - time.monotonic())
            if self._lock.acquire(timeout=timeout):
                break
            if deadline is not None or (should_abort and should_abort()):
                return False
        try:
            if should_abort and should_abort():
                return False
            if self._jsonl_path is not None:
                try:
                    line = (json.dumps(entry, ensure_ascii=False) + "\n").encode("utf-8")
                    with self._jsonl_path.open("ab", buffering=0) as fh:
                        if isinstance(should_abort, Cancellation):
                            written = should_abort.invoke(fh.write, line)
                        else:
                            if should_abort and should_abort():
                                return False
                            written = fh.write(line)
                        if written != len(line):
                            return False
                except (OSError, RequestAborted):
                    return False
            elif isinstance(should_abort, Cancellation):
                try:
                    should_abort.invoke(self._entries.append, entry)
                    return True
                except RequestAborted:
                    return False
            self._entries.append(entry)
            return True
        finally:
            self._lock.release()

    def finish_shutdown(self, stats: dict[str, Any], deadline: float) -> None:
        stats["request_audit_failed"] = self._request_audit_failed.is_set()
        if stats["request_audit_failed"]:
            stats["clean_drain"] = False
        stats["shutdown_audit_written"] = True
        if not self.append({"event": "v2_shutdown", **stats}, deadline=deadline):
            stats.update(clean_drain=False, shutdown_audit_written=False)

    def snapshot(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._entries)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()


def _enforce_boundary_safe(
    *,
    runtime_mode: str,
    principal: Principal | None,
    payload: dict[str, Any],
) -> tuple[int | None, dict[str, Any]]:
    """Run full-payload boundary verification safely; convert PermissionError to structured denied!"""
    try:
        if runtime_mode == "real":
            return None, enforce_real_output_boundary(principal, payload)
        return None, enforce_output_boundary(principal.role if principal else None, payload)
    except PermissionError:
        denied = make_denied_response(
            "权限边界校验拦截：输出内容超出当前角色授权数据范围，已阻断返回。",
            scope=f"角色={principal.role if principal else '未认证'} | 外层输出边界拦截",
            advice=["请缩小查询范围至当前角色授权口径。"],
        )
        return (200 if principal is not None else 403), denied


class _RequestWaiters:
    """Release ASGI waiters on their owning loops. Workers drain independently."""

    def __init__(self, closing: threading.Event) -> None:
        self.closing = closing
        self.stop = Cancellation(closing.is_set)
        self._requests: dict[Cancellation, threading.Event] = {}
        self._workers: set[Cancellation] = set()
        self._auxiliary: set[threading.Event] = set()
        self._scopes: dict[anyio.CancelScope, asyncio.AbstractEventLoop] = {}

    async def run(self, work: Callable[[], Any], cancel: Cancellation | None = None) -> Any:
        # A submitter only owns create/dispatch. Permitted workers use the
        # adapter stop signal independently of client disconnects.
        def tracked():
            done = threading.Event()
            if cancel is None:
                self._auxiliary.add(done)
            else:
                self._requests[cancel] = done
            try:
                if not self.closing.is_set():
                    return work()
            finally:
                done.set()
                if cancel is None:
                    self._auxiliary.discard(done)
                else:
                    self._requests.pop(cancel)

        with anyio.CancelScope() as scope:
            # Publish before checking closure. Either the close snapshot sees
            # this scope, or this check rejects work without starting a thread.
            self._scopes[scope] = asyncio.get_running_loop()
            try:
                if self.closing.is_set():
                    return None
                return await anyio.to_thread.run_sync(tracked, abandon_on_cancel=True)
            finally:
                self._scopes.pop(scope, None)
        return None

    def drain(self, deadline: float) -> tuple[int, int]:
        # Include workers stalled on their way into or out of the adapter's
        # registration tables. Do not count a released ASGI waiter as a drain.
        for done in (*self._requests.copy().values(), *self._auxiliary.copy()):
            done.wait(timeout=max(0.0, deadline - time.monotonic()))
        return len(self._requests), len(self._auxiliary)

    def track_worker(self, request: Cancellation) -> None:
        self._workers.add(request)

    def forget_worker(self, request: Cancellation) -> None:
        self._workers.discard(request)

    def close(self) -> None:
        self.closing.set()
        self.stop.cancel()
        for request in (*self._requests.copy(), *self._workers.copy()):
            request.cancel()
        entries = self._scopes.copy().items()
        for scope, loop in entries:
            try:
                loop.call_soon_threadsafe(scope.cancel)
            except RuntimeError:  # A concurrent client disconnect already closed the loop.
                pass


class _AuditedAdapter:
    _waiters: _RequestWaiters
    audit_log: V2AuditLog

    async def audit_denial(self, rec: dict[str, Any]) -> None:
        await self._waiters.run(lambda: self.audit_log.append(rec, should_abort=self._waiters.stop))


class SyncUnifiedV2Adapter(_AuditedAdapter):
    """Outer synchronous adapter: POST /api/v2/ask -> mapped to /api/unified/ask."""

    MAPPED_ENDPOINT = "/api/unified/ask"

    def __init__(
        self,
        engine: AnswerV2Engine,
        audit_log: V2AuditLog,
        *,
        auth_provider: AuthProvider | None = None,
        offline_v1_runtime: Any = None,
        closing: threading.Event | None = None,
    ) -> None:
        self.engine = engine
        self.audit_log = audit_log
        self.auth_provider = auth_provider or build_auth_provider(runtime_mode=engine.runtime_mode)
        self._offline_v1_runtime = offline_v1_runtime
        self._closing = closing if closing is not None else threading.Event()
        self._waiters = _RequestWaiters(self._closing)
        self._inflight_lock = threading.Lock()
        self._inflight: dict[str, tuple[threading.Event, threading.Event, str]] = {}

    def begin_shutdown(self) -> None:
        self._waiters.close()

    def wait_shutdown(self, *, deadline: float) -> dict[str, Any]:
        """Closing itself cancels all requests, including workers about to register."""
        self.begin_shutdown()
        if not self._inflight_lock.acquire(timeout=max(0.0, deadline - time.monotonic())):
            return {"sync_drained": 0, "sync_still_running": 1, "sync_clean_drain": False}
        try:
            entries = list(self._inflight.values())
        finally:
            self._inflight_lock.release()
        for cancel_ev, _, _ in entries:
            cancel_ev.set()
        drained = 0
        still_running = 0
        for _cancel_ev, done_ev, _scoped_tid in entries:
            rem = max(0.0, deadline - time.monotonic())
            if done_ev.wait(timeout=rem):
                drained += 1
            else:
                still_running += 1
        requests, auxiliary = self._waiters.drain(deadline)
        still_running = max(requests, still_running) + auxiliary
        return {
            "sync_drained": drained,
            "sync_still_running": still_running,
            "sync_clean_drain": still_running == 0,
        }

    def shutdown(self, *, wait_timeout_s: float = 10.0, emit_audit: bool = True) -> dict[str, Any]:
        deadline = time.monotonic() + max(0.0, float(wait_timeout_s))
        self.begin_shutdown()
        # A standalone sync adapter does not have the bundle's backend drain.
        cancel = getattr(self.engine.v1_backend, "cancel_inflight", None)
        if not callable(cancel):
            return self.wait_shutdown(deadline=deadline)

        def cancel_sync() -> None:
            with self._inflight_lock:
                entries = list(self._inflight.values())
            for _, _, tid in entries:
                if tid:
                    try:
                        cancel(tid)
                    except Exception:  # noqa: BLE001
                        pass

        thread = threading.Thread(target=cancel_sync, name="v2-sync-cancel", daemon=True)
        thread.start()
        stats = self.wait_shutdown(deadline=deadline)
        thread.join(timeout=max(0.0, deadline - time.monotonic()))
        if thread.is_alive():
            stats["sync_still_running"] += 1
            stats["sync_clean_drain"] = False
        return stats

    def _authenticate(
        self,
        *,
        headers: Mapping[str, str] | None,
        role_header: str | None,
        client_host: str | None,
    ) -> tuple[Principal | None, str | None]:
        hdrs: dict[str, str] = dict(headers or {})
        if role_header is not None and not any(k.lower() == "x-demo-role" for k in hdrs):
            hdrs["X-Demo-Role"] = str(role_header)
        res = self.auth_provider.authenticate(hdrs, client_host=client_host)
        return (res.principal, None) if (res.ok and res.principal is not None) else (None, res.error)

    async def handle_ask(
        self,
        *,
        role_header: str | None = None,
        headers: Mapping[str, str] | None = None,
        client_host: str | None = "127.0.0.1",
        payload: dict[str, Any],
    ) -> tuple[int, dict[str, Any]]:
        principal, auth_err = self._authenticate(headers=headers, role_header=role_header, client_host=client_host)
        if principal is None:
            resp = make_denied_response(
                auth_err or "身份校验失败",
                scope="角色=未认证 | 同步入口身份预检拦截（0 下游调用）",
                advice=["请提供合法身份凭据（X-Demo-Role 或 Bearer Token）后重试。"],
            )
            await self.audit_denial(
                {
                    "entry_channel": "sync",
                    "v2_endpoint": "/api/v2/ask",
                    "mapped_unified_endpoint": self.MAPPED_ENDPOINT,
                    "http_status": 403,
                    "terminal_status": "denied",
                    "permission_checked_first": True,
                },
            )
            return 403, resp

        if self._closing.is_set():
            return 503, make_error_response("服务正在关闭，暂不接受新的同步请求。")

        query = payload.get("query")
        thread_id = payload.get("thread_id")
        scenario = payload.get("scenario")
        if self.engine.runtime_mode == "real" and not scenario:
            scenario = "real"

        scoped_tid = (
            _principal_thread(principal, thread_id, str(scenario or "real"))
            if isinstance(thread_id, str) and thread_id.strip()
            else ""
        )

        def _offline_sync_delegate(role: str, scen: str, tid: str, q: str) -> dict[str, Any]:
            st = _scoped_unified_thread_id(principal.subject_id, role, tid, scenario=scen)
            if self._offline_v1_runtime is not None:
                v1_out = call_if_active(
                    self._offline_v1_runtime.ask, q, thread_id=st, capability="auto", mode="conversation"
                )
            else:
                from api import unified_router

                v1_out = anyio.from_thread.run(
                    unified_router.unified_ask,
                    {"query": q, "thread_id": st, "capability": "auto", "mode": "conversation"},
                )
            return {
                "mapped_unified_endpoint": self.MAPPED_ENDPOINT,
                "v1_ref": str(v1_out.get("turn_id") or v1_out.get("conversation_id") or "sync_turn"),
                "v1_route": str((v1_out.get("routed") or {}).get("primary_route") or v1_out.get("action") or "v1"),
                "v1_answer": str(v1_out.get("answer") or ""),
                "v1_conversation_id": v1_out.get("conversation_id"),
                "v1_thread_id": v1_out.get("thread_id"),
            }

        req_id = uuid.uuid4().hex
        cancel_event = threading.Event()
        done_event = threading.Event()

        abort = SyncRequest(lambda: self._closing.is_set() or cancel_event.is_set())
        receipt: tuple[int, dict[str, Any], dict[str, Any]] | None = None

        def _run_sync_task() -> tuple[int, dict[str, Any], dict[str, Any]]:
            nonlocal receipt
            registered = False
            try:
                with self._inflight_lock:
                    if abort():
                        return 503, make_error_response("同步请求已取消或服务正在关闭。"), {"aborted": True}
                    self._inflight[req_id] = (cancel_event, done_event, scoped_tid)
                    registered = True
                http_status, resp, meta = self.engine.execute(
                    principal=principal,
                    role_header=principal.role,
                    query=query,
                    thread_id=thread_id,
                    scenario=scenario,
                    v1_delegate=_offline_sync_delegate if self.engine.runtime_mode == "offline_synthetic" else None,
                    entry_label="sync:/api/v2/ask",
                    entry_channel="sync",
                    scoped_thread_id=scoped_tid,
                    should_abort=abort,
                )
                if abort():
                    return 503, make_error_response("同步请求已取消或服务正在关闭。"), {"aborted": True}
                # Outer boundary verification with safe PermissionError handling (no uncaught 500!)
                override_code, resp = _enforce_boundary_safe(
                    runtime_mode=self.engine.runtime_mode,
                    principal=principal,
                    payload=resp,
                )
                if override_code is not None:
                    http_status = override_code
                    meta["outer_boundary_blocked"] = True

                # Only publish a boundary-checked response. A session-bearing
                # result is committed by SQLite, before cleanup or audit can
                # stall the worker. No further provider work follows this point.
                receipt = http_status, resp, meta
                if abort.pending is not None and override_code is None:
                    if not self.engine.sessions.save(abort.pending, should_abort=abort):
                        return 503, make_error_response("同步请求已取消或服务正在关闭。"), {"aborted": True}
                else:
                    try:
                        abort.invoke(setattr, abort, "committed", True)
                    except RequestAborted:
                        return 503, make_error_response("同步请求已取消或服务正在关闭。"), {"aborted": True}

                self.audit_log.append(
                    {
                        "entry_channel": "sync",
                        "v2_endpoint": "/api/v2/ask",
                        "mapped_unified_endpoint": self.MAPPED_ENDPOINT,
                        "subject_id": principal.subject_id,
                        "role": principal.role,
                        "auth_mode": principal.auth_mode,
                        "scenario": scenario,
                        "thread_id": thread_id,
                        "http_status": http_status,
                        "terminal_status": resp.get("status"),
                        "latency_ms": int((time.monotonic() - t0) * 1000),
                        **meta,
                    },
                    should_abort=abort,
                )
                return receipt
            finally:
                done_event.set()
                if registered:
                    with self._inflight_lock:
                        self._inflight.pop(req_id, None)

        t0 = time.monotonic()
        try:
            result = await self._waiters.run(_run_sync_task, abort)
            # A shutdown can release this waiter after SQLite committed but
            # before even the first instruction of the publication callback.
            # Reconcile off-loop, independent of the saturated request pool.
            if abort.committed or (
                result is None
                and receipt is not None
                and abort.commit_id is not None
                and await anyio.to_thread.run_sync(
                    self.engine.sessions.has_committed, abort, limiter=anyio.CapacityLimiter(1)
                )
            ):
                result = receipt
            if result is None:
                return 503, make_error_response("同步请求已取消或服务正在关闭。")
            http_status, resp, _ = result
        except BaseException:
            abort.cancel()
            cancel_event.set()
            cancel_fn = getattr(self.engine.v1_backend, "cancel_inflight", None)
            if callable(cancel_fn) and scoped_tid:
                try:
                    cancel_fn(scoped_tid)
                except Exception:  # noqa: BLE001
                    pass
            raise

        return http_status, resp


class AsyncSubmissionStore:
    """Isolated SQLite WAL store for V2 async submissions with (owner_subject_id, owner_role) binding."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_db()

    def _connect(
        self,
        *,
        busy_timeout_ms: int = 5000,
        init_wal: bool = False,
        cached_statements: int = 128,
    ) -> sqlite3.Connection:
        eff_ms = max(0, int(busy_timeout_ms))
        conn = sqlite3.connect(
            str(self.db_path),
            timeout=eff_ms / 1000.0,
            isolation_level=None,
            check_same_thread=False,
            cached_statements=int(cached_statements),
        )
        conn.row_factory = sqlite3.Row
        conn.execute(f"PRAGMA busy_timeout={eff_ms}")
        if init_wal:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
        return conn

    @staticmethod
    def _install_abort_authorizer(conn: sqlite3.Connection, should_abort: Callable[[], bool]) -> None:
        def _authorizer(
            action: int,
            arg1: str | None,
            arg2: str | None,
            dbname: str | None,
            source: str | None,
        ) -> int:
            if should_abort():
                if action in (sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE):
                    return sqlite3.SQLITE_DENY
                if action == sqlite3.SQLITE_TRANSACTION and str(arg1 or "").upper() != "ROLLBACK":
                    return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        conn.set_authorizer(_authorizer)

    def _init_db(self) -> None:
        with self._lock:
            conn = self._connect(init_wal=True)
            try:
                conn.execute(
                    """CREATE TABLE IF NOT EXISTS v2_async_submissions (
                        submission_id TEXT PRIMARY KEY,
                        owner_subject_id TEXT NOT NULL,
                        owner_role TEXT NOT NULL,
                        owner_scope TEXT,
                        owner_instance_id TEXT,
                        thread_id TEXT NOT NULL,
                        scenario TEXT NOT NULL,
                        query TEXT NOT NULL,
                        state TEXT NOT NULL,
                        http_status INTEGER,
                        result_json TEXT,
                        mapped_unified_endpoint TEXT NOT NULL,
                        unified_submission_ref TEXT,
                        created_at_utc TEXT NOT NULL,
                        updated_at_utc TEXT NOT NULL
                    )"""
                )
                # Legacy submissions lack a trustworthy authorization scope or owner instance.
                columns = {column[1] for column in conn.execute("PRAGMA table_info(v2_async_submissions)").fetchall()}
                if "owner_scope" not in columns:
                    conn.execute("ALTER TABLE v2_async_submissions ADD COLUMN owner_scope TEXT")
                if "owner_instance_id" not in columns:
                    conn.execute("ALTER TABLE v2_async_submissions ADD COLUMN owner_instance_id TEXT")
            finally:
                conn.close()

    def create(
        self,
        *,
        submission_id: str,
        owner_subject_id: str,
        owner_role: str,
        owner_scope: str,
        thread_id: str,
        scenario: str,
        query: str,
        mapped_unified_endpoint: str,
        owner_instance_id: str | None = None,
        should_abort: Callable[[], bool] | None = None,
        busy_timeout_ms: int = 5000,
    ) -> None:
        has_abort = callable(should_abort)
        if has_abort and should_abort():  # type: ignore[misc]
            raise RuntimeError("submission_aborted_before_insert")
        now = _now_utc()
        slice_ms = 50 if has_abort else max(10, int(busy_timeout_ms))
        deadline = time.monotonic() + max(0.05, int(busy_timeout_ms) / 1000.0)
        conn = self._connect(
            busy_timeout_ms=slice_ms,
            cached_statements=0 if has_abort else 128,
        )
        in_tx = False
        try:
            if has_abort:
                assert should_abort is not None
                self._install_abort_authorizer(conn, should_abort)
            while True:
                if has_abort and should_abort():  # type: ignore[misc]
                    raise RuntimeError("submission_aborted_before_insert")
                try:
                    conn.execute("BEGIN IMMEDIATE")
                    in_tx = True
                    break
                except sqlite3.OperationalError as exc:
                    if "locked" not in str(exc).lower() and "busy" not in str(exc).lower():
                        raise
                    if has_abort and should_abort():  # type: ignore[misc]
                        raise RuntimeError("submission_aborted_on_lock") from exc
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(0.015)
                except sqlite3.DatabaseError as exc:
                    if has_abort and ("not authorized" in str(exc).lower() or should_abort()):  # type: ignore[misc]
                        raise RuntimeError("submission_aborted_on_lock") from exc
                    raise
            if has_abort and should_abort():  # type: ignore[misc]
                conn.execute("ROLLBACK")
                in_tx = False
                raise RuntimeError("submission_aborted_on_lock")
            try:
                conn.execute(
                    """INSERT INTO v2_async_submissions(
                        submission_id, owner_subject_id, owner_role, owner_scope, owner_instance_id,
                        thread_id, scenario, query,
                        state, http_status, result_json, mapped_unified_endpoint,
                        unified_submission_ref, created_at_utc, updated_at_utc
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        submission_id,
                        owner_subject_id,
                        owner_role,
                        owner_scope,
                        owner_instance_id,
                        thread_id,
                        scenario,
                        query,
                        "pending",
                        None,
                        None,
                        mapped_unified_endpoint,
                        None,
                        now,
                        now,
                    ),
                )
                guard_commit(conn, should_abort)
                try:
                    conn.execute("COMMIT")
                finally:
                    conn.set_progress_handler(None, 0)
                in_tx = False
            except sqlite3.DatabaseError as exc:
                if has_abort and ("not authorized" in str(exc).lower() or should_abort()):  # type: ignore[misc]
                    if in_tx:
                        try:
                            conn.execute("ROLLBACK")
                        except sqlite3.Error:
                            pass
                        in_tx = False
                    raise RuntimeError("submission_aborted_on_commit") from exc
                raise
        finally:
            if in_tx:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
            conn.close()

    def complete(
        self,
        submission_id: str,
        *,
        http_status: int,
        result: dict[str, Any],
        unified_submission_ref: str | None = None,
        busy_timeout_ms: int = 5000,
        should_abort: Callable[[], bool] | None = None,
    ) -> bool:
        """Atomically transition a submission from pending -> done (never overwrites terminal rows)."""
        return self.complete_if_pending(
            submission_id,
            http_status=http_status,
            result=result,
            unified_submission_ref=unified_submission_ref,
            busy_timeout_ms=busy_timeout_ms,
            should_abort=should_abort,
        )

    def complete_if_pending(
        self,
        submission_id: str,
        *,
        http_status: int,
        result: dict[str, Any],
        unified_submission_ref: str | None = None,
        busy_timeout_ms: int = 5000,
        should_abort: Callable[[], bool] | None = None,
    ) -> bool:
        has_abort = callable(should_abort)
        if has_abort and should_abort():  # type: ignore[misc]
            return False
        now = _now_utc()
        slice_ms = min(50, max(10, int(busy_timeout_ms))) if has_abort else max(10, int(busy_timeout_ms))
        deadline = time.monotonic() + max(0.05, int(busy_timeout_ms) / 1000.0)
        conn = self._connect(
            busy_timeout_ms=slice_ms,
            cached_statements=0 if has_abort else 128,
        )
        in_tx = False
        try:
            if has_abort:
                assert should_abort is not None
                self._install_abort_authorizer(conn, should_abort)
            while True:
                if has_abort and should_abort():  # type: ignore[misc]
                    return False
                try:
                    conn.execute("BEGIN IMMEDIATE")
                    in_tx = True
                    break
                except sqlite3.OperationalError as exc:
                    if "locked" not in str(exc).lower() and "busy" not in str(exc).lower():
                        raise
                    if has_abort and should_abort():  # type: ignore[misc]
                        return False
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(0.015)
                except sqlite3.DatabaseError as exc:
                    if has_abort and ("not authorized" in str(exc).lower() or should_abort()):  # type: ignore[misc]
                        return False
                    raise
            if has_abort and should_abort():  # type: ignore[misc]
                conn.execute("ROLLBACK")
                in_tx = False
                return False
            try:
                cur = conn.execute(
                    """UPDATE v2_async_submissions
                       SET state='done', http_status=?, result_json=?,
                           unified_submission_ref=?, updated_at_utc=?
                       WHERE submission_id=? AND state='pending'""",
                    (
                        int(http_status),
                        json.dumps(result, ensure_ascii=False),
                        unified_submission_ref,
                        now,
                        submission_id,
                    ),
                )
                guard_commit(conn, should_abort)
                try:
                    conn.execute("COMMIT")
                finally:
                    conn.set_progress_handler(None, 0)
                in_tx = False
                return cur.rowcount > 0
            except sqlite3.DatabaseError as exc:
                if has_abort and ("not authorized" in str(exc).lower() or should_abort()):  # type: ignore[misc]
                    if in_tx:
                        try:
                            conn.execute("ROLLBACK")
                        except sqlite3.Error:
                            pass
                        in_tx = False
                    return False
                raise
        finally:
            if in_tx:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
            conn.close()

    def fail_all_pending(
        self,
        *,
        http_status: int,
        result: dict[str, Any],
        owner_instance_id: str | None = None,
        exclude_instance_ids: set[str] | None = None,
        get_exclude_instance_ids: Callable[[], set[str]] | None = None,
        busy_timeout_ms: int = 5000,
    ) -> int:
        """Atomically terminate matching pending rows (reads live instance set AFTER BEGIN IMMEDIATE)."""
        now = _now_utc()
        payload_json = json.dumps(result, ensure_ascii=False)
        conn = self._connect(busy_timeout_ms=busy_timeout_ms)
        in_tx = False
        try:
            conn.execute("BEGIN IMMEDIATE")
            in_tx = True
            if owner_instance_id is not None:
                cur = conn.execute(
                    """UPDATE v2_async_submissions
                       SET state='done', http_status=?, result_json=?, updated_at_utc=?
                       WHERE state='pending' AND (owner_instance_id=? OR owner_instance_id IS NULL)""",
                    (int(http_status), payload_json, now, owner_instance_id),
                )
            else:
                eff_excludes = set(exclude_instance_ids or ())
                if callable(get_exclude_instance_ids):
                    eff_excludes.update(get_exclude_instance_ids())
                if eff_excludes:
                    placeholders = ",".join("?" for _ in eff_excludes)
                    cur = conn.execute(
                        f"""UPDATE v2_async_submissions
                            SET state='done', http_status=?, result_json=?, updated_at_utc=?
                            WHERE state='pending'
                              AND (owner_instance_id IS NULL OR owner_instance_id NOT IN ({placeholders}))""",
                        (int(http_status), payload_json, now, *sorted(eff_excludes)),
                    )
                else:
                    cur = conn.execute(
                        """UPDATE v2_async_submissions
                           SET state='done', http_status=?, result_json=?, updated_at_utc=?
                           WHERE state='pending'""",
                        (int(http_status), payload_json, now),
                    )
            conn.execute("COMMIT")
            in_tx = False
            return int(cur.rowcount)
        finally:
            if in_tx:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
            conn.close()

    def is_pending(self, submission_id: str, *, busy_timeout_ms: int = 5000) -> bool:
        conn = self._connect(busy_timeout_ms=busy_timeout_ms)
        try:
            row = conn.execute(
                "SELECT state FROM v2_async_submissions WHERE submission_id=?",
                (submission_id,),
            ).fetchone()
            return bool(row is not None and row["state"] == "pending")
        finally:
            conn.close()

    def count_pending(
        self,
        *,
        owner_instance_id: str | None = None,
        busy_timeout_ms: int = 5000,
    ) -> int:
        conn = self._connect(busy_timeout_ms=busy_timeout_ms)
        try:
            if owner_instance_id is not None:
                row = conn.execute(
                    """SELECT COUNT(*) FROM v2_async_submissions
                       WHERE state='pending' AND (owner_instance_id=? OR owner_instance_id IS NULL)""",
                    (owner_instance_id,),
                ).fetchone()
            else:
                row = conn.execute("SELECT COUNT(*) FROM v2_async_submissions WHERE state='pending'").fetchone()
            return int(row[0]) if row is not None else 0
        finally:
            conn.close()

    def get(self, submission_id: str) -> dict[str, Any] | None:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT * FROM v2_async_submissions WHERE submission_id=?",
                (submission_id,),
            ).fetchone()
            return dict(row) if row is not None else None
        finally:
            conn.close()


class _SubmissionHandle:
    """Explicit lifecycle state machine for a single async submission.

    State transitions (protected by `self.lock`, NEVER held across I/O or `executor.submit`):
        creating   -> submitting | aborted
        submitting -> registered | aborted
        registered -> permitted  | aborted
        permitted  -> finished   | aborted
        aborted    -> finished

    Invariant:
        A worker thread MUST wait on `permit_event` before calling `engine.execute`,
        and may ONLY execute when registration succeeded (`state == "permitted"`).
    """

    __slots__ = (
        "submission_id",
        "scoped_tid",
        "lock",
        "state",
        "permit_event",
        "admission",
        "accepted",
        "cancel_event",
        "submit_done",
        "row_inserted",
        "future",
    )

    def __init__(self, submission_id: str, scoped_tid: str, closing: threading.Event) -> None:
        self.submission_id = submission_id
        self.scoped_tid = scoped_tid
        self.lock = threading.Lock()
        self.state = "creating"
        self.permit_event = threading.Event()
        self.cancel_event = threading.Event()
        self.accepted = False
        self.admission = Cancellation(lambda: self.is_aborted(closing))
        self.submit_done = threading.Event()
        self.row_inserted = threading.Event()
        self.future: Future[Any] | None = None

    def is_aborted(self, closing: threading.Event) -> bool:
        return closing.is_set() or self.cancel_event.is_set()

    def abort(self) -> bool:
        with self.lock:
            if self.state != "finished":
                self.state = "aborted"
                self.cancel_event.set()
                self.permit_event.set()
                return True
            return False

    def abort_if_unpermitted(self) -> bool:
        with self.lock:
            if self.state in ("creating", "submitting", "registered"):
                self.state = "aborted"
                self.cancel_event.set()
                self.permit_event.set()
                return True
            return False

    def begin_submit(self, closing: threading.Event) -> bool:
        with self.lock:
            if closing.is_set() or self.state != "creating":
                self.state = "aborted"
                self.cancel_event.set()
                self.permit_event.set()
                return False
            self.state = "submitting"
            return True

    def register(self, fut: Future[Any]) -> None:
        with self.lock:
            if self.state == "submitting":
                self.future = fut
                self.state = "registered"

    def grant_permit(self, fut: Future[Any], closing: threading.Event) -> bool:
        with self.lock:
            if closing.is_set() or self.state != "registered" or self.future is not fut:
                self.cancel_event.set()
                self.permit_event.set()
                return False
            # The receipt is irrevocable before the worker can wake. Closing
            # revokes unconsumed admission slots before releasing HTTP waiters.
            try:
                self.admission.invoke(setattr, self, "accepted", True)
            except RequestAborted:
                self.cancel_event.set()
                self.permit_event.set()
                return False
            self.state = "permitted"
            self.permit_event.set()
            return True

    def wait_for_permit(self, closing: threading.Event) -> bool:
        self.permit_event.wait()
        with self.lock:
            return self.state == "permitted" and not closing.is_set() and not self.cancel_event.is_set()

    def mark_finished(self) -> None:
        with self.lock:
            self.state = "finished"
            self.permit_event.set()


class AsyncUnifiedV2Adapter(_AuditedAdapter):
    """Outer asynchronous adapter:
    POST /api/v2/ask/async + GET /api/v2/result/{submission_id}
      -> mapped to /api/unified/ask/async.

    Uses bounded ThreadPoolExecutor (max_workers=8) — NO worker-thread `asyncio.run`,
    NO 10s hardcoded timeout, strict `(owner_subject_id, owner_role)` ownership check!
    """

    MAPPED_ENDPOINT = "/api/unified/ask/async"

    def __init__(
        self,
        engine: AnswerV2Engine,
        store: AsyncSubmissionStore,
        audit_log: V2AuditLog,
        *,
        auth_provider: AuthProvider | None = None,
        async_delay_ms: int = 0,
        offline_v1_runtime: Any = None,
        closing: threading.Event | None = None,
        max_workers: int = 8,
        recover_pending_on_startup: bool = True,
    ) -> None:
        self.engine = engine
        self.store = store
        self.audit_log = audit_log
        self.auth_provider = auth_provider or build_auth_provider(runtime_mode=engine.runtime_mode)
        self.async_delay_ms = max(0, int(async_delay_ms))
        self._offline_v1_runtime = offline_v1_runtime
        self._pool_threads: set[threading.Thread] = set()
        self._executor = ThreadPoolExecutor(
            max_workers=max(2, int(max_workers)),
            thread_name_prefix="v2-fast",
            initializer=self._register_pool_thread,
        )
        self._closing = closing if closing is not None else threading.Event()
        self._waiters = _RequestWaiters(self._closing)
        self._futures_lock = threading.Lock()
        self._active_futures: dict[str, tuple[Future[Any], str]] = {}
        self._active_handles: dict[str, _SubmissionHandle] = {}
        self._inflight_submits_lock = threading.Lock()
        self._inflight_submits: dict[str, _SubmissionHandle] = {}
        self._orphaned_lock = threading.Lock()
        self._orphaned_terminals: dict[str, tuple[int, dict[str, Any]]] = {}
        self._thread_locks_guard = threading.Lock()
        self._thread_locks: dict[str, threading.Lock] = {}
        self._instance_id = f"pid{os.getpid()}:{uuid.uuid4().hex[:16]}"
        self._db_key = _db_registry_key(self.store.db_path)
        with _LIVE_ADAPTERS_LOCK:
            live_set = _LIVE_ADAPTERS.setdefault(self._db_key, set())
            live_set.add(self._instance_id)
        self.recovered_on_startup: int = 0
        if recover_pending_on_startup:
            try:
                self.recovered_on_startup = self.store.fail_all_pending(
                    http_status=503,
                    result=make_error_response("服务重启恢复：上次进程遗留的未完成异步任务已终止，请重新提交。"),
                    exclude_instance_ids={self._instance_id},
                    get_exclude_instance_ids=self._live_instance_ids,
                )
            except Exception:
                with _LIVE_ADAPTERS_LOCK:
                    cur_set = _LIVE_ADAPTERS.get(self._db_key)
                    if cur_set is not None:
                        cur_set.discard(self._instance_id)
                        if not cur_set:
                            _LIVE_ADAPTERS.pop(self._db_key, None)
                self._executor.shutdown(wait=False, cancel_futures=True)
                raise

    def _register_pool_thread(self) -> None:
        self._pool_threads.add(threading.current_thread())

    def _live_instance_ids(self) -> set[str]:
        with _LIVE_ADAPTERS_LOCK:
            return set(_LIVE_ADAPTERS.get(self._db_key, ()))

    def _record_orphaned_terminal(self, submission_id: str, *, http_status: int, result: dict[str, Any]) -> None:
        with self._orphaned_lock:
            self._orphaned_terminals[submission_id] = (int(http_status), dict(result))

    def _reconcile_if_orphaned(self, submission_id: str, rec: dict[str, Any]) -> dict[str, Any]:
        """Reconcile pending rows that lost their execution owner (e.g. DB lock timeout or off-loop cancel)."""
        if rec.get("state") == "done":
            with self._orphaned_lock:
                self._orphaned_terminals.pop(submission_id, None)
            return rec

        pending_terminal: tuple[int, dict[str, Any]] | None = None
        with self._orphaned_lock:
            pending_terminal = self._orphaned_terminals.get(submission_id)

        if pending_terminal is None:
            owner_id = rec.get("owner_instance_id")
            if owner_id == self._instance_id:
                with self._inflight_submits_lock:
                    in_submit = submission_id in self._inflight_submits
                with self._futures_lock:
                    in_active = submission_id in self._active_handles
                if not in_submit and not in_active:
                    if self._closing.is_set():
                        pending_terminal = (503, make_error_response("服务正在关闭，未完成的异步任务已终止。"))
                    else:
                        pending_terminal = (
                            500,
                            make_error_response("异步任务执行者已退出且结果未持久化，请重新提交。"),
                        )
            elif owner_id is not None and owner_id not in self._live_instance_ids():
                pending_terminal = (
                    503,
                    make_error_response("异步任务所属运行实例已停止，任务已终止，请重新提交。"),
                )

        if pending_terminal is None:
            return rec

        code, payload = pending_terminal
        try:
            self.store.complete_if_pending(
                submission_id,
                http_status=code,
                result=payload,
                busy_timeout_ms=150,
                should_abort=self._waiters.stop,
            )
            refreshed = self.store.get(submission_id)
            if refreshed is not None and refreshed.get("state") == "done":
                with self._orphaned_lock:
                    self._orphaned_terminals.pop(submission_id, None)
                return refreshed
        except Exception:  # noqa: BLE001 — keep queued for next poll/shutdown if DB still locked
            pass
        return rec

    def begin_shutdown(self) -> None:
        self._waiters.close()

    def shutdown(self, *, wait_timeout_s: float = 10.0, emit_audit: bool = True) -> dict[str, Any]:
        deadline = time.monotonic() + max(0.0, float(wait_timeout_s))
        self.begin_shutdown()
        # No worker, registry or backend lock is on the shutdown caller's path.
        # Joining the pool covers submit() that enqueued work and then raised.
        submit_handles: list[_SubmissionHandle] = []
        futures: list[Future[Any]] = []

        def stop_pool() -> None:
            with _LIVE_ADAPTERS_LOCK:
                live = _LIVE_ADAPTERS.get(self._db_key)
                if live is not None:
                    live.discard(self._instance_id)
                    if not live:
                        _LIVE_ADAPTERS.pop(self._db_key, None)
            with self._inflight_submits_lock:
                submit_handles.extend(self._inflight_submits.values())
            for handle in submit_handles:
                handle.abort()
            with self._futures_lock:
                futures.extend(fut for fut, _ in self._active_futures.values())
            for fut in futures:
                fut.cancel()
            self._executor.shutdown(wait=True, cancel_futures=True)

        def cancel_backend() -> None:
            begin = getattr(self.engine.v1_backend, "begin_shutdown", None)
            if callable(begin):
                try:
                    begin()
                except Exception:  # noqa: BLE001
                    pass

        pool = threading.Thread(target=stop_pool, name="v2-drain", daemon=True)
        backend = threading.Thread(target=cancel_backend, name="v2-cancel", daemon=True)
        pool.start()
        backend.start()
        for thread in (pool, backend):
            thread.join(timeout=max(0.0, deadline - time.monotonic()))
        for handle in submit_handles.copy():
            handle.submit_done.wait(timeout=max(0.0, deadline - time.monotonic()))
        # A stalled worker cannot admit new calls once closing is set. Sweep
        # after draining, with no extra SQLite lock budget or per-row waits.
        marked_interrupted_db = 0
        remaining_pending_db: int | None = None
        db_cleanup_ok = True
        db_cleanup_error: str | None = None
        try:
            marked_interrupted_db = self.store.fail_all_pending(
                http_status=503,
                result=make_error_response("服务正在关闭，未完成的异步任务已终止。"),
                owner_instance_id=self._instance_id,
                busy_timeout_ms=0,
            )
        except Exception as exc:  # noqa: BLE001
            db_cleanup_ok = False
            db_cleanup_error = type(exc).__name__

        # Even when write sweep failed due to lock, WAL read-only count reports actual remaining pending rows (or None).
        try:
            remaining_pending_db = self.store.count_pending(
                owner_instance_id=self._instance_id,
                busy_timeout_ms=0,
            )
        except Exception:  # noqa: BLE001
            remaining_pending_db = None

        inflight_submits_remaining = sum(not h.submit_done.is_set() for h in submit_handles.copy())
        workers = sum(t.is_alive() for t in self._pool_threads.copy())
        requests, auxiliary = self._waiters.drain(deadline)
        inflight_submits_remaining = max(inflight_submits_remaining, requests)
        still_running = (
            max(workers, int(pool.is_alive())) + inflight_submits_remaining + int(backend.is_alive()) + auxiliary
        )
        clean_drain = still_running == 0 and db_cleanup_ok and remaining_pending_db == 0
        stats: dict[str, Any] = {
            "cancelled_queued": sum(f.cancelled() for f in futures.copy()),
            "drained_running": sum(f.done() and not f.cancelled() for f in futures.copy()),
            "pool_threads_remaining": workers,
            "auxiliary_remaining": auxiliary,
            "still_running": still_running,
            "inflight_submits_remaining": inflight_submits_remaining,
            "marked_interrupted_db": marked_interrupted_db,
            "remaining_pending_db": remaining_pending_db,
            "db_cleanup_ok": db_cleanup_ok,
            "clean_drain": clean_drain,
        }
        if db_cleanup_error is not None:
            stats["db_cleanup_error"] = db_cleanup_error
        if emit_audit:
            self.audit_log.finish_shutdown(stats, deadline)
        return stats

    def _session_lock(self, scoped_tid: str) -> threading.Lock:
        with self._thread_locks_guard:
            lk = self._thread_locks.get(scoped_tid)
            if lk is None:
                lk = threading.Lock()
                self._thread_locks[scoped_tid] = lk
            return lk

    def _authenticate(
        self,
        *,
        headers: Mapping[str, str] | None,
        role_header: str | None,
        client_host: str | None,
    ) -> tuple[Principal | None, str | None]:
        hdrs: dict[str, str] = dict(headers or {})
        if role_header is not None and not any(k.lower() == "x-demo-role" for k in hdrs):
            hdrs["X-Demo-Role"] = str(role_header)
        res = self.auth_provider.authenticate(hdrs, client_host=client_host)
        return (res.principal, None) if (res.ok and res.principal is not None) else (None, res.error)

    async def submit_async(
        self,
        *,
        role_header: str | None = None,
        headers: Mapping[str, str] | None = None,
        client_host: str | None = "127.0.0.1",
        payload: dict[str, Any],
    ) -> tuple[int, dict[str, Any]]:
        # 1. Identity check FIRST — BEFORE payload validation or task creation!
        principal, auth_err = self._authenticate(headers=headers, role_header=role_header, client_host=client_host)
        if principal is None:
            resp = make_denied_response(
                auth_err or "身份校验失败",
                scope="角色=未认证 | 异步入口权限预检拦截（未创建任务）",
                advice=["请提供合法身份凭据（X-Demo-Role 或 Bearer Token）后重试。"],
            )
            await self.audit_denial(
                {
                    "entry_channel": "async",
                    "v2_endpoint": "/api/v2/ask/async",
                    "mapped_unified_endpoint": self.MAPPED_ENDPOINT,
                    "http_status": 403,
                    "terminal_status": "denied",
                    "permission_checked_first": True,
                },
            )
            return 403, resp

        # 2. Payload validation (scenario optional in real mode, strict in offline_synthetic)
        query = payload.get("query")
        thread_id = payload.get("thread_id")
        scenario = payload.get("scenario")

        if not isinstance(query, str) or not query.strip():
            return 400, make_error_response(
                "参数错误：query 必须为非空字符串。", scope=f"角色={principal.role} | 参数校验失败"
            )
        if not isinstance(thread_id, str) or not thread_id.strip():
            return 400, make_error_response(
                "参数错误：thread_id 必须为非空字符串。", scope=f"角色={principal.role} | 参数校验失败"
            )
        if self.engine.runtime_mode == "offline_synthetic":
            if scenario not in VALID_SCENARIOS:
                return (
                    400,
                    make_error_response(
                        f"参数错误：scenario 必须为 complete 或 missing，收到 {scenario!r}。",
                        scope=f"角色={principal.role} | 参数校验失败",
                    ),
                )
        else:
            scenario = str(scenario) if scenario else "real"

        if self._closing.is_set():
            return 503, make_error_response("服务正在关闭，暂不接受新的异步提交。")

        submission_id = "v2sub_" + uuid.uuid4().hex[:24]
        clean_q = query.strip()
        clean_tid = thread_id.strip()
        scoped_tid = _principal_thread(principal, clean_tid, scenario)

        handle = _SubmissionHandle(submission_id, scoped_tid, self._closing)
        abort = handle.admission

        def _compensate_off_loop(msg: str) -> None:
            if self._closing.is_set():
                return
            err_payload = make_error_response(msg)
            try:
                self.store.complete_if_pending(
                    submission_id,
                    http_status=503,
                    result=err_payload,
                    busy_timeout_ms=150,
                    should_abort=self._waiters.stop,
                )
                with self._orphaned_lock:
                    self._orphaned_terminals.pop(submission_id, None)
            except Exception:  # noqa: BLE001 — reconcile on next poll or shutdown
                self._record_orphaned_terminal(submission_id, http_status=503, result=err_payload)

        def _create_and_dispatch() -> bool:
            with self._inflight_submits_lock:
                self._inflight_submits[submission_id] = handle
            try:
                if abort():
                    handle.abort()
                    return False
                try:
                    self.store.create(
                        submission_id=submission_id,
                        owner_subject_id=principal.subject_id,
                        owner_role=principal.role,
                        owner_scope=_owner_scope(principal),
                        owner_instance_id=self._instance_id,
                        thread_id=clean_tid,
                        scenario=scenario,
                        query=clean_q,
                        mapped_unified_endpoint=self.MAPPED_ENDPOINT,
                        should_abort=abort,
                    )
                    handle.row_inserted.set()
                except Exception as exc:
                    was_aborted = abort()
                    handle.abort()
                    # Only compensate when store.create might have committed before raising.
                    if str(exc) not in (
                        "submission_aborted_before_insert",
                        "submission_aborted_on_lock",
                        "submission_aborted_on_commit",
                    ):
                        _compensate_off_loop("异步提交落库异常，已安全终止。")
                    if was_aborted:
                        return False
                    raise

                if not handle.begin_submit(self._closing):
                    _compensate_off_loop("异步提交已取消或服务正在关闭，未派发执行。")
                    return False

                # Submit OUTSIDE any global lock so shutdown() NEVER blocks on executor.submit!
                # The worker thread blocks on handle.wait_for_permit() until registration below completes.
                try:
                    fut = self._executor.submit(
                        self._run_worker,
                        submission_id,
                        principal,
                        scenario,
                        clean_tid,
                        clean_q,
                        handle,
                    )
                except Exception:  # noqa: BLE001 — fail-closed compensation on executor error
                    handle.abort()
                    _compensate_off_loop("服务正在关闭或执行器异常，异步任务未派发。")
                    return False

                # Publish both indexes before relinquishing submit ownership.
                # A cancelled or rejected worker stays tracked until Future completion.
                with self._futures_lock:
                    self._active_futures[submission_id] = (fut, scoped_tid)
                    self._active_handles[submission_id] = handle
                    handle.register(fut)

                def forget(_future: Future[Any]) -> None:
                    with self._futures_lock:
                        self._active_futures.pop(submission_id, None)
                        self._active_handles.pop(submission_id, None)

                fut.add_done_callback(forget)
                granted = handle.grant_permit(fut, self._closing)
                if not granted:
                    fut.cancel()
                    _compensate_off_loop("异步提交已取消或服务正在关闭，未派发执行。")
                    return False
                return True
            finally:
                handle.abort_if_unpermitted()
                with self._inflight_submits_lock:
                    self._inflight_submits.pop(submission_id, None)
                    handle.submit_done.set()

        try:
            await self._waiters.run(_create_and_dispatch, abort)
        except BaseException:
            # NEVER execute blocking SQLite I/O on the asyncio event loop!
            # Flip in-memory state atomically; _create_and_dispatch's worker thread (and/or
            # off-loop get_result reconciliation / shutdown sweep) handles SQLite compensation.
            abort.cancel()
            if handle.abort_if_unpermitted() and handle.row_inserted.is_set():
                self._record_orphaned_terminal(
                    submission_id,
                    http_status=503,
                    result=make_error_response("异步提交已取消，未派发执行。"),
                )
            raise

        if not handle.accepted:
            return 503, make_error_response("服务正在关闭，暂不接受新的异步提交。")
        return 200, {"submission_id": submission_id}

    def _run_worker(
        self,
        submission_id: str,
        principal: Principal,
        scenario: str,
        thread_id: str,
        query: str,
        handle_or_cancel: _SubmissionHandle | threading.Event | None = None,
    ) -> None:
        unified_sub_ref_box: dict[str, str | None] = {"ref": None}
        scoped_tid = _principal_thread(principal, thread_id, scenario)
        handle = handle_or_cancel if isinstance(handle_or_cancel, _SubmissionHandle) else None
        cancel_event = (
            handle.cancel_event
            if handle is not None
            else (handle_or_cancel if isinstance(handle_or_cancel, threading.Event) else None)
        )

        abort = Cancellation(lambda: self._closing.is_set() or (cancel_event is not None and cancel_event.is_set()))

        def _offline_async_delegate(r: str, scen: str, tid: str, q: str) -> dict[str, Any]:
            st = _scoped_unified_thread_id(principal.subject_id, r, tid, scenario=scen)
            if self._offline_v1_runtime is not None:
                v1_out = call_if_active(
                    self._offline_v1_runtime.ask, q, thread_id=st, capability="auto", mode="conversation"
                )
                ref = str(v1_out.get("turn_id") or "offline_async_ref")
                unified_sub_ref_box["ref"] = ref
                return {
                    "mapped_unified_endpoint": self.MAPPED_ENDPOINT,
                    "v1_ref": ref,
                    "v1_route": str(
                        (v1_out.get("routed") or {}).get("primary_route") or v1_out.get("action") or "v1_async"
                    ),
                    "v1_answer": str(v1_out.get("answer") or ""),
                    "v1_conversation_id": v1_out.get("conversation_id"),
                }
            return {
                "mapped_unified_endpoint": self.MAPPED_ENDPOINT,
                "v1_ref": "offline_async_sim",
                "v1_route": "v1_async",
                "v1_answer": "",
            }

        def _try_abort_complete() -> None:
            # Once closing owns the terminal transition, workers must not
            # compete with its sweep or retry after the shutdown deadline.
            # If the writer is locked, the next owner poll/startup recovers.
            if self._closing.is_set():
                return
            err_payload = make_error_response("异步任务已取消或服务正在关闭。")
            try:
                self.store.complete_if_pending(
                    submission_id,
                    http_status=503,
                    result=err_payload,
                    busy_timeout_ms=100,
                    should_abort=self._waiters.stop,
                )
            except Exception:  # noqa: BLE001 — bounded shutdown sweep or runtime reconciliation will finish
                self._record_orphaned_terminal(submission_id, http_status=503, result=err_payload)

        lock = self._session_lock(scoped_tid)
        t0 = time.monotonic()
        self._waiters.track_worker(abort)
        try:
            # STRICT REGISTER-BEFORE-EXECUTE GATE:
            # Worker NEVER calls engine.execute / Doris / RAGFlow / V1 until registration grants permit!
            if handle is not None and not handle.wait_for_permit(self._closing):
                return
            if abort() or not self.store.is_pending(submission_id, busy_timeout_ms=100):
                _try_abort_complete()
                return
            with lock:
                try:
                    if abort() or not self.store.is_pending(submission_id, busy_timeout_ms=100):
                        _try_abort_complete()
                        return
                    if self.async_delay_ms > 0:
                        time.sleep(self.async_delay_ms / 1000.0)
                    if abort() or not self.store.is_pending(submission_id, busy_timeout_ms=100):
                        _try_abort_complete()
                        return
                    http_status, resp, meta = self.engine.execute(
                        principal=principal,
                        role_header=principal.role,
                        query=query,
                        thread_id=thread_id,
                        scenario=scenario,
                        v1_delegate=_offline_async_delegate
                        if self.engine.runtime_mode == "offline_synthetic"
                        else None,
                        entry_label="async:/api/v2/ask/async",
                        entry_channel="async",
                        scoped_thread_id=scoped_tid,
                        should_abort=abort,
                    )
                    if abort():
                        _try_abort_complete()
                        return
                    override_code, resp = _enforce_boundary_safe(
                        runtime_mode=self.engine.runtime_mode,
                        principal=principal,
                        payload=resp,
                    )
                    if override_code is not None:
                        http_status = override_code
                        meta["outer_boundary_blocked"] = True

                    v1_meta = meta.get("v1_entry_meta")
                    if isinstance(v1_meta, dict) and v1_meta.get("v1_ref"):
                        unified_sub_ref_box["ref"] = str(v1_meta["v1_ref"])

                    if abort():
                        _try_abort_complete()
                        return
                    # Only a committed pending -> done transition can authorize success audit.
                    wrote = self.store.complete_if_pending(
                        submission_id,
                        http_status=http_status,
                        result=resp,
                        unified_submission_ref=unified_sub_ref_box["ref"],
                        should_abort=abort,
                    )
                    if wrote:
                        self.audit_log.append(
                            {
                                "entry_channel": "async",
                                "v2_endpoint": "/api/v2/ask/async",
                                "mapped_unified_endpoint": self.MAPPED_ENDPOINT,
                                "submission_id": submission_id,
                                "unified_submission_ref": unified_sub_ref_box["ref"],
                                "subject_id": principal.subject_id,
                                "role": principal.role,
                                "auth_mode": principal.auth_mode,
                                "scenario": scenario,
                                "thread_id": thread_id,
                                "http_status": http_status,
                                "terminal_status": resp.get("status"),
                                "latency_ms": int((time.monotonic() - t0) * 1000),
                                **meta,
                            },
                            should_abort=abort,
                        )
                except Exception as exc:  # noqa: BLE001 — fail-closed structured error
                    if abort():
                        _try_abort_complete()
                        return
                    err_resp = make_error_response(f"异步执行内部异常：{type(exc).__name__}")
                    try:
                        wrote = self.store.complete_if_pending(
                            submission_id,
                            http_status=500,
                            result=err_resp,
                            should_abort=abort,
                        )
                    except Exception:  # noqa: BLE001 — sustained DB lock: queue runtime reconciliation before exit!
                        if abort():
                            _try_abort_complete()
                            return
                        self._record_orphaned_terminal(submission_id, http_status=500, result=err_resp)
                        wrote = False
                    if wrote:
                        self.audit_log.append(
                            {
                                "entry_channel": "async",
                                "v2_endpoint": "/api/v2/ask/async",
                                "mapped_unified_endpoint": self.MAPPED_ENDPOINT,
                                "submission_id": submission_id,
                                "subject_id": principal.subject_id,
                                "role": principal.role,
                                "http_status": 500,
                                "terminal_status": "error",
                                "error_type": type(exc).__name__,
                            },
                            should_abort=abort,
                        )
        finally:
            self._waiters.forget_worker(abort)
            if handle is not None:
                handle.mark_finished()

    async def get_result(
        self,
        *,
        submission_id: str,
        role_header: str | None = None,
        headers: Mapping[str, str] | None = None,
        client_host: str | None = "127.0.0.1",
    ) -> tuple[int, dict[str, Any]]:
        principal, auth_err = self._authenticate(headers=headers, role_header=role_header, client_host=client_host)
        if principal is None:
            return (
                403,
                make_denied_response(
                    auth_err or "身份校验失败",
                    scope="角色=未认证 | 异步结果读取权限拦截",
                    advice=["请携带与提交时一致的身份凭据查询结果。"],
                ),
            )

        rec = await self._waiters.run(lambda: self.store.get(submission_id))
        if rec is None and self._closing.is_set():
            return 503, make_error_response("服务正在关闭。")
        if rec is None:
            return 404, make_error_response(
                "未找到对应的异步提交记录。", scope=f"角色={principal.role} | submission_id 不存在"
            )

        if (
            rec["owner_subject_id"] != principal.subject_id
            or rec["owner_role"] != principal.role
            or rec["owner_scope"] != _owner_scope(principal)
        ):
            await self.audit_denial(
                {
                    "entry_channel": "async_poll",
                    "v2_endpoint": f"/api/v2/result/{submission_id}",
                    "mapped_unified_endpoint": self.MAPPED_ENDPOINT,
                    "submission_id": submission_id,
                    "caller_subject_id": principal.subject_id,
                    "caller_role": principal.role,
                    "owner_subject_id": rec["owner_subject_id"],
                    "owner_role": rec["owner_role"],
                    "ownership_denied": True,
                }
            )
            return (
                403,
                make_denied_response(
                    "权限不足：当前身份或授权范围与提交时不一致。",
                    scope=f"主体={principal.subject_id} | 角色={principal.role} | 异步结果归属校验拦截",
                    advice=["请使用提交该异步任务时的同一主体与角色凭据查询结果。"],
                ),
            )

        if rec["state"] != "done":
            pending = rec
            rec = await self._waiters.run(lambda: self._reconcile_if_orphaned(submission_id, pending))
            if rec is None:
                return 503, make_error_response("服务正在关闭。")
            if rec["state"] != "done":
                return 200, {"status": "pending"}

        result = json.loads(rec["result_json"])
        override_code, result = _enforce_boundary_safe(
            runtime_mode=self.engine.runtime_mode,
            principal=principal,
            payload=result,
        )
        http_status = override_code if override_code is not None else int(rec["http_status"] or 200)
        return http_status, result
