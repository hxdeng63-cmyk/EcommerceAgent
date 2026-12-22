"""M5-04 业务图 fail-closed/取消/版本离线单测（stub；零网络零 DB）：

- SQL 异常/坏引用审计/快照漂移/KB 版本漂移/KB 版本错配/oracle 校验失败 → 真实 fail-closed
  （不出成功报告）；
- 取消在节点边界生效（取消后 SQL 不执行；不强停远端服务如实语义）；
- 报告链机械校验失败 → REPORT_CHAIN_INVALID。
真实服务链路故障注入由 CLI 实跑另证（真实与注入分列）。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
for p in (str(REPO), str(REPO / "services")):
    if p not in sys.path:
        sys.path.insert(0, p)

import commerce_contracts as cc  # noqa: E402
from logistics_review_analysis import ReportAuditFailed  # noqa: E402

from agent.commerce import graph as grf  # noqa: E402
from agent.commerce.nodes import default_fns  # noqa: E402

KB = "kb-stub-1"
SHA = "b" * 64


def _snap():
    return {
        "d6": {
            "active_data_version": "dv",
            "physical_db": "db",
            "gate_state": "open",
            "journal_state": "ok",
            "pointer_sha256": "x",
            "gate_sha256": "y",
        },
        "corpus": {"release_seq": 1, "corpus_version": "cv", "manifest_sha256": "c" * 64},
        "index": {
            "release_seq": 1,
            "index_version": "iv",
            "corpus_version": "cv",
            "binding_sha256": "b",
            "manifest_sha256": "i" * 64,
        },
    }


class StubAnalyzer:
    def __init__(self, boom=False):
        self.calls: list[str] = []
        self.boom = boom

    def answer(self, key):
        self.calls.append(key)
        if self.boom:
            raise RuntimeError("connection refused (masked-detail)")
        return SimpleNamespace(
            question_key=key,
            intent="month_pair_compare",
            params={"a": "2018-06"},
            executions=[
                {"sql": "SELECT 1", "columns": ["m", "revenue"], "rows": [["2018-06", "100.0"]], "elapsed_ms": 5}
            ],
            metrics_used=["m01_monthly_goods_revenue_delivered_brl"],
            exclusions=[],
            versions={},
        )


class StubKnowledge:
    def __init__(self, kb=KB):
        self.state = {
            "pointer": {"kb_version": kb, "release_seq": 3, "manifest_sha256": "a" * 64, "dataset_id": "ds_stub"}
        }


class StubPlanner:
    def __init__(self, outcome, kb=KB):
        self.outcome = outcome
        self.kb = kb

    def plan_question(self, q):
        o = dict(self.outcome)
        o.setdefault("trace", {"counters": {"model_attempts": 1}, "kb": {"status": "ok", "kb_version": self.kb}})
        return o


def _stub_runtime(boom=False, kb_state=None):
    return SimpleNamespace(
        analyzer=StubAnalyzer(boom),
        retriever=SimpleNamespace(
            mapping_state={"mapping": {}, "index_version": "iv", "dataset_id": "ds", "corpus_version": "cv"}
        ),
        corpus={},
        key_map=cc.key_intent_map(),
        kb_state=kb_state
        if kb_state is not None
        else {"pointer": {"kb_version": KB, "release_seq": 3, "manifest_sha256": "a" * 64, "dataset_id": "ds_stub"}},
    )


def _plan_monthly():
    return {
        "contract": "commerce_m5/query_plan@1",
        "plan_id": "qp_fc000000001",
        "chain": "monthly_ops",
        "intent": "month_pair_compare",
        "question_raw": "比较 2018 年 6 月与 7 月",
        "status": "ready",
        "params": {"d07_question_key": "compare_2018_06_07"},
        "evidence_policy": dict(cc.EVIDENCE_POLICY),
        "rejected_reason": None,
    }


def _plan_logistics():
    return {
        "contract": "commerce_m5/query_plan@1",
        "plan_id": "qp_fc000000002",
        "chain": "logistics_bad_review",
        "intent": "logistics_late_vs_on_time_bad_review",
        "question_raw": "分析 SP 州 2018-07 差评率对比",
        "status": "ready",
        "params": {
            "months": ["2018-07"],
            "states": ["SP"],
            "compare": {"group_a": {"logistics": "late"}, "group_b": {"logistics": "on_time"}},
            "needs_reviews": True,
        },
        "evidence_policy": dict(cc.EVIDENCE_POLICY),
        "rejected_reason": None,
    }


def _offline_fns(**extra):
    fns = default_fns()
    fns["snapshot"] = _snap
    # KB 重读桩（生产默认=真实 01 load_state；离线测试不触真实 KB）
    fns["kb_load_state"] = lambda: {
        "pointer": {"kb_version": KB, "release_seq": 3, "manifest_sha256": "a" * 64, "dataset_id": "ds_stub"}
    }
    fns.update(extra)
    return fns


_UNSET = object()


def _run(
    outcome,
    question,
    task_id="ct_fctest00001",
    *,
    fns=None,
    runtime=_UNSET,
    planner=_UNSET,
    knowledge=_UNSET,
    cancel_check=None,
):
    res = grf.run_commerce_graph(
        question,
        task_id,
        runtime=_stub_runtime() if runtime is _UNSET else runtime,
        planner=StubPlanner(outcome) if planner is _UNSET else planner,
        knowledge=StubKnowledge() if knowledge is _UNSET else knowledge,
        fns=fns or _offline_fns(),
        cancel_check=cancel_check,
    )
    return res


class TestFailClosed(unittest.TestCase):
    def test_sql_exception_failed_no_report(self):
        res = _run({"status": "ready", "plan": _plan_monthly(), "error": None}, "q", runtime=_stub_runtime(boom=True))
        self.assertEqual(res["status"], "failed")
        self.assertEqual(res["decision"]["error"]["node"], "sql")
        self.assertIsNone(res["final_state"].get("report"))

    def test_citation_audit_failure_failed_no_report(self):
        def boom_retrieve(plan, keys, runtime, ctx):
            raise ReportAuditFailed("CITATION_TEXT_SHA_MISMATCH", "rk_1")

        fns = _offline_fns(
            logistics_stats=lambda plan, runtime, ctx: cc.StepResult(
                step="sql",
                ok=True,
                payload={
                    "cohort": {
                        "m16_late": {
                            "rated": 35,
                            "bad": 14,
                            "rate_raw": 0.4,
                            "rate_4dp": "0.4000",
                            "exploratory_low_n": False,
                        },
                        "m16_on_time": {
                            "rated": 145,
                            "bad": 16,
                            "rate_raw": 0.1103,
                            "rate_4dp": "0.1103",
                            "exploratory_low_n": False,
                        },
                        "late_unrated": 5,
                        "on_time_unrated": 15,
                        "late_minus_on_time_percentage_points": "28.9655",
                        "exploratory_groups": [],
                        "empty_cohort": False,
                        "late_orders_full": 40,
                        "on_time_orders_full": 160,
                        "sql": "SELECT 1",
                    },
                    "counts": {
                        "counts": {
                            "candidate_reviews_total": 10,
                            "loaded_sanitized_nonempty": 3,
                            "candidate_reviews_indexed": 2,
                        },
                        "coverage_indexed_over_total_raw": "2/10",
                        "full_source_nonempty_count": None,
                    },
                },
            ),
            logistics_candidates=lambda plan, runtime, ctx: cc.StepResult(
                step="retrieve", ok=True, payload={"candidate_keys": ["rk_1"], "n": 1}
            ),
            logistics_retrieve=boom_retrieve,
        )
        res = _run({"status": "ready", "plan": _plan_logistics(), "error": None}, "q", fns=fns)
        self.assertEqual(res["status"], "failed")
        self.assertEqual(res["decision"]["error"]["code"], "CITATION_TEXT_SHA_MISMATCH")
        self.assertEqual(res["decision"]["error"]["node"], "retrieve")
        self.assertIsNone(res["final_state"].get("report"))
        self.assertNotIn("report_ok", [e["type"] for e in res["events"]])

    def test_snapshot_drift_failed_no_report(self):
        calls = {"n": 0}

        def drift_snap():
            calls["n"] += 1
            s = _snap()
            if calls["n"] > 1:  # 首次（起跑前）原样；后续（validator/post）版本已变
                s["d6"]["active_data_version"] = "dv_CHANGED"
            return s

        fns = _offline_fns(snapshot=drift_snap)
        res = _run({"status": "ready", "plan": _plan_monthly(), "error": None}, "q", fns=fns)
        self.assertEqual(res["status"], "failed")
        self.assertIsNone(res["final_state"].get("report"))
        self.assertIn("validate_fail", [e["type"] for e in res["events"]])

    def test_kb_version_mismatch_planner_vs_runtime(self):
        res = _run(
            {"status": "ready", "plan": _plan_monthly(), "error": None},
            "q",
            knowledge=StubKnowledge("kb-stub-2"),  # planner 侧版本 ≠ runtime pointer
            runtime=_stub_runtime(),
        )  # runtime pointer=kb-stub-1
        self.assertEqual(res["status"], "failed")
        self.assertEqual(res["decision"]["error"]["code"], "KB_VERSION_MISMATCH")
        self.assertIsNone(res["final_state"].get("report"))

    def test_kb_version_drift_midchain(self):
        def drifted_kb_state():
            return {
                "pointer": {
                    "kb_version": "kb-stub-9",
                    "release_seq": 9,
                    "manifest_sha256": "z" * 64,
                    "dataset_id": "ds_stub",
                }
            }

        fns = _offline_fns(kb_load_state=drifted_kb_state)
        res = _run({"status": "ready", "plan": _plan_monthly(), "error": None}, "q", fns=fns)
        self.assertEqual(res["status"], "failed")
        self.assertEqual(res["decision"]["error"]["code"], "KB_VERSION_DRIFT")

    def test_oracle_validate_fail_no_success_report(self):
        def fail_validate(stats, retrieve, runtime):
            return cc.StepResult(step="validate", ok=False, payload={}, error={"code": "ORACLE_MISMATCH"})

        fns = _offline_fns(
            logistics_stats=lambda plan, runtime, ctx: cc.StepResult(
                step="sql",
                ok=True,
                payload={
                    "cohort": {
                        "m16_late": {
                            "rated": 35,
                            "bad": 14,
                            "rate_raw": 0.4,
                            "rate_4dp": "0.4000",
                            "exploratory_low_n": False,
                        },
                        "m16_on_time": {
                            "rated": 145,
                            "bad": 16,
                            "rate_raw": 0.1103,
                            "rate_4dp": "0.1103",
                            "exploratory_low_n": False,
                        },
                        "late_unrated": 5,
                        "on_time_unrated": 15,
                        "late_minus_on_time_percentage_points": "28.9655",
                        "exploratory_groups": [],
                        "empty_cohort": False,
                        "late_orders_full": 40,
                        "on_time_orders_full": 160,
                        "sql": "SELECT 1",
                    },
                    "counts": {
                        "counts": {
                            "candidate_reviews_total": 10,
                            "loaded_sanitized_nonempty": 3,
                            "candidate_reviews_indexed": 2,
                        },
                        "coverage_indexed_over_total_raw": "2/10",
                        "full_source_nonempty_count": None,
                    },
                },
            ),
            logistics_candidates=lambda plan, runtime, ctx: cc.StepResult(
                step="retrieve", ok=True, payload={"candidate_keys": [], "n": 0}
            ),
            logistics_retrieve=lambda plan, keys, runtime, ctx: (
                cc.StepResult(
                    step="retrieve",
                    ok=True,
                    payload={"request_sent": False, "returned": 0, "coverage": {}, "citations": []},
                ),
                [],
            ),
            logistics_validate=fail_validate,
        )
        res = _run({"status": "ready", "plan": _plan_logistics(), "error": None}, "q", fns=fns)
        self.assertEqual(res["status"], "failed")
        self.assertEqual(res["decision"]["error"]["code"], "ORACLE_MISMATCH")
        self.assertIsNone(res["final_state"].get("report"))

    def test_report_chain_invalid_chart_taskid(self):
        import commerce_reports as crpt

        real_charts = crpt.build_charts

        def bad_charts(report):
            charts = real_charts(report)
            for c in charts:
                c.task_id = "ct_OTHER_TASK_ID"  # 图表 ID 与报告脱钩 → 机械校验拦截
            return charts

        fns = _offline_fns(build_charts=bad_charts)
        res = _run({"status": "ready", "plan": _plan_monthly(), "error": None}, "q", fns=fns)
        self.assertEqual(res["status"], "failed")
        self.assertEqual(res["decision"]["error"]["code"], "REPORT_CHAIN_INVALID")


class TestCancelBoundary(unittest.TestCase):
    def test_cancel_after_planner_sql_never_runs(self):
        flipped = {"v": False}

        class FlipPlanner(StubPlanner):
            def plan_question(self, q):
                flipped["v"] = True
                return super().plan_question(q)

        res = _run(
            {"status": "ready", "plan": _plan_monthly(), "error": None},
            "q",
            planner=FlipPlanner({"status": "ready", "plan": _plan_monthly()}),
            cancel_check=lambda: flipped["v"],
        )
        self.assertEqual(res["status"], "cancelled")
        self.assertEqual(res["decision"]["cancelled_at_node"], "sql")
        self.assertEqual(res["final_state"].get("report"), None)
        self.assertNotIn("sql_ok", [e["type"] for e in res["events"]])
        self.assertEqual(res["events"][-1]["type"], "task_cancelled")

    def test_cancel_before_planner(self):
        res = _run({"status": "ready", "plan": _plan_monthly(), "error": None}, "q", cancel_check=lambda: True)
        self.assertEqual(res["status"], "cancelled")
        self.assertEqual(res["decision"]["cancelled_at_node"], "planner")


class TestVersionSeam(unittest.TestCase):
    def test_kb_version_unknown_stays_null_with_limitation(self):
        rt = _stub_runtime(kb_state={"not_ready": "KNOWLEDGE_GATE_CLOSED: gate"})
        res = _run({"status": "ready", "plan": _plan_monthly(), "error": None}, "q", runtime=rt, knowledge=None)
        # KB 不可用按既有语义不阻断统计链；kb_version 未知保持 null 且局限明确记录
        self.assertEqual(res["status"], "complete_verified")
        prov = res["final_state"]["kb_provenance"]
        self.assertIsNone(prov["kb_version"])
        self.assertTrue(any("未知" in x for x in res["decision"]["kb_limitations"]))
        self.assertIsNone(res["final_state"]["versions"]["kb_version"])

    def test_versions_flow_into_report(self):
        res = _run({"status": "ready", "plan": _plan_monthly(), "error": None}, "q")
        rep = res["final_state"]["report"]
        self.assertEqual(rep["data_versions"]["kb_version"], KB)
        self.assertEqual(rep["data_versions"]["kb_release_seq"], 3)


if __name__ == "__main__":
    unittest.main()
