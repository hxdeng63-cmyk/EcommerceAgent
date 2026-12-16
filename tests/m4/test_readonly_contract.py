# -*- coding: utf-8 -*-
"""M4-02 离线回归：契约加载/绑定（无 DB）。运行：.venv python -m unittest tests.m4.test_readonly_contract"""
import hashlib
import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services"))

from doris_client import ClientRefused  # noqa: E402
from m4_doris_client import (M4_CONTRACT, BASE_CONTRACT, M4_VIEWS,  # noqa: E402
                             _sha_file)


class TestM4Contract(unittest.TestCase):
    def test_01_contract_loads_and_versions(self):
        c = json.loads(M4_CONTRACT.read_text(encoding="utf-8"))
        self.assertEqual(c["contract_version"], "m4-metrics-contract-v1")
        self.assertTrue(c["metrics"], "契约 metrics 非空")

    def test_02_base_hash_binding_unchanged(self):
        c = json.loads(M4_CONTRACT.read_text(encoding="utf-8"))
        actual_base = _sha_file(BASE_CONTRACT)
        self.assertEqual(c["base_contract"]["sha256"], actual_base,
                         "契约引用的 base sha 与磁盘 base 不符")
        # base 文件本身仍是 D6/D7 绑定的 hash（保护基线）
        self.assertEqual(actual_base,
                          "e869e9d567ffe377fe5761fb99e9d7f60fbbf0d2a977713741585caec32b96a4")

    def test_03_m16_contract_fields(self):
        c = json.loads(M4_CONTRACT.read_text(encoding="utf-8"))
        m16 = next(m for m in c["metrics"] if m["metric_id"] == "m16_order_bad_review_rate")
        self.assertEqual(m16["spec_code"], "M16")
        for f in ("eligible_orders", "rated_orders", "unrated_orders", "bad_1_2_orders"):
            self.assertIn(f, m16["display_fields_required"])
        self.assertIn("rated<30", m16["cohort_rules"]["low_n_rule"])
        self.assertIn("exploratory", m16["cohort_rules"]["low_n_rule"])
        self.assertIn("EXISTS", m16["cohort_rules"]["multi_category"])
        self.assertIn("非因果", m16["cohort_rules"]["causality"])
        forbidden_text = "\n".join(m16["forbidden"])
        self.assertIn("MAX(score)", forbidden_text)
        self.assertIn("M15 平均分", forbidden_text)
        self.assertIn("全评价行差评率", forbidden_text)
        self.assertIn("半开区间", m16["cohort_rules"]["window"])

    def test_04_m13_m15_inherited_not_rewritten(self):
        c = json.loads(M4_CONTRACT.read_text(encoding="utf-8"))
        by = {m["metric_id"]: m for m in c["metrics"]}
        self.assertEqual(by["m13_delivery_late_rate_naturaldays"]["spec_code"], "M13")
        self.assertIn("继承", by["m13_delivery_late_rate_naturaldays"]["inheritance"])
        self.assertIn("不是差评率", by["m15_avg_representative_review_score"]["name_zh"])

    def test_05_index_version_separate(self):
        c = json.loads(M4_CONTRACT.read_text(encoding="utf-8"))
        ev = next(m for m in c["metrics"] if m["metric_id"] == "m4_review_evidence_readiness")
        self.assertIn("NOT READY", ev["definition"])
        self.assertIn("不假装纳入 D6", ev["index_version_policy"])

    def test_06_whitelist_minimal_no_base(self):
        c = json.loads(M4_CONTRACT.read_text(encoding="utf-8"))
        wl = c["schema_whitelist"]["views"]
        self.assertEqual(sorted(wl), sorted(M4_VIEWS))
        self.assertTrue(all(v.startswith("m4_") for v in wl), "白名单必须全为 m4 前缀自有对象")
        self.assertNotIn("dwd_fact_order", wl)

    def test_07_b01_nb_wording_fixes(self):
        c = json.loads(M4_CONTRACT.read_text(encoding="utf-8"))
        d = c["schema_whitelist"]["denied_for_app"]
        self.assertIsInstance(d, dict, "denied_for_app 须分层表述（NB-01/03）")
        self.assertIn("DELETE", d["engine_layer_exception"])
        self.assertIn("未拦截", d["engine_layer_exception"])
        self.assertIn("sql_guard", d["application_layer"])
        ap = c["account_policy"]
        self.assertIn("mysql.user", ap["default_metadata_face"])
        self.assertIn("全空", ap["default_metadata_face"])
        ke = c["source_of_truth"]["known_exception"]
        self.assertIn("MAX(review_score)", ke)
        self.assertIn("不得表述为", ke)


if __name__ == "__main__":
    unittest.main()
