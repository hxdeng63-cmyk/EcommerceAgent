"""D06 共享身份模块 v3：语义盐清单含 release/oracle_map；tests=校验元数据；9 源漂移预检。"""

from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

REPO_DEFAULT = Path(__file__).resolve().parents[1]


def _sha_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def _sha_self() -> str:
    return _sha_file(Path(__file__).resolve())


def semantic_inputs(repo: Path) -> dict:
    """业务语义盐（变化→新代次目标）。测试文件=校验元数据（verify_meta），不当业务盐。"""
    return {
        "raw_snapshot_hash": None,
        "metrics_contract_sha256": _sha_file(repo / "config/metrics/commerce_metrics_v1.json"),
        "coverage_status_sha256": _sha_file(repo / "docs/implementation/D04/monthly_coverage_status.json"),
        "oracle_map_sha256": _sha_file(repo / "docs/implementation/runtime/D06_D04_oracle_map.json"),
        "m13_guidance_sha256": _sha_file(repo / "docs/implementation/runtime/D06_m13_guidance_correction.json"),
        "ddl_template_sha256": _sha_file(repo / "warehouse/sql/doris/ddl_commerce_dw.sql"),
        "loader_semantic_sha256": _sha_file(repo / "etl/d06_load_doris.py"),
        "transform_semantic_sha256": _sha_file(repo / "etl/d06_transform_dq.py"),
        "transport_security_sha256": _sha_file(repo / "etl/transport_doris.py"),
        "identity_module_sha256": _sha_self(),
        "release_semantic_sha256": (
            _sha_file(repo / "etl/d06_release.py") if (repo / "etl/d06_release.py").exists() else None
        ),
        "dq10_semantic_sha256": (_sha_file(repo / "etl/d06_dq10.py") if (repo / "etl/d06_dq10.py").exists() else None),
    }


def verify_meta(repo: Path) -> dict:
    """校验元数据（测试 hash——不进业务盐）。"""
    out = {}
    tp = repo / "tests/etl/test_transport_security.py"
    if tp.exists():
        out["security_tests_sha256"] = _sha_file(tp)
    return out


def precheck_sources(repo: Path) -> dict:
    big = repo / "big_data"
    files = {
        "customers": "olist_customers_dataset.csv",
        "geolocation": "olist_geolocation_dataset.csv",
        "orders": "olist_orders_dataset.csv",
        "order_items": "olist_order_items_dataset.csv",
        "order_payments": "olist_order_payments_dataset.csv",
        "order_reviews": "olist_order_reviews_dataset.csv",
        "products": "olist_products_dataset.csv",
        "sellers": "olist_sellers_dataset.csv",
        "category_translation": "product_category_name_translation.csv",
    }
    man = json.loads((repo / "data/manifests/table_manifests.json").read_text(encoding="utf-8"))
    sel = man["dataset_version_block"]["selected_files"]
    per = {}
    ok = True
    for k, fname in files.items():
        actual = _sha_file(big / fname)
        exp = man["tables"][k]["sha256"] if k == "geolocation" else sel.get(k)
        per[k] = {"actual": actual, "expected": exp, "match": actual == exp}
        ok = ok and (actual == exp)
    return {"all_match": ok, "per_file": per}


def compute_data_version(repo: Path, precheck: dict) -> tuple[str, dict]:
    inputs = semantic_inputs(repo)
    raw = hashlib.sha256(
        json.dumps(
            {k: v["actual"] for k, v in precheck["per_file"].items()}, sort_keys=True, separators=(",", ":")
        ).encode()
    ).hexdigest()
    inputs["raw_snapshot_hash"] = raw
    dv = hashlib.sha256(json.dumps(inputs, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return dv, {"inputs": inputs, "raw_snapshot_hash": raw, "precheck": precheck, "verify_meta": verify_meta(repo)}


def candidate_db(repo: Path, enforce_precheck: bool = True) -> tuple[str, str, dict]:
    pre = precheck_sources(repo)
    if enforce_precheck and not pre["all_match"]:
        bad = [k for k, v in pre["per_file"].items() if not v["match"]]
        raise SystemExit(f"SOURCE DRIFT: {bad} 与已批逐文件 baseline 不符——阻断")
    dv, det = compute_data_version(repo, pre)
    return f"commerce_dw_cand_g{dv[:12]}", dv, det


def resolve_loaded_target(repo: Path, manifest_path: str | None) -> tuple[str, str, dict]:
    """显式 manifest 绑定：验证 db/data_version==当前派生/九源 hash/语义 hash 全一致——
    不一致拒绝（不隐式换 DB）。返回 (db, dv, manifest)。"""
    mp = Path(manifest_path) if manifest_path else None
    if mp is None or not mp.exists():
        raise SystemExit(
            "transform requires explicit --manifest (loader manifest.json)——拒绝 mtime 猜测/旧数据+新身份混用"
        )
    m = json.loads(mp.read_text(encoding="utf-8"))
    gen = m.get("physical_generation_id", "primary")
    db, dv, gen, det = candidate_target(repo, generation=gen)
    if m.get("db") != db:
        raise SystemExit(
            f"manifest db={m.get('db')} != 当前代次候选 {db}——旧物理数据+新身份禁止混用；"
            "请以冻结代码重载新版本目标（旧试跑 superseded）"
        )
    if str(m.get("data_version")) != str(dv):
        raise SystemExit(f"manifest data_version={m.get('data_version')} != 当前 {dv}——需重载新版本目标")
    for k, v in det["precheck"]["per_file"].items():
        if not v["match"]:
            raise SystemExit(f"SOURCE DRIFT {k}")
    lm = m.get("identity_inputs") or {}
    for k, v in det["inputs"].items():
        if k in lm and str(lm[k]) != str(v):
            raise SystemExit(f"semantic hash mismatch {k}: manifest={lm[k]} current={v}")
    return db, dv, m


def norm_double(s: str) -> str:
    """DOUBLE 文本规范：float 最短往返表示（IEEE 754 双向可逆）。"""
    return repr(float(s))


def geo_multiset_double(repo: Path, cur, db: str) -> dict:
    """geo 内容守恒（DQ01 geo_integrity）：源 CSV 文本按 DOUBLE 规范 vs 库原 DOUBLE 取值——
    同一规范比较 zip/lat/lng/city/state 及重复次数；不引入验证器舍入。"""
    big = repo / "big_data"
    src = Counter()
    with open(big / "olist_geolocation_dataset.csv", encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f)
        h = next(rd)
        ix = [
            h.index(c)
            for c in (
                "geolocation_zip_code_prefix",
                "geolocation_lat",
                "geolocation_lng",
                "geolocation_city",
                "geolocation_state",
            )
        ]
        for c in rd:
            src[(c[ix[0]], norm_double(c[ix[1]]), norm_double(c[ix[2]]), c[ix[3]], c[ix[4]])] += 1
    cur.execute(f"""SELECT geolocation_zip_code_prefix, geolocation_lat, geolocation_lng,
        geolocation_city, geolocation_state, COUNT(*) FROM {db}.ods_geolocation
        GROUP BY 1,2,3,4,5""")
    dbc = Counter()
    diffs = []
    for z, lat, lng, city, st, n in cur.fetchall():
        k = (z, norm_double(str(lat)), norm_double(str(lng)), city, st)
        dbc[k] += n
        if src.get(k) != n:
            diffs.append({"key": k, "src_n": src.get(k, 0), "db_n": n})
    return {
        "method": "DOUBLE repr roundtrip（float 最短表示双向可逆；无验证器舍入）",
        "src_groups": len(src),
        "db_groups": len(dbc),
        "src_rows": sum(src.values()),
        "db_rows": sum(dbc.values()),
        "mismatched": len(diffs),
        "diff_detail": diffs[:20],
        "double_multiset_equal": (not diffs and len(src) == len(dbc) and sum(src.values()) == sum(dbc.values())),
    }


def geo_multiset_decimal20_superseded(repo: Path, cur, db: str) -> dict:
    """[superseded 验证方法] DECIMAL(20,15) CAST 比较——引入验证器自身舍入
    （DOUBLE 17 位>15 位截断）；真实差异记录保留（d06_results.geo_checks.decimal_20_15）。"""
    return {
        "superseded": True,
        "historical_result": "mismatched=部分组（DECIMAL 截断伪差异）；文本往返/DOUBLE 规范已证全等",
    }


# ---- generation 接口（决定2）：logical DV 与 physical_generation_id/db 分列 ----
GENERATIONS = ("primary", "rehearsal_b")  # 枚举；不入业务语义盐/不含时间随机数


def derive_generation_db(dv: str, generation: str) -> str:
    """可信 derive：primary=commerce_dw_cand_g{dv12}；rehearsal_b=同 base+_r01 后缀。"""
    if generation not in GENERATIONS:
        raise SystemExit(f"refusing generation {generation}: not in {GENERATIONS}")
    base = f"commerce_dw_cand_g{dv[:12]}"
    return base if generation == "primary" else base + "_r01"


def candidate_target(
    repo: Path, generation: str = "primary", enforce_precheck: bool = True
) -> tuple[str, str, str, dict]:
    """(db, dv, generation, details)——候选目标=derive(dv, generation)。"""
    pre = precheck_sources(repo)
    if enforce_precheck and not pre["all_match"]:
        bad = [k for k, v in pre["per_file"].items() if not v["match"]]
        raise SystemExit(f"SOURCE DRIFT: {bad}——阻断")
    dv, det = compute_data_version(repo, pre)
    return derive_generation_db(dv, generation), dv, generation, det
