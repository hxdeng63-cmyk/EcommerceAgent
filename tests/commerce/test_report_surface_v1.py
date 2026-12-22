"""commerce_report_surface_v1 生产 helper 单测（stub 载荷；零 DB/零模型；所有权：tests/commerce/test_report_surface_v1.py，root 授权新路径）。

覆盖：完整性恒等式 fail-closed、数据版本漂移 fail-closed、原面零改动+增量投影、
dataset_ref 逐块精确、业务命名（无实现词）、fns 键最小集合、未过滤计划交叉恒等式。
全部数字为构造值（测试预期不进入运行模块；运行模块只消费真实 SQL 输出）。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for p in (str(REPO), str(REPO / "services")):
    if p not in sys.path:
        sys.path.insert(0, p)

import commerce_contracts as cc  # noqa: E402
import commerce_facade as cf  # noqa: E402
from commerce_report_surface_v1 import (  # noqa: E402
    _failclosed_integrity,
    build_charts_enriched,
    build_logistics_report_enriched,
    cohort_fns,
    enriched_logistics_stats,
    render_markdown_enriched,
)

DV = "d" * 64


def cohort_payload():
    return {
        "sql": "SELECT 1",
        "params": {},
        "cohort_scope": "delivered_valid",
        "delivered_valid_orders": 100,
        "m13_eligible_orders": 98,
        "m13_excluded_in_delivered": 2,
        "rated_orders": 90,
        "unrated_orders": 10,
        "bad_1_2_orders": 12,
        "late_orders_full": 30,
        "on_time_orders_full": 68,
        "late_unrated": 3,
        "on_time_unrated": 7,
        "late_rated": 27,
        "on_time_rated": 63,
        "late_bad": 15,
        "on_time_bad": 9,
        "m16_overall": {
            "rated": 90,
            "bad": 12,
            "unrated": 10,
            "rate_raw": "0.1333",
            "rate_4dp": "0.1333",
            "exploratory_low_n": False,
        },
        "m16_late": {
            "rated": 27,
            "bad": 15,
            "unrated": 3,
            "rate_raw": "0.5555",
            "rate_4dp": "0.5556",
            "exploratory_low_n": False,
        },
        "m16_on_time": {
            "rated": 63,
            "bad": 9,
            "unrated": 7,
            "rate_raw": "0.1428",
            "rate_4dp": "0.1429",
            "exploratory_low_n": False,
        },
        "late_minus_on_time_percentage_points": "41.2700",
        "exploratory_groups": [],
        "empty_cohort": False,
    }


def counts_payload():
    """evidence_counts 原形（内层 counts 键与已批 cf.logistics_stats 一致）。"""
    return {
        "sql": "SELECT 0",
        "counts": {"candidate_reviews_total": 50, "candidate_reviews_indexed": 5, "loaded_sanitized_nonempty": 5},
        "counting_note": "n",
        "coverage_indexed_over_total_raw": "0.1",
        "full_source_nonempty_count": None,
    }


def global_rate_block(bad=20, rated=110, dv=DV, sha="a" * 64):
    """测试侧按被测模块同式构造（Decimal 高精度+4dp HALF_UP）；仅用于对账 helper 输出。"""
    from decimal import ROUND_HALF_UP, Decimal

    if rated == 0:
        hp, dp, val, warn = None, None, None, ["rated_orders=0：全平台总体差评率不可比，rate=NULL（不补 0 伪造）"]
    else:
        hp = str(Decimal(bad) / Decimal(rated))
        dp = str(Decimal(hp).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))
        val = float(dp)
        warn = []
    return {
        "rate_high_precision": hp,
        "rate_4dp": dp,
        "value": val,
        "numerator": bad,
        "denominator": rated,
        "unit": "ratio",
        "formula": "high_precision_rate(bad_1_2_orders, rated_orders)（已批 "
        "m4_doris_client.high_precision_rate prec=40）；4dp=ROUND_HALF_UP；"
        "全部状态订单总体（不限 delivered）",
        "scope": "全平台参照（未应用本次筛选；全部状态订单，与本次筛选 delivered_valid 子集不同总体）",
        "source_sql_sha256": sha,
        "warnings": warn,
    }


def extras_payload(dv=DV, with_rate=True, rate_kwargs=None):
    base = {
        "m4_stats_global_all.sql": {
            "columns": ["eligible_orders", "rated_orders", "unrated_orders", "bad_1_2_orders", "avg_rep_score_raw"],
            "row": {
                "eligible_orders": 120,
                "rated_orders": 110,
                "unrated_orders": 10,
                "bad_1_2_orders": 20,
                "avg_rep_score_raw": "4.1",
            },
            "sql": "SELECT 2",
            "sql_sha256": "a" * 64,
            "data_version": dv,
            "elapsed_ms": 5,
            "template": "m4_stats_global_all.sql",
        },
        "m4_m13_global.sql": {
            "columns": [
                "base_orders",
                "delivered_total",
                "missing_delivered",
                "missing_estimated",
                "time_anomaly",
                "late_orders",
            ],
            "row": {
                "base_orders": 98,
                "delivered_total": 100,
                "missing_delivered": 2,
                "missing_estimated": 0,
                "time_anomaly": 0,
                "late_orders": 30,
            },
            "sql": "SELECT 3",
            "sql_sha256": "b" * 64,
            "data_version": dv,
            "elapsed_ms": 4,
            "template": "m4_m13_global.sql",
        },
    }
    if with_rate:
        kw = dict(rate_kwargs or {})
        kw.setdefault("dv", dv)
        base["m4_stats_global_all.sql"]["m16_overall"] = global_rate_block(**kw)
    return base


def steps_fixture(plan=None):
    plan = plan or {
        "chain": "logistics_bad_review",
        "status": "ready",
        "intent": "x",
        "question_raw": "q",
        "plan_id": "p1",
        "params": {
            "compare": {"group_a": {"logistics": "late"}, "group_b": {"logistics": "on_time"}},
            "needs_reviews": True,
        },
    }
    return plan, {
        "stats": cc.StepResult(
            step="sql",
            ok=True,
            payload={"cohort": cohort_payload(), "counts": counts_payload(), "extras": extras_payload()},
        ),
        "analysis": cc.StepResult(
            step="analysis",
            ok=True,
            payload={
                "late": cohort_payload()["m16_late"],
                "on_time": cohort_payload()["m16_on_time"],
                "unrated": {"late": 3, "on_time": 7},
                "percentage_points_late_minus_on_time": "41.2700",
                "exploratory_groups": [],
                "empty_cohort": False,
                "causality_note": "观察关联非因果",
            },
        ),
    }


class _Ctx:
    versions = {"d6_data_version": DV}


class TestReportSurfaceV1(unittest.TestCase):
    def test_fns_keys_minimal(self):
        fns = cohort_fns()
        self.assertEqual(
            set(fns.keys()), {"logistics_stats", "build_logistics_report", "build_charts", "render_markdown"}
        )

    # ---- 完整性恒等式（fail-closed） ----
    def test_integrity_ok(self):
        _failclosed_integrity({"params": {}}, cohort_payload(), extras_payload(), _Ctx())

    def test_integrity_identity_fail(self):
        bad = cohort_payload()
        bad["delivered_valid_orders"] = 101  # 破坏 delivered=m13+excluded
        with self.assertRaises(Exception) as cm:
            _failclosed_integrity({"params": {}}, bad, extras_payload(), _Ctx())
        self.assertIn("PROJECTION_IDENTITY_FAIL", str(cm.exception))

    def test_integrity_version_drift(self):
        with self.assertRaises(Exception) as cm:
            _failclosed_integrity({"params": {}}, cohort_payload(), extras_payload(dv="e" * 64), _Ctx())
        self.assertIn("PROJECTION_VERSION_DRIFT", str(cm.exception))

    def test_integrity_unfiltered_cross_identity(self):
        bad = extras_payload()
        bad["m4_m13_global.sql"]["row"]["delivered_total"] = 99  # 未过滤计划应重合 cohort
        with self.assertRaises(Exception) as cm:
            _failclosed_integrity({"params": {}}, cohort_payload(), bad, _Ctx())
        self.assertIn("PROJECTION_IDENTITY_FAIL", str(cm.exception))

    # ---- 报告：原面零改动 + 增量投影 ----
    def test_report_enriched_additive(self):
        plan, steps = steps_fixture()
        versions = {"kb_version": "kb", "corpus_version": "c" * 64, "index_version": "i" * 64, "d6_data_version": DV}
        original = cf.build_logistics_report("ct_t", plan, steps, None, versions, [])
        enriched = build_logistics_report_enriched("ct_t", plan, steps, None, versions, [])
        for k in ("task_id", "chain", "status", "data_versions", "limitations"):
            self.assertEqual(getattr(original, k), getattr(enriched, k), f"原面字段 {k} 不得被改动")
        for k in ("_filters", "late", "on_time", "delta", "orders"):
            self.assertEqual(original.stats[k], enriched.stats[k], f"stats.{k} 零改动")
        self.assertNotIn("cohort", original.stats)
        self.assertEqual(enriched.stats["cohort"]["delivered_valid_orders"], 100)
        self.assertEqual(enriched.stats["all_orders_global"]["row"]["eligible_orders"], 120)
        self.assertEqual(enriched.stats["m13_global"]["row"]["missing_delivered"], 2)
        self.assertIn("全平台参照", enriched.stats["all_orders_global"]["scope"])
        templates = [s.get("template") for s in enriched.sql_refs]
        self.assertIn("m4_stats_global_all.sql", templates)
        self.assertIn("m4_m13_global.sql", templates)

    # ---- 图表：dataset_ref 逐块精确 + 分表 ----
    def test_charts_dataset_refs(self):
        plan, steps = steps_fixture()
        versions = {"kb_version": "kb", "corpus_version": "c" * 64, "index_version": "i" * 64, "d6_data_version": DV}
        rep = build_logistics_report_enriched("ct_t", plan, steps, None, versions, [])
        charts = build_charts_enriched(rep)
        refs = {c.source.get("dataset_ref") for c in charts}
        self.assertIn("report.json#stats.cohort", refs)
        self.assertIn("report.json#stats.all_orders_global", refs)
        self.assertIn("report.json#stats.m13_global", refs)
        by_ref = {c.source.get("dataset_ref"): c for c in charts}
        ao = by_ref["report.json#stats.all_orders_global"]
        labels = {p["label"] for p in ao.series[0]["points"]}
        self.assertNotIn("delivered_valid_orders", labels)
        self.assertIn("eligible_orders", labels)
        titles = {c.title for c in charts}
        self.assertTrue(any("全平台参照" in t for t in titles))
        self.assertTrue(any("本次筛选" in t for t in titles))

    # ---- MD：业务命名、无实现词、数字同源 ----
    def test_markdown_business_naming(self):
        plan, steps = steps_fixture()
        versions = {"kb_version": "kb", "corpus_version": "c" * 64, "index_version": "i" * 64, "d6_data_version": DV}
        rep = build_logistics_report_enriched("ct_t", plan, steps, None, versions, [])
        charts = build_charts_enriched(rep)
        md = render_markdown_enriched(rep, charts)
        self.assertIn("统计口径对照", md)
        self.assertIn("全平台参照", md)
        self.assertIn("120", md)  # all_orders 数字入文（同源）
        for forbidden in ("原件必验统计", "grader", "numeric_refs"):
            self.assertNotIn(forbidden, md)

    # ---- 全平台总体 D04 差评率（root turn4 缺口修复） ----
    def test_rate_normal_counts(self):
        from commerce_report_surface_v1 import _global_rate_block

        blk = _global_rate_block({"bad_1_2_orders": 20, "rated_orders": 110}, "a" * 64)
        self.assertEqual(blk["numerator"], 20)
        self.assertEqual(blk["denominator"], 110)
        self.assertIsNotNone(blk["rate_high_precision"])
        self.assertEqual(float(blk["rate_4dp"]), float(global_rate_block()["rate_4dp"]))
        self.assertEqual(blk["unit"], "ratio")
        self.assertIn("formula", blk)

    def test_rate_zero_numerator_shows_zero(self):
        from commerce_report_surface_v1 import _global_rate_block

        blk = _global_rate_block({"bad_1_2_orders": 0, "rated_orders": 5}, "a" * 64)
        self.assertEqual(blk["rate_4dp"], "0.0000")
        self.assertEqual(blk["rate_high_precision"], "0")
        self.assertIsNotNone(blk["value"])

    def test_rate_zero_denominator_null(self):
        from commerce_report_surface_v1 import _global_rate_block

        blk = _global_rate_block({"bad_1_2_orders": 0, "rated_orders": 0}, "a" * 64)
        self.assertIsNone(blk["rate_high_precision"])
        self.assertIsNone(blk["rate_4dp"])
        self.assertTrue(blk["warnings"])

    def test_rate_bad_gt_rated_fails_closed(self):
        from commerce_contracts import CommerceRefused
        from commerce_report_surface_v1 import _global_rate_block

        with self.assertRaises(CommerceRefused):
            _global_rate_block({"bad_1_2_orders": 120, "rated_orders": 110}, "a" * 64)

    def test_rate_missing_field_fails_closed(self):
        from commerce_contracts import CommerceRefused
        from commerce_report_surface_v1 import _global_rate_block

        with self.assertRaises(CommerceRefused):
            _global_rate_block({"rated_orders": 110}, "a" * 64)
        with self.assertRaises(CommerceRefused):
            _global_rate_block({"bad_1_2_orders": 3, "rated_orders": None}, "a" * 64)

    def test_report_rate_required_not_counts_only(self):
        """删除率字段 → fail-closed（计数全对也不得冒充已报告 L-01 答案）。"""
        plan, steps = steps_fixture()
        steps["stats"].payload["extras"] = extras_payload(with_rate=False)
        versions = {"kb_version": "kb", "corpus_version": "c" * 64, "index_version": "i" * 64, "d6_data_version": DV}
        from commerce_contracts import CommerceRefused

        with self.assertRaises(CommerceRefused):
            build_logistics_report_enriched("ct_t", plan, steps, None, versions, [])

    def test_md_contains_global_rate(self):
        plan, steps = steps_fixture()
        versions = {"kb_version": "kb", "corpus_version": "c" * 64, "index_version": "i" * 64, "d6_data_version": DV}
        rep = build_logistics_report_enriched("ct_t", plan, steps, None, versions, [])
        charts = build_charts_enriched(rep)
        md = render_markdown_enriched(rep, charts)
        self.assertIn("全平台订单总体 D04 差评率", md)
        rate = rep.stats["all_orders_global"]["m16_overall"]
        self.assertIn(rate["rate_4dp"], md)
        self.assertIn(f"{rate['numerator']}/{rate['denominator']}", md)
        self.assertIn("%", md)
        self.assertNotIn("原件必验统计", md)

    def test_chart_has_rate_point_own_field(self):
        plan, steps = steps_fixture()
        versions = {"kb_version": "kb", "corpus_version": "c" * 64, "index_version": "i" * 64, "d6_data_version": DV}
        rep = build_logistics_report_enriched("ct_t", plan, steps, None, versions, [])
        charts = build_charts_enriched(rep)
        ao = next(c for c in charts if c.source.get("dataset_ref") == "report.json#stats.all_orders_global")
        pts = ao.series[0]["points"]
        rate_pts = [p for p in pts if p["metric_key"] == "stats.all_orders_global.m16_overall.rate_4dp"]
        self.assertEqual(len(rate_pts), 1)
        self.assertEqual(rate_pts[0]["value"], rep.stats["all_orders_global"]["m16_overall"]["value"])
        self.assertNotEqual(ao.series[0]["name"], "counts")

    # ---- stats 包装（真实函数路径以 stub cf.logistics_stats 验证组装） ----
    def test_enriched_stats_assembles_extras(self):
        from types import SimpleNamespace

        orig = cf.logistics_stats
        holder = {}

        def fake_stats(plan, runtime, ctx):
            holder["called"] = True
            return SimpleNamespace(
                step="sql",
                ok=True,
                payload={
                    "cohort": cohort_payload(),
                    "counts": counts_payload()["counts"],
                    "coverage_indexed_over_total_raw": "0.1",
                    "full_source_nonempty_count": None,
                },
            )

        try:
            cf.logistics_stats = fake_stats
            import m4_doris_client as m4d

            orig_rt, orig_ex = m4d.render_template, m4d.execute_m4

            def fake_rt(name, params=None):
                return f"SELECT 1 /* {name} */"

            def fake_ex(sql, **kw):
                import re

                name = re.search(r"/\* (\S+) \*/", sql).group(1)
                return {
                    "sql": sql,
                    "columns": extras_payload()[name]["columns"],
                    "rows": [[extras_payload()[name]["row"][c] for c in extras_payload()[name]["columns"]]],
                    "elapsed_ms": 1,
                    "registry_used": {"data_version": DV},
                }

            try:
                m4d.render_template = fake_rt
                m4d.execute_m4 = fake_ex
                step = enriched_logistics_stats({"params": {}}, None, _Ctx())
            finally:
                m4d.render_template, m4d.execute_m4 = orig_rt, orig_ex
        finally:
            cf.logistics_stats = orig
        self.assertTrue(holder["called"])
        self.assertIn("extras", step.payload)
        self.assertEqual(step.payload["extras"]["m4_stats_global_all.sql"]["row"]["eligible_orders"], 120)


if __name__ == "__main__":
    unittest.main()
