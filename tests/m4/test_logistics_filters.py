# -*- coding: utf-8 -*-
"""M4-05 过滤包装离线单测（纯函数 + sql_guard AST 校验；零 DB/网络）。"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services"))

import m4_query_filters as qf  # noqa: E402
from sql_guard import validate_sql  # noqa: E402
from sql_guard import SqlGuardError  # noqa: E402,F401

VIEWS = {"m4_v_order_scope", "m4_v_category_member", "m4_v_review_evidence",
          "m4_v_review_evidence_v2"}


class TestScoreBands(unittest.TestCase):
    def test_mapping(self):
        self.assertEqual(qf.score_values_of(["bad"]), [1, 2])
        self.assertEqual(qf.score_values_of(["mid"]), [3])
        self.assertEqual(qf.score_values_of(["good"]), [4, 5])
        self.assertEqual(qf.score_values_of(["bad", "good"]), [1, 2, 4, 5])

    def test_invalid(self):
        for bad in ([], None, ["terrible"], list(range(4))):
            with self.assertRaises(qf.FilterError):
                qf.score_values_of(bad)


class TestMonthsStates(unittest.TestCase):
    def test_months_single_and_array(self):
        self.assertEqual(qf.parse_months(["2018-03"]), ["2018-03"])
        self.assertEqual(qf.parse_months(["2018-03", "2017-11"]), ["2017-11", "2018-03"])
        self.assertEqual(qf.parse_months(None), [])

    def test_months_strict(self):
        for bad in (["2018-13"], ["201803"], ["2018-3"], "2018-03", [None], [""]):
            with self.assertRaises(qf.FilterError):
                qf.parse_months(bad)

    def test_states_strict(self):
        self.assertEqual(qf.parse_states(["SP", "RJ"]), ["RJ", "SP"])
        with self.assertRaises(qf.FilterError):
            qf.parse_states(["sp"])
        with self.assertRaises(qf.FilterError):
            qf.parse_states("SP")

    def test_window_half_open(self):
        s, e = qf.parse_window("2018-01-01", "2018-02-01")
        self.assertEqual((s, e), ("2018-01-01", "2018-02-01"))
        with self.assertRaises(qf.FilterError):
            qf.parse_window("2018-02-01", "2018-01-01")
        with self.assertRaises(qf.FilterError):
            qf.parse_window("2018/01/01", None)


class TestLogisticsGroups(unittest.TestCase):
    def test_clause_other_is_not_m13(self):
        spec = qf.EvidenceFilterSpec(score_values=[1, 2], logistics_groups=["other"])
        clauses = spec.business_clauses()
        self.assertTrue(any("o.m13_eligible = 0" in c for c in clauses))
        self.assertFalse(any("late_group = 'late'" in c for c in clauses))

    def test_clause_late_on_time(self):
        spec = qf.EvidenceFilterSpec(score_values=[], logistics_groups=["late", "on_time"])
        joined = " ".join(spec.business_clauses())
        self.assertIn("o.m13_eligible = 1 AND o.late_group = 'late'", joined)
        self.assertIn("o.m13_eligible = 1 AND o.late_group = 'on_time'", joined)

    def test_unknown_group_refused(self):
        with self.assertRaises(qf.FilterError):
            qf.parse_logistics(["delayed"])
        with self.assertRaises(qf.FilterError):
            qf.parse_logistics([])


class TestFromStructuredFilter(unittest.TestCase):
    def test_frozen_case_shape(self):
        spec = qf.EvidenceFilterSpec.from_structured_filter(
            {"score_band": ["bad"], "logistics": ["late"], "purchase_ym": ["2018-03"]})
        self.assertEqual(spec.score_values, [1, 2])
        self.assertEqual(spec.logistics_groups, ["late"])
        self.assertEqual(spec.months, ["2018-03"])

    def test_unknown_keys_refused(self):
        with self.assertRaises(qf.FilterError):
            qf.EvidenceFilterSpec.from_structured_filter({"score_band": ["bad"],
                                                           "evil": [1]})


class TestGeneratedSql(unittest.TestCase):
    def _spec(self):
        return qf.EvidenceFilterSpec.from_structured_filter(
            {"score_band": ["bad"], "logistics": ["other"], "customer_state": ["RJ"]})

    def test_keys_sql_passes_guard(self):
        g = validate_sql(qf.candidate_keys_sql(self._spec(), limit=100),
                         allowed_views=VIEWS)
        self.assertTrue(g.ok)

    def test_counts_sql_passes_guard(self):
        g = validate_sql(qf.candidate_counts_sql(self._spec()), allowed_views=VIEWS)
        self.assertTrue(g.ok)

    def test_sql_mentions_empty_text_inclusive(self):
        """keys/count SQL 不含 sanitized_text 非空过滤（total 明确包含空正文）。"""
        sql = qf.candidate_counts_sql(self._spec())
        self.assertNotIn("TRIM(e.sanitized_text) > 0 THEN e.review_key END)\n        AS candidate_reviews_total", sql)
        self.assertIn("candidate_reviews_total", sql)
        self.assertIn("loaded_sanitized_nonempty", sql)

    def test_guard_rejects_nonwhitelist(self):
        with self.assertRaises(Exception):
            validate_sql("SELECT review_key FROM commerce_dw.dwd_fact_review LIMIT 1",
                         allowed_views=VIEWS)


if __name__ == "__main__":
    unittest.main()
