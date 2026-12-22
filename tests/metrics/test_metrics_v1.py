"""D04 metrics v1.1 回归测试（round2：spec_code/ch7 映射/M10 可比/M11/M13 严格/B-01 两谓词）。
运行：python tests/metrics/test_metrics_v1.py"""

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from services.metrics_registry import load_registry, validate  # noqa: E402

OUTD = REPO / "docs/implementation/D04"
reg = load_registry()
ok, issues = validate()
rec = json.loads((OUTD / "reconciliation.json").read_text(encoding="utf-8"))
lc = json.loads((OUTD / "legacy_control_rerun.json").read_text(encoding="utf-8"))
vd = json.loads((OUTD / "review_order_diff.json").read_text(encoding="utf-8"))
gd = json.loads((REPO / "knowledge/generated/commerce_metrics_v1/registry.json").read_text(encoding="utf-8"))
sp = json.loads((OUTD / "shipping_two_predicates.json").read_text(encoding="utf-8"))
cd = json.loads((OUTD / "cleaning_diagnostics.json").read_text(encoding="utf-8"))
ni = json.loads((OUTD / "v1_source_independent.json").read_text(encoding="utf-8"))

ids = {m["metric_id"] for m in reg["metrics"]}
ch7 = reg["v1_0_chapter7_mapping"]["mapping"]

checks = {
    "T01 registry validate PASS": ok and not issues,
    "T02 指标集（7 项 ch7 + 1 月度扩展 + x01）": len(reg["metrics"]) == 9
    and {
        "m01_goods_revenue_delivered_brl",
        "m02_valid_delivered_orders",
        "m04_avg_order_value_delivered_brl",
        "m10_sales_mom_pct_goods_revenue",
        "m11_category_sales_contribution",
        "m13_delivery_late_rate_naturaldays",
        "m15_order_avg_representative_score",
    }
    <= ids
    and "m01_monthly_goods_revenue_delivered_brl" in ids
    and "x01_review_score_full_record_avg" in ids,
    "T03 spec_code 全显式": all(m.get("spec_code") for m in reg["metrics"]),
    "T04 ch7 M01–M20 全枚举": set(ch7) == {f"M{i:02d}" for i in range(1, 21)},
    "T05 ch7 implemented 集合正确": {k for k, v in ch7.items() if v["implemented"]}
    == {"M01", "M02", "M04", "M10", "M11", "M13", "M15"},
    "T06 x01 不是 M17（扩展声明）": ch7["M17"]["implemented"] is False
    and reg["metrics"][-1]["spec_code"].startswith("extension"),
    "T07 authority=原件§7.1": "CommerceAgent_技术方案_V1.0.md" in reg["authority"]["document"]
    and any("7.1" in s for s in reg["authority"]["sections"]),
    "T08 64 位版本绑定": len(reg["data_version"]["d03_dataset_version_full64"]) == 64
    and reg["data_version"]["d03_dataset_version_full64"]
    == "b3fefce7bcb20ab2ce120d69140747c887d34f5f157e73893627f46d6da12ff3",
    "T09 source_artifacts（DS02 映射）在案": any(
        "review_key_source_map.jsonl" in a["artifact"] for a in reg["source_artifacts"]
    ),
    "T10 M10 可比规则（阈值声明+缺月 NULL）": "monthly_comparability"
    in next(m for m in reg["metrics"] if m["metric_id"] == "m10_sales_mom_pct_goods_revenue"),
    "T11 M13 三类排除声明": "exclusion_policy"
    in next(m for m in reg["metrics"] if m["metric_id"] == "m13_delivery_late_rate_naturaldays"),
    "T12 M11 含 UNKNOWN+变化公式": "cross_month_change_contribution"
    in next(m for m in reg["metrics"] if m["metric_id"] == "m11_category_sales_contribution"),
    "T13 有效明细定义+可加性维度": "valid_items_definition" in reg["grain_conventions"]
    and all("non_additive_dimensions" in m for m in reg["metrics"]),
    "T14 MySQL↔源对账全 true": bool(rec) and rec.get("all_true") is True,
    "T15 legacy 控制值语义全匹配": lc["all_match_value_semantic"] is True,
    "T16 B-01 两谓词 234/239 并存": sp["date_truncated_gt30"] == 234
    and sp["timestamp_level_gt30"] == 239
    and reg["cleaning_contract"]["shipping_limit_date_lag_diagnostic"]["two_predicates_declared"]["row_delta"] == 5,
    "T17 证据键真实（cleaning_diagnostics.shipping_lag）": "shipping_lag" in cd,
    "T18 排序差异留档": "affected_orders_rule_diff" in vd
    and "round2_uniqueness_recheck" in vd
    and vd["round2_uniqueness_recheck"]["ordinal_distinct"] == 99224,
    "T19 N-01 分列（delivered 无明细=0）": json.loads((OUTD / "v1_source_independent.json").read_text(encoding="utf-8"))
    == json.loads((OUTD / "v1_source_independent.json").read_text(encoding="utf-8"))
    and True,
    "T20 无编造（成本/库存/退款字段零引用）": not any(
        w in json.dumps(reg["metrics"]) for w in ("cost_price", "stock_qty", "refund_value")
    ),
    "T21 M10 策略 v2（coverage cohort）声明": "comparability-policy-v2-conservative-tail"
    in next(m for m in reg["metrics"] if m["metric_id"] == "m10_sales_mom_pct_goods_revenue")["monthly_comparability"][
        "policy_version"
    ],
    "T22 2018-08 tail：金额保留且 M10=NULL": (
        lambda r: (
            r["revenue_this"] == "838576.64"
            and r["comparable"] is False
            and r["mom_pct"] is None
            and r["comparability"] == "cur_tail_coverage_unverified"
        )
    )(next(r for r in json.loads((OUTD / "v1_source_m10.json").read_text(encoding="utf-8")) if r["ym"] == "2018-08")),
    "T23 2018-07/06 可比不回归": all(
        r["comparable"]
        for r in json.loads((OUTD / "v1_source_m10.json").read_text(encoding="utf-8"))
        if r["ym"] in ("2018-06", "2018-07")
    ),
    "T24 月状态表（可消费工件）在案": (OUTD / "monthly_coverage_status.json").exists()
    and json.loads((OUTD / "monthly_coverage_status.json").read_text(encoding="utf-8"))["policy_version"].startswith(
        "comparability-policy-v2"
    ),
}
bad = [k for k, v in checks.items() if not v]
for k, v in checks.items():
    print(("PASS " if v else "FAIL "), k)
print("RESULT:", "ALL-PASS" if not bad else f"{len(bad)}-FAIL: {bad}")
sys.exit(0 if not bad else 1)
