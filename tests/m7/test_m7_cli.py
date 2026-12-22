"""CLI integration tests: the real entry point is executed as a normal subprocess (sys.executable).

Run from the repository root:  python -m unittest discover -s tests/m7 -t . -p test_m7_*.py -v
(discover is required: tests.m7 is a regular package, so "python -m unittest tests.m7" loads 0 tests)
Only the standard library is used; outputs are checked as JSON on stdout / error JSON on stderr.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CLI = REPO / "evaluation" / "m7" / "m7_eval.py"
SAMPLES = REPO / "evaluation" / "m7" / "samples"
FEEDBACK_KEYS = {
    "schema",
    "generated_by",
    "total_items",
    "min_count",
    "predefined_categories",
    "merged_predefined",
    "categories",
}


def _all_keys(o):
    if isinstance(o, dict):
        for k, v in o.items():
            yield k
            yield from _all_keys(v)
    elif isinstance(o, list):
        for x in o:
            yield from _all_keys(x)


def run(*argv):
    env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    p = subprocess.run(
        [sys.executable, str(CLI), *[str(a) for a in argv]],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        cwd=str(REPO),
    )
    return p.returncode, p.stdout, p.stderr


class TestCliProportion(unittest.TestCase):
    def test_16_20_20_20_0_0(self):
        rc, out, err = run("proportion", "--k", "16", "--n", "20", "--name", "sql_result_accuracy_dev")
        self.assertEqual(rc, 0, err)
        rep = json.loads(out)["reports"][0]
        self.assertEqual(rep["name"], "sql_result_accuracy_dev")
        self.assertAlmostEqual(rep["wilson_lo"], 0.584, places=3)  # closed form: 0.583983
        self.assertAlmostEqual(rep["wilson_hi"], 0.919, places=3)  # closed form: 0.919342
        rc, out, err = run("proportion", "--k", "20", "--n", "20")
        self.assertEqual(rc, 0, err)
        rep = json.loads(out)["reports"][0]
        self.assertAlmostEqual(rep["wilson_lo"], 0.8389, places=4)
        self.assertEqual(rep["wilson_hi"], 1.0)
        rc, out, err = run("proportion", "--k", "0", "--n", "0")
        self.assertEqual(rc, 0, err)
        rep = json.loads(out)["reports"][0]
        self.assertEqual(rep["status"], "undefined")
        self.assertIsNone(rep["rate"])

    def test_file_input(self):
        rc, out, err = run("proportion", "--input", SAMPLES / "proportion_dev.json")
        self.assertEqual(rc, 0, err)
        reports = json.loads(out)["reports"]
        self.assertEqual([r["status"] for r in reports], ["ok", "ok", "undefined"])
        self.assertEqual(reports[0]["numerator"], 16)

    def test_invalid_inputs_exit_2(self):
        rc, out, err = run("proportion", "--k", "21", "--n", "20")
        self.assertEqual((rc, out), (2, ""))
        self.assertEqual(json.loads(err)["error"]["code"], "NUMERATOR_EXCEEDS_DENOMINATOR")
        rc, out, err = run("proportion", "--k", "1", "--n", "2.5")
        self.assertEqual(rc, 2)
        rc, out, err = run("proportion", "--k", "1")
        self.assertEqual(rc, 2)
        self.assertEqual(json.loads(err)["error"]["code"], "MISSING_FIELD")


class TestCliRecall(unittest.TestCase):
    def test_reproducible_with_disclosed_seed(self):
        a = run("recall", "--input", SAMPLES / "recall_dev.json", "--seed", "7", "--n-boot", "300")
        b = run("recall", "--input", SAMPLES / "recall_dev.json", "--seed", "7", "--n-boot", "300")
        c = run("recall", "--input", SAMPLES / "recall_dev.json", "--seed", "8", "--n-boot", "300")
        self.assertEqual(a[0], 0, a[2])
        self.assertEqual(a[1], b[1])  # same seed -> byte-identical report
        ra, rc_ = json.loads(a[1]), json.loads(c[1])
        self.assertEqual((ra["n_groups"], ra["interval"]["seed"], rc_["interval"]["seed"]), (4, 7, 8))
        # The point estimate does not depend on the seed. The percentile bounds are NOT asserted to differ:
        # with only 4 template groups the cluster bootstrap has 4^4 support points, so two seeds can
        # legitimately land on the same 2.5% / 97.5% order statistics. Seed sensitivity is asserted on the
        # replicate lists in test_m7_eval (test_bootstrap_replicates_reproducible_and_whole_groups).
        self.assertEqual(ra["macro_recall_at_k"], rc_["macro_recall_at_k"])
        # No Wilson anywhere in the structure (the prose of scope_note is allowed to mention the word).
        self.assertEqual(ra["interval"]["method"], "cluster_bootstrap_percentile")
        self.assertFalse([k for k in _all_keys(ra) if "wilson" in k.lower()])


class TestCliPaired(unittest.TestCase):
    def test_rows_only_in_restricted_dir(self):
        with tempfile.TemporaryDirectory() as td:
            rc, out, err = run("paired", "--input", SAMPLES / "paired_dev.json", "--restricted-out-dir", td)
            self.assertEqual(rc, 0, err)
            s = json.loads(out)
            self.assertTrue(s["per_question_saved"])
            path = Path(s["per_question_path"])
            self.assertTrue(path.is_file())
            self.assertEqual(path.parent.resolve(), Path(td).resolve())
            doc = json.loads(path.read_text(encoding="utf-8"))
            self.assertTrue(doc["restricted"])
            self.assertEqual(len(doc["rows"]), 20)
            self.assertNotIn("devQ-p-", out)
        rc, out, err = run("paired", "--input", SAMPLES / "paired_dev.json")
        self.assertEqual(rc, 0, err)
        self.assertFalse(json.loads(out)["per_question_saved"])
        self.assertNotIn("devQ-p-", out)

    def test_summary_values(self):
        rc, out, err = run("paired", "--input", SAMPLES / "paired_dev.json")
        s = json.loads(out)
        self.assertEqual((s["wins"], s["losses"], s["ties"], s["net_change"]), (10, 2, 8, 8))
        self.assertAlmostEqual(s["mcnemar"]["p_value"], 79 / 2048, places=15)


class TestCliFeedback(unittest.TestCase):
    def test_fixed_keys_counts_no_leak(self):
        rc, out, err = run("feedback", "--input", SAMPLES / "feedback_dev.json", "--min-count", "3")
        self.assertEqual(rc, 0, err)
        r = json.loads(out)
        self.assertEqual(set(r), FEEDBACK_KEYS)
        self.assertEqual(r["categories"]["other_merged"], {"count": 5, "merged_distinct_labels": 4})
        self.assertEqual(r["merged_predefined"], ["citation", "refusal"])
        for tok in ("DEVQ-fb", "synthetic-seller", "2018-0", "free-form", "markdown_format", "month_boundary", "T-dev"):
            self.assertNotIn(tok, out, tok)

    def test_leak_refused_with_exit_3(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "leak.json"
            p.write_text(json.dumps([{"error_category": "route", "free_text": "route"}]), encoding="utf-8")
            rc, out, err = run("feedback", "--input", p)
        self.assertEqual((rc, out), (3, ""))
        self.assertEqual(json.loads(err)["error"]["code"], "FORBIDDEN_CONTENT_LEAK")


class TestCliBenchmark(unittest.TestCase):
    def test_pipeline_roundtrip(self):
        with tempfile.TemporaryDirectory() as tds:
            td = Path(tds)
            rc, out, err = run("benchmark-schedule", "--input", SAMPLES / "benchmark_schedule_dev.json")
            self.assertEqual(rc, 0, err)
            sched = json.loads(out)
            self.assertEqual(sched["n_steps"], 576)
            (td / "schedule.json").write_text(out, encoding="utf-8")
            rc, out, err = run("benchmark-schedule", "--input", SAMPLES / "benchmark_schedule_dev.json", "--seed", "5")
            self.assertEqual(rc, 0, err)
            self.assertEqual(json.loads(out)["seed"], 5)
            self.assertNotEqual(json.loads(out)["steps"], sched["steps"])
            rc, out, err = run("benchmark-samples", "--input", td / "schedule.json", "--seed", "1")
            self.assertEqual(rc, 0, err)
            samples = json.loads(out)
            self.assertTrue(samples["synthetic"])
            self.assertEqual(len(samples["samples"]), 576)
            (td / "samples.json").write_text(out, encoding="utf-8")
            rc, out, err = run(
                "benchmark-summary",
                "--samples",
                td / "samples.json",
                "--verification",
                SAMPLES / "verification_dev.json",
                "--schedule",
                td / "schedule.json",
            )
            self.assertEqual(rc, 0, err)
            summ = json.loads(out)
            self.assertTrue(summ["comparable_across_engines"])
            self.assertEqual(summ["schedule_check"]["missing_steps"], 0)
            self.assertEqual(len(summ["per_sql_engine"]), 24)
            self.assertEqual(summ["percentile_phase"], "steady_only")
            self.assertNotIn("cold", out.lower())
            rc, out, err = run(
                "benchmark-summary",
                "--samples",
                td / "samples.json",
                "--verification",
                SAMPLES / "verification_unverified_dev.json",
            )
            self.assertEqual(rc, 0, err)
            self.assertFalse(json.loads(out)["comparable_across_engines"])
            rc, out, err = run("benchmark-summary", "--samples", td / "samples.json")
            self.assertEqual((rc, out), (2, ""))
            self.assertEqual(json.loads(err)["error"]["code"], "VERIFICATION_REQUIRED")


class TestCliEquivalence(unittest.TestCase):
    def test_equal_and_mismatch(self):
        rc, out, err = run("equivalence", "--input", SAMPLES / "equivalence_dev.json")
        self.assertEqual(rc, 0, err)
        self.assertTrue(json.loads(out)["equivalent"])
        rc, out, err = run("equivalence", "--input", SAMPLES / "equivalence_mismatch_dev.json", "--max-detail", "1")
        self.assertEqual(rc, 0, err)
        r = json.loads(out)
        self.assertFalse(r["equivalent"])
        self.assertEqual(r["ordering"]["satisfied"]["mysql"], False)

    def test_missing_file_exit_2(self):
        rc, out, err = run("equivalence", "--input", SAMPLES / "does_not_exist.json")
        self.assertEqual(rc, 2)
        self.assertEqual(json.loads(err)["error"]["code"], "INPUT_NOT_FOUND")


if __name__ == "__main__":
    unittest.main()
