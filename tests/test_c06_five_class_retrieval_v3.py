"""Offline unit tests for C06 5-class retrieval reranking, citations, and 0.24 no-answer gate."""

from __future__ import annotations

import unittest

from services.commerce_knowledge_retrieval_v3 import (
    DEFAULT_MIN_SIMILARITY,
    rerank_and_gate,
)


def _chunk(doc_name: str, entry_id: str, ktype: str, kb_class: str, sim: float) -> dict:
    return {
        "document_keyword": doc_name,
        "similarity": sim,
        "content": (
            f"[commerce_kb] entry_id={entry_id} | ktype={ktype} | kb_class={kb_class} "
            f"| kb_version=commerce-kb-514-v2 | body sample"
        ),
    }


class TestC06FiveClassRetrievalV3(unittest.TestCase):
    def test_blocks_024_similarity_no_answer_control(self) -> None:
        raw = [
            _chunk(
                "commerce-kb-514-v2__method_ds10_case1__monthly_ops.txt",
                "method:ds10:case1",
                "method",
                "Analysis_KB",
                0.2431,
            ),
            _chunk(
                "commerce-kb-514-v2__method_ds10_case2__logistics.txt",
                "method:ds10:case2",
                "method",
                "Analysis_KB",
                0.2402,
            ),
        ]
        res = rerank_and_gate("火星基地量子推进器2099年财报净利润", raw, min_similarity=DEFAULT_MIN_SIMILARITY)
        self.assertFalse(res["answered"])
        self.assertEqual(res["refusal_reason"], "NO_EVIDENCE_BELOW_SIMILARITY_THRESHOLD")
        self.assertEqual(res["citations"], [])
        self.assertAlmostEqual(res["max_raw_similarity"], 0.2431, places=4)

    def test_fixes_m01_metric_top1_bias(self) -> None:
        raw = [
            _chunk(
                "commerce-kb-514-v2__metric_expansion_m11_category_sales.txt",
                "metric:expansion:m11",
                "metric",
                "Metrics_KB",
                0.3476,
            ),
            _chunk(
                "commerce-kb-514-v2__metric_core8_m01_delivered_gmv.txt",
                "metric:core8:m01_delivered_gmv",
                "metric",
                "Metrics_KB",
                0.3120,
            ),
        ]
        res = rerank_and_gate("M01 月度商品成交额 delivered 口径", raw)
        self.assertTrue(res["answered"])
        self.assertEqual(res["top_hits"][0]["kb_class"], "Metrics_KB")
        self.assertIn("m01", res["top_hits"][0]["doc_name"])

    def test_fixes_rfm_analysis_top1_bias(self) -> None:
        raw = [
            _chunk(
                "commerce-kb-514-v2__method_kb514_kb_scope_and_limits.txt",
                "method:kb514:kb_scope_and_limits",
                "method",
                "Analysis_KB",
                0.3578,
            ),
            _chunk(
                "commerce-kb-514-v2__method_m6b1_rfm_segment.txt",
                "method:m6b1:rfm_segment",
                "method",
                "Analysis_KB",
                0.3256,
            ),
        ]
        res = rerank_and_gate("RFM 客户分层分析工具方法", raw)
        self.assertTrue(res["answered"])
        self.assertIn("rfm_segment", res["top_hits"][0]["doc_name"])

    def test_fixes_business_and_reports_class_top1_bias(self) -> None:
        raw_biz = [
            _chunk(
                "commerce-kb-514-v2__method_ds04_event_scope.txt",
                "method:ds04:event_scope",
                "method",
                "Analysis_KB",
                0.4000,
            ),
            _chunk(
                "commerce-kb-514-v2__business_law_br_decreto_art4.txt",
                "business:law:br:decreto_art4",
                "business",
                "Business_KB",
                0.3300,
            ),
        ]
        res_biz = rerank_and_gate("Olist 巴西电商业务背景与法规", raw_biz)
        self.assertTrue(res_biz["answered"])
        self.assertEqual(res_biz["top_hits"][0]["kb_class"], "Business_KB")

        raw_rep = [
            _chunk(
                "commerce-kb-514-v2__method_ds04_event_scope.txt",
                "method:ds04:event_scope",
                "method",
                "Analysis_KB",
                0.3628,
            ),
            _chunk(
                "commerce-kb-514-v2__report_monthly_ops_template.txt",
                "report:monthly_ops",
                "report",
                "Reports_KB",
                0.3100,
            ),
        ]
        res_rep = rerank_and_gate("月度经营报告模板规范", raw_rep)
        self.assertTrue(res_rep["answered"])
        self.assertEqual(res_rep["top_hits"][0]["kb_class"], "Reports_KB")

    def test_schema_exact_table_match_and_citations(self) -> None:
        raw = [
            _chunk(
                "commerce-kb-514-v2__schema_dwd514_dwd_fact_payment.txt",
                "schema:dwd514:dwd_fact_payment",
                "schema",
                "Schema_KB",
                0.3400,
            ),
            _chunk(
                "commerce-kb-514-v2__schema_dwd514_dwd_fact_order.txt",
                "schema:dwd514:dwd_fact_order",
                "schema",
                "Schema_KB",
                0.3200,
            ),
        ]
        res = rerank_and_gate("dwd_fact_order 表结构 主键 字段", raw)
        self.assertTrue(res["answered"])
        self.assertEqual(res["citations"][0]["entry_id"], "schema:dwd514:dwd_fact_order")
        self.assertEqual(res["citations"][0]["kb_class"], "Schema_KB")
        self.assertEqual(res["citations"][0]["kb_version"], "commerce-kb-514-v2")


if __name__ == "__main__":
    unittest.main()
