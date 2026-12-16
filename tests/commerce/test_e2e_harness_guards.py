# -*- coding: utf-8 -*-
"""M5-07 harness 真实护栏离线测试（副本隔离；零 DB/零 serve；所有权：tests/commerce/test_e2e_harness_guards.py）。

验证对象=真实生产 guard 函数对 Temp 副本的拒绝行为 + 副本恢复 + 共享文件零触碰：
- gate_closed → ClientRefused（RELEASE_STATE_BLOCKED 或 GATE_NOT_OPEN——真实层序）
- pointer_mismatch → SCHEMA_VERSION_MISMATCH
- registry_corrupt → REGISTRY_CORRUPT
- clean → QUERYABLE（guard 全过）
- drift probe：真实 _require_same_snapshots 对副本漂移对 → REPORT_SNAPSHOT_DRIFT
- 共享 D06/D07 真实文件全程字节不变
这些是真实校验函数执行（非 fake runner 返回错误码）。"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for p in (str(REPO), str(REPO / "services"), str(REPO / "evaluation" / "commerce" / "harness")):
    if p not in sys.path:
        sys.path.insert(0, p)

import commerce_fault_harness as fh  # noqa: E402


class TestHarnessGuardsReal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(tempfile.mkdtemp(prefix="m5h_"))
        cls.shared_before = fh.shared_evidence()

    def tearDown(self):
        after = fh.shared_evidence()
        self.assertEqual(after, self.shared_before, "共享 D06/D07 文件字节被触碰！")

    def _fresh_copies(self):
        wd = Path(tempfile.mkdtemp(prefix="m5h_run_", dir=self.root))
        return fh.prepare_copies(wd)

    def test_gate_closed_real_guard(self):
        copies = self._fresh_copies()
        fh.flavor_gate_closed(copies)
        r = fh.offline_guard_checks("gate_closed", copies)
        self.assertTrue(r["ok"], r)
        self.assertIn(r["code"], ("RELEASE_STATE_BLOCKED", "GATE_NOT_OPEN"))

    def test_pointer_mismatch_real_guard(self):
        copies = self._fresh_copies()
        fh.flavor_pointer_mismatch(copies)
        r = fh.offline_guard_checks("pointer_mismatch", copies)
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["code"], "SCHEMA_VERSION_MISMATCH")

    def test_registry_corrupt_real_guard(self):
        copies = self._fresh_copies()
        fh.flavor_registry_corrupt(copies)
        r = fh.offline_guard_checks("registry_corrupt", copies)
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["code"], "REGISTRY_CORRUPT")

    def test_clean_copies_queryable(self):
        copies = self._fresh_copies()
        r = fh.offline_guard_checks("clean", copies)
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["code"], "QUERYABLE")

    def test_restore_restores_exact_bytes(self):
        copies = self._fresh_copies()
        real = {}
        from pathlib import Path as _P
        for f in fh.D06_FILES:
            p = _P(copies["copy_d06"]) / f
            real[p.name] = p.read_bytes()
        fh.flavor_gate_closed(copies)
        fh.flavor_registry_corrupt(copies)
        fh.restore_copies(copies)
        for f in fh.D06_FILES:
            p = _P(copies["copy_d06"]) / f
            self.assertEqual(p.read_bytes(), real[p.name], f"{f} 恢复后与真实字节不一致")

    def test_drift_probe_real_comparator(self):
        r = fh._require_same_drift_probe()
        self.assertTrue(r["fired"], r)
        self.assertEqual(r["code"], "REPORT_SNAPSHOT_DRIFT")

    def test_pinned_questions_match_frozen_sources(self):
        res = json.loads((REPO / "evaluation/commerce/grader_v2/"
                           "harness_resolution.json").read_text(encoding="utf-8"))
        pin = res["frozen_questions"]["pin"]
        cases = json.loads((REPO / "evaluation/commerce/cases/acceptance/cases.json")
                            .read_text(encoding="utf-8"))["cases"]
        by_id = {c["id"]: c for c in cases}
        self.assertEqual(pin["ACC-F-01"]["question"], by_id["ACC-V-M-01"]["question"])
        self.assertEqual(pin["ACC-F-03"]["question"], by_id["ACC-V-M-02"]["question"])
        self.assertEqual(pin["ACC-F-05"]["question"], by_id["ACC-V-L-12"]["question"])
        self.assertEqual(pin["ACC-F-08"]["question"], by_id["ACC-V-M-05"]["question"])
        self.assertEqual(pin["ACC-F-06"]["question"], "2016年9月的订单差评率是多少？")


import json  # noqa: E402

if __name__ == "__main__":
    unittest.main()
