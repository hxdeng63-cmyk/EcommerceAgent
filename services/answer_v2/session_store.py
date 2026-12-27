"""Isolated SQLite WAL session context store keyed by (subject_id, role, scenario, thread_id).

Guarantees:
- SQLite WAL mode + synchronous=NORMAL + busy_timeout=5000 (eliminates lock contention).
- Primary key includes `subject_id` so two users sharing the same role can NEVER share
  or overwrite each other's session memory.
- Backward-compatible `get(role, scenario, thread_id)` defaults `subject_id` to `demo:<role>`
  for R4 offline synthetic regression tests.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from services.answer_v2.execution import Cancellation, guard_commit


@dataclass
class SessionContext:
    role: str
    scenario: str
    thread_id: str
    subject_id: str = ""
    period_mode: str | None = None  # synthetic: single_05/single_06/compare_05_06 | real: YYYY-MM..YYYY-MM
    metric: str | None = None
    category: str | None = None
    pending_clarification: dict[str, Any] | None = None
    turn_count: int = 0
    unified_conversation_id: str | None = None

    def __post_init__(self) -> None:
        if not self.subject_id:
            self.subject_id = f"demo:{self.role}"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class SyncRequest(Cancellation):
    """Stage a session until the adapter has validated the complete reply."""

    pending: SessionContext | None = None
    committed = False
    commit_id: str | None = None

    def publish(self) -> None:
        self.committed = True


class SessionContextStore:
    """Thread-safe SQLite WAL-backed isolated session store."""

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._published: set[str] = set()
        self._init_db()

    def _connect(
        self,
        *,
        busy_timeout_ms: int = 5000,
        init_wal: bool = False,
        cached_statements: int = 128,
    ) -> sqlite3.Connection:
        eff_ms = max(10, int(busy_timeout_ms))
        conn = sqlite3.connect(
            str(self.db_path),
            timeout=max(0.05, eff_ms / 1000.0),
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
                    """CREATE TABLE IF NOT EXISTS v2_sessions (
                        subject_id TEXT NOT NULL,
                        role TEXT NOT NULL,
                        scenario TEXT NOT NULL,
                        thread_id TEXT NOT NULL,
                        period_mode TEXT,
                        metric TEXT,
                        category TEXT,
                        pending_json TEXT,
                        turn_count INTEGER NOT NULL DEFAULT 0,
                        unified_conversation_id TEXT,
                        updated_at_utc TEXT NOT NULL,
                        PRIMARY KEY (subject_id, role, scenario, thread_id)
                    )"""
                )
                # A marker is committed together with the session. No payload,
                # authorization data or client-controlled key is persisted here.
                conn.execute("CREATE TABLE IF NOT EXISTS v2_sync_commits (id TEXT PRIMARY KEY)")
            finally:
                conn.close()

    def has_committed(self, request: SyncRequest) -> bool:
        """Resolve an abandoned wait without using the possibly busy writer.

        A later turn can already have replaced the session, even on this same
        thread. Only this transaction's random marker proves its receipt.
        """
        if request.commit_id is None:
            return request.committed
        deadline = time.monotonic() + 0.05
        while not request.committed:
            try:
                conn = self._connect(busy_timeout_ms=10)
                try:
                    if conn.execute("SELECT 1 FROM v2_sync_commits WHERE id=?", (request.commit_id,)).fetchone():
                        return True
                finally:
                    conn.close()
            except sqlite3.OperationalError:
                pass
            # A native WAL commit may still be finishing. Never acquire the
            # worker's locks or wait for a paused Python callback.
            if time.monotonic() >= deadline:
                return request.committed
            time.sleep(0.003)
        return True

    def get(
        self,
        role: str,
        scenario: str,
        thread_id: str,
        *,
        subject_id: str | None = None,
    ) -> SessionContext:
        sub = (subject_id or f"demo:{role}").strip()
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT * FROM v2_sessions WHERE subject_id=? AND role=? AND scenario=? AND thread_id=?",
                (sub, role, scenario, thread_id),
            ).fetchone()
            if row is None:
                return SessionContext(subject_id=sub, role=role, scenario=scenario, thread_id=thread_id)
            pending = json.loads(row["pending_json"]) if row["pending_json"] else None
            return SessionContext(
                subject_id=row["subject_id"],
                role=row["role"],
                scenario=row["scenario"],
                thread_id=row["thread_id"],
                period_mode=row["period_mode"],
                metric=row["metric"],
                category=row["category"],
                pending_clarification=pending,
                turn_count=int(row["turn_count"] or 0),
                unified_conversation_id=row["unified_conversation_id"],
            )
        finally:
            conn.close()

    def save(
        self,
        ctx: SessionContext,
        *,
        should_abort: Callable[[], bool] | None = None,
    ) -> bool:
        """Persist session context atomically, aborting before/during lock acquisition and at SQLite COMMIT if cancelled/closing."""
        if callable(should_abort) and should_abort():
            return False
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        sub = (ctx.subject_id or f"demo:{ctx.role}").strip()
        # Use short lock slices + SQLite authorizer when an abort predicate is provided
        # so shutdown/cancellation never commits stale session state (even at COMMIT time).
        has_abort = callable(should_abort)
        slice_ms = 50 if has_abort else 5000
        deadline = time.monotonic() + 5.0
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
                conn.execute(
                    """INSERT OR REPLACE INTO v2_sessions(
                        subject_id, role, scenario, thread_id, period_mode, metric, category,
                        pending_json, turn_count, unified_conversation_id, updated_at_utc
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        sub,
                        ctx.role,
                        ctx.scenario,
                        ctx.thread_id,
                        ctx.period_mode,
                        ctx.metric,
                        ctx.category,
                        json.dumps(ctx.pending_clarification, ensure_ascii=False)
                        if ctx.pending_clarification is not None
                        else None,
                        int(ctx.turn_count),
                        ctx.unified_conversation_id,
                        now,
                    ),
                )
                publish = None
                if isinstance(should_abort, SyncRequest):
                    # Retire only markers whose checked response has already
                    # been published. Do not erase another live writer's proof.
                    retired = self._published.copy()
                    conn.executemany("DELETE FROM v2_sync_commits WHERE id=?", ((k,) for k in retired))
                    should_abort.commit_id = uuid.uuid4().hex
                    conn.execute("INSERT INTO v2_sync_commits VALUES (?)", (should_abort.commit_id,))
                    publish = should_abort.publish
                guard_commit(conn, should_abort, on_committed=publish)
                try:
                    conn.execute("COMMIT")
                    if isinstance(should_abort, SyncRequest):
                        should_abort.publish()
                        self._published.difference_update(retired)
                        self._published.add(should_abort.commit_id)
                finally:
                    conn.set_progress_handler(None, 0)
                in_tx = False
                return True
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
