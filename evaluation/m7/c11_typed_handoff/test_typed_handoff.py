"""Replay the public synthetic column-metadata handoff through the normal C10 runner."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GOLD = ROOT / "typed_gold.json"
sys.path.insert(0, str(ROOT))

import fixture_adapter as fixture  # noqa: E402

from evaluation.m7 import run_evaluation as runner  # noqa: E402


def read_json(path: Path) -> dict:
    return json.loads(path.read_bytes())


def controls() -> tuple[dict, dict]:
    doc = read_json(GOLD)
    original = doc["questions"][0]
    outcomes = {
        "stale": ("ERROR", "REPORT_ID_UNVERIFIED"),
        "omitted": ("ERROR", "SQL_RESULT_MISSING"),
        "reordered": ("FAIL", "COLUMN_SCHEMA_MISMATCH"),
        "wrongkind": ("FAIL", "COLUMN_SCHEMA_MISMATCH"),
        "invalidkind": ("ERROR", "SQL_COLUMN_TYPE"),
        "incomplete": ("ERROR", "SQL_AUDIT_FAILED"),
        "missingrows": ("ERROR", "SQL_RESULT_MISSING"),
        "badrows": ("ERROR", "SQL_RESULT_MISSING"),
        "missinggold": ("ERROR", "MISSING_COLUMN_SCHEMA"),
        "unavail": ("ERROR", "RETRIEVAL_UNAVAILABLE"),
    }
    doc["questions"] = []
    for index, control in enumerate(outcomes):
        question = copy.deepcopy(original)
        question["question_id"] = f"ZQ-C{index:02}"
        scenario = "q21" if control == "unavail" else "q04"
        question["question_text"] = f"DEV C11 {scenario} C11SENTINEL-{control}"
        if control == "missinggold":
            del question["gold_expected"]["expected_columns"]
        doc["questions"].append(question)
    return doc, outcomes


class ReportControls(fixture.SyntheticProcessAdapter):
    """Change a disposable report between child exit and the original collector."""

    def _run_child(self, flight, question, timeout_s, started, operation_id, candidate, audit):
        status = super()._run_child(flight, question, timeout_s, started, operation_id, candidate, audit)
        if status != "ok":
            return status
        control = question.rsplit("-", 1)[1]
        if control in {"missinggold", "unavail"}:
            return status
        reply_file = candidate / "response.json"
        reply = read_json(reply_file)
        report_file = Path(reply["result_ref"])
        report = read_json(report_file)
        # Extra metadata in the child reply is not bound to the report. It cannot fill in missing columns.
        reply["columns"] = copy.deepcopy(report["columns"])
        if control in {"stale", "reordered"}:
            report["columns"].reverse()
        elif control == "omitted":
            del report["columns"]
        elif control == "wrongkind":
            report["columns"][1]["type"] = "VARCHAR"
        elif control == "invalidkind":
            report["columns"][1]["type"] = "UNKNOWN"
        elif control == "incomplete":
            report["truncated"] = True
        elif control == "missingrows":
            del report["rows"]
        elif control == "badrows":
            report["rows"] = {}
        elif control == "collision":
            report["columns"][2]["name"] = "development"
        else:
            raise AssertionError("unknown report control")
        fixture.json_write(report_file, report)
        if control != "stale":
            # Model a different, internally consistent observation. C10 still compares it to fixed gold.
            reply["report_sha256"] = hashlib.sha256(report_file.read_bytes()).hexdigest()
        fixture.json_write(reply_file, reply)
        return status


class TypedHandoffTests(unittest.TestCase):
    def run_pack(self, doc, adapter):
        output = adapter.root / "results"
        feedback = adapter.root / "feedback.json"
        pack = runner.validate_pack(doc)
        if doc == read_json(GOLD):
            pack["_sha256"] = hashlib.sha256(GOLD.read_bytes()).hexdigest()
            pack["_path"] = str(GOLD)
        summary = runner.run_evaluation(pack, adapter, output, False, feedback_out=feedback)
        cases = read_json(output / "raw_results.json")["cases"]
        self.assertEqual(summary["n_total"], len(doc["questions"]))
        self.assertEqual(summary["success"]["denominator"], len(cases))
        self.assertEqual(len(cases), len(doc["questions"]))
        self.assertEqual(summary["unsettled_adapter_operations"], 0)
        self.assertFalse(summary["stopped_early"])
        self.assertFalse(summary["formal_ready"])
        self.assertFalse(summary["counts_toward_m7"])
        for value in (json.dumps(summary), feedback.read_text(encoding="utf-8")):
            for token in ("C11SENTINEL", "orders", "revenue", "DECIMAL", "BIGINT", "DATE"):
                self.assertNotIn(token.casefold(), value.casefold())
        return summary, cases

    def audit(self, adapter, case):
        directory = adapter.root / case["response"]["trace_id"]
        self.assertEqual({path.name for path in directory.iterdir()}, {"restricted"})
        return directory / "restricted"

    def test_fixed_gold_and_verified_report_reach_normal_runner(self):
        adapter = fixture.SyntheticProcessAdapter(ROOT / "run-positive")
        source = read_json(GOLD)
        summary, cases = self.run_pack(source, adapter)
        self.assertEqual([case["status"] for case in cases], ["PASS", "PASS", "PASS", "NOT_COMPLETE", "PASS"])
        self.assertEqual(summary["by_expected_type"]["sql_result_equivalence"]["denominator"], 3)
        self.assertEqual(summary["recall_denominator"]["rag_questions"], 1)
        self.assertEqual(summary["recall_status"], "NOT_COMPLETE")
        manifest = read_json(adapter.root / "results/manifest.json")
        self.assertEqual(manifest["pack"]["sha256"], hashlib.sha256(GOLD.read_bytes()).hexdigest())

        for authored, case in zip(source["questions"][:3], cases[:3], strict=True):
            with self.subTest(case=case["question_id"]):
                audit = self.audit(adapter, case)
                evidence = read_json(audit / "evidence.json")
                report_bytes = (audit / "report.json").read_bytes()
                report = json.loads(report_bytes)
                response = case["response"]
                self.assertEqual(hashlib.sha256(report_bytes).hexdigest(), evidence["report_sha256"])
                self.assertEqual(evidence["trace_id"], response["trace_id"])
                self.assertEqual(evidence["events"][-1]["payload"]["task_id"], report["task_id"])
                self.assertEqual(evidence["owner"]["capability"], "commerce_analysis")
                self.assertEqual(response["columns"], report["columns"])
                self.assertEqual(response["columns"], evidence["columns"])
                self.assertIs(response["truncated"], False)
                self.assertEqual(response["rows_state"], "present")
                sql = case["score"]["sql"]
                self.assertEqual(sql["row_count_doris"], len(authored["gold_expected"]["expected_rows"]))
                self.assertEqual(sql["row_count_mysql"], len(report["rows"]))
                self.assertEqual(sql["decimal_input_precision"]["mode"], "exact_decimal")
                if not report["rows"]:
                    self.assertEqual(response["columns"], authored["gold_expected"]["expected_columns"])
                    self.assertEqual(response["rows"], [])
                    self.assertEqual(sql["ordering"]["contract"], authored["gold_expected"]["sort_contract"])
                else:
                    self.assertEqual(response["rows"], authored["gold_expected"]["expected_rows"])
                    self.assertEqual(evidence["fact_refs"][0]["value"], response["rows"][0]["revenue"])
        for case in cases[3:]:
            self.assertNotIn("columns", case["response"])
            self.assertNotIn("truncated", case["response"])
        self.assertFalse(runner.CERTIFIED_FORMAL_ADAPTERS)
        with self.assertRaises(runner.RunnerError) as caught:
            runner.build_adapter(argparse.Namespace(adapter="real"))
        self.assertEqual(caught.exception.code, "ADAPTER_UNAVAILABLE")

    def test_schema_and_completion_controls_stay_in_denominator(self):
        adapter = ReportControls(ROOT / "run-negative")
        doc, outcomes = controls()
        summary, cases = self.run_pack(doc, adapter)
        self.assertEqual(summary["success"]["numerator"], 0)
        self.assertEqual(summary["by_expected_type"]["sql_result_equivalence"]["denominator"], len(outcomes))
        for (control, (status, reason)), case in zip(outcomes.items(), cases, strict=True):
            with self.subTest(control=control):
                self.assertEqual(case["status"], status)
                self.assertEqual(case["score"].get("reason") or case["score"].get("error_code"), reason)
                self.assertTrue(case["completed"])
                self.assertFalse(case["success"])
                audit = self.audit(adapter, case)
                if control in {"reordered", "wrongkind", "missinggold"}:
                    self.assertTrue((audit / "evidence.json").is_file())
                    self.assertEqual(case["response"]["columns"], read_json(audit / "report.json")["columns"])
                else:
                    self.assertNotIn("columns", case["response"])
                    self.assertEqual((audit / "evidence.json").exists(), control == "unavail")

    def test_guard_withholds_schema_collision_from_terminal_and_feedback(self):
        adapter = ReportControls(ROOT / "run-guard")
        doc = read_json(GOLD)
        doc["questions"] = doc["questions"][:1]
        doc["questions"][0]["question_text"] = "DEV C11 q04 C11SENTINEL-collision"
        output = adapter.root / "results"
        feedback = adapter.root / "feedback.json"
        with self.assertRaises(runner.RunnerError) as caught:
            runner.run_evaluation(runner.validate_pack(doc), adapter, output, False, feedback_out=feedback)
        self.assertEqual(caught.exception.code, "FORBIDDEN_CONTENT_LEAK")
        self.assertFalse(feedback.exists())
        (case,) = read_json(output / "raw_results.json")["cases"]
        self.assertEqual(case["status"], "FAIL")
        self.assertEqual(case["response"]["columns"][2]["name"], "development")


if __name__ == "__main__":
    unittest.main(verbosity=2)
