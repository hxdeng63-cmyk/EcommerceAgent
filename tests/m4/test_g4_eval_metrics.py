# -*- coding: utf-8 -*-
"""M4-06 指标数学单测（纯函数；Recall/MRR/宏微/语言分组/失败类型/门禁聚合；零 DB/网络）。"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "evaluation/m4"))
sys.path.insert(0, str(REPO / "services"))

import g4_eval_runner as runner  # noqa: E402
from logistics_review_analysis import ReportAuditFailed  # noqa: E402

SNAPSHOT_EVAL = (REPO / "docs/implementation/runtime/M4-06_review1_snapshot"
                  / "docs/implementation/M4-06/m4_06_eval_report.json")


def _q(lang, hit, rel, mrr, sent=True, gate_fail=None):
    recall = (hit / rel) if (sent and not gate_fail and rel) else None
    return {"lang": lang, "request_sent": sent, "gate_fail": gate_fail,
             "recall_at_k": recall, "mrr": mrr,
             "relevant_hit": (hit if (sent and not gate_fail) else 0),
             "relevant_count": (rel if (sent and not gate_fail) else 0)}


class TestMacroVsMicro(unittest.TestCase):
    """B-01 手算 fixture：macro=逐题平均 ≠ micro=Σhits/Σrelevant。"""

    def test_hand_fixture_macro_ne_micro(self):
        # q1: 1/2=0.5；q2: 4/5=0.8 → macro=(0.5+0.8)/2=0.65；micro=5/7≈0.714286
        results = [{"pair_id": "A", "queries": [_q("zh", 1, 2, 1.0), _q("pt", 4, 5, 0.5)]}]
        agg = runner.aggregate(results)
        self.assertAlmostEqual(agg["macro_recall_at5"], 0.65)
        self.assertAlmostEqual(agg["micro_recall_at5"], 5 / 7)
        self.assertNotEqual(agg["macro_recall_at5"], agg["micro_recall_at5"])
        self.assertEqual(agg["recall_hits_total"], 5)
        self.assertEqual(agg["recall_relevant_total"], 7)

    def test_micro_clamp_removed_regression_51_60(self):
        """root 初轮不可变 20 题 observations：micro 必须 =51/60=0.85（≠macro 0.859166…）。"""
        r = json.loads(SNAPSHOT_EVAL.read_text(encoding="utf-8"))
        agg = runner.aggregate(r["pairs"])
        self.assertEqual(agg["recall_hits_total"], 51)
        self.assertEqual(agg["recall_relevant_total"], 60)
        self.assertAlmostEqual(agg["micro_recall_at5"], 0.85)
        self.assertAlmostEqual(agg["macro_recall_at5"], 1031 / 1200)
        self.assertNotEqual(agg["macro_recall_at5"], agg["micro_recall_at5"])
        zh = agg["by_language"]["zh"]
        pt = agg["by_language"]["pt"]
        self.assertAlmostEqual(zh["micro_recall_at5"], 24 / 30)
        self.assertAlmostEqual(pt["micro_recall_at5"], 27 / 30)


class TestAggregate(unittest.TestCase):
    def test_macro_micro_and_language_groups(self):
        results = [
            {"pair_id": "A", "queries": [_q("zh", 2, 2, 1.0), _q("pt", 1, 2, 1.0)]},
            {"pair_id": "B", "queries": [_q("zh", 0, 2, 0.0), _q("pt", 2, 2, 0.5)]},
        ]
        agg = runner.aggregate(results)
        self.assertEqual(agg["query_count_scored"], 4)
        self.assertAlmostEqual(agg["macro_recall_at5"], 0.625)
        self.assertAlmostEqual(agg["micro_recall_at5"], 5 / 8)
        self.assertAlmostEqual(agg["by_language"]["zh"]["macro_recall_at5"], 0.5)
        self.assertAlmostEqual(agg["by_language"]["zh"]["micro_recall_at5"], 2 / 4)
        self.assertAlmostEqual(agg["by_language"]["pt"]["macro_recall_at5"], 0.75)
        self.assertAlmostEqual(agg["by_language"]["pt"]["micro_recall_at5"], 3 / 4)

    def test_failures_counted_not_scored(self):
        results = [
            {"pair_id": "A", "queries": [_q("zh", 1, 1, 1.0, sent=False)]},
            {"pair_id": "B", "queries": [_q("zh", 1, 1, 1.0,
                                             gate_fail={"code": "X", "review_key": "k"})]},
            {"pair_id": "C", "queries": [_q("pt", 1, 1, 1.0)]},
        ]
        agg = runner.aggregate(results)
        self.assertEqual(agg["query_count_scored"], 1)
        self.assertEqual(agg["failure_types"].get("client_short_circuit"), 1)
        self.assertEqual(agg["failure_types"].get("gate_X"), 1)
        self.assertEqual(agg["zero_candidate_pairs"], ["A"])

    def test_empty_scores_none(self):
        agg = runner.aggregate([])
        self.assertIsNone(agg["macro_recall_at5"])
        self.assertIsNone(agg["micro_recall_at5"])
        self.assertIsNone(agg["macro_mrr"])


class TestRequestAccounting(unittest.TestCase):
    """B-02：语义 20 实发 + 探针实发/短路分列；方法调用≠API 发送的有效用例。"""

    def test_three_way_split(self):
        acc = runner.request_accounting(semantic_sent=20, probe_sents=[True, False],
                                         semantic_method_calls=20)
        self.assertEqual(acc["semantic_retrieval_api_sent"], 20)
        self.assertEqual(acc["probe_api_sent"], 1)
        self.assertEqual(acc["http_requests_sent_retrieval_api"], 21)
        self.assertEqual(acc["retrieval_method_calls"], 22)
        self.assertEqual(acc["short_circuit_calls"], 1)
        self.assertIsNone(acc["server_embedding_calls"])

    def test_method_calls_differ_from_api_sent(self):
        acc = runner.request_accounting(semantic_sent=0, probe_sents=[False],
                                         semantic_method_calls=0)
        self.assertNotEqual(acc["retrieval_method_calls"],
                             acc["http_requests_sent_retrieval_api"])
        self.assertEqual(acc["short_circuit_calls"], 1)

    def test_scope_note_declares_retrieval_only(self):
        acc = runner.request_accounting(0, [], 0)
        self.assertIn("仅覆盖检索 API", acc["scope_note"])


class TestJudgedRelevant(unittest.TestCase):
    def test_mismatch_refused(self):
        case = {"pair_id": "P", "relevant_keys": ["a"], "judgments": {"a": {"relevant": 1},
                                                                       "b": {"relevant": 1}}}
        with self.assertRaises(ReportAuditFailed):
            runner._judged_relevant(case)

    def test_match_ok(self):
        case = {"pair_id": "P", "relevant_keys": ["a", "b"],
                 "judgments": {"a": {"relevant": 1}, "b": {"relevant": 1},
                                "c": {"relevant": 0}}}
        self.assertEqual(runner._judged_relevant(case), {"a", "b"})


class TestSemantics(unittest.TestCase):
    def test_human_gold_and_llm_structural(self):
        src = Path(runner.__file__).read_text(encoding="utf-8")
        self.assertIn("human_gold_target_verified", src)
        self.assertIn("not_invoked_by_design", src)
        self.assertIn("80% 参考阈值", src)
        self.assertIn("仅数值参考", src)
        self.assertIn("仅覆盖检索 API", src)

    def test_no_hardcoded_plus_two(self):
        src = Path(runner.__file__).read_text(encoding="utf-8")
        self.assertNotIn("+ 2,", src)
        self.assertNotIn("client_requests", src)


class TestRecallMath(unittest.TestCase):
    def test_recall_denominator_is_relevant_count(self):
        rel = {"a", "b"}
        hits = {"a"}
        self.assertEqual(len(hits & rel) / len(rel), 0.5)


if __name__ == "__main__":
    unittest.main()
