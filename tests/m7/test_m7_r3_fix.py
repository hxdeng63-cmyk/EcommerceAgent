"""Regression tests for the r3 fixes (actual3) of evaluation/m7/m7_eval.py.

A. paired: significance is withheld when questions share a template_group; fixed config values must be
   non-empty and valid.
B. equivalence: JSON decimal text is compared exactly on the CLI path (no binary-float rounding first).
C. feedback: default min_count is 3 (rare predefined categories merge by default).

Synthetic data only, standard library only. Run from the repository root:
    python -m unittest discover -s tests/m7 -t . -p test_m7_r3_fix.py
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "evaluation" / "m7"))
import m7_eval as m7  # noqa: E402

SAMPLES = REPO / "evaluation" / "m7" / "samples"
CLI = REPO / "evaluation" / "m7" / "m7_eval.py"


def load(name):
    return json.loads((SAMPLES / name).read_text(encoding="utf-8"))


def run(*argv):
    p = subprocess.run(
        [sys.executable, str(CLI), *argv],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"},
        cwd=REPO,
    )
    return p.returncode, p.stdout, p.stderr


def code_of(fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except m7.M7Error as e:
        return e.code
    return None


def independent_spec(wins, losses, ties_pass=0, ties_fail=0):
    """Synthetic paired spec in which every question carries its own template_group."""
    plan = [(False, True)] * wins + [(True, False)] * losses + [(True, True)] * ties_pass + [(False, False)] * ties_fail
    base, treat = [], []
    for i, (b, t) in enumerate(plan, 1):
        qid, grp = f"devQ-x-{i:02d}", f"tpl-{i:02d}"
        base.append({"question_id": qid, "template_group": grp, "success": b})
        treat.append({"question_id": qid, "template_group": grp, "success": t})
    cfg = {
        "question_set_id": "dev-paired-independent-v1",
        "data_version": "dev-data-v1",
        "model": "synthetic-model-A",
        "prompt_version": "dev-prompt-v1",
        "permission_set": "dev-standard-permissions",
        "temperature": 0,
    }
    return {
        "synthetic": True,
        "baseline": {"config": dict(cfg), "results": base},
        "treatment": {"config": dict(cfg), "results": treat},
    }


# --------------------------------------------------------------------------------------
# A. paired: inference eligibility and fixed config values
# --------------------------------------------------------------------------------------
class TestPairedInference(unittest.TestCase):
    def test_shared_template_groups_withhold_significance(self):
        s, rows = m7.paired_ablation(load("paired_dev.json"))
        self.assertEqual((s["wins"], s["losses"], s["ties"]), (10, 2, 8))
        self.assertAlmostEqual(s["mcnemar"]["p_value"], 79 / 2048, places=15)  # exact value is still reported
        self.assertIsNone(s["mcnemar"]["significant_at_0.05"])
        self.assertEqual(s["mcnemar"]["significance"], "withheld")
        inf = s["inference"]
        self.assertEqual(
            (inf["condition_satisfied"], inf["template_group_count"], inf["questions_per_template_group_max"]),
            (False, 3, 7),
        )
        self.assertEqual(
            inf["template_groups_with_multiple_questions"],
            [
                {"template_group": "G-logistics", "n_questions": 7},
                {"template_group": "G-monthly", "n_questions": 7},
                {"template_group": "G-review", "n_questions": 6},
            ],
        )
        self.assertIn("withheld", inf["reason"])
        self.assertEqual(len(rows), 20)
        self.assertNotIn("devQ-p-", json.dumps(s))

    def test_independent_questions_get_exact_mcnemar_flag(self):
        # b = 0, c = 5: p = 2 * C(5, 0) / 2^5 = 1/16 = 0.0625 -> not significant, as a real boolean
        s, _ = m7.paired_ablation(independent_spec(0, 5))
        self.assertEqual((s["mcnemar"]["b_wins"], s["mcnemar"]["c_losses"]), (0, 5))
        self.assertEqual((s["mcnemar"]["p_value"], s["mcnemar"]["p_value_fraction"]), (0.0625, "1/16"))
        self.assertIs(s["mcnemar"]["significant_at_0.05"], False)
        self.assertEqual(s["mcnemar"]["significance"], "computed")
        self.assertTrue(s["inference"]["condition_satisfied"])
        self.assertEqual((s["inference"]["template_group_count"], s["n_pairs"]), (5, 5))
        self.assertEqual(s["inference"]["template_groups_with_multiple_questions"], [])
        # six discordant pairs in one direction: p = 2 * C(6, 0) / 2^6 = 1/32 -> significant
        s6, _ = m7.paired_ablation(independent_spec(6, 0))
        self.assertEqual((s6["mcnemar"]["p_value_fraction"], s6["mcnemar"]["significant_at_0.05"]), ("1/32", True))
        self.assertEqual(m7.paired_ablation(independent_spec(0, 6))[0]["mcnemar"]["p_value"], 0.03125)
        # all ties on independent questions: p = 1, flag False
        st, _ = m7.paired_ablation(independent_spec(0, 0, ties_pass=3, ties_fail=2))
        self.assertEqual((st["mcnemar"]["p_value"], st["mcnemar"]["significant_at_0.05"]), (1.0, False))
        self.assertEqual((st["ties_both_pass"], st["ties_both_fail"]), (3, 2))

    def test_one_shared_group_is_enough_to_withhold(self):
        spec = independent_spec(8, 0)
        for r in spec["baseline"]["results"][:2] + spec["treatment"]["results"][:2]:
            r["template_group"] = "tpl-shared"
        s, _ = m7.paired_ablation(spec)
        self.assertEqual(s["mcnemar"]["p_value_fraction"], "1/128")
        self.assertIsNone(s["mcnemar"]["significant_at_0.05"])
        self.assertEqual(
            (s["inference"]["template_group_count"], s["inference"]["questions_per_template_group_max"]), (7, 2)
        )
        self.assertEqual(
            s["inference"]["template_groups_with_multiple_questions"],
            [{"template_group": "tpl-shared", "n_questions": 2}],
        )

    def test_fixed_config_values_must_be_non_empty_and_valid(self):
        bad = [
            ("question_set_id", None),
            ("question_set_id", ""),
            ("question_set_id", "   "),
            ("permission_set", []),
            ("permission_set", {}),
            ("data_version", ()),
            ("temperature", None),
            ("temperature", ""),
            ("temperature", True),
            ("temperature", "0"),
            ("temperature", float("nan")),
            ("temperature", float("inf")),
            ("model", float("nan")),
        ]
        for key, val in bad:
            with self.subTest(key=key, val=repr(val)):
                s = independent_spec(1, 0)
                s["baseline"]["config"][key] = val
                s["treatment"]["config"][key] = val  # identical in both arms, but empty / invalid
                self.assertEqual(code_of(m7.paired_ablation, s), "CONFIG_VALUE_INVALID")
        s = independent_spec(1, 0)
        s["treatment"]["config"]["model"] = ""  # rejected before any mismatch verdict
        self.assertEqual(code_of(m7.paired_ablation, s), "CONFIG_VALUE_INVALID")
        for key, val in (
            ("temperature", 0),
            ("temperature", 0.0),
            ("temperature", Decimal("0.7")),
            ("permission_set", ["dev-read"]),
            ("data_version", 3),
        ):
            with self.subTest(valid=f"{key}={val!r}"):
                s = independent_spec(1, 0)
                s["baseline"]["config"][key] = val
                s["treatment"]["config"][key] = val
                self.assertEqual(m7.paired_ablation(s)[0]["n_pairs"], 1)


# --------------------------------------------------------------------------------------
# B. equivalence: exact decimal comparison
# --------------------------------------------------------------------------------------
class TestEquivalenceExactDecimal(unittest.TestCase):
    def spec(self, doris, mysql):
        return {
            "sql_id": "dev-sql-precise",
            "decimal_columns": ["price"],
            "doris_rows": [{"order_id": "dev-o-1", "price": doris}],
            "mysql_rows": [{"order_id": "dev-o-1", "price": mysql}],
        }

    def test_api_decimal_is_exact(self):
        r = m7.equivalence_report(self.spec(Decimal("9007199254740992.01"), Decimal("9007199254740992.03")))
        self.assertFalse(r["multiset_equal"])
        self.assertEqual((r["only_in_doris_count"], r["only_in_mysql_count"]), (1, 1))
        self.assertEqual(r["decimal_input_precision"]["mode"], "exact_decimal")
        self.assertTrue(
            m7.equivalence_report(self.spec(Decimal("9007199254740992.01"), Decimal("9007199254740992.010")))[
                "multiset_equal"
            ]
        )
        # int and numeric strings are exact too
        self.assertTrue(m7.equivalence_report(self.spec(9007199254740992, "9007199254740992.000"))["multiset_equal"])

    def test_api_float_boundary_is_declared_not_recovered(self):
        a, b = 9007199254740992.01, 9007199254740992.03  # both literals are the same binary float
        self.assertEqual(a, b)
        r = m7.equivalence_report(self.spec(a, b))
        self.assertTrue(r["multiset_equal"])  # cannot be told apart once the number text is gone
        self.assertEqual(r["decimal_input_precision"]["mode"], "float_repr_mixed")
        self.assertIn("precision was lost", r["decimal_input_precision"]["note"])
        r2 = m7.equivalence_report(self.spec(Decimal("100.005"), 100.005))
        self.assertTrue(r2["multiset_equal"])
        self.assertEqual(r2["decimal_input_precision"]["mode"], "float_repr_mixed")

    def test_load_json_exact_decimals(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "x.json"
            p.write_text(
                '{"price": 9007199254740992.01, "q": 100.005, "n": 1.50, "i": 3, "s": "1.5"}', encoding="utf-8"
            )
            exact = m7._load_json(p, exact_decimals=True)
            plain = m7._load_json(p)
        self.assertEqual(exact["price"], Decimal("9007199254740992.01"))
        self.assertEqual((exact["q"], exact["n"]), (Decimal("100.005"), Decimal("1.50")))
        self.assertIs(type(exact["i"]), int)
        self.assertEqual(exact["s"], "1.5")
        self.assertIs(type(plain["price"]), float)  # every other command keeps the default parse
        self.assertEqual(plain["price"], 9007199254740992.0)

    def test_non_decimal_columns_keep_float_semantics(self):
        r = m7.equivalence_report(
            {"doris_rows": [{"n": Decimal("1.50"), "s": "1.5"}], "mysql_rows": [{"n": Decimal("1.5"), "s": "1.5"}]}
        )
        self.assertTrue(r["multiset_equal"])
        self.assertEqual(r["decimal_input_precision"]["mode"], "exact_decimal")
        self.assertFalse(
            m7.equivalence_report({"doris_rows": [{"n": 1}], "mysql_rows": [{"n": Decimal("1.0")}]})["multiset_equal"]
        )
        self.assertFalse(
            m7.equivalence_report({"doris_rows": [{"n": Decimal("1.0")}], "mysql_rows": [{"n": "1.0"}]})[
                "multiset_equal"
            ]
        )
        sp = {
            "doris_rows": [{"d": Decimal("2.5")}, {"d": Decimal("1.5")}],
            "mysql_rows": [{"d": Decimal("1.5")}, {"d": Decimal("2.5")}],
            "sort_contract": [["d", "asc"]],
        }
        self.assertEqual(m7.equivalence_report(sp)["ordering"]["satisfied"], {"doris": False, "mysql": True})

    def test_detail_rows_render_exact_strings_and_serialize(self):
        r = m7.equivalence_report(
            self.spec(Decimal("9007199254740992.01"), Decimal("9007199254740992.03")), max_detail=1
        )
        self.assertEqual(r["only_in_doris"][0]["row"]["price"], Decimal("9007199254740992.01"))
        text = json.dumps(r, default=m7._json_default)
        self.assertIn('"price": "9007199254740992.01"', text)
        self.assertEqual(json.loads(text)["only_in_mysql"][0]["row"]["price"], "9007199254740992.03")
        # non-decimal columns in detail rows keep their JSON number type
        sp = {
            "doris_rows": [{"id": "a", "ratio": Decimal("1.5"), "note": "x"}],
            "mysql_rows": [{"id": "a", "ratio": Decimal("2.5"), "note": "x"}],
        }
        self.assertIs(type(m7.equivalence_report(sp)["only_in_doris"][0]["row"]["ratio"]), float)

    def test_ordinary_samples_unchanged(self):
        self.assertTrue(m7.equivalence_report(load("equivalence_dev.json"))["equivalent"])
        self.assertFalse(m7.equivalence_report(load("equivalence_mismatch_dev.json"))["equivalent"])


# --------------------------------------------------------------------------------------
# C. feedback: default rare-category merge
# --------------------------------------------------------------------------------------
class TestFeedbackDefaultMerge(unittest.TestCase):
    def setUp(self):
        self.items = load("feedback_dev.json")["items"]

    def test_default_is_three(self):
        self.assertEqual(m7.DEFAULT_MIN_COUNT, 3)
        r = m7.build_feedback(self.items)
        self.assertEqual(r["min_count"], 3)
        self.assertEqual(r["merged_predefined"], ["citation", "refusal"])
        self.assertEqual(
            {k: v["count"] for k, v in r["categories"].items()},
            {"route": 4, "computation": 5, "retrieval": 3, "other_merged": 5},
        )
        self.assertEqual(set(r), set(m7.FEEDBACK_TOP_KEYS))

    def test_explicit_one_keeps_predefined_labels(self):
        r = m7.build_feedback(self.items, min_count=1)
        self.assertEqual((r["min_count"], r["merged_predefined"]), (1, []))
        self.assertEqual(r["categories"]["refusal"], {"count": 1})
        self.assertEqual(code_of(m7.build_feedback, self.items, min_count=0), "BAD_MIN_COUNT")


# --------------------------------------------------------------------------------------
# CLI regressions on the same inputs the pre-fix repro used
# --------------------------------------------------------------------------------------
class TestCliR3(unittest.TestCase):
    def test_paired_significance_flag(self):
        rc, out, err = run("paired", "--input", str(SAMPLES / "paired_dev.json"))
        self.assertEqual(rc, 0, err)
        s = json.loads(out)
        self.assertEqual(s["schema"], "m7_r2_offline_v2")
        self.assertAlmostEqual(s["mcnemar"]["p_value"], 79 / 2048, places=15)
        self.assertIsNone(s["mcnemar"]["significant_at_0.05"])
        self.assertEqual(s["inference"]["condition_satisfied"], False)
        rc, out, err = run("paired", "--input", str(SAMPLES / "paired_independent_dev.json"))
        self.assertEqual(rc, 0, err)
        s = json.loads(out)
        self.assertEqual((s["mcnemar"]["p_value_fraction"], s["mcnemar"]["significant_at_0.05"]), ("1/32", True))
        self.assertEqual((s["inference"]["condition_satisfied"], s["inference"]["template_group_count"]), (True, 6))
        rc, out, err = run("paired", "--input", str(SAMPLES / "paired_independent_loss_dev.json"))
        self.assertEqual(rc, 0, err)
        s = json.loads(out)
        self.assertEqual((s["mcnemar"]["p_value"], s["mcnemar"]["significant_at_0.05"]), (0.0625, False))

    def test_paired_config_empty_rejected_exit_2(self):
        rc, out, err = run("paired", "--input", str(SAMPLES / "paired_config_empty_dev.json"))
        self.assertEqual((rc, out), (2, ""))
        e = json.loads(err)["error"]
        self.assertEqual(e["code"], "CONFIG_VALUE_INVALID")
        self.assertIn("question_set_id", e["message"])

    def test_equivalence_exact_decimal_cli(self):
        rc, out, err = run("equivalence", "--input", str(SAMPLES / "equivalence_precise_mismatch_dev.json"))
        self.assertEqual(rc, 0, err)
        r = json.loads(out)
        self.assertFalse(r["equivalent"])
        self.assertFalse(r["multiset_equal"])
        self.assertEqual((r["only_in_doris_count"], r["only_in_mysql_count"]), (1, 1))
        self.assertEqual(r["decimal_input_precision"]["mode"], "exact_decimal")
        self.assertEqual(r["only_in_doris"][0]["row"]["price"], "9007199254740992.01")
        self.assertEqual(r["only_in_mysql"][0]["row"]["price"], "9007199254740992.03")
        rc, out, err = run("equivalence", "--input", str(SAMPLES / "equivalence_precise_equal_dev.json"))
        self.assertEqual(rc, 0, err)
        r = json.loads(out)
        self.assertTrue(r["equivalent"])
        self.assertEqual(r["decimal_input_precision"]["mode"], "exact_decimal")

    def test_feedback_default_cli(self):
        rc, out, err = run("feedback", "--input", str(SAMPLES / "feedback_dev.json"))
        self.assertEqual(rc, 0, err)
        r = json.loads(out)
        self.assertEqual((r["min_count"], r["merged_predefined"]), (3, ["citation", "refusal"]))
        self.assertEqual(r["categories"]["other_merged"], {"count": 5, "merged_distinct_labels": 4})
        rc, out, err = run("feedback", "--input", str(SAMPLES / "feedback_dev.json"), "--min-count", "1")
        self.assertEqual(rc, 0, err)
        r = json.loads(out)
        self.assertEqual((r["min_count"], r["merged_predefined"]), (1, []))


if __name__ == "__main__":
    unittest.main(verbosity=2)
