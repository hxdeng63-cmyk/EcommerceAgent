"""commerce_report_surface_v2 单测（所有权：tests/commerce/test_commerce_surface_v2.py，新文件）。

覆盖：月度 chart_display 元数据投影（截断/未截断/无行 exec）、标题「前N/共M」仅截断时追加、
points/metric_key/dataset_ref/sql_sha 零改动、failclosed（缺元数据/假元数据/点数漂移）、
monthly render 直走原渲染（无空 cohort 节/未知版本尾注）、logistics 路径复用已批 v1（同函数对象）、
fns 工厂键集合、生产 runner 组装（不触发 LLM/DB）。
全部数字为构造值；零 DB、零模型、零网络。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for p in (str(REPO), str(REPO / "services")):
    if p not in sys.path:
        sys.path.insert(0, p)

import commerce_contracts as cc  # noqa: E402
import commerce_report_surface_v1 as s1  # noqa: E402
import commerce_report_surface_v2 as s2  # noqa: E402
from commerce_contracts import CommerceRefused  # noqa: E402

SHA_A = "a" * 64


def monthly_report(rows_per_exec, task_id="ct_" + "0" * 16, with_display=True):
    execs = []
    for rows in rows_per_exec:
        execs.append(
            {
                "sql_sha256": SHA_A,
                "columns": ["category", "share_pct", "amount"],
                "rows": [[f"cat{j:02d}", "9.99", str(1000 + j * 7)] for j in range(rows)],
            }
        )
    payload = {
        "executions": execs,
        "metrics_used": ["m11_category_sales_contribution"],
        "fixed_params": {},
        "requested_metrics_aliases": ["category_share"],
        "requested_metrics_resolved_ids": {"category_share": "m11_category_sales_contribution"},
        "actual_metric_ids_produced": ["m11_category_sales_contribution"],
        "metrics_note": "test",
    }
    steps = {"analysis": cc.StepResult(step="analysis", ok=True, payload=payload)}
    plan = {
        "contract": "commerce_m5/query_plan@1",
        "plan_id": "qp_x",
        "chain": "monthly_ops",
        "intent": "category_top",
        "question_raw": "q",
        "status": "ready",
        "params": {"d07_question_key": "category_top10"},
        "evidence_policy": {},
        "clarifications": [],
        "rejected_reason": None,
    }
    rep = s2.build_monthly_report_display(
        task_id, plan, steps, {"d6_data_version": "v1", "corpus_version": "c", "index_version": "i"}
    )
    return rep


class TestMonthlyChartDisplay(unittest.TestCase):
    def test_truncated_metadata_truthful(self):
        rep = monthly_report([20])
        disp = rep.stats.get("chart_display") or {}
        self.assertEqual(len(disp), 1)
        meta = list(disp.values())[0]
        self.assertEqual(meta["top_n"], 12)
        self.assertEqual(meta["rows_total"], 20)
        self.assertEqual(meta["rows_shown"], 12)
        self.assertTrue(meta["truncated"])
        self.assertEqual(meta["source_ref"], "report.json#stats.monthly.executions[0]")
        self.assertEqual(meta["sql_sha256"], SHA_A)
        self.assertEqual(meta["value_column"], "amount")
        self.assertTrue(isinstance(meta["selection"], str) and meta["selection"])

    def test_non_truncated_flag_false(self):
        rep = monthly_report([5])
        meta = list((rep.stats.get("chart_display") or {}).values())[0]
        self.assertFalse(meta["truncated"])
        self.assertEqual(meta["rows_shown"], 5)

    def test_empty_exec_skipped(self):
        rep = monthly_report([0, 3])
        disp = rep.stats.get("chart_display") or {}
        self.assertEqual(len(disp), 1)

    def test_charts_annotated_points_untouched(self):
        rep = monthly_report([20])
        charts = s2.build_charts_v2(rep)
        self.assertEqual(len(charts), 1)
        ch = charts[0]
        self.assertEqual(len(ch.series[0]["points"]), 12)
        self.assertIn("前12项/共20项", ch.title)
        self.assertLessEqual(len(ch.title), 120)
        # 值镜像前 12 行（数字零改动）
        self.assertEqual(ch.series[0]["points"][0]["value"], 1000.0)
        self.assertEqual(ch.series[0]["points"][11]["value"], 1077.0)
        self.assertEqual((ch.source or {}).get("dataset_ref"), "report.json#stats.monthly.executions[0]")
        self.assertEqual((ch.source or {}).get("sql_sha256"), SHA_A)

    def test_non_truncated_title_untouched(self):
        rep = monthly_report([5])
        charts = s2.build_charts_v2(rep)
        self.assertNotIn("前", charts[0].title)

    def test_md_monthly_uses_plain_render(self):
        rep = monthly_report([20])
        charts = s2.build_charts_v2(rep)
        md = s2.render_markdown_v2(rep, charts)
        self.assertNotIn("统计口径对照", md)  # 无空 cohort 对照节
        self.assertNotIn("数据版本：未知", md)  # 无未知 global 版本尾注
        self.assertIn("前12项/共20项", md)  # 截断标题入文


class TestFailClosed(unittest.TestCase):
    def _chart(self, rep, n_points):
        cid = s2._chart_id_for_exec(rep.task_id, 0)
        return cc.ChartDataset(
            chart_id=cid,
            task_id=rep.task_id,
            type="bar",
            title="查询1",
            series=[
                {
                    "name": "x",
                    "points": [{"label": f"l{j}", "value": 1.0, "metric_key": "amount"} for j in range(n_points)],
                }
            ],
            source={"dataset_ref": "report.json#stats.monthly.executions[0]", "sql_sha256": SHA_A},
        )

    def test_missing_metadata_fails(self):
        rep = cc.Report(
            task_id="ct_" + "0" * 16,
            chain="monthly_ops",
            generated_at_utc="t",
            status="complete_verified",
            data_versions={},
            sql_refs=[],
            stats={
                "monthly": {
                    "executions": [
                        {
                            "sql_sha256": SHA_A,
                            "columns": ["category", "share_pct", "amount"],
                            "rows": [["x", "1", "2"] for _ in range(13)],
                        },
                    ],
                    "metrics_used": [],
                    "fixed_params": {},
                }
            },
            evidence={},
            limitations=[],
        )
        with self.assertRaises(CommerceRefused):
            s2._annotate_monthly_titles(rep, [self._chart(rep, 12)])

    def test_fake_metadata_fails(self):
        rep = monthly_report([20])
        cid = s2._chart_id_for_exec(rep.task_id, 0)
        rep.stats["chart_display"][cid]["rows_total"] = 99
        with self.assertRaises(CommerceRefused):
            s2._annotate_monthly_titles(rep, [self._chart(rep, 12)])

    def test_point_count_drift_fails(self):
        rep = monthly_report([20])
        with self.assertRaises(CommerceRefused):
            s2._annotate_monthly_titles(rep, [self._chart(rep, 11)])
        with self.assertRaises(CommerceRefused):
            s2._annotate_monthly_titles(rep, [self._chart(rep, 13)])


class TestCategoryDeltaP1(unittest.TestCase):
    """P1（root turn2 裁决）：month_pair_compare 真实 Δshare 块投影。"""

    def _pair_payload(self):
        # 构造两月品类月表（share 为 10dp 字符串，模拟真实视图输出；值经手工核算）
        cols = ["category", "translated_flag", "amount", "month_total", "share"]
        rows_a = [
            ["health_beauty", "1", "106745.72", "856077.86", "0.1246916022"],
            ["UNKNOWN", "0", "2401.50", "856077.86", "0.0028062222"],
            ["only_a_cat", "1", "100.00", "856077.86", "0.0001168145"],
        ]
        rows_b = [
            ["health_beauty", "1", "103524.22", "867953.46", "0.1192739297"],
            ["UNKNOWN", "0", "4600.00", "867953.46", "0.0053004551"],
            ["only_b_cat", "1", "200.00", "867953.46", "0.0002304235"],
        ]
        return {
            "executions": [
                {"sql_sha256": SHA_A, "columns": ["ym", "revenue"], "rows": [["2018-06", "1"]]},
                {"sql_sha256": "b" * 64, "columns": cols, "rows": rows_a},
                {"sql_sha256": "c" * 64, "columns": cols, "rows": rows_b},
            ],
            "metrics_used": [],
            "fixed_params": {"a": "2018-06", "b": "2018-07"},
        }

    def _pair_report(self, payload):
        steps = {"analysis": cc.StepResult(step="analysis", ok=True, payload=payload)}
        plan = {
            "contract": "commerce_m5/query_plan@1",
            "plan_id": "qp_x",
            "chain": "monthly_ops",
            "intent": "month_pair_compare",
            "question_raw": "q",
            "status": "ready",
            "params": {"d07_question_key": "compare_2018_06_07"},
            "evidence_policy": {},
            "clarifications": [],
            "rejected_reason": None,
        }
        return s2.build_monthly_report_display("ct_" + "2" * 16, plan, steps, {})

    def test_delta_block_truthful(self):
        rep = self._pair_report(self._pair_payload())
        d = rep.stats.get("category_delta")
        self.assertIsNotNone(d)
        self.assertEqual(d["rows_total"], 4)  # 并集：3+3-2 共有
        got = {r["category"]: r["delta_share_pp"] for r in d["rows"]}
        # round4 差×100 q4dp（oracle 已批定义；缺月品类 share 按 0）
        self.assertEqual(got["health_beauty"], "-0.5400")
        self.assertEqual(got["UNKNOWN"], "0.2500")
        self.assertEqual(got["only_a_cat"], "-0.0100")
        self.assertEqual(got["only_b_cat"], "0.0200")
        # 溯源：真实共同 dataset_ref + 双 SQL sha 分列
        self.assertEqual(d["source"]["dataset_ref"], "report.json#stats.monthly.executions[1],[2]")
        self.assertEqual(d["source"]["sql_sha256"], ["b" * 64, "c" * 64])
        # UNKNOWN/未译保留（translated_flag 原样携带）
        unk = next(r for r in d["rows"] if r["category"] == "UNKNOWN")
        self.assertEqual(unk["translated_flag"], "0")

    def test_delta_md_matches_grader_parser(self):
        import re

        rep = self._pair_report(self._pair_payload())
        charts = s2.build_charts_v2(rep)
        md = s2.render_markdown_v2(rep, charts)
        m = re.search(r"### 品类占比变化 Δshare[^\n]*\n[^\n]*\n\|---\|---\|\n(.*?)\n\n", md, re.S)
        self.assertIsNotNone(m, "MD 表须与冻结判据解析器格式兼容")
        got = {r["category"]: r["delta_share_pp"] for r in rep.stats["category_delta"]["rows"]}
        parsed = {}
        for line in m.group(1).splitlines():
            parts = [x.strip() for x in line.strip().strip("|").split("|")]
            if len(parts) == 2 and parts[0] != "category":
                parsed[parts[0]] = parts[1]
        self.assertEqual(parsed, got)
        self.assertIn("贡献占比变化", md)
        self.assertIn("百分点", md)

    def test_non_pair_intent_no_delta(self):
        payload = self._pair_payload()
        steps = {"analysis": cc.StepResult(step="analysis", ok=True, payload=payload)}
        plan = {
            "contract": "commerce_m5/query_plan@1",
            "plan_id": "qp_x",
            "chain": "monthly_ops",
            "intent": "category_top",
            "question_raw": "q",
            "status": "ready",
            "params": {"d07_question_key": "category_top10"},
            "evidence_policy": {},
            "clarifications": [],
            "rejected_reason": None,
        }
        rep = s2.build_monthly_report_display("ct_" + "3" * 16, plan, steps, {})
        self.assertNotIn("category_delta", rep.stats)

    def test_incomplete_data_no_projection(self):
        payload = self._pair_payload()
        payload["executions"] = payload["executions"][:2]  # 只有一个品类月表
        rep = self._pair_report(payload)
        self.assertNotIn("category_delta", rep.stats)  # 不投影、不代算充数


class TestComposition(unittest.TestCase):
    def test_logistics_path_reuses_v1_functions(self):
        fns = s2.cohort_fns_v2()
        self.assertIs(fns["logistics_stats"], s1.enriched_logistics_stats)
        self.assertIs(fns["build_logistics_report"], s1.build_logistics_report_enriched)
        self.assertEqual(
            sorted(fns.keys()),
            sorted(
                ["logistics_stats", "build_logistics_report", "build_charts", "render_markdown", "build_monthly_report"]
            ),
        )
        # v1 模块字节未动（复用而非复制）——SHA 由 freeze 面核；此处核函数对象同一性
        self.assertIs(s2.render_markdown_v2.__globals__.get("crpt"), __import__("commerce_reports"))

    def test_production_runner_v2_wiring(self):
        from commerce_worker import CommerceWorker

        seen = {}

        def fake_default_runner(question_raw, task_id, **kw):
            seen.update(kw)
            return {"status": "succeeded"}

        orig = CommerceWorker._default_runner
        CommerceWorker._default_runner = staticmethod(fake_default_runner)
        try:
            planner = object()
            s2.production_runner_v2("q", "ct_" + "1" * 16, planner=planner)
            self.assertIs(seen.get("planner"), planner)
            merged = seen.get("fns") or {}
            self.assertEqual(sorted(merged.keys()), sorted(s2.cohort_fns_v2().keys()))
        finally:
            CommerceWorker._default_runner = orig

    def test_source_fingerprint_shape(self):
        fp = s2.source_fingerprint()
        self.assertEqual(fp["variant"], "commerce_api_cohort_v2")
        self.assertEqual(fp["default_port"], 8771)
        self.assertEqual(len(fp["sha256"]), 64)
        self.assertEqual(len(fp["reused_v1_sha256"]), 64)


if __name__ == "__main__":
    unittest.main()
