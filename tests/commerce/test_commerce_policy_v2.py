# -*- coding: utf-8 -*-
"""commerce_planner_policy_v2 单测（所有权：tests/commerce/test_commerce_policy_v2.py，新文件）。

覆盖：内嵌 per-intent 表==实际注册映射（集合级）、表解析正/反例（缺失标记/坏行/重复 intent/
必须省略带别名）、failclosed 注册漂移注入、logistics 核心统计集 canonical、build_v2_planner
离线构造（真实 CommercePlanner+prompt v2；零 LLM 调用）、capability 占位符恰一。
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
from commerce_contracts import CommerceRefused  # noqa: E402
import commerce_planner_policy_v2 as pol  # noqa: E402


class TestPolicyV2RegistryConsistency(unittest.TestCase):
    def test_embedded_table_matches_actual_registry(self):
        meta = pol.policy_metadata()  # 不一致会 raise
        reg = meta["prompt_registry_check"]
        self.assertTrue(reg["ok"])
        self.assertEqual(set(reg["embedded_table"]), set(reg["actual_table"]))
        for intent, aliases in reg["actual_table"].items():
            self.assertEqual(set(reg["embedded_table"][intent]), set(aliases), intent)
        # 已知语义锚（来自实际注册映射，非 eval case）：diagnostic 必须省略；category_top 只有 category_share
        self.assertEqual(reg["actual_table"]["category_diagnostic_allstatus"], [])
        self.assertEqual(reg["actual_table"]["category_top"], ["category_share"])

    def test_per_intent_aliases_derived_from_live_registry(self):
        table = pol.per_intent_monthly_aliases()
        self.assertEqual(sorted(table), sorted(ma_keys := __import__("monthly_analysis").METRIC_BY_INTENT.keys()))
        for intent, ids in __import__("monthly_analysis").METRIC_BY_INTENT.items():
            want = sorted(a for a, mid in cc.ALIAS_TO_METRIC_ID.items() if mid in set(ids))
            self.assertEqual(sorted(table[intent]), want, intent)


class TestPolicyV2TableParser(unittest.TestCase):
    def _text_with_block(self, block: str) -> str:
        return (f"head\n{pol.TABLE_BEGIN}\n{block}\n{pol.TABLE_END}\ntail")

    def test_parse_ok(self):
        text = self._text_with_block(
            "- intent=category_top: 允许= category_share\n"
            "- intent=category_diagnostic_allstatus: 必须省略 metrics_monthly")
        table = pol.parse_prompt_metric_table(text)
        self.assertEqual(table, {"category_top": ["category_share"],
                                  "category_diagnostic_allstatus": []})

    def test_missing_marker_fails_closed(self):
        with self.assertRaises(CommerceRefused):
            pol.parse_prompt_metric_table("no markers here")

    def test_malformed_line_fails_closed(self):
        with self.assertRaises(CommerceRefused):
            pol.parse_prompt_metric_table(self._text_with_block("- intent=x: 禁止= a"))

    def test_duplicate_intent_fails_closed(self):
        with self.assertRaises(CommerceRefused):
            pol.parse_prompt_metric_table(self._text_with_block(
                "- intent=a: 允许= x\n- intent=a: 允许= y"))

    def test_omit_with_alias_fails_closed(self):
        with self.assertRaises(CommerceRefused):
            pol.parse_prompt_metric_table(self._text_with_block(
                "- intent=a: 必须省略 metrics_monthly: x"))


class TestPolicyV2FailClosed(unittest.TestCase):
    def test_registry_drift_fails_closed_and_recovers(self):
        orig = dict(cc.ALIAS_TO_METRIC_ID)
        try:
            cc.ALIAS_TO_METRIC_ID["category_share"] = "m01_monthly_goods_revenue_delivered_brl"
            with self.assertRaises(CommerceRefused) as ctx:
                pol.policy_metadata()
            self.assertEqual(ctx.exception.code, "PROMPT_REGISTRY_MISMATCH")
        finally:
            cc.ALIAS_TO_METRIC_ID.clear()
            cc.ALIAS_TO_METRIC_ID.update(orig)
        self.assertTrue(pol.policy_metadata()["prompt_registry_check"]["ok"])

    def test_core_metrics_canonical_in_whitelist(self):
        chk = pol.verify_logistics_core_metrics()
        self.assertEqual(set(chk["core_metrics"]), set(pol.LOGISTICS_CORE_METRICS))
        self.assertTrue(set(pol.LOGISTICS_CORE_METRICS) <= set(cc.METRICS_LOGISTICS))


class TestPolicyV2PlannerConstruction(unittest.TestCase):
    def test_build_v2_planner_offline(self):
        planner = pol.build_v2_planner()
        from agent.commerce.planner import CommercePlanner
        self.assertIsInstance(planner, CommercePlanner)
        self.assertEqual(planner.prompt_path, pol.PROMPT_V2_PATH)
        self.assertEqual(planner.prompt_template.count("{capability_context}"), 1)
        self.assertEqual(planner.policy_v2["policy_id"], pol.POLICY_ID)
        # 旧 prompt 未被动过（bytes 与冻结期一致由 freeze 核；此处核两文件不同路径不同字节）
        old_prompt = REPO / "prompt/commerce/planner_system.md"
        self.assertNotEqual(planner.prompt_path.read_bytes(), old_prompt.read_bytes())

    def test_source_fingerprint_shape(self):
        fp = pol.source_fingerprint()
        self.assertEqual(fp["policy_id"], pol.POLICY_ID)
        self.assertEqual(len(fp["sha256"]), 64)
        self.assertEqual(len(fp["prompt_v2_sha256"]), 64)


if __name__ == "__main__":
    unittest.main()
