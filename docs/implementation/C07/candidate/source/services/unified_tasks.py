# -*- coding: utf-8 -*-
"""U1-01 会话独占统一任务空间（所有权：services/unified_tasks.py，新文件）。

职责（U1-01 阶段任务书）：
- 每conversation独占持久 TaskStore/EventStore/AtomicStore：namespace=构造期专属
  SQLite 路径（agent.unified.contract.conversation_*_db_path），会话生命周期/重启
  不变，绝不 per-turn 换库/加 nonce 绕过同题去重；
- 去重唯一权威=现有 TaskStore.create_or_reuse（库内三步语义零改动：crid 别名→旧列
  →规范化问句；任意状态同会话复用）；本模块不另起第二套去重判断；
- 父子五类ID映射（conversation_id/turn_id/parent_task_id/child_task_id/
  capability_call_id）持久于同 _system 下独立 links 库；全部任务访问先查会话归属；
- 重启恢复：构造期 queued/running → interrupted（atomic.mark_interrupted 单事务，
  不自动重放任何业务；awaiting_clarification 保留挂起语义不动）。

不改冻结件：TaskStore/EventStore/AtomicStore/CommerceWorker/production_runner_v3
及旧 M5 库（仅并存，不迁移/不借用旧行）。
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO / "services"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from commerce_events import EventStore  # noqa: E402
from commerce_tasks import TaskStore, now_utc  # noqa: E402
from commerce_tx import AtomicStore  # noqa: E402
from commerce_worker import ANALYSIS_CHAIN  # noqa: E402

from agent.unified.contract import (  # noqa: E402
    TaskState,
    conversation_events_db_path,
    conversation_tasks_db_path,
    normalize_resolved_question,
    validate_conversation_id,
    validate_id,
)

LINKS_DB_NAME = "unified_links.sqlite"
BUSY_TIMEOUT_MS = 5000


class TaskNotInConversation(Exception):
    """任务不属于目标 conversation（跨会话访问拒绝；ID 可追溯性守卫）。"""


def canonical_request_hash(resolved_question: str, body_extra: dict | None) -> str:
    """请求体哈希（仅作 create_or_reuse 的 body_hash 入参；非第二套去重判断）。"""
    body = {"resolved_question": normalize_resolved_question(resolved_question),
            "extra": body_extra or {}}
    raw = json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class UnifiedTaskSpace:
    """一个 conversation 的持久任务/事件/映射面（线程安全：底层 store 每操作独立连接）。"""

    def __init__(self, conversations_root: str | Path, conversation_id: str, *,
                 recover: bool = True):
        self.root = Path(conversations_root)
        self.conversation_id = validate_conversation_id(conversation_id)
        # 构造期定死路径；会话生命周期+重启不变（R2-N1/任务书）
        self.tasks_db = conversation_tasks_db_path(self.root, self.conversation_id)
        self.events_db = conversation_events_db_path(self.root, self.conversation_id)
        self.tasks = TaskStore(self.tasks_db)
        self.events = EventStore(self.events_db)
        # AtomicStore ATTACH 的事件库=同一 _system 下 commerce_events.sqlite
        # （实际约定路径；杜绝曾出现的 ev.sqlite 与 commerce_events.sqlite 不匹配）
        self.atomic = AtomicStore(self.tasks_db, self.events_db)
        self.output_root = self.root / self.conversation_id / "tasks"
        self.links_db = self.tasks_db.parent / LINKS_DB_NAME
        self._init_links()
        self.interrupted_on_recover: list[str] = self._recover() if recover else []

    # ---- links（父子映射；独立小库，不触碰冻结 TaskStore schema） ----
    def _init_links(self) -> None:
        self.links_db.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.links_db), timeout=BUSY_TIMEOUT_MS / 1000,
                                isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
            conn.execute("""CREATE TABLE IF NOT EXISTS unified_capability_calls (
                capability_call_id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                turn_id TEXT NOT NULL,
                parent_task_id TEXT NOT NULL,
                child_task_id TEXT NOT NULL,
                capability TEXT NOT NULL,
                user_utterance TEXT NOT NULL,
                resolved_question TEXT NOT NULL,
                body_hash TEXT NOT NULL,
                dedup_key TEXT NOT NULL,
                store_outcome TEXT NOT NULL,
                created_at_utc TEXT NOT NULL)""")
            conn.execute("""CREATE INDEX IF NOT EXISTS ix_links_child
                             ON unified_capability_calls(child_task_id)""")
        finally:
            conn.close()

    def register_capability_call(self, *, turn_id: str, parent_task_id: str,
                                  capability_call_id: str, capability: str,
                                  user_utterance: str, resolved_question: str,
                                  body_hash: str, dedup_key: str, child_task_id: str,
                                  store_outcome: str) -> None:
        validate_id("turn_id", turn_id)
        validate_id("parent_task_id", parent_task_id)
        validate_id("capability_call_id", capability_call_id)
        conn = sqlite3.connect(str(self.links_db), timeout=BUSY_TIMEOUT_MS / 1000,
                                isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                "INSERT INTO unified_capability_calls(capability_call_id, conversation_id,"
                " turn_id, parent_task_id, child_task_id, capability, user_utterance,"
                " resolved_question, body_hash, dedup_key, store_outcome, created_at_utc)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (capability_call_id, self.conversation_id, turn_id, parent_task_id,
                  child_task_id, capability, user_utterance,
                  normalize_resolved_question(resolved_question), body_hash, dedup_key,
                  store_outcome, now_utc()))
            conn.execute("COMMIT")
        finally:
            conn.close()

    # ---- 会话归属守卫（所有任务访问先检查） ----
    def require_owned(self, child_task_id: str):
        conn = sqlite3.connect(str(self.links_db), timeout=BUSY_TIMEOUT_MS / 1000,
                                isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
            call = conn.execute(
                "SELECT * FROM unified_capability_calls WHERE child_task_id=?"
                " AND conversation_id=? ORDER BY created_at_utc LIMIT 1",
                (child_task_id, self.conversation_id)).fetchone()
            call = dict(call) if call is not None else None
        finally:
            conn.close()
        row = self.tasks.get(child_task_id)
        if call is None or row is None:
            raise TaskNotInConversation(
                f"task {child_task_id!r} not owned by conversation {self.conversation_id!r}")
        return call, row

    def call_rows_for(self, child_task_id: str) -> list[dict]:
        conn = sqlite3.connect(str(self.links_db), timeout=BUSY_TIMEOUT_MS / 1000,
                                isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
            rows = conn.execute(
                "SELECT * FROM unified_capability_calls WHERE child_task_id=?"
                " AND conversation_id=? ORDER BY created_at_utc",
                (child_task_id, self.conversation_id)).fetchall()
        finally:
            conn.close()
        return [dict(r) for r in rows]

    def _task_artifact(self, task_id: str, ref: str | None, names: tuple[str, ...]) -> bytes | None:
        if not ref:
            return None
        try:
            root = self.output_root.resolve()
            task_dir = root / task_id
            candidate = Path(ref)
            path = candidate.resolve()
            if (task_dir.resolve() != task_dir or candidate.is_symlink()
                    or path.parent != task_dir or path.name not in names):
                return None
            return path.read_bytes()
        except (OSError, RuntimeError, ValueError):
            return None

    def verified_result_ref(self, child_task_id: str) -> dict:
        call, row = self.require_owned(child_task_id)
        state = row["state"]
        result_ref = row["result_ref"]
        data = self._task_artifact(child_task_id, result_ref, ("report.json", "plan.json", "decision.json"))
        report_sha = hashlib.sha256(data).hexdigest() if data is not None else None
        is_analysis = row["chain"] == ANALYSIS_CHAIN
        if is_analysis and state in (TaskState.SUCCEEDED, TaskState.AWAITING_CLARIFICATION):
            if report_sha != row["plan_fingerprint"]:
                report_sha = None
        if report_sha is None:
            result_ref = None
        out = {"child_task_id": child_task_id,
               "conversation_id": self.conversation_id,
               "parent_task_id": call["parent_task_id"],
               "turn_id": call["turn_id"],
               "capability_call_id": call["capability_call_id"],
               "capability": call["capability"],
               "state": state,
               "result_ref": result_ref,
               "report_sha256": report_sha,
               "error_code": row["error_code"],
               "verified": bool(state == TaskState.SUCCEEDED and report_sha is not None)}
        if state == TaskState.AWAITING_CLARIFICATION:
            clar = {"code": row["error_code"] or "AWAITING_CLARIFICATION",
                    "message": row["error_message_masked"] or "",
                    "deferred_question": call["resolved_question"]}
            if is_analysis and report_sha and row["plan_ref"] == result_ref:
                try:
                    doc = json.loads(data)
                except (UnicodeError, ValueError):
                    doc = None
                if isinstance(doc, dict) and doc.get("chain") == ANALYSIS_CHAIN:
                    clar["chain"] = ANALYSIS_CHAIN
                    if doc.get("tool"):
                        clar["tool"] = doc["tool"]
            out["clarification"] = clar
        return out

    # ---- 重启恢复（queued/running → interrupted；不重放；awaiting 不动） ----
    def _recover(self) -> list[str]:
        marked: list[str] = []
        for tid in self.tasks.list_unfinished_ids():
            seq_seed = f"{tid}:task_interrupted:unified_restart:{now_utc()}"
            event = {"contract": "commerce_m5/task_event@1",
                     "event_id": "ce_" + hashlib.sha256(seq_seed.encode()).hexdigest()[:16],
                     "task_id": tid, "ts_utc": now_utc(), "node": "lifecycle",
                     "type": "task_interrupted"}
            if self.atomic.mark_interrupted(
                    tid, event,
                    note_masked="unified restart：遗留 queued/running 显式 interrupted"
                                "（不自动重放业务；completed上下文续接属U1-03）"):
                marked.append(tid)
        return marked
