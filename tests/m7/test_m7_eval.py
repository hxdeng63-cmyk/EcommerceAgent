"""Unit tests for evaluation/m7/m7_eval.py (standard-library unittest; synthetic data only).

Run from the repository root:  python -m unittest discover -s tests/m7 -t . -p test_m7_*.py -v
(discover is required: tests.m7 is a regular package, so "python -m unittest tests.m7" loads 0 tests)
Every expected value below is hand-computed from the closed form; none is copied from the implementation.
"""

import copy
import json
import sys
import unittest
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "evaluation" / "m7"))

import m7_eval as m7  # noqa: E402

SAMPLES = REPO / "evaluation" / "m7" / "samples"


def load(name):
    return json.loads((SAMPLES / name).read_text(encoding="utf-8"))


def _all_keys(obj, acc=None):
    acc = set() if acc is None else acc
    if isinstance(obj, dict):
        for k, v in obj.items():
            acc.add(str(k))
            _all_keys(v, acc)
    elif isinstance(obj, list):
        for v in obj:
            _all_keys(v, acc)
    return acc


def _assert_code(test, code, fn, *args, **kwargs):
    with test.assertRaises(m7.M7Error) as cm:
        fn(*args, **kwargs)
    test.assertEqual(cm.exception.code, code)


# --------------------------------------------------------------------------------------
# 1. Count-based proportion + Wilson interval
# --------------------------------------------------------------------------------------
class TestWilsonAndProportion(unittest.TestCase):
    def test_16_of_20_matches_closed_form(self):
        rep = m7.proportion_report({"name": "t", "numerator": 16, "denominator": 20})
        self.assertEqual(rep["status"], "ok")
        self.assertAlmostEqual(rep["rate"], 0.8)
        # Closed form (z = 1.959964): centre 0.751662 +/- half-width 0.167680 -> [0.583983, 0.919342];
        # the R2 chapter quotes ~58.4% / ~91.9%.
        self.assertAlmostEqual(rep["wilson_lo"], 0.584, places=3)
        self.assertAlmostEqual(rep["wilson_hi"], 0.919, places=3)
        self.assertTrue(rep["wilson_lo"] < 0.8 < rep["wilson_hi"])
        self.assertEqual(rep["interval"]["sides"], "two_sided")
        self.assertEqual(rep["interval"]["confidence"], 0.95)

    def test_20_of_20_matches_closed_form(self):
        rep = m7.proportion_report({"numerator": 20, "denominator": 20})
        self.assertAlmostEqual(rep["rate"], 1.0)
        z2 = m7.WILSON_Z95**2
        self.assertAlmostEqual(rep["wilson_lo"], 20 / (20 + z2), places=12)  # n / (n + z^2)
        self.assertAlmostEqual(rep["wilson_lo"], 0.8389, places=4)  # R2 chapter quotes ~83.9%
        self.assertEqual(rep["wilson_hi"], 1.0)  # clipped at 1

    def test_0_of_0_is_explicitly_undefined(self):
        rep = m7.proportion_report({"numerator": 0, "denominator": 0})
        self.assertEqual(rep["status"], "undefined")
        self.assertIsNone(rep["rate"])
        self.assertIsNone(rep["wilson_lo"])
        self.assertIsNone(rep["wilson_hi"])
        self.assertIsNone(m7.wilson_interval(0, 0)[0])

    def test_k_zero_upper_bound_closed_form(self):
        z2 = m7.WILSON_Z95**2
        lo0, hi0 = m7.wilson_interval(0, 20)
        self.assertEqual(lo0, 0.0)
        self.assertAlmostEqual(hi0, z2 / (20 + z2), places=12)

    def test_validation_failures(self):
        cases = [
            ("MISSING_FIELD", {}),
            ("MISSING_FIELD", {"numerator": 1}),
            ("MISSING_FIELD", {"numerator": 1, "denominator": None}),
            ("NOT_INTEGER", {"numerator": 1.0, "denominator": 2}),
            ("NOT_INTEGER", {"numerator": True, "denominator": 2}),
            ("NOT_INTEGER", {"numerator": 1, "denominator": "20"}),
            ("NEGATIVE_DENOMINATOR", {"numerator": 0, "denominator": -1}),
            ("NEGATIVE_NUMERATOR", {"numerator": -1, "denominator": 2}),
            ("NUMERATOR_EXCEEDS_DENOMINATOR", {"numerator": 21, "denominator": 20}),
        ]
        for code, item in cases:
            with self.subTest(code=code, item=item):
                _assert_code(self, code, m7.proportion_report, item)

    def test_sample_file(self):
        reports = [m7.proportion_report(it) for it in load("proportion_dev.json")["items"]]
        self.assertEqual([r["status"] for r in reports], ["ok", "ok", "undefined"])


# --------------------------------------------------------------------------------------
# 1b. Per-question mean Recall@k + template-group bootstrap
# --------------------------------------------------------------------------------------
class TestRecall(unittest.TestCase):
    def setUp(self):
        self.spec = load("recall_dev.json")

    def test_hand_computed_macro_and_micro(self):
        r = m7.recall_at_k_report(self.spec, seed=1, n_boot=200)
        self.assertEqual((r["n_questions"], r["n_groups"], r["failed_questions"]), (12, 4, 1))
        self.assertEqual((r["hits_total"], r["relevant_total"]), (24, 34))
        self.assertAlmostEqual(r["macro_recall_at_k"], 511 / 720, places=12)
        self.assertAlmostEqual(r["micro_recall_at_k"], 12 / 17, places=12)
        self.assertEqual(
            r["group_sizes"], {"T-late-rate": 3, "T-monthly-revenue": 4, "T-seller-state": 2, "T-top-category": 3}
        )
        self.assertEqual(r["interval"]["resample_unit"], "template_group")
        self.assertTrue(r["interval"]["with_replacement"])
        self.assertEqual((r["interval"]["seed"], r["interval"]["n_boot"]), (1, 200))
        lo, hi = r["interval"]["lo"], r["interval"]["hi"]
        self.assertTrue(0.0 <= lo < r["macro_recall_at_k"] < hi <= 1.0)

    def test_failed_question_stays_in_denominator(self):
        s = copy.deepcopy(self.spec)
        self.assertEqual(s["questions"][4]["status"], "failed")
        r = m7.recall_at_k_report(s, seed=1, n_boot=10)
        row = next(p for p in r["per_question"] if p["question_id"] == "dev-recall-005")
        self.assertEqual((row["recall_at_k"], row["status"]), (0.0, "failed"))
        self.assertEqual(r["n_questions"], 12)

    def test_bootstrap_replicates_reproducible_and_whole_groups(self):
        groups = {"A": [1.0], "B": [0.0, 0.0, 0.0]}
        r1 = m7.bootstrap_replicates(groups, 500, seed=7)
        r2 = m7.bootstrap_replicates(groups, 500, seed=7)
        r3 = m7.bootstrap_replicates(groups, 500, seed=8)
        self.assertEqual(r1, r2)
        self.assertNotEqual(r1, r3)
        allowed = {0.0, 0.25, 1.0}  # pooled mean of two whole groups drawn from {A(1q), B(3q)}
        self.assertTrue(all(any(abs(x - a) < 1e-12 for a in allowed) for x in r1))

    def test_seed_disclosed_and_no_wilson_anywhere(self):
        r = m7.recall_at_k_report(self.spec, seed=42, n_boot=50)
        self.assertEqual(r["interval"]["seed"], 42)
        self.assertEqual(r["interval"]["method"], "cluster_bootstrap_percentile")
        keys = _all_keys(r)
        self.assertFalse([k for k in keys if "wilson" in k.lower()], keys)

    def test_validation_failures(self):
        def setq(s, **kw):
            s["questions"][0].update(kw)

        cases = [
            ("BAD_K", lambda s: s.__setitem__("k", 0)),
            ("EMPTY_QUESTIONS", lambda s: s.__setitem__("questions", [])),
            ("DUPLICATE_QUESTION_ID", lambda s: s["questions"].append(copy.deepcopy(s["questions"][0]))),
            ("NOT_NON_EMPTY_STRING", lambda s: setq(s, template_group="")),
            ("BAD_STATUS", lambda s: setq(s, status="weird")),
            ("NOT_INTEGER", lambda s: setq(s, relevant_count=2.5)),
            ("BAD_RELEVANT_COUNT", lambda s: setq(s, relevant_count=0)),
            ("BAD_HITS", lambda s: setq(s, relevant_count=10, hits_at_k=6)),  # hits > k
            ("BAD_HITS", lambda s: setq(s, relevant_count=2, hits_at_k=3)),  # hits > relevant
            ("BAD_HITS", lambda s: setq(s, status="failed", hits_at_k=1)),  # failed must score 0
            ("MISSING_FIELD", lambda s: s["questions"][0].pop("hits_at_k")),
        ]
        for code, fn in cases:
            with self.subTest(code=code):
                s = copy.deepcopy(self.spec)
                fn(s)
                _assert_code(self, code, m7.recall_at_k_report, s, seed=1, n_boot=10)
        _assert_code(self, "BAD_N_BOOT", m7.recall_at_k_report, self.spec, seed=1, n_boot=0)


# --------------------------------------------------------------------------------------
# 2. Paired binary ablation + exact two-sided McNemar
# --------------------------------------------------------------------------------------
class TestMcNemar(unittest.TestCase):
    def test_hand_computed_values(self):
        m = m7.mcnemar_exact_two_sided(10, 2)
        self.assertAlmostEqual(m["p_value"], 158 / 4096, places=15)
        self.assertEqual(m["p_value_fraction"], "79/2048")
        m = m7.mcnemar_exact_two_sided(0, 0)
        self.assertEqual((m["p_value"], m["p_value_fraction"], m["note"]), (1.0, "1/1", "no_discordant_pairs"))
        self.assertEqual(m7.mcnemar_exact_two_sided(3, 3)["p_value"], 1.0)  # symmetric
        self.assertAlmostEqual(m7.mcnemar_exact_two_sided(5, 1)["p_value"], 7 / 32, places=15)  # 2*(1+6)/64
        self.assertEqual(m7.mcnemar_exact_two_sided(8, 0)["p_value"], 1 / 128)  # 2*C(8,0)/256
        self.assertEqual(m7.mcnemar_exact_two_sided(1, 0)["p_value"], 1.0)  # capped at 1


class TestPaired(unittest.TestCase):
    def setUp(self):
        self.spec = load("paired_dev.json")

    def test_hand_computed_summary(self):
        s, rows = m7.paired_ablation(self.spec)
        self.assertEqual((s["n_pairs"], s["wins"], s["losses"], s["ties"]), (20, 10, 2, 8))
        self.assertEqual((s["ties_both_pass"], s["ties_both_fail"]), (5, 3))
        self.assertEqual(s["net_change"], 8)
        self.assertAlmostEqual(s["net_change_rate"], 0.4)
        self.assertAlmostEqual(s["baseline_pass_rate"], 0.35)
        self.assertAlmostEqual(s["treatment_pass_rate"], 0.75)
        self.assertEqual((s["mcnemar"]["b_wins"], s["mcnemar"]["c_losses"]), (10, 2))
        self.assertAlmostEqual(s["mcnemar"]["p_value"], 79 / 2048, places=15)
        # paired_dev has 20 questions in 3 template groups: the exact p-value is kept, but no significance flag
        # is issued because the independence condition is not met (r3 fix A).
        self.assertIsNone(s["mcnemar"]["significant_at_0.05"])
        self.assertEqual(s["mcnemar"]["significance"], "withheld")
        self.assertEqual(s["other_config_keys_differing"], ["planner"])
        self.assertEqual(len(rows), 20)
        self.assertFalse(s["per_question_saved"])
        text = json.dumps(s)
        self.assertNotIn("devQ-p-", text)
        self.assertNotIn("question_id", text)

    def test_all_ties_gives_p_one(self):
        s = copy.deepcopy(self.spec)
        base = {b["question_id"]: b["success"] for b in s["baseline"]["results"]}
        for r in s["treatment"]["results"]:
            r["success"] = base[r["question_id"]]
        summ, rows = m7.paired_ablation(s)
        self.assertEqual((summ["wins"], summ["losses"], summ["ties"]), (0, 0, 20))
        self.assertEqual((summ["ties_both_pass"], summ["ties_both_fail"]), (7, 13))
        self.assertEqual(summ["net_change"], 0)
        self.assertEqual(summ["mcnemar"]["p_value"], 1.0)
        self.assertIsNone(summ["mcnemar"]["significant_at_0.05"])  # shared template groups -> withheld (r3 fix A)
        self.assertTrue(all(r["outcome"] == "tie" for r in rows))

    def test_rejections(self):
        cases = [
            ("CONFIG_MISMATCH", lambda s: s["treatment"]["config"].__setitem__("temperature", 0.7)),
            ("CONFIG_MISMATCH", lambda s: s["treatment"]["config"].__setitem__("question_set_id", "other")),
            ("CONFIG_KEY_MISSING", lambda s: s["treatment"]["config"].pop("prompt_version")),
            ("QUESTION_SET_MISMATCH", lambda s: s["treatment"]["results"].pop(3)),
            (
                "DUPLICATE_QUESTION_ID",
                lambda s: s["baseline"]["results"].append(copy.deepcopy(s["baseline"]["results"][0])),
            ),
            ("GROUP_MISMATCH", lambda s: s["treatment"]["results"][0].__setitem__("template_group", "OTHER")),
            ("NOT_BOOL", lambda s: s["baseline"]["results"][0].__setitem__("success", 1)),
            ("EMPTY_RESULTS", lambda s: s["baseline"].__setitem__("results", [])),
            ("ARM_INVALID", lambda s: s.pop("treatment")),
        ]
        for code, fn in cases:
            with self.subTest(code=code):
                s = copy.deepcopy(self.spec)
                fn(s)
                _assert_code(self, code, m7.paired_ablation, s)


# --------------------------------------------------------------------------------------
# 3. Development feedback: counts only
# --------------------------------------------------------------------------------------
class TestFeedback(unittest.TestCase):
    def setUp(self):
        self.items = load("feedback_dev.json")["items"]

    def test_counts_min_count_1(self):
        r = m7.build_feedback(self.items, min_count=1)
        self.assertEqual(set(r), set(m7.FEEDBACK_TOP_KEYS))
        self.assertEqual(r["total_items"], 17)
        c = r["categories"]
        self.assertEqual(
            {k: v["count"] for k, v in c.items()},
            {"route": 4, "computation": 5, "retrieval": 3, "citation": 2, "refusal": 1, "other_merged": 2},
        )
        self.assertEqual(c["other_merged"]["merged_distinct_labels"], 2)
        self.assertEqual(r["merged_predefined"], [])

    def test_min_count_merges_rare_predefined(self):
        r = m7.build_feedback(self.items, min_count=3)
        c = r["categories"]
        self.assertEqual(
            {k: v["count"] for k, v in c.items()}, {"route": 4, "computation": 5, "retrieval": 3, "other_merged": 5}
        )
        # citation (2) / refusal (1) are below min_count: merged (not shown as a misleading 0) but named in
        # merged_predefined, which only ever holds names from the fixed vocabulary.
        self.assertEqual(r["merged_predefined"], ["citation", "refusal"])
        self.assertEqual(c["other_merged"]["merged_distinct_labels"], 4)  # citation, refusal + 2 non-predefined
        self.assertEqual(r["min_count"], 3)

    def test_no_identifying_content_and_fixed_keys(self):
        r = m7.build_feedback(self.items)
        text = json.dumps(r, ensure_ascii=False)
        for tok in (
            "DEVQ-fb",
            "synthetic question text",
            "synthetic-seller",
            "2018-0",
            "free-form developer note",
            "synthetic-expected",
            "synthetic-actual",
            "T-dev",
            "markdown_format",
            "month_boundary",
        ):
            self.assertNotIn(tok, text, tok)
        self.assertEqual(set(r), set(m7.FEEDBACK_TOP_KEYS))
        for name, body in r["categories"].items():
            self.assertTrue(name in m7.PREDEFINED_CATEGORIES or name == m7.MERGED_KEY)
            self.assertTrue(set(body) <= {"count", "merged_distinct_labels"})

    def test_schema_rejects_extra_key_and_bad_category(self):
        r = m7.build_feedback(self.items)
        bad = dict(r)
        bad["question_id"] = "x"
        _assert_code(self, "FEEDBACK_SCHEMA_VIOLATION", m7.validate_feedback_schema, bad)
        bad2 = copy.deepcopy(r)
        bad2["categories"]["markdown_format"] = {"count": 1}
        _assert_code(self, "FEEDBACK_SCHEMA_VIOLATION", m7.validate_feedback_schema, bad2)

    def test_self_scan_refuses_when_input_token_collides_with_fixed_key(self):
        items = [dict(self.items[0], free_text="route")]
        _assert_code(self, "FORBIDDEN_CONTENT_LEAK", m7.build_feedback, items)

    def test_bad_inputs(self):
        _assert_code(self, "BAD_CATEGORY", m7.build_feedback, [{"error_category": ""}])
        _assert_code(self, "NOT_AN_OBJECT", m7.build_feedback, ["route"])
        _assert_code(self, "BAD_MIN_COUNT", m7.build_feedback, self.items, min_count=0)


# --------------------------------------------------------------------------------------
# 4. Benchmark schedule / summary / equivalence
# --------------------------------------------------------------------------------------
class TestBenchmarkSchedule(unittest.TestCase):
    def setUp(self):
        self.spec = load("benchmark_schedule_dev.json")

    def test_reproducible_and_phase_counts(self):
        a = m7.benchmark_schedule(self.spec)
        b = m7.benchmark_schedule(copy.deepcopy(self.spec))
        c = m7.benchmark_schedule(dict(self.spec, seed=1))
        self.assertEqual(a["steps"], b["steps"])
        self.assertNotEqual(a["steps"], c["steps"])
        self.assertEqual(a["n_steps"], 576)
        self.assertEqual(a["phase_counts"], {"first_run": 24, "warmup": 72, "steady": 480})
        self.assertEqual([s["seq"] for s in a["steps"]], list(range(576)))
        self.assertTrue(all(a["plan_conforms_to_r2"].values()))
        self.assertEqual(a["steps"][0]["phase"], "first_run")
        self.assertEqual(a["steps"][23]["phase"], "first_run")
        self.assertEqual(a["steps"][24]["phase"], "warmup")
        self.assertEqual(a["steps"][96]["phase"], "steady")
        pairs = sorted((q, e) for q in self.spec["sql_ids"] for e in self.spec["engines"])
        first = [s for s in a["steps"] if s["phase"] == "first_run"]
        self.assertEqual(sorted((s["sql_id"], s["engine"]) for s in first), pairs)  # exactly once per pair

    def test_steady_is_interleaved_not_blocked(self):
        a = m7.benchmark_schedule(self.spec)
        steady = [s["engine"] for s in a["steps"] if s["phase"] == "steady"]
        self.assertEqual((steady.count("doris"), steady.count("mysql")), (240, 240))
        changes = sum(1 for i in range(1, len(steady)) if steady[i] != steady[i - 1])
        self.assertGreater(changes, 150)
        pairs = sorted((q, e) for q in self.spec["sql_ids"] for e in self.spec["engines"])
        for i in range(0, 480, 24):  # each steady repetition = one shuffled pass over all pairs
            block = a["steps"][96 + i : 96 + i + 24]
            self.assertEqual(sorted((s["sql_id"], s["engine"]) for s in block), pairs)

    def test_rejections(self):
        _assert_code(self, "DUPLICATE_ENTRY", m7.benchmark_schedule, dict(self.spec, sql_ids=["a", "a"]))
        _assert_code(self, "BAD_REP_COUNT", m7.benchmark_schedule, dict(self.spec, warmup=0))
        _assert_code(self, "EMPTY_LIST", m7.benchmark_schedule, dict(self.spec, engines=[]))
        _assert_code(self, "MISSING_FIELD", m7.benchmark_schedule, {k: v for k, v in self.spec.items() if k != "seed"})


class TestBenchmarkSummary(unittest.TestCase):
    def setUp(self):
        self.sched = m7.benchmark_schedule(load("benchmark_schedule_dev.json"))
        self.verified = load("verification_dev.json")

    def _doc(self, **kw):
        return {"synthetic": True, "samples": m7.synthesize_samples(self.sched, seed=1, **kw)["samples"]}

    def test_percentile(self):
        xs = list(range(1, 101))
        self.assertEqual(m7.percentile(xs, 0.5), 50.5)
        self.assertAlmostEqual(m7.percentile(xs, 0.95), 95.05)
        self.assertEqual(m7.percentile([1, 2, 3, 4], 0.5), 2.5)
        self.assertEqual(m7.percentile([7], 0.95), 7.0)
        self.assertIsNone(m7.percentile([], 0.5))
        _assert_code(self, "BAD_QUANTILE", m7.percentile, xs, 1.5)

    def test_synthetic_roundtrip(self):
        doc = self._doc()
        self.assertEqual(len(doc["samples"]), 576)
        self.assertTrue(all(s["phase"] in m7.PHASES for s in doc["samples"]))
        self.assertTrue(
            all(
                (s["ok"] and s["latency_ms"] is not None) or (not s["ok"] and s["latency_ms"] is None)
                for s in doc["samples"]
            )
        )

    def test_phases_kept_apart_and_failures_excluded(self):
        s2 = copy.deepcopy(self._doc()["samples"])
        injected = 0
        for s in s2:
            if s["phase"] == "steady" and s["sql_id"] == "dev-sql-01" and s["engine"] == "doris" and injected < 2:
                s.update(ok=False, latency_ms=None, error="SYNTHETIC_INJECTED")
                injected += 1
        for s in s2:
            if s["phase"] == "first_run" and s["sql_id"] == "dev-sql-01" and s["engine"] == "doris":
                s["latency_ms"] = 10_000.0
            if s["phase"] == "warmup" and s["sql_id"] == "dev-sql-01" and s["engine"] == "doris":
                s["latency_ms"] = 20_000.0
        summ = m7.benchmark_summary({"synthetic": True, "samples": s2}, self.verified, self.sched)
        rec = next(r for r in summ["per_sql_engine"] if r["sql_id"] == "dev-sql-01" and r["engine"] == "doris")
        self.assertEqual(rec["first_run"]["latency_ms"], 10_000.0)
        self.assertEqual(rec["first_run"]["cache_state"], "unwarmed_uncontrolled")
        self.assertFalse(rec["first_run"]["included_in_steady_percentiles"])
        self.assertFalse(rec["warmup"]["included_in_steady_percentiles"])
        self.assertEqual(rec["warmup"]["n"], 3)
        self.assertEqual(
            (rec["steady"]["n"], rec["steady"]["failure_count"], rec["steady"]["percentile_sample_count"]), (20, 2, 18)
        )
        self.assertLess(rec["steady"]["p95_ms"], 10_000.0)
        self.assertLessEqual(rec["steady"]["p50_ms"], rec["steady"]["p95_ms"])
        self.assertLessEqual(rec["steady"]["min_ms"], rec["steady"]["p50_ms"])
        self.assertGreaterEqual(rec["steady"]["max_ms"], rec["steady"]["p95_ms"])
        self.assertEqual(summ["percentile_phase"], "steady_only")
        self.assertEqual(summ["anomalies"], [])
        self.assertEqual(
            summ["schedule_check"],
            {
                "checked": True,
                "scheduled_steps": 576,
                "samples": 576,
                "missing_steps": 0,
                "extra_samples": 0,
                "phase_or_target_mismatches": 0,
            },
        )
        self.assertNotIn("cold", json.dumps(summ).lower())

    def test_verification_required_and_gates_comparability(self):
        doc = self._doc()
        _assert_code(self, "VERIFICATION_REQUIRED", m7.benchmark_summary, doc, None)
        summ = m7.benchmark_summary(doc, load("verification_unverified_dev.json"), self.sched)
        self.assertFalse(summ["comparable_across_engines"])
        self.assertFalse(summ["verification"]["comparability_conditions"]["doris_cache_readback_verified"])
        self.assertFalse(summ["verification"]["comparability_conditions"]["model_verified"])
        self.assertTrue(any("NOT directly comparable" in w for w in summ["warnings"]))
        v = dict(self.verified)
        del v["hardware"]
        _assert_code(self, "VERIFICATION_INCOMPLETE", m7.benchmark_summary, doc, v)
        v = dict(self.verified)
        v["doris"] = dict(v["doris"], enable_sql_cache=True)
        self.assertFalse(m7.benchmark_summary(doc, v)["comparable_across_engines"])

    def test_rejections_and_schedule_cross_check(self):
        def variant(fn):
            d = self._doc()
            fn(d["samples"])
            return d

        cases = [
            ("EMPTY_SAMPLES", lambda rows: rows.clear()),
            ("BAD_PHASE", lambda rows: rows[0].__setitem__("phase", "cold_start")),
            ("FAILED_SAMPLE_HAS_LATENCY", lambda rows: rows[0].__setitem__("ok", False)),
            ("NOT_A_NON_NEGATIVE_NUMBER", lambda rows: rows[0].__setitem__("latency_ms", -1.0)),
            ("NOT_BOOL", lambda rows: rows[0].__setitem__("ok", "yes")),
            ("DUPLICATE_SEQ", lambda rows: rows.append(copy.deepcopy(rows[0]))),
        ]
        for code, fn in cases:
            with self.subTest(code=code):
                _assert_code(self, code, m7.benchmark_summary, variant(fn), self.verified, self.sched)
        d = variant(lambda rows: rows[30].__setitem__("phase", "steady"))
        summ = m7.benchmark_summary(d, self.verified, self.sched)
        self.assertEqual(summ["schedule_check"]["phase_or_target_mismatches"], 1)
        summ2 = m7.benchmark_summary(d, self.verified, None)
        self.assertEqual(summ2["schedule_check"], {"checked": False})
        _assert_code(self, "BAD_FAILURE_RATE", m7.synthesize_samples, self.sched, 1, 1.0)


class TestEquivalence(unittest.TestCase):
    def test_equal_multiset_with_decimal_null_and_order(self):
        r = m7.equivalence_report(load("equivalence_dev.json"))
        self.assertTrue(r["multiset_equal"])
        self.assertTrue(r["equivalent"])
        self.assertEqual(r["ordering"]["satisfied"], {"doris": True, "mysql": True})
        self.assertEqual((r["row_count_doris"], r["row_count_mysql"]), (4, 4))
        self.assertFalse(r["detail_truncated"])
        self.assertEqual(r["decimal_columns"], ["freight_value", "price"])

    def test_amount_mismatch_duplicate_and_sort_violation(self):
        r = m7.equivalence_report(load("equivalence_mismatch_dev.json"), max_detail=1)
        self.assertFalse(r["multiset_equal"])
        self.assertFalse(r["equivalent"])
        self.assertEqual((r["only_in_doris_count"], r["only_in_mysql_count"]), (1, 2))
        self.assertEqual(r["ordering"]["satisfied"], {"doris": True, "mysql": False})
        self.assertEqual(len(r["only_in_mysql"]), 1)
        self.assertTrue(r["detail_truncated"])
        self.assertEqual(r["only_in_doris"][0]["row"]["order_id"], "dev-o-1003")
        self.assertEqual(r["only_in_doris"][0]["missing_copies"], 1)
        r0 = m7.equivalence_report(load("equivalence_mismatch_dev.json"), max_detail=0)
        self.assertEqual((r0["only_in_doris"], r0["only_in_mysql"]), ([], []))
        self.assertTrue(r0["detail_truncated"])

    def test_decimal_is_exact_not_approximate(self):
        base = {
            "decimal_columns": ["amount"],
            "doris_rows": [{"id": "a", "amount": "100.005"}],
            "mysql_rows": [{"id": "a", "amount": "100.00"}],
        }
        self.assertFalse(m7.equivalence_report(base)["multiset_equal"])
        base["mysql_rows"][0]["amount"] = "100.0050"
        self.assertTrue(m7.equivalence_report(base)["multiset_equal"])
        base["mysql_rows"][0]["amount"] = 100.005
        self.assertTrue(m7.equivalence_report(base)["multiset_equal"])
        self.assertTrue(Decimal("100.005") == Decimal(repr(100.005)))
        base["mysql_rows"][0]["amount"] = "1.00005e2"
        self.assertTrue(m7.equivalence_report(base)["multiset_equal"])
        base["mysql_rows"][0]["amount"] = "100.00"
        base["doris_rows"][0]["amount"] = "100.01"
        self.assertFalse(m7.equivalence_report(base)["multiset_equal"])

    def test_null_is_not_zero_or_empty(self):
        def rows(v):
            return [{"id": "a", "amount": v}]

        for other in (0, "0", "0.00", 0.0):
            spec = {"decimal_columns": ["amount"], "doris_rows": rows(None), "mysql_rows": rows(other)}
            self.assertFalse(m7.equivalence_report(spec)["multiset_equal"], msg=repr(other))
        spec = {"decimal_columns": ["amount"], "doris_rows": rows(None), "mysql_rows": rows(None)}
        self.assertTrue(m7.equivalence_report(spec)["multiset_equal"])
        _assert_code(
            self,
            "BAD_DECIMAL",
            m7.equivalence_report,
            {"decimal_columns": ["amount"], "doris_rows": rows(None), "mysql_rows": rows("")},
        )
        self.assertFalse(
            m7.equivalence_report({"doris_rows": [{"id": "a", "note": None}], "mysql_rows": [{"id": "a", "note": ""}]})[
                "multiset_equal"
            ]
        )
        self.assertFalse(
            m7.equivalence_report({"doris_rows": [{"id": "a", "note": None}], "mysql_rows": [{"id": "a", "note": 0}]})[
                "multiset_equal"
            ]
        )

    def test_type_strict_for_non_decimal_columns(self):
        self.assertFalse(
            m7.equivalence_report({"doris_rows": [{"n": 1}], "mysql_rows": [{"n": 1.0}]})["multiset_equal"]
        )
        self.assertFalse(
            m7.equivalence_report({"doris_rows": [{"n": True}], "mysql_rows": [{"n": 1}]})["multiset_equal"]
        )
        self.assertFalse(
            m7.equivalence_report({"doris_rows": [{"n": "1"}], "mysql_rows": [{"n": 1}]})["multiset_equal"]
        )

    def test_order_free_without_contract_and_directional_contract(self):
        spec = {
            "doris_rows": [{"d": "2018-03-02"}, {"d": "2018-03-01"}],
            "mysql_rows": [{"d": "2018-03-01"}, {"d": "2018-03-02"}],
        }
        r = m7.equivalence_report(spec)
        self.assertTrue(r["equivalent"])
        self.assertIsNone(r["ordering"]["contract"])
        self.assertEqual(r["ordering"]["mode"], "unordered_multiset")
        spec["sort_contract"] = [["d", "desc"]]
        r = m7.equivalence_report(spec)
        self.assertEqual(r["ordering"]["satisfied"], {"doris": True, "mysql": False})
        self.assertFalse(r["equivalent"])
        spec2 = {
            "doris_rows": [{"d": None}, {"d": "a"}],
            "mysql_rows": [{"d": "a"}, {"d": None}],
            "sort_contract": [["d", "asc"]],
        }
        self.assertEqual(m7.equivalence_report(spec2)["ordering"]["satisfied"], {"doris": True, "mysql": False})
        self.assertEqual(m7.equivalence_report(spec2, max_detail=0)["only_in_doris"], [])
        # multi-column contract: primary equal -> secondary decides; tie order is free
        spec3 = {
            "doris_rows": [{"d": "x", "n": 2}, {"d": "x", "n": 1}, {"d": "y", "n": 9}],
            "mysql_rows": [{"d": "x", "n": 1}, {"d": "x", "n": 2}, {"d": "y", "n": 9}],
            "sort_contract": [["d", "asc"], ["n", "asc"]],
        }
        r = m7.equivalence_report(spec3)
        self.assertEqual(r["ordering"]["satisfied"], {"doris": False, "mysql": True})
        self.assertTrue(r["multiset_equal"])

    def test_rejections(self):
        cases = [
            ("COLUMN_MISMATCH", {"doris_rows": [{"a": 1}], "mysql_rows": [{"b": 1}]}),
            ("INCONSISTENT_COLUMNS", {"doris_rows": [{"a": 1}, {"b": 2}], "mysql_rows": [{"a": 1}]}),
            ("BAD_DECIMAL", {"decimal_columns": ["a"], "doris_rows": [{"a": "x"}], "mysql_rows": [{"a": "1"}]}),
            ("BAD_DECIMAL", {"decimal_columns": ["a"], "doris_rows": [{"a": True}], "mysql_rows": [{"a": "1"}]}),
            ("BAD_DECIMAL", {"decimal_columns": ["a"], "doris_rows": [{"a": "NaN"}], "mysql_rows": [{"a": "1"}]}),
            ("BAD_DECIMAL_COLUMNS", {"decimal_columns": ["zzz"], "doris_rows": [{"a": 1}], "mysql_rows": [{"a": 1}]}),
            (
                "BAD_SORT_CONTRACT",
                {"sort_contract": [["a", "sideways"]], "doris_rows": [{"a": 1}], "mysql_rows": [{"a": 1}]},
            ),
            ("BAD_SORT_CONTRACT", {"sort_contract": [], "doris_rows": [{"a": 1}], "mysql_rows": [{"a": 1}]}),
            (
                "BAD_SORT_CONTRACT",
                {"sort_contract": [["zzz", "asc"]], "doris_rows": [{"a": 1}], "mysql_rows": [{"a": 1}]},
            ),
            (
                "SORT_TYPE_MISMATCH",
                {"sort_contract": [["a", "asc"]], "doris_rows": [{"a": 1}, {"a": "1"}], "mysql_rows": [{"a": 1}]},
            ),
            ("UNSUPPORTED_CELL_TYPE", {"doris_rows": [{"a": [1]}], "mysql_rows": [{"a": 1}]}),
            ("NOT_A_LIST", {"doris_rows": {"a": 1}, "mysql_rows": [{"a": 1}]}),
            ("NOT_AN_OBJECT", {"doris_rows": [{"a": 1}, 5], "mysql_rows": [{"a": 1}]}),
        ]
        for code, spec in cases:
            with self.subTest(code=code):
                _assert_code(self, code, m7.equivalence_report, spec)


if __name__ == "__main__":
    unittest.main()
