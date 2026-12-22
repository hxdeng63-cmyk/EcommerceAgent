# -*- coding: utf-8 -*-
"""M5-05 commerce 事件存储（所有权：services/commerce_events.py，新文件）。

00 commerce_m5/task_event@1 事件面：
- 独立 SQLite 命名空间（不与遗留聊天 checkpoint/任务表混用）；
- 每操作独立连接（不跨线程共享连接对象）+ WAL + busy_timeout（preflight 1/4 实测设计）；
- 写事务一律 BEGIN IMMEDIATE，seq 在写事务内 MAX+1 取号 + UNIQUE(task_id,seq) 兜底
  （preflight 4：并发写者 seq 无重号无空洞）；
- 回放统一 WHERE task_id=? AND seq>? ORDER BY seq（preflight 5：前缀可丢弃、序不可变）。
仅存 00 契约投影事件；04 全量 trace 由 worker 落盘 artifact（不入本库）。
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path

_BUSY_TIMEOUT_MS = 5000
_RETRY_MAX = 3


class EventStore:
    """per-task 严格单调事件流（持久；崩溃重开可读）。"""

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_lock = threading.Lock()
        conn = self._conn()
        try:  # sqlite3.Connection 的 with 只管事务，不关连接——显式关闭
            # ROOT-M5-05-TERMINAL-EVENT-ATOMIC：跨库原子要求非 WAL（与 tasks 库同步迁移；
            # DELETE 模式持久，兼容 turn3 既有 WAL 库——转换自动 checkpoint 合并不丢数据）
            conn.execute("PRAGMA journal_mode=DELETE")
            conn.execute("""CREATE TABLE IF NOT EXISTS commerce_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id TEXT NOT NULL,
                seq INTEGER NOT NULL,
                etype TEXT NOT NULL,
                node TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                created_at_utc TEXT NOT NULL,
                UNIQUE(task_id, seq))""")
        finally:
            conn.close()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=_BUSY_TIMEOUT_MS / 1000,
                                isolation_level=None, check_same_thread=False)
        conn.execute(f"PRAGMA busy_timeout={_BUSY_TIMEOUT_MS}")
        conn.execute("PRAGMA synchronous=NORMAL")
        return conn

    def append(self, task_id: str, event: dict, *, now_utc: str | None = None) -> int:
        """00 投影事件入库：事务内取号 MAX+1；UNIQUE 冲突则重读重试（有界）。
        event 须已含 contract/event_id/task_id/node/type（seq 由本层赋值）。"""
        payload = dict(event)
        payload.pop("seq", None)
        etype = str(payload.get("type") or "")
        node = str(payload.get("node") or "")
        ts = now_utc or time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
        for attempt in range(_RETRY_MAX):
            conn = self._conn()
            try:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    row = conn.execute(
                        "SELECT COALESCE(MAX(seq),0)+1 FROM commerce_events WHERE task_id=?",
                        (task_id,)).fetchone()
                    seq = int(row[0])
                    conn.execute(
                        "INSERT INTO commerce_events(task_id, seq, etype, node, payload_json,"
                        " created_at_utc) VALUES(?,?,?,?,?,?)",
                        (task_id, seq, etype, node,
                          json.dumps(payload, ensure_ascii=False), ts))
                    conn.execute("COMMIT")
                    return seq
                except sqlite3.IntegrityError:
                    conn.execute("ROLLBACK")  # 并发取号竞态：重读重试（有界）
            finally:
                conn.close()
        raise RuntimeError("event_append_retry_exhausted")

    def query(self, task_id: str, after_seq: int = 0, limit: int = 200) -> list[dict]:
        conn = self._conn()
        try:
            rows = conn.execute(
                "SELECT seq, payload_json FROM commerce_events WHERE task_id=? AND seq>? "
                "ORDER BY seq LIMIT ?", (task_id, int(after_seq), int(limit))).fetchall()
        finally:
            conn.close()
        out = []
        for seq, pj in rows:
            ev = json.loads(pj)
            ev["seq"] = int(seq)
            out.append(ev)
        return out

    def last_seq(self, task_id: str) -> int:
        conn = self._conn()
        try:
            row = conn.execute("SELECT COALESCE(MAX(seq),0) FROM commerce_events "
                                "WHERE task_id=?", (task_id,)).fetchone()
        finally:
            conn.close()
        return int(row[0])

    def count(self, task_id: str) -> int:
        conn = self._conn()
        try:
            row = conn.execute("SELECT COUNT(*) FROM commerce_events WHERE task_id=?",
                                (task_id,)).fetchone()
        finally:
            conn.close()
        return int(row[0])
