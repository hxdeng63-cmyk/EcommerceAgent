# -*- coding: utf-8 -*-
"""registry20（MC-07C）：版本化 20 指标注册表装载与机器校验（零 DB 连接；不改旧 catalog/engine/cli）。

信任模型：
- 信任根 = 代码内固定常量 ROOT_ADOPTED（root 已签 MC-07C scope / MC-07B2 / MC-07B1 adoption /
  M19 fact binding / 父 514 manifest 的真实 SHA）。注册表 JSON 自称的 SHA 不作信任依据，
  必须与常量逐项相等；后端源文件/采纳文件/绑定/manifest 的实际字节必须等于常量。
- MC_ROOT_NEXT 为可变续接指针，本模块不读它。
- 20 = 8 core8_cand_adapter + 11 engine_v4(profile=v4) + 1 m19_query；仅覆盖已签业务，不扩维度。
  core8 的 8 项依据 D07/M4 已签口径与 MC-07B2 签收，不要求其出现在 MC-01 的 12 份新合同中。
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
REGISTRY_REL = "config/metrics/commerce_metric_registry20_v1.json"

# ---- 固定不可变信任根（root 已签；来自 MC-07C scope 不可变见证与各 root adoption）----
ROOT_ADOPTED = {
    "scope": {"path": "docs/implementation/runtime/MC-07C_scope_and_ownership.json",
              "sha256": "7a289a502930da86df38e05b2fc09c171eb3f08d584feb5a9aa887545c36152c"},
    "backends": {
        "core8_cand_adapter": {
            "path": "services/commerce_metric_expansion/core8_cand_adapter.py",
            "sha256": "bc70c72d0dc3201538105cc0c352a75b8b115eefc0db1f4ccb02708d4eff7268",
            "adoption": "docs/implementation/runtime/MC-07B2_root_adoption.json",
            "adoption_sha256": "b874b19f096e1f315709c2e45e574ae1352d983ada3040848d4c5b5d637a412a"},
        "engine_v4": {
            "path": "services/commerce_metric_expansion/engine.py",
            "sha256": "a2ffcb7e6b403473f023f15d1110e0695b7acf183f71ba51d44395ee366e5aa5",
            "catalog_path": "services/commerce_metric_expansion/catalog.py",
            "catalog_sha256": "3e7fd7b5f56c183e60f70f2da51737e5a9347efc07921a626f7f5eb0f6abd684"},
        "m19_query": {
            "path": "services/commerce_metric_expansion/m19_query.py",
            "sha256": "3b13988d0d6861e2bb730ad962db2877885f46e289643363f95ae53a1676b125",
            "adoption": "docs/implementation/runtime/MC-07B1_root_adoption.json",
            "adoption_sha256": "4762e854c94bc1cedf95b1533ee3cc6a4f9d70965d0384902eeb24edbe1a8080"},
    },
    "fact_binding": {"path": "docs/implementation/runtime/M19_ADOPTED_FACT_BINDING_V1.json",
                     "sha256": "67078697857974f39598932fb77834e507d11fbf6c79ead06ceb2e9efd595b32"},
    "parent_514": {
        "db": "commerce_dw_cand_g514423729791",
        "data_version": "514423729791a8eb73e88c7bbfca4795405552728e42f1e0751e3bf9afc163f0",
        "manifest_path": "docs/implementation/DV-02/revision2/warehouse_runs/"
                         "b_8f61fb4d2d721259_69d11b9c/run_3bafae84d0fb/manifest.json",
        "manifest_sha256": "bba39105016521ce3846fc10e0b9511dc76942710bb7c6075ebe7dbad98533b2"},
}
EXPECTED_CODES = tuple(f"M{i:02d}" for i in range(1, 21))  # M01..M20（恰好 20）
BACKEND_COUNTS = {"core8_cand_adapter": 8, "engine_v4": 11, "m19_query": 1}
METRIC_ID_RE = re.compile(r"^m\d{2}_[a-z0-9_]+$")
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
# 已签后端的参数枚举（与 catalog.EXPECTED_ENUM_SETS / core8 CATEGORY_RE / m19 ALLOWED_SOURCE 同源）
SIGNED_ENUMS = {
    "status_scope": {"delivered", "all_status"},
    "freight_caliber": {"order_freight", "item_freight"},
    "duration_caliber": {"ts_precise", "natural_day"},
    "text_caliber": {"body_text", "any_text"},
    "measure": {"theme_share", "coverage"},
    "source": {"rules_v2"},
}
M19_UNAVAILABLE_SOURCES = ("rules_v1", "human_gold")


class Registry20Error(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}:{detail}"[:400])
        self.code, self.detail = code, detail


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _rel(target: str, what: str) -> Path:
    if not isinstance(target, str) or not target.strip():
        raise Registry20Error(f"{what}_invalid", repr(target)[:80])
    q = Path(target)
    if q.is_absolute() or ".." in q.parts:
        raise Registry20Error(f"{what}_invalid", target)
    p = (REPO / q).resolve(strict=False)
    if REPO.resolve(strict=False) not in p.parents:
        raise Registry20Error(f"{what}_invalid", target)
    return p


def _expect_file(target: str, expect_sha: str, what: str) -> dict:
    p = _rel(target, f"{what}_path")
    if not p.is_file():
        raise Registry20Error(f"{what}_missing", target)
    got = sha256_file(p)
    if got != expect_sha:
        raise Registry20Error(f"{what}_sha_mismatch", f"{target} live={got[:16]} expected={expect_sha[:16]}")
    return {"path": target, "sha256": got}


def _validate_structure(reg: dict) -> None:
    if reg.get("artifact") != "commerce_metric_registry20" or reg.get("registry_version") != "v1":
        raise Registry20Error("registry_identity_invalid", f"{reg.get('artifact')}/{reg.get('registry_version')}")
    mets = reg.get("metrics")
    if not isinstance(mets, list) or len(mets) != 20 or reg.get("count") != 20:
        raise Registry20Error("registry_count_not_20", str(len(mets) if isinstance(mets, list) else None))
    codes, ids, counts = [], [], {"core8_cand_adapter": 0, "engine_v4": 0, "m19_query": 0}
    for m in mets:
        for k in ("code", "metric_id", "name", "backend", "groups_allowed", "default_group", "unit",
                  "value_kind", "multi_row", "params", "time_attribution", "window_contract", "null_conventions",
                  "caliber_refs"):
            if k not in m:
                raise Registry20Error("metric_field_missing", f"{m.get('code')}:{k}")
        code = m["code"]
        if not isinstance(code, str) or not re.fullmatch(r"M(0[1-9]|1[0-9]|20)", code):
            raise Registry20Error("metric_code_invalid", repr(code))
        if not isinstance(m["metric_id"], str) or not METRIC_ID_RE.fullmatch(m["metric_id"]) \
                or not m["metric_id"].startswith(code.lower() + "_"):
            raise Registry20Error("metric_id_invalid", f"{code}:{m['metric_id']}")
        if m["backend"] not in counts:
            raise Registry20Error("backend_invalid", f"{code}:{m['backend']}")
        counts[m["backend"]] += 1
        g = m["groups_allowed"]
        if not (isinstance(g, list) and g and set(g) <= {"scalar", "month"} and m["default_group"] in g):
            raise Registry20Error("groups_invalid", f"{code}:{g}")
        if not isinstance(m["multi_row"], bool) or not isinstance(m["unit"], str) or not m["unit"]:
            raise Registry20Error("shape_invalid", code)
        for p in m["params"]:
            if set(p) - {"name", "enum", "default", "note", "unavailable"} or "name" not in p or "enum" not in p:
                raise Registry20Error("param_shape_invalid", f"{code}:{p}")
            if p["default"] is not None and isinstance(p["enum"], list) and p["default"] not in p["enum"]:
                raise Registry20Error("param_default_invalid", f"{code}:{p['name']}")
            if p["name"] in SIGNED_ENUMS and set(p["enum"]) != SIGNED_ENUMS[p["name"]]:
                raise Registry20Error("param_enum_drift", f"{code}:{p['name']}:{p['enum']}")
        for ref in m["caliber_refs"]:
            if not isinstance(ref.get("sha256"), str) or not HEX64_RE.fullmatch(ref["sha256"]):
                raise Registry20Error("caliber_ref_invalid", f"{code}:{ref.get('path')}")
        codes.append(code)
        ids.append(m["metric_id"])
    if sorted(codes) != sorted(EXPECTED_CODES) or len(set(codes)) != 20:
        raise Registry20Error("metric_codes_not_M01_M20", str(sorted(codes)))
    if len(set(ids)) != 20:
        raise Registry20Error("metric_id_duplicate", "")
    if counts != BACKEND_COUNTS or reg.get("backend_counts") != BACKEND_COUNTS:
        raise Registry20Error("backend_counts_mismatch", str(counts))
    # 逐项默认 group 必须明确；月对齐指标默认 month；仅 scalar 指标默认 scalar
    for m in mets:
        if m["code"] in ("M10", "M11") and m["default_group"] != "month":
            raise Registry20Error("default_group_invalid", m["code"])
        if m["code"] in ("M15", "M16") and m["groups_allowed"] != ["scalar"]:
            raise Registry20Error("groups_invalid", m["code"])
    if {m["code"] for m in mets if m["backend"] == "m19_query"} != {"M19"}:
        raise Registry20Error("m19_single_entry_violated", "")


def _verify_root(reg: dict) -> dict:
    """注册表自称 vs 固定信任根 vs 实际文件字节（三方一致）。"""
    ra = reg.get("root_adopted") or {}
    if ra.get("scope") != ROOT_ADOPTED["scope"]:
        raise Registry20Error("scope_declaration_mismatch", str(ra.get("scope"))[:80])
    scope = _expect_file(ROOT_ADOPTED["scope"]["path"], ROOT_ADOPTED["scope"]["sha256"], "scope")
    scope_w = json.loads(_rel(scope["path"], "scope_path").read_text(encoding="utf-8")).get("immutable_source_witnesses") or {}
    verified = {"scope": scope, "backends": {}, "adoptions": {}, "fact_binding": None, "parent_manifest": None}
    declared = ra.get("backends") or {}
    if set(declared) != set(ROOT_ADOPTED["backends"]):
        raise Registry20Error("backend_set_mismatch", str(sorted(declared)))
    for name, pin in ROOT_ADOPTED["backends"].items():
        d = declared.get(name) or {}
        for k in ("path", "sha256"):
            if d.get(k) != pin[k]:
                raise Registry20Error("backend_declaration_mismatch", f"{name}:{k}")
        if d.get("adoption") != pin.get("adoption") or d.get("adoption_sha256") != pin.get("adoption_sha256"):
            raise Registry20Error("adoption_declaration_mismatch", name)
        live = _expect_file(pin["path"], pin["sha256"], f"backend_{name}")
        if scope_w.get(pin["path"]) != pin["sha256"]:
            raise Registry20Error("backend_not_in_root_scope_witnesses", pin["path"])
        verified["backends"][name] = live
        if pin.get("adoption"):  # engine_v4 的信任仅来自 root scope 见证（无单独 adoption 文件）
            verified["adoptions"][name] = _expect_file(pin["adoption"], pin["adoption_sha256"], f"adoption_{name}")
        if name == "engine_v4":
            if d.get("catalog_path") != pin["catalog_path"] or d.get("catalog_sha256") != pin["catalog_sha256"]:
                raise Registry20Error("backend_declaration_mismatch", "engine_v4:catalog")
            verified["backends"]["catalog"] = _expect_file(pin["catalog_path"], pin["catalog_sha256"], "backend_catalog")
            if scope_w.get(pin["catalog_path"]) != pin["catalog_sha256"]:
                raise Registry20Error("backend_not_in_root_scope_witnesses", pin["catalog_path"])
    fb = ROOT_ADOPTED["fact_binding"]
    if ra.get("fact_binding") != fb:
        raise Registry20Error("fact_binding_declaration_mismatch", str(ra.get("fact_binding"))[:80])
    fbp = _expect_file(fb["path"], fb["sha256"], "fact_binding")
    binding = json.loads(_rel(fb["path"], "binding_path").read_text(encoding="utf-8"))
    par = binding["parent"]
    if (par["db"], par["data_version"], par["manifest"], par["manifest_sha256"]) != (
            ROOT_ADOPTED["parent_514"]["db"], ROOT_ADOPTED["parent_514"]["data_version"],
            ROOT_ADOPTED["parent_514"]["manifest_path"], ROOT_ADOPTED["parent_514"]["manifest_sha256"]):
        raise Registry20Error("binding_parent_mismatch", par["db"])
    if ra.get("parent_514") != ROOT_ADOPTED["parent_514"]:
        raise Registry20Error("parent_declaration_mismatch", str(ra.get("parent_514"))[:80])
    verified["fact_binding"] = fbp
    verified["parent_manifest"] = _expect_file(par["manifest"], par["manifest_sha256"], "parent_manifest")
    man = json.loads(_rel(par["manifest"], "manifest_path").read_text(encoding="utf-8"))
    if man.get("db") != par["db"] or man.get("data_version") != par["data_version"]:
        raise Registry20Error("parent_manifest_content_mismatch", str(man.get("db")))
    verified["binding_themes"] = sorted(binding["verified_fact_values"]["themes"])
    return verified


def _verify_against_signed_backends(reg: dict, verified: dict) -> None:
    """与已签后端常量交叉核对（import 不连库）：core8.METRICS / catalog v4 集合 / m19 MEASURES+themes。"""
    from services.commerce_metric_expansion import catalog as catmod  # noqa: WPS433
    from services.commerce_metric_expansion import core8_cand_adapter as C8  # noqa: WPS433
    from services.commerce_metric_expansion import m19_query  # noqa: WPS433
    by = {m["backend"]: m for m in reg["metrics"]}
    core8_ids = {m["code"] for m in reg["metrics"] if m["backend"] == "core8_cand_adapter"}
    if core8_ids != set(C8.METRICS) or set(C8.GROUP_OK) != core8_ids:
        raise Registry20Error("core8_set_drift", str(sorted(core8_ids ^ set(C8.METRICS))))
    for m in reg["metrics"]:
        if m["backend"] == "core8_cand_adapter":
            if tuple(m["groups_allowed"]) != C8.GROUP_OK[m["code"]]:
                raise Registry20Error("core8_groups_drift", m["code"])
            if C8.UNIT[m["code"]] != m["unit"]:
                raise Registry20Error("core8_unit_drift", m["code"])
    v4_ids = {m["metric_id"] for m in reg["metrics"] if m["backend"] == "engine_v4"}
    if v4_ids != set(catmod.PROFILE_METRIC_SETS["v4"]):
        raise Registry20Error("engine_v4_set_drift", str(sorted(v4_ids ^ set(catmod.PROFILE_METRIC_SETS["v4"]))))
    for m in reg["metrics"]:  # engine 参数枚举 == 已签 catalog.EXPECTED_ENUM_SETS[f"{code}_{param}"]
        if m["backend"] == "engine_v4":
            for p in m["params"]:
                signed = catmod.EXPECTED_ENUM_SETS.get(f"{m['code'].lower()}_{p['name']}")
                if signed is None or set(p["enum"]) != set(signed):
                    raise Registry20Error("engine_enum_drift", f"{m['code']}:{p['name']}")
    m19 = [m for m in reg["metrics"] if m["backend"] == "m19_query"]
    pm = {p["name"]: p for p in m19[0]["params"]}
    if set(pm["measure"]["enum"]) != set(m19_query.MEASURES) or set(pm["source"]["enum"]) != {m19_query.ALLOWED_SOURCE} \
            or tuple(pm["source"]["unavailable"]) != m19_query.UNAVAILABLE_SOURCES:
        raise Registry20Error("m19_enum_drift", "")
    if sorted(pm["theme"]["enum"]) != verified["binding_themes"]:
        raise Registry20Error("m19_theme_drift", str(verified["binding_themes"]))
    if tuple(m19[0]["groups_allowed"]) != m19_query.GROUPS:
        raise Registry20Error("m19_groups_drift", "")


def load_registry20(path: Path | None = None) -> dict:
    """装载+校验（零 DB 连接；不读 MC_ROOT_NEXT）。返回带 _registry_sha256/_verified 的注册表副本。"""
    p = path or _rel(REGISTRY_REL, "registry_path")
    if not p.is_file():
        raise Registry20Error("registry_missing", str(p))
    try:
        reg = json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        raise Registry20Error("registry_unparseable", str(p)) from None
    reg["_registry_path"] = str(p if path is None else Path(path))
    reg["_registry_sha256"] = sha256_file(p)
    _validate_structure(reg)
    verified = _verify_root(reg)
    _verify_against_signed_backends(reg, verified)
    reg["_verified"] = verified
    return reg


def get_entry(reg: dict, metric_code: str) -> dict:
    """按 code（M01）或 metric_id 精确解析；不模糊匹配。"""
    for m in reg["metrics"]:
        if m["code"] == metric_code or m["metric_id"] == metric_code:
            return m
    raise Registry20Error("metric_code_invalid", repr(metric_code)[:60])


def param_spec(entry: dict) -> dict:
    return {p["name"]: p for p in entry["params"]}


def list_codes(reg: dict) -> list[dict]:
    """列表（不连库）：code/metric_id/backend/groups/default/unit/multi_row。"""
    return [{"code": m["code"], "metric_id": m["metric_id"], "backend": m["backend"],
             "groups_allowed": m["groups_allowed"], "default_group": m["default_group"],
             "unit": m["unit"], "value_kind": m["value_kind"], "multi_row": m["multi_row"],
             "params": [p["name"] for p in m["params"]]} for m in reg["metrics"]]


if __name__ == "__main__":
    import sys
    try:
        r = load_registry20()
        print(json.dumps({"registry_sha256": r["_registry_sha256"], "count": 20, "metrics": list_codes(r)},
                         ensure_ascii=False, indent=1))
        sys.exit(0)
    except Registry20Error as e:
        print(json.dumps({"refused": True, "code": e.code, "detail": e.detail}, ensure_ascii=False))
        sys.exit(2)
