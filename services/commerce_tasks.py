# -*- coding: utf-8 -*-
"""M5-05 commerce 任务存储（所有权：services/commerce_tasks.py，新文件）。

00 commerce_m5/task_event@1 任务面（task_schema 逐字段一致；DTO 不增删字段）：
- 独立 SQLite 命名空间；每操作独立连接 + WAL + busy_timeout + BEGIN IMMEDIATE；
- 幂等：client_request_id UNIQUE 锚（同键同 body_hash 返回原任务；同键异 body 显式冲突），
  同规范化输入（question 归一哈希）存在 queued/running 活跃任务 → 返回原任务不重复启动；
- 状态机（00 state 枚举；终态不可倒退）：
  queued → running|cancelled|interrupted
  running → succeeded|failed|cancelled|awaiting_clarification|interrupted
  awaiting_clarification → cancelled|interrupted
- 重启恢复：启动时 queued/running → interrupted（显式规则；不自动重放任何业务）。
chain 语义：queued/Planner 未识别期间 running/非执行终态允许 null（00 x-chain-null-rules）。
"""
from __future__ import annotations

import hashlib
import re
import sqlite3
import time
import uuid
from pathlib import Path

_BUSY_TIMEOUT_MS = 5000

ACTIVE_STATES = ("queued", "running")
SUSPENDED_STATES = ("awaiting_clarification",)
TERMINAL_STATES = ("succeeded", "failed", "cancelled", "interrupted")

# 状态机允许迁移（键=目标状态，值=允许的源状态集合；终态不可为源、不可倒退）
_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "running": ("queued",),
    "succeeded": ("running",),
    "failed": ("running",),
    "cancelled": ("queued", "running", "awaiting_clarification"),
    "awaiting_clarification": ("running",),
    "interrupted": ("queued", "running"),
}
# 终态集合（任何迁移不得以终态为源）
_TERMINAL = ("succeeded", "failed", "cancelled", "interrupted")

ARTIFACT_WHITELIST = {
    "plan.json": "application/json",
    "decision.json": "application/json",
    "events.json": "application/json",
    "trace.json": "application/json",
    "report.json": "application/json",
    "charts.json": "application/json",
    "checkpoint_reopen.json": "application/json",
    "report.md": "text/markdown; charset=utf-8",
    "graph_structure.json": "application/json",
}
_ARTIFACT_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


class TaskIdInvalid(Exception):
    pass


class ClientRequestIdConflict(Exception):
    """同 client_request_id 但请求体不同（00 幂等语义：显式冲突，不静默覆盖）。"""

    def __init__(self, task_id: str):
        super().__init__(task_id)
        self.task_id = task_id


def normalize_question(question_raw: str) -> str:
    """规范化输入：strip（00『同规范化输入』幂等键；不过度改写用户原文）。"""
    return (question_raw or "").strip()


def norm_hash(question_raw: str) -> str:
    return hashlib.sha256(normalize_question(question_raw).encode("utf-8")).hexdigest()


def now_utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())


def new_task_id() -> str:
    return "ct_" + uuid.uuid4().hex[:16]


class TaskStore:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = self._conn()
        try:  # sqlite3.Connection 的 with 只管事务，不关连接——显式关闭
            # ROOT-M5-05-TERMINAL-EVENT-ATOMIC：跨库原子事务要求非 WAL
            # （SQLite 多库原子提交约束）；DELETE 模式持久迁移，兼容 turn3 既有 WAL 库
            # （转换时自动 checkpoint 合并 -wal，不丢数据）。
            conn.execute("PRAGMA journal_mode=DELETE")
            conn.execute("""CREATE TABLE IF NOT EXISTS commerce_tasks (
                task_id TEXT PRIMARY KEY,
                question_raw TEXT NOT NULL,
                question_norm_hash TEXT NOT NULL,
                client_request_id TEXT UNIQUE,
                body_hash TEXT NOT NULL,
                chain TEXT,
                state TEXT NOT NULL,
                plan_fingerprint TEXT,
                plan_ref TEXT,
                result_ref TEXT,
                progress_node TEXT NOT NULL DEFAULT 'none',
                progress_last_seq INTEGER NOT NULL DEFAULT 0,
                error_code TEXT,
                error_message_masked TEXT,
                cancel_requested INTEGER NOT NULL DEFAULT 0,
                created_at_utc TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL)""")
            conn.execute("""CREATE INDEX IF NOT EXISTS ix_tasks_norm_active
                             ON commerce_tasks(question_norm_hash, state)""")
            # ROOT-M5-05-CRID-ANCHOR：crid→首次 body_hash→task 绑定别名表
            # （dedup_existing 等被接受请求同样原子登记；tasks.client_request_id 列保留
            #   兼容 turn3 既有数据，查找顺序=别名→旧列）
            conn.execute("""CREATE TABLE IF NOT EXISTS commerce_crid_alias (
                crid TEXT PRIMARY KEY,
                task_id TEXT NOT NULL,
                body_hash TEXT NOT NULL,
                created_at_utc TEXT NOT NULL)""")
        finally:
            conn.close()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=_BUSY_TIMEOUT_MS / 1000,
                                isolation_level=None, check_same_thread=False)
        conn.execute(f"PRAGMA busy_timeout={_BUSY_TIMEOUT_MS}")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.row_factory = sqlite3.Row
        return conn

    # ---- 创建（幂等；并发竞态由事务+UNIQUE 解决） ----
    def create_or_reuse(self, question_raw: str, *, body_hash: str,
                         client_request_id: str | None = None,
                         task_id: str | None = None) -> dict:
        """返回 {"outcome": created|client_request_id_replay|dedup_existing, "row": row}。
        ClientRequestIdConflict 由调用方映射 409。
        ROOT-M5-05-CRID-ANCHOR：任何被接受请求（含 dedup_existing）都在同一
        BEGIN IMMEDIATE 事务内原子持久化 crid→首次 body_hash→task 绑定
        （别名表+旧列双写/双查）；同 crid 同 body 恒复用、异 body 恒 409；
        不覆盖既有绑定、不克隆重复任务。"""
        nh = norm_hash(question_raw)
        ts = now_utc()
        tid = task_id or new_task_id()
        for attempt in range(5):
            conn = self._conn()
            try:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    # ---- 1) 别名表锚（新面；优先） ----
                    if client_request_id:
                        arow = conn.execute(
                            "SELECT * FROM commerce_crid_alias WHERE crid=?",
                            (client_request_id,)).fetchone()
                        if arow is not None:
                            if arow["body_hash"] == body_hash:
                                task = conn.execute(
                                    "SELECT * FROM commerce_tasks WHERE task_id=?",
                                    (arow["task_id"],)).fetchone()
                                conn.execute("COMMIT")
                                return {"outcome": "client_request_id_replay", "row": task}
                            conn.execute("ROLLBACK")
                            raise ClientRequestIdConflict(arow["task_id"])
                    # ---- 2) 旧列锚（turn3 既有数据兼容） ----
                    if client_request_id:
                        row = conn.execute(
                            "SELECT * FROM commerce_tasks WHERE client_request_id=?",
                            (client_request_id,)).fetchone()
                        if row is not None:
                            if row["body_hash"] == body_hash:
                                conn.execute("COMMIT")
                                return {"outcome": "client_request_id_replay", "row": row}
                            conn.execute("ROLLBACK")
                            raise ClientRequestIdConflict(row["task_id"])
                    # ---- 3) 规范化问句去重（任意状态；00 x-rules）——原子登记锚后返回 ----
                    row = conn.execute(
                        "SELECT * FROM commerce_tasks WHERE question_norm_hash=? "
                        "ORDER BY created_at_utc LIMIT 1",
                        (nh,)).fetchone()
                    if row is not None:
                        if client_request_id:
                            conn.execute(
                                "INSERT INTO commerce_crid_alias(crid, task_id, body_hash,"
                                " created_at_utc) VALUES(?,?,?,?)",
                                (client_request_id, row["task_id"], body_hash, ts))
                        conn.execute("COMMIT")
                        return {"outcome": "dedup_existing", "row": row}
                    # ---- 4) 新建：任务行 + 别名行同事务原子 ----
                    conn.execute(
                        "INSERT INTO commerce_tasks(task_id, question_raw,"
                        " question_norm_hash, client_request_id, body_hash, chain, state,"
                        " created_at_utc, updated_at_utc)"
                        " VALUES(?,?,?,?,?,?,'queued',?,?)",
                        (tid, question_raw, nh, client_request_id, body_hash, None, ts, ts))
                    if client_request_id:
                        conn.execute(
                            "INSERT INTO commerce_crid_alias(crid, task_id, body_hash,"
                            " created_at_utc) VALUES(?,?,?,?)",
                            (client_request_id, tid, body_hash, ts))
                    conn.execute("COMMIT")
                except sqlite3.IntegrityError:
                    conn.execute("ROLLBACK")  # 并发同 crid/同 norm 竞态：重读按幂等语义判定
                    continue
                return {"outcome": "created", "row": self.get(tid)}
            finally:
                conn.close()
        raise RuntimeError("task_create_retry_exhausted")

    # ---- 读取 ----
    def get(self, task_id: str):
        conn = self._conn()
        try:
            return conn.execute("SELECT * FROM commerce_tasks WHERE task_id=?",
                                 (task_id,)).fetchone()
        finally:
            conn.close()

    def find_by_request_id(self, client_request_id: str):
        """别名表优先，旧列兜底（turn3 既有数据兼容）。"""
        conn = self._conn()
        try:
            arow = conn.execute("SELECT task_id FROM commerce_crid_alias WHERE crid=?",
                                 (client_request_id,)).fetchone()
            if arow is not None:
                return conn.execute("SELECT * FROM commerce_tasks WHERE task_id=?",
                                     (arow["task_id"],)).fetchone()
            return conn.execute("SELECT * FROM commerce_tasks WHERE client_request_id=?",
                                 (client_request_id,)).fetchone()
        finally:
            conn.close()

    # ---- 迁移（状态机约束；终态不可倒退） ----
    def transition(self, task_id: str, to_state: str, *, error: dict | None = None,
                    result_ref: str | None = None, chain: str | None = None,
                    plan_fingerprint: str | None = None, plan_ref: str | None = None) -> bool:
        src = _TRANSITIONS.get(to_state)
        if src is None:
            raise ValueError(f"illegal target state: {to_state}")
        conn = self._conn()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT state FROM commerce_tasks WHERE task_id=?",
                                (task_id,)).fetchone()
            if row is None:
                conn.execute("ROLLBACK")
                return False
            if row["state"] not in src:
                conn.execute("ROLLBACK")
                return False  # 已终态/非法迁移：不变更（终态不可倒退）
            sets = ["state=?", "updated_at_utc=?"]
            args: list = [to_state, now_utc()]
            if error is not None:
                sets += ["error_code=?", "error_message_masked=?"]
                args += [str(error.get("code") or "")[:64],
                          str(error.get("message_masked") or "")[:300]]
            if result_ref is not None:
                sets.append("result_ref=?")
                args.append(result_ref)
            if chain is not None:
                sets.append("chain=?")
                args.append(chain)
            if plan_fingerprint is not None:
                sets.append("plan_fingerprint=?")
                args.append(plan_fingerprint)
            if plan_ref is not None:
                sets.append("plan_ref=?")
                args.append(plan_ref)
            args.append(task_id)
            conn.execute(f"UPDATE commerce_tasks SET {', '.join(sets)} WHERE task_id=?", args)
            conn.execute("COMMIT")
            return True
        finally:
            conn.close()

    def list_unfinished_ids(self) -> list[str]:
        """queued/running 任务 id（恢复用；awaiting_clarification 保留挂起语义不动）。"""
        conn = self._conn()
        try:
            rows = conn.execute("SELECT task_id FROM commerce_tasks "
                                 "WHERE state IN ('queued','running')").fetchall()
        finally:
            conn.close()
        return [r["task_id"] for r in rows]

    # ---- 取消（queued/awaiting 终态取消改经 commerce_tx.AtomicStore.cancel_terminal
    #      原子携带事件；此处仅保留 running 标志与终态判定） ----
    def request_cancel(self, task_id: str) -> str:
        """返回 "cancel_requested" | "terminal"。
        running → 置标志（worker 在 04 节点边界生效，事件由 04 观察者流携带）；
        queued/awaiting 的终态取消走 commerce_tx.AtomicStore.cancel_terminal（状态+事件
        单事务原子，ROOT-M5-05-TERMINAL-EVENT-ATOMIC）；终态不可取消。"""
        conn = self._conn()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT state FROM commerce_tasks WHERE task_id=?",
                                (task_id,)).fetchone()
            if row is None:
                conn.execute("ROLLBACK")
                return "not_found"
            st = row["state"]
            if st in _TERMINAL:
                conn.execute("ROLLBACK")
                return "terminal"
            conn.execute("UPDATE commerce_tasks SET cancel_requested=1,"
                          " updated_at_utc=? WHERE task_id=?", (now_utc(), task_id))
            conn.execute("COMMIT")
            return "cancel_requested"
        finally:
            conn.close()

    def is_cancel_requested(self, task_id: str) -> bool:
        conn = self._conn()
        try:
            row = conn.execute("SELECT cancel_requested FROM commerce_tasks WHERE task_id=?",
                                (task_id,)).fetchone()
        finally:
            conn.close()
        return bool(row and row["cancel_requested"])

    # ---- 产物（登记白名单映射；不接受任意 filesystem 路径） ----
    def artifact_path(self, task_output_dir: str | Path, artifact_id: str) -> Path | None:
        """artifact_id → 本任务产物路径；白名单+单段名+存在性三重校验。
        防 ../、绝对路径、跨任务、任意文件。"""
        if not _ARTIFACT_ID_RE.match(artifact_id or ""):
            return None
        if artifact_id not in ARTIFACT_WHITELIST:
            return None
        base = Path(task_output_dir).resolve()
        target = (base / artifact_id)
        try:
            resolved = target.resolve()
        except OSError:
            return None
        if resolved.parent != base or not resolved.is_file():
            return None
        return resolved


def task_dto(row) -> dict:
    """行 → 00 task_schema DTO（逐字段；不增删）。"""
    dto = {"contract": "commerce_m5/task_event@1", "task_id": row["task_id"],
            "chain": row["chain"], "state": row["state"],
            "question_raw": row["question_raw"], "created_at_utc": row["created_at_utc"],
            "updated_at_utc": row["updated_at_utc"],
            "progress": {"node": row["progress_node"], "last_seq": row["progress_last_seq"]}}
    if row["client_request_id"] is not None:
        dto["client_request_id"] = row["client_request_id"]
    if row["plan_fingerprint"] is not None:
        dto["plan_fingerprint"] = row["plan_fingerprint"]
    if row["plan_ref"] is not None:
        dto["plan_ref"] = row["plan_ref"]
    if row["result_ref"] is not None:
        dto["result_ref"] = row["result_ref"]
    if row["error_code"] is not None:
        dto["error"] = {"code": row["error_code"],
                         "message_masked": row["error_message_masked"] or ""}
    return dto
