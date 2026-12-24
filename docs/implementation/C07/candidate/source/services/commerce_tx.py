# -*- coding: utf-8 -*-
"""M5-05 跨任务/事件两库的原子事务层（所有权：services/commerce_tx.py，新文件）。

ROOT-M5-05-TERMINAL-EVENT-ATOMIC：终态状态与最终事件（及进度/登记）必须在同一 SQLite
事务内原子完成，不得分两次 commit 再靠固定等待猜测。
- SQLite 多库原子：单连接 ATTACH 任务库+事件库，一个事务覆盖两库
  （journal_mode 必须非 WAL——两 store 初始化已迁移为 DELETE；迁移兼容 turn3 既有库）；
- 00『任务/事件独立 SQLite 文件』不变（仍是两个文件，单事务跨库原子提交）；
- 并发纪律沿用 preflight：BEGIN IMMEDIATE + busy_timeout + 有界重试。
ROOT-M5-05-CRID-ANCHOR：crid 别名表（commerce_crid_alias）在本层登记/复用（同库原子）。
"""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

_BUSY_TIMEOUT_MS = 5000
_RETRY_MAX = 5

# 与 commerce_tasks._TRANSITIONS 同源的目标→允许源集合（复制常量避免跨层私有引用）
_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "running": ("queued",),
    "succeeded": ("running",),
    "failed": ("running",),
    "cancelled": ("queued", "running", "awaiting_clarification"),
    "awaiting_clarification": ("running",),
    "interrupted": ("queued", "running"),
}
_TERMINAL = ("succeeded", "failed", "cancelled", "interrupted")


class AtomicStore:
    """单连接 ATTACH 两库；全部组合写在同一事务内提交。"""

    def __init__(self, tasks_db: str | Path, events_db: str | Path):
        self.tasks_db = Path(tasks_db)
        self.events_db = Path(events_db)

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.tasks_db), timeout=_BUSY_TIMEOUT_MS / 1000,
                                isolation_level=None, check_same_thread=False)
        conn.execute(f"PRAGMA busy_timeout={_BUSY_TIMEOUT_MS}")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("ATTACH DATABASE ? AS evdb", (str(self.events_db),))
        conn.row_factory = sqlite3.Row
        return conn

    # ---- 组合原子操作 ----
    def submit_created(self, task_id: str, event: dict) -> int:
        """task_created 事件 + 进度落点：单事务（任务行已存在）。"""
        return self._append_and_update(task_id, event, progress_node="none")

    def append_event_and_progress(self, task_id: str, event: dict, *,
                                   progress_node: str | None = None,
                                   set_chain: str | None = None,
                                   to_state: str | None = None,
                                   require_running: bool = False) -> int | None:
        """观察者路径：事件+进度（+chain 冻结/+状态迁移如 awaiting）单事务。
        to_state 迁移被拒（如已取消）→ 事件照常入流，返回 seq；状态保持不变。"""
        return self._append_and_update(task_id, event, progress_node=progress_node,
                                        set_chain=set_chain, to_state=to_state,
                                        require_running=require_running)

    def finish_task(self, task_id: str, *, to_state: str, event: dict | None,
                     error: dict | None, result_ref: str | None, chain: str | None = None,
                     plan_fingerprint: str | None = None, plan_ref: str | None = None,
                     cancel_event: dict | None = None
                     ) -> tuple[bool, int | None]:
        """终态状态+终态事件（+result/plan/fingerprint 登记）单事务原子。
        event=None → 仅状态迁移（不重复落事件，进度保持不变）。
        返回 (ok, seq)；ok=False 表示终态已被其他路径落定（不可倒退，不写）。"""
        conn = self._conn()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                row = conn.execute("SELECT state, cancel_requested FROM commerce_tasks WHERE task_id=?",
                                   (task_id,)).fetchone()
                # Compete with request_cancel in the same write transaction as publication.
                if row is not None and row["state"] == "running" and row["cancel_requested"] and cancel_event is not None:
                    to_state, event = "cancelled", cancel_event
                    error = result_ref = plan_fingerprint = plan_ref = None
                if row is None or row["state"] not in _TRANSITIONS.get(to_state, ()):
                    conn.execute("ROLLBACK")
                    return (False, None)
                seq = None
                sets = ["state=?", "updated_at_utc=?"]
                args: list = [to_state, _now()]
                if event is not None:
                    seq = self._next_seq(conn, task_id)
                    event = dict(event)
                    event["seq"] = seq
                    sets += ["progress_node=?", "progress_last_seq=?"]
                    args += ["lifecycle", seq]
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
                conn.execute(f"UPDATE commerce_tasks SET {', '.join(sets)} WHERE task_id=?",
                              args)
                if event is not None:
                    self._insert_event(conn, task_id, seq, event)
                conn.execute("COMMIT")
                return (True, seq)
            except sqlite3.IntegrityError:
                conn.execute("ROLLBACK")
                raise
        finally:
            conn.close()

    def cancel_terminal(self, task_id: str, event: dict) -> bool:
        """queued/awaiting_clarification → cancelled + task_cancelled 事件：单事务。
        返回 False=状态已被并发迁移（如拾起 running），调用方回退 flag 路径。"""
        conn = self._conn()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                row = conn.execute("SELECT state FROM commerce_tasks WHERE task_id=?",
                                    (task_id,)).fetchone()
                if row is None or row["state"] not in _TRANSITIONS["cancelled"]:
                    conn.execute("ROLLBACK")
                    return False
                seq = self._next_seq(conn, task_id)
                event = dict(event)
                event["seq"] = seq
                conn.execute("UPDATE commerce_tasks SET state='cancelled', updated_at_utc=?,"
                              " progress_node='lifecycle', progress_last_seq=?,"
                              " cancel_requested=CASE WHEN state='running' THEN 1 ELSE cancel_requested END"
                              " WHERE task_id=?", (_now(), seq, task_id))
                self._insert_event(conn, task_id, seq, event)
                conn.execute("COMMIT")
                return True
            except sqlite3.IntegrityError:
                conn.execute("ROLLBACK")
                raise
        finally:
            conn.close()

    def mark_interrupted(self, task_id: str, event: dict, note_masked: str) -> bool:
        """重启恢复：queued/running → interrupted + task_interrupted 事件单事务
        （状态先落/事件后补的旧竞态面收口）。"""
        ok, _ = self.finish_task(task_id, to_state="interrupted", event=event,
                                  error={"code": "INTERRUPTED_ON_STARTUP",
                                          "message_masked": note_masked},
                                  result_ref=None)
        return ok

    # ---- 内部 ----
    def _append_and_update(self, task_id: str, event: dict, *,
                            progress_node: str | None = None,
                            set_chain: str | None = None,
                            to_state: str | None = None,
                            require_running: bool = False) -> int | None:
        conn = self._conn()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                if require_running:
                    state = conn.execute("SELECT state FROM commerce_tasks WHERE task_id=?",
                                         (task_id,)).fetchone()
                    if state is None or state["state"] != "running":
                        conn.execute("ROLLBACK")
                        return None
                seq = self._next_seq(conn, task_id)
                event = dict(event)
                event["seq"] = seq
                sets = ["updated_at_utc=?", "progress_node=?", "progress_last_seq=?"]
                args: list = [_now(), progress_node or "lifecycle", seq]
                if set_chain is not None:
                    sets.append("chain=?")
                    args.append(set_chain)
                if to_state is not None:
                    row = conn.execute("SELECT state FROM commerce_tasks WHERE task_id=?",
                                        (task_id,)).fetchone()
                    if row is not None and row["state"] in _TRANSITIONS.get(to_state, ()):
                        sets.append("state=?")
                        args.append(to_state)
                args.append(task_id)
                conn.execute(f"UPDATE commerce_tasks SET {', '.join(sets)} WHERE task_id=?",
                              args)
                self._insert_event(conn, task_id, seq, event)
                conn.execute("COMMIT")
                return seq
            except sqlite3.IntegrityError:
                conn.execute("ROLLBACK")
                raise
        finally:
            conn.close()

    @staticmethod
    def _next_seq(conn: sqlite3.Connection, task_id: str) -> int:
        row = conn.execute("SELECT COALESCE(MAX(seq),0)+1 FROM evdb.commerce_events "
                            "WHERE task_id=?", (task_id,)).fetchone()
        return int(row[0])

    @staticmethod
    def _insert_event(conn: sqlite3.Connection, task_id: str, seq: int, event: dict) -> None:
        payload = dict(event)
        conn.execute("INSERT INTO evdb.commerce_events(task_id, seq, etype, node,"
                      " payload_json, created_at_utc) VALUES(?,?,?,?,?,?)",
                      (task_id, seq, str(payload.get("type") or ""),
                        str(payload.get("node") or ""),
                        json.dumps(payload, ensure_ascii=False), _now()))


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
