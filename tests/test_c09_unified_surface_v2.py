"""Offline unit tests for C09 non-destructive V2 surface wrapper."""

from __future__ import annotations

import copy
import unittest

from services.commerce_unified_surface_v2 import (
    format_metric_summary_v2,
    project_metrics_status_v2,
)


class TestC09UnifiedSurfaceV2(unittest.TestCase):
    def _base_v1_metrics(self) -> dict:
        return {
            "registered_n": 20,
            "backends_signed": True,
            "kb514_bundle_ready": True,
            "default_activated": False,
            "default_chat20_implemented": False,
            "local_default_metric_coverage": "8/20",
        }

    def test_upgrades_coverage_only_when_default_bundle_is_root_active(self) -> None:
        base = self._base_v1_metrics()
        base_snap = copy.deepcopy(base)
        active_bundle = {
            "default_active_for_new_conversations": True,
            "default_tuple_ok": True,
            "readonly_ready": True,
            "default_activation_root_approved": True,
            "local_default_metric_coverage": "20/20 (final, verified)",
        }
        proj = project_metrics_status_v2(base, active_bundle)
        self.assertEqual(proj["local_default_metric_coverage"], "20/20")
        self.assertTrue(proj["default_activated"])
        self.assertTrue(proj["default_chat20_implemented"])
        self.assertEqual(proj["legacy_top_level_coverage"], "8/20")
        self.assertEqual(base, base_snap)  # non-destructive

    def test_preserves_8_20_when_candidate_only_or_unavailable(self) -> None:
        base = self._base_v1_metrics()
        candidate_only = {
            "default_active_for_new_conversations": True,
            "default_tuple_ok": True,
            "readonly_ready": True,
            "default_activation_root_approved": False,
            "local_default_metric_coverage": "20/20",
        }
        proj = project_metrics_status_v2(base, candidate_only)
        self.assertEqual(proj["local_default_metric_coverage"], "8/20")
        self.assertFalse(proj["default_activated"])

        unavail = {"error_code": "DEFAULT_POLICY_UNAVAILABLE"}
        proj2 = project_metrics_status_v2(base, unavail)
        self.assertEqual(proj2["local_default_metric_coverage"], "8/20")
        self.assertFalse(proj2["default_activated"])

    def test_m18_summary_formats_brl_and_payment_type_without_mutating_surface(self) -> None:
        surface = {"metric_code": "M18", "metric_id": "payment_type_share", "unit": "ratio"}
        surface_snap = copy.deepcopy(surface)
        raw = "2018-06 按品类汇总：credit_card 占比 0.7850 ratio，分子金额 78500.00 ratio，分母金额 100000.00 ratio。"
        res = format_metric_summary_v2(surface, raw)
        self.assertTrue(res["rewritten"])
        self.assertEqual(res["fact_guard_unit"], "ratio")
        self.assertEqual(res["display_dimension_label"], "支付方式")
        self.assertEqual(res["display_amount_unit"], "BRL")
        self.assertIn("按支付方式汇总", res["display_summary"])
        self.assertIn("分子金额 78500.00 BRL", res["display_summary"])
        self.assertIn("分母金额 100000.00 BRL", res["display_summary"])
        self.assertIn("占比 0.7850 ratio", res["display_summary"])
        self.assertEqual(surface, surface_snap)

    def test_non_m18_summary_is_pass_through(self) -> None:
        surface = {"metric_code": "M01", "metric_id": "delivered_gmv", "unit": "BRL"}
        raw = "2018-06 成交额 100000.00 BRL。"
        res = format_metric_summary_v2(surface, raw)
        self.assertFalse(res["rewritten"])
        self.assertEqual(res["display_summary"], raw)


if __name__ == "__main__":
    unittest.main()
