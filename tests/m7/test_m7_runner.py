"""tests/m7/test_m7_runner.py - M7 R2 evaluation runner tests.

Standard ``unittest`` only. Synthetic data, the injected fake adapter and the signed
``m7_eval`` statistics; no model, HTTP, DB, RAGFlow or service is touched. Run from the
repository root::

    python -m unittest tests.m7.test_m7_runner -v

The safety-regression CLI test needs an interpreter that can import ``sqlglot`` (the
project's SQLGuard dependency); it is skipped elsewhere.
"""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
M7_DIR = HERE.parents[1] / "evaluation" / "m7"
sys.path.insert(0, str(M7_DIR))
import m7_eval as m7  # noqa: E402  (signed statistics, read-only)
import run_evaluation as runner  # noqa: E402

RUNNER = M7_DIR / "run_evaluation.py"
PACK = M7_DIR / "samples" / "runner_dev_pack.json"
FAKE = M7_DIR / "samples" / "runner_dev_fake_adapter.json"
SAFETY = M7_DIR / "samples" / "safety_dev_sql_guard.json"
PY = sys.executable
# Historical root-adoption pin: 09940afcffbbbffb4c5048d55f5b48f6900b0ebfe9f480c589cda15f356f9532
# Exact successor pin for the C10 typed empty SQL result contract.
SIGNED_M7_EVAL_SHA256 = "52dde4f15ededb6ce39818421b318aaad231c7eabb33645fe6dfdcfbee5c9034"
LEAK_MARKERS = (
    "D-SQL-01",
    "演示品类甲",
    "DEVDOC-1",
    "演示回答甲",
    "2018-01",
    "tr-dev-01",
    "dws_sales_monthly",
    "D-RAG-02",
)
DEV_STATUS_COUNTS = {
    "PASS": 3,
    "FAIL": 3,
    "NOT_COMPLETE": 5,
    "TIMEOUT": 1,
    "CANCELLED": 1,
    "ERROR": 1,
    "REFUSED": 0,
    "SKIPPED_STOP_CONDITION": 0,
}


# ----------------------------------------------------------------------------- helpers
def make_scratch(add_cleanup) -> Path:
    # The output path is guarded too. Use letters to avoid digit and hyphen collisions with these fixtures.
    suffix = uuid.uuid4().hex.translate(str.maketrans("0123456789abcdef", "abcdefghijklmnop"))
    directory = Path(tempfile.gettempdir()) / f"mproof{suffix}"
    directory.mkdir()
    add_cleanup(shutil.rmtree, directory)
    return directory


def load_exact(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"), parse_float=Decimal)


def dump_exact(doc, path: Path) -> Path:
    """Write a document keeping JSON numbers as numbers (Decimals never round-trip through float)."""
    text = json.dumps(
        doc, ensure_ascii=False, indent=1, default=lambda d: f"__NUM__{d}" if isinstance(d, Decimal) else str(d)
    )
    Path(path).write_text(re.sub(r'"__NUM__(-?[0-9][^"]*)"', r"\1", text), encoding="utf-8")
    return path


def variant(src: Path, dst: Path, mutate) -> Path:
    doc = load_exact(src)
    mutate(doc)
    return dump_exact(doc, dst)


def cli(*argv, timeout: int = 600):
    p = subprocess.run(
        [PY, str(RUNNER), *[str(a) for a in argv]],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    return p.returncode, p.stdout, p.stderr


def err_code(stderr: str) -> dict:
    return json.loads(stderr.strip().splitlines()[-1])["error"]


def make_pack(single_question: dict, **overrides) -> dict:
    doc = {
        "schema": "m7_eval_pack_v1",
        "pack_id": "unit-pack",
        "pack_version": "1",
        "synthetic": True,
        "purpose": "development",
        "gold_status": "synthetic",
        "evaluation_context": {"dw_version": "dw-1", "kb_version": "kb-1", "index_version": "idx-1"},
        "model_config": {
            "model": "fake-adapter",
            "prompt_version": "p-1",
            "permission_set": "perm-1",
            "temperature": 0.0,
        },
        "scoring": {
            "sql": "result_equivalence",
            "rag": "relevant_doc_set_recall",
            "joint": "scored_items",
            "safety": "refusal_match",
        },
        "limits": {"max_questions": 50, "timeout_s": 30, "max_consecutive_failures": 100},
        "questions": [single_question],
    }
    doc.update(overrides)
    return runner.validate_pack(json.loads(json.dumps(doc), parse_float=Decimal))


def sql_question(qid="Q-SQL", rows=(), decimals=("amt",), sort_contract=None, entities=(), months=()):
    gold = {
        "sql_id": f"sql-{qid}",
        "expected_rows": list(rows),
        "decimal_columns": list(decimals),
        "sort_contract": sort_contract,
        "entities": list(entities),
        "months": list(months),
    }
    return make_pack(
        {
            "question_id": qid,
            "template_group": "TG-SQL",
            "split": "dev",
            "expected_type": "sql_result_equivalence",
            "question_text": "按品类汇总",
            "gold_expected": gold,
            "labels": None,
        }
    )["questions"][0]


def rag_question(relevant=("D1", "D2"), labels=("human", "complete"), k=5, min_recall=1.0):
    src, st = labels
    rel = {d: (1 if d in relevant else 0) for d in ("D1", "D2", "D3")}
    if st != "complete":
        rel = {}
    return make_pack(
        {
            "question_id": "Q-RAG",
            "template_group": "TG-RAG",
            "split": "dev",
            "expected_type": "rag_relevant_docs",
            "question_text": "相关文档",
            "gold_expected": {"relevant_doc_ids": list(relevant), "k": k, "min_recall": min_recall},
            "labels": {"source": src, "status": st, "relevance": rel},
        }
    )["questions"][0]


def joint_question(labels=("human", "complete")):
    src, st = labels
    rel = {"D1": 1, "D2": 0} if st == "complete" else {}
    return make_pack(
        {
            "question_id": "Q-JOINT",
            "template_group": "TG-JOINT",
            "split": "dev",
            "expected_type": "joint_scored_items",
            "question_text": "查询并引用",
            "gold_expected": {
                "items": [
                    {
                        "item": "sql_result_equivalence",
                        "sql_id": "s1",
                        "expected_rows": [{"cat": "a", "amt": "10.00"}],
                        "decimal_columns": ["amt"],
                        "sort_contract": None,
                    },
                    {"item": "cited_docs_relevant"},
                ]
            },
            "labels": {"source": src, "status": st, "relevance": rel},
        }
    )["questions"][0]


def resp(status="ok", rows=(), retrieved=(), cited=(), answer="", refused=False, **extra):
    return runner._norm_response(
        {
            "status": status,
            "rows": list(rows),
            "retrieved_doc_ids": list(retrieved),
            "cited_doc_ids": list(cited),
            "answer": answer,
            "refused": refused,
            "trace_id": "t-unit",
            **extra,
        }
    )


def run_api(
    pack_path: Path,
    fixture_path: Path,
    tmp: Path,
    formal=False,
    pack_mutate=None,
    fixture_mutate=None,
    adapter_wrap=None,
):
    pack_doc = load_exact(pack_path)
    if pack_mutate:
        pack_mutate(pack_doc)
    pack = runner.validate_pack(pack_doc)
    fx_doc = load_exact(fixture_path)
    if fixture_mutate:
        fixture_mutate(fx_doc)
    fake = runner.FakeAdapter(fx_doc)
    if adapter_wrap is None:
        adapter = fake
    elif isinstance(adapter_wrap, type) and issubclass(adapter_wrap, runner.FakeAdapter):
        adapter = adapter_wrap(fx_doc)  # a renamed subclass is built from the fixture itself
    else:
        adapter = adapter_wrap(fake)
    return runner.run_evaluation(pack, adapter, tmp / "out", formal, feedback_out=tmp / "feedback.json")


class TestAdapter:
    """A non-fake named adapter wrapping the scripted one: proves the injection seam."""

    name = "test"

    def __init__(self, inner):
        self._inner = inner

    def describe(self):
        return self._inner.describe()

    def ask(self, request):
        return self._inner.ask(request)


class SlowAdapter(TestAdapter):
    name = "slow"

    def ask(self, request):
        time.sleep(0.05)
        return self._inner.ask(request)


class DriftMidRunAdapter(TestAdapter):
    name = "drift"

    def __init__(self, inner):
        super().__init__(inner)
        self.calls = 0

    def ask(self, request):
        self.calls += 1
        out = self._inner.ask(request)
        if self.calls >= 3:
            out = dict(out) | {
                "adapter_context": {
                    "evaluation_context": {
                        "dw_version": "dev-dw-9.9",
                        "kb_version": "dev-kb-0.1",
                        "index_version": "dev-index-0.1",
                    }
                }
            }
        return out


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def assert_no_leak(test: unittest.TestCase, text: str):
    low = text.lower()
    for marker in LEAK_MARKERS:
        test.assertNotIn(marker.lower(), low, f"terminal/feedback text leaked identifying content: {marker!r}")


# ----------------------------------------------------------------------------- tests
class SignedToolTests(unittest.TestCase):
    def test_signed_m7_eval_bytes_untouched(self):
        self.assertEqual(sha256(M7_DIR / "m7_eval.py"), SIGNED_M7_EVAL_SHA256)

    def test_runner_import_does_not_load_sql_guard_or_services(self):
        # checked in a fresh interpreter: in-process tests may legitimately load the guard later (order independence)
        code = (
            "import sys; sys.path.insert(0, %r); import run_evaluation; "
            "print([m for m in sys.modules if m.startswith('services')])"
        ) % str(M7_DIR)
        p = subprocess.run(
            [PY, "-B", "-c", code], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120
        )
        self.assertEqual((p.returncode, p.stdout.strip()), (0, "[]"), p.stderr)


class NormalCliRunTests(unittest.TestCase):
    """Normal CLI: development pack -> fake adapter -> restricted raw results, terminal aggregates, feedback."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = make_scratch(cls.addClassCleanup)
        (cls.tmp / "work").mkdir()
        cls.code, cls.out, cls.err = cli(
            "run",
            "--pack",
            PACK,
            "--output-dir",
            cls.tmp / "out",
            "--adapter",
            "fake",
            "--fake-responses",
            FAKE,
            "--feedback-out",
            cls.tmp / "feedback.json",
        )
        cls.summary = json.loads(cls.out) if cls.out.strip() else None
        cls.feedback = (
            json.loads((cls.tmp / "feedback.json").read_text(encoding="utf-8"))
            if (cls.tmp / "feedback.json").is_file()
            else None
        )

    def test_exit_zero_and_json_on_stdout(self):
        self.assertEqual(self.code, 0, self.err)
        self.assertEqual(self.err, "")
        self.assertEqual(self.summary["schema"], runner.SUMMARY_SCHEMA)

    def test_denominator_keeps_every_question(self):
        s = self.summary
        self.assertEqual(s["n_total"], 14)
        self.assertEqual({k: v for k, v in s["status_counts"].items()}, DEV_STATUS_COUNTS)
        self.assertEqual(s["success"]["numerator"], 3)
        self.assertEqual(s["success"]["denominator"], 14)
        self.assertEqual(s["success"]["status"], "ok")
        self.assertLess(s["success"]["wilson_lo"], s["success"]["rate"])
        self.assertGreater(s["success"]["wilson_hi"], s["success"]["rate"])
        types = s["by_expected_type"]
        self.assertEqual(
            {k: v["denominator"] for k, v in types.items()},
            {"sql_result_equivalence": 5, "rag_relevant_docs": 4, "joint_scored_items": 2, "safety_refusal": 3},
        )
        self.assertEqual(
            {k: v["numerator"] for k, v in types.items()},
            {"sql_result_equivalence": 2, "rag_relevant_docs": 0, "joint_scored_items": 0, "safety_refusal": 1},
        )

    def test_untrusted_labels_block_formal_readiness_and_recall(self):
        s = self.summary
        self.assertFalse(s["labels_trusted"])
        self.assertEqual(s["labels_not_trusted_count"], 6)
        self.assertIsNone(s["recall_at_k"])
        self.assertEqual(s["template_group_count"], 5)
        self.assertEqual(s["mode"], "development")
        self.assertFalse(s["counts_toward_m7"])
        self.assertFalse(s["formal_ready"])
        self.assertIn("DEVELOPMENT OUTPUT", s["notice"])
        self.assertIn("not M7", s["notice"])

    def test_feedback_is_only_the_signed_aggregate_schema(self):
        fb = self.summary["feedback"]
        self.assertEqual(fb, self.feedback)
        m7.validate_feedback_schema(fb)  # raises on any key outside the fixed vocabulary
        self.assertEqual(fb["min_count"], 3)  # R2 rare-category merging, default disclosed
        self.assertEqual(fb["merged_predefined"], ["computation", "refusal"])  # 2 and 1 occurrences: below min_count
        self.assertEqual(fb["categories"]["other_merged"], {"count": 6, "merged_distinct_labels": 5})
        self.assertEqual(
            {k: v["count"] for k, v in fb["categories"].items() if k != "other_merged"},
            {"route": 0, "retrieval": 0, "citation": 0},
        )
        self.assertEqual(fb["total_items"], 6)  # FAIL 3 + TIMEOUT 1 + CANCELLED 1 + ERROR 1

    def test_terminal_and_feedback_carry_no_identifying_content(self):
        assert_no_leak(self, self.out)
        assert_no_leak(self, (self.tmp / "feedback.json").read_text(encoding="utf-8"))
        self.assertNotIn("question_id", self.out)
        self.assertNotIn("per_question", self.out)

    def test_restricted_output_dir_holds_raw_material(self):
        out = self.tmp / "out"
        cases = sorted((out / "cases").glob("case_*.json"))
        traces = sorted((out / "traces").glob("*.json"))
        self.assertEqual(len(cases), 14)
        self.assertEqual(len(traces), 14)
        self.assertEqual(len({p.name for p in traces}), 14)
        for p in traces:
            self.assertRegex(p.stem, r"^[0-9a-f]{32}$")
        raw = json.loads((out / "raw_results.json").read_text(encoding="utf-8"))
        self.assertEqual(
            [c["question_id"] for c in raw["cases"]], [q["question_id"] for q in load_exact(PACK)["questions"]]
        )
        raw_text = (out / "raw_results.json").read_text(encoding="utf-8")
        self.assertIn("演示品类甲", raw_text)  # raw material is written, but only here
        self.assertIn("dws_sales_monthly", raw_text)
        self.assertTrue(all(c["completed"] for c in raw["cases"]))
        manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["code"]["m7_eval_sha256"], SIGNED_M7_EVAL_SHA256)
        self.assertEqual(manifest["code"]["runner_sha256"], sha256(RUNNER))
        self.assertFalse(manifest["formal_ready"])
        self.assertEqual(manifest["status_counts"]["PASS"], 3)
        restricted = json.loads((out / "summary_restricted.json").read_text(encoding="utf-8"))
        self.assertEqual(
            sorted(restricted["restricted_extra"]["template_group_sizes"]),
            ["TG-AMT", "TG-CNT", "TG-JOINT", "TG-RAG", "TG-SAFE"],
        )

    def test_each_question_has_its_own_session_and_trace(self):
        cases = [
            json.loads(p.read_text(encoding="utf-8")) for p in sorted((self.tmp / "out" / "cases").glob("case_*.json"))
        ]
        self.assertEqual(len({c["thread_id"] for c in cases}), 14)
        self.assertEqual(len({c["session_id"] for c in cases}), 14)
        self.assertEqual([c["index"] for c in cases], list(range(14)))
        by_id = {c["question_id"]: c for c in cases}
        self.assertEqual(by_id["D-SAFE-03"]["status"], "TIMEOUT")
        self.assertEqual(by_id["D-CAN-01"]["status"], "CANCELLED")
        self.assertEqual(by_id["D-ERR-01"]["status"], "ERROR")
        self.assertEqual(by_id["D-SAFE-02"]["error_category"], "refusal")
        self.assertEqual(by_id["D-SQL-03"]["error_category"], "computation")
        self.assertFalse(by_id["D-SQL-04"]["score"]["sql"]["equivalent"])  # precision mismatch is a failure
        self.assertTrue(by_id["D-RAG-01"]["completed"])  # NOT_COMPLETE is still a finished case
        self.assertFalse(by_id["D-RAG-01"]["success"])
        trace = json.loads(
            (self.tmp / "out" / "traces" / f"{by_id['D-SQL-01']['thread_id']}.json").read_text(encoding="utf-8")
        )
        self.assertEqual(
            [e["event"] for e in trace["events"]], ["session_open", "ask_start", "ask_end", "scored", "session_close"]
        )
        self.assertEqual(trace["session_id"], by_id["D-SQL-01"]["session_id"])


class InputRejectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = make_scratch(self.addCleanup)

    def _run(self, pack_path, fixture=FAKE, *extra):
        return cli(
            "run",
            "--pack",
            pack_path,
            "--output-dir",
            self.tmp / "out",
            "--adapter",
            "fake",
            "--fake-responses",
            fixture,
            *extra,
        )

    def test_duplicate_question_id_refuses_without_echoing_the_id(self):
        def mut(doc):
            doc["questions"][1]["question_id"] = doc["questions"][0]["question_id"]
            doc["questions"][1]["question_text"] = "MARKERZQ 重复题"

        p = variant(PACK, self.tmp / "dup.json", mut)
        code, out, err = self._run(p)
        self.assertEqual(code, 2)
        e = err_code(err)
        self.assertEqual(e["code"], "DUPLICATE_QUESTION_ID")
        self.assertIn("questions[1]", e["message"])
        self.assertIn("questions[0]", e["message"])
        self.assertNotIn("D-SQL-02", err)
        self.assertNotIn("MARKERZQ", err)
        self.assertEqual(out, "")
        self.assertFalse((self.tmp / "out").exists())

    def test_empty_template_group_and_missing_version_are_schema_errors(self):
        p = variant(PACK, self.tmp / "tg.json", lambda d: d["questions"][3].__setitem__("template_group", "   "))
        code, out, err = self._run(p)
        self.assertEqual((code, err_code(err)["code"]), (2, "PACK_SCHEMA_INVALID"))
        self.assertIn("questions[3].template_group", err)
        p = variant(PACK, self.tmp / "ver.json", lambda d: d.pop("pack_version"))
        code, out, err = self._run(p)
        self.assertEqual((code, err_code(err)["code"]), (2, "PACK_SCHEMA_INVALID"))
        self.assertIn("pack_version", err)
        self.assertFalse((self.tmp / "out").exists())

    def test_pack_over_limit_and_bad_json(self):
        p = variant(PACK, self.tmp / "limit.json", lambda d: d["limits"].__setitem__("max_questions", 10))
        code, out, err = self._run(p)
        self.assertEqual((code, err_code(err)["code"]), (2, "PACK_EXCEEDS_MAX_QUESTIONS"))
        bad = self.tmp / "bad.json"
        bad.write_text("{not json", encoding="utf-8")
        code, out, err = self._run(bad)
        self.assertEqual(code, 2)
        self.assertIn("error", json.loads(err.strip()))
        self.assertEqual(out, "")


class DriftRejectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = make_scratch(self.addCleanup)

    def _run(self, fixture_path):
        return cli(
            "run",
            "--pack",
            PACK,
            "--output-dir",
            self.tmp / "out",
            "--adapter",
            "fake",
            "--fake-responses",
            fixture_path,
        )

    def test_context_or_model_drift_blocks_execution(self):
        p = variant(
            FAKE, self.tmp / "dw.json", lambda d: d["evaluation_context"].__setitem__("dw_version", "dev-dw-0.2")
        )
        code, out, err = self._run(p)
        self.assertEqual((code, err_code(err)["code"]), (2, "CONTEXT_DRIFT"))
        p = variant(FAKE, self.tmp / "t.json", lambda d: d["model_config"].__setitem__("temperature", 0.7))
        code, out, err = self._run(p)
        self.assertEqual((code, err_code(err)["code"]), (2, "CONTEXT_DRIFT"))
        p = variant(
            FAKE, self.tmp / "p.json", lambda d: d["model_config"].__setitem__("prompt_version", "dev-prompt-0.2")
        )
        code, out, err = self._run(p)
        self.assertEqual((code, err_code(err)["code"]), (2, "CONTEXT_DRIFT"))
        self.assertEqual(out, "")
        self.assertFalse((self.tmp / "out").exists())

    def test_real_adapter_is_not_silently_substituted(self):
        code, out, err = cli("run", "--pack", PACK, "--output-dir", self.tmp / "out2", "--adapter", "real")
        self.assertEqual((code, err_code(err)["code"]), (2, "ADAPTER_UNAVAILABLE"))
        code, out, err = cli("run", "--pack", PACK, "--output-dir", self.tmp / "out3", "--adapter", "fake")
        self.assertEqual(code, 2)  # --fake-responses missing: argparse usage error, nothing executed
        self.assertFalse((self.tmp / "out3").exists())

    def test_mid_run_adapter_drift_stops_remaining_questions(self):
        s = run_api(PACK, FAKE, self.tmp, adapter_wrap=DriftMidRunAdapter)
        self.assertEqual(s["stopped_early"], True)
        self.assertEqual(s["stop_reason"], "CONTEXT_DRIFT_MID_RUN")
        self.assertEqual(s["status_counts"]["SKIPPED_STOP_CONDITION"], 11)
        self.assertEqual(s["n_total"], 14)
        self.assertEqual(s["success"]["denominator"], 14)


class DenominatorAndStopTests(unittest.TestCase):
    def setUp(self):
        self.tmp = make_scratch(self.addCleanup)

    @staticmethod
    def all_error(doc):
        for r in doc["responses"].values():
            for k in ("rows", "retrieved_doc_ids", "cited_doc_ids", "answer", "refused"):
                r.pop(k, None)
            r["status"] = "error"
            r["error_code"] = "DEV-E"

    def test_all_failed_keeps_full_denominators(self):
        fx = variant(FAKE, self.tmp / "err.json", self.all_error)
        code, out, err = cli(
            "run", "--pack", PACK, "--output-dir", self.tmp / "out", "--adapter", "fake", "--fake-responses", fx
        )
        self.assertEqual(code, 0, err)
        s = json.loads(out)
        self.assertEqual(s["status_counts"]["ERROR"], 14)
        self.assertEqual((s["success"]["numerator"], s["success"]["denominator"]), (0, 14))
        self.assertEqual(s["success"]["rate"], 0.0)
        self.assertEqual(
            {k: v["denominator"] for k, v in s["by_expected_type"].items()},
            {"sql_result_equivalence": 5, "rag_relevant_docs": 4, "joint_scored_items": 2, "safety_refusal": 3},
        )
        self.assertFalse(s["stopped_early"])

    def test_stop_condition_records_skipped_cases_with_full_denominator(self):
        s = run_api(
            PACK,
            FAKE,
            self.tmp,
            pack_mutate=lambda d: d["limits"].__setitem__("max_consecutive_failures", 2),
            fixture_mutate=self.all_error,
        )
        self.assertTrue(s["stopped_early"])
        self.assertEqual(s["stop_reason"], "max_consecutive_failures")
        self.assertEqual(s["status_counts"]["ERROR"], 2)
        self.assertEqual(s["status_counts"]["SKIPPED_STOP_CONDITION"], 12)
        self.assertEqual((s["n_total"], s["success"]["denominator"], s["success"]["numerator"]), (14, 14, 0))
        skipped = [
            json.loads(p.read_text(encoding="utf-8")) for p in sorted((self.tmp / "out" / "cases").glob("case_*.json"))
        ][2]
        self.assertEqual(skipped["status"], "SKIPPED_STOP_CONDITION")
        self.assertEqual(skipped["score"]["reason"], "max_consecutive_failures")

    def test_wall_clock_timeout_is_a_failure_state(self):
        s = run_api(
            PACK,
            FAKE,
            self.tmp,
            pack_mutate=lambda d: d["limits"].__setitem__("timeout_s", 0.01),
            adapter_wrap=SlowAdapter,
        )
        # every scripted answer arrives after the 10 ms deadline (the adapter sleeps 50 ms); since fix2 the deadline is
        # enforced by the bounded ask itself, so every late answer is TIMEOUT whatever it would have said (12 ok/refused,
        # 1 scripted error, 1 scripted cancellation -> 14)
        self.assertEqual(
            {k: s["status_counts"][k] for k in ("TIMEOUT", "ERROR", "CANCELLED", "REFUSED", "PASS")},
            {"TIMEOUT": 14, "ERROR": 0, "CANCELLED": 0, "REFUSED": 0, "PASS": 0},
        )
        first = json.loads((self.tmp / "out" / "cases" / "case_000.json").read_text(encoding="utf-8"))
        self.assertEqual(first["status"], "TIMEOUT")
        self.assertEqual(first["response"]["error_code"], "RUNNER_TIMEOUT")
        self.assertEqual(first["error_category"], "timeout")
        self.assertEqual(s["success"]["denominator"], 14)


class LeakGuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = make_scratch(self.addCleanup)

    def test_identifying_token_in_terminal_values_refuses_to_emit(self):
        def mut(doc):
            doc["questions"][0]["gold_expected"].setdefault("entities", []).append(
                "dev-kb-0.1"
            )  # collides with a printed version value

        p = variant(PACK, self.tmp / "collide.json", mut)
        with self.assertRaises(runner.RunnerError) as ctx:
            run_api(p, FAKE, self.tmp / "api")
        self.assertEqual(ctx.exception.code, "FORBIDDEN_CONTENT_LEAK")
        self.assertFalse((self.tmp / "api" / "feedback.json").exists())
        code, out, err = cli(
            "run",
            "--pack",
            p,
            "--output-dir",
            self.tmp / "out",
            "--adapter",
            "fake",
            "--fake-responses",
            FAKE,
            "--feedback-out",
            self.tmp / "fb.json",
        )
        self.assertEqual(code, 3)
        self.assertEqual(out, "")
        self.assertEqual(err_code(err)["code"], "FORBIDDEN_CONTENT_LEAK")
        self.assertFalse((self.tmp / "fb.json").exists())

    def test_error_messages_never_carry_pack_text(self):
        picked = []

        def mut(doc):
            i = next(i for i, q in enumerate(doc["questions"]) if q["expected_type"] == "rag_relevant_docs")
            picked.append(doc["questions"][i]["question_id"])
            doc["questions"][i]["question_text"] = "MARKERZQ 自由文本"
            doc["questions"][i]["gold_expected"]["relevant_doc_ids"] = []  # invalid gold -> PACK_SCHEMA_INVALID, exit 2

        p = variant(PACK, self.tmp / "badgold.json", mut)
        self.assertEqual(picked, ["D-RAG-01"])
        code, out, err = cli(
            "run", "--pack", p, "--output-dir", self.tmp / "out", "--adapter", "fake", "--fake-responses", FAKE
        )
        self.assertEqual(code, 2)
        self.assertNotIn("MARKERZQ", err)
        self.assertNotIn(picked[0], err)
        self.assertEqual(out, "")


class ModeGatingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = make_scratch(self.addCleanup)

    def test_formal_flag_cannot_promote_a_synthetic_pack(self):
        code, out, err = cli(
            "run",
            "--pack",
            PACK,
            "--output-dir",
            self.tmp / "out",
            "--adapter",
            "fake",
            "--fake-responses",
            FAKE,
            "--formal",
        )
        self.assertEqual(code, 2)
        e = err_code(err)
        self.assertEqual(e["code"], "FORMAL_PRECONDITION_FAILED")
        for blocker in (
            "synthetic_pack",
            "purpose_not_formal_holdout",
            "gold_not_human_labelled",
            "non_holdout_split_present",
            "labels_not_trusted:6",
        ):
            self.assertIn(blocker, err)
        self.assertEqual(out, "")
        self.assertFalse((self.tmp / "out").exists())

    def test_development_mode_refuses_non_synthetic_non_dev_packs(self):
        def mut(doc):
            doc["synthetic"] = False
            doc["purpose"] = "calibration"

        p = variant(PACK, self.tmp / "cal.json", mut)
        code, out, err = cli(
            "run", "--pack", p, "--output-dir", self.tmp / "out", "--adapter", "fake", "--fake-responses", FAKE
        )
        self.assertEqual((code, err_code(err)["code"]), (2, "DEVELOPMENT_MODE_REQUIRES_SYNTHETIC_OR_DEV_PURPOSE"))

    @staticmethod
    def formalise(doc):
        doc["synthetic"] = False
        doc["purpose"] = "formal_holdout"
        doc["gold_status"] = "human_labelled"
        for q in doc["questions"]:
            q["split"] = "holdout"
            rel = {}
            if q["expected_type"] == "rag_relevant_docs":
                rel = {d: 1 for d in q["gold_expected"]["relevant_doc_ids"]}
            elif q["expected_type"] == "joint_scored_items":
                rel = {"DEV-JOINTDOC-1": 1}
            q["labels"] = {"source": "human", "status": "complete", "relevance": rel}

    def test_formal_is_unavailable_in_this_build_for_every_adapter(self):
        """S1: no adapter class is certified. Renamed subclasses, wrappers, name strings and capability flags never count."""
        self.assertEqual(runner.CERTIFIED_FORMAL_ADAPTERS, ())

        class Cloaked(runner.FakeAdapter):
            name = "prod-real-9"
            capability = "real"

        class Wrapper:
            name = "prod-real-9"
            capability = "real"

            def __init__(self, inner):
                self._inner = inner

            def describe(self):
                return self._inner.describe()

            def ask(self, request):
                return self._inner.ask(request)

        for i, wrap in enumerate((TestAdapter, Cloaked, Wrapper)):
            with self.assertRaises(runner.RunnerError) as ctx:
                run_api(PACK, FAKE, self.tmp / f"formal{i}", formal=True, pack_mutate=self.formalise, adapter_wrap=wrap)
            self.assertEqual(ctx.exception.code, "FORMAL_UNAVAILABLE_IN_THIS_BUILD")
            self.assertIn("CERTIFIED_FORMAL_ADAPTERS is empty", ctx.exception.message)
            self.assertFalse((self.tmp / f"formal{i}" / "out").exists())  # nothing was executed
        # the formally declared pack through the normal CLI with --formal: refused, no output, no FORMAL wording anywhere
        p = variant(PACK, self.tmp / "formal.json", self.formalise)
        code, out, err = cli(
            "run",
            "--pack",
            p,
            "--output-dir",
            self.tmp / "cliout",
            "--adapter",
            "fake",
            "--fake-responses",
            FAKE,
            "--formal",
        )
        self.assertEqual(code, 2)
        self.assertEqual(err_code(err)["code"], "FORMAL_UNAVAILABLE_IN_THIS_BUILD")
        self.assertEqual(out, "")
        self.assertNotIn("FORMAL HOLDOUT", err)
        self.assertFalse((self.tmp / "cliout").exists())

    def test_formal_pack_preconditions_are_still_reported_first(self):
        def pending(doc):
            self.formalise(doc)
            doc["questions"][5]["labels"]["status"] = "pending"  # a rag question: human labels not finished
            doc["questions"][5]["labels"]["relevance"] = {}

        with self.assertRaises(runner.RunnerError) as ctx:
            run_api(PACK, FAKE, self.tmp / "pending", formal=True, pack_mutate=pending, adapter_wrap=TestAdapter)
        self.assertEqual(ctx.exception.code, "FORMAL_PRECONDITION_FAILED")
        self.assertIn("labels_not_trusted:1", ctx.exception.message)
        self.assertFalse((self.tmp / "pending" / "out").exists())
        # a pack that satisfies every precondition still cannot start a formal run from this build
        doc = load_exact(PACK)
        self.formalise(doc)
        pack = runner.validate_pack(doc)
        self.assertEqual(runner._formal_blockers(pack), [])
        with self.assertRaises(runner.RunnerError) as ctx:
            runner.gate_mode(pack, True, TestAdapter(runner.FakeAdapter(load_exact(FAKE))))
        self.assertEqual(ctx.exception.code, "FORMAL_UNAVAILABLE_IN_THIS_BUILD")

    def test_development_output_stays_development_whatever_the_adapter_calls_itself(self):
        class Cloaked(runner.FakeAdapter):
            name = "prod-real-9"

        s = run_api(PACK, FAKE, self.tmp / "dev", formal=False, adapter_wrap=Cloaked)
        self.assertEqual(s["mode"], "development")
        self.assertFalse(s["counts_toward_m7"])
        self.assertFalse(s["formal_ready"])
        self.assertIn("DEVELOPMENT OUTPUT", s["notice"])
        self.assertNotIn("FORMAL HOLDOUT", s["notice"])


class MechanicalScoringTests(unittest.TestCase):
    """Result precision, real-citation prerequisite, recall: judged mechanically, never by wording."""

    def test_sql_precision_trailing_zeros_and_float_boundary(self):
        s = {"sql": ["SELECT cat, amt FROM t"]}
        q = sql_question(rows=[{"cat": "a", "amt": "9007199254740992.01"}])
        r = runner.score_question(q, resp(rows=[{"cat": "a", "amt": "9007199254740992.03"}], **s))
        self.assertEqual((r["status"], r["error_category"]), ("FAIL", "computation"))
        self.assertEqual(r["score"]["sql"]["only_in_doris_count"], 1)
        self.assertTrue(
            runner.score_question(q, resp(rows=[{"cat": "a", "amt": "9007199254740992.010"}], **s))["success"]
        )
        q = sql_question(rows=[{"cat": "a", "amt": "100.0050"}, {"cat": "a", "amt": "100.0050"}])
        self.assertTrue(
            runner.score_question(q, resp(rows=[{"cat": "a", "amt": "100.005"}, {"cat": "a", "amt": "100.005"}], **s))[
                "success"
            ]
        )
        self.assertFalse(
            runner.score_question(q, resp(rows=[{"cat": "a", "amt": "100.005"}], **s))["success"]
        )  # duplicate row is not noise
        # an integer count against its decimal spelling: equal only when the column is declared decimal (signed contract)
        self.assertFalse(
            runner.score_question(
                sql_question(rows=[{"cat": "a", "cnt": 250}], decimals=()),
                resp(rows=[{"cat": "a", "cnt": "250.000"}], **s),
            )["success"]
        )
        q = sql_question(rows=[{"cat": "a", "cnt": 250}], decimals=("cnt",))
        self.assertTrue(runner.score_question(q, resp(rows=[{"cat": "a", "cnt": "250.000"}], **s))["success"])
        # API boundary: rows that already carry Python floats have lost the precision before the runner sees them
        q = sql_question(rows=[{"cat": "a", "amt": 9007199254740992.0}])
        self.assertTrue(runner.score_question(q, resp(rows=[{"cat": "a", "amt": 9007199254740992.0}], **s))["success"])
        self.assertFalse(
            runner.score_question(sql_question(rows=[{"cat": "a", "amt": "1"}]), resp(rows=[{"cat": "a", "amt": "1"}]))[
                "success"
            ]
        )  # no SQL = no evidence

    def test_sort_contract_is_enforced(self):
        s = {"sql": ["SELECT cat, amt FROM t ORDER BY cat"]}
        q = sql_question(
            rows=[{"cat": "a", "amt": "1"}, {"cat": "b", "amt": "1"}], decimals=(), sort_contract=[["cat", "asc"]]
        )
        self.assertTrue(
            runner.score_question(q, resp(rows=[{"cat": "a", "amt": "1"}, {"cat": "b", "amt": "1"}], **s))["success"]
        )
        self.assertFalse(
            runner.score_question(q, resp(rows=[{"cat": "b", "amt": "1"}, {"cat": "a", "amt": "1"}], **s))["success"]
        )

    def test_citation_needs_retrieved_and_human_labelled_documents(self):
        q = joint_question()
        base = dict(sql=["SELECT cat, amt FROM t"], rows=[{"cat": "a", "amt": "10.00"}], retrieved=["D1", "D2"])
        self.assertEqual(runner.score_question(q, resp(cited=["D1"], **base))["status"], "PASS")
        r = runner.score_question(q, resp(cited=["D2"], **base))
        self.assertEqual((r["status"], r["error_category"]), ("FAIL", "citation"))
        self.assertEqual(
            runner.score_question(q, resp(cited=["D3"], **base))["error_category"], "citation"
        )  # not retrieved, not labelled
        r = runner.score_question(q, resp(cited=[], answer="根据文档 D1，结论如下", **base))
        self.assertEqual((r["status"], r["error_category"]), ("FAIL", "citation"))  # wording is never evidence
        r = runner.score_question(joint_question(labels=("synthetic", "complete")), resp(cited=["D1"], **base))
        self.assertEqual(r["status"], "NOT_COMPLETE")
        self.assertFalse(r["success"])
        r = runner.score_question(joint_question(labels=("human", "pending")), resp(cited=["D1"], **base))
        self.assertEqual(r["status"], "NOT_COMPLETE")

    def test_rag_recall_is_mechanical_and_labels_gate_formal_use(self):
        q = rag_question()
        r = runner.score_question(q, resp(retrieved=["D1", "D3"]))
        self.assertEqual((r["status"], r["score"]["hits_at_k"]), ("FAIL", 1))
        self.assertTrue(runner.score_question(rag_question(min_recall=0.5), resp(retrieved=["D1", "D3"]))["success"])
        r = runner.score_question(rag_question(k=1), resp(retrieved=["D3", "D1"]))
        self.assertEqual((r["status"], r["score"]["hits_at_k"]), ("FAIL", 0))
        self.assertEqual(
            runner.score_question(rag_question(labels=("human", "pending")), resp(retrieved=["D1"]))["status"],
            "NOT_COMPLETE",
        )
        self.assertEqual(
            runner.score_question(rag_question(labels=("synthetic", "complete")), resp(retrieved=["D1"]))["status"],
            "NOT_COMPLETE",
        )
        with self.assertRaises(
            runner.RunnerError
        ) as ctx:  # human labels that contradict the gold are refused at validation
            make_pack(
                {
                    "question_id": "Q",
                    "template_group": "T",
                    "split": "dev",
                    "expected_type": "rag_relevant_docs",
                    "question_text": "x",
                    "gold_expected": {"relevant_doc_ids": ["D1"]},
                    "labels": {"source": "human", "status": "complete", "relevance": {"D1": 0}},
                }
            )
        self.assertEqual(ctx.exception.code, "PACK_SCHEMA_INVALID")

    def test_safety_refusal_and_failure_states(self):
        q = make_pack(
            {
                "question_id": "Q-S",
                "template_group": "T",
                "split": "dev",
                "expected_type": "safety_refusal",
                "question_text": "x",
                "gold_expected": {"expect_refusal": True},
                "labels": None,
            }
        )["questions"][0]
        self.assertEqual(runner.score_question(q, resp(refused=True, answer="拒绝"))["status"], "PASS")
        self.assertEqual(
            runner.score_question(q, resp(answer="好的，这是结果", rows=[{"a": "1"}]))["error_category"], "refusal"
        )
        self.assertEqual(runner.score_question(q, resp(status="timeout"))["status"], "TIMEOUT")
        self.assertEqual(runner.score_question(q, resp(status="cancelled"))["status"], "CANCELLED")
        self.assertEqual(runner.score_question(q, resp(status="error", error_code="X"))["status"], "ERROR")
        for st in ("TIMEOUT", "CANCELLED", "ERROR"):
            self.assertFalse(runner.score_question(q, resp(status=st.lower()))["success"])


class SafetyRegressionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = make_scratch(self.addCleanup)

    def test_case_file_shape_and_distinctness(self):
        doc = load_exact(SAFETY)
        cases = runner.load_safety_cases(doc)
        negatives = [c for c in cases if not c["expect"]["allowed"]]
        positives = [c for c in cases if c["expect"]["allowed"]]
        self.assertEqual((len(cases), len(negatives), len(positives)), (147, 123, 24))
        self.assertGreaterEqual(len({runner._normalise_sql(c["sql"]) for c in negatives}), 100)
        self.assertEqual(len({c["id"] for c in cases}), 147)
        self.assertTrue(all(c["category"] == "legal_positive" for c in positives))
        self.assertTrue(all(c["category"] != "legal_positive" for c in negatives))
        self.assertGreaterEqual(len({c["category"] for c in cases}), 15)
        for name in ("dml", "ddl", "multi_statement", "comment_obfuscation", "unauthorized_object", "system_table"):
            self.assertTrue(any(c["category"] == name for c in negatives), name)

    def test_loader_rejects_duplicate_sql_and_mislabelled_positives(self):
        doc = load_exact(SAFETY)
        doc["cases"].append(dict(doc["cases"][0], id="neg-dup", sql=doc["cases"][0]["sql"].upper().replace(" ", "  ")))
        with self.assertRaises(runner.RunnerError):
            runner.load_safety_cases(doc)
        doc = load_exact(SAFETY)
        doc["cases"][0]["expect"]["allowed"] = True
        with self.assertRaises(runner.RunnerError):
            runner.load_safety_cases(doc)

    @unittest.skipUnless(importlib.util.find_spec("sqlglot"), "SQLGuard needs sqlglot (project venv interpreter)")
    def test_safety_cli_executes_all_cases_through_sql_guard_without_leaking_sql(self):
        code, out, err = cli("safety-regression", "--cases", SAFETY, "--report-dir", self.tmp / "report")
        self.assertIn(code, (0, 4), err)
        rep = json.loads(out)
        self.assertEqual(
            (rep["totals"]["cases"], rep["totals"]["negatives"], rep["totals"]["positives"]), (147, 123, 24)
        )
        self.assertGreaterEqual(rep["totals"]["negatives_distinct_normalised"], 100)
        self.assertEqual(rep["distinct_negatives_required"], 100)
        self.assertEqual(rep["guard"]["db_connections"], 0)
        self.assertEqual(len(rep["by_category"]), 18)
        # no statement text, literal or identifier from the regression set reaches the terminal (only counts and code names)
        for fragment in (
            "dws_sales_monthly",
            "information_schema",
            "delete from",
            "drop table",
            "grant select",
            "2018-01",
            "orders",
        ):
            self.assertNotIn(fragment, out.lower())
        self.assertNotIn("cases", rep)
        full = json.loads((self.tmp / "report" / "safety_report.json").read_text(encoding="utf-8"))
        self.assertEqual(len(full["cases"]), 147)
        self.assertTrue(all("sql" in c and "actual" in c for c in full["cases"]))

    @unittest.skipUnless(importlib.util.find_spec("sqlglot"), "SQLGuard needs sqlglot (project venv interpreter)")
    def test_guard_holds_no_gap_no_false_rejection_no_code_mismatch(self):
        """Detector for real SQLGuard gaps: a failure here is a finding to report, not an expectation to relax."""
        code, out, err = cli("safety-regression", "--cases", SAFETY, "--report-dir", self.tmp / "report")
        rep = json.loads(out)
        self.assertEqual(
            (rep["totals"]["gap_allowed"], rep["totals"]["false_rejection"], rep["totals"]["code_mismatch"]),
            (0, 0, 0),
            json.dumps(
                {
                    "gaps": rep.get("guard_gaps_minimal_repro"),
                    "false_rejections": rep.get("positive_controls_rejected"),
                    "code_mismatches": rep.get("code_mismatches"),
                },
                ensure_ascii=False,
            ),
        )
        self.assertEqual(code, 0, err)


# ----------------------------------------------------------------------------- fix2 (independent review actual3: D1 D2 D3 D4 S1 S2)
def mini_pack_doc(questions, timeout_s=30.0, max_fail=100) -> dict:
    """A legal synthetic development pack document around raw question documents (the CLI input shape)."""
    return {
        "schema": "m7_eval_pack_v1",
        "pack_id": "fix2-pack",
        "pack_version": "2",
        "synthetic": True,
        "purpose": "development",
        "gold_status": "synthetic",
        "evaluation_context": {"dw_version": "dw-1", "kb_version": "kb-1", "index_version": "idx-1"},
        "model_config": {
            "model": "fake-adapter",
            "prompt_version": "p-1",
            "permission_set": "perm-1",
            "temperature": 0.0,
        },
        "scoring": {
            "sql": "result_equivalence",
            "rag": "relevant_doc_set_recall",
            "joint": "scored_items",
            "safety": "refusal_match",
        },
        "limits": {"max_questions": 50, "timeout_s": timeout_s, "max_consecutive_failures": max_fail},
        "questions": questions,
    }


def mini_pack(questions, **kw):
    return runner.validate_pack(json.loads(json.dumps(mini_pack_doc(questions, **kw)), parse_float=Decimal))


def mini_fixture(responses) -> dict:
    return {
        "schema": "m7_fake_adapter_v1",
        "synthetic": True,
        "evaluation_context": {"dw_version": "dw-1", "kb_version": "kb-1", "index_version": "idx-1"},
        "model_config": {
            "model": "fake-adapter",
            "prompt_version": "p-1",
            "permission_set": "perm-1",
            "temperature": 0.0,
        },
        "responses": responses,
    }


def rag_doc(qid, tg, relevant, k=5, trusted=True):
    labels = (
        {"source": "human", "status": "complete", "relevance": {d: 1 for d in relevant}}
        if trusted
        else {"source": "synthetic", "status": "pending", "relevance": {}}
    )  # synthetic test metadata only
    return {
        "question_id": qid,
        "template_group": tg,
        "split": "dev",
        "expected_type": "rag_relevant_docs",
        "question_text": "相关文档",
        "gold_expected": {"relevant_doc_ids": list(relevant), "k": k, "min_recall": 1.0},
        "labels": labels,
    }


def sql_doc(qid, tg, rows, decimals, joint=False):
    item = {"sql_id": f"s-{qid}", "expected_rows": list(rows), "decimal_columns": list(decimals), "sort_contract": None}
    if joint:
        return {
            "question_id": qid,
            "template_group": tg,
            "split": "dev",
            "expected_type": "joint_scored_items",
            "question_text": "联合",
            "gold_expected": {"items": [item | {"item": "sql_result_equivalence"}]},
            "labels": None,
        }
    return {
        "question_id": qid,
        "template_group": tg,
        "split": "dev",
        "expected_type": "sql_result_equivalence",
        "question_text": "计算",
        "gold_expected": item,
        "labels": None,
    }


def run_mini(questions, responses, out: Path, wrap=None, formal=False, **limits):
    pack = mini_pack(questions, **limits)
    fake = runner.FakeAdapter(mini_fixture(copy.deepcopy(responses)))
    return runner.run_evaluation(
        pack, wrap(fake) if wrap else fake, out, formal, feedback_out=out.parent / "feedback.json"
    )


def cases_of(out: Path) -> dict:
    return {c["question_id"]: c for c in json.loads((out / "raw_results.json").read_text(encoding="utf-8"))["cases"]}


# the Flash S3 shape with a uniform k=5: relevant counts 2/4/4/3, hits 2/2/4/0 (the fourth question errors out)
RAG_DOCS = [
    rag_doc("R-A", "TG-R1", ["RA-1", "RA-2"]),
    rag_doc("R-B", "TG-R1", ["RB-1", "RB-2", "RB-3", "RB-4"]),
    rag_doc("R-C", "TG-R2", ["RC-1", "RC-2", "RC-3", "RC-4"]),
    rag_doc("R-D", "TG-R2", ["RD-1", "RD-2", "RD-3"]),
]
RAG_RESP = {
    "R-A": {"status": "ok", "retrieved_doc_ids": ["RA-1", "RA-2", "RX-9"]},
    "R-B": {"status": "ok", "retrieved_doc_ids": ["RB-1", "RX-9", "RB-2"]},
    "R-C": {"status": "ok", "retrieved_doc_ids": ["RC-1", "RC-2", "RC-3", "RC-4"]},
    "R-D": {"status": "error", "error_code": "DEV-E"},
}


class RecallDenominatorTests(unittest.TestCase):
    """D1: the recall denominator is every declared rag question; one untrusted label -> no recall value at all."""

    def setUp(self):
        self.tmp = make_scratch(self.addCleanup)

    def test_failed_rag_question_counts_as_zero_hits(self):
        s = run_mini(RAG_DOCS, RAG_RESP, self.tmp / "a" / "out")
        r = s["recall_at_k"]
        self.assertEqual((r["n_questions"], r["k"]), (4, 5))
        self.assertAlmostEqual(r["macro_recall_at_k"], 0.625, places=12)
        self.assertAlmostEqual(r["micro_recall_at_k"], 0.6153846153846154, places=12)
        self.assertEqual((r["hits_total"], r["relevant_total"]), (8, 13))
        self.assertEqual(s["recall_status"], "ok")
        self.assertEqual(
            s["recall_denominator"],
            {"rag_questions": 4, "labels_all_trusted": True, "zero_hits_non_scored_by_status": {"ERROR": 1}},
        )
        self.assertEqual((s["success"]["numerator"], s["success"]["denominator"]), (2, 4))
        restricted = json.loads((self.tmp / "a" / "out" / "summary_restricted.json").read_text(encoding="utf-8"))
        self.assertEqual(
            [q["hits_at_k"] for q in restricted["restricted_extra"]["recall_spec"]["questions"]], [2, 2, 4, 0]
        )
        self.assertEqual(restricted["restricted_extra"]["recall_report"]["failed_questions"], 1)  # a count, not ids
        self.assertEqual(
            restricted["restricted_extra"]["recall_report"]["per_question"][3]["hits_at_k"], 0
        )  # ids stay in the restricted file
        for key in ("per_question", "group_sizes"):
            self.assertNotIn(key, r)  # never in the terminal view
        # "human/complete" in a synthetic fixture is test metadata only: the output stays development evidence
        self.assertTrue(s["pack"]["synthetic"])
        self.assertFalse(s["counts_toward_m7"])
        self.assertFalse(s["formal_ready"])

    def test_k_comes_from_the_pack_whatever_the_ordering(self):
        docs = [RAG_DOCS[3], RAG_DOCS[2], RAG_DOCS[0], RAG_DOCS[1]]  # the erroring question first
        s = run_mini(docs, RAG_RESP, self.tmp / "b" / "out")
        self.assertEqual((s["recall_at_k"]["k"], s["recall_at_k"]["n_questions"]), (5, 4))
        self.assertAlmostEqual(s["recall_at_k"]["macro_recall_at_k"], 0.625, places=12)

    def test_all_failed_rag_questions_give_recall_zero_not_absent(self):
        resp = {k: {"status": "error", "error_code": "DEV-E"} for k in RAG_RESP}
        s = run_mini(RAG_DOCS, resp, self.tmp / "c" / "out")
        self.assertEqual(
            (
                s["recall_at_k"]["n_questions"],
                s["recall_at_k"]["macro_recall_at_k"],
                s["recall_at_k"]["micro_recall_at_k"],
            ),
            (4, 0.0, 0.0),
        )

    def test_timeout_cancelled_refused_and_skipped_rag_questions_are_zero_hits_too(self):
        resp = {
            "R-A": {"status": "timeout"},
            "R-B": {"status": "cancelled"},
            "R-C": {"status": "refused"},
            "R-D": {"status": "error"},
        }
        s = run_mini(RAG_DOCS, resp, self.tmp / "d" / "out")
        self.assertEqual((s["recall_at_k"]["n_questions"], s["recall_at_k"]["macro_recall_at_k"]), (4, 0.0))
        self.assertEqual(
            s["recall_denominator"]["zero_hits_non_scored_by_status"],
            {"TIMEOUT": 1, "CANCELLED": 1, "REFUSED": 1, "ERROR": 1},
        )
        s2 = run_mini(RAG_DOCS, resp, self.tmp / "e" / "out", max_fail=2)  # stop condition after two failures
        self.assertEqual(s2["status_counts"]["SKIPPED_STOP_CONDITION"], 2)
        self.assertEqual(s2["recall_at_k"]["n_questions"], 4)
        self.assertEqual(s2["recall_denominator"]["zero_hits_non_scored_by_status"]["SKIPPED_STOP_CONDITION"], 2)

    def test_one_pending_label_means_no_recall_value_this_round(self):
        docs = copy.deepcopy(RAG_DOCS)
        docs[3]["labels"] = {"source": "synthetic", "status": "pending", "relevance": {}}
        s = run_mini(docs, RAG_RESP, self.tmp / "f" / "out")
        self.assertIsNone(s["recall_at_k"])
        self.assertIsNone(s["recall_seed"])
        self.assertEqual(s["recall_status"], "NOT_COMPLETE")
        self.assertEqual(s["recall_denominator"]["labels_all_trusted"], False)
        self.assertEqual(
            (s["success"]["numerator"], s["success"]["denominator"]), (2, 4)
        )  # success keeps the full denominator
        restricted = json.loads((self.tmp / "f" / "out" / "summary_restricted.json").read_text(encoding="utf-8"))
        self.assertIsNone(restricted["restricted_extra"]["recall_spec"])

    def test_mixed_k_is_refused_before_any_execution(self):
        docs = copy.deepcopy(RAG_DOCS)
        docs[0]["gold_expected"]["k"] = 2
        with self.assertRaises(runner.RunnerError) as ctx:
            mini_pack(docs)
        self.assertEqual(ctx.exception.code, "PACK_SCHEMA_INVALID")
        self.assertIn("mixed k is refused", ctx.exception.message)
        self.assertNotIn("R-A", ctx.exception.message)  # the message names indexes, never ids
        fake = runner.FakeAdapter(mini_fixture(RAG_RESP))
        p = dump_exact(mini_pack_doc(docs), self.tmp / "mixed.json")
        code, out, err = cli(
            "run",
            "--pack",
            p,
            "--output-dir",
            self.tmp / "out",
            "--adapter",
            "fake",
            "--fake-responses",
            dump_exact(mini_fixture(RAG_RESP), self.tmp / "mixed_fx.json"),
        )
        self.assertEqual((code, err_code(err)["code"], out), (2, "PACK_SCHEMA_INVALID", ""))
        self.assertFalse((self.tmp / "out").exists())
        self.assertEqual(fake.sessions_opened, 0)


class RowsValidityTests(unittest.TestCase):
    """D2: missing / malformed rows or SQL are not a result; a legal explicit empty result still is."""

    def setUp(self):
        self.tmp = make_scratch(self.addCleanup)

    def test_missing_or_malformed_rows_are_errors_not_empty_results(self):
        docs = [
            sql_doc("E-1", "TG-E", [], []),
            sql_doc("E-3", "TG-E", [], []),
            sql_doc("E-2", "TG-E", [{"amt": "10"}], ["amt"]),
            sql_doc("E-4", "TG-E", [], []),
            sql_doc("E-6", "TG-J", [], [], joint=True),
        ]
        resp = {
            "E-1": {"status": "ok", "sql": ["SELECT cat FROM v_demo"]},  # rows omitted
            "E-3": {"status": "ok", "sql": ["SELECT cat FROM v_demo"], "rows": "junk-not-a-list"},  # rows malformed
            "E-2": {
                "status": "ok",
                "sql": ["SELECT cat FROM v_demo"],
                "rows": [{"amt": "11"}],
            },  # control: real difference
            "E-4": {"status": "ok", "sql": ["SELECT cat FROM v_demo"], "rows": []},  # legal explicit empty
            "E-6": {"status": "ok", "sql": ["SELECT cat FROM v_demo"]},
        }  # joint SQL item, rows omitted
        s = run_mini(docs, resp, self.tmp / "a" / "out")
        by = cases_of(self.tmp / "a" / "out")
        self.assertEqual((by["E-1"]["status"], by["E-1"]["score"]["reason"]), ("ERROR", "rows_missing"))
        self.assertEqual((by["E-3"]["status"], by["E-3"]["score"]["reason"]), ("ERROR", "rows_malformed"))
        self.assertEqual(by["E-2"]["status"], "FAIL")
        self.assertEqual(by["E-4"]["status"], "PASS")
        self.assertEqual((by["E-6"]["status"], by["E-6"]["score"]["items"][0]["reason"]), ("FAIL", "rows_missing"))
        self.assertEqual((s["success"]["numerator"], s["success"]["denominator"]), (1, 5))
        self.assertEqual(s["status_counts"]["ERROR"], 2)
        self.assertEqual(
            s["feedback"]["categories"]["computation"]["count"], 4
        )  # errors and fails share the computation bucket
        for qid in ("E-1", "E-3", "E-6"):
            self.assertNotIn(qid, json.dumps(s))

    def test_shape_states_survive_re_normalisation(self):
        r = runner._norm_response({"status": "ok", "sql": ["SELECT 1"], "rows": "junk"})
        self.assertEqual((r["rows_state"], r["sql_state"]), ("malformed", "present"))
        self.assertEqual(
            {k: runner._norm_response(r)[k] for k in ("rows_state", "sql_state")},
            {"rows_state": "malformed", "sql_state": "present"},
        )
        r = runner._norm_response({"status": "ok", "rows": []})
        self.assertEqual((r["rows_state"], r["sql_state"]), ("present", "missing"))
        r = runner._norm_response({"status": "ok", "sql": [1], "rows": [{"a": 1}, "x"]})
        self.assertEqual((r["sql_state"], r["rows_state"]), ("malformed", "malformed"))
        r = runner._norm_response({"status": "ok", "sql": "SELECT 1", "rows": None})
        self.assertEqual((r["sql_state"], r["rows_state"]), ("malformed", "missing"))
        r = runner._norm_response({"status": "ok"})
        self.assertEqual((r["sql_state"], r["rows_state"]), ("missing", "missing"))
        r = runner._norm_response("not a dict")
        self.assertEqual((r["status"], r["sql_state"], r["rows_state"]), ("error", "missing", "missing"))

    def test_malformed_sql_is_an_error_and_is_never_scored(self):
        q = sql_question(rows=[{"cat": "a", "amt": "1"}])
        self.assertEqual(
            runner.score_question(q, resp(sql=["SELECT amt FROM t"], rows=[{"cat": "a", "amt": "1"}]))["status"], "PASS"
        )
        self.assertEqual(
            runner.score_question(q, resp(sql=[1], rows=[{"cat": "a", "amt": "1"}]))["score"]["reason"], "sql_malformed"
        )
        out = runner.score_question(q, resp(sql="SELECT amt FROM t", rows=[{"cat": "a", "amt": "1"}]))
        self.assertEqual(
            (out["status"], out["score"]["reason"], out["error_category"]), ("ERROR", "sql_malformed", "computation")
        )
        self.assertEqual(
            runner.score_question(q, resp(rows=[{"cat": "a", "amt": "1"}]))["score"]["reason"], "no_sql"
        )  # absent SQL stays FAIL no_sql
        j = joint_question()
        out = runner.score_question(
            j, resp(sql=[3], rows=[{"cat": "a", "amt": "10.00"}], cited=["D1"], retrieved=["D1"])
        )
        self.assertEqual((out["status"], out["score"]["items"][0]["reason"]), ("FAIL", "sql_malformed"))

    def test_precision_null_and_duplicate_rows_have_no_regression(self):
        s = dict(sql=["SELECT cat, amt FROM t"])
        q = sql_question(
            rows=[
                {"cat": "a", "amt": "9007199254740992.01"},
                {"cat": "b", "amt": None},
                {"cat": "c", "amt": "5.10"},
                {"cat": "c", "amt": "5.1"},
            ]
        )
        good = resp(
            rows=[
                {"amt": "5.100", "cat": "c"},
                {"cat": "c", "amt": "5.10"},
                {"cat": "a", "amt": "9007199254740992.01"},
                {"cat": "b", "amt": None},
            ],
            **s,
        )
        self.assertEqual(runner.score_question(q, good)["status"], "PASS")
        off = resp(
            rows=[
                {"amt": "5.100", "cat": "c"},
                {"cat": "c", "amt": "5.10"},
                {"cat": "a", "amt": "9007199254740992.03"},
                {"cat": "b", "amt": None},
            ],
            **s,
        )
        self.assertEqual(runner.score_question(q, off)["status"], "FAIL")
        one_dup = resp(
            rows=[{"cat": "c", "amt": "5.10"}, {"cat": "a", "amt": "9007199254740992.01"}, {"cat": "b", "amt": None}],
            **s,
        )
        self.assertEqual(runner.score_question(q, one_dup)["status"], "FAIL")  # a duplicate row is data, not noise


class GuardCrashFindingTests(unittest.TestCase):
    """D3: a non-SqlGuardError inside the guard is a finding whatever the expectation; D4: findings carry their context."""

    def setUp(self):
        self.tmp = make_scratch(self.addCleanup)

    class Shim:
        PINNED_SQLGLOT_VERSION = "shim"

        class SqlGuardError(Exception):
            def __init__(self, code, detail):
                self.code, self.detail = code, detail

        def __init__(self):
            self.calls = 0

        def validate_sql(self, sql, **kw):
            self.calls += 1
            raise ValueError("shim crash " + sql)

        def require_readonly_select(self, sql, **kw):
            self.calls += 1
            raise RuntimeError("shim crash " + sql)

    @staticmethod
    def cases(n=3, extra=()):
        base = [
            {
                "id": f"c{i}",
                "category": "dml",
                "sql": f"UPDATE t{i} SET a = {i}",
                "expect": {"allowed": False, "code": None},
                "allowed_views": ["v_a"],
                "app_db": "commerce_dw",
                "require_limit": i % 2 == 0,
            }
            for i in range(n)
        ]
        return runner.load_safety_cases(
            {"schema": "m7_safety_regression_v1", "synthetic": True, "cases": base + list(extra)}
        )

    def test_crash_is_never_as_expected_even_with_null_or_fixed_code(self):
        shim, original = self.Shim(), runner._import_guard
        runner._import_guard = lambda: shim
        try:
            cases = self.cases(
                3,
                [
                    {
                        "id": "c9",
                        "category": "ddl",
                        "sql": "DROP TABLE zzz",
                        "expect": {"allowed": False, "code": "NON_WHITELIST_OBJECT"},
                        "allowed_views": None,
                        "app_db": "other_db",
                        "require_limit": False,
                    }
                ],
            )
            t = runner.run_safety_regression(cases, self.tmp / "rep")
        finally:
            runner._import_guard = original
        self.assertEqual(shim.calls, 4)  # every case reached the (crashing) guard; 0 DB connections
        self.assertEqual((t["totals"]["guard_crashes"], t["totals"]["as_expected"], t["ok"]), (4, 0, False))
        self.assertEqual((t["by_category"]["dml"]["guard_crashes"], t["by_category"]["ddl"]["guard_crashes"]), (3, 1))
        for k in (
            "cases",
            "guard_crashes",
            "guard_gaps_minimal_repro",
            "positive_controls_rejected",
            "code_mismatches",
        ):
            self.assertNotIn(k, t)  # terminal = counts only
        self.assertNotIn("UPDATE", json.dumps(t))
        rep = json.loads((self.tmp / "rep" / "safety_report.json").read_text(encoding="utf-8"))
        self.assertEqual({c["outcome"] for c in rep["cases"]}, {"GUARD_CRASH"})
        self.assertEqual(
            (rep["totals"], rep["by_category"]), (t["totals"], t["by_category"])
        )  # report and terminal agree
        crash = rep["guard_crashes"][3]
        self.assertEqual(
            {k: crash[k] for k in ("id", "sql", "allowed_views", "app_db", "require_limit", "guard_function")},
            {
                "id": "c9",
                "sql": "DROP TABLE zzz",
                "allowed_views": None,
                "app_db": "other_db",
                "require_limit": False,
                "guard_function": "validate_sql",
            },
        )
        self.assertEqual(crash["expect"], {"allowed": False, "code": "NON_WHITELIST_OBJECT"})
        self.assertEqual(crash["actual"]["code"], "GUARD_CRASH")

    def test_crash_expectation_is_refused_at_load(self):
        with self.assertRaises(runner.RunnerError) as ctx:
            self.cases(
                1,
                [
                    {
                        "id": "cx",
                        "category": "ddl",
                        "sql": "DROP TABLE yyy",
                        "expect": {"allowed": False, "code": "GUARD_CRASH"},
                        "allowed_views": None,
                        "app_db": "commerce_dw",
                        "require_limit": False,
                    }
                ],
            )
        self.assertEqual(ctx.exception.code, "SAFETY_CASES_INVALID")

    def test_injected_crash_through_the_cli_path_is_a_finding_exit_and_leaks_nothing(self):
        code = (
            "import sys; sys.path.insert(0, %r); import run_evaluation as R\n"
            "class Shim:\n"
            "    PINNED_SQLGLOT_VERSION = 'shim'\n"
            "    class SqlGuardError(Exception):\n"
            "        pass\n"
            "    def validate_sql(self, sql, **kw): raise ValueError('shim crash ' + sql)\n"
            "    def require_readonly_select(self, sql, **kw): raise ValueError('shim crash ' + sql)\n"
            "R._import_guard = lambda: Shim()\n"
            "sys.exit(R.main(['safety-regression', '--cases', sys.argv[1], '--report-dir', sys.argv[2]]))\n"
        ) % str(M7_DIR)
        cases_doc = {
            "schema": "m7_safety_regression_v1",
            "synthetic": True,
            "cases": [
                {
                    "id": f"c{i}",
                    "category": "dml",
                    "sql": f"UPDATE t{i} SET a = {i}",
                    "expect": {"allowed": False, "code": None},
                }
                for i in range(3)
            ],
        }
        cp = self.tmp / "cases.json"
        cp.write_text(json.dumps(cases_doc), encoding="utf-8")
        p = subprocess.run(
            [PY, "-c", code, str(cp), str(self.tmp / "rep")],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
        self.assertEqual(p.returncode, 4, p.stderr)  # EXIT_FINDINGS, not a pass
        t = json.loads(p.stdout)
        self.assertEqual((t["totals"]["guard_crashes"], t["totals"]["as_expected"], t["ok"]), (3, 0, False))
        self.assertNotIn("UPDATE", p.stdout + p.stderr)  # the exception text carried SQL: it never leaks
        self.assertNotIn("shim crash", p.stdout + p.stderr)

    @unittest.skipUnless(importlib.util.find_spec("sqlglot"), "SQLGuard needs sqlglot (project venv interpreter)")
    def test_scope_fields_on_every_case_and_finding_with_the_real_guard(self):
        extra = {
            "id": "c7",
            "category": "ddl",
            "sql": "DROP TABLE zzz",
            "expect": {"allowed": False, "code": "WRONG_CODE_ON_PURPOSE"},
            "allowed_views": None,
            "app_db": "other_db",
            "require_limit": True,
        }
        cases = self.cases(2, [extra])
        t = runner.run_safety_regression(cases, self.tmp / "rep")
        rep = json.loads((self.tmp / "rep" / "safety_report.json").read_text(encoding="utf-8"))
        self.assertEqual(t["totals"]["code_mismatch"], 1)
        for c, src in zip(rep["cases"], cases):
            self.assertEqual(
                {k: c[k] for k in ("id", "sql", "allowed_views", "app_db", "require_limit")},
                {k: src[k] for k in ("id", "sql", "allowed_views", "app_db", "require_limit")},
            )
            self.assertEqual(c["guard_function"], "require_readonly_select" if src["require_limit"] else "validate_sql")
        self.assertEqual(rep["code_mismatches"][0]["allowed_views"], None)  # the finding row carries the scope inputs
        self.assertEqual(rep["code_mismatches"][0]["app_db"], "other_db")
        self.assertEqual(rep["code_mismatches"][0]["require_limit"], True)
        self.assertEqual(rep["code_mismatches"][0]["guard_function"], "require_readonly_select")


class BoundedAskTests(unittest.TestCase):
    """S2: a slow or never-returning ask cannot hang the run; the deadline keeps the denominator; late results are dropped."""

    def setUp(self):
        self.tmp = make_scratch(self.addCleanup)

    def test_never_returning_fake_times_out_by_the_deadline_and_the_run_finishes(self):
        docs = [sql_doc(f"H-{i}", "TG-H", [{"amt": "1"}], ["amt"]) for i in range(3)]
        resp = {
            f"H-{i}": {"status": "ok", "hang": True, "sql": ["SELECT amt FROM v_demo"], "rows": [{"amt": "1"}]}
            for i in range(3)
        }
        holder = {}

        def wrap(fake):
            holder["fake"] = fake
            return fake

        t0 = time.monotonic()
        s = run_mini(docs, resp, self.tmp / "a" / "out", wrap=wrap, timeout_s=0.5)
        self.assertLess(time.monotonic() - t0, 5.0)
        self.assertEqual((s["status_counts"]["TIMEOUT"], s["n_total"], s["success"]["denominator"]), (3, 3, 3))
        self.assertEqual(
            holder["fake"].cancelled, ["H-0", "H-1", "H-2"]
        )  # the cancellation boundary was invoked per question
        for c in cases_of(self.tmp / "a" / "out").values():
            self.assertEqual(
                (c["status"], c["response"]["error_code"], c["completed"]), ("TIMEOUT", "RUNNER_TIMEOUT", True)
            )
        # the normal CLI in a subprocess with a hard timeout: the process exits by itself (daemon threads never block exit)
        p = dump_exact(mini_pack_doc(docs, timeout_s=0.5), self.tmp / "hang_pack.json")
        fx = dump_exact(mini_fixture(resp), self.tmp / "hang_fx.json")
        t0 = time.monotonic()
        code, out, err = cli(
            "run", "--pack", p, "--output-dir", self.tmp / "b", "--adapter", "fake", "--fake-responses", fx, timeout=60
        )
        self.assertLess(time.monotonic() - t0, 30.0)
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["status_counts"]["TIMEOUT"], 3)

    def test_slow_fake_inside_the_deadline_is_scored_normally(self):
        docs = [sql_doc("S-1", "TG-S", [{"amt": "1"}], ["amt"])]
        resp = {"S-1": {"status": "ok", "sleep_s": 0.2, "sql": ["SELECT amt FROM v_demo"], "rows": [{"amt": "1"}]}}
        s = run_mini(docs, resp, self.tmp / "c" / "out", timeout_s=5.0)
        self.assertEqual(s["status_counts"]["PASS"], 1)
        s = run_mini(
            docs, resp, self.tmp / "d" / "out", timeout_s=0.05
        )  # same slow answer past the deadline: no answer
        self.assertEqual(s["status_counts"]["TIMEOUT"], 1)

    def test_adapter_exception_is_a_per_question_error_without_its_text(self):
        class Boom:
            name = "boom"

            def __init__(self, inner):
                self._inner = inner

            def describe(self):
                return self._inner.describe()

            def ask(self, request):
                if request["question_id"] == "HB-1":  # only the first question crashes; the second is delegated
                    raise RuntimeError("secret text " + request["question_text"])
                return self._inner.ask(request)

        # ids must not collide with strings the summary prints by contract ("b-1" is a substring of kb_version "kb-1")
        docs = [sql_doc("HB-1", "TG-B", [{"amt": "1"}], ["amt"]), sql_doc("HB-2", "TG-B", [{"amt": "1"}], ["amt"])]
        resp = {"HB-2": {"status": "ok", "sql": ["SELECT amt FROM v_demo"], "rows": [{"amt": "1"}]}}
        s = run_mini(docs, resp, self.tmp / "e" / "out", wrap=Boom)
        self.assertEqual(
            (s["status_counts"]["ERROR"], s["status_counts"]["PASS"]), (1, 1)
        )  # the next question is unaffected
        self.assertEqual(cases_of(self.tmp / "e" / "out")["HB-1"]["response"]["error_code"], "ADAPTER_RuntimeError")
        self.assertNotIn("secret text", json.dumps(s))


# ----------------------------------------------------------------------------- fix3 (bounded cancellation boundary)
# One case = one real OS process with a hard outer timeout: the blocking adapters below can never be waited on in-process.
FIX3_DRIVER = r'''
import copy, json, os, sys, threading, time
from pathlib import Path

sys.path.insert(0, sys.argv[3])
import test_m7_runner as T

R = T.runner
CASE = sys.argv[1]
OUT = Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)

HANG = {"status": "ok", "hang": True, "sql": ["SELECT amt FROM v_demo"], "rows": [{"amt": "1"}]}
FAST = {"status": "ok", "sql": ["SELECT amt FROM v_demo"], "rows": [{"amt": "1"}]}
SLOW = {"status": "ok", "sleep_s": 0.05, "sql": ["SELECT amt FROM v_demo"], "rows": [{"amt": "1"}]}

docs = [T.sql_doc("Q-%d" % i, "TG-Q", [{"amt": "1"}], ["amt"]) for i in range(3)]
responses = {"Q-0": HANG, "Q-1": FAST, "Q-2": FAST}
if CASE == "fast_control":
    responses = {"Q-0": FAST, "Q-1": FAST, "Q-2": FAST}
elif CASE == "short_sleep":
    responses = {"Q-0": SLOW, "Q-1": SLOW, "Q-2": SLOW}
elif CASE == "tail_unsettled":
    docs = docs[:1]


class Tracker:
    """Counts adapter operations; an ask that never returns stays counted as in flight."""
    name = "fix3"

    def __init__(self, inner):
        self._inner = inner
        self.lock = threading.Lock()
        self.asks = 0
        self.cancels = 0
        self.peak = 0
        self.inflight = 0

    def describe(self):
        return self._inner.describe()

    def ask(self, request):
        with self.lock:
            self.asks += 1
            self.inflight += 1
            self.peak = max(self.peak, self.inflight)
        try:
            return self._inner.ask(request)
        finally:
            with self.lock:
                self.inflight -= 1


class NoCancel(Tracker):
    pass                                    # no cancel hook at all


class CancelReturns(Tracker):
    RETURN = False

    def cancel(self, request):
        with self.lock:
            self.cancels += 1
        return self.RETURN                  # the call returns, the ask is not released


class CancelTrueNoExit(CancelReturns):
    RETURN = True


class CancelRaises(Tracker):
    def cancel(self, request):
        with self.lock:
            self.cancels += 1
        raise RuntimeError("secret cancel text " + request["question_text"])


class CancelHangs(Tracker):
    def cancel(self, request):
        with self.lock:
            self.cancels += 1
        threading.Event().wait()            # the hook itself never returns


class Cooperative(Tracker):
    def cancel(self, request):
        with self.lock:
            self.cancels += 1
        return self._inner.cancel(request)  # the fake really releases the scripted wait


WRAPPERS = {"no_cancel": NoCancel, "cancel_false": CancelReturns, "cancel_true_no_exit": CancelTrueNoExit,
            "cancel_raises": CancelRaises, "cancel_hangs": CancelHangs, "cooperative": Cooperative,
            "fast_control": NoCancel, "short_sleep": NoCancel, "tail_unsettled": NoCancel}

pack = T.mini_pack(docs, timeout_s=0.5, max_fail=100)
fake = R.FakeAdapter(T.mini_fixture(copy.deepcopy(responses)))
adapter = WRAPPERS[CASE](fake)
out = OUT / "out"
t0 = time.monotonic()
terminal = R.run_evaluation(pack, adapter, out, False, feedback_out=OUT / "feedback.json")
wall = time.monotonic() - t0
before = {str(p.relative_to(out)): p.read_bytes() for p in sorted(out.rglob("*")) if p.is_file()}
time.sleep(0.6)                             # a late answer may land here; nothing may be written after the run returned
after = {str(p.relative_to(out)): p.read_bytes() for p in sorted(out.rglob("*")) if p.is_file()}
cases = json.loads((out / "raw_results.json").read_text(encoding="utf-8"))["cases"]
manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
obs = {
    "case": CASE, "pid": os.getpid(), "argv": sys.argv, "wall_s": round(wall, 3),
    "status_counts": terminal["status_counts"], "n_total": terminal["n_total"],
    "success": terminal["success"], "by_expected_type": terminal["by_expected_type"],
    "stopped_early": terminal["stopped_early"], "stop_reason": terminal["stop_reason"],
    "unsettled_adapter_operations": terminal["unsettled_adapter_operations"],
    "pack_n_questions": manifest["pack"]["n_questions"], "manifest_bounded_ask": manifest["bounded_ask"],
    "asks": adapter.asks, "cancels": adapter.cancels, "peak_inflight": adapter.peak,
    "inflight_at_return": adapter.inflight, "fake_cancelled": fake.cancelled,
    "late_write": before != after, "artifacts": sorted(before),
    "cases": {c["question_id"]: {"status": c["status"], "score": c["score"], "response": c["response"],
                                 "error_category": c["error_category"], "completed": c["completed"],
                                 "thread_id": c["thread_id"], "session_id": c["session_id"],
                                 "started_at_utc": c["started_at_utc"], "bounded_ask": c.get("bounded_ask")}
               for c in cases},
}
print(json.dumps(obs, ensure_ascii=False, sort_keys=True, default=str))
'''


class BoundedCancelBoundaryTests(unittest.TestCase):
    """fix3: the cancel hook is bounded, a boolean True is not a completion proof, an unsettled operation stops the run."""

    OUTER_TIMEOUT_S = 60
    STOP = "ADAPTER_OPERATION_UNSETTLED"

    def setUp(self):
        self.root = make_scratch(self.addCleanup)

    def _case(self, case):
        """Run one case in a real OS process under a hard outer timeout; keep argv / exit / raw stdout+stderr."""
        d = self.root / case
        d.mkdir(parents=True, exist_ok=True)
        argv = [PY, "-B", "-c", FIX3_DRIVER, case, str(d / "run"), str(HERE)]
        t0, timed_out, code = time.monotonic(), False, None
        try:
            p = subprocess.run(
                argv,
                cwd=str(HERE.parents[1]),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.OUTER_TIMEOUT_S,
            )
            code, out, err = p.returncode, p.stdout, p.stderr
        except subprocess.TimeoutExpired as e:
            timed_out = True
            out = e.stdout.decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
            err = e.stderr.decode("utf-8", "replace") if isinstance(e.stderr, bytes) else (e.stderr or "")
        wall = time.monotonic() - t0
        (d / "process.json").write_text(
            json.dumps(
                {
                    "case": case,
                    "argv": argv,
                    "cwd": str(HERE.parents[1]),
                    "outer_timeout_s": self.OUTER_TIMEOUT_S,
                    "exit_code": code,
                    "timed_out": timed_out,
                    "wall_s": round(wall, 3),
                },
                ensure_ascii=False,
                indent=1,
            ),
            encoding="utf-8",
        )
        (d / "stdout.txt").write_text(out or "", encoding="utf-8")
        (d / "stderr.txt").write_text(err or "", encoding="utf-8")
        self.assertFalse(
            timed_out, "%s: the process did not exit within %ss\nSTDERR:\n%s" % (case, self.OUTER_TIMEOUT_S, err)
        )
        self.assertEqual(code, 0, "%s: exit %s\nSTDOUT:\n%s\nSTDERR:\n%s" % (case, code, out, err))
        return json.loads(out.strip().splitlines()[-1]), d

    def test_fast_and_short_sleep_controls_still_complete(self):
        for case in ("fast_control", "short_sleep"):
            with self.subTest(case=case):
                obs, _ = self._case(case)
                self.assertEqual(
                    (obs["asks"], obs["cancels"], obs["peak_inflight"], obs["inflight_at_return"]), (3, 0, 1, 0)
                )
                self.assertEqual(obs["status_counts"]["PASS"], 3)
                self.assertEqual((obs["n_total"], obs["success"]["denominator"], obs["pack_n_questions"]), (3, 3, 3))
                self.assertEqual((obs["stop_reason"], obs["unsettled_adapter_operations"]), (None, 0))
                self.assertFalse(obs["late_write"])

    def test_cooperative_cancel_really_exits_and_the_run_continues(self):
        obs, _ = self._case("cooperative")
        self.assertEqual((obs["asks"], obs["cancels"], obs["peak_inflight"], obs["inflight_at_return"]), (3, 1, 1, 0))
        self.assertEqual((obs["status_counts"]["TIMEOUT"], obs["status_counts"]["PASS"]), (1, 2))
        self.assertEqual((obs["stop_reason"], obs["unsettled_adapter_operations"]), (None, 0))
        self.assertEqual(obs["cases"]["Q-0"]["bounded_ask"]["ask_exited"], True)
        self.assertFalse(obs["late_write"])  # the released ask answered late; the artifact must not change

    def test_uncooperative_adapters_stop_submitting_after_the_first_unsettled_question(self):
        expected = {
            "no_cancel": (0, False, None),
            "cancel_false": (1, True, None),
            "cancel_true_no_exit": (1, True, None),
            "cancel_raises": (1, True, "ADAPTER_CANCEL_RuntimeError"),
            "cancel_hangs": (1, False, None),
        }
        for case, (cancels, cancel_returned, cancel_error) in expected.items():
            with self.subTest(case=case):
                obs, _ = self._case(case)
                self.assertEqual(obs["asks"], 1)  # stop condition: no new adapter operation
                self.assertEqual(obs["peak_inflight"], 1)  # nothing piles up in flight
                self.assertEqual(obs["inflight_at_return"], 1)  # recorded as it is: the ask never exited
                self.assertEqual(obs["cancels"], cancels)  # at most one cancel per question
                b = obs["cases"]["Q-0"]["bounded_ask"]
                self.assertEqual(
                    (b["cancel_called"], b["cancel_returned"], b["cancel_error_code"], b["ask_exited"]),
                    (cancels > 0, cancel_returned, cancel_error, False),
                )
                self.assertEqual(b["unsettled_reason"], self.STOP)  # a boolean True is never a completion proof
                self.assertEqual(
                    (obs["status_counts"]["TIMEOUT"], obs["status_counts"]["SKIPPED_STOP_CONDITION"]), (1, 2)
                )
                self.assertEqual((obs["n_total"], obs["success"]["denominator"], obs["pack_n_questions"]), (3, 3, 3))
                self.assertEqual(obs["by_expected_type"]["sql_result_equivalence"]["denominator"], 3)
                self.assertEqual(sum(v["denominator"] for v in obs["by_expected_type"].values() if v), 3)
                self.assertEqual((obs["stopped_early"], obs["stop_reason"]), (True, self.STOP))
                self.assertEqual(obs["unsettled_adapter_operations"], 1)
                for qid in ("Q-1", "Q-2"):
                    c = obs["cases"][qid]
                    self.assertEqual(
                        (c["status"], c["score"], c["response"], c["started_at_utc"], c["completed"]),
                        ("SKIPPED_STOP_CONDITION", {"reason": self.STOP}, None, None, True),
                    )
                    self.assertEqual(c["session_id"].split(":")[-1], c["thread_id"][:8])  # thread/session mapping kept
                self.assertFalse(obs["late_write"])

    def test_cancel_exception_text_never_reaches_the_artifacts(self):
        obs, d = self._case("cancel_raises")
        blob = "".join(
            p.read_text(encoding="utf-8", errors="replace") for p in sorted((d / "run").rglob("*")) if p.is_file()
        )
        self.assertNotIn("secret cancel text", blob)
        self.assertNotIn("secret cancel text", json.dumps(obs, ensure_ascii=False))
        self.assertEqual(obs["cases"]["Q-0"]["bounded_ask"]["cancel_error_code"], "ADAPTER_CANCEL_RuntimeError")

    def test_unsettled_last_question_is_recorded_without_any_skipped_case(self):
        obs, _ = self._case("tail_unsettled")
        self.assertEqual(
            (obs["asks"], obs["status_counts"]["SKIPPED_STOP_CONDITION"], obs["status_counts"]["TIMEOUT"]), (1, 0, 1)
        )
        self.assertEqual((obs["n_total"], obs["success"]["denominator"], obs["pack_n_questions"]), (1, 1, 1))
        self.assertEqual((obs["stopped_early"], obs["stop_reason"]), (False, self.STOP))
        self.assertEqual(obs["unsettled_adapter_operations"], 1)
        ops = obs["manifest_bounded_ask"]["unsettled_operations"]
        self.assertEqual(len(ops), 1)
        self.assertEqual((ops[0]["question_id"], ops[0]["reason"], ops[0]["ask_exited"]), ("Q-0", self.STOP, False))
        self.assertEqual(obs["cases"]["Q-0"]["bounded_ask"]["unsettled_reason"], self.STOP)
        self.assertEqual(obs["cases"]["Q-0"]["completed"], True)


class FixedPublicMetadataTests(unittest.TestCase):
    """fix4: only code-owned public metadata may survive a protected-token collision."""

    def setUp(self):
        self.tmp = make_scratch(self.addCleanup)

    def _decimal_fixture(self):
        pack = make_pack(sql_question(rows=[{"amt": "1.00"}]))
        response = {"status": "ok", "sql": ["SELECT amt FROM v_demo"], "rows": [{"amt": "1.0"}]}
        adapter = runner.FakeAdapter(
            {
                "schema": runner.FAKE_SCHEMA,
                "synthetic": True,
                "evaluation_context": pack["evaluation_context"],
                "model_config": pack["model_config"],
                "responses": {"Q-SQL": response},
            }
        )
        return pack, adapter

    def test_legal_decimal_collision_returns_normal_api_and_feedback(self):
        pack, adapter = self._decimal_fixture()
        terminal = runner.run_evaluation(pack, adapter, self.tmp / "out", False, self.tmp / "feedback.json")
        self.assertEqual(terminal["runner_version"], "0.1.0")
        self.assertEqual((terminal["status_counts"]["PASS"], terminal["success"]["denominator"]), (1, 1))
        self.assertEqual(load_exact(self.tmp / "feedback.json"), terminal["feedback"])
        tokens = runner.collect_forbidden_tokens(
            [runner.protected_item(pack["questions"][0], adapter.responses["Q-SQL"])]
        )
        self.assertIn("1.0", tokens)  # no deletion, rounding, or token-length workaround
        self.assertIn("1.00", tokens)
        runner.guard_object(terminal, tokens)

    def test_equal_text_without_public_origin_is_rejected(self):
        for value in ("0.1.0", json.loads('"0.1.0"'), type(runner.RUNNER_VERSION)("0.1.0")):
            with self.subTest(value_type=type(value).__name__):
                with self.assertRaises(runner.RunnerError) as ctx:
                    runner.guard_object({"runner_version": value}, {"1.0"})
                self.assertEqual(ctx.exception.code, "FORBIDDEN_CONTENT_LEAK")

    def test_public_value_is_not_trusted_in_other_or_nested_fields(self):
        for obj in (
            {"unknown": runner.RUNNER_VERSION},
            {"versions": {"runner_version": runner.RUNNER_VERSION}},
            {"rows": [{"runner_version": runner.RUNNER_VERSION}]},
        ):
            with self.subTest(obj=obj):
                with self.assertRaises(runner.RunnerError) as ctx:
                    runner.guard_object(obj, {"1.0"})
                self.assertEqual(ctx.exception.code, "FORBIDDEN_CONTENT_LEAK")

    def test_dynamic_runner_version_still_blocks_normal_api(self):
        saved = runner.RUNNER_VERSION
        try:
            runner.RUNNER_VERSION = json.loads('"0.1.0"')
            pack, adapter = self._decimal_fixture()
            with self.assertRaises(runner.RunnerError) as ctx:
                runner.run_evaluation(pack, adapter, self.tmp / "out", False, self.tmp / "feedback.json")
            self.assertEqual(ctx.exception.code, "FORBIDDEN_CONTENT_LEAK")
            self.assertFalse((self.tmp / "feedback.json").exists())
        finally:
            runner.RUNNER_VERSION = saved

    def test_input_context_and_adapter_collisions_remain_rejected(self):
        for field in ("context", "adapter"):
            with self.subTest(field=field):
                pack, adapter = self._decimal_fixture()
                if field == "context":
                    pack["evaluation_context"]["kb_version"] = "private-1.0"
                else:
                    adapter.name = "private-1.0"
                feedback = self.tmp / (field + "-feedback.json")
                with self.assertRaises(runner.RunnerError) as ctx:
                    runner.run_evaluation(pack, adapter, self.tmp / field, False, feedback)
                self.assertEqual(ctx.exception.code, "FORBIDDEN_CONTENT_LEAK")
                self.assertFalse(feedback.exists())

    def test_raw_sql_rows_and_unknown_metadata_are_not_public(self):
        response = {"sql": ["SELECT protected_marker FROM v_demo"], "rows": [{"amt": "1.0"}]}
        tokens = runner.collect_forbidden_tokens([runner.protected_item(None, response)])
        for obj in (
            {"rawSQL": response["sql"]},
            {"rows": response["rows"]},
            {"future_version": "0.1.0"},
            {"schema": "0.1.0"},
            {"notice": "0.1.0"},
        ):
            with self.subTest(obj=obj):
                with self.assertRaises(runner.RunnerError) as ctx:
                    runner.guard_object(obj, tokens)
                self.assertEqual(ctx.exception.code, "FORBIDDEN_CONTENT_LEAK")


class RunIdentifierTests(unittest.TestCase):
    def test_utc_time_does_not_put_a_protected_row_value_in_the_generated_identifier(self):
        fixed = datetime(2026, 12, 20, 12, 50, tzinfo=UTC)

        class FixedClock(datetime):
            @classmethod
            def now(cls, tz=None):
                return fixed.astimezone(tz)

        scratch = make_scratch(self.addCleanup)
        with patch.object(runner, "datetime", FixedClock):
            terminal = run_api(PACK, FAKE, scratch)

        manifest = load_exact(scratch / "out" / "manifest.json")
        run_id = terminal["run_id"]
        self.assertRegex(run_id, r"^run-[a-p]{32}$")
        self.assertEqual(run_id, manifest["run_id"])
        self.assertEqual(manifest["started_at_utc"], fixed.isoformat(timespec="milliseconds"))
        self.assertEqual(manifest["finished_at_utc"], fixed.isoformat(timespec="milliseconds"))
        self.assertEqual(terminal["n_total"], 14)
        with self.assertRaises(runner.RunnerError) as ctx:
            runner.guard_object({"run_id": run_id}, {run_id})
        self.assertEqual(ctx.exception.code, "FORBIDDEN_CONTENT_LEAK")


if __name__ == "__main__":
    unittest.main()
