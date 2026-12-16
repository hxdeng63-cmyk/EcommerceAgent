# -*- coding: utf-8 -*-
"""M5-04 业务图流程离线单测（stub planner/analyzer/KB/快照；零网络零 DB）：

- 条件路由真实路径：ready→sql→analysis→validate→report；clarify/unsupported 不发 SQL；
- 调用方 task_id 贯穿：事件/报告/ChartDataset/decision 全链同 ID 不重哈希；
- state 无资源：final_state 键 ⊆ STATE_FIELDS 且 JSON 可序列化；
- 事件契约：commerce_m5/task_event@1；node 事件来自实际执行路径。
真实服务链路由 scripts/smoke/commerce_graph.py CLI 实跑另证（真实与注入分列）。
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
for p in (str(REPO), str(REPO / "services")):
    if p not in sys.path:
        sys.path.insert(0, p)

import commerce_contracts as cc  # noqa: E402
from agent.commerce import graph as grf  # noqa: E402
from agent.commerce.graph_state import STATE_FIELDS  # noqa: E402
from agent.commerce.nodes import default_fns  # noqa: E402

KB = "kb-stub-1"


def _snap():
    return {"d6": {"active_data_version": "dv", "physical_db": "db", "gate_state": "open",
                    "journal_state": "ok", "pointer_sha256": "x", "gate_sha256": "y"},
             "corpus": {"release_seq": 1, "corpus_version": "cv", "manifest_sha256": "c" * 64},
             "index": {"release_seq": 1, "index_version": "iv", "corpus_version": "cv",
                        "binding_sha256": "b", "manifest_sha256": "i" * 64}}


def _offline_fns(**extra):
    fns = default_fns()
    fns["snapshot"] = _snap
    # KB 重读桩（生产默认=真实 01 load_state；离线测试不触真实 KB）
    fns["kb_load_state"] = lambda: {"pointer": {"kb_version": KB, "release_seq": 3,
                                                 "manifest_sha256": "a" * 64,
                                                 "dataset_id": "ds_stub"}}
    fns.update(extra)
    return fns


class StubAnalyzer:
    def __init__(self):
        self.calls: list[str] = []

    def answer(self, key):
        self.calls.append(key)
        return SimpleNamespace(
            question_key=key, intent="month_pair_compare",
            params={"a": "2018-06", "b": "2018-07"},
            executions=[{"sql": f"SELECT month, revenue FROM t WHERE k={key!r}",
                          "columns": ["month", "revenue"],
                          "rows": [["2018-06", "100.0"], ["2018-07", "120.0"]],
                          "elapsed_ms": 5}],
            metrics_used=["m01_monthly_goods_revenue_delivered_brl"], exclusions=[],
            versions={"before": {}, "after": {}})


class StubKnowledge:
    state = {"pointer": {"kb_version": KB, "release_seq": 3,
                          "manifest_sha256": "a" * 64, "dataset_id": "ds_stub",
                          "data_version": "dv1"}}

    def query(self, ktype, question, **kw):
        return {"status": "ok", "entries": [], "failure": None,
                 "provenance": {"kb_version": KB}}


class StubPlanner:
    def __init__(self, outcome):
        self.outcome = outcome
        self.calls = 0

    def plan_question(self, q):
        self.calls += 1
        o = dict(self.outcome)
        o.setdefault("trace", {"counters": {"model_attempts": 1, "rule_shortcut_used": 0},
                                "kb": {"status": "ok", "kb_version": KB}})
        return o


def _stub_runtime(kb_state=None):
    return SimpleNamespace(analyzer=StubAnalyzer(),
                            retriever=SimpleNamespace(
                                mapping_state={"mapping": {}, "index_version": "iv",
                                                "dataset_id": "ds", "corpus_version": "cv"}),
                            corpus={}, key_map=cc.key_intent_map(),
                            kb_state=kb_state if kb_state is not None
                            else {"pointer": {"kb_version": KB, "release_seq": 3,
                                               "manifest_sha256": "a" * 64,
                                               "dataset_id": "ds_stub"}})


def _plan_monthly():
    return {"contract": "commerce_m5/query_plan@1", "plan_id": "qp_flow00000001",
             "chain": "monthly_ops", "intent": "month_pair_compare",
             "question_raw": "比较 2018 年 6 月与 7 月销售额", "status": "ready",
             "params": {"d07_question_key": "compare_2018_06_07"},
             "evidence_policy": dict(cc.EVIDENCE_POLICY), "rejected_reason": None}


def _plan_clarify():
    return {"contract": "commerce_m5/query_plan@1", "plan_id": "qp_flow00000002",
             "chain": "logistics_bad_review",
             "intent": "logistics_late_vs_on_time_bad_review",
             "question_raw": "上个月差评情况怎么样", "status": "clarify",
             "params": {}, "evidence_policy": dict(cc.EVIDENCE_POLICY),
             "clarifications": [{"code": "MISSING_MONTH", "message": "请明确具体年月"}],
             "rejected_reason": None}


def _plan_unsupported():
    return {"contract": "commerce_m5/query_plan@1", "plan_id": "qp_flow00000003",
             "chain": "monthly_ops", "intent": "unsupported",
             "question_raw": "帮我预测下个月销售额", "status": "unsupported",
             "params": {}, "evidence_policy": dict(cc.EVIDENCE_POLICY),
             "rejected_reason": "UNSUPPORTED_INTENT"}


def _run(planner_outcome, question, task_id="ct_flowtest0001", *, fns=None):
    runtime = _stub_runtime()
    planner = StubPlanner(planner_outcome)
    res = grf.run_commerce_graph(question, task_id, runtime=runtime, planner=planner,
                                  knowledge=StubKnowledge(),
                                  fns=fns or _offline_fns())
    return res, runtime, planner


class TestMonthlyReadyFlow(unittest.TestCase):
    def test_ready_monthly_full_path_and_taskid(self):
        res, runtime, planner = _run({"status": "ready", "plan": _plan_monthly(),
                                       "error": None},
                                      "比较 2018 年 6 月与 7 月销售额")
        self.assertEqual(res["status"], "complete_verified")
        self.assertEqual(runtime.analyzer.calls, ["compare_2018_06_07"])  # 恰一次真实执行
        d = res["decision"]
        self.assertEqual(d["node_sequence"], ["planner", "sql", "analysis", "validate", "report"])
        self.assertEqual(d["task_id"], "ct_flowtest0001")
        rep = res["final_state"]["report"]
        self.assertEqual(rep["task_id"], "ct_flowtest0001")
        for c in res["final_state"]["charts"]:
            self.assertEqual(c["task_id"], "ct_flowtest0001")
        for ev in res["events"]:
            self.assertEqual(ev["contract"], "commerce_m5/task_event@1")
            self.assertEqual(ev["task_id"], "ct_flowtest0001")
        # 版本接缝：kb_version 来自 pointer，versions 与 kb_provenance 一致
        prov = res["final_state"]["kb_provenance"]
        self.assertEqual(prov["kb_version"], KB)
        self.assertEqual(res["final_state"]["versions"]["kb_version"], KB)
        self.assertEqual(d["kb_version"], KB)
        self.assertEqual(d["versions"]["d6_data_version"], "dv")

    def test_state_no_resources_and_jsonable(self):
        res, _, _ = _run({"status": "ready", "plan": _plan_monthly(), "error": None}, "q")
        st = res["final_state"]
        self.assertTrue(set(st.keys()) <= set(STATE_FIELDS))
        blob = json.dumps(st, ensure_ascii=False)
        self.assertNotIn("facade_ctx", blob)
        self.assertNotIn("run_record", blob)
        # 每个值递归无可调用对象（资源不入 state）
        def _walk(x):
            if callable(x):
                return True
            if isinstance(x, dict):
                return any(_walk(v) for v in x.values())
            if isinstance(x, list):
                return any(_walk(v) for v in x)
            return False
        self.assertFalse(_walk(st))

    def test_monthly_analysis_no_requery_and_aliases(self):
        res, runtime, _ = _run({"status": "ready", "plan": _plan_monthly(), "error": None}, "q")
        an = res["final_state"]["steps"]["analysis"]
        self.assertTrue(an["ok"])
        self.assertEqual(an["payload"]["requested_metrics_aliases"], [])
        self.assertEqual(an["payload"]["actual_metric_ids_produced"],
                         ["m01_monthly_goods_revenue_delivered_brl",
                          "m10_sales_mom_pct_goods_revenue",
                          "m11_category_sales_contribution"])
        self.assertEqual(runtime.analyzer.calls, ["compare_2018_06_07"])  # analysis 未重查


class TestConditionalTerminals(unittest.TestCase):
    def test_clarify_no_sql_no_report(self):
        res, runtime, _ = _run({"status": "clarify", "plan": _plan_clarify(), "error": None},
                                "上个月差评情况怎么样")
        self.assertEqual(res["status"], "clarify")
        self.assertEqual(runtime.analyzer.calls, [])  # 澄清不发 SQL
        self.assertIsNone(res["final_state"].get("report"))
        types = [e["type"] for e in res["events"]]
        self.assertIn("plan_clarify", types)
        self.assertNotIn("sql_ok", types)

    def test_unsupported_no_sql_no_report(self):
        res, runtime, _ = _run({"status": "unsupported", "plan": _plan_unsupported(),
                                 "error": None}, "帮我预测下个月销售额")
        self.assertEqual(res["status"], "unsupported")
        self.assertEqual(runtime.analyzer.calls, [])
        self.assertIsNone(res["final_state"].get("report"))
        self.assertIn("plan_rejected", [e["type"] for e in res["events"]])

    def test_planner_failed_terminal(self):
        res, _, _ = _run({"status": "failed",
                           "error": {"code": "MODEL_UNAVAILABLE", "detail_masked": "down"},
                           "plan": None}, "q")
        self.assertEqual(res["status"], "failed")
        self.assertEqual(res["decision"]["planner_error"]["code"], "MODEL_UNAVAILABLE")
        self.assertIsNone(res["final_state"].get("report"))

    def test_route_planner_defaults_failed(self):
        self.assertEqual(grf.route_planner({"plan_status": "pending"}), "failed")


class TestTaskIdContract(unittest.TestCase):
    def test_task_id_required(self):
        with self.assertRaises(ValueError):
            grf.run_commerce_graph("q", None, runtime=_stub_runtime(),
                                    planner=StubPlanner({"status": "ready",
                                                          "plan": _plan_monthly()}),
                                    fns=_offline_fns())

    def test_caller_task_id_never_rehashed(self):
        res, _, _ = _run({"status": "ready", "plan": _plan_monthly(), "error": None},
                          "q", task_id="ct_caller_given_12345")
        self.assertEqual(res["task_id"], "ct_caller_given_12345")
        self.assertEqual(res["decision"]["task_id"], "ct_caller_given_12345")


if __name__ == "__main__":
    unittest.main()
