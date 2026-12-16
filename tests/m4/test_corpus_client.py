# -*- coding: utf-8 -*-
"""M4 v2 客户端离线单测：review_key 白名单渲染 + v2 注册表 fail-closed 路径（fixture 目录）。"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services"))

from doris_client import ClientRefused  # noqa: E402
import m4_corpus_client as mcc  # noqa: E402


class TestReviewKeyList(unittest.TestCase):
    def test_valid(self):
        s = mcc.render_review_key_list(["rk_012b61c7593e34f5_000000",
                                         "rk_012b61c7593e34f5_099999"])
        self.assertEqual(s.count("'"), 4)

    def test_bad_shape_refused(self):
        for bad in ("rk_XY_000000", "inj', 1) --", "rk_012b61c7593e34f5_1", ""):
            with self.assertRaises(ClientRefused):
                mcc.render_review_key_list([bad])

    def test_range_refused(self):
        with self.assertRaises(ClientRefused):
            mcc.render_review_key_list([])
        with self.assertRaises(ClientRefused):
            mcc.render_review_key_list(["rk_012b61c7593e34f5_000000"] * (mcc._MAX_KEYS + 1))


class TestRegistryV2(unittest.TestCase):
    def _d6_dv(self) -> str:
        from doris_client import assert_queryable
        return assert_queryable().active_data_version

    def _fixture(self, entries, cfg_sha=None, base_sha=None, version="m4-schema-registry-v2"):
        import hashlib
        d = Path(tempfile.mkdtemp(prefix="m4reg_"))
        cfg_sha = cfg_sha or hashlib.sha256(
            (REPO / "config/metrics/commerce_metrics_m4_v1.json").read_bytes()).hexdigest()
        base_sha = base_sha or hashlib.sha256(
            (REPO / "config/metrics/commerce_metrics_v1.json").read_bytes()).hexdigest()
        sch = {"registry_version": version, "data_version": self._d6_dv(),
               "captured_physical_db": "commerce_dw_cand_gb1bc516f5a49_r01",
               "m4_index_version": "m4-index-not-loaded",
               "entries": entries or [
                   {"view": v, "kind": "view", "columns": [{"name": "review_key",
                                                             "type": "varchar(64)"}],
                    "definition_sha256": "0" * 64}
                   for v in sorted(mcc.M4_VIEWS_V2)]}
        (d / mcc.M4_SCHEMA_REGISTRY_V2).write_text(json.dumps(sch, ensure_ascii=False),
                                                    encoding="utf-8")
        met = {"registry_version": "m4-metrics-registry-v2",
               "m4_metrics_config_sha256": cfg_sha, "base_contract_sha256": base_sha,
               "metrics": [{"metric_id": "m16_order_bad_review_rate"}]}
        (d / mcc.M4_METRICS_REGISTRY_V2).write_text(json.dumps(met, ensure_ascii=False),
                                                     encoding="utf-8")
        return d

    def test_ok(self):
        reg = mcc.load_m4_registries_v2(self._fixture(None))
        self.assertEqual(sorted(e["view"] for e in reg["view_entries"]),
                         sorted(mcc.M4_VIEWS_V2))

    def test_missing_refused(self):
        with self.assertRaises(ClientRefused) as ctx:
            mcc.load_m4_registries_v2(Path(tempfile.mkdtemp(prefix="m4none_")))
        self.assertEqual(ctx.exception.code, "M4_REGISTRY_MISSING")

    def test_viewset_mismatch_refused(self):
        three = [e for e in [
            {"view": v, "kind": "view", "columns": [{"name": "c", "type": "t"}],
             "definition_sha256": "0" * 64}
            for v in ("m4_v_order_scope", "m4_v_category_member", "m4_v_review_evidence")]]
        with self.assertRaises(ClientRefused) as ctx:
            mcc.load_m4_registries_v2(self._fixture(three))
        self.assertEqual(ctx.exception.code, "M4_VIEWSET_MISMATCH")

    def test_contract_drift_refused(self):
        with self.assertRaises(ClientRefused) as ctx:
            mcc.load_m4_registries_v2(self._fixture(None, cfg_sha="0" * 64))
        self.assertEqual(ctx.exception.code, "M4_CONTRACT_MISMATCH")

    def test_base_drift_refused(self):
        with self.assertRaises(ClientRefused) as ctx:
            mcc.load_m4_registries_v2(self._fixture(None, base_sha="0" * 64))
        self.assertEqual(ctx.exception.code, "BASE_CONTRACT_MISMATCH")

    def test_registry_version_refused(self):
        with self.assertRaises(ClientRefused) as ctx:
            mcc.load_m4_registries_v2(self._fixture(None, version="m4-schema-registry-v1"))
        self.assertEqual(ctx.exception.code, "M4_REGISTRY_VERSION_INVALID")

    def test_corrupt_refused(self):
        d = self._fixture(None)
        (d / mcc.M4_SCHEMA_REGISTRY_V2).write_text("{nope", encoding="utf-8")
        with self.assertRaises(ClientRefused) as ctx:
            mcc.load_m4_registries_v2(d)
        self.assertEqual(ctx.exception.code, "M4_REGISTRY_CORRUPT")

    def test_v2_whitelist_superset(self):
        import m4_doris_client as m1
        self.assertTrue(set(m1.M4_VIEWS).issubset(set(mcc.M4_VIEWS_V2)))
        self.assertIn("m4_v_review_evidence_v2", mcc.M4_VIEWS_V2)


if __name__ == "__main__":
    unittest.main()
