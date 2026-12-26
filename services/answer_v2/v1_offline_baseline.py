# -*- coding: utf-8 -*-
"""Isolated offline V1 baseline runtime for R4 offline unit tests only.

NOTE: Removed global `os.environ["INTENT_L3_LLM_ENABLED"] = "0"` side effect;
passes `enable_l3_llm=False` per-call cleanly instead.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from agent.unified.contract import new_conversation_id
from services.intent_pipeline_v2 import analyze_intent

ALIAS_DB_NAME = "unified_thread_alias.sqlite"


def _now_utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())


class _NullDispatcher:
    def observation(self, task_id: str) -> dict[str, Any] | None:
        return None


class OfflineV1BaselineRuntime:
    """Offline testable baseline for R4 offline unit tests (zero network/DB/LLM)."""

    def __init__(self, conversations_root: str | Path, runtime_dir: str | Path):
        self.root = Path(conversations_root)
        self.runtime_dir = Path(runtime_dir)
        self.root.mkdir(parents=True, exist_ok=True)
        self.runtime_dir.mkdir(parents=True, exist_ok=True)
        self._alias_lock = threading.Lock()
        self._alias_db = self.runtime_dir / ALIAS_DB_NAME
        self.dispatcher = _NullDispatcher()
        self._turns_lock = threading.Lock()
        self._init_alias_db()

    def _connect(self, db_path: Path) -> sqlite3.Connection:
        conn = sqlite3.connect(str(db_path), timeout=5.0, isolation_level=None, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA busy_timeout=5000")
        return conn

    def _init_alias_db(self) -> None:
        conn = self._connect(self._alias_db)
        try:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS thread_alias (
                    thread_id TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL UNIQUE,
                    created_at_utc TEXT NOT NULL DEFAULT (datetime('now'))
                )"""
            )
        finally:
            conn.close()

    def _init_turns_db(self, conv_id: str) -> Path:
        sys_dir = self.root / conv_id / "_system"
        sys_dir.mkdir(parents=True, exist_ok=True)
        db_path = sys_dir / "unified_turns.sqlite"
        conn = self._connect(db_path)
        try:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS unified_turns (
                    turn_index INTEGER PRIMARY KEY,
                    raw_question TEXT NOT NULL,
                    resolved_question TEXT NOT NULL,
                    action TEXT NOT NULL,
                    explicit_json TEXT,
                    inherited_json TEXT,
                    pending_json TEXT,
                    refs_json TEXT,
                    detail_json TEXT,
                    clarify_pending INTEGER NOT NULL DEFAULT 0,
                    task_id TEXT,
                    state TEXT,
                    created_at_utc TEXT NOT NULL
                )"""
            )
        finally:
            conn.close()
        return db_path

    def resolve_conversation(self, thread_id: str | None) -> tuple[str, bool]:
        tid = thread_id or str(uuid.uuid4())
        with self._alias_lock:
            conn = self._connect(self._alias_db)
            try:
                row = conn.execute(
                    "SELECT conversation_id FROM thread_alias WHERE thread_id=?",
                    (tid,),
                ).fetchone()
                if row is not None:
                    return str(row["conversation_id"]), False
                conv = new_conversation_id()
                conn.execute(
                    "INSERT INTO thread_alias(thread_id, conversation_id) VALUES(?,?)",
                    (tid, conv),
                )
                self._init_turns_db(conv)
                return conv, True
            finally:
                conn.close()

    def _known_conversations(self) -> list[str]:
        if not self.root.is_dir():
            return []
        return sorted(d.name for d in self.root.iterdir() if d.is_dir() and (d / "_system").is_dir())

    def _record_turn(
        self,
        conv_id: str,
        raw_query: str,
        resolved_query: str,
        action: str,
        state: str,
        detail: dict[str, Any],
    ) -> int:
        with self._turns_lock:
            db_path = self._init_turns_db(conv_id)
            conn = self._connect(db_path)
            try:
                row = conn.execute("SELECT COALESCE(MAX(turn_index), 0) AS mx FROM unified_turns").fetchone()
                next_idx = int(row["mx"]) + 1
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    """INSERT INTO unified_turns(
                        turn_index, raw_question, resolved_question, action,
                        explicit_json, inherited_json, pending_json, refs_json, detail_json,
                        clarify_pending, task_id, state, created_at_utc
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        next_idx,
                        raw_query,
                        resolved_query,
                        action,
                        "{}",
                        "{}",
                        None,
                        "[]",
                        json.dumps(detail, ensure_ascii=False),
                        0,
                        None,
                        state,
                        _now_utc(),
                    ),
                )
                conn.execute("COMMIT")
                return next_idx
            finally:
                conn.close()

    def ask(
        self,
        query: str,
        thread_id: str | None = None,
        *,
        capability: str = "auto",
        mode: str = "conversation",
        deadline_seconds: int | None = None,
        requested: str | None = None,
    ) -> dict[str, Any]:
        if thread_id is not None and (not isinstance(thread_id, str) or not thread_id.strip()):
            raise ValueError("thread_id must be non-empty string")
        tid = thread_id.strip() if thread_id else str(uuid.uuid4())
        conv, _created = self.resolve_conversation(tid)
        turn_id = "turn_" + hashlib.sha256(f"v1off:{conv}:{uuid.uuid4().hex}".encode("utf-8")).hexdigest()[:32]

        decision = analyze_intent(
            query.strip(),
            capability=capability,
            mode=mode,
            enable_l3_llm=False,
        )

        if decision.primary_route == "unsupported_dimension":
            action = "unsupported"
            state = "unsupported_boundary"
            cap_eff = "boundary_guard"
            guard_status = "refused_boundary"
            guidance = decision.boundary_guidance or {}
            answer = (
                f"[V1 离线模拟委托] {guidance.get('title') or '边界拦截'}："
                f"{guidance.get('reason') or decision.reasoning}"
            )
        elif decision.primary_route == "out_of_scope":
            action = "unsupported"
            state = "refused"
            cap_eff = "boundary_guard"
            guard_status = "refused_boundary"
            answer = f"[V1 离线模拟委托] 该请求超出电商经营与知识检索范围：{decision.reasoning}"
        elif decision.primary_route == "knowledge_only":
            action = "knowledge"
            state = "succeeded"
            cap_eff = "knowledge"
            guard_status = "passed"
            answer = (
                f"[V1 离线模拟委托] 已由 V1 离线模拟知识通道受理（未连接真实 RAGFlow/LLM）。"
                f"路由结论：{decision.router_layer} / {decision.reasoning}"
            )
        else:
            action = "commerce" if decision.metric_code else "mixed"
            state = "succeeded"
            cap_eff = "commerce" if decision.metric_code else "supervisor"
            guard_status = "passed"
            metric_note = f"命中指标 {decision.metric_code}" if decision.metric_code else "进入多能力路由"
            answer = (
                f"[V1 离线模拟委托] 已由 V1 离线模拟基线受理（未连接真实 Doris/RAGFlow/LLM）。"
                f"路由结果：{metric_note}（route={decision.primary_route}）。"
            )

        turn_index = self._record_turn(
            conv,
            query.strip(),
            decision.effective_query,
            action,
            state,
            {"v1_offline_simulated": True, "intent": decision.to_dict()},
        )

        return {
            "conversation_id": conv,
            "thread_id": tid,
            "turn_id": turn_id,
            "mode": mode,
            "action": action,
            "state": state,
            "capability_effective": cap_eff,
            "answer": answer,
            "routed": {
                "primary_route": decision.primary_route,
                "router_layer": decision.router_layer,
                "metric_code": decision.metric_code,
                "unsupported_dimensions": decision.unsupported_dimensions,
                "v1_offline_simulated": True,
            },
            "context": {
                "turn_index": turn_index,
                "raw_question": query.strip(),
                "resolved_question": decision.effective_query,
                "action": action,
            },
            "guard": {
                "status": guard_status,
                "verify": {"ok": guard_status == "passed", "problems": []},
                "numbers_rows": 0,
                "unavailable": [],
            },
            "bundle": {
                "namespace": requested or "offline_v1_baseline",
                "pin_sha256": "offline_simulated",
                "seq": 0,
                "persisted": False,
                "requested_ignored": False,
            },
            "v1_offline_simulated": True,
        }

    def thread_status(self, thread_id: str) -> dict[str, Any]:
        conv, _ = self.resolve_conversation(thread_id)
        return {"thread_id": thread_id, "conversation_id": conv, "mode": "offline_v1_baseline"}

    def task_status(self, task_id: str) -> dict[str, Any]:
        return {"task_id": task_id, "state": "not_found", "v1_offline_simulated": True}

    def cancel_task(self, task_id: str) -> dict[str, Any]:
        return {"task_id": task_id, "cancelled": False, "v1_offline_simulated": True}

    def health(self) -> dict[str, Any]:
        return {
            "status": "ok",
            "mode": "offline_v1_baseline",
            "pid": os.getpid(),
            "process_count": 1,
            "workers": 1,
            "active_tasks": 0,
        }

    def shutdown(self) -> None:
        return None
