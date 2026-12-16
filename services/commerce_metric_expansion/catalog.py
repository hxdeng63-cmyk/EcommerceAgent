# -*- coding: utf-8 -*-
"""catalog 装载与机器校验（v2 加固：固定不可变 warehouse 身份元组 + 真实 manifest 内容交叉核对）。

root 预检缺口修复：
- 旧版仅核"catalog 自称的 SHA == 引用文件实际 SHA"（自洽），未与已签上下文比对——
  篡改 data_version/physical_db 仍被接受，且编译器会据篡改值生成主库 SQL。
- v2：期望身份为代码内固定常量（来自已签 MC-01 adoption/MC-02 scope 上下文），catalog 值、
  引用文件实际字节、真实 manifest 内容三方必须一致；可信路径不可被 catalog 自由改指。
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CATALOG_PATH = REPO / "config/metrics/commerce_metric_expansion_v1.json"
CATALOG_PATH_V2 = REPO / "config/metrics/commerce_metric_expansion_v2.json"
CATALOG_PATH_V3 = REPO / "config/metrics/commerce_metric_expansion_v3.json"
CATALOG_PATH_V4 = REPO / "config/metrics/commerce_metric_expansion_v4.json"

# ---- 固定不可变身份（已签上下文；catalog 不可改指；v1/v2 profile 共用同一绑定）----
EXPECTED = {
    "physical_db": "commerce_dw_cand_g514423729791",
    "data_version": "514423729791a8eb73e88c7bbfca4795405552728e42f1e0751e3bf9afc163f0",
    "manifest_path": "docs/implementation/DV-02/revision2/warehouse_runs/"
                     "b_8f61fb4d2d721259_69d11b9c/run_3bafae84d0fb/manifest.json",
    "manifest_sha256": "bba39105016521ce3846fc10e0b9511dc76942710bb7c6075ebe7dbad98533b2",
    "upstream_contract_path": "docs/implementation/MC-01/revision3/metric_contracts_v2.json",
    "upstream_contract_sha256": "eb25ee54343a0cea13e21d3fe404951f2db4ab9f1e69273297b410c4d1daafdd",
}
EXPECTED_ENUM_SETS = {
    "supported_groupings": {"scalar", "month"},
    "m05_status_scope": {"delivered", "all_status"},
    "m06_freight_caliber": {"order_freight", "item_freight"},
    "m12_duration_caliber": {"ts_precise", "natural_day"},
    "m20_text_caliber": {"body_text", "any_text"},
    "m18_status_scope": {"delivered", "all_status"},
}
# profile → 允许的 metric 集合（v1=A3；v2=A+B6；v3=A+B+C10——请求指标必须属于所选 profile）
EXPECTED_METRIC_IDS = {"m03_goods_unit_sales_delivered", "m05_payment_value_sum",
                       "m06_freight_amount_delivered"}
EXPECTED_METRIC_IDS_V2 = EXPECTED_METRIC_IDS | {"m07_order_cancel_rate",
                                                 "m08_observed_distinct_customers",
                                                 "m09_observed_repeat_purchase_rate"}
EXPECTED_METRIC_IDS_V3 = EXPECTED_METRIC_IDS_V2 | {"m12_avg_delivery_duration",
                                                   "m14_ontime_delivery_rate",
                                                   "m17_review_record_bad_rate",
                                                   "m20_review_comment_coverage"}
EXPECTED_METRIC_IDS_V4 = EXPECTED_METRIC_IDS_V3 | {"m18_payment_type_value_share"}
PROFILE_METRIC_SETS = {"v1": EXPECTED_METRIC_IDS, "v2": EXPECTED_METRIC_IDS_V2,
                       "v3": EXPECTED_METRIC_IDS_V3, "v4": EXPECTED_METRIC_IDS_V4}
PROFILE_CATALOG_PATHS = {"v1": CATALOG_PATH, "v2": CATALOG_PATH_V2,
                          "v3": CATALOG_PATH_V3, "v4": CATALOG_PATH_V4}
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
_ENUM_RE = re.compile(r"^[a-z0-9_]+$")


class CatalogError(Exception):
    pass


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load_catalog(path: Path | None = None, profile: str = "v1") -> dict:
    """装载并校验；默认 profile=v1（原行为字节兼容）。path 显式给出时按文件声明的版本核验。"""
    if profile not in PROFILE_METRIC_SETS:
        raise CatalogError(f"profile_unknown:{profile}")
    p = path or PROFILE_CATALOG_PATHS[profile]
    if not p.is_file():
        raise CatalogError(f"catalog_missing:{p}")
    try:
        cat = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        raise CatalogError(f"catalog_unparseable:{type(e).__name__}") from None
    cat["_catalog_sha256"] = sha256_file(p)
    _validate(cat)
    _verify_identity(cat)
    return cat


def _validate(cat: dict) -> None:
    version = cat.get("catalog_version")
    if version not in ("v1", "v2", "v3", "v4"):
        raise CatalogError("catalog_version_unsupported")
    expected_ids = PROFILE_METRIC_SETS[version]
    if version in ("v2", "v3", "v4") and cat.get("profile") != version:
        raise CatalogError("profile_field_mismatch")
    wb = cat.get("warehouse_binding") or {}
    for k in ("physical_db", "data_version", "manifest_path", "manifest_sha256"):
        v = wb.get(k)
        if not v or not isinstance(v, str):
            raise CatalogError(f"warehouse_binding_missing:{k}")
    if not _HEX64_RE.match(wb["manifest_sha256"]):
        raise CatalogError("manifest_sha_not_hex64")
    mets = cat.get("metrics") or {}
    if set(mets) != expected_ids:
        raise CatalogError("metric_set_mismatch")
    for mid, m in mets.items():
        for k in ("spec_code", "unit", "aggregation", "relations", "population_predicates",
                  "date_field", "canonical_sql_keys"):
            if not m.get(k):
                raise CatalogError(f"metric_field_missing:{mid}:{k}")
        for r in m["relations"]:
            if not _ENUM_RE.match(r.get("relation_id", "")):
                raise CatalogError(f"relation_id_illegal:{mid}:{r.get('relation_id')}")
            for c in r.get("columns", []):
                if not _ENUM_RE.match(c):
                    raise CatalogError(f"column_id_illegal:{mid}:{c}")
        for prm in m.get("parameters", []):
            for ev in prm.get("enum", []):
                if not _ENUM_RE.match(ev):
                    raise CatalogError(f"enum_value_illegal:{mid}:{ev}")
    # 运行时枚举集合必须与已批集合完全一致（不是仅格式合法）
    rc = cat.get("runtime_capability") or {}
    if set(rc.get("supported_groupings") or []) != EXPECTED_ENUM_SETS["supported_groupings"]:
        raise CatalogError("enum_set_mismatch:supported_groupings")
    pe = rc.get("parameter_enums") or {}
    # 枚举键按版本分级：v1/v2=m05/m06；v3 另需 m12/m20；v4 另需 m18（存在即必须与已批集合全等）
    required_enum_keys = ["m05_status_scope", "m06_freight_caliber"]
    if version == "v3":
        required_enum_keys += ["m12_duration_caliber", "m20_text_caliber"]
    elif version == "v4":
        required_enum_keys += ["m12_duration_caliber", "m20_text_caliber", "m18_status_scope"]
    for key in ("m05_status_scope", "m06_freight_caliber", "m12_duration_caliber",
                "m20_text_caliber", "m18_status_scope"):
        got = pe.get(key)
        if key in required_enum_keys and set(got or []) != EXPECTED_ENUM_SETS[key]:
            raise CatalogError(f"enum_set_mismatch:{key}")
        if key not in required_enum_keys and got is not None and set(got) != EXPECTED_ENUM_SETS[key]:
            raise CatalogError(f"enum_set_mismatch:{key}")


def _verify_identity(cat: dict) -> None:
    """三方一致：catalog 值 == 固定期望 == 引用文件真实字节/内容。"""
    wb = cat["warehouse_binding"]
    # 1) catalog 声明值必须等于固定已签期望（不可改指新库/新版本/新 manifest/新上游）
    for k, exp in EXPECTED.items():
        got = wb.get(k) if k in ("physical_db", "data_version", "manifest_path", "manifest_sha256") \
            else (cat.get("authority", {}).get("upstream_contract", {}) or {}).get(
                "path" if k.endswith("path") else "sha256")
        if got != exp:
            raise CatalogError(f"identity_mismatch:{k}:got={str(got)[:24]}…")
    # 2) 引用文件真实字节 == 固定期望 SHA
    mf = REPO / wb["manifest_path"]
    if not mf.is_file() or sha256_file(mf) != EXPECTED["manifest_sha256"]:
        raise CatalogError("warehouse_manifest_sha_mismatch")
    up = REPO / EXPECTED["upstream_contract_path"]
    if not up.is_file() or sha256_file(up) != EXPECTED["upstream_contract_sha256"]:
        raise CatalogError("upstream_contract_sha_mismatch")
    # 3) 真实 manifest 内容交叉核对（不是 catalog 自称）：顶层 db/data_version 必须一致
    try:
        man = json.loads(mf.read_text(encoding="utf-8"))
    except Exception as e:
        raise CatalogError(f"manifest_unparseable:{type(e).__name__}") from None
    if man.get("db") != EXPECTED["physical_db"]:
        raise CatalogError("manifest_content_db_mismatch")
    if man.get("data_version") != EXPECTED["data_version"]:
        raise CatalogError("manifest_content_data_version_mismatch")
    # 4) 上游契约结构核对：已批合同必须实际包含本 catalog 全部 metric_id_draft
    try:
        con = json.loads(up.read_text(encoding="utf-8"))
    except Exception as e:
        raise CatalogError(f"upstream_unparseable:{type(e).__name__}") from None
    contracts = con.get("contracts") or {}
    for mid in expected_ids_of(cat):
        c = contracts.get(mid[:3].upper()) or {}
        if c.get("metric_id_draft") != mid:
            raise CatalogError(f"upstream_metric_missing:{mid}")


def expected_ids_of(cat: dict) -> set:
    return PROFILE_METRIC_SETS[cat.get("catalog_version", "v1")]
