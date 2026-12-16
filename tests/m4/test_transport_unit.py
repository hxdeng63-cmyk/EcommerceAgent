# -*- coding: utf-8 -*-
"""M4-04 传输适配器离线单元测试（无网络；策略/脱敏/语义分类）。"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services"))

import m4_ragflow_transport as m4rt  # noqa: E402


class TestPolicyDefaults(unittest.TestCase):
    def test_defaults_within_cap(self):
        p = m4rt.TransportPolicy()
        self.assertLessEqual(p.connect_timeout_s, 30)
        self.assertLessEqual(p.read_timeout_s, 30)
        self.assertGreaterEqual(p.get_max_attempts, 1)

    def test_unknown_outcome_is_transport_error(self):
        self.assertTrue(issubclass(m4rt.TransportUnknownOutcome, m4rt.TransportError))

    def test_mask_url_query_stripped(self):
        out = m4rt.mask_transport_detail("boom at http://host/api?token=abc")
        self.assertNotIn("token=abc", out)
        self.assertIn("http://host/api", out)


if __name__ == "__main__":
    unittest.main()
