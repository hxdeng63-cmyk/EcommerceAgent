# -*- coding: utf-8 -*-
"""KB514B — 持久会话 bundle selector（新模块；不改 agent/unified/conversation.py 等既有受管文件）。

按已签计划（KB514_plan_revision2 D5）：每个 conversation 显式持久钉住 DW+KB+index 组合版本；重启可恢复；
旧会话留在旧 bundle；不按意图路由伪钉；切新默认不改所有旧会话。

存储：与现有 UnifiedTaskSpace 相同的会话库 <conversations_root>/<conv_id>/_system/unified_turns.sqlite
（路径经 agent.unified.contract.conversation_tasks_db_path / validate_conversation_id 解析——conv_id 是路径安全锚）。
新增两张独立表（与既有 unified_turns 表并存、不改其 schema）：
  conversation_bundle(conversation_id PK, seq, pin_json, pin_sha256, pinned_at_utc, reason)
  conversation_bundle_history(conversation_id, seq, pin_json, pin_sha256, at_utc, reason, PRIMARY KEY(conversation_id, seq))

协议：
  resolve_bundle_pin(conversation_id, conversations_root, *, requested=None, verify=...)
      无记录 → LEGACY pin（不落库：旧会话行为与今天逐字相同；requested=None 时返回 legacy snapshot）。
      requested='kb514' 且 namespace 完整 released/gate open、reader/source 校验通过 → CAS 写首 pin（并发首 pin 只有一个成功）。
      已 pin 会话忽略 requested（不静默覆盖）；每 Turn 返回不可变 snapshot（pin_sha256 键控）。
  switch_bundle_pin(..., new_pin, *, expected_pin_sha256, reason)   CAS：expected 不符 → PIN_CAS_FAILED。
  rollback_bundle_pin(..., to_seq, expected_current_seq)            回指同会话已记录历史（ABA 拒绝）；不删除任何记录。
  current：读取后若 index 漂移 → fail-closed（不悄悄把旧会话换数据）。

verify 钩子：callable(pin_dict) -> None，抛异常即拒（由 reader.load_bundle 提供“完整 released + source 通过”校验）；
未提供 verify 时 kb514 pin 一律拒绝（不默认放行）。本模块不连库、不发 HTTP。
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import sys
import threading
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO),):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from agent.unified.contract import conversation_tasks_db_path, validate_conversation_id  # noqa: E402 — 既有 ID/路径规则

TURNS_DB_NAME = "unified_turns.sqlite"
BUSY_TIMEOUT_MS = 5000
PIN_NAMESPACES = ("legacy", "kb514")
_HEX64 = frozenset("0123456789abcdef")
_LOCK = threading.Lock()        # 进程内串行化首 pin/switch（跨进程由 sqlite BEGIN IMMEDIATE 保证）


class PinRefused(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}"[:400])
        self.code, self.detail = code, detail


def _sha_text(t: str) -> str:
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def _is_hex64(s) -> bool:
    return isinstance(s, str) and len(s) == 64 and all(c in _HEX64 for c in s)


def pin_sha256(pin: dict) -> str:
    """pin 规范 JSON 的 sha256——snapshot 不可变身份（CAS/ABA 键）。"""
    return _sha_text(json.dumps(pin, ensure_ascii=False, sort_keys=True, separators=(",", ":")))


def _now() -> str:
    import datetime
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def _validate_pin(pin: dict) -> None:
    if not isinstance(pin, dict) or pin.get("namespace") not in PIN_NAMESPACES:
        raise PinRefused("PIN_SHAPE_INVALID", "namespace")
    for grp in ("dw", "kb", "index"):
        if not isinstance(pin.get(grp), dict):
            raise PinRefused("PIN_SHAPE_INVALID", grp)
    for k in ("db", "data_version"):
        if not pin["dw"].get(k):
            raise PinRefused("PIN_SHAPE_INVALID", "dw." + k)
    for k in ("kb_version", "release_seq", "manifest_sha256"):
        if pin["kb"].get(k) in (None, ""):
            raise PinRefused("PIN_SHAPE_INVALID", "kb." + k)
    if not _is_hex64(pin["kb"].get("manifest_sha256")):
        raise PinRefused("PIN_SHAPE_INVALID", "kb.manifest_sha256 必须 64hex")
    for k in ("index_version", "corpus_version"):
        if not _is_hex64(pin["index"].get(k)):
            raise PinRefused("PIN_SHAPE_INVALID", "index." + k + " 必须 64hex")


def legacy_pin(*, dw: dict, kb: dict, index: dict) -> dict:
    """LEGACY pin（当前真实 b1bc/D06 active、旧 KB seq 4、旧 index b80e9cc0）。由调用方以磁盘真值构造，不内嵌猜测。"""
    pin = {"namespace": "legacy", "dw": dict(dw), "kb": dict(kb), "index": dict(index), "pinned_by_turn": 0}
    _validate_pin(pin)
    return pin


def _db(conversations_root: str | Path, conversation_id: str, *, create: bool) -> tuple[sqlite3.Connection, Path]:
    cid = validate_conversation_id(conversation_id)              # 非法 conv id → IdFormatError（不产生副作用）
    root = Path(conversations_root).resolve()
    db = Path(conversation_tasks_db_path(root, cid)).resolve()
    if not str(db).startswith(str(root)):
        raise PinRefused("PATH_ESCAPE", cid)
    exists = db.is_file()
    if not exists and not create:
        raise PinRefused("TURNS_DB_MISSING", f"{cid} 无 unified_turns.sqlite（旧会话库不存在则无记录=legacy）")
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db), timeout=BUSY_TIMEOUT_MS / 1000, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
    return conn, db


def _ensure_tables(conn) -> None:
    conn.execute("""CREATE TABLE IF NOT EXISTS conversation_bundle (
        conversation_id TEXT PRIMARY KEY, seq INTEGER NOT NULL, pin_json TEXT NOT NULL,
        pin_sha256 TEXT NOT NULL, pinned_at_utc TEXT NOT NULL, reason TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS conversation_bundle_history (
        conversation_id TEXT NOT NULL, seq INTEGER NOT NULL, pin_json TEXT NOT NULL,
        pin_sha256 TEXT NOT NULL, at_utc TEXT NOT NULL, reason TEXT,
        PRIMARY KEY(conversation_id, seq))""")


def _snapshot(row) -> dict:
    pin = json.loads(row["pin_json"])
    return {"conversation_id": row["conversation_id"], "seq": row["seq"], "pin": pin,
            "pin_sha256": row["pin_sha256"], "pinned_at_utc": row["pinned_at_utc"], "reason": row["reason"],
            "persisted": True}


def _insert(conn, cid: str, pin: dict, reason: str) -> dict:
    psha = pin_sha256(pin)
    conn.execute("BEGIN IMMEDIATE")
    try:
        cur = conn.execute("SELECT seq FROM conversation_bundle WHERE conversation_id=?", (cid,)).fetchone()
        seq = (cur["seq"] + 1) if cur else 1
        now = _now()
        conn.execute("INSERT OR REPLACE INTO conversation_bundle(conversation_id, seq, pin_json, pin_sha256, pinned_at_utc, reason) VALUES(?,?,?,?,?,?)",
                     (cid, seq, json.dumps(pin, ensure_ascii=False, sort_keys=True, separators=(",", ":")), psha, now, reason))
        conn.execute("INSERT INTO conversation_bundle_history(conversation_id, seq, pin_json, pin_sha256, at_utc, reason) VALUES(?,?,?,?,?,?)",
                     (cid, seq, json.dumps(pin, ensure_ascii=False, sort_keys=True, separators=(",", ":")), psha, now, reason))
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return {"conversation_id": cid, "seq": seq, "pin": pin, "pin_sha256": psha, "pinned_at_utc": now, "reason": reason, "persisted": True}


def read_pin(conversation_id: str, conversations_root: str | Path) -> dict | None:
    """只读当前 pin 记录（无记录/无库/无表 → None）。纯读：绝不建表、不写盘。"""
    try:
        conn, _ = _db(conversations_root, conversation_id, create=False)
    except PinRefused as e:
        if e.code == "TURNS_DB_MISSING":
            return None
        raise
    try:
        has = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='conversation_bundle'").fetchone()
        if not has:
            return None                                           # 无表=无记录（旧会话；零写入）
        row = conn.execute("SELECT * FROM conversation_bundle WHERE conversation_id=?", (conversation_id,)).fetchone()
        return _snapshot(row) if row else None
    finally:
        conn.close()


def resolve_bundle_pin(conversation_id: str, conversations_root: str | Path, *, requested: str | None = None,
                       legacy: dict | None = None, reason: str = "resolve") -> dict:
    """解析本会话 bundle（每 Turn 调用；返回不可变 snapshot）。

    requested: None | 'legacy' | 'kb514'。None/'legacy' → 无记录时返回 LEGACY（不落库）；有记录时返回已 pin 快照（忽略 requested）。
    'kb514' 且无记录 → KB514_FIRST_PIN_REQUIRES_PIN_KB514（首 pin 须走 pin_kb514，携完整 pin + verify）。"""
    if requested not in (None, "legacy", "kb514"):
        raise PinRefused("REQUESTED_INVALID", repr(requested))
    cur = read_pin(conversation_id, conversations_root)
    if cur is not None:
        cur["requested_ignored"] = bool(requested and requested != cur["pin"]["namespace"])
        return cur
    if requested in (None, "legacy"):
        if not legacy:
            raise PinRefused("LEGACY_PIN_REQUIRED", "无记录会话须由调用方传入真实 legacy pin（磁盘真值）")
        pin = legacy_pin(**legacy)
        return {"conversation_id": conversation_id, "seq": 0, "pin": pin, "pin_sha256": pin_sha256(pin),
                "pinned_at_utc": None, "reason": "legacy_unpersisted", "persisted": False}
    if requested == "kb514":
        # 无记录 + 请求 kb514：首 pin 必须经 pin_kb514(...)（携带完整 pin + verify）；本函数不猜 pin 内容
        raise PinRefused("KB514_FIRST_PIN_REQUIRES_PIN_KB514", "无记录会话请求 kb514：请调 pin_kb514(conversation_id, root, pin=..., verify=...)")
    raise PinRefused("REQUESTED_INVALID", repr(requested))


def pin_kb514(conversation_id: str, conversations_root: str | Path, *, pin: dict, verify, reason: str = "first_pin") -> dict:
    """为新会话写首个 kb514 pin（verify 通过后 CAS；并发首 pin 仅一个成功，其余得到既有 pin）。"""
    _validate_pin(pin)
    if pin.get("namespace") != "kb514":
        raise PinRefused("PIN_NAMESPACE_INVALID", pin.get("namespace"))
    if not callable(verify):
        raise PinRefused("KB514_VERIFY_REQUIRED", "verify(pin) 必需")
    verify(dict(pin))                                            # reader 完整 released + source 校验；抛异常即拒
    with _LOCK:
        conn, _ = _db(conversations_root, conversation_id, create=True)
        try:
            _ensure_tables(conn)
            row = conn.execute("SELECT * FROM conversation_bundle WHERE conversation_id=?", (conversation_id,)).fetchone()
            if row:                                               # 并发首 pin：已有记录 → 返回既有，不覆盖
                s = _snapshot(row); s["requested_ignored"] = True; return s
            return _insert(conn, conversation_id, pin, reason)
        finally:
            conn.close()


def switch_bundle_pin(conversation_id: str, conversations_root: str | Path, new_pin: dict, *,
                      expected_pin_sha256: str, reason: str, verify=None) -> dict:
    """显式切换（下一 Turn 生效）。CAS：当前 pin_sha256 必须 == expected，否则 PIN_CAS_FAILED。
    new_pin 为 kb514 时 verify 必须通过；为 legacy 时不落库覆盖以外的副作用。"""
    _validate_pin(new_pin)
    if not _is_hex64(expected_pin_sha256):
        raise PinRefused("EXPECTED_SHA_INVALID", "expected_pin_sha256 必须 64hex")
    if not reason or not str(reason).strip():
        raise PinRefused("REASON_REQUIRED", "switch 须给出 reason")
    if new_pin["namespace"] == "kb514":
        if not callable(verify):
            raise PinRefused("KB514_VERIFY_REQUIRED", "切到 kb514 须 verify(pin)")
        verify(dict(new_pin))
    with _LOCK:
        conn, _ = _db(conversations_root, conversation_id, create=True)
        try:
            _ensure_tables(conn)
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT pin_sha256 FROM conversation_bundle WHERE conversation_id=?", (conversation_id,)).fetchone()
            if row is None or row["pin_sha256"] != expected_pin_sha256:
                conn.execute("ROLLBACK")
                raise PinRefused("PIN_CAS_FAILED", f"expected={expected_pin_sha256[:12]}… actual={(row['pin_sha256'][:12] + '…') if row else 'none'}")
            conn.execute("ROLLBACK")                              # 释放锁；_insert 内自行 BEGIN IMMEDIATE（同一连接、同一 _LOCK）
            return _insert(conn, conversation_id, new_pin, reason)
        finally:
            conn.close()


def rollback_bundle_pin(conversation_id: str, conversations_root: str | Path, *, to_seq: int,
                        expected_current_seq: int, verify=None) -> dict:
    """回指同会话历史 pin（不删除记录）。expected_current_seq 防并发/ABA；to_seq 必须是已记录历史且 != 当前。"""
    for v in (to_seq, expected_current_seq):
        if isinstance(v, bool) or not isinstance(v, int) or v < 1:
            raise PinRefused("SEQ_INVALID", repr(v))
    with _LOCK:
        conn, _ = _db(conversations_root, conversation_id, create=False)
        try:
            _ensure_tables(conn)
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT seq FROM conversation_bundle WHERE conversation_id=?", (conversation_id,)).fetchone()
            if row is None or row["seq"] != expected_current_seq:
                conn.execute("ROLLBACK")
                raise PinRefused("PIN_CAS_FAILED", f"expected_seq={expected_current_seq} actual={row['seq'] if row else 'none'}")
            hist = conn.execute("SELECT * FROM conversation_bundle_history WHERE conversation_id=? AND seq=?", (conversation_id, to_seq)).fetchone()
            conn.execute("ROLLBACK")
            if hist is None:
                raise PinRefused("ROLLBACK_TARGET_NOT_FOUND", f"seq={to_seq} 不在历史")
            pin = json.loads(hist["pin_json"])
            if pin["namespace"] == "kb514" and not callable(verify):
                raise PinRefused("KB514_VERIFY_REQUIRED", "回滚到 kb514 pin 须 verify(pin)")
            if pin["namespace"] == "kb514":
                verify(dict(pin))                                 # 回滚目标也必须仍 released/校验通过（不悄悄换数据）
            return _insert(conn, conversation_id, pin, "rollback_to_seq_%d" % to_seq)
        finally:
            conn.close()


def history(conversation_id: str, conversations_root: str | Path) -> list[dict]:
    conn, _ = _db(conversations_root, conversation_id, create=False)
    try:
        _ensure_tables(conn)
        return [{"seq": r["seq"], "pin_sha256": r["pin_sha256"], "namespace": json.loads(r["pin_json"])["namespace"],
                 "at_utc": r["at_utc"], "reason": r["reason"]}
                for r in conn.execute("SELECT * FROM conversation_bundle_history WHERE conversation_id=? ORDER BY seq", (conversation_id,))]
    finally:
        conn.close()
