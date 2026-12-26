# -*- coding: utf-8 -*-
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
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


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


class SessionContextStore:
    """Thread-safe SQLite WAL-backed isolated session store."""

    def __init__(self, db_path: str | Path):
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
            finally:
                conn.close()

    def get(
        self,
        role: str,
        scenario: str,
        thread_id: str,
        *,
        subject_id: str | None = None,
    ) -> SessionContext:
        sub = (subject_id or f"demo:{role}").strip()
        with self._lock:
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

    def save(self, ctx: SessionContext) -> None:
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        sub = (ctx.subject_id or f"demo:{ctx.role}").strip()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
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
                conn.execute("COMMIT")
            finally:
                conn.close()
