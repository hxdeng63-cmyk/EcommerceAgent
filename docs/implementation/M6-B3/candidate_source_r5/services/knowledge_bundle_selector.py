# -*- coding: utf-8 -*-
"""KB514B revision2 — 持久会话 bundle selector（新模块；不改 agent/unified/conversation.py 等既有受管文件）。

按已签计划（KB514_plan_revision2 D5）：每个 conversation 显式持久钉住 DW+KB+index 组合版本；重启可恢复；
旧会话留在旧 bundle；不按意图路由伪钉；切新默认不改所有旧会话。

存储：与现有 UnifiedTaskSpace 相同的会话库 <conversations_root>/<conv_id>/_system/unified_turns.sqlite
（路径经 agent.unified.contract.conversation_tasks_db_path / validate_conversation_id 解析——conv_id 是路径安全锚）。
新增两张独立表（与既有 unified_turns 表并存、不改其 schema）：
  conversation_bundle(conversation_id PK, seq, pin_json, pin_sha256, pinned_at_utc, reason)
  conversation_bundle_history(conversation_id, seq, pin_json, pin_sha256, at_utc, reason, PRIMARY KEY(conversation_id, seq))

revision2（root 首审 BLK-PIN-VERIFY-TUPLE + SQLite CAS 事务间隙）：
  1) 强校验返回值必须被消费：verify 必须返回 dict，且其 dw/kb/index 三组字段与传入 pin **逐项相等**；
     no-op / 返回 None / 返回 True / 缺字段一律 PIN_VERIFY_FAILED。可信回调边界：verify 由进程内产品代码提供
     （CLI/应用绑定 commerce_knowledge_v2.verify_pin_strong），绝不接受 HTTP 请求/外部输入传入的任意函数或路径。
  2) 读回（read_pin / resolve）重验 schema + 规范 hash + tuple：pin_json 与 pin_sha256 不符 → 拒（PIN_STORE_CORRUPT）。
  3) 原子 CAS：switch/rollback/首 pin 在**单个** BEGIN IMMEDIATE…COMMIT 内完成 expected 检查 + seq 分配 + 写 current/history；
     不再 ROLLBACK 释放锁后重开。跨进程由 sqlite 写锁串行化，不依赖进程内 _LOCK。

协议：
  resolve_bundle_pin(conversation_id, conversations_root, *, requested=None, legacy=None)
  pin_kb514(conversation_id, conversations_root, *, pin, verify, reason='first_pin')
  switch_bundle_pin(conversation_id, conversations_root, new_pin, *, expected_pin_sha256, reason, verify=None)
  rollback_bundle_pin(conversation_id, conversations_root, *, to_seq, expected_current_seq, verify=None)
本模块不连库、不发 HTTP。
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
from pathlib import Path

# RC8/NB-3（revision2）：live 原件用 REPO = parents[1] 并把 live 仓库根插入 sys.path 以导入 agent.unified.contract。
# 候选副本**绝不**把 candidate_source 根（或任何目录）插入 sys.path；live 只读契约模块按文件路径 importlib 装载，
# live 仓库根由调用方**显式**传入（kb514_reviews 命名空间之外的行为与 live 原件逐字一致；legacy/kb514 校验未削弱）。
REPO = None   # candidate: no implicit live root


def _bind_live_repo(repo) -> Path:
    """显式绑定 live 仓库根（只读契约模块来源）；调用方未显式给出 → 拒绝（不按本文件位置推断）。"""
    global REPO, conversation_tasks_db_path, validate_conversation_id
    rp = Path(repo).resolve(strict=True)
    if not (rp / "agent" / "unified" / "contract.py").is_file():
        raise PinRefused("LIVE_REPO_INVALID", "agent/unified/contract.py not found under the explicit repo")
    import importlib.util as _ilu
    name = "m6_candidate_agent_unified_contract"
    spec = _ilu.spec_from_file_location(name, str(rp / "agent/unified/contract.py"))
    mod = _ilu.module_from_spec(spec)
    sys.modules[name] = mod                      # dataclass/frozen requires the module be registered under its __name__ before exec
    spec.loader.exec_module(mod)
    conversation_tasks_db_path = mod.conversation_tasks_db_path
    validate_conversation_id = mod.validate_conversation_id
    REPO = rp
    return rp


conversation_tasks_db_path = None
validate_conversation_id = None

TURNS_DB_NAME = "unified_turns.sqlite"
BUSY_TIMEOUT_MS = 5000
# ---- M6-B3 candidate change (A7/A9): third pin namespace for the NEW review-corpus version; legacy/kb514 untouched ----
# 旧会话 pin（legacy / kb514）与 current20 不动。新评论语料版本以独立命名空间 kb514_reviews 显式 pin；pin 带 root authority sha 与
# 候选版本目录，校验经 candidate m4_release.read_version_with_authority（独立于任何可变全局 pointer）。
PIN_NAMESPACES = ("legacy", "kb514", "kb514_reviews")
PIN_GROUPS = {"dw": ("db", "data_version", "parent_manifest_path", "parent_manifest_sha256"),
              "kb": ("namespace", "kb_version", "release_seq", "manifest_sha256"),
              "index": ("index_version", "corpus_version", "dataset_id"),
              # reviews 组：dataset_id 允许 None（服务器分配 ID 在公开 GET 回执前为 pending），以 dataset_name + auth_sha256 + release_dir 约束
              "reviews": ("namespace", "corpus_version", "index_version", "manifest_sha256", "auth_sha256", "dataset_name", "release_dir")}
_REV_NS = "kb514_reviews"


def reviews_pin(*, corpus_version: str, index_version: str, manifest_sha256: str, auth_sha256: str, dataset_name: str, release_dir) -> dict:
    """构造 kb514_reviews pin（候选 API；不写任何会话 DB）。"""
    if not all(_is_hex64(x) for x in (corpus_version, index_version, manifest_sha256, auth_sha256)):
        raise PinRefused("PIN_INVALID", "hex64 fields")
    if not isinstance(dataset_name, str) or not dataset_name:
        raise PinRefused("PIN_INVALID", "dataset_name")
    return {"namespace": _REV_NS, "corpus_version": corpus_version, "index_version": index_version, "manifest_sha256": manifest_sha256,
            "auth_sha256": auth_sha256, "dataset_name": dataset_name, "release_dir": str(release_dir)}


def _validate_reviews_pin(pin: dict) -> None:
    for k in PIN_GROUPS["reviews"]:
        if k not in pin or pin[k] in (None, ""):
            raise PinRefused("PIN_INVALID", f"missing={k}")
    if pin["namespace"] != _REV_NS:
        raise PinRefused("PIN_INVALID", "namespace")
    for k in ("corpus_version", "index_version", "manifest_sha256", "auth_sha256"):
        if not _is_hex64(pin[k]):
            raise PinRefused("PIN_INVALID", k)
_HEX64 = frozenset("0123456789abcdef")


class PinRefused(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}"[:400])
        self.code, self.detail = code, detail


def _sha_text(t: str) -> str:
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def _is_hex64(s) -> bool:
    return isinstance(s, str) and len(s) == 64 and all(c in _HEX64 for c in s)


def pin_sha256(pin: dict) -> str:
    """pin 规范 JSON 的 sha256——snapshot 不可变身份（CAS/ABA/存储一致性键）。"""
    return _sha_text(json.dumps(pin, ensure_ascii=False, sort_keys=True, separators=(",", ":")))


def _now() -> str:
    import datetime
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def _validate_pin(pin: dict) -> None:
    if not isinstance(pin, dict) or pin.get("namespace") not in PIN_NAMESPACES:
        raise PinRefused("PIN_SHAPE_INVALID", "namespace")
    if pin.get("namespace") == _REV_NS:                      # M6-B3 candidate: reviews namespace has its own shape
        _validate_reviews_pin(pin)
        return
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
    if isinstance(pin["kb"].get("release_seq"), bool) or not isinstance(pin["kb"].get("release_seq"), int) or pin["kb"]["release_seq"] < 1:
        raise PinRefused("PIN_SHAPE_INVALID", "kb.release_seq 必须 ≥1 整数")


def legacy_pin(*, dw: dict, kb: dict, index: dict) -> dict:
    """LEGACY pin（当前真实 b1bc/D06 active、旧 KB seq 4、旧 index b80e9cc0）。由调用方以磁盘真值构造，不内嵌猜测。"""
    pin = {"namespace": "legacy", "dw": dict(dw), "kb": dict(kb), "index": dict(index), "pinned_by_turn": 0}
    _validate_pin(pin)
    return pin


def _consume_verify(verify, pin: dict) -> dict:
    """强校验回调的**可信边界**：verify 由进程内产品代码提供（CLI/应用绑定 verify_pin_strong）。
    返回值必须被消费：返回 dict 且 dw/kb/index 三组字段与 pin 逐项相等；否则 PIN_VERIFY_FAILED。
    no-op / None / True / 缺字段 / 抛异常（转 PIN_VERIFY_FAILED 保留 code）一律拒绝。"""
    if not callable(verify):
        raise PinRefused("KB514_VERIFY_REQUIRED", "kb514 pin 须提供进程内产品 verify(pin)（非外部输入）")
    try:
        out = verify(dict(pin))
    except Exception as e:                                       # reader 的 KnowledgeNotReady 等 → 保留原因码
        raise PinRefused("PIN_VERIFY_FAILED", f"{getattr(e, 'code', type(e).__name__)}: {str(getattr(e, 'detail', ''))[:120]}") from None
    if not isinstance(out, dict):                                # no-op（None）/ True 一律拒
        raise PinRefused("PIN_VERIFY_FAILED", f"verify 未返回权威 tuple（type={type(out).__name__}）")
    for grp, keys in PIN_GROUPS.items():
        got = out.get(grp)
        if not isinstance(got, dict):
            raise PinRefused("PIN_VERIFY_FAILED", f"verify 返回缺 {grp} 组")
        for k in keys:
            if k == "namespace":
                continue
            if k not in got:
                raise PinRefused("PIN_VERIFY_FAILED", f"verify 返回缺 {grp}.{k}")
            if got[k] != pin[grp].get(k):
                raise PinRefused("PIN_VERIFY_FAILED", f"{grp}.{k}: pin={str(pin[grp].get(k))[:40]} authority={str(got[k])[:40]}")
    return out


def _db(conversations_root: str | Path, conversation_id: str, *, create: bool) -> tuple[sqlite3.Connection, Path]:
    if validate_conversation_id is None or conversation_tasks_db_path is None:
        raise PinRefused("LIVE_REPO_NOT_BOUND", "call _bind_live_repo(<explicit live repo>) first; candidate never inserts a path into sys.path")
    cid = validate_conversation_id(conversation_id)              # 非法 conv id → IdFormatError（不产生副作用）
    root = Path(conversations_root).resolve()
    db = Path(conversation_tasks_db_path(root, cid)).resolve()
    if not str(db).startswith(str(root)):
        raise PinRefused("PATH_ESCAPE", cid)
    if not db.is_file() and not create:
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


def _canon(pin: dict) -> str:
    return json.dumps(pin, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _snapshot(row, *, ts_col: str = "pinned_at_utc") -> dict:
    """读回重验：pin_json 规范 hash == pin_sha256，且 schema 合法；不符 → PIN_STORE_CORRUPT（不返回坏快照）。
    ts_col：conversation_bundle 用 pinned_at_utc，conversation_bundle_history 用 at_utc。"""
    try:
        pin = json.loads(row["pin_json"])
    except Exception as e:
        raise PinRefused("PIN_STORE_CORRUPT", f"seq={row['seq']}: {type(e).__name__}") from None
    if _sha_text(_canon(pin)) != row["pin_sha256"]:
        raise PinRefused("PIN_STORE_CORRUPT", f"seq={row['seq']}: pin_json 与 pin_sha256 不符")
    _validate_pin(pin)
    return {"conversation_id": row["conversation_id"], "seq": row["seq"], "pin": pin,
            "pin_sha256": row["pin_sha256"], "pinned_at_utc": row[ts_col], "reason": row["reason"],
            "persisted": True}


def _write_in_txn(conn, cid: str, pin: dict, reason: str, *, expect_sha: str | None, expect_seq: int | None) -> dict:
    """单个事务：BEGIN IMMEDIATE → 检查 expected → 分配 seq → 写 current + history → COMMIT。
    expected 不符 → ROLLBACK 并抛 PIN_CAS_FAILED（锁内完成，无间隙）。"""
    psha = pin_sha256(pin)
    conn.execute("BEGIN IMMEDIATE")
    try:
        row = conn.execute("SELECT seq, pin_sha256 FROM conversation_bundle WHERE conversation_id=?", (cid,)).fetchone()
        if expect_sha is not None and (row is None or row["pin_sha256"] != expect_sha):
            conn.execute("ROLLBACK")
            raise PinRefused("PIN_CAS_FAILED", f"expected={expect_sha[:12]}… actual={(row['pin_sha256'][:12] + '…') if row else 'none'}")
        if expect_seq is not None and (row is None or row["seq"] != expect_seq):
            conn.execute("ROLLBACK")
            raise PinRefused("PIN_CAS_FAILED", f"expected_seq={expect_seq} actual={row['seq'] if row else 'none'}")
        if expect_sha is None and expect_seq is None and row is not None:
            conn.execute("ROLLBACK")                              # 首 pin 并发：已有记录 → 调用方返回既有（不覆盖）
            return {"__exists__": True}
        seq = (row["seq"] + 1) if row else 1
        now = _now()
        body = _canon(pin)
        conn.execute("INSERT OR REPLACE INTO conversation_bundle(conversation_id, seq, pin_json, pin_sha256, pinned_at_utc, reason) VALUES(?,?,?,?,?,?)",
                     (cid, seq, body, psha, now, reason))
        conn.execute("INSERT INTO conversation_bundle_history(conversation_id, seq, pin_json, pin_sha256, at_utc, reason) VALUES(?,?,?,?,?,?)",
                     (cid, seq, body, psha, now, reason))
        conn.execute("COMMIT")
    except PinRefused:
        raise
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except Exception:
            pass
        raise
    return {"conversation_id": cid, "seq": seq, "pin": pin, "pin_sha256": psha, "pinned_at_utc": now, "reason": reason, "persisted": True}


def read_pin(conversation_id: str, conversations_root: str | Path, *, verify=None) -> dict | None:
    """只读当前 pin 记录（无记录/无库/无表 → None）。纯读：绝不建表、不写盘。
    读回重验 schema + 规范 hash（PIN_STORE_CORRUPT）；verify 给出时（每 Turn 适当重验）再对 tuple 做强校验。"""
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
        if not row:
            return None
        snap = _snapshot(row)
        if verify is not None and snap["pin"]["namespace"] == "kb514":
            _consume_verify(verify, snap["pin"])                 # 每 Turn 重验：tuple 仍等于权威（index/DW 漂移 → 拒）
        return snap
    finally:
        conn.close()


def resolve_bundle_pin(conversation_id: str, conversations_root: str | Path, *, requested: str | None = None,
                       legacy: dict | None = None, verify=None, reason: str = "resolve") -> dict:
    """解析本会话 bundle（每 Turn 调用；返回不可变 snapshot）。

    requested: None | 'legacy' | 'kb514'。无记录：None/'legacy' → 返回 LEGACY（不落库）；'kb514' → 首 pin 须走 pin_kb514。
    有记录：返回已 pin 快照（忽略 requested；requested_ignored 标明），读回重验 + （verify 给出时）tuple 重验。"""
    if requested not in (None, "legacy", "kb514"):
        raise PinRefused("REQUESTED_INVALID", repr(requested))
    cur = read_pin(conversation_id, conversations_root, verify=verify)
    if cur is not None:
        cur["requested_ignored"] = bool(requested and requested != cur["pin"]["namespace"])
        return cur
    if requested == "kb514":
        raise PinRefused("KB514_FIRST_PIN_REQUIRES_PIN_KB514", "无记录会话请求 kb514：请调 pin_kb514(conversation_id, root, pin=..., verify=...)")
    if not legacy:
        raise PinRefused("LEGACY_PIN_REQUIRED", "无记录会话须由调用方传入真实 legacy pin（磁盘真值）")
    pin = legacy_pin(**legacy)
    return {"conversation_id": conversation_id, "seq": 0, "pin": pin, "pin_sha256": pin_sha256(pin),
            "pinned_at_utc": None, "reason": "legacy_unpersisted", "persisted": False}


def pin_kb514(conversation_id: str, conversations_root: str | Path, *, pin: dict, verify, reason: str = "first_pin") -> dict:
    """为新会话写首个 kb514 pin：verify 返回值逐项核过后，在单事务内 CAS 写入；并发首 pin 仅一个成功。"""
    _validate_pin(pin)
    if pin.get("namespace") != "kb514":
        raise PinRefused("PIN_NAMESPACE_INVALID", pin.get("namespace"))
    _consume_verify(verify, pin)                                 # 强校验返回值必须逐项相符（no-op/None 拒）
    conn, _ = _db(conversations_root, conversation_id, create=True)
    try:
        _ensure_tables(conn)
        r = _write_in_txn(conn, conversation_id, pin, reason, expect_sha=None, expect_seq=None)
        if r.get("__exists__"):                                   # 并发首 pin：返回既有（不覆盖）
            s = _snapshot(conn.execute("SELECT * FROM conversation_bundle WHERE conversation_id=?", (conversation_id,)).fetchone())
            s["requested_ignored"] = True
            return s
        return r
    finally:
        conn.close()


def pin_legacy_first(conversation_id: str, conversations_root: str | Path, *, pin: dict, reason: str = "legacy_cutover_first_pin") -> dict:
    """MC-07F（F-OLD-UNPINNED）：为 cutover 前已存在但无 pin 记录的旧会话写**首个 legacy pin**，使其原完整 tuple
    （DW b1bc / 旧 KB seq4 / 旧 index）显式持久化——旧会话保留原路径，不被新默认迁到 514。
    窄 API：仅接受 namespace=='legacy'（kb514 一律拒，不绕过 pin_kb514 的强校验）；无 verify（legacy pin 由调用方以磁盘真值构造）；
    复用同一 _write_in_txn（BEGIN IMMEDIATE CAS）：已有记录 → 返回既有（不覆盖）；仅写 conversation_bundle + _history，不动 turns/aliases/events。"""
    _validate_pin(pin)
    if pin.get("namespace") != "legacy":
        raise PinRefused("PIN_NAMESPACE_INVALID", f"pin_legacy_first only accepts legacy, got {pin.get('namespace')!r}")
    conn, _ = _db(conversations_root, conversation_id, create=True)
    try:
        _ensure_tables(conn)
        r = _write_in_txn(conn, conversation_id, pin, reason, expect_sha=None, expect_seq=None)
        if r.get("__exists__"):
            s = _snapshot(conn.execute("SELECT * FROM conversation_bundle WHERE conversation_id=?", (conversation_id,)).fetchone())
            s["requested_ignored"] = True
            return s
        return r
    finally:
        conn.close()


def switch_bundle_pin(conversation_id: str, conversations_root: str | Path, new_pin: dict, *,
                      expected_pin_sha256: str, reason: str, verify=None) -> dict:
    """显式切换（下一 Turn 生效）。CAS：当前 pin_sha256 == expected，检查+分配+写入在单事务内完成。
    new_pin 为 kb514 时 verify 返回值须逐项相符；为 legacy 时不需 verify（legacy pin 由调用方以磁盘真值构造）。"""
    _validate_pin(new_pin)
    if not _is_hex64(expected_pin_sha256):
        raise PinRefused("EXPECTED_SHA_INVALID", "expected_pin_sha256 必须 64hex")
    if not reason or not str(reason).strip():
        raise PinRefused("REASON_REQUIRED", "switch 须给出 reason")
    if new_pin["namespace"] == "kb514":
        _consume_verify(verify, new_pin)
    conn, _ = _db(conversations_root, conversation_id, create=True)
    try:
        _ensure_tables(conn)
        return _write_in_txn(conn, conversation_id, new_pin, reason, expect_sha=expected_pin_sha256, expect_seq=None)
    finally:
        conn.close()


def rollback_bundle_pin(conversation_id: str, conversations_root: str | Path, *, to_seq: int,
                        expected_current_seq: int, verify=None) -> dict:
    """回指同会话历史 pin（不删除记录）。expected_current_seq 防并发/ABA（单事务内 CAS）；目标为 kb514 时 verify 须逐项相符。"""
    for v in (to_seq, expected_current_seq):
        if isinstance(v, bool) or not isinstance(v, int) or v < 1:
            raise PinRefused("SEQ_INVALID", repr(v))
    conn, _ = _db(conversations_root, conversation_id, create=False)
    try:
        _ensure_tables(conn)
        hist = conn.execute("SELECT * FROM conversation_bundle_history WHERE conversation_id=? AND seq=?", (conversation_id, to_seq)).fetchone()
        if hist is None:
            raise PinRefused("ROLLBACK_TARGET_NOT_FOUND", f"seq={to_seq} 不在历史")
        pin = _snapshot(hist, ts_col="at_utc")["pin"]           # 历史 pin 读回重验（hash/schema）
        if pin["namespace"] == "kb514":
            _consume_verify(verify, pin)                          # 回滚目标仍须等于权威（不悄悄换数据）
        return _write_in_txn(conn, conversation_id, pin, "rollback_to_seq_%d" % to_seq, expect_sha=None, expect_seq=expected_current_seq)
    finally:
        conn.close()


def history(conversation_id: str, conversations_root: str | Path) -> list[dict]:
    conn, _ = _db(conversations_root, conversation_id, create=False)
    try:
        _ensure_tables(conn)
        out = []
        for r in conn.execute("SELECT * FROM conversation_bundle_history WHERE conversation_id=? ORDER BY seq", (conversation_id,)):
            try:
                ns = json.loads(r["pin_json"]).get("namespace")
            except Exception:
                ns = "CORRUPT"
            out.append({"seq": r["seq"], "pin_sha256": r["pin_sha256"], "namespace": ns, "at_utc": r["at_utc"], "reason": r["reason"]})
        return out
    finally:
        conn.close()
