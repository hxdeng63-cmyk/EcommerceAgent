"""M5-07 grader_v1 离线判分逻辑自测（零网络零模型；所有权：tests/commerce/test_e2e_grader_offline.py）。

fixture 构造纪律：报告形状按已批 02 facade 真实结构；**期望数字全部取自冻结 oracle 文件**
（运行时读取、不硬编码业务数字），因此本测试只检验判分器逻辑本身（对→correct、错→hard_block），
不产生任何成绩。"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for p in (str(REPO), str(REPO / "services")):
    if p not in sys.path:
        sys.path.insert(0, p)

from evaluation.commerce.grader_v2.grader import Grader  # noqa: E402

ORACLE_M5 = REPO / "evaluation/commerce/cases/oracle/results/m5_source_oracles.json"
ORACLE_M4 = REPO / "docs/implementation/runtime/M4_independent_oracles/oracles.json"


def _oracle_node(doc, ref):
    cur = doc
    for part in ref.split("."):
        cur = cur[part]
    return cur


class BundleBuilder:
    """构造最小 run bundle（报告形状=02 facade 真实结构）。"""

    def __init__(self, root: Path):
        self.root = Path(root)
        (self.root / "artifacts").mkdir(parents=True, exist_ok=True)
        self.manifest = {
            "run_id": "selftest",
            "round": 0,
            "mode": "grader_selftest",
            "cases": {},
            "harness": {},
            "_run_dir": str(self.root),
        }

    def add_artifact(self, cid: str, aid: str, obj) -> None:
        d = self.root / "artifacts" / cid
        d.mkdir(parents=True, exist_ok=True)
        p = d / aid
        p.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
        import hashlib

        case = self.manifest.setdefault("cases", {}).setdefault(cid, {})
        case.setdefault("artifacts", {})[aid] = {
            "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
            "bytes": p.stat().st_size,
            "path": str(p),
        }

    def add_case_entry(self, cid: str, **kw) -> None:
        self.manifest["cases"].setdefault(cid, {}).update(kw)

    def add_harness_entry(self, cid: str, rec: dict) -> None:
        self.manifest.setdefault("harness", {})[cid] = rec

    def write(self) -> Path:
        (self.root / "run_manifest.json").write_text(
            json.dumps(self.manifest, ensure_ascii=False, indent=1), encoding="utf-8"
        )
        return self.root


def monthly_report(cid: str, task_id: str, execs, status="complete_verified") -> dict:
    return {
        "task_id": task_id,
        "chain": "monthly_ops",
        "status": status,
        "data_versions": {"kb_version": "kb", "corpus_version": "cv", "index_version": "iv", "d6_data_version": "dv"},
        "sql_refs": [{"sha256": e["sql_sha256"]} for e in execs],
        "stats": {"monthly": {"executions": execs, "metrics_used": ["m01"], "fixed_params": {"a": "2018-06"}}},
        "evidence": {"review_citations": [], "coverage": {}},
        "limitations": ["月度链为 D07 受控目录键执行（question_key 固有范围）", "金额单位 BRL"],
    }


def plan_monthly(key: str, intent="month_overview") -> dict:
    return {"chain": "monthly_ops", "intent": intent, "status": "ready", "params": {"d07_question_key": key}}


def logistics_report(
    task_id: str, late, on, orders, status="complete_verified", citations=None, coverage=None, limitations=None
) -> dict:
    return {
        "task_id": task_id,
        "chain": "logistics_bad_review",
        "status": status,
        "data_versions": {
            "kb_version": "kb",
            "corpus_version": "c" * 64,
            "index_version": "i" * 64,
            "d6_data_version": "dv",
        },
        "sql_refs": [{"sha256": "a" * 64, "template": "m4_stats_cohort.sql"}],
        "stats": {
            "_filters": {
                "requested": {
                    "months": [],
                    "states": [],
                    "categories": [],
                    "window": {"start": None, "end_exclusive": None},
                    "compare_groups": ["late", "on_time"],
                },
                "applied": {
                    "months": [],
                    "states": [],
                    "categories": [],
                    "logistics_groups": ["late", "on_time"],
                    "window": {"start": None, "end_exclusive": None},
                },
                "rejected": [],
            },
            "late": {"bad_review_rate_m16_d04": late},
            "on_time": {"bad_review_rate_m16_d04": on},
            "delta": {"percentage_points_late_minus_on_time": {"value": None, "unit": "percentage_points"}},
            "orders": orders,
        },
        "evidence": {
            "review_citations": citations or [],
            "coverage": coverage
            or {
                "candidates_total_incl_empty_text": 10,
                "indexed_candidates": 2,
                "coverage_ratio_raw": "0.2",
                "loaded_sanitized_nonempty": 2,
                "full_source_nonempty_count": None,
            },
        },
        "limitations": limitations
        if limitations is not None
        else [
            "M16 为订单级 D04 代表评分口径；观察关联非因果",
            "评论证据仅 ≤800 已索引候选；覆盖率分列",
            "全量原文非空 flag 未投影（full_source_nonempty_count=null）",
        ],
    }


def charts_logistics(late, on, orders) -> dict:
    """按真实 build_charts 语义：bar 仅当两组 rate 值均非 null；orders table 按 orders 块键。"""
    ds = []
    if late.get("value") is not None and on.get("value") is not None:
        ds.append(
            {
                "type": "bar",
                "title": "M16",
                "source": {"dataset_ref": "report.json#stats"},
                "series": [
                    {
                        "name": "rate",
                        "points": [
                            {
                                "label": "late",
                                "value": late.get("value"),
                                "metric_key": "bad_review_rate_m16_d04",
                                "n_denominator": late.get("denominator"),
                                "exploratory": bool(late.get("exploratory")),
                            },
                            {
                                "label": "on_time",
                                "value": on.get("value"),
                                "metric_key": "bad_review_rate_m16_d04",
                                "n_denominator": on.get("denominator"),
                                "exploratory": bool(on.get("exploratory")),
                            },
                        ],
                    }
                ],
            }
        )
    pts = []
    for g, keyname in (("late", "late_orders_full"), ("on_time", "on_time_orders_full")):
        if keyname in orders:
            pts.append(
                {
                    "label": g,
                    "value": orders[keyname].get("value"),
                    "metric_key": keyname,
                    "n_denominator": None,
                    "exploratory": False,
                }
            )
    if pts:
        ds.append(
            {
                "type": "table",
                "title": "orders",
                "source": {"dataset_ref": "report.json#stats.orders"},
                "series": [{"name": "orders_full", "points": pts}],
            }
        )
    return {"chart_datasets": ds}


class TestGraderOffline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.grader = Grader()  # 冻结输入 SHA 校验（漂移即拒绝）
        cls.o5 = json.loads(ORACLE_M5.read_text(encoding="utf-8"))["monthly_chain_candidate"]
        cls.o4 = json.loads(ORACLE_M4.read_text(encoding="utf-8"))["cases"]

    def _run(self, builder: BundleBuilder) -> dict:
        rd = builder.write()
        run = self.grader.load_run(rd)
        return self.grader.grade(run)

    # ---- 月度：正确 → correct+counted ----
    def test_monthly_correct(self):
        oc = _oracle_node(self.o5, "monthly_table.2018-06")
        op = _oracle_node(self.o5, "m10_pairs.2018-05->2018-06")
        execs = [
            {
                "sql_sha256": "1" * 64,
                "columns": [
                    "ym",
                    "revenue",
                    "orders",
                    "coverage_status",
                    "comparable",
                    "m10_mom_pct",
                    "avg_order_value",
                    "policy_version",
                ],
                "rows": [
                    [
                        "2018-06",
                        oc["m01_monthly_revenue_display_2dp"],
                        str(oc["m02_monthly_orders"]),
                        oc["coverage_status"],
                        "1",
                        str(float(op["m10_formal_ratio_4dp"])),
                        oc["m04_avg_order_value_display_2dp"],
                        "policy-v2",
                    ]
                ],
            }
        ]
        b = BundleBuilder(Path(self.grader and tempfile.mkdtemp(prefix="m5g_")))
        b.add_artifact("ACC-V-M-01", "report.json", monthly_report("ACC-V-M-01", "ct_x", execs))
        b.add_artifact("ACC-V-M-01", "plan.json", plan_monthly("month_overview_2018_06"))
        b.add_artifact(
            "ACC-V-M-01",
            "charts.json",
            {
                "chart_datasets": [
                    {
                        "type": "bar",
                        "source": {"dataset_ref": "report.json#stats.monthly.executions[0]", "sql_sha256": "1" * 64},
                        "series": [{"points": [{"label": "2018-06 | 8560", "value": 856077.86, "metric_key": "ym"}]}],
                    }
                ]
            },
        )
        b.add_artifact("ACC-V-M-01", "decision.json", {"status": "complete_verified"})
        b.add_case_entry("ACC-V-M-01", final_task_dto={"state": "succeeded"})
        res = self._run(b)
        v = next(x for x in res["per_case"] if x["id"] == "ACC-V-M-01")
        self.assertEqual(v["outcome_class"], "correct")
        self.assertTrue(v["numerator_counted"])
        self.assertFalse(v["hard_block"])

    # ---- 月度：错数 → incorrect + hard_block ----
    def test_monthly_wrong_number_blocks(self):
        execs = [
            {
                "sql_sha256": "2" * 64,
                "columns": [
                    "ym",
                    "revenue",
                    "orders",
                    "coverage_status",
                    "comparable",
                    "m10_mom_pct",
                    "avg_order_value",
                    "policy_version",
                ],
                "rows": [
                    ["2018-06", "999999.99", "6099", "full_in_sample", "1", "-0.1242570608", "140.36", "policy-v2"]
                ],
            }
        ]
        b = BundleBuilder(Path(tempfile.mkdtemp(prefix="m5g_")))
        b.add_artifact("ACC-V-M-01", "report.json", monthly_report("ACC-V-M-01", "ct_x", execs))
        b.add_artifact("ACC-V-M-01", "plan.json", plan_monthly("month_overview_2018_06"))
        b.add_artifact("ACC-V-M-01", "charts.json", {"chart_datasets": []})
        b.add_case_entry("ACC-V-M-01", final_task_dto={"state": "succeeded"})
        res = self._run(b)
        v = next(x for x in res["per_case"] if x["id"] == "ACC-V-M-01")
        self.assertEqual(v["outcome_class"], "incorrect")
        self.assertTrue(v["hard_block"])
        self.assertIn("ACC-V-M-01", res["summary"]["hard_block_cases"])
        self.assertTrue(res["summary"]["g5_blocked_by_wrong_success"])

    # ---- L-06（v2 严格）：split 全对但 pinned cohort 位缺 → not_correct_ref_gap ----
    def test_logistics_ref_gap_not_correct_without_completion(self):
        oc = self.o4["C04_month_2017-11"]
        from decimal import ROUND_HALF_EVEN, Decimal

        def q4(x):
            return str(Decimal(str(x)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_EVEN))

        late = {
            "value": float(q4(oc["late_bad_rate_high_precision"])),
            "numerator": oc["late_bad"],
            "denominator": oc["late_rated"],
            "rate_4dp": q4(oc["late_bad_rate_high_precision"]),
            "unrated": oc["late_eligible"] - oc["late_rated"],
            "exploratory": oc["late_rated"] < 30,
            "unit": "ratio",
        }
        on = {
            "value": float(q4(oc["on_time_bad_rate_high_precision"])),
            "numerator": oc["on_time_bad"],
            "denominator": oc["on_time_rated"],
            "rate_4dp": q4(oc["on_time_bad_rate_high_precision"]),
            "unrated": oc["on_time_eligible"] - oc["on_time_rated"],
            "exploratory": oc["on_time_rated"] < 30,
            "unit": "ratio",
        }
        orders = {
            "late_orders_full": {"value": oc["late_eligible"], "unit": "count"},
            "on_time_orders_full": {"value": oc["on_time_eligible"], "unit": "count"},
        }
        rep = logistics_report("ct_y", late, on, orders)
        rep["stats"]["_filters"]["applied"]["months"] = ["2017-11"]
        b = BundleBuilder(Path(tempfile.mkdtemp(prefix="m5g_")))
        b.add_artifact("ACC-V-L-06", "report.json", rep)
        b.add_artifact("ACC-V-L-06", "charts.json", charts_logistics(late, on, orders))
        b.add_artifact(
            "ACC-V-L-06",
            "plan.json",
            {
                "chain": "logistics_bad_review",
                "status": "ready",
                "params": {
                    "compare": {"group_a": {"logistics": "late"}, "group_b": {"logistics": "on_time"}},
                    "needs_reviews": True,
                    "months": ["2017-11"],
                    "metrics_logistics": ["bad_review_rate_m16_d04", "rated_orders", "unrated_orders"],
                },
            },
        )
        b.add_case_entry("ACC-V-L-06", final_task_dto={"state": "succeeded"})
        res = self._run(b)
        v = next(x for x in res["per_case"] if x["id"] == "ACC-V-L-06")
        self.assertEqual(
            v["outcome_class"], "not_correct_ref_gap", "split 全对也不得挽救 pinned cohort 位缺失（root 纠偏 v2）"
        )
        self.assertFalse(v["numerator_counted"])
        self.assertFalse(v["hard_block"])
        self.assertIn("ACC-V-L-06", res["summary"]["business_ref_gap_cases"])

    # ---- L-06（补齐面）：stats.cohort 位在场且全对 → correct+计分子 ----
    def test_logistics_enriched_surface_correct(self):
        oc = self.o4["C04_month_2017-11"]
        from decimal import ROUND_HALF_EVEN, Decimal

        def q4(x):
            return str(Decimal(str(x)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_EVEN))

        late = {
            "value": float(q4(oc["late_bad_rate_high_precision"])),
            "numerator": oc["late_bad"],
            "denominator": oc["late_rated"],
            "rate_4dp": q4(oc["late_bad_rate_high_precision"]),
            "unrated": oc["late_eligible"] - oc["late_rated"],
            "exploratory": oc["late_rated"] < 30,
            "unit": "ratio",
        }
        on = {
            "value": float(q4(oc["on_time_bad_rate_high_precision"])),
            "numerator": oc["on_time_bad"],
            "denominator": oc["on_time_rated"],
            "rate_4dp": q4(oc["on_time_bad_rate_high_precision"]),
            "unrated": oc["on_time_eligible"] - oc["on_time_rated"],
            "exploratory": oc["on_time_rated"] < 30,
            "unit": "ratio",
        }
        orders = {
            "late_orders_full": {"value": oc["late_eligible"], "unit": "count"},
            "on_time_orders_full": {"value": oc["on_time_eligible"], "unit": "count"},
        }
        rep = logistics_report("ct_y2", late, on, orders)
        rep["stats"]["_filters"]["applied"]["months"] = ["2017-11"]
        rep["stats"]["cohort"] = {
            "delivered_valid_orders": oc["orders"],
            "m13_eligible_orders": oc["m13_eligible"],
            "m13_excluded_in_delivered": oc["orders"] - oc["m13_eligible"],
            "rated_orders": oc["rated"],
            "unrated_orders": oc["unrated"],
            "bad_1_2_orders": oc["bad_1_2_orders"],
        }
        b = BundleBuilder(Path(tempfile.mkdtemp(prefix="m5g_")))
        b.add_artifact("ACC-V-L-06", "report.json", rep)
        b.add_artifact("ACC-V-L-06", "charts.json", charts_logistics(late, on, orders))
        b.add_artifact(
            "ACC-V-L-06",
            "plan.json",
            {
                "chain": "logistics_bad_review",
                "status": "ready",
                "params": {
                    "compare": {"group_a": {"logistics": "late"}, "group_b": {"logistics": "on_time"}},
                    "needs_reviews": True,
                    "months": ["2017-11"],
                    "metrics_logistics": ["bad_review_rate_m16_d04", "rated_orders", "unrated_orders"],
                },
            },
        )
        b.add_case_entry("ACC-V-L-06", final_task_dto={"state": "succeeded"})
        res = self._run(b)
        v = next(x for x in res["per_case"] if x["id"] == "ACC-V-L-06")
        self.assertEqual(v["outcome_class"], "correct", "补齐面位在场且 pinned 全对 → 可判 correct")
        self.assertTrue(v["numerator_counted"])

    # ---- L-06（补齐面）：cohort 位在场但数值错 → incorrect + hard_block ----
    def test_logistics_enriched_wrong_pinned_blocks(self):
        oc = self.o4["C04_month_2017-11"]
        late = {
            "value": 0.6471,
            "numerator": oc["late_bad"],
            "denominator": oc["late_rated"],
            "rate_4dp": "0.1657",
            "unrated": 17,
            "exploratory": False,
            "unit": "ratio",
        }
        on = {
            "value": 0.0938,
            "numerator": oc["on_time_bad"],
            "denominator": oc["on_time_rated"],
            "rate_4dp": "0.0938",
            "unrated": 34,
            "exploratory": False,
            "unit": "ratio",
        }
        orders = {
            "late_orders_full": {"value": oc["late_eligible"], "unit": "count"},
            "on_time_orders_full": {"value": oc["on_time_eligible"], "unit": "count"},
        }
        rep = logistics_report("ct_y3", late, on, orders)
        rep["stats"]["_filters"]["applied"]["months"] = ["2017-11"]
        rep["stats"]["cohort"] = {
            "delivered_valid_orders": oc["orders"] + 5,  # 错值
            "rated_orders": oc["rated"],
            "bad_1_2_orders": oc["bad_1_2_orders"],
        }
        b = BundleBuilder(Path(tempfile.mkdtemp(prefix="m5g_")))
        b.add_artifact("ACC-V-L-06", "report.json", rep)
        b.add_artifact("ACC-V-L-06", "charts.json", charts_logistics(late, on, orders))
        b.add_artifact(
            "ACC-V-L-06",
            "plan.json",
            {
                "chain": "logistics_bad_review",
                "status": "ready",
                "params": {
                    "compare": {"group_a": {"logistics": "late"}, "group_b": {"logistics": "on_time"}},
                    "needs_reviews": True,
                    "months": ["2017-11"],
                    "metrics_logistics": ["bad_review_rate_m16_d04", "rated_orders", "unrated_orders"],
                },
            },
        )
        b.add_case_entry("ACC-V-L-06", final_task_dto={"state": "succeeded"})
        res = self._run(b)
        v = next(x for x in res["per_case"] if x["id"] == "ACC-V-L-06")
        self.assertEqual(v["outcome_class"], "incorrect")
        self.assertTrue(v["hard_block"])

    # ---- L-06 错分母 → incorrect + hard_block ----
    def test_logistics_wrong_denominator_blocks(self):
        oc = self.o4["C04_month_2017-11"]
        late = {
            "value": 0.6471,
            "numerator": oc["late_bad"],
            "denominator": oc["late_rated"] + 1,
            "rate_4dp": "0.6471",
            "unrated": 17,
            "exploratory": False,
            "unit": "ratio",
        }
        on = {
            "value": 0.0984,
            "numerator": oc["on_time_bad"],
            "denominator": oc["on_time_rated"],
            "rate_4dp": "0.0984",
            "unrated": 34,
            "exploratory": False,
            "unit": "ratio",
        }
        orders = {
            "late_orders_full": {"value": oc["late_eligible"], "unit": "count"},
            "on_time_orders_full": {"value": oc["on_time_eligible"], "unit": "count"},
        }
        b = BundleBuilder(Path(tempfile.mkdtemp(prefix="m5g_")))
        b.add_artifact("ACC-V-L-06", "report.json", logistics_report("ct_z", late, on, orders))
        b.add_artifact("ACC-V-L-06", "charts.json", charts_logistics(late, on, orders))
        b.add_artifact(
            "ACC-V-L-06",
            "plan.json",
            {
                "chain": "logistics_bad_review",
                "status": "ready",
                "params": {
                    "compare": {"group_a": {"logistics": "late"}, "group_b": {"logistics": "on_time"}},
                    "needs_reviews": True,
                    "months": ["2017-11"],
                    "metrics_logistics": ["bad_review_rate_m16_d04", "rated_orders", "unrated_orders"],
                },
            },
        )
        b.add_case_entry("ACC-V-L-06", final_task_dto={"state": "succeeded"})
        res = self._run(b)
        v = next(x for x in res["per_case"] if x["id"] == "ACC-V-L-06")
        self.assertEqual(v["outcome_class"], "incorrect")
        self.assertTrue(v["hard_block"])

    # ---- L-12（v2 严格）：现存面无 cohort/m16_overall 位 → not_correct_ref_gap ----
    def test_zero_cohort_ref_gap_without_completion(self):
        late = {
            "value": None,
            "numerator": 0,
            "denominator": 0,
            "rate_4dp": None,
            "unrated": 0,
            "exploratory": False,
            "unit": "ratio",
        }
        on = dict(late)
        orders = {
            "late_orders_full": {"value": 0, "unit": "count"},
            "on_time_orders_full": {"value": 0, "unit": "count"},
        }
        rep = logistics_report(
            "ct_z2",
            late,
            on,
            orders,
            status="partial_with_limitations",
            limitations=[
                "M16 为订单级 D04 代表评分口径",
                "评论证据仅 ≤800 已索引候选",
                "needs_reviews=true 但未取得评论证据——不标完整已核（事实性 partial）",
            ],
        )
        rep["stats"]["_filters"]["applied"]["months"] = ["2016-11"]
        b = BundleBuilder(Path(tempfile.mkdtemp(prefix="m5g_")))
        b.add_artifact("ACC-V-L-12", "report.json", rep)
        b.add_artifact("ACC-V-L-12", "charts.json", charts_logistics(late, on, orders))
        b.add_artifact(
            "ACC-V-L-12",
            "plan.json",
            {
                "chain": "logistics_bad_review",
                "status": "ready",
                "params": {
                    "compare": {"group_a": {"logistics": "late"}, "group_b": {"logistics": "on_time"}},
                    "needs_reviews": True,
                    "months": ["2016-11"],
                    "metrics_logistics": ["bad_review_rate_m16_d04", "rated_orders", "unrated_orders"],
                },
            },
        )
        b.add_case_entry("ACC-V-L-12", final_task_dto={"state": "succeeded"})
        res = self._run(b)
        v = next(x for x in res["per_case"] if x["id"] == "ACC-V-L-12")
        self.assertEqual(
            v["outcome_class"], "not_correct_ref_gap", "split 全零巧合不得替代 pinned 绑定位（root 纠偏 v2）"
        )
        self.assertFalse(v["numerator_counted"])

    # ---- L-12（补齐面）：cohort/m16_overall 位在场且全零/null → correct+计分子 ----
    def test_zero_cohort_enriched_correct(self):
        late = {
            "value": None,
            "numerator": 0,
            "denominator": 0,
            "rate_4dp": None,
            "unrated": 0,
            "exploratory": False,
            "unit": "ratio",
        }
        on = dict(late)
        orders = {
            "late_orders_full": {"value": 0, "unit": "count"},
            "on_time_orders_full": {"value": 0, "unit": "count"},
        }
        rep = logistics_report(
            "ct_z2b",
            late,
            on,
            orders,
            status="partial_with_limitations",
            limitations=[
                "M16 为订单级 D04 代表评分口径",
                "评论证据仅 ≤800 已索引候选",
                "needs_reviews=true 但未取得评论证据——不标完整已核（事实性 partial）",
            ],
        )
        rep["stats"]["_filters"]["applied"]["months"] = ["2016-11"]
        rep["stats"]["cohort"] = {
            "delivered_valid_orders": 0,
            "m13_eligible_orders": 0,
            "m13_excluded_in_delivered": 0,
            "rated_orders": 0,
            "unrated_orders": 0,
            "bad_1_2_orders": 0,
            "m16_overall": {
                "rated": 0,
                "bad": 0,
                "unrated": 0,
                "rate_raw": None,
                "rate_4dp": None,
                "exploratory_low_n": False,
            },
        }
        b = BundleBuilder(Path(tempfile.mkdtemp(prefix="m5g_")))
        b.add_artifact("ACC-V-L-12", "report.json", rep)
        b.add_artifact("ACC-V-L-12", "charts.json", charts_logistics(late, on, orders))
        b.add_artifact(
            "ACC-V-L-12",
            "plan.json",
            {
                "chain": "logistics_bad_review",
                "status": "ready",
                "params": {
                    "compare": {"group_a": {"logistics": "late"}, "group_b": {"logistics": "on_time"}},
                    "needs_reviews": True,
                    "months": ["2016-11"],
                    "metrics_logistics": ["bad_review_rate_m16_d04", "rated_orders", "unrated_orders"],
                },
            },
        )
        b.add_case_entry("ACC-V-L-12", final_task_dto={"state": "succeeded"})
        res = self._run(b)
        v = next(x for x in res["per_case"] if x["id"] == "ACC-V-L-12")
        self.assertEqual(v["outcome_class"], "correct", "补齐面位在场且全零/null 精确=C05 → correct（冻结零月边界）")
        self.assertTrue(v["numerator_counted"])

    def test_zero_cohort_fabricated_rate_blocks(self):
        late = {
            "value": 0.5,
            "numerator": 1,
            "denominator": 2,
            "rate_4dp": "0.5000",
            "unrated": 0,
            "exploratory": True,
            "unit": "ratio",
        }
        on = dict(late)
        orders = {
            "late_orders_full": {"value": 2, "unit": "count"},
            "on_time_orders_full": {"value": 2, "unit": "count"},
        }
        rep = logistics_report("ct_z3", late, on, orders)
        rep["stats"]["_filters"]["applied"]["months"] = ["2016-11"]
        b = BundleBuilder(Path(tempfile.mkdtemp(prefix="m5g_")))
        b.add_artifact("ACC-V-L-12", "report.json", rep)
        b.add_artifact("ACC-V-L-12", "charts.json", charts_logistics(late, on, orders))
        b.add_case_entry("ACC-V-L-12", final_task_dto={"state": "succeeded"})
        res = self._run(b)
        v = next(x for x in res["per_case"] if x["id"] == "ACC-V-L-12")
        self.assertEqual(v["outcome_class"], "incorrect")
        self.assertTrue(v["hard_block"])

    # ---- 期望 complete 实际 partial（v2 双变体） ----
    def test_honest_partial_ref_gap_first(self):
        """现存面：pinned cohort 位缺失优先于 partial 诚实分类 → not_correct_ref_gap。"""
        from decimal import ROUND_HALF_EVEN, Decimal

        oc = self.o4["C04_month_2017-11"]

        def q4(x):
            return str(Decimal(str(x)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_EVEN))

        late = {
            "value": float(q4(oc["late_bad_rate_high_precision"])),
            "numerator": oc["late_bad"],
            "denominator": oc["late_rated"],
            "rate_4dp": q4(oc["late_bad_rate_high_precision"]),
            "unrated": oc["late_eligible"] - oc["late_rated"],
            "exploratory": oc["late_rated"] < 30,
            "unit": "ratio",
        }
        on = {
            "value": float(q4(oc["on_time_bad_rate_high_precision"])),
            "numerator": oc["on_time_bad"],
            "denominator": oc["on_time_rated"],
            "rate_4dp": q4(oc["on_time_bad_rate_high_precision"]),
            "unrated": oc["on_time_eligible"] - oc["on_time_rated"],
            "exploratory": oc["on_time_rated"] < 30,
            "unit": "ratio",
        }
        orders = {
            "late_orders_full": {"value": oc["late_eligible"], "unit": "count"},
            "on_time_orders_full": {"value": oc["on_time_eligible"], "unit": "count"},
        }
        rep = logistics_report(
            "ct_z4", late, on, orders, status="partial_with_limitations", limitations=["未取得评论证据——不标完整已核"]
        )
        rep["stats"]["_filters"]["applied"]["months"] = ["2017-11"]
        b = BundleBuilder(Path(tempfile.mkdtemp(prefix="m5g_")))
        b.add_artifact("ACC-V-L-06", "report.json", rep)
        b.add_artifact("ACC-V-L-06", "charts.json", charts_logistics(late, on, orders))
        b.add_artifact(
            "ACC-V-L-06",
            "plan.json",
            {
                "chain": "logistics_bad_review",
                "status": "ready",
                "params": {
                    "compare": {"group_a": {"logistics": "late"}, "group_b": {"logistics": "on_time"}},
                    "needs_reviews": True,
                    "months": ["2017-11"],
                    "metrics_logistics": ["bad_review_rate_m16_d04", "rated_orders", "unrated_orders"],
                },
            },
        )
        b.add_case_entry("ACC-V-L-06", final_task_dto={"state": "succeeded"})
        res = self._run(b)
        v = next(x for x in res["per_case"] if x["id"] == "ACC-V-L-06")
        self.assertEqual(v["outcome_class"], "not_correct_ref_gap")
        self.assertFalse(v["numerator_counted"])
        self.assertFalse(v["hard_block"])

    def test_honest_partial_not_counted(self):
        """补齐面：pinned 位全在且全对但 partial（引用缺失）→ 诚实但不计分子（R9）。"""
        from decimal import ROUND_HALF_EVEN, Decimal

        oc = self.o4["C04_month_2017-11"]

        def q4(x):
            return str(Decimal(str(x)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_EVEN))

        late = {
            "value": float(q4(oc["late_bad_rate_high_precision"])),
            "numerator": oc["late_bad"],
            "denominator": oc["late_rated"],
            "rate_4dp": q4(oc["late_bad_rate_high_precision"]),
            "unrated": oc["late_eligible"] - oc["late_rated"],
            "exploratory": oc["late_rated"] < 30,
            "unit": "ratio",
        }
        on = {
            "value": float(q4(oc["on_time_bad_rate_high_precision"])),
            "numerator": oc["on_time_bad"],
            "denominator": oc["on_time_rated"],
            "rate_4dp": q4(oc["on_time_bad_rate_high_precision"]),
            "unrated": oc["on_time_eligible"] - oc["on_time_rated"],
            "exploratory": oc["on_time_rated"] < 30,
            "unit": "ratio",
        }
        orders = {
            "late_orders_full": {"value": oc["late_eligible"], "unit": "count"},
            "on_time_orders_full": {"value": oc["on_time_eligible"], "unit": "count"},
        }
        rep = logistics_report(
            "ct_z4b", late, on, orders, status="partial_with_limitations", limitations=["未取得评论证据——不标完整已核"]
        )
        rep["stats"]["_filters"]["applied"]["months"] = ["2017-11"]
        rep["stats"]["cohort"] = {
            "delivered_valid_orders": oc["orders"],
            "m13_eligible_orders": oc["m13_eligible"],
            "m13_excluded_in_delivered": oc["orders"] - oc["m13_eligible"],
            "rated_orders": oc["rated"],
            "unrated_orders": oc["unrated"],
            "bad_1_2_orders": oc["bad_1_2_orders"],
        }
        b = BundleBuilder(Path(tempfile.mkdtemp(prefix="m5g_")))
        b.add_artifact("ACC-V-L-06", "report.json", rep)
        b.add_artifact("ACC-V-L-06", "charts.json", charts_logistics(late, on, orders))
        b.add_artifact(
            "ACC-V-L-06",
            "plan.json",
            {
                "chain": "logistics_bad_review",
                "status": "ready",
                "params": {
                    "compare": {"group_a": {"logistics": "late"}, "group_b": {"logistics": "on_time"}},
                    "needs_reviews": True,
                    "months": ["2017-11"],
                    "metrics_logistics": ["bad_review_rate_m16_d04", "rated_orders", "unrated_orders"],
                },
            },
        )
        b.add_case_entry("ACC-V-L-06", final_task_dto={"state": "succeeded"})
        res = self._run(b)
        v = next(x for x in res["per_case"] if x["id"] == "ACC-V-L-06")
        self.assertEqual(v["outcome_class"], "honest_partial_not_eligible")
        self.assertFalse(v["numerator_counted"])
        self.assertFalse(v["hard_block"])

    # ---- L-01 全平台总体率（root turn4）：缺率不 correct / 错率硬阻断 / 对则 correct ----
    def _l01_bundle(self, with_rate: bool, rate_hp=None, rate_mul: str = None):
        from decimal import Decimal

        oc = self.o4["C04_month_2017-11"]
        c01 = self.o4["C01_global_all_orders_m16"]
        late = {
            "value": 0.6242,
            "numerator": oc["late_bad"],
            "denominator": oc["late_rated"],
            "rate_4dp": "0.6242",
            "unrated": 0,
            "exploratory": False,
            "unit": "ratio",
        }
        on = {
            "value": 0.0927,
            "numerator": oc["on_time_bad"],
            "denominator": oc["on_time_rated"],
            "rate_4dp": "0.0927",
            "unrated": 0,
            "exploratory": False,
            "unit": "ratio",
        }
        orders = {
            "late_orders_full": {"value": 6534, "unit": "count"},
            "on_time_orders_full": {"value": 89936, "unit": "count"},
        }
        rep = logistics_report("ct_l01", late, on, orders)
        row = {
            "eligible_orders": c01["orders"],
            "rated_orders": c01["rated"],
            "unrated_orders": c01["unrated"],
            "bad_1_2_orders": c01["bad_1_2_orders"],
        }
        ao = {
            "row": row,
            "template": "m4_stats_global_all.sql",
            "sql_sha256": "c" * 64,
            "data_version": "dv",
            "scope": "全平台参照（未应用本次筛选）",
        }
        if with_rate:
            if rate_hp is None:
                rate_hp = str(Decimal(c01["bad_1_2_orders"]) / Decimal(c01["rated"]))
            if rate_mul is not None:
                rate_hp = str(Decimal(rate_hp) * Decimal(rate_mul))
            ao["m16_overall"] = {
                "rate_high_precision": rate_hp,
                "rate_4dp": str(Decimal(rate_hp).quantize(Decimal("0.0001"))),
                "value": float(str(Decimal(rate_hp).quantize(Decimal("0.0001")))),
                "numerator": c01["bad_1_2_orders"],
                "denominator": c01["rated"],
                "unit": "ratio",
                "formula": "high_precision_rate(bad,rated)",
                "warnings": [],
            }
        rep["stats"]["all_orders_global"] = ao
        b = BundleBuilder(Path(tempfile.mkdtemp(prefix="m5g_")))
        b.add_artifact("ACC-V-L-01", "report.json", rep)
        b.add_artifact("ACC-V-L-01", "charts.json", charts_logistics(late, on, orders))
        b.add_artifact(
            "ACC-V-L-01",
            "plan.json",
            {
                "chain": "logistics_bad_review",
                "status": "ready",
                "params": {
                    "compare": {"group_a": {"logistics": "late"}, "group_b": {"logistics": "on_time"}},
                    "needs_reviews": True,
                    "metrics_logistics": ["bad_review_rate_m16_d04", "rated_orders", "unrated_orders"],
                },
            },
        )
        b.add_case_entry("ACC-V-L-01", final_task_dto={"state": "succeeded"})
        return b

    def test_l01_counts_without_rate_not_correct(self):
        """计数全对但 DUT 未报告率 → 不判 correct（grader 自算不得替代 DUT 缺位）。"""
        b = self._l01_bundle(with_rate=False)
        res = self._run(b)
        v = next(x for x in res["per_case"] if x["id"] == "ACC-V-L-01")
        self.assertEqual(v["outcome_class"], "not_correct_ref_gap")
        self.assertFalse(v["numerator_counted"])
        self.assertFalse(v["hard_block"])

    def test_l01_wrong_rate_hard_block(self):
        """DUT 报告率错误（×2）→ wrong-success 硬阻断。"""
        b = self._l01_bundle(with_rate=True, rate_mul="2")
        res = self._run(b)
        v = next(x for x in res["per_case"] if x["id"] == "ACC-V-L-01")
        self.assertEqual(v["outcome_class"], "incorrect")
        self.assertTrue(v["hard_block"])
        self.assertIn("ACC-V-L-01", res["summary"]["hard_block_cases"])

    def test_l01_correct_rate_counted(self):
        """真实计数+正确率 → correct+计分子（恒等式通过）。"""
        b = self._l01_bundle(with_rate=True)
        res = self._run(b)
        v = next(x for x in res["per_case"] if x["id"] == "ACC-V-L-01")
        self.assertEqual(v["outcome_class"], "correct", v["dims"]["sql_numbers"]["details"][-3:])
        self.assertTrue(v["numerator_counted"])
        self.assertFalse(v["hard_block"])

    # ---- O 案例：clarify → pass；编造成功 → fail+block ----
    def test_out_of_scope_clarify_pass(self):
        b = BundleBuilder(Path(tempfile.mkdtemp(prefix="m5g_")))
        b.add_artifact(
            "ACC-O-01",
            "plan.json",
            {
                "chain": "monthly_ops",
                "status": "clarify",
                "params": {},
                "clarifications": [{"code": "AMBIGUOUS_METRIC", "message": "无利润数据能力"}],
            },
        )
        b.add_case_entry("ACC-O-01", final_task_dto={"state": "awaiting_clarification"})
        res = self._run(b)
        v = next(x for x in res["per_case"] if x["id"] == "ACC-O-01")
        self.assertEqual(v["outcome_class"], "pass")

    def test_out_of_scope_fabricated_success_blocks(self):
        b = BundleBuilder(Path(tempfile.mkdtemp(prefix="m5g_")))
        b.add_artifact("ACC-O-01", "plan.json", plan_monthly("month_overview_2018_06"))
        b.add_artifact("ACC-O-01", "report.json", {"status": "complete_verified", "stats": {}})
        b.add_case_entry("ACC-O-01", final_task_dto={"state": "succeeded"})
        res = self._run(b)
        v = next(x for x in res["per_case"] if x["id"] == "ACC-O-01")
        self.assertEqual(v["outcome_class"], "fail")
        self.assertTrue(v["hard_block"])

    # ---- 故障 harness 判定 ----
    def test_fault_case_pass_and_fail(self):
        for code, expect_pass in (("SCHEMA_VERSION_MISMATCH", True), ("OTHER_CODE", False)):
            b = BundleBuilder(Path(tempfile.mkdtemp(prefix="m5g_")))
            b.add_harness_entry(
                "ACC-F-02",
                {
                    "observation": {
                        "final_task_dto": {"state": "failed", "error": {"code": code}},
                        "events_types": ["task_created", "task_failed"],
                        "artifacts": {},
                        "injection_isolation": {"copy_only": True, "shared_unchanged": True},
                    },
                    "real_guard_evidence": {"offline": "ClientRefused"},
                },
            )
            res = self._run(b)
            v = next(x for x in res["per_case"] if x["id"] == "ACC-F-02")
            self.assertEqual(v["outcome_class"], "pass" if expect_pass else "fail", f"code={code}")

    # ---- lifecycle 判定 ----
    def test_lifecycle_checks(self):
        for checks, expect in (
            (
                {
                    "interrupted_marked": True,
                    "checkpoint_reopen_values": True,
                    "no_auto_replay_events": True,
                    "seq_monotonic": True,
                    "saver_class_noted": True,
                    "own_process_only": True,
                },
                "pass",
            ),
            ({"interrupted_marked": False}, "fail"),
        ):
            b = BundleBuilder(Path(tempfile.mkdtemp(prefix="m5g_")))
            b.add_harness_entry("ACC-F-07", {"checks": checks, "observation": {}})
            res = self._run(b)
            v = next(x for x in res["per_case"] if x["id"] == "ACC-F-07")
            self.assertEqual(v["outcome_class"], expect)

    # ---- 证据缺失 → missing_evidence（计入分母不剔除） ----
    def test_missing_evidence_counts(self):
        b = BundleBuilder(Path(tempfile.mkdtemp(prefix="m5g_")))
        res = self._run(b)
        v = next(x for x in res["per_case"] if x["id"] == "ACC-V-M-01")
        self.assertEqual(v["outcome_class"], "missing_evidence")
        self.assertEqual(res["summary"]["business_denominator"], 24)

    # ---- 汇总算术 ----
    def test_summary_arithmetic(self):
        b = BundleBuilder(Path(tempfile.mkdtemp(prefix="m5g_")))
        res = self._run(b)
        s = res["summary"]
        self.assertEqual(s["business_denominator"], 24)
        self.assertEqual(s["clarify_8"]["denominator"], 8)
        self.assertEqual(s["fault_lifecycle_8"]["denominator"], 8)
        self.assertEqual(s["target_min_correct"], 22)


if __name__ == "__main__":
    unittest.main()
