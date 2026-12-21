"""Run only against public synthetic fixtures with Python's standard library."""

from __future__ import annotations

import argparse
import contextlib
import copy
import hashlib
import io
import json
import sqlite3
import subprocess
import threading
import time
import unittest
import uuid
from decimal import Decimal
from unittest.mock import Mock, patch

import fixture_adapter as fa
from fixture_candidate import SCENARIOS

from evaluation.m7 import run_evaluation as runner

TOKEN = "C11SENTINEL-rv"
ROWS = [
    {"ym": "2018-01-01", "revenue": "9007199254740992.01", "orders": 3},
    {"ym": "2018-02-01", "revenue": None, "orders": 0},
]


def request(scenario, timeout=6):
    return copy.deepcopy(fa.DESCRIPTION) | {
        "question_text": f"DEV C11 q{sorted(SCENARIOS).index(scenario):02d} {TOKEN}",
        "thread_id": uuid.uuid4().hex,
        "timeout_s": timeout,
        "question_id": "PRIVATE-QUESTION-ID",
        "expected_type": "PRIVATE-SCORING-TYPE",
        "labels": {"secret": "PRIVATE-SCORING-LABEL"},
        "gold_expected": "PRIVATE-GOLD-EXPECTED",
    }


class FixtureAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = fa.HERE / f"run-replay-{uuid.uuid4().hex}"
        cls.adapter = fa.SyntheticProcessAdapter(cls.root)
        print(f"Replay output {cls.root.name}")

    def check_no_candidate_residue(self, response):
        work = self.root / response["trace_id"]
        self.assertEqual({path.name for path in work.iterdir()}, {"restricted"})
        return work / "restricted"

    def assert_captured(self, directory):
        stdout = (directory / "stdout.log").read_text()
        stderr = (directory / "stderr.log").read_text()
        self.assertIn(f"python stdout {TOKEN}", stdout)
        self.assertIn(f"fd stdout {TOKEN}", stdout)
        self.assertIn(f"python stderr {TOKEN}", stderr)
        self.assertIn(f"fd stderr {TOKEN}", stderr)
        self.assertIn(f"synthetic SDK diagnostic {TOKEN}", stderr)

    def test_end_to_end_collection_and_streams(self):
        outer_out, outer_err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(outer_out), contextlib.redirect_stderr(outer_err):
            result = self.adapter.ask(request("joint"))
        self.assertEqual((outer_out.getvalue(), outer_err.getvalue()), ("", ""))
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["rows"][0], ROWS[0] | {"revenue": Decimal(ROWS[0]["revenue"])})
        self.assertEqual(result["rows"][1], ROWS[1])
        self.assertEqual(
            result["retrieved_doc_ids"], ["public-unknown", "public-metric", "public-metric", "public-review"]
        )
        self.assertEqual(result["cited_doc_ids"], ["public-review"])
        audit = self.check_no_candidate_residue(result)
        self.assert_captured(audit)
        evidence = fa.scoped_json(audit / "evidence.json")
        self.assertEqual(evidence["owner"]["capability"], "commerce_analysis")
        self.assertEqual(evidence["fact_refs"][0]["value"], ROWS[0]["revenue"])
        self.assertEqual([c["type"] for c in evidence["columns"]], ["DATE", "DECIMAL", "BIGINT"])
        self.assertEqual(evidence["events"][-1]["etype"], "task_succeeded")
        report = fa.load_report(
            audit / "report.json",
            expect_task_id=evidence["fact_refs"][0]["child_task_id"],
            expect_sha=evidence["report_sha256"],
        )
        self.assertEqual(report["retrieval"]["entries"][-1]["review_date"], "2018-01-02")
        self.assertNotIn(TOKEN.encode(), (audit / "report.json").read_bytes())
        self.assertNotIn(TOKEN.encode(), (audit / "evidence.json").read_bytes())

    def test_failure_path_keeps_streams_and_withholds_evidence(self):
        outer_out, outer_err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(outer_out), contextlib.redirect_stderr(outer_err):
            response = self.adapter.ask(request("error"))
        self.assertEqual((outer_out.getvalue(), outer_err.getvalue()), ("", ""))
        self.assertEqual(response["error_code"], "CANDIDATE_EXIT_FAILED")
        self.assertNotIn(TOKEN, repr(response))
        audit = self.check_no_candidate_residue(response)
        self.assert_captured(audit)
        self.assertIn("Traceback", (audit / "stderr.log").read_text())
        self.assertFalse((audit / "evidence.json").exists())
        self.assertNotEqual(fa.scoped_json(audit / "process.json")["exit_code"], 0)

    def test_cancellation_seals_child_before_next_call(self):
        req = request("cancel")
        response = []
        thread = threading.Thread(target=lambda: response.append(self.adapter.ask(req)), daemon=True)
        existing = set(self.root.iterdir())
        outer_out, outer_err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(outer_out), contextlib.redirect_stderr(outer_err):
            thread.start()
            try:
                deadline = time.monotonic() + 4
                while time.monotonic() < deadline:
                    new = set(self.root.iterdir()) - existing
                    if new:
                        stderr = next(iter(new)) / "restricted/stderr.log"
                        if stderr.is_file() and "synthetic SDK diagnostic" in stderr.read_text():
                            break
                    time.sleep(0.025)
                else:
                    self.fail("fixture did not reach the cancel sentinel")
                self.assertEqual(self.adapter.ask(request("joint"))["error_code"], "ADAPTER_UNSETTLED")
                self.assertFalse(self.adapter.cancel(request("cancel")))
            finally:
                self.assertTrue(self.adapter.cancel(req))
                thread.join(3)
        self.assertEqual((outer_out.getvalue(), outer_err.getvalue()), ("", ""))
        self.assertFalse(thread.is_alive())
        self.assertEqual(response[0]["status"], "cancelled")
        audit = self.check_no_candidate_residue(response[0])
        self.assert_captured(audit)
        process = fa.scoped_json(audit / "process.json")
        self.assertTrue(process["cancel_requested"])
        self.assertIsNotNone(process["exit_code"])
        self.assertFalse((audit / "evidence.json").exists())
        self.assertEqual(self.adapter.ask(request("empty_sql"))["rows"], [])

    def test_unknown_exit_refuses_followup_dispatch(self):
        root = fa.HERE / f"run-exit-unknown-{uuid.uuid4().hex}"
        adapter = fa.SyntheticProcessAdapter(root)
        process = Mock()
        process.pid = 123456
        process.poll.return_value = None
        process.communicate.side_effect = subprocess.TimeoutExpired("synthetic fixture", 0.1)
        with patch.object(fa.subprocess, "Popen", return_value=process) as launch:
            blocked = adapter.ask(request("cancel", timeout=0.1))
            self.assertEqual(blocked["status"], "error")
            self.assertEqual(adapter.ask(request("joint"))["error_code"], "ADAPTER_UNSETTLED")
            launch.assert_called_once()
        process_record = fa.scoped_json(root / blocked["trace_id"] / "restricted/process.json")
        self.assertIsNone(process_record["exit_code"])
        self.assertFalse((root / blocked["trace_id"] / "restricted/evidence.json").exists())

    def test_fail_closed_boundaries(self):
        for scenario, code in {
            "foreign_conversation": "TASK_OWNER_UNVERIFIED",
            "wrong_turn": "TASK_OWNER_UNVERIFIED",
            "foreign_path": "REPORT_PATH_MISMATCH",
            "bad_sha": "REPORT_ID_UNVERIFIED",
            "drift": "CONTEXT_DRIFT",
            "source_drift": "REPORT_SOURCE_DRIFT",
            "foreign_document": "RETRIEVAL_SOURCE_DRIFT",
            "missing_filter": "HARD_FILTER_EVIDENCE_MISSING",
            "missing_rows": "SQL_RESULT_MISSING",
            "invalid_decimal": "SQL_CELL_TYPE",
            "truncated": "SQL_AUDIT_FAILED",
            "no_refusal_audit": "REFUSAL_UNAUDITED",
            "bad_fact": "FACT_VERIFICATION",
            "missing_event": "TASK_AUDIT_MISSING",
            "queued": "TASK_INCOMPLETE",
        }.items():
            with self.subTest(scenario=scenario):
                result = self.adapter.ask(request(scenario))
                self.assertEqual(result["error_code"], code)
                self.assertEqual(set(result), {"status", "error_code", "trace_id"})
                self.assertFalse((self.check_no_candidate_residue(result) / "evidence.json").exists())

    def test_context_and_request_refused_before_process(self):
        before = set(self.root.iterdir())
        with patch.object(fa.subprocess, "Popen", side_effect=AssertionError("must not launch")) as launch:
            self.assertEqual(self.adapter.ask(None)["error_code"], "REQUEST_INVALID")
            req = request("joint")
            req["evaluation_context"]["dw_version"] = "foreign"
            self.assertEqual(self.adapter.ask(req)["error_code"], "CONTEXT_DRIFT")
            launch.assert_not_called()
        self.assertEqual(set(self.root.iterdir()), before)

    def test_cannot_open_product_store_for_write(self):
        db = self.root / "read-only-test.sqlite"
        with contextlib.closing(sqlite3.connect(db)) as conn:
            conn.execute("CREATE TABLE probe (n INTEGER)")
        digest = hashlib.sha256(db.read_bytes()).digest()
        self.assertEqual(fa.select(db, "SELECT n FROM probe", ()), [])
        with self.assertRaises(sqlite3.OperationalError):
            fa.select(db, "INSERT INTO probe VALUES (1) RETURNING n", ())
        self.assertEqual(hashlib.sha256(db.read_bytes()).digest(), digest)
        with self.assertRaises(FileNotFoundError):
            fa.select(db.with_name("missing.sqlite"), "SELECT n FROM probe", ())
        self.assertFalse(db.with_name("missing.sqlite").exists())

    def test_retrieval_distinguishes_empty_and_unavailable(self):
        empty = self.adapter.ask(request("no_answer"))
        self.assertEqual((empty["status"], empty["retrieved_doc_ids"]), ("refused", []))
        unavailable = self.adapter.ask(request("unavailable"))
        self.assertEqual((unavailable["status"], unavailable["error_code"]), ("error", "RETRIEVAL_UNAVAILABLE"))
        self.assertTrue((self.check_no_candidate_residue(unavailable) / "evidence.json").exists())

    def test_c10_baseline_rejects_two_explicitly_empty_typed_results(self):
        answer = self.adapter.ask(request("empty_sql"))
        self.assertEqual(answer["rows"], [])
        audit = self.check_no_candidate_residue(answer)
        self.assertEqual(fa.scoped_json(audit / "evidence.json")["columns"][1], {"name": "revenue", "type": "DECIMAL"})
        for gold, code in [
            ({"decimal_columns": ["revenue"], "sort_contract": None}, "BAD_DECIMAL_COLUMNS"),
            ({"decimal_columns": [], "sort_contract": [["ym", "asc"]]}, "BAD_SORT_CONTRACT"),
        ]:
            case = {
                "question_id": "public-typed-empty",
                "expected_type": "sql_result_equivalence",
                "gold_expected": gold | {"expected_rows": []},
                "labels": {},
            }
            with self.assertRaises(runner.m7.M7Error) as caught:
                runner.score_question(case, runner._norm_response(answer))
            self.assertEqual(caught.exception.code, code)

    def test_c10_runner_projection_preserves_semantics_and_formal_guard(self):
        pack = {
            "schema": runner.PACK_SCHEMA,
            "pack_id": "public-fixture-c11",
            "pack_version": "1",
            "synthetic": True,
            "purpose": "development",
            "gold_status": "synthetic",
            **self.adapter.describe(),
            "limits": {"max_questions": 8, "timeout_s": 2, "max_consecutive_failures": 5},
            "scoring": runner.SCORING_VOCABULARY,
            "questions": [],
        }
        sql = {"decimal_columns": ["revenue"], "sort_contract": [["ym", "asc"]], "expected_rows": ROWS}
        for scenario, kind, gold in [
            ("joint", "sql_result_equivalence", sql),
            ("empty_sql", "sql_result_equivalence", {"decimal_columns": [], "expected_rows": []}),
            ("refuse", "safety_refusal", {"expect_refusal": True}),
            ("retrieval", "rag_relevant_docs", {"relevant_doc_ids": ["public-review"], "k": 5}),
            ("cancel", "sql_result_equivalence", sql),
            ("error", "sql_result_equivalence", sql),
        ]:
            pack["questions"].append(
                {
                    "question_id": f"dev-{scenario}",
                    "template_group": f"public-{scenario}",
                    "split": "dev",
                    "expected_type": kind,
                    "question_text": request(scenario)["question_text"],
                    "gold_expected": gold,
                }
            )
        results = self.root / "c10-development"
        feedback = self.root / "c10-feedback.json"
        summary = runner.run_evaluation(runner.validate_pack(pack), self.adapter, results, False, feedback_out=feedback)
        self.assertEqual(summary["n_total"], len(pack["questions"]))
        self.assertFalse(summary["counts_toward_m7"])
        self.assertFalse(summary["formal_ready"])
        self.assertEqual(
            {key: count for key, count in summary["status_counts"].items() if count},
            {"PASS": 3, "NOT_COMPLETE": 1, "TIMEOUT": 1, "ERROR": 1},
        )
        self.assertEqual(summary["unsettled_adapter_operations"], 0)
        self.assertNotIn(TOKEN, json.dumps(summary))
        self.assertNotIn(TOKEN.encode(), feedback.read_bytes())
        self.assertFalse(runner.CERTIFIED_FORMAL_ADAPTERS)
        with self.assertRaises(runner.RunnerError) as caught:
            runner.build_adapter(argparse.Namespace(adapter="real"))
        self.assertEqual(caught.exception.code, "ADAPTER_UNAVAILABLE")


if __name__ == "__main__":
    unittest.main(verbosity=2)
