# -*- coding: utf-8 -*-
"""M5-03 planner schemas 离线单测：draft 严格模型/未知字段拒绝/params 清洗/安全摘要。"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

from pydantic import ValidationError

REPO = Path(__file__).resolve().parents[2]
for p in (str(REPO), str(REPO / "services")):
    if p not in sys.path:
        sys.path.insert(0, p)

from agent.commerce.schemas import PlanDraft  # noqa: E402


def _draft(**kw):
    base = {"status": "ready", "chain": "logistics_bad_review",
             "intent": "logistics_late_vs_on_time_bad_review",
             "months": ["2018-07"], "states": ["SP"],
             "compare": {"group_a": {"logistics": "late"},
                          "group_b": {"logistics": "on_time"}},
             "needs_reviews": True}
    base.update(kw)
    return base


class TestPlanDraft(unittest.TestCase):
    def test_valid_draft_parses(self):
        d = PlanDraft(**_draft())
        self.assertEqual(d.status, "ready")
        self.assertTrue(d.needs_reviews)
        p = d.params_clean()
        self.assertEqual(p["months"], ["2018-07"])
        self.assertEqual(p["states"], ["SP"])
        self.assertTrue(p["needs_reviews"])
        self.assertNotIn("window", p)

    def test_extra_field_rejected(self):
        with self.assertRaises(ValidationError):
            PlanDraft(**_draft(sql="SELECT 1"))  # 未知字段即 draft 无效

    def test_bad_status_rejected(self):
        with self.assertRaises(ValidationError):
            PlanDraft(**_draft(status="done"))

    def test_bad_clarify_code_rejected(self):
        with self.assertRaises(ValidationError):
            PlanDraft(**{**_draft(status="clarify"),
                          "clarifications": [{"code": "NOT_A_CODE", "message": "m"}]})

    def test_bad_reject_reason_rejected(self):
        with self.assertRaises(ValidationError):
            PlanDraft(**_draft(status="unsupported", rejected_reason="WHY_NOT"))

    def test_month_format_not_enforced_here(self):
        """月份格式合法性由 00 契约闸负责；draft 层不重复窄化（避免两层口径漂移）。"""
        d = PlanDraft(**_draft(months=["DROP TABLE t"]))
        self.assertEqual(d.params_clean()["months"], ["DROP TABLE t"])

    def test_safe_summary_no_secret_shapes(self):
        d = PlanDraft(**_draft(rationale="r"))
        s = json.dumps(d.safe_summary(), ensure_ascii=False)
        self.assertNotIn("sk-", s)
        self.assertNotIn("Bearer", s)


if __name__ == "__main__":
    unittest.main()
