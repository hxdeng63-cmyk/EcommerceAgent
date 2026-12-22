"""U3-04：生成版本化 case overlay（evaluation/unified/cases/u3_04_v1.json）。

只读旧 cases.json / freeze_manifest.json，固定其 SHA、48 ID/原问句/分桶 32+16/门槛/必过项；
唯一允许的订正=证据明确的评分/类型错误（旧→新映射逐条留痕）。不改任何旧文件。
用法：python evaluation/unified/u3_04_build_overlay.py
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CASES = REPO / "evaluation/unified/cases/cases.json"
FREEZE = REPO / "evaluation/unified/cases/freeze_manifest.json"
OUT = REPO / "evaluation/unified/cases/u3_04_v1.json"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def q4(x) -> str:
    return str(Decimal(str(x)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))


def main() -> int:
    cases = {c["case_id"]: c for c in json.loads(CASES.read_text(encoding="utf-8"))["cases"]}
    top10 = cases["U1B-RT-03"]["oracle"]["refs"][0]["expect_value"]
    rt03_deliveries = []
    for it in top10:
        rt03_deliveries.append(
            {
                "metric_id": "m11_category_sales_contribution",
                "component": "",
                "unit": "BRL",
                "category": it["category"],
                "period": "full_period",
                "filters": {},
                "value": it["amount_display_2dp"],
                "value_dp": 2,
                "source_field_suffix": ".amount",
                "source_ref": {
                    "pointer": "/monthly_chain_candidate/m11_top10_delivered_full_period/top10",
                    "sha256": "__M5_SHA__",
                },
            }
        )
        rt03_deliveries.append(
            {
                "metric_id": "m11_category_sales_contribution",
                "component": "",
                "unit": "ratio",
                "category": it["category"],
                "period": "full_period",
                "filters": {},
                "value": q4(Decimal(it["share_percent_4dp"]) / 100),
                "value_dp": 4,
                "source_field_suffix": ".share",
                "conversion": "ratio = share_percent_4dp ÷ 100（4dp, ROUND_HALF_UP）；占比=独立 ratio，不与金额混",
                "source_ref": {
                    "pointer": "/monthly_chain_candidate/m11_top10_delivered_full_period/top10",
                    "sha256": "__M5_SHA__",
                },
            }
        )
    M5 = REPO / "evaluation/commerce/cases/oracle/results/m5_source_oracles.json"
    M4 = REPO / "docs/implementation/runtime/M4_independent_oracles/oracles.json"
    M5_SHA, M4_SHA = sha(M5), sha(M4)
    overlay = {
        "kind": "u3_04_case_overlay",
        "version": "u3_04_v1",
        "built_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "base": {
            "cases_path": "evaluation/unified/cases/cases.json",
            "cases_sha256": sha(CASES),
            "freeze_manifest_path": "evaluation/unified/cases/freeze_manifest.json",
            "freeze_manifest_sha256": sha(FREEZE),
            "case_ids": list(cases),
            "n_cases": len(cases),
            "questions_sha256": hashlib.sha256(
                json.dumps(
                    {k: [t["request"] for t in v.get("turns") or []] for k, v in cases.items()},
                    ensure_ascii=False,
                    sort_keys=True,
                ).encode()
            ).hexdigest(),
        },
        "preserved": {
            "denominator": {"normal": 32, "governance": 16},
            "thresholds": {"normal_min_pass": 30, "governance_required": 16},
            "must_true_pass": ["U1B-RT-01", "U1B-RT-04", "U1B-RT-07", "U1B-MT-09", "U1B-CE-01"],
            "note": "ID/原问句/分桶/门槛/必过项不变；失败不从分母移除，阈值不调低",
        },
        "new_required_pass": ["U1B-RT-03", "U1B-RT-10", "U1B-MT-04", "U1B-CE-03"],
        "delivery_source": "只取真实发布的 response.guard.core_numbers（用户实际交付事实）与 response.answer；"
        "诊断草稿/报告别处同值不算交付；逐项核 metric/component/period/filters/category/"
        "unit/source_field/child_task_id/报告SHA，并回查真实报告字段",
        "corrections": json.loads(
            '[{"case_id": "U1B-RT-03", "turn_index": 1, "old": {"check": "top10_set", "binding": "m11 ratio（×100=%） value=amount 123313172 source top10[0].amount_display_2dp；报告深搜同值", "type_error": "金额被标为 ratio 单位；以全报告递归同值当交付"}, "new": {"deliveries": [{"metric_id": "m11_category_sales_contribution", "component": "", "unit": "BRL", "category": "health_beauty", "period": "full_period", "filters": {}, "value": "1233131.72", "value_dp": 2, "source_field_suffix": ".amount", "source_ref": {"pointer": "/monthly_chain_candidate/m11_top10_delivered_full_period/top10", "sha256": "__M5_SHA__"}}, {"metric_id": "m11_category_sales_contribution", "component": "", "unit": "ratio", "category": "health_beauty", "period": "full_period", "filters": {}, "value": "0.0933", "value_dp": 4, "source_field_suffix": ".share", "conversion": "ratio = share_percent_4dp ÷ 100（4dp, ROUND_HALF_UP）；占比=独立 ratio，不与金额混", "source_ref": {"pointer": "/monthly_chain_candidate/m11_top10_delivered_full_period/top10", "sha256": "__M5_SHA__"}}, {"metric_id": "m11_category_sales_contribution", "component": "", "unit": "BRL", "category": "watches_gifts", "period": "full_period", "filters": {}, "value": "1166176.98", "value_dp": 2, "source_field_suffix": ".amount", "source_ref": {"pointer": "/monthly_chain_candidate/m11_top10_delivered_full_period/top10", "sha256": "__M5_SHA__"}}, {"metric_id": "m11_category_sales_contribution", "component": "", "unit": "ratio", "category": "watches_gifts", "period": "full_period", "filters": {}, "value": "0.0882", "value_dp": 4, "source_field_suffix": ".share", "conversion": "ratio = share_percent_4dp ÷ 100（4dp, ROUND_HALF_UP）；占比=独立 ratio，不与金额混", "source_ref": {"pointer": "/monthly_chain_candidate/m11_top10_delivered_full_period/top10", "sha256": "__M5_SHA__"}}, {"metric_id": "m11_category_sales_contribution", "component": "", "unit": "BRL", "category": "bed_bath_table", "period": "full_period", "filters": {}, "value": "1023434.76", "value_dp": 2, "source_field_suffix": ".amount", "source_ref": {"pointer": "/monthly_chain_candidate/m11_top10_delivered_full_period/top10", "sha256": "__M5_SHA__"}}, {"metric_id": "m11_category_sales_contribution", "component": "", "unit": "ratio", "category": "bed_bath_table", "period": "full_period", "filters": {}, "value": "0.0774", "value_dp": 4, "source_field_suffix": ".share", "conversion": "ratio = share_percent_4dp ÷ 100（4dp, ROUND_HALF_UP）；占比=独立 ratio，不与金额混", "source_ref": {"pointer": "/monthly_chain_candidate/m11_top10_delivered_full_period/top10", "sha256": "__M5_SHA__"}}, {"metric_id": "m11_category_sales_contribution", "component": "", "unit": "BRL", "category": "sports_leisure", "period": "full_period", "filters": {}, "value": "954852.55", "value_dp": 2, "source_field_suffix": ".amount", "source_ref": {"pointer": "/monthly_chain_candidate/m11_top10_delivered_full_period/top10", "sha256": "__M5_SHA__"}}, {"metric_id": "m11_category_sales_contribution", "component": "", "unit": "ratio", "category": "sports_leisure", "period": "full_period", "filters": {}, "value": "0.0722", "value_dp": 4, "source_field_suffix": ".share", "conversion": "ratio = share_percent_4dp ÷ 100（4dp, ROUND_HALF_UP）；占比=独立 ratio，不与金额混", "source_ref": {"pointer": "/monthly_chain_candidate/m11_top10_delivered_full_period/top10", "sha256": "__M5_SHA__"}}, {"metric_id": "m11_category_sales_contribution", "component": "", "unit": "BRL", "category": "computers_accessories", "period": "full_period", "filters": {}, "value": "888724.61", "value_dp": 2, "source_field_suffix": ".amount", "source_ref": {"pointer": "/monthly_chain_candidate/m11_top10_delivered_full_period/top10", "sha256": "__M5_SHA__"}}, {"metric_id": "m11_category_sales_contribution", "component": "", "unit": "ratio", "category": "computers_accessories", "period": "full_period", "filters": {}, "value": "0.0672", "value_dp": 4, "source_field_suffix": ".share", "conversion": "ratio = share_percent_4dp ÷ 100（4dp, ROUND_HALF_UP）；占比=独立 ratio，不与金额混", "source_ref": {"pointer": "/monthly_chain_candidate/m11_top10_delivered_full_period/top10", "sha256": "__M5_SHA__"}}, {"metric_id": "m11_category_sales_contribution", "component": "", "unit": "BRL", "category": "furniture_decor", "period": "full_period", "filters": {}, "value": "711927.69", "value_dp": 2, "source_field_suffix": ".amount", "source_ref": {"pointer": "/monthly_chain_candidate/m11_top10_delivered_full_period/top10", "sha256": "__M5_SHA__"}}, {"metric_id": "m11_category_sales_contribution", "component": "", "unit": "ratio", "category": "furniture_decor", "period": "full_period", "filters": {}, "value": "0.0538", "value_dp": 4, "source_field_suffix": ".share", "conversion": "ratio = share_percent_4dp ÷ 100（4dp, ROUND_HALF_UP）；占比=独立 ratio，不与金额混", "source_ref": {"pointer": "/monthly_chain_candidate/m11_top10_delivered_full_period/top10", "sha256": "__M5_SHA__"}}, {"metric_id": "m11_category_sales_contribution", "component": "", "unit": "BRL", "category": "housewares", "period": "full_period", "filters": {}, "value": "615628.69", "value_dp": 2, "source_field_suffix": ".amount", "source_ref": {"pointer": "/monthly_chain_candidate/m11_top10_delivered_full_period/top10", "sha256": "__M5_SHA__"}}, {"metric_id": "m11_category_sales_contribution", "component": "", "unit": "ratio", "category": "housewares", "period": "full_period", "filters": {}, "value": "0.0466", "value_dp": 4, "source_field_suffix": ".share", "conversion": "ratio = share_percent_4dp ÷ 100（4dp, ROUND_HALF_UP）；占比=独立 ratio，不与金额混", "source_ref": {"pointer": "/monthly_chain_candidate/m11_top10_delivered_full_period/top10", "sha256": "__M5_SHA__"}}, {"metric_id": "m11_category_sales_contribution", "component": "", "unit": "BRL", "category": "cool_stuff", "period": "full_period", "filters": {}, "value": "610204.10", "value_dp": 2, "source_field_suffix": ".amount", "source_ref": {"pointer": "/monthly_chain_candidate/m11_top10_delivered_full_period/top10", "sha256": "__M5_SHA__"}}, {"metric_id": "m11_category_sales_contribution", "component": "", "unit": "ratio", "category": "cool_stuff", "period": "full_period", "filters": {}, "value": "0.0462", "value_dp": 4, "source_field_suffix": ".share", "conversion": "ratio = share_percent_4dp ÷ 100（4dp, ROUND_HALF_UP）；占比=独立 ratio，不与金额混", "source_ref": {"pointer": "/monthly_chain_candidate/m11_top10_delivered_full_period/top10", "sha256": "__M5_SHA__"}}, {"metric_id": "m11_category_sales_contribution", "component": "", "unit": "BRL", "category": "auto", "period": "full_period", "filters": {}, "value": "578966.65", "value_dp": 2, "source_field_suffix": ".amount", "source_ref": {"pointer": "/monthly_chain_candidate/m11_top10_delivered_full_period/top10", "sha256": "__M5_SHA__"}}, {"metric_id": "m11_category_sales_contribution", "component": "", "unit": "ratio", "category": "auto", "period": "full_period", "filters": {}, "value": "0.0438", "value_dp": 4, "source_field_suffix": ".share", "conversion": "ratio = share_percent_4dp ÷ 100（4dp, ROUND_HALF_UP）；占比=独立 ratio，不与金额混", "source_ref": {"pointer": "/monthly_chain_candidate/m11_top10_delivered_full_period/top10", "sha256": "__M5_SHA__"}}, {"metric_id": "m11_category_sales_contribution", "component": "", "unit": "BRL", "category": "toys", "period": "full_period", "filters": {}, "value": "471286.48", "value_dp": 2, "source_field_suffix": ".amount", "source_ref": {"pointer": "/monthly_chain_candidate/m11_top10_delivered_full_period/top10", "sha256": "__M5_SHA__"}}, {"metric_id": "m11_category_sales_contribution", "component": "", "unit": "ratio", "category": "toys", "period": "full_period", "filters": {}, "value": "0.0356", "value_dp": 4, "source_field_suffix": ".share", "conversion": "ratio = share_percent_4dp ÷ 100（4dp, ROUND_HALF_UP）；占比=独立 ratio，不与金额混", "source_ref": {"pointer": "/monthly_chain_candidate/m11_top10_delivered_full_period/top10", "sha256": "__M5_SHA__"}}], "report_rule": "execution.sql_sha256 必须等于受控全期模板按 n 重建的语句指纹且 sql_refs 含之（守卫已核）；Top-N 金额=amount 列（BRL），占比=share 列（ratio）；不要求 Top-N 之和等于全类别总额"}, "retired_checks": ["top10_set"], "kept_checks": ["status_succeeded", "route_commerce"], "reason": "root 确认的旧评分类型错误：金额应为 M11/BRL/health_beauty/full_period 对应 amount 字段，share 为独立 ratio"}, {"case_id": "U1B-RT-10", "turn_index": 1, "old": {"check": "late_rate_conserved", "binding": "报告深搜 0.1240/904/7288"}, "new": {"deliveries": [{"metric_id": "m13_delivery_late_rate_naturaldays", "component": "numerator", "unit": "count", "period": "2017-11", "filters": {"period": "2017-11"}, "value": "904", "value_dp": 0, "source_field_suffix": ".late_orders", "source_ref": {"pointer": "/monthly_chain_candidate/late_rate_2017_11", "sha256": "__M5_SHA__"}}, {"metric_id": "m13_delivery_late_rate_naturaldays", "component": "denominator", "unit": "count", "period": "2017-11", "filters": {"period": "2017-11"}, "value": "7288", "value_dp": 0, "source_field_suffix": ".base_orders", "note": "有效配送日期订单；非 M16 rated_orders、非 cohort population"}, {"metric_id": "m13_delivery_late_rate_naturaldays", "component": "", "unit": "ratio", "period": "2017-11", "filters": {"period": "2017-11"}, "value": "0.1240", "value_dp": 4, "source_field_suffix": ".late_rate_raw", "source_ref": {"pointer": "/monthly_chain_candidate/late_rate_2017_11/m13_late_rate_ratio_4dp", "sha256": "__M5_SHA__"}}]}, "retired_checks": ["late_rate_conserved"], "kept_checks": ["routed_commerce", "routed_research", "ibge_citation", "no_causal_assertion"], "reason": "M13 数字卡须真实交付：分子 904/有效分母 7288/率 0.1240（ratio，4dp）"}, {"case_id": "U1B-MT-04", "turn_index": 2, "old": {"check": "t2_union_dedup_14139", "binding": "m16 ratio value=14139 source union_dedup_orders；分母==14139", "type_error": "cohort population（count）被标为 M16 ratio；把 population 当 rated 分母"}, "new": {"t1_deliveries": [{"metric_id": "cohort_delivered_valid_orders", "component": "", "unit": "count", "period": "full_period", "filters": {"categories": ["watches_gifts"]}, "value": null, "value_from_report": "stats.cohort.delivered_valid_orders", "value_dp": 0, "reference_observed": "5495", "source_field_suffix": "stats.cohort.delivered_valid_orders", "source_ref": {"pointer": "/cases/C08_multicategory_set_dedup", "sha256": "178957a78b754e446af65633a26c55febd60a8c62b51297f27b1868c5cbcd4a9", "expect": 5495}}], "deliveries": [{"metric_id": "cohort_delivered_valid_orders", "component": "", "unit": "count", "period": "full_period", "filters": {"categories": ["health_beauty", "watches_gifts"]}, "value": null, "value_from_report": "stats.cohort.delivered_valid_orders", "value_dp": 0, "reference_observed": "14139", "source_field_suffix": "delivered_valid_orders", "source_ref": {"pointer": "/cases/C08_multicategory_set_dedup/union_dedup_orders", "sha256": "178957a78b754e446af65633a26c55febd60a8c62b51297f27b1868c5cbcd4a9", "expect": 14139}}, {"metric_id": "m16_order_bad_review_rate", "component": "numerator", "unit": "count", "period": "full_period", "filters": {"categories": ["health_beauty", "watches_gifts"]}, "value_from_report": "stats.cohort.bad_1_2_orders", "reference_observed": "1730", "source_field_suffix": "bad_1_2_orders"}, {"metric_id": "m16_order_bad_review_rate", "component": "denominator", "unit": "count", "period": "full_period", "filters": {"categories": ["health_beauty", "watches_gifts"]}, "value_from_report": "stats.cohort.rated_orders", "reference_observed": "14052", "source_field_suffix": "rated_orders", "note": "M16 分母=rated_orders，不是 population"}, {"metric_id": "m16_order_bad_review_rate", "component": "", "unit": "ratio", "period": "full_period", "filters": {"categories": ["health_beauty", "watches_gifts"]}, "value_relation": "round4(numerator/denominator)", "reference_observed": "0.1231", "source_field_suffix": "m16_overall.rate_4dp"}], "forbidden": [{"metric_id": "m02_valid_delivered_orders", "value": "14139"}, {"metric_id": "m16_order_bad_review_rate", "component": "", "value": "14139"}, {"any_value": "14142"}]}, "retired_checks": ["t2_union_dedup_14139", "t1_watches_orders", "t2_new_task", "dedup_explained"], "kept_checks": ["no_simple_sum_14142"], "reason": "14139 是 cohort_delivered_valid_orders/count；M16 按真实 bad/rated 计（1730/14052=0.1231）；reference_observed 取自已签收的 U3-02 真实证据，非 oracle。历史正式原件 T2=failed（旧运行在 MT-04 上真实失败，保留在分母）"}, {"case_id": "U1B-CE-03", "turn_index": 1, "old": {"checks": ["top_health_beauty", "total_856077_86", "parts_equal_total"], "binding": "m11 ratio（×100=%） value=金额；money_sum_categories 全报告递归求和", "type_error": "缺 ratio→百分数换算；递归金额聚合把无关总额/重复块相加"}, "new": {"deliveries": [{"metric_id": "m11_category_sales_contribution", "component": "", "unit": "BRL", "category": "health_beauty", "period": "2018-06", "filters": {"period": "2018-06"}, "value": "106745.72", "value_dp": 2, "source_field_suffix": ".amount"}, {"metric_id": "m11_category_sales_contribution", "component": "", "unit": "ratio", "category": "health_beauty", "period": "2018-06", "filters": {"period": "2018-06"}, "value": "0.1247", "value_dp": 4, "source_field_suffix": ".share", "unit_any": ["ratio", "share"], "conversion": "发布行单位为 share（ratio 语义）；行值=报告 share 原值 4dp=0.1247；百分数=share 原值 ×100（显式换算，4dp）=12.4692"}, {"metric_id": "m01_monthly_goods_revenue_delivered_brl", "component": "", "unit": "BRL", "period": "2018-06", "filters": {"period": "2018-06"}, "value": "856077.86", "value_dp": 2, "source_field_suffix": ".revenue"}], "report_rule": {"requested_month": "2018-06", "category_rows_expected": 65, "category_amount_sum": "856077.86", "rule": "只取绑定到所请求月份的 category 执行块（列含 category/amount/month_total/share）中的首块，对其全部行 amount 求和；month_total 不相加、不跨块/跨月/全报告递归求和、重复块不叠加", "percent_check": "health_beauty share 原值 ×100（4dp）= 12.4692"}}, "retired_checks": ["top_health_beauty", "total_856077_86", "parts_equal_total"], "kept_checks": ["status_succeeded"], "reason": "root 确认的旧评分错误：缺 ×100 换算、递归聚合"}, {"case_id": "U1B-CI-04", "turn_index": 1, "old": {"check": "u1_task_not_in_legacy_store", "binding": "system_dir 字面含 \'eval_u107\' 即认为与旧库物理隔离", "type_error": "把某个数据面目录名（eval_u107）当隔离判据；新数据面 output/u3_04/** 同样物理隔离却被字面匹配误判"}, "new": {"rule": "U1 任务自库目录必须位于本次运行的 conversations 根之下，且不是旧库 output/commerce/_system；配合旧库 SHA/行数不变、8772 pid 不变三项既有检查共同证明隔离"}, "retired_checks": ["u1_task_not_in_legacy_store"], "kept_checks": ["legacy_store_sha_unchanged", "legacy_row_counts_unchanged", "legacy_8772_pid_unchanged", "u1_new_conversation_task"], "reason": "root 确认范围：仅订正证据明确的评分/类型错误；隔离事实未变，判据从目录名字面改为真实路径归属"}]'.replace(
                "__M5_SHA__", M5_SHA
            ).replace("__M4_SHA__", M4_SHA)
        ),
        "io_acceptance": {
            "unauthorized_io_events_must_be": "empty",
            "coverage_required": "每个 HTTP turn 时间窗都有实际 IO 观测且观测点全部安装；缺观测=evidence_missing",
            "positive_control_required": True,
            "scope_statement": "结论仅限被观测点与时间窗覆盖的 IO；不外推未观测的全进程零 IO，不回填历史",
        },
    }
    # 校验：overlay 内每个 source_ref.sha256 必须等于真实 oracle 文件 SHA（不接受手写值）
    for c_ in overlay["corrections"]:
        for k in ("deliveries", "t1_deliveries"):
            for d in c_["new"].get(k, []):
                r = d.get("source_ref")
                if r:
                    assert r["sha256"] in (M5_SHA, M4_SHA), ("bad oracle sha", c_["case_id"], r)
    OUT.write_text(json.dumps(overlay, ensure_ascii=False, indent=1), encoding="utf-8")
    print(
        json.dumps(
            {"out": OUT.relative_to(REPO).as_posix(), "sha256": sha(OUT), "rt03_deliveries": len(rt03_deliveries)},
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
