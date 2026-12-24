"""M4-05 fault/路径测试：快照漂移注入、未知态 failclosed、空月 _ints、覆写防护（零 DB/零 HTTP）。"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services"))

import logistics_review_analysis as lra  # noqa: E402
import m4_query_filters as qf  # noqa: E402
from m4_ragflow_transport import TransportUnknownOutcome  # noqa: E402
from review_index import CorpusRefused  # noqa: E402,F401


class TestIntsNullSafe(unittest.TestCase):
    """空月聚合：COUNT=0 但 SUM=NULL → _ints 必须 0（率仍由 _rate_block 给 NULL）。"""

    def test_none_maps_to_zero(self):
        row = {
            "eligible_orders": 0,
            "rated_orders": None,
            "unrated_orders": None,
            "bad_1_2_orders": None,
            "m13_eligible_orders": None,
            "late_orders_full": None,
            "on_time_orders_full": None,
            "late_unrated": None,
            "on_time_unrated": None,
            "late_rated": None,
            "on_time_rated": None,
            "late_bad": None,
            "on_time_bad": None,
        }
        ints = lra._ints(
            row,
            (
                "eligible_orders",
                "rated_orders",
                "unrated_orders",
                "bad_1_2_orders",
                "m13_eligible_orders",
                "late_orders_full",
                "on_time_orders_full",
                "late_unrated",
                "on_time_unrated",
                "late_rated",
                "on_time_rated",
                "late_bad",
                "on_time_bad",
            ),
        )
        self.assertTrue(all(v == 0 for v in ints.values()))


class TestEmptyCohortCohortStats(unittest.TestCase):
    """cohort_stats 空月路径：注入 execute_m4 返回全零/NULL 行 → empty_cohort=True、率 NULL、无异常。"""

    def _stub_execute(self, calls: list):

        def fake(sql, **kw):
            calls.append(sql)
            return {
                "columns": [
                    "eligible_orders",
                    "rated_orders",
                    "unrated_orders",
                    "bad_1_2_orders",
                    "avg_rep_score_raw",
                    "m13_eligible_orders",
                    "late_orders_full",
                    "on_time_orders_full",
                    "late_unrated",
                    "on_time_unrated",
                    "late_rated",
                    "on_time_rated",
                    "late_bad",
                    "on_time_bad",
                ],
                "rows": [(0, None, None, None, None, None, None, None, None, None, None, None, None, None)],
            }

        return fake

    def test_empty_month_no_crash_rates_null(self):
        calls: list = []
        orig = lra.execute_m4
        lra.execute_m4 = self._stub_execute(calls)
        try:
            spec = qf.EvidenceFilterSpec.from_structured_filter({"purchase_ym": ["2016-11"], "logistics": ["late"]})
            out = lra.cohort_stats(spec)
        finally:
            lra.execute_m4 = orig
        self.assertTrue(out["empty_cohort"])
        self.assertIsNone(out["m16_overall"]["rate_raw"])
        self.assertEqual(out["m16_overall"]["rated"], 0)
        self.assertEqual(out["late_unrated"], 0)
        self.assertEqual(out["m13_excluded_in_delivered"], 0)
        self.assertTrue(out["exploratory_groups"])  # rated=0<30 → exploratory
        self.assertEqual(len(calls), 1)


class TestRunCaseIsolatedFaults(unittest.TestCase):
    """隔离运行故障注入：快照漂移 / 未知态传输异常 / CorpusRefused → FAILED 文件、无成功载荷。"""

    def _ctx(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        return Path(d.name)

    def _patch_snapshots(self, seqs: list[dict]):
        orig = lra._snapshots
        state = {"i": 0}

        def fake():
            s = seqs[min(state["i"], len(seqs) - 1)]
            state["i"] += 1
            return s

        lra._snapshots = fake
        self.addCleanup(setattr, lra, "_snapshots", orig)

    def _patch_case_env(self, retriever=None):
        from types import SimpleNamespace

        orig_load = lra.load_frozen_cases
        orig_corpus = lra.load_verified_corpus
        orig_ret = lra.ReviewRetriever
        orig_keys = lra.candidate_keys
        orig_counts = lra.evidence_counts
        orig_cohort = lra.cohort_stats
        corpus = {"records": {}, "rows": {}, "source_data_version": "dv", "sanitized_version": "sv"}
        fake_counts = {
            "sql": "stub",
            "counts": {"candidate_reviews_total": 0, "loaded_sanitized_nonempty": 0, "candidate_reviews_indexed": 0},
            "counting_note": "stub",
            "full_source_nonempty_count": None,
            "coverage_indexed_over_total_raw": None,
        }

        def fake_cohort(spec):
            return {
                "sql": "stub",
                "params": {},
                "cohort_scope": "stub",
                "delivered_valid_orders": 0,
                "m13_eligible_orders": 0,
                "m13_excluded_in_delivered": 0,
                "rated_orders": 0,
                "unrated_orders": 0,
                "bad_1_2_orders": 0,
                "avg_rep_score_raw": None,
                "late_orders_full": 0,
                "on_time_orders_full": 0,
                "late_unrated": 0,
                "on_time_unrated": 0,
                "late_rated": 0,
                "on_time_rated": 0,
                "late_bad": 0,
                "on_time_bad": 0,
                "late_minus_on_time_percentage_points": None,
                "m16_overall": lra._rate_block(0, 0, 0),
                "m16_late": lra._rate_block(0, 0, 0),
                "m16_on_time": lra._rate_block(0, 0, 0),
                "exploratory_groups": [],
                "empty_cohort": True,
            }

        lra.load_frozen_cases = lambda: (
            [
                {
                    "pair_id": "PX",
                    "theme": "t",
                    "structured_filter": {"score_band": ["bad"], "logistics": ["late"]},
                    "candidate_keys": [],
                    "relevant_keys": [],
                    "queries": [{"lang": "zh", "query": "q"}],
                }
            ],
            {},
        )
        lra.load_verified_corpus = lambda: corpus
        lra.ReviewRetriever = lambda: (
            retriever
            if retriever is not None
            else SimpleNamespace(
                mapping_state={"mapping": {}, "index_version": "iv", "dataset_id": "ds"},
                search=lambda *a, **k: {
                    "request_sent": True,
                    "chunks": [],
                    "coverage": {"candidates": 0},
                    "provenance": {},
                },
            )
        )
        lra.candidate_keys = lambda spec, indexed_only=False: []
        lra.evidence_counts = lambda spec: fake_counts
        lra.cohort_stats = fake_cohort
        self.addCleanup(setattr, lra, "load_frozen_cases", orig_load)
        self.addCleanup(setattr, lra, "load_verified_corpus", orig_corpus)
        self.addCleanup(setattr, lra, "ReviewRetriever", orig_ret)
        self.addCleanup(setattr, lra, "candidate_keys", orig_keys)
        self.addCleanup(setattr, lra, "evidence_counts", orig_counts)
        self.addCleanup(setattr, lra, "cohort_stats", orig_cohort)

    def _snap(self, dv="v1"):
        return {"d6": {"a": dv}, "corpus": {"b": 1}, "index": {"c": 2}}

    def test_snapshot_drift_failclosed_no_success_payload(self):
        d = self._ctx()
        self._patch_snapshots([self._snap("v1"), self._snap("v2")])  # end≠start → 漂移
        self._patch_case_env()
        ok, path = lra.run_case_isolated("PX", d / "casePX.json")
        self.assertFalse(ok)
        self.assertTrue(path.name.endswith(".FAILED.json"))
        rec = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(rec["code"], "REPORT_SNAPSHOT_DRIFT")
        self.assertFalse((d / "casePX.json").exists())  # 无成功载荷

    def test_transport_unknown_failclosed_no_retry_no_success(self):
        d = self._ctx()
        self._patch_snapshots([self._snap(), self._snap()])

        class BadRetriever:
            mapping_state = {"mapping": {}, "index_version": "iv", "dataset_id": "ds"}

            def search(self, *a, **k):
                raise TransportUnknownOutcome("POST_UNKNOWN", "lost response")

        self._patch_case_env(retriever=BadRetriever())
        ok, path = lra.run_case_isolated("PX", d / "casePX.json")
        self.assertFalse(ok)
        rec = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(rec["code"], "POST_UNKNOWN")
        self.assertFalse((d / "casePX.json").exists())

    def test_corpus_refused_failclosed(self):
        d = self._ctx()
        self._patch_snapshots([self._snap(), self._snap()])

        class BadRetriever:
            mapping_state = {"mapping": {}, "index_version": "iv", "dataset_id": "ds"}

            def search(self, *a, **k):
                raise CorpusRefused("RETRIEVAL_EVIDENCE_FAILCLOSED", "violation")

        self._patch_case_env(retriever=BadRetriever())
        ok, path = lra.run_case_isolated("PX", d / "casePX.json")
        self.assertFalse(ok)
        rec = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(rec["code"], "RETRIEVAL_EVIDENCE_FAILCLOSED")


class TestOverwriteGuard(unittest.TestCase):
    def test_existing_refused_without_flag(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        f = Path(d.name) / "r.json"
        f.write_text("frozen", encoding="utf-8")
        with self.assertRaises(lra.OverwriteRefused):
            lra.ensure_writable_target(f, overwrite=False)

    def test_existing_allowed_with_flag(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        f = Path(d.name) / "r.json"
        f.write_text("frozen", encoding="utf-8")
        lra.ensure_writable_target(f, overwrite=True)  # 不抛


class TestBoundaryDefs(unittest.TestCase):
    def test_nine_boundaries_and_oracle_ids(self):
        self.assertEqual(len(lra.BOUNDARY_DEFS), 9)
        ids = [b["id"] for b in lra.BOUNDARY_DEFS]
        self.assertIn("B6_month_2016-11_true_zero", ids)
        combo = [b for b in lra.BOUNDARY_DEFS if b["kind"] == "combo_no_expected"]
        self.assertEqual(len(combo), 1)

    def test_loaded_sanitized_alias_in_sql(self):
        spec = qf.EvidenceFilterSpec.from_structured_filter({"score_band": ["bad"], "logistics": ["other"]})
        sql = qf.candidate_counts_sql(spec)
        self.assertIn("loaded_sanitized_nonempty", sql)
        self.assertNotIn("nonempty_text", sql)


if __name__ == "__main__":
    unittest.main()
