# -*- coding: utf-8 -*-
"""MC-07F 默认 bundle 政策（所有权：services/commerce_default_bundle_policy.py；新文件）。

目标：无 requested 的**真实新会话**自动钉住 root 已签 DW514 + KB53 + index800 完整权威 tuple。
- 政策来源：固定 repo config（config/bundle/default_bundle_policy_v1.json）；或仅本项目子进程的
  COMMERCE_DEFAULT_BUNDLE_POLICY=<精确可信路径>（候选资格验收用；schema/tuple/root grant 全核；不能经 HTTP 传入）。
- tuple 来源：reader.authoritative_tuple（已核 == KB514_ADOPTED_BUNDLE_V1.tuple）；policy 不自称版本；verify=verify_pin_strong 固定 root authority。
- 旧会话：cutover 前已存在（有 pin 或无 pin）恒保留原完整 tuple；无 pin 的旧会话经 selector.pin_legacy_first 持久首 pin（仅写 bundle/history）。
  **absence-of-pin 不是新会话证据**；新旧识别 = cutover marker（稳定 marker/manifest，服务停写时盘点）而非 _created。
- 未 ready / gate 关闭 / profile / source drift → 在模型/SQL/RF 前拒绝；不无声 fallback 旧 DW。
- status 真实分 registered20 / candidate 资格 / 最终 root 激活。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = REPO / "config/bundle/default_bundle_policy_v1.json"
ADOPTED_BUNDLE = REPO / "docs/implementation/runtime/KB514_ADOPTED_BUNDLE_V1.json"
ENV_SELECT = "COMMERCE_DEFAULT_BUNDLE_POLICY"
SCHEMA_KEYS = {"policy_version", "activation", "default_namespace", "on_not_ready", "legacy_unpinned", "tuple_source", "adopted_bundle_ref", "readonly_plan_sha256", "cutover_marker", "root_grant", "note",
               "activated_at_utc", "recovered_at_utc", "recover_reason", "grant_kind"}
REQUIRED_KEYS = {"policy_version", "activation", "default_namespace", "on_not_ready", "legacy_unpinned", "tuple_source", "adopted_bundle_ref", "readonly_plan_sha256", "cutover_marker", "root_grant", "note"}
ACTIVATIONS = ("inactive", "active")
PRODUCER_SESSION = "session-b99909a4-f626-4589-ad20-0b92c54829a8"


class PolicyRefused(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}"[:240])
        self.code, self.detail = code, str(detail)[:160]


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def selected_config_path() -> Path:
    """固定 repo config；或仅本项目子进程显式选择的候选 config（精确可信路径，须在 repo 内且为普通文件）。"""
    v = os.environ.get(ENV_SELECT)
    if not v:
        return DEFAULT_CONFIG
    p = Path(v).resolve()
    if REPO not in p.parents or not p.is_file() or p.suffix != ".json":
        raise PolicyRefused("CONFIG_PATH_UNTRUSTED", f"{ENV_SELECT} 须为 repo 内精确 json 路径: {str(v)[:80]}")
    return p


def load_policy(config_path: Path | None = None) -> dict:
    """加载+校验政策 config：schema 键封闭、activation 枚举、namespace=kb514、on_not_ready=refuse、adopted ref 字节=已签 ADOPTED。"""
    p = Path(config_path) if config_path is not None else selected_config_path()
    try:
        cfg = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise PolicyRefused("CONFIG_UNREADABLE", type(e).__name__) from None
    keys = set(cfg.keys())
    if not REQUIRED_KEYS <= keys or not keys <= SCHEMA_KEYS:
        raise PolicyRefused("CONFIG_SCHEMA_INVALID", f"missing={sorted(REQUIRED_KEYS - keys)} extra={sorted(keys - SCHEMA_KEYS)}")
    if cfg["policy_version"] != "default-bundle-policy-v1":
        raise PolicyRefused("CONFIG_VERSION_INVALID", str(cfg["policy_version"]))
    if cfg["activation"] not in ACTIVATIONS:
        raise PolicyRefused("CONFIG_ACTIVATION_INVALID", repr(cfg["activation"]))
    if cfg["default_namespace"] != "kb514" or cfg["on_not_ready"] != "refuse":
        raise PolicyRefused("CONFIG_SEMANTICS_INVALID", f"{cfg['default_namespace']}/{cfg['on_not_ready']}")
    if cfg["legacy_unpinned"] != "preserve_legacy_first_pin":
        raise PolicyRefused("CONFIG_SEMANTICS_INVALID", cfg["legacy_unpinned"])
    ref = REPO / cfg["adopted_bundle_ref"]
    if not ref.is_file() or ref.resolve() != ADOPTED_BUNDLE.resolve():
        raise PolicyRefused("ADOPTED_REF_INVALID", cfg["adopted_bundle_ref"])
    if cfg["activation"] == "active":
        # revision2 F-B3：active 必须绑定**经验证的授权**（candidate 仅准候选；final 须 final_default_adoption），假 path/hash/普通 JSON 一律拒
        g = cfg.get("root_grant")
        if not (isinstance(g, dict) and g.get("path") and g.get("sha256")):
            raise PolicyRefused("ROOT_GRANT_REQUIRED", "activation=active 须绑定 root grant path+sha256")
        need = "final_default_adoption" if cfg.get("grant_kind") == "final" else None
        try:
            info = validate_grant(REPO / g["path"], g["sha256"], require_kind=need, check_sources=True)
        except PolicyRefused as e:
            raise PolicyRefused(f"GRANT_{e.code}", e.detail) from None
        cfg["_grant_info"] = {"kind": info["kind"], "sha256": info["sha256"], "path": g["path"]}
        if cfg.get("grant_kind") not in (None, "candidate", info["kind"]):
            raise PolicyRefused("GRANT_KIND_MISMATCH", f"config.grant_kind={cfg.get('grant_kind')} grant={info['kind']}")
    cfg["_config_path"] = str(p)
    cfg["_config_sha256"] = _sha(p)
    return cfg


def adopted_tuple() -> dict:
    """root 已签 ADOPTED_BUNDLE_V1.tuple（固定受信；与 reader.authoritative_tuple 逐项比对在 verify_pin_strong 内完成）。"""
    b = json.loads(ADOPTED_BUNDLE.read_text(encoding="utf-8"))
    return {"dw": dict(b["tuple"]["dw"]), "kb": dict(b["tuple"]["kb"]), "index": dict(b["tuple"]["index"])}


GRANT_KINDS = {"candidate_execution_grant": "candidate", "final_default_adoption": "final"}
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
ROOT_APPROVAL_REGISTRY = REPO / "docs/implementation/runtime/MC-07F_root_approval_registry.json"   # root 独占；本 worker 不得创建/修改
FINAL_ADOPTION_PATH = REPO / "docs/implementation/runtime/MC-07F_final_default_adoption.json"     # root 独占；仅在独审通过后生成
# revision3 F-N1：最终 final 必须绑定的最小 production runtime 源闭包（默认组合 10 个；缺失/错 SHA/不存在不可跳过）
REQUIRED_FINAL_SOURCE_BINDINGS = (
    "services/commerce_default_bundle_policy.py", "services/commerce_bundle_runtime.py", "services/knowledge_bundle_selector.py",
    "services/commerce_knowledge_v2.py", "services/commerce_metric_entry.py", "services/unified_commerce_adapter.py",
    "services/unified_runtime.py", "services/unified_fact_guard.py", "services/unified_metric_fact_guard.py", "api/unified_router.py",
)


def _registry_lookup(registry_path: Path | None, grant_path: Path, grant_sha: str) -> dict | None:
    """root 审批登记查询：registry.approvals 中存在 entry 满足 grant.path==canonical（相对 repo）且 grant.sha256==grant_sha 且 verdict=='pass'
    且 bindings 完整（scope/review/tuple/sources）。registry 缺失/非 JSON/不匹配 → None（拒）。可信边界=本机 root 操作员及其固定审批文件。"""
    rp = registry_path or ROOT_APPROVAL_REGISTRY
    if not rp.is_file():
        return None
    try:
        reg = json.loads(rp.read_text(encoding="utf-8"))
    except ValueError:
        return None
    if not isinstance(reg, dict) or not isinstance(reg.get("approvals"), list):
        return None
    rel = str(grant_path.resolve().relative_to(REPO)).replace("\\", "/")
    for e in reg["approvals"]:
        if not isinstance(e, dict):
            continue
        g = e.get("grant") or {}
        if g.get("path") == rel and g.get("sha256") == grant_sha and e.get("verdict") == "pass":
            b = e.get("bindings") or {}
            if all(k in b for k in ("scope", "review", "tuple", "sources")):
                return e
    return None


def validate_grant(grant_path: Path | str, expected_sha256: str | None, *, require_kind: str | None = None, check_sources: bool = True,
                   registry_path: Path | None = None) -> dict:
    """revision2 F-B3 + revision3 F-N1：授权文件的**明确 schema 验证**。
    - grant_path 须为 repo 内普通文件（canonical），字节 SHA == expected_sha256（64hex）；
    - body：stage=='MC-07F'、authority=='root'、grant_kind ∈ GRANT_KINDS、producer_session==本会话、producer_expected_actual_turn int、immutable_source_witnesses（dict 非空）；
    - candidate_execution_grant：allow_candidate_activation_for_qualification true ∧ allow_final_root_activation false → 只准候选；
    - final_default_adoption（F-N1）：verdict=='pass'（不是 flag 自称）、default_activation true ∧ allow_final_root_activation true、
      final_tuple（dw/kb/index）== ADOPTED tuple、final_source_bindings **完整**覆盖 REQUIRED_FINAL_SOURCE_BINDINGS（≥10 production 源；缺失/错 SHA/不存在不可跳过）、
      independent_review {path, sha256} 真实文件且 SHA 匹配、scope {path, sha256} 匹配、
      且 **root 独占审批登记** registry.approvals 含该 grant canonical path+sha 的 verdict=pass entry（绑定 scope/review/tuple/sources）——
      scratch 伪造/复制 final body 无法登记 → 拒。
    - check_sources：grant 的 immutable_source_witnesses 中 owned 源 sha == 当前字节。
    返回 {'kind','path','sha256','body'}；任一不符 → PolicyRefused。registry_path 仅测试 fixture 注入（生产固定 ROOT_APPROVAL_REGISTRY）。"""
    p = Path(str(grant_path)).resolve()
    if REPO not in p.parents or not p.is_file():
        raise PolicyRefused("GRANT_PATH_UNTRUSTED", str(grant_path)[:80])
    sha = _sha(p)
    if not isinstance(expected_sha256, str) or not _HEX64.match(expected_sha256) or sha != expected_sha256:
        raise PolicyRefused("GRANT_SHA_MISMATCH", f"expected={str(expected_sha256)[:16]} actual={sha[:16]}")
    try:
        b = json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        raise PolicyRefused("GRANT_NOT_JSON", str(p)) from None
    if not isinstance(b, dict):
        raise PolicyRefused("GRANT_NOT_OBJECT", str(p))
    for k in ("stage", "authority", "grant_kind", "producer_session", "producer_expected_actual_turn", "immutable_source_witnesses"):
        if k not in b:
            raise PolicyRefused("GRANT_SCHEMA_INVALID", f"missing {k}")
    if b["stage"] != "MC-07F" or b["authority"] != "root":
        raise PolicyRefused("GRANT_AUTHORITY_INVALID", f"{b.get('stage')}/{b.get('authority')}")
    kind = b.get("grant_kind")
    if kind not in GRANT_KINDS:
        raise PolicyRefused("GRANT_KIND_INVALID", repr(kind))
    if require_kind is not None and kind != require_kind:
        raise PolicyRefused("GRANT_KIND_REQUIRED", f"need {require_kind} got {kind}")
    if b["producer_session"] != PRODUCER_SESSION or not isinstance(b["producer_expected_actual_turn"], int):
        raise PolicyRefused("GRANT_SESSION_INVALID", f"{b.get('producer_session')!r}")
    wit = b["immutable_source_witnesses"]
    if not isinstance(wit, dict) or not wit:
        raise PolicyRefused("GRANT_BINDINGS_INVALID", "immutable_source_witnesses 缺失/空")
    if kind == "candidate_execution_grant":
        if b.get("allow_candidate_activation_for_qualification") is not True or b.get("allow_final_root_activation") is not False:
            raise PolicyRefused("GRANT_CANDIDATE_FLAGS_INVALID", "candidate grant 须 allow_candidate=true 且 allow_final=false")
    else:  # final_default_adoption —— revision3 F-N1 完整闭合
        if b.get("verdict") != "pass":
            raise PolicyRefused("GRANT_FINAL_VERDICT_INVALID", f"final 须 verdict=='pass'（flag 自称不算），got {b.get('verdict')!r}")
        if b.get("default_activation") is not True or b.get("allow_final_root_activation") is not True:
            raise PolicyRefused("GRANT_FINAL_FLAGS_INVALID", "final adoption 须 default_activation=true 且 allow_final_root_activation=true")
        ft = b.get("final_tuple") or {}
        a = adopted_tuple()
        for g in ("dw", "kb", "index"):
            if (ft.get(g) or {}) != a[g]:
                raise PolicyRefused("GRANT_FINAL_TUPLE_MISMATCH", g)
        fb = b.get("final_source_bindings") or {}
        missing = [s for s in REQUIRED_FINAL_SOURCE_BINDINGS if s not in fb]
        if missing:
            raise PolicyRefused("GRANT_FINAL_BINDINGS_INCOMPLETE", f"{len(missing)} required production sources unbound: {missing[:3]}")
        for src, s in fb.items():
            sp = REPO / src
            if not sp.is_file() or _sha(sp) != s:
                raise PolicyRefused("GRANT_FINAL_SOURCE_DRIFT", src)
        rv = b.get("independent_review") or {}
        rvp = REPO / str(rv.get("path") or "")
        if not (rv.get("path") and rvp.is_file() and rv.get("sha256") == _sha(rvp)):
            raise PolicyRefused("GRANT_FINAL_REVIEW_UNVERIFIED", "independent_review path/sha256 须为真实已通过 review 文件")
        sc = b.get("scope") or {}
        scp = REPO / str(sc.get("path") or "")
        if not (sc.get("path") and scp.is_file() and sc.get("sha256") == _sha(scp)):
            raise PolicyRefused("GRANT_FINAL_SCOPE_UNVERIFIED", "scope path/sha256")
        if b.get("review_rejection_sha256") and not _HEX64.match(str(b["review_rejection_sha256"])):
            raise PolicyRefused("GRANT_FINAL_REVIEW_REJECTION_INVALID", "review_rejection_sha256")
        entry = _registry_lookup(registry_path, p, sha)
        if entry is None:
            raise PolicyRefused("GRANT_FINAL_NOT_REGISTERED", "final grant 未在 root 独占审批登记（MC-07F_root_approval_registry.json）中登记为 pass；scratch 伪造/复制不可登记")
        eb = entry.get("bindings") or {}
        if (eb.get("scope") or {}).get("sha256") != sc.get("sha256") or (eb.get("review") or {}).get("sha256") != rv.get("sha256") or (eb.get("tuple") or {}) != ft:
            raise PolicyRefused("GRANT_FINAL_REGISTRY_BINDING_MISMATCH", "登记绑定 scope/review/tuple 与 grant 不一致")
        if sorted((eb.get("sources") or {}).keys()) != sorted(REQUIRED_FINAL_SOURCE_BINDINGS) or any((eb.get("sources") or {}).get(s) != fb[s] for s in REQUIRED_FINAL_SOURCE_BINDINGS):
            raise PolicyRefused("GRANT_FINAL_REGISTRY_BINDING_MISMATCH", "登记 sources 与 final_source_bindings 不一致")
    if check_sources:
        drift = [src for src, s in wit.items() if (REPO / src).is_file() and _sha(REPO / src) != s]
        if drift:
            raise PolicyRefused("GRANT_SOURCE_DRIFT", f"{len(drift)} sources: {drift[:3]}")
    return {"kind": GRANT_KINDS[kind], "path": str(p), "sha256": sha, "body": b}


def default_pin() -> dict:
    """默认 pin = reader.authoritative_tuple（已核 released）构造；不以 ADOPTED 文件替代 reader 验证。"""
    from commerce_bundle_runtime import KB514_NAMESPACE_DIR, verify_kb514, BundleNotReady  # 已签 bundle 运行面
    from services.commerce_knowledge_v2 import authoritative_tuple, KnowledgeNotReady
    try:
        t = authoritative_tuple(KB514_NAMESPACE_DIR, repo=REPO)
    except KnowledgeNotReady as e:
        raise PolicyRefused(f"KB514_{getattr(e, 'code', 'NOT_READY')}", getattr(e, "detail", "")) from None
    pin = {"namespace": "kb514", "dw": dict(t["dw"]), "kb": dict(t["kb"]), "index": dict(t["index"]), "pinned_by_turn": 0}
    try:
        verify_kb514(pin)                                           # 逐项 == authority；失败即拒
    except BundleNotReady as e:
        raise PolicyRefused("DEFAULT_PIN_VERIFY_FAILED", f"{e.code}: {e.detail}") from None
    # 与 root 已签 ADOPTED tuple 逐项一致（任一不符 → 拒；policy 不自称版本）
    a = adopted_tuple()
    for g in ("dw", "kb", "index"):
        if pin[g] != a[g]:
            raise PolicyRefused("ADOPTED_TUPLE_MISMATCH", f"{g}: authority != KB514_ADOPTED_BUNDLE_V1")
    return pin


def readonly_ready() -> bool:
    """真实 G4 app-readonly f92 工厂是否 ready（经已签 public_status；不手动读/哈希 profile）。"""
    import commerce_runtime_readonly as R
    from commerce_metric_entry import PLAN_SHA256
    profile = Path(os.environ["LOCALAPPDATA"]) / "CommerceAgent" / "doris514-readonly.json"
    if not profile.is_file():
        return False
    return bool(R.public_status(str(profile), repo=REPO, expected_plan_sha256=PLAN_SHA256).get("ready"))


def default_active_for_new_conversation(cfg: dict | None = None) -> bool:
    """默认 active（用于真实新会话首 pin）= activation=='active' ∧ tuple 可构造且 verify ∧ readonly f92 ready。
    任一不满足且 activation=='active' → PolicyRefused（不无声 fallback）；inactive → False（今日 legacy 行为）。"""
    cfg = cfg or load_policy()
    if cfg["activation"] != "active":
        return False
    default_pin()                                                    # 不 ready/gate/drift → PolicyRefused
    if not readonly_ready():
        raise PolicyRefused("READONLY_PROFILE_NOT_READY", "f92 app-readonly profile public_status not ready")
    return True


def status() -> dict:
    """真实状态：registered20（已签可装配）/ candidate 资格 / 最终 root 激活——分开，不把 registered20 当可用20。"""
    from services.commerce_metric_expansion import registry20 as R20
    reg = R20.load_registry20()
    cfg = load_policy()
    try:
        default_pin(); tuple_ok = True
    except PolicyRefused as e:
        tuple_ok = False
        tuple_err = f"{e.code}: {e.detail}"
    ready = readonly_ready()
    active = cfg["activation"] == "active" and tuple_ok and ready
    grant = cfg.get("root_grant") or {}
    # revision2 F-B3：最终 root 激活只能由**经验证的 final_default_adoption** 证明（schema+flags+final_tuple==ADOPTED+final_source_bindings==当前字节），
    # 不是文件名+hash；候选资格（candidate grant）与最终分开；status 由合法 final 与 tuple/readonly 就绪一致推导。
    root_approved = False
    if active and grant:
        try:
            info = validate_grant(REPO / grant["path"], grant["sha256"], require_kind="final_default_adoption", check_sources=True)
            root_approved = cfg.get("grant_kind") == "final" and info["kind"] == "final"
        except PolicyRefused:
            root_approved = False
    return {"registered_metrics": len(reg["metrics"]), "registry_sha256": reg["_registry_sha256"],
            "policy_version": cfg["policy_version"], "policy_config": cfg["_config_path"], "policy_config_sha256": cfg["_config_sha256"],
            "activation_flag": cfg["activation"], "default_tuple_ok": tuple_ok, "readonly_ready": ready,
            "default_active_for_new_conversations": active,
            "default_chat20_implemented": active, "default_activation_root_approved": root_approved,
            "candidate_qualification": "final" if root_approved else ("active_candidate" if active else "not_started"),
            "coverage_note": "registered20 != available20；默认 8/20 直到合法 final",
            "local_default_metric_coverage": "20/20 (final, verified)" if root_approved else "8/20",
            **({} if tuple_ok else {"default_tuple_error": tuple_err})}


__all__ = ["PolicyRefused", "DEFAULT_CONFIG", "ADOPTED_BUNDLE", "ENV_SELECT", "load_policy", "selected_config_path", "adopted_tuple",
           "default_pin", "readonly_ready", "default_active_for_new_conversation", "status"]
