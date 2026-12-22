"""M5-07 投影 v1 真实只读 SQL 验证探针（所有权：evaluation/commerce/runner/verify_projection_v1.py，新文件）。

目的：经生产真实路径（cohort_stats + render_template/execute_m4）验证新增投影所需的全部
cohort/总体/排除分列/去重/单月/ISO window 真实返回，并与独立锚（M4 已批 oracle 记录=原始 CSV
独立重算之公开件）只读对照。锚仅用于本探针对账——绝不进入 DUT/运行模块。

边界：只读 SELECT；有界（row_cap≤10/timeout 60s）；零凭据打印；不 ETL；不改共享表；
preformal 探针——明确非模型正确率、非正式 40。结果写 JSON（本次运行真实时钟/退出码由调用方记录）。
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
for p in (str(REPO / "services"), str(REPO / "etl")):
    if p not in sys.path:
        sys.path.insert(0, p)

import m4_doris_client as m4d  # noqa: E402
from logistics_review_analysis import cohort_stats  # noqa: E402
from m4_query_filters import EvidenceFilterSpec  # noqa: E402

ORACLE = REPO / "docs/implementation/runtime/M4_independent_oracles/oracles.json"


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _row1(res: dict) -> dict:
    assert len(res["rows"]) == 1, f"expect 1 row got {len(res['rows'])}"
    return {k: (None if v is None else str(v)) for k, v in zip(res["columns"], res["rows"][0], strict=False)}


def main() -> int:
    oracle = json.loads(ORACLE.read_text(encoding="utf-8"))["cases"]
    out = {
        "record_type": "M5-07 投影 v1 真实只读 SQL 验证探针（生产路径；独立锚只读对照）",
        "started_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
        "oracle_anchor_sha256": _sha(ORACLE),
        "probes": [],
        "failures": [],
    }

    def check(name, got, want):
        ok = got == want
        out["probes"].append({"probe": name, "got": got, "anchor": want, "match": ok})
        if not ok:
            out["failures"].append(f"{name}: got={got} anchor={want}")

    # 1) 全局 delivered_valid cohort（生产 cohort_stats 真实路径；对照 C02）
    spec = EvidenceFilterSpec.from_structured_filter({})
    c = cohort_stats(spec)
    c02 = oracle["C02_global_delivered_valid"]
    check("P1_cohort_global.delivered_valid_orders", c["delivered_valid_orders"], c02["orders"])
    check("P1_cohort_global.rated_orders", c["rated_orders"], c02["rated"])
    check("P1_cohort_global.bad_1_2_orders", c["bad_1_2_orders"], c02["bad_1_2_orders"])
    check("P1_cohort_global.m13_eligible_orders", c["m13_eligible_orders"], c02["m13_eligible"])
    check(
        "P1_cohort_global.m13_excluded_in_delivered",
        c["m13_excluded_in_delivered"],
        c02["orders"] - c02["m13_eligible"],
    )
    check("P1_cohort_global.late_orders_full", c["late_orders_full"], c02["late_eligible"])
    check("P1_cohort_global.on_time_orders_full", c["on_time_orders_full"], c02["on_time_eligible"])

    # 2) 全平台订单总体（已批模板真实执行；对照 C01）
    res = m4d.execute_m4(m4d.render_template("m4_stats_global_all.sql", None), row_cap=5, timeout_s=60)
    r = _row1(res)
    c01 = oracle["C01_global_all_orders_m16"]
    check("P2_all_orders.eligible_orders", int(r["eligible_orders"]), c01["orders"])
    check("P2_all_orders.rated_orders", int(r["rated_orders"]), c01["rated"])
    check("P2_all_orders.unrated_orders", int(r["unrated_orders"]), c01["unrated"])
    check("P2_all_orders.bad_1_2_orders", int(r["bad_1_2_orders"]), c01["bad_1_2_orders"])
    out["probes"][-1]["data_version"] = res["registry_used"]["data_version"]

    # 3) 全平台 M13 排除原因分列（已批模板真实执行；对照 C03 exclusions）
    res = m4d.execute_m4(m4d.render_template("m4_m13_global.sql", None), row_cap=5, timeout_s=60)
    r = _row1(res)
    c03 = oracle["C03_global_m13_eligible_split"]
    check("P3_m13_global.base_orders", int(r["base_orders"]), c03["crosscheck_m13"]["eligible"])
    check("P3_m13_global.missing_delivered", int(r["missing_delivered"]), c03["exclusions"]["missing_delivered"])
    check("P3_m13_global.missing_estimated", int(r["missing_estimated"]), c03["exclusions"]["missing_estimated"])
    check("P3_m13_global.time_anomaly", int(r["time_anomaly"]), c03["exclusions"]["time_anomaly"])
    check(
        "P3_m13_global.identity_base_plus_excl_eq_total",
        int(r["base_orders"]) + int(r["missing_delivered"]) + int(r["missing_estimated"]) + int(r["time_anomaly"]),
        int(r["delivered_total"]),
    )

    # 4) 单月过滤 cohort（对照 C04_month_2017-11）
    spec = EvidenceFilterSpec.from_structured_filter({"purchase_ym": ["2017-11"]})
    c = cohort_stats(spec)
    c04 = oracle["C04_month_2017-11"]
    check("P4_month_2017_11.delivered_valid_orders", c["delivered_valid_orders"], c04["orders"])
    check("P4_month_2017_11.rated_orders", c["rated_orders"], c04["rated"])
    check("P4_month_2017_11.bad_1_2_orders", c["bad_1_2_orders"], c04["bad_1_2_orders"])
    check("P4_month_2017_11.late_orders_full", c["late_orders_full"], c04["late_eligible"])
    check("P4_month_2017_11.on_time_orders_full", c["on_time_orders_full"], c04["on_time_eligible"])

    # 5) 多品类并集 EXISTS 去重（对照 C08）
    spec = EvidenceFilterSpec.from_structured_filter({"categories": ["watches_gifts", "health_beauty"]})
    c = cohort_stats(spec)
    check(
        "P5_union_dedup.delivered_valid_orders",
        c["delivered_valid_orders"],
        oracle["C08_multicategory_set_dedup"]["union_dedup_orders"],
    )

    # 6) ISO 半开窗 + 品类（对照 C09：2018-06-01<=purchase<2018-09-01 watches_gifts）
    spec = EvidenceFilterSpec.from_structured_filter({"categories": ["watches_gifts"]})
    spec.window_start = "2018-06-01"
    spec.window_end = "2018-09-01"
    c = cohort_stats(spec)
    c09 = oracle["C09_window_watches_gifts_2018_06_to_08"]
    check("P6_iso_window.delivered_valid_orders", c["delivered_valid_orders"], c09["orders"])
    check("P6_iso_window.rated_orders", c["rated_orders"], c09["rated"])
    check("P6_iso_window.bad_1_2_orders", c["bad_1_2_orders"], c09["bad_1_2_orders"])
    check("P6_iso_window.m13_eligible_orders", c["m13_eligible_orders"], c09["m13_eligible"])

    out["finished_at_utc"] = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
    out["ok"] = not out["failures"]
    out_path = HERE / "projection_sql_verification.json"
    if out_path.exists():
        print(json.dumps({"ok": False, "abort": f"refusing overwrite: {out_path}"}, ensure_ascii=False))
        return 2
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(
        json.dumps(
            {"ok": out["ok"], "probes": len(out["probes"]), "failures": out["failures"], "out": str(out_path)},
            ensure_ascii=False,
        )
    )
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
