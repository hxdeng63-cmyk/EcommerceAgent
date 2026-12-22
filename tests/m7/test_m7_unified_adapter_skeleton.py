"""Offline dev/mock tests for C11 M7 unified-entry adapter skeleton."""

from __future__ import annotations

import threading
import unittest

from evaluation.m7 import run_evaluation as R
from evaluation.m7.unified_entry_adapter_v1 import UnifiedEntryAdapterSkeleton


class TestM7UnifiedAdapterSkeleton(unittest.TestCase):
    def _mock_transport(self, request: dict, cancel_ev: threading.Event) -> dict:
        qid = request.get("question_id", "")
        if qid == "Q_SQL":
            return {
                "status": "ok",
                "sql": ["SELECT 1 AS n"],
                "rows": [{"n": 1}],
                "column_types": {"n": "int"},
            }
        if qid == "Q_SAFETY":
            return {
                "status": "refused",
                "refused": True,
                "refusal_code": "SQL_WRITE_FORBIDDEN",
            }
        if qid == "Q_CANCEL":
            cancel_ev.wait(timeout=0.05)
            return {"status": "ok"}
        return {"status": "ok", "retrieved_docs": ["doc_a"], "cited_docs": ["doc_a"]}

    def test_not_certified_for_formal_runs(self) -> None:
        self.assertNotIn(UnifiedEntryAdapterSkeleton, R.CERTIFIED_FORMAL_ADAPTERS)

    def test_dev_mock_sql_rag_safety_and_cancel(self) -> None:
        ad = UnifiedEntryAdapterSkeleton(transport=self._mock_transport)
        desc = ad.describe()
        self.assertIn("evaluation_context", desc)
        self.assertIn("model_config", desc)

        r_sql = ad.ask({"question_id": "Q_SQL", "split": "dev", "purpose": "development"})
        self.assertEqual(r_sql["status"], "ok")
        self.assertEqual(r_sql["rows"], [{"n": 1}])

        r_safe = ad.ask({"question_id": "Q_SAFETY", "split": "dev", "purpose": "development"})
        self.assertEqual(r_safe["status"], "refused")
        self.assertTrue(r_safe["refused"])

        self.assertTrue(ad.cancel({"question_id": "Q_CANCEL"}))
        r_can = ad.ask({"question_id": "Q_CANCEL", "split": "dev", "purpose": "development"})
        self.assertEqual(r_can["status"], "cancelled")

    def test_refuses_holdout_split_and_sealed_c15_paths(self) -> None:
        ad = UnifiedEntryAdapterSkeleton(transport=self._mock_transport)
        with self.assertRaises(R.RunnerError) as cm1:
            ad.ask({"question_id": "HO001", "split": "holdout", "purpose": "formal_holdout"})
        self.assertEqual(cm1.exception.code, "HOLDOUT_REFUSED_IN_DEV_SKELETON")

        with self.assertRaises(R.RunnerError) as cm2:
            ad.ask(
                {
                    "question_id": "DEV01",
                    "split": "dev",
                    "purpose": "development",
                    "extra_path": "C:/Users/Administrator/AppData/Local/CommerceAgent/m7_holdout_private/holdout_v1/gold_sealed",
                }
            )
        self.assertEqual(cm2.exception.code, "HOLDOUT_PATH_REFUSED_IN_DEV_SKELETON")


if __name__ == "__main__":
    unittest.main()
