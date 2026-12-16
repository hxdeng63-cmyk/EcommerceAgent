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


def validate_grant(grant_path: Path | str, expected_sha256: str | None, *, require_kind: str | None = None, check_sources: bool = True) -> dict:
    """revision2 F-B3：授权文件的**明确 schema 验证**（假 path/hash/普通 JSON/失败 adoption/只同名文件 一律拒）。
    - grant_path 须为 repo 内普通文件（canonical），字节 SHA == expected_sha256（64hex）；
    - body 必须是授权 JSON：stage=='MC-07F'、authority=='root'、grant_kind ∈ GRANT_KINDS（require_kind 时必须相等）、
      producer_session==本会话、producer_expected_actual_turn 为 int、immutable_source_witnesses（dict，含 owned 源 64hex 绑定）；
    - candidate_execution_grant：allow_candidate_activation_for_qualification 必须 true，allow_final_root_activation 必须 false → 只准候选；
    - final_default_adoption：default_activation 必须 true 且 allow_final_root_activation true，且 body 须绑定
      final_tuple（dw/kb/index）== ADOPTED tuple、final_source_bindings（owned 源 sha）== 当前字节；
    - check_sources：grant 的 immutable_source_witnesses 中 owned 源的 sha 必须 == 当前字节（source drift → 拒）。
    返回 {'kind': 'candidate'|'final', 'path', 'sha256', 'body'}；任一不符 → PolicyRefused。"""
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
    else:  # final_default_adoption
        if b.get("default_activation") is not True or b.get("allow_final_root_activation") is not True:
            raise PolicyRefused("GRANT_FINAL_FLAGS_INVALID", "final adoption 须 default_activation=true 且 allow_final_root_activation=true")
        ft = b.get("final_tuple") or {}
        a = adopted_tuple()
        for g in ("dw", "kb", "index"):
            if (ft.get(g) or {}) != a[g]:
                raise PolicyRefused("GRANT_FINAL_TUPLE_MISMATCH", g)
        fb = b.get("final_source_bindings") or {}
        for src, s in fb.items():
            if _sha(REPO / src) != s:
                raise PolicyRefused("GRANT_FINAL_SOURCE_DRIFT", src)
        if not fb:
            raise PolicyRefused("GRANT_FINAL_BINDINGS_MISSING", "final_source_bindings")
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
