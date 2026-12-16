# -*- coding: utf-8 -*-
"""MC-07E 会话 bundle 运行面（所有权：services/commerce_bundle_runtime.py；新文件）。

职责：
- 每 turn 开始取得**不可变 snapshot**（selector 持久记录 + reader 完整 released 验证），带到该 turn 的全部子路径
  （commerce/knowledge/mixed/supervisor/response evidence）。snapshot 在 turn 内不可变；并发 turn/切换/回滚不影响在途 task。
- 不在全局 runtime/singleton cache 放当前会话 pin；不按 intent 伪钉。
- requested 只能枚举 legacy/kb514；已 pin 会话忽略 requested（selector 语义）；只有显式 selector CAS 切换才变。
- kb514 pin 必须由已验证 manifest 构造 DW/KB/index 完整 tuple（reader.authoritative_tuple），任意 payload 自称版本一律拒绝；
  PIN/DW/KB/index 不一致、draft、gate 关闭在任何模型/SQL/检索前拒绝（KnowledgeNotReady/PinRefused）。
- 知识工厂缓存以完整 bundle identity（namespace + pin_sha256）隔离；legacy 会话使用旧 CommerceKnowledge（旧行为保持）。
- 真实 kb514 namespace 当前未发布：真实请求如实 KnowledgeNotReady（notready），不回退旧版冒充。

只读依赖（已签）：services/knowledge_bundle_selector（selector）、services/commerce_knowledge_v2（reader）、
services/commerce_knowledge（legacy）。
"""
from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
import sys  # noqa: E402

for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

BUNDLE_NAMESPACES = ("legacy", "kb514")
PLAN_SHA256 = "f92a556224572d7b9e685c35faeceb706ec8596bba3a8ff894431359bc35ab33"   # 已签语义计划（APP514-RO-PLAN revision2）
KB514_NAMESPACE_DIR = REPO / "knowledge" / "generated" / "commerce_kb_514"


class BundleNotReady(Exception):
    """bundle 不可用/不一致：在任何模型/SQL/检索前拒绝。"""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}"[:240])
        self.code, self.detail = code, str(detail)[:160]


import contextvars  # noqa: E402

# 本 turn 的不可变 bundle snapshot（runtime.ask 在自己的有界线程内 set；同一 turn 的 commerce/knowledge/mixed/supervisor
# 子路径读同一份；无全局会话 pin）。放本模块以避免 runtime↔specialists 循环导入。
TURN_SNAPSHOT: "contextvars.ContextVar" = contextvars.ContextVar("u105_turn_snapshot", default=None)


def current_bundle_identity() -> str | None:
    """当前 turn 的 bundle identity（无 snapshot → None=legacy）。"""
    s = TURN_SNAPSHOT.get(None)
    return s.identity if s is not None else None


class BundleSnapshot:
    """一 turn 的不可变 bundle 快照（frozen）。"""

    __slots__ = ("namespace", "pin", "pin_sha256", "seq", "persisted", "identity", "requested_ignored", "knowledge")

    def __init__(self, *, namespace: str, pin: dict, pin_sha256: str, seq: int, persisted: bool,
                 requested_ignored: bool = False, knowledge: str = "legacy"):
        object.__setattr__(self, "namespace", namespace)
        object.__setattr__(self, "pin", json.loads(json.dumps(pin, sort_keys=True)))   # 深拷贝冻结
        object.__setattr__(self, "pin_sha256", pin_sha256)
        object.__setattr__(self, "seq", seq)
        object.__setattr__(self, "persisted", persisted)
        object.__setattr__(self, "requested_ignored", bool(requested_ignored))
        object.__setattr__(self, "identity", f"{namespace}:{pin_sha256}")
        object.__setattr__(self, "knowledge", knowledge)

    def __setattr__(self, k, v):
        raise AttributeError("BundleSnapshot is immutable")

    def as_dict(self) -> dict:
        return {"namespace": self.namespace, "pin_sha256": self.pin_sha256, "seq": self.seq, "persisted": self.persisted,
                "identity": self.identity, "requested_ignored": self.requested_ignored, "knowledge": self.knowledge,
                "dw": dict(self.pin.get("dw") or {}), "kb": dict(self.pin.get("kb") or {}), "index": dict(self.pin.get("index") or {})}

    def kb_evidence(self) -> dict:
        """响应证据面的 KB provenance（由已验证 pin 真实返回；不再硬编码 commerce-m5）。"""
        if self.namespace == "kb514":
            kb, ix = self.pin.get("kb") or {}, self.pin.get("index") or {}
            return {"kind": "kb", "kb_version": kb.get("kb_version"), "release_seq": kb.get("release_seq"),
                    "manifest_sha256": kb.get("manifest_sha256"), "index_version": ix.get("index_version"),
                    "source": "commerce_kb_514", "namespace": "kb514"}
        return {"kind": "kb", "kb_version": "commerce-m5-kb-v1", "source": "commerce_m5_kb", "namespace": "legacy"}


# ---------------------------------------------------------------- legacy pin（磁盘真值；旧会话保持 legacy）
_legacy_cache: dict = {"pin": None, "lock": threading.Lock()}


def legacy_pin_from_disk(*, repo: Path | None = None) -> dict:
    """LEGACY pin：委托已签 KB514B CLI 的同一磁盘真值构造（kb514_publish._legacy_pin_from_disk：
    D06/M5 current + M4 index pointer），不内嵌猜测、不在此重复推导。只读。"""
    from services.knowledge_bundle_selector import legacy_pin  # 已签 selector
    from scripts.knowledge.kb514_publish import _legacy_pin_from_disk  # 已签 CLI（同一构造）
    groups = _legacy_pin_from_disk()
    return legacy_pin(dw=groups["dw"], kb={k: v for k, v in groups["kb"].items() if k != "namespace"}, index=groups["index"])


def verify_kb514(pin: dict) -> dict:
    """产品强 verifier（绑定已签 reader.verify_pin_strong）；selector 必须消费返回 tuple。"""
    from services.commerce_knowledge_v2 import verify_pin_strong, KnowledgeNotReady
    try:
        return verify_pin_strong(dict(pin), KB514_NAMESPACE_DIR, repo=REPO)
    except KnowledgeNotReady as e:
        raise BundleNotReady(f"KB514_{getattr(e, 'code', 'NOT_READY')}", getattr(e, "detail", "")) from None


def resolve_turn_snapshot(conversation_id: str, conversations_root, *, requested: str | None = None,
                          repo: Path | None = None, default_policy: bool = False) -> BundleSnapshot:
    """每 turn 开始：解析本会话 bundle → 不可变 snapshot。
    - requested 只能 None/'legacy'/'kb514'（其它 → REQUESTED_INVALID，连接/HTTP 前）；
    - 有记录：返回已 pin 快照（requested 忽略），kb514 时每 turn 经产品强 verifier 重验 tuple；
    - 无记录：
      · requested='legacy'/None 且 default_policy=False → legacy_unpersisted（旧行为保持）；
      · requested='kb514' → KB514_FIRST_PIN_REQUIRES_PIN_KB514（如实未就绪）；
      · default_policy=True（MC-07F 新默认）：若该会话在 cutover 前清单（旧会话）→ 经 selector.pin_legacy_first 持久首 pin
        **原完整 legacy tuple**（absence-of-pin 不是新会话证据；仅写 bundle/history，不动 turns/aliases/events）；
        否则（真实新会话）→ policy active 则经 pin_kb514 CAS 首 pin（并发第二请求 __exists__ 返回既有；崩溃可恢复幂等），
        policy inactive → legacy_unpersisted；policy/readonly/tuple/gate/source 不 ready → BundleNotReady（模型/SQL/RF 前拒，不无声 fallback）；
    - 任何 PIN/DW/KB/index 不一致、draft、gate 关闭 → BundleNotReady（模型/SQL/检索前）。"""
    from services.knowledge_bundle_selector import resolve_bundle_pin, PinRefused
    if requested is not None and requested not in BUNDLE_NAMESPACES:
        raise BundleNotReady("REQUESTED_INVALID", repr(requested))
    try:
        if requested == "kb514":
            snap = resolve_bundle_pin(conversation_id, conversations_root, requested="kb514", verify=verify_kb514)
        elif default_policy and requested is None:
            snap = _resolve_default_policy(conversation_id, conversations_root, repo)
        else:
            snap = resolve_bundle_pin(conversation_id, conversations_root, requested=requested,
                                      legacy=_legacy_groups(repo), verify=verify_kb514)
    except PinRefused as e:
        raise BundleNotReady(e.code, e.detail) from None
    except Exception as e:  # noqa: BLE001 — IdFormatError 等契约错误 → 结构化拒绝（不 500）
        if type(e).__name__ == "IdFormatError":
            raise BundleNotReady("CONVERSATION_ID_INVALID", str(e)[:120]) from None
        raise
    pin = snap["pin"]
    return BundleSnapshot(namespace=pin["namespace"], pin=pin, pin_sha256=snap["pin_sha256"], seq=snap.get("seq", 0),
                          persisted=bool(snap.get("persisted")), requested_ignored=bool(snap.get("requested_ignored")),
                          knowledge="kb514" if pin["namespace"] == "kb514" else "legacy")


def cutover_manifest_path(conversations_root) -> Path:
    return Path(conversations_root).resolve().parent / "_runtime" / "default_bundle_cutover.json"


MARKER_KEYS = {"marker_version", "created_at_utc", "conversations_root", "runtime_dir", "alias_db_sha256", "conversation_ids", "alias_conversation_ids", "conversations", "turns_total", "bundle_records_total", "note"}
# revision3 F-B4r：谱系 marker v2（独立命名；冻结 v1 文件原样保留，不再用整库 SHA 阻断合法新 alias 写入）
LINEAGE_MARKER_NAME = "default_bundle_cutover_lineage_v2.json"
LINEAGE_KEYS = {"lineage_version", "created_at_utc", "conversations_root", "runtime_dir", "v1_marker_sha256", "alias_lineage", "conversation_ids", "note"}


def _sha_file(p: Path) -> str:
    import hashlib
    return hashlib.sha256(p.read_bytes()).hexdigest()


def lineage_marker_path(conversations_root) -> Path:
    return Path(conversations_root).resolve().parent / "_runtime" / LINEAGE_MARKER_NAME


def build_lineage_marker(conversations_root, *, v1_marker_sha256: str | None, note: str = "") -> dict:
    """由**当前** alias db 与 conv 目录构造谱系 v2 内容（cutover 时调用一次）：alias_lineage = {thread_id: conversation_id} 全量快照；
    后续校验只要求这些旧映射**不被改变/丢失**（新增 alias 允许）。"""
    rt = Path(conversations_root).resolve().parent / "_runtime"
    alias_db = rt / "unified_thread_alias.sqlite"
    lineage: dict = {}
    if alias_db.is_file():
        import sqlite3
        c = sqlite3.connect(f"file:{alias_db}?mode=ro", uri=True)
        try:
            tabs = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "thread_alias" in tabs:
                lineage = {str(r[0]): str(r[1]) for r in c.execute("SELECT thread_id, conversation_id FROM thread_alias")}
        finally:
            c.close()
    conv_root = Path(conversations_root).resolve()
    return {"lineage_version": "default-bundle-cutover-lineage-v2", "created_at_utc": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(timespec="seconds"),
            "conversations_root": str(conv_root), "runtime_dir": str(rt), "v1_marker_sha256": v1_marker_sha256,
            "alias_lineage": dict(sorted(lineage.items())), "conversation_ids": sorted(d.name for d in conv_root.glob("conv_*")),
            "note": note or "谱系快照：旧 alias 映射与 cutover 时会话目录；新增 alias/会话允许；旧映射改变/丢失 → 拒"}


def validate_lineage_marker(conversations_root, *, policy_config: dict | None = None, require: bool = False) -> dict | None:
    """revision3 F-B4r：谱系 v2 受验加载。
    - 缺失：require（政策 active）→ BundleNotReady(LINEAGE_MARKER_MISSING)；否则 None；
    - schema 键封闭 + lineage_version；roots == 真实调用 roots；
    - alias 谱系：marker.alias_lineage 中**每条旧映射**在 live alias db 中必须仍存在且相同（thread→conv）；新增行允许；
      丢失/改变 → LINEAGE_ALIAS_MAPPING_CHANGED（写入前拒）；
    - 会话目录：marker.conversation_ids 中每个旧 conv 目录必须仍存在（不删除）；
    - config.cutover_marker 绑定（path+sha）在 v2 存在时必须绑定 v2 文件字节；v1 仅作历史（若 config 绑定 v1 则拒：LINEAGE_BINDING_STALE）。"""
    p = lineage_marker_path(conversations_root)
    if not p.is_file():
        if require:
            raise BundleNotReady("LINEAGE_MARKER_MISSING", f"{p}（active 政策须有谱系 marker v2；先在停写时 inventory 生成）")
        return None
    try:
        m = json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        raise BundleNotReady("LINEAGE_MARKER_CORRUPT", str(p)) from None
    if not isinstance(m, dict) or set(m.keys()) != LINEAGE_KEYS or m.get("lineage_version") != "default-bundle-cutover-lineage-v2":
        raise BundleNotReady("LINEAGE_MARKER_SCHEMA_INVALID", str(p))
    real_conv = str(Path(conversations_root).resolve()); real_rt = str(Path(conversations_root).resolve().parent / "_runtime")
    if str(m.get("conversations_root")) != real_conv or str(m.get("runtime_dir")) != real_rt:
        raise BundleNotReady("LINEAGE_MARKER_ROOTS_MISMATCH", f"marker={m.get('conversations_root')!r} actual={real_conv!r}")
    lineage = m.get("alias_lineage")
    if not isinstance(lineage, dict):
        raise BundleNotReady("LINEAGE_MARKER_SCHEMA_INVALID", "alias_lineage")
    alias_db = Path(real_rt) / "unified_thread_alias.sqlite"
    live: dict = {}
    if alias_db.is_file():
        import sqlite3
        c = sqlite3.connect(f"file:{alias_db}?mode=ro", uri=True)
        try:
            if "thread_alias" in {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}:
                live = {str(r[0]): str(r[1]) for r in c.execute("SELECT thread_id, conversation_id FROM thread_alias")}
        finally:
            c.close()
    changed = [t for t, cv in lineage.items() if live.get(t) != cv]
    if changed:
        raise BundleNotReady("LINEAGE_ALIAS_MAPPING_CHANGED", f"{len(changed)} old alias mappings changed/missing, first={changed[0][:24]}（旧映射不可改/丢；新增允许）")
    missing_conv = [d for d in (m.get("conversation_ids") or []) if not (Path(real_conv) / d).is_dir()]
    if missing_conv:
        raise BundleNotReady("LINEAGE_CONVERSATION_MISSING", f"{missing_conv[:2]}（旧会话目录不可删除）")
    if policy_config is not None:
        bind = (policy_config or {}).get("cutover_marker") or {}
        if isinstance(bind, dict) and bind.get("sha256"):
            if bind.get("path") and Path(bind["path"]).name != LINEAGE_MARKER_NAME:
                raise BundleNotReady("LINEAGE_BINDING_STALE", "config.cutover_marker 仍绑定 v1；须重新 activate 绑定谱系 v2")
            if _sha_file(p) != bind["sha256"]:
                raise BundleNotReady("LINEAGE_MARKER_BINDING_MISMATCH", "config.cutover_marker.sha256 != v2 字节")
    return m


def is_pre_cutover_conversation(conversation_id: str, conversations_root, *, policy_config: dict | None = None) -> bool:
    """旧会话判定（revision3）：优先谱系 v2（alias_lineage 值 ∪ conversation_ids）；无 v2 时回落 v1 marker（历史只读，不做整库 SHA 校验）。"""
    try:
        m = validate_lineage_marker(conversations_root, policy_config=None, require=False)
    except BundleNotReady:
        m = None
    if m is not None:
        return conversation_id in set(m.get("conversation_ids") or []) or conversation_id in set((m.get("alias_lineage") or {}).values())
    p = cutover_manifest_path(conversations_root)
    if not p.is_file():
        return False
    try:
        v1 = json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        return False
    return conversation_id in set(v1.get("conversation_ids") or []) or conversation_id in set(v1.get("alias_conversation_ids") or [])


def load_cutover_manifest(conversations_root, *, policy_config: dict | None = None, require: bool = False) -> dict | None:
    """revision2 F-B4：cutover marker 的**受验**加载（缺失 → None 或 require 时拒）。
    校验：schema 键封闭 + marker_version；marker.conversations_root/runtime_dir 必须等于**真实调用**的 roots（不能盲猜其它位置）；
    marker.alias_db_sha256 == 实际 alias db 字节 SHA（若存在）；policy_config 给出 cutover_marker.sha256 时必须 == marker 字节 SHA。
    任一不符 → BundleNotReady（写入前拒；旧无 pin 不会因此变成新 kb514 首 pin）。"""
    p = cutover_manifest_path(conversations_root)
    if not p.is_file():
        if require:
            raise BundleNotReady("CUTOVER_MARKER_MISSING", f"{p}（active 政策须有稳定 marker；先在停写时 inventory）")
        return None
    try:
        m = json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        raise BundleNotReady("CUTOVER_MARKER_CORRUPT", str(p)) from None
    if not isinstance(m, dict) or set(m.keys()) != MARKER_KEYS or m.get("marker_version") != "default-bundle-cutover-v1":
        raise BundleNotReady("CUTOVER_MARKER_SCHEMA_INVALID", str(p))
    real_conv = str(Path(conversations_root).resolve()); real_rt = str(Path(conversations_root).resolve().parent / "_runtime")
    if str(m.get("conversations_root")) != real_conv or str(m.get("runtime_dir")) != real_rt:
        raise BundleNotReady("CUTOVER_MARKER_ROOTS_MISMATCH", f"marker roots={m.get('conversations_root')!r}/{m.get('runtime_dir')!r} actual={real_conv!r}/{real_rt!r}")
    alias_db = Path(real_rt) / "unified_thread_alias.sqlite"
    if m.get("alias_db_sha256") is not None:
        if not alias_db.is_file() or _sha_file(alias_db) != m["alias_db_sha256"]:
            raise BundleNotReady("CUTOVER_MARKER_ALIAS_DB_DRIFT", "alias db 字节与 marker 记录不符（marker 过期/被改；须重新 inventory）")
    if policy_config is not None:
        bind = (policy_config or {}).get("cutover_marker") or {}
        if isinstance(bind, dict) and bind.get("sha256"):
            if _sha_file(p) != bind["sha256"]:
                raise BundleNotReady("CUTOVER_MARKER_BINDING_MISMATCH", "config.cutover_marker.sha256 != 实际 marker 字节")
            if bind.get("path") and (REPO / bind["path"]).resolve() != p.resolve():
                raise BundleNotReady("CUTOVER_MARKER_BINDING_MISMATCH", f"config.cutover_marker.path != 实际 marker 路径 {p}")
    return m




def _resolve_default_policy(conversation_id: str, conversations_root, repo):
    """MC-07F 新默认解析（无 pin 记录 + requested=None）：旧会话 → legacy 首 pin（持久原 tuple）；新会话 → policy 决定。
    revision2 F-B1：**已有 pin 记录同样经产品强 verify**（每 turn 核 DW/KB/index/gate/authority/manifest，模型/SQL 前）——
    read_pin(verify=verify_kb514)；verify 抛出的 BundleNotReady 原样上抛（不读无 verify 直接返回）。已验证 legacy 不因新 KB 坏而被迁移。"""
    from services.knowledge_bundle_selector import read_pin, pin_legacy_first, pin_kb514, resolve_bundle_pin, PinRefused
    import commerce_default_bundle_policy as P
    cur = read_pin(conversation_id, conversations_root, verify=verify_kb514)   # F-B1：强 verify 每 turn（kb514 pin 重验 tuple；legacy pin 无 verify 需求）
    if cur is not None:
        return cur                                                            # 已 pin 恒旧 tuple（不迁移）
    legacy = _legacy_groups(repo)
    try:
        cfg = P.load_policy()
    except P.PolicyRefused as e:
        raise BundleNotReady(f"DEFAULT_POLICY_{e.code}", e.detail) from None
    active = P.default_active_for_new_conversation(cfg)
    # revision3 F-B4r：政策 active 须有**谱系 marker v2**并受验（旧 alias 映射不变、旧 conv 目录存在、roots、config 绑定 v2 字节）；
    # 新增 thread/alias（合法 SQLite 写入）允许——不再以整库 SHA 阻断。v1 marker 仅历史（冻结件不改）。
    # 缺失/旧映射改变/错 roots/绑定漂移 → 写入前拒；绝不把旧无 pin 会话当新会话迁到 kb514。已 pin 恒旧 tuple（上方已返回）。
    try:
        lineage = validate_lineage_marker(conversations_root, policy_config=cfg if active else None, require=active)
    except BundleNotReady as e:
        raise BundleNotReady(f"CUTOVER_{e.code}", e.detail) from None
    if lineage is not None and (conversation_id in set(lineage.get("conversation_ids") or []) or conversation_id in set((lineage.get("alias_lineage") or {}).values())):
        pin = {"namespace": "legacy", "dw": legacy["dw"], "kb": legacy["kb"], "index": legacy["index"], "pinned_by_turn": 0}
        try:
            return pin_legacy_first(conversation_id, conversations_root, pin=pin, reason="legacy_cutover_first_pin")
        except PinRefused as e:
            raise BundleNotReady(e.code, e.detail) from None
    if not active:
        return resolve_bundle_pin(conversation_id, conversations_root, requested=None, legacy=legacy, verify=verify_kb514)   # legacy_unpersisted
    try:
        pin = P.default_pin()
    except P.PolicyRefused as e:
        raise BundleNotReady(f"DEFAULT_POLICY_{e.code}", e.detail) from None
    try:
        return pin_kb514(conversation_id, conversations_root, pin=pin, verify=verify_kb514, reason="default_policy_first_pin")
    except PinRefused as e:
        raise BundleNotReady(e.code, e.detail) from None


def _legacy_groups(repo):
    p = legacy_pin_from_disk(repo=repo)
    return {"dw": p["dw"], "kb": p["kb"], "index": p["index"]}


def pin_kb514_for_conversation(conversation_id: str, conversations_root, *, reason: str = "first_pin") -> BundleSnapshot:
    """显式首 pin kb514：pin 由 reader.authoritative_tuple（已验证 released manifest）构造；draft/未发布 → BundleNotReady。
    不接受外部 payload 自称版本。"""
    from services.knowledge_bundle_selector import pin_kb514, PinRefused
    from services.commerce_knowledge_v2 import authoritative_tuple, KnowledgeNotReady
    try:
        t = authoritative_tuple(KB514_NAMESPACE_DIR, repo=REPO)
    except KnowledgeNotReady as e:
        raise BundleNotReady(f"KB514_{getattr(e, 'code', 'NOT_READY')}", getattr(e, "detail", "")) from None
    pin = {"namespace": "kb514", "dw": t["dw"], "kb": t["kb"], "index": t["index"], "pinned_by_turn": 0}
    try:
        snap = pin_kb514(conversation_id, conversations_root, pin=pin, verify=verify_kb514, reason=reason)
    except PinRefused as e:
        raise BundleNotReady(e.code, e.detail) from None
    return BundleSnapshot(namespace="kb514", pin=snap["pin"], pin_sha256=snap["pin_sha256"], seq=snap["seq"],
                          persisted=True, requested_ignored=bool(snap.get("requested_ignored")), knowledge="kb514")


def switch_conversation_bundle(conversation_id: str, conversations_root, new_namespace: str, *, expected_pin_sha256: str,
                               reason: str) -> BundleSnapshot:
    """显式 CAS 切换（下一 turn 生效）：legacy 用磁盘真值 pin；kb514 用 reader 权威 tuple + 强 verifier。"""
    from services.knowledge_bundle_selector import switch_bundle_pin, PinRefused
    if new_namespace not in BUNDLE_NAMESPACES:
        raise BundleNotReady("REQUESTED_INVALID", repr(new_namespace))
    if new_namespace == "legacy":
        p = legacy_pin_from_disk()
        new_pin = {"namespace": "legacy", "dw": p["dw"], "kb": p["kb"], "index": p["index"], "pinned_by_turn": 0}
        verify = None
    else:
        from services.commerce_knowledge_v2 import authoritative_tuple, KnowledgeNotReady
        try:
            t = authoritative_tuple(KB514_NAMESPACE_DIR, repo=REPO)
        except KnowledgeNotReady as e:
            raise BundleNotReady(f"KB514_{getattr(e, 'code', 'NOT_READY')}", getattr(e, "detail", "")) from None
        new_pin = {"namespace": "kb514", "dw": t["dw"], "kb": t["kb"], "index": t["index"], "pinned_by_turn": 0}
        verify = verify_kb514
    try:
        snap = switch_bundle_pin(conversation_id, conversations_root, new_pin, expected_pin_sha256=expected_pin_sha256,
                                 reason=reason, verify=verify)
    except PinRefused as e:
        raise BundleNotReady(e.code, e.detail) from None
    return BundleSnapshot(namespace=new_namespace, pin=snap["pin"], pin_sha256=snap["pin_sha256"], seq=snap["seq"],
                          persisted=True, knowledge=new_namespace)


# ---------------------------------------------------------------- 知识工厂：按完整 bundle identity 隔离（无全局 singleton）
_kn_cache: dict = {"lock": threading.Lock(), "by_identity": {}}


def knowledge_for_snapshot(snapshot: BundleSnapshot):
    """返回已签 knowledge 对象：legacy → 旧 CommerceKnowledge（旧行为）；kb514 → CommerceKnowledgeV2（released 验证）。
    缓存键 = snapshot.identity（namespace:pin_sha256）；两会话不同 bundle 绝不串 KB。kb514 未发布 → BundleNotReady（如实）。"""
    with _kn_cache["lock"]:
        cached = _kn_cache["by_identity"].get(snapshot.identity)
    if cached is not None:
        return cached
    if snapshot.namespace == "kb514":
        from services.commerce_knowledge_v2 import CommerceKnowledgeV2, KnowledgeNotReady
        try:
            kn = CommerceKnowledgeV2(KB514_NAMESPACE_DIR, repo=REPO)       # 完整 released 验证（检索前）
        except KnowledgeNotReady as e:
            raise BundleNotReady(f"KB514_{getattr(e, 'code', 'NOT_READY')}", getattr(e, "detail", "")) from None
    else:
        from services.commerce_knowledge import CommerceKnowledge
        kn = CommerceKnowledge()
    with _kn_cache["lock"]:
        _kn_cache["by_identity"].setdefault(snapshot.identity, kn)
    return _kn_cache["by_identity"][snapshot.identity]


def knowledge_identity(kn) -> str:
    """knowledge 对象所属 bundle identity（用于证据面/测试断言）。"""
    with _kn_cache["lock"]:
        for ident, obj in _kn_cache["by_identity"].items():
            if obj is kn:
                return ident
    return "unknown"


def metrics_status(*, registry_signed: bool | None = None) -> dict:
    """/api/unified/metrics 只读面：20 项是否后端已签、bundle 是否 ready、默认是否已激活。禁止把 registered20 显示为默认已可用。"""
    from services.commerce_metric_expansion import registry20 as R20
    from services.commerce_knowledge_v2 import load_bundle, KnowledgeNotReady
    reg = R20.load_registry20()                                            # 零 DB；已签装载器（任何漂移即抛）
    codes = [{"code": m["code"], "metric_id": m["metric_id"], "backend": m["backend"]} for m in reg["metrics"]]
    try:
        load_bundle(KB514_NAMESPACE_DIR, repo=REPO)
        kb514_ready = True
    except KnowledgeNotReady:
        kb514_ready = False
    return {"registered_metrics": codes, "registered_n": len(codes), "backends_signed": True,
            "registry_sha256": reg["_registry_sha256"], "plan_sha256": PLAN_SHA256,
            "kb514_bundle_ready": kb514_ready, "default_activated": False,
            "default_chat20_implemented": False, "local_default_metric_coverage": "8/20",
            "note": "20 项后端已签并可装配（metric graph 链）；默认入口激活新版本需后续 root 正式激活 grant；kb514 未发布则如实 notready"}


__all__ = ["BundleNotReady", "BundleSnapshot", "BUNDLE_NAMESPACES", "PLAN_SHA256", "KB514_NAMESPACE_DIR", "TURN_SNAPSHOT", "current_bundle_identity",
           "legacy_pin_from_disk", "verify_kb514", "resolve_turn_snapshot", "pin_kb514_for_conversation",
           "switch_conversation_bundle", "knowledge_for_snapshot", "knowledge_identity", "metrics_status"]
