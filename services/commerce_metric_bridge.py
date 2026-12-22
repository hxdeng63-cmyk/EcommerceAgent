"""MC-07C→D 桥（所有权：services/commerce_metric_bridge.py；新文件，不改旧 adapter/worker/graph）。

职责：把新 planner 的 metric plan 交给已签 query20 facade 执行，并在**连接前**按 MC-07C 正式 root
adoption 的 source_sha256_map 精确核对 registry20.py / query20.py / 注册表 JSON 的实际字节——
任一漂移即拒绝（factory0）。注册表 entry 自称的 metadata 不作信任依据；MC_ROOT_NEXT 不读。

公开：
- verify_live_binding() -> binding dict（零 DB；任何漂移 raise MetricBridgeRefused）
- binding_snapshot() / require_binding_same(start, end)：run_commerce_graph 的 fns["snapshot"]/["require_same"]
- execute_metric_plan(plan, *, connection_factory) -> query20 envelope（工厂逐调用透传；后端拒绝码映射）
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]  # services/ → 仓根
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# ---- 固定信任根：MC-07C 正式 root adoption（scope 7a289a50… 与 adoption 9e099678… 由 root 签）----
MC07C_ADOPTION = {
    "path": "docs/implementation/runtime/MC-07C_root_adoption.json",
    "sha256": "9e0996784da24534ce220b5a18f360c7646e510c7beb90537e60b05b2e98a219",
}
ADOPTION_SOURCE_SHA256_MAP = {
    "services/commerce_metric_expansion/registry20.py": "a62ce028c0ae2860f8cc43bacab5aab805defb3db67d2135b24784553d5f9119",
    "services/commerce_metric_expansion/query20.py": "aec991fbbff8223ab9c6934b2539eed8314d0068fa6ae8955ba3579681b88d86",
    "config/metrics/commerce_metric_registry20_v1.json": "c5828d11e498d56bd114b0ae9bbe70058030e39a71a500685866a927e12a7e8b",
    "tests/commerce_metric_expansion/test_registry20.py": "3f986f2eeddd6e8b45dcfc6cf3bc4bcfda02feee2e96a037107bd4e9c00246ba",
    "tests/commerce_metric_expansion/test_query20.py": "54afa48750f60e0f3c2412b9c95fe2c759dbbc89e4b553d5ca1a347910c6811a",
}
SURFACE_BINDING_VERSION = "metric_chain_binding_v1"


class MetricBridgeRefused(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}:{detail}"[:400])
        self.code, self.detail = code, detail


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _adoption_file(repo: Path) -> Path:
    return repo / MC07C_ADOPTION["path"]


def verify_live_binding(*, repo: Path | None = None, adoption_map_override: dict | None = None) -> dict:
    """MC-07C adoption 文件 SHA == 常量；adoption.source_sha256_map == 常量；各文件实际字节 == 常量；
    再经已签 registry20.load_registry20 三方一致。全部在连接前；任一不符 → BINDING_DRIFT。"""
    repo = Path(repo) if repo is not None else REPO
    ap = _adoption_file(repo)
    if not ap.is_file():
        raise MetricBridgeRefused("BINDING_DRIFT", f"adoption_missing:{MC07C_ADOPTION['path']}")
    if sha256_file(ap) != MC07C_ADOPTION["sha256"]:
        raise MetricBridgeRefused("BINDING_DRIFT", f"adoption_sha:{MC07C_ADOPTION['path']}")
    adoption = json.loads(ap.read_text(encoding="utf-8"))
    declared = adoption_map_override or adoption.get("source_sha256_map")
    if declared != ADOPTION_SOURCE_SHA256_MAP:
        raise MetricBridgeRefused("BINDING_DRIFT", "adoption_source_sha256_map")
    live = {}
    for rel, expected in ADOPTION_SOURCE_SHA256_MAP.items():
        p = repo / rel
        got = sha256_file(p) if p.is_file() else None
        if got != expected:
            raise MetricBridgeRefused("BINDING_DRIFT", f"{rel} live={str(got)[:16]} expected={expected[:16]}")
        live[rel] = got
    from services.commerce_metric_expansion import registry20 as R20  # noqa: WPS433 — 已签装载器（零 DB）

    reg = R20.load_registry20()
    if reg["_registry_sha256"] != ADOPTION_SOURCE_SHA256_MAP["config/metrics/commerce_metric_registry20_v1.json"]:
        raise MetricBridgeRefused("BINDING_DRIFT", "registry_sha256_vs_adoption")
    v = reg["_verified"]
    return {
        "surface": SURFACE_BINDING_VERSION,
        "adoption": dict(MC07C_ADOPTION),
        "source_sha256_map": dict(ADOPTION_SOURCE_SHA256_MAP),
        "registry_version": reg["registry_version"],
        "registry_sha256": reg["_registry_sha256"],
        "backends": {k: dict(x) for k, x in v["backends"].items()},
        "adoptions": {k: dict(x) for k, x in v["adoptions"].items()},
        "parent_manifest": dict(v["parent_manifest"]),
        "fact_binding": dict(v["fact_binding"]),
        "parent": {
            "db": R20.ROOT_ADOPTED["parent_514"]["db"],
            "data_version": R20.ROOT_ADOPTED["parent_514"]["data_version"],
            "manifest_path": R20.ROOT_ADOPTED["parent_514"]["manifest_path"],
            "manifest_sha256": R20.ROOT_ADOPTED["parent_514"]["manifest_sha256"],
        },
        "root_scope": dict(R20.ROOT_ADOPTED["scope"]),
    }


def binding_snapshot() -> dict:
    """run_commerce_graph fns["snapshot"]：绑定 parent514 manifest / registry / backends / M19 binding。
    d6.active_data_version 沿用旧入口 versions0 取值口径（承载父库 DV）。"""
    b = verify_live_binding()
    b["d6"] = {"active_data_version": b["parent"]["data_version"], "physical_db": b["parent"]["db"]}
    return b


def require_binding_same(start: dict, end: dict) -> None:
    """fns["require_same"]：前后绑定逐键相等（无时间戳字段），漂移即拒绝。"""
    if not isinstance(start, dict) or not isinstance(end, dict) or start != end:
        diff = sorted(k for k in set(start or {}) | set(end or {}) if (start or {}).get(k) != (end or {}).get(k))
        raise MetricBridgeRefused("BINDING_DRIFT", f"snapshot_during_run:{diff}")


def _plan_args(plan: dict) -> tuple:
    """只从 plan 的结构化字段取参数；question_raw/其他键永不进入查询。"""
    if not isinstance(plan, dict) or plan.get("chain") != "metric_registry20" or plan.get("intent") != "metric_query":
        raise MetricBridgeRefused(
            "PLAN_SHAPE_INVALID", f"chain={plan.get('chain') if isinstance(plan, dict) else type(plan).__name__}"
        )
    w = plan.get("window") or {}
    code, group, params = plan.get("metric_code"), plan.get("group"), plan.get("params") or {}
    if (
        not isinstance(code, str)
        or not isinstance(group, str)
        or not isinstance(params, dict)
        or not isinstance(w.get("start"), str)
        or not isinstance(w.get("end"), str)
    ):
        raise MetricBridgeRefused("PLAN_SHAPE_INVALID", "window/group/params")
    return code, w["start"], w["end"], group, dict(params)


def execute_metric_plan(plan: dict, *, connection_factory) -> dict:
    """身份绑定先于连接 → 已签 query20.query_metric（工厂逐调用透传）→ 原 envelope。"""
    code, start, end, group, params = _plan_args(plan)
    binding = verify_live_binding()  # 零 DB；漂移即拒绝（factory0）
    if plan.get("registry_sha256") not in (None, binding["registry_sha256"]):
        raise MetricBridgeRefused("BINDING_DRIFT", "plan.registry_sha256 != live registry")
    from services.commerce_metric_expansion import query20 as Q  # noqa: WPS433

    try:
        env = Q.query_metric(code, start, end, group, params, connection_factory)
    except Q.Query20Refused as e:
        raise MetricBridgeRefused(f"query20:{e.code}", e.detail) from e
    env["binding"] = binding
    return env


def default_connection_factory():
    """已签 engine.default_connection_factory 函数本身（候选只读 root SELECT；不在本层连库）。"""
    from services.commerce_metric_expansion import engine

    return engine.default_connection_factory
