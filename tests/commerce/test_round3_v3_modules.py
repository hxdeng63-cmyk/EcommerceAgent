# -*- coding: utf-8 -*-
"""commerce_planner_policy_v3 / production_v3 / harness_v3 单测（所有权：tests/commerce/test_round3_v3_modules.py，新文件）。

覆盖：policy v3 注册自检（表==实际映射；哨兵规则文本 failclosed；漂移注入恢复）；
production_v3 最小组合（planner 透传 + cohort_fns_v2 函数对象同一性）；harness_v3
finalize_shared_evidence 单一填充路径（fault 记录填充、F-08 probe 键不覆盖、None 保留）；
health probe derive_checks 用候选真实 health_pre/post 证据离线回放（真布尔重现，零新采样）。
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for p in (str(REPO), str(REPO / "services"), str(REPO / "evaluation/commerce/harness_v3"),
           str(REPO / "evaluation/commerce/harness_v2")):
    if p not in sys.path:
        sys.path.insert(0, p)

import commerce_contracts as cc  # noqa: E402
from commerce_contracts import CommerceRefused  # noqa: E402
import commerce_planner_policy_v3 as pol3  # noqa: E402
import commerce_production_v3 as prod3  # noqa: E402
import commerce_report_surface_v2 as s2  # noqa: E402
import commerce_fault_harness_v3 as fh3  # noqa: E402


class TestPolicyV3(unittest.TestCase):
    def test_registry_consistency_and_sentinel_rules(self):
        meta = pol3.policy_metadata()
        self.assertTrue(meta["prompt_registry_check"]["ok"])
        self.assertTrue(meta["sentinel_shape_check"]["ok"])
        self.assertEqual(meta["sentinel_shape_check"]["markers_checked"], 5)

    def test_registry_drift_fails_closed_and_recovers(self):
        orig = dict(cc.ALIAS_TO_METRIC_ID)
        try:
            cc.ALIAS_TO_METRIC_ID["category_share"] = "m01_monthly_goods_revenue_delivered_brl"
            with self.assertRaises(CommerceRefused) as ctx:
                pol3.policy_metadata()
            self.assertEqual(ctx.exception.code, "PROMPT_REGISTRY_MISMATCH")
        finally:
            cc.ALIAS_TO_METRIC_ID.clear()
            cc.ALIAS_TO_METRIC_ID.update(orig)
        self.assertTrue(pol3.policy_metadata()["prompt_registry_check"]["ok"])

    def test_build_v3_planner_offline(self):
        planner = pol3.build_v3_planner()
        from agent.commerce.planner import CommercePlanner
        self.assertIsInstance(planner, CommercePlanner)
        self.assertEqual(planner.prompt_path, pol3.PROMPT_V3_PATH)
        self.assertEqual(planner.prompt_template.count("{capability_context}"), 1)
        # v2 prompt 与 v2/v3 policy 文件互不串用
        v2p = REPO / "prompt/commerce/planner_system_v2.md"
        self.assertNotEqual(planner.prompt_path.read_bytes(), v2p.read_bytes())

    def test_sentinel_rules_missing_fails_closed(self):
        with self.assertRaises(CommerceRefused):
            pol3.verify_sentinel_shape_rules("空白文本无规则")


class TestProductionV3(unittest.TestCase):
    def test_minimal_composition(self):
        from commerce_worker import CommerceWorker
        seen = {}

        def fake_default_runner(question_raw, task_id, **kw):
            seen.update(kw)
            return {"status": "succeeded"}

        orig = CommerceWorker._default_runner
        CommerceWorker._default_runner = staticmethod(fake_default_runner)
        try:
            planner = object()
            prod3.production_runner_v3("q", "ct_" + "1" * 16, planner=planner)
            self.assertIs(seen.get("planner"), planner)
            merged = seen.get("fns") or {}
            self.assertEqual(sorted(merged.keys()), sorted(s2.cohort_fns_v2().keys()))
            # 函数对象同一性：v3 复用 v2 投影，零复制
            for k, fn in s2.cohort_fns_v2().items():
                self.assertIs(merged[k], fn, k)
        finally:
            CommerceWorker._default_runner = orig

    def test_source_fingerprint_shape(self):
        fp = prod3.source_fingerprint()
        self.assertEqual(fp["variant"], "commerce_api_cohort_v3")
        self.assertEqual(fp["default_port"], 8772)
        self.assertEqual(len(fp["sha256"]), 64)
        self.assertEqual(len(fp["reused_surface_v2_sha256"]), 64)


class TestHarnessV3Finalize(unittest.TestCase):
    def test_finalize_fills_fault_records_and_preserves_f08_probe_keys(self):
        run = {"shared_evidence_before": {"a": "1" * 64},
                "shared_evidence_after": {"a": "1" * 64},
                "harness": {
                    "ACC-F-01": {"observation": {"injection_isolation":
                                                      {"shared_unchanged": None}}},
                    "ACC-F-08": {"checks": {"shared_stack_untouched": True,
                                              "shared_pointer_unchanged": True}}},
                "cases": {}}
        out = fh3.finalize_shared_evidence(run)
        self.assertTrue(out["shared_unchanged"])
        self.assertTrue(out["harness"]["ACC-F-01"]["observation"]["injection_isolation"]
                         ["shared_unchanged"])
        # F-08 probe 推导键不被覆盖/不手填
        self.assertTrue(out["harness"]["ACC-F-08"]["checks"]["shared_stack_untouched"])

    def test_finalize_keeps_unknown_none(self):
        run = {"shared_evidence_before": {}, "shared_evidence_after": {},
                "harness": {"ACC-F-08": {"checks": {"shared_stack_untouched": None}}}}
        out = fh3.finalize_shared_evidence(run)
        self.assertFalse(out["shared_unchanged"])
        self.assertIsNone(out["harness"]["ACC-F-08"]["checks"]["shared_stack_untouched"])

    def test_reexports_are_v2_originals(self):
        import commerce_fault_harness_v2 as fh2
        self.assertIs(fh3.run_fault_case_v2, fh2.run_fault_case_v2)
        self.assertIs(fh3.run_f07_case_v2, fh2.run_f07_case_v2)
        self.assertIs(fh3.prepare_copies, fh2.prepare_copies)
        self.assertEqual(fh3.HARNESS_QUESTIONS, fh2.HARNESS_QUESTIONS)


class TestHealthProbeDeriveReplay(unittest.TestCase):
    """用候选 CLOSED2 的真实 health_pre/post 证据离线回放 derive_checks（零新采样）。"""

    def test_replay_candidate_evidence(self):
        ev = (Path(REPO) / "Temp/m5_harness_v3_health_candidate/evidence/"
               "h3c1_20261206T012958Z/health")
        pre = json_load(ev / "health_pre.json")
        post = json_load(ev / "health_post.json")
        derived = hp_derive(pre, post)
        self.assertTrue(derived["checks"]["shared_pointer_unchanged"])
        self.assertTrue(derived["checks"]["shared_stack_untouched"])
        self.assertTrue(derived["checks"]["doris_identity_consistent"])
        self.assertTrue(derived["checks"]["ragflow_identity_consistent"])
        self.assertIn("sampling_limits", derived["detail"])


def json_load(p: Path) -> dict:
    import json
    return json.loads(p.read_text(encoding="utf-8"))


def hp_derive(pre: dict, post: dict) -> dict:
    import health_probe_v3 as hp3
    return hp3.derive_checks(pre, post)


if __name__ == "__main__":
    unittest.main()
