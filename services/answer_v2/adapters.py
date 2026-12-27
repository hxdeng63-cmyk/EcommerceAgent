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

import json
import sqlite3
import threading
import time
import uuid
from collections.abc import Mapping
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import wait as wait_futures
from pathlib import Path
from typing import Any

import anyio

from services.answer_v2.auth import AuthProvider, Principal, build_auth_provider
from services.answer_v2.engine import AnswerV2Engine
from services.answer_v2.models import VALID_SCENARIOS, make_denied_response, make_error_response
from services.answer_v2.permissions import enforce_output_boundary, enforce_real_output_boundary

_NS_V2 = uuid.UUID("9e107d9d-372b-5682-a381-01c2a9b54e20")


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
        self._jsonl_path = Path(jsonl_path) if jsonl_path is not None else None
        if self._jsonl_path is not None:
            self._jsonl_path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, rec: dict[str, Any]) -> None:
        entry = {"ts_utc": _now_utc(), **rec}
        with self._lock:
            self._entries.append(entry)
            if self._jsonl_path is not None:
                try:
                    with self._jsonl_path.open("a", encoding="utf-8") as fh:
                        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
                except Exception:  # noqa: BLE001
                    pass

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


class SyncUnifiedV2Adapter:
    """Outer synchronous adapter: POST /api/v2/ask -> mapped to /api/unified/ask."""

    MAPPED_ENDPOINT = "/api/unified/ask"

    def __init__(
        self,
        engine: AnswerV2Engine,
        audit_log: V2AuditLog,
        *,
        auth_provider: AuthProvider | None = None,
        offline_v1_runtime: Any = None,
    ) -> None:
        self.engine = engine
        self.audit_log = audit_log
        self.auth_provider = auth_provider or build_auth_provider(runtime_mode=engine.runtime_mode)
        self._offline_v1_runtime = offline_v1_runtime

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
            self.audit_log.append(
                {
                    "entry_channel": "sync",
                    "v2_endpoint": "/api/v2/ask",
                    "mapped_unified_endpoint": self.MAPPED_ENDPOINT,
                    "http_status": 403,
                    "terminal_status": "denied",
                    "permission_checked_first": True,
                }
            )
            return 403, resp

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
                v1_out = self._offline_v1_runtime.ask(q, thread_id=st, capability="auto", mode="conversation")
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

        t0 = time.monotonic()
        try:
            http_status, resp, meta = await anyio.to_thread.run_sync(
                lambda: self.engine.execute(
                    principal=principal,
                    role_header=principal.role,
                    query=query,
                    thread_id=thread_id,
                    scenario=scenario,
                    v1_delegate=_offline_sync_delegate if self.engine.runtime_mode == "offline_synthetic" else None,
                    entry_label="sync:/api/v2/ask",
                    entry_channel="sync",
                    scoped_thread_id=scoped_tid,
                )
            )
        except anyio.get_cancelled_exc_class():
            cancel_fn = getattr(self.engine.v1_backend, "cancel_inflight", None)
            if callable(cancel_fn) and scoped_tid:
                cancel_fn(scoped_tid)
            raise
        # Outer boundary verification with safe PermissionError handling (no uncaught 500!)
        override_code, resp = _enforce_boundary_safe(
            runtime_mode=self.engine.runtime_mode,
            principal=principal,
            payload=resp,
        )
        if override_code is not None:
            http_status = override_code
            meta["outer_boundary_blocked"] = True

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
            }
        )
        return http_status, resp


class AsyncSubmissionStore:
    """Isolated SQLite WAL store for V2 async submissions with (owner_subject_id, owner_role) binding."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=5.0, isolation_level=None, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA busy_timeout=5000")
        return conn

    def _init_db(self) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """CREATE TABLE IF NOT EXISTS v2_async_submissions (
                        submission_id TEXT PRIMARY KEY,
                        owner_subject_id TEXT NOT NULL,
                        owner_role TEXT NOT NULL,
                        owner_scope TEXT,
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
                # Legacy submissions lack a trustworthy authorization scope.
                columns = conn.execute("PRAGMA table_info(v2_async_submissions)").fetchall()
                if not any(column[1] == "owner_scope" for column in columns):
                    conn.execute("ALTER TABLE v2_async_submissions ADD COLUMN owner_scope TEXT")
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
    ) -> None:
        now = _now_utc()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    """INSERT INTO v2_async_submissions(
                        submission_id, owner_subject_id, owner_role, owner_scope, thread_id, scenario, query,
                        state, http_status, result_json, mapped_unified_endpoint,
                        unified_submission_ref, created_at_utc, updated_at_utc
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        submission_id,
                        owner_subject_id,
                        owner_role,
                        owner_scope,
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
                conn.execute("COMMIT")
            finally:
                conn.close()

    def complete(
        self,
        submission_id: str,
        *,
        http_status: int,
        result: dict[str, Any],
        unified_submission_ref: str | None = None,
    ) -> bool:
        """Atomically transition a submission from pending -> done (never overwrites terminal rows)."""
        return self.complete_if_pending(
            submission_id,
            http_status=http_status,
            result=result,
            unified_submission_ref=unified_submission_ref,
        )

    def complete_if_pending(
        self,
        submission_id: str,
        *,
        http_status: int,
        result: dict[str, Any],
        unified_submission_ref: str | None = None,
    ) -> bool:
        now = _now_utc()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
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
                conn.execute("COMMIT")
                return cur.rowcount > 0
            finally:
                conn.close()

    def fail_all_pending(
        self,
        *,
        http_status: int,
        result: dict[str, Any],
    ) -> int:
        """Atomically terminate all remaining pending rows (preserves owner columns)."""
        now = _now_utc()
        payload_json = json.dumps(result, ensure_ascii=False)
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                cur = conn.execute(
                    """UPDATE v2_async_submissions
                       SET state='done', http_status=?, result_json=?, updated_at_utc=?
                       WHERE state='pending'""",
                    (int(http_status), payload_json, now),
                )
                conn.execute("COMMIT")
                return int(cur.rowcount)
            finally:
                conn.close()

    def get(self, submission_id: str) -> dict[str, Any] | None:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM v2_async_submissions WHERE submission_id=?",
                    (submission_id,),
                ).fetchone()
                return dict(row) if row is not None else None
            finally:
                conn.close()


class AsyncUnifiedV2Adapter:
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
        max_workers: int = 8,
        recover_pending_on_startup: bool = True,
    ) -> None:
        self.engine = engine
        self.store = store
        self.audit_log = audit_log
        self.auth_provider = auth_provider or build_auth_provider(runtime_mode=engine.runtime_mode)
        self.async_delay_ms = max(0, int(async_delay_ms))
        self._offline_v1_runtime = offline_v1_runtime
        self._executor = ThreadPoolExecutor(max_workers=max(2, int(max_workers)), thread_name_prefix="v2-fast")
        self._closing = threading.Event()
        self._futures_lock = threading.Lock()
        self._active_futures: dict[str, tuple[Future[Any], str]] = {}
        self._inflight_submits_lock = threading.Lock()
        self._inflight_submits: set[threading.Event] = set()
        self._thread_locks_guard = threading.Lock()
        self._thread_locks: dict[str, threading.Lock] = {}
        self.recovered_on_startup: int = 0
        if recover_pending_on_startup:
            self.recovered_on_startup = self.store.fail_all_pending(
                http_status=503,
                result=make_error_response("服务重启恢复：上次进程遗留的未完成异步任务已终止，请重新提交。"),
            )

    def shutdown(self, *, wait_timeout_s: float = 10.0) -> dict[str, Any]:
        """Cancel queued submissions, signal in-flight V1 tasks, drain boundedly, and seal all pending rows."""
        self._closing.set()
        # Wait briefly for any in-flight store.create -> dispatch critical sections so
        # no create commits after fail_all_pending sweeps SQLite.
        with self._inflight_submits_lock:
            submit_events = list(self._inflight_submits)
        submit_deadline = time.monotonic() + min(1.0, max(0.0, float(wait_timeout_s)))
        for ev in submit_events:
            rem = submit_deadline - time.monotonic()
            if rem > 0:
                ev.wait(timeout=rem)

        cancelled_ids: list[str] = []
        running_map: dict[Future[Any], str] = {}
        with self._futures_lock:
            items = list(self._active_futures.items())
        for sub_id, (fut, _scoped_tid) in items:
            if fut.cancel():
                cancelled_ids.append(sub_id)
                with self._futures_lock:
                    self._active_futures.pop(sub_id, None)
            elif not fut.done():
                running_map[fut] = sub_id
        for sub_id in cancelled_ids:
            try:
                self.store.complete_if_pending(
                    sub_id,
                    http_status=503,
                    result=make_error_response("服务正在关闭，排队的异步任务已取消。"),
                )
            except Exception:  # noqa: BLE001
                pass
        begin_shutdown = getattr(self.engine.v1_backend, "begin_shutdown", None)
        if callable(begin_shutdown):
            try:
                begin_shutdown()
            except Exception:  # noqa: BLE001
                pass
        drained = 0
        still_running = 0
        if running_map:
            done_set, pending_set = wait_futures(list(running_map.keys()), timeout=max(0.0, float(wait_timeout_s)))
            drained = len(done_set)
            still_running = len(pending_set)
            for fut in pending_set:
                sub_id = running_map[fut]
                try:
                    self.store.complete_if_pending(
                        sub_id,
                        http_status=503,
                        result=make_error_response("服务关闭超时，异步任务已中断。"),
                    )
                except Exception:  # noqa: BLE001
                    pass
        marked_interrupted_db = 0
        try:
            marked_interrupted_db = self.store.fail_all_pending(
                http_status=503,
                result=make_error_response("服务正在关闭，未完成的异步任务已终止。"),
            )
        except Exception:  # noqa: BLE001
            pass
        self._executor.shutdown(wait=False, cancel_futures=True)
        stats: dict[str, Any] = {
            "cancelled_queued": len(cancelled_ids),
            "drained_running": drained,
            "still_running": still_running,
            "marked_interrupted_db": marked_interrupted_db,
            "clean_drain": still_running == 0,
        }
        self.audit_log.append({"event": "v2_shutdown", **stats})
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
            self.audit_log.append(
                {
                    "entry_channel": "async",
                    "v2_endpoint": "/api/v2/ask/async",
                    "mapped_unified_endpoint": self.MAPPED_ENDPOINT,
                    "http_status": 403,
                    "terminal_status": "denied",
                    "permission_checked_first": True,
                }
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

        cancelled = threading.Event()
        created = threading.Event()
        dispatched = threading.Event()
        submit_done = threading.Event()

        def _create_and_dispatch() -> bool:
            with self._inflight_submits_lock:
                self._inflight_submits.add(submit_done)
            try:
                if self._closing.is_set() or cancelled.is_set():
                    return False
                self.store.create(
                    submission_id=submission_id,
                    owner_subject_id=principal.subject_id,
                    owner_role=principal.role,
                    owner_scope=_owner_scope(principal),
                    thread_id=clean_tid,
                    scenario=scenario,
                    query=clean_q,
                    mapped_unified_endpoint=self.MAPPED_ENDPOINT,
                )
                created.set()
                with self._futures_lock:
                    if self._closing.is_set() or cancelled.is_set():
                        self.store.complete_if_pending(
                            submission_id,
                            http_status=503,
                            result=make_error_response("异步提交已取消或服务正在关闭，未派发执行。"),
                        )
                        return False
                    try:
                        fut = self._executor.submit(
                            self._run_worker, submission_id, principal, scenario, clean_tid, clean_q
                        )
                    except Exception:  # noqa: BLE001 — fail-closed compensation on executor error
                        self.store.complete_if_pending(
                            submission_id,
                            http_status=503,
                            result=make_error_response("服务正在关闭或执行器异常，异步任务未派发。"),
                        )
                        return False
                    self._active_futures[submission_id] = (fut, scoped_tid)
                    dispatched.set()
                    return True
            finally:
                submit_done.set()
                with self._inflight_submits_lock:
                    self._inflight_submits.discard(submit_done)

        try:
            ok = await anyio.to_thread.run_sync(_create_and_dispatch, abandon_on_cancel=True)
        except BaseException:
            cancelled.set()
            # If store.create already finished before cancellation without dispatch,
            # compensate immediately; if store.create is still running, _create_and_dispatch
            # observes `cancelled` immediately after create returns and compensates safely.
            if created.is_set() and not dispatched.is_set():
                self.store.complete_if_pending(
                    submission_id,
                    http_status=503,
                    result=make_error_response("异步提交已取消，未派发执行。"),
                )
            raise

        if not ok:
            return 503, make_error_response("服务正在关闭，暂不接受新的异步提交。")
        return 200, {"submission_id": submission_id}

    def _run_worker(
        self,
        submission_id: str,
        principal: Principal,
        scenario: str,
        thread_id: str,
        query: str,
    ) -> None:
        unified_sub_ref_box: dict[str, str | None] = {"ref": None}
        scoped_tid = _principal_thread(principal, thread_id, scenario)

        def _offline_async_delegate(r: str, scen: str, tid: str, q: str) -> dict[str, Any]:
            st = _scoped_unified_thread_id(principal.subject_id, r, tid, scenario=scen)
            if self._offline_v1_runtime is not None:
                v1_out = self._offline_v1_runtime.ask(q, thread_id=st, capability="auto", mode="conversation")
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

        lock = self._session_lock(scoped_tid)
        t0 = time.monotonic()
        try:
            if self._closing.is_set():
                self.store.complete_if_pending(
                    submission_id,
                    http_status=503,
                    result=make_error_response("服务正在关闭，异步任务已取消。"),
                )
                return
            with lock:
                try:
                    if self._closing.is_set():
                        self.store.complete_if_pending(
                            submission_id,
                            http_status=503,
                            result=make_error_response("服务正在关闭，异步任务已取消。"),
                        )
                        return
                    if self.async_delay_ms > 0:
                        time.sleep(self.async_delay_ms / 1000.0)
                    if self._closing.is_set():
                        self.store.complete_if_pending(
                            submission_id,
                            http_status=503,
                            result=make_error_response("服务正在关闭，异步任务已取消。"),
                        )
                        return
                    http_status, resp, meta = self.engine.execute(
                        principal=principal,
                        role_header=principal.role,
                        query=query,
                        thread_id=thread_id,
                        scenario=scenario,
                        v1_delegate=_offline_async_delegate if self.engine.runtime_mode == "offline_synthetic" else None,
                        entry_label="async:/api/v2/ask/async",
                        entry_channel="async",
                        scoped_thread_id=scoped_tid,
                        should_abort=self._closing.is_set,
                    )
                    if self._closing.is_set():
                        self.store.complete_if_pending(
                            submission_id,
                            http_status=503,
                            result=make_error_response("服务正在关闭，异步任务已终止。"),
                        )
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

                    if self._closing.is_set():
                        self.store.complete_if_pending(
                            submission_id,
                            http_status=503,
                            result=make_error_response("服务正在关闭，异步任务已终止。"),
                        )
                        return
                    wrote = self.store.complete_if_pending(
                        submission_id,
                        http_status=http_status,
                        result=resp,
                        unified_submission_ref=unified_sub_ref_box["ref"],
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
                            }
                        )
                except Exception as exc:  # noqa: BLE001 — fail-closed structured error
                    if self._closing.is_set():
                        self.store.complete_if_pending(
                            submission_id,
                            http_status=503,
                            result=make_error_response("服务正在关闭，异步任务已终止。"),
                        )
                        return
                    err_resp = make_error_response(f"异步执行内部异常：{type(exc).__name__}")
                    wrote = self.store.complete_if_pending(submission_id, http_status=500, result=err_resp)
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
                            }
                        )
        finally:
            with self._futures_lock:
                self._active_futures.pop(submission_id, None)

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

        rec = await anyio.to_thread.run_sync(lambda: self.store.get(submission_id))
        if rec is None:
            return 404, make_error_response(
                "未找到对应的异步提交记录。", scope=f"角色={principal.role} | submission_id 不存在"
            )

        if (
            rec["owner_subject_id"] != principal.subject_id
            or rec["owner_role"] != principal.role
            or rec["owner_scope"] != _owner_scope(principal)
        ):
            self.audit_log.append(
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
            return 200, {"status": "pending"}

        result = json.loads(rec["result_json"])
        override_code, result = _enforce_boundary_safe(
            runtime_mode=self.engine.runtime_mode,
            principal=principal,
            payload=result,
        )
        http_status = override_code if override_code is not None else int(rec["http_status"] or 200)
        return http_status, result
