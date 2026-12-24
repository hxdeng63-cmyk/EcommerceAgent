# -*- coding: utf-8 -*-
"""M7 R2 offline evaluation tooling (CommerceAgent R2 - M7 isolation chapter + performance chapter).

Discipline
----------
* Standard library only; synthetic fixtures live under ``samples/``. Nothing here is a real measurement.
* No DB / RAGFlow / network / connectors. No held-out question, answer or private config is read.
* Historical M4 / M5 / U3 development sets are NOT a new held-out set and are not consumed here.

Sub-commands
------------
proportion          counts -> rate + two-sided 95% Wilson score interval (n=0 -> ``undefined``)
recall              per-question mean Recall@k + percentile cluster bootstrap over template groups
                    (fixed seed, group count disclosed; a Wilson interval is never computed here)
paired              same-question binary ablation -> win / tie / loss, net change, exact two-sided McNemar
feedback            error-category counts only (route / computation / retrieval / citation / refusal + merged rare)
benchmark-schedule  reproducible interleaved schedule: first_run -> warmup -> steady
benchmark-samples   SYNTHETIC latency fixtures generated from a schedule (CLI verification only)
benchmark-summary   P50 / P95 from steady samples only, failure counts, verification gates supplied as input
equivalence         Doris vs MySQL reconciliation: exact decimal, NULL-aware unordered multiset, sort contract

Exit codes: 0 ok, 2 validation / contract error, 3 forbidden-content leak detected in feedback output.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "m7_r2_offline_v2"
# v2 (r3 fix): paired.report adds `inference` and `mcnemar.significance`; `mcnemar.significant_at_0.05` is
# null when template groups are shared. equivalence adds `decimal_input_precision` and renders decimal values in
# detail rows as exact strings. feedback default min_count is 3 (documented in the output as `min_count`).
# Same constant as the public reference implementation in services/analysis_surface.py (WILSON_Z95).
WILSON_Z95 = 1.959963984540054
CONFIDENCE = 0.95

PREDEFINED_CATEGORIES = ("route", "computation", "retrieval", "citation", "refusal")
MERGED_KEY = "other_merged"
FEEDBACK_SCHEMA = "m7_dev_feedback_v1"
FEEDBACK_TOP_KEYS = ("schema", "generated_by", "total_items", "min_count", "predefined_categories", "merged_predefined", "categories")
# Input fields that may carry identifying content. They are never copied into the feedback document and
# every string under them is scanned against the serialized output before the document is returned.
FORBIDDEN_SOURCE_FIELDS = ("question_id", "question_text", "entities", "months", "free_text",
                           "expected", "actual", "sample", "input_text", "answer", "note")
MIN_TOKEN_LEN = 3
# R2 rare-category merge: a predefined category with 1 or 2 items is folded into other_merged by default.
# An explicit --min-count 1 keeps every predefined label separate; the value in force is echoed as `min_count`.
DEFAULT_MIN_COUNT = 3

PAIRED_REQUIRED_CONFIG_KEYS = ("question_set_id", "data_version", "model", "prompt_version",
                               "permission_set", "temperature")

PHASES = ("first_run", "warmup", "steady")
# The first run is un-warmed; cache state is NOT controlled by this tool, so it is never presented as a
# cache-free start. This is the only cache label the tool emits for first-run samples.
FIRST_RUN_CACHE_STATE = "unwarmed_uncontrolled"
PERCENTILE_METHOD = "linear_interpolation_rank_(n-1)*q"

VERIFICATION_TOP_KEYS = ("status", "model", "hardware", "doris", "mysql", "app_result_cache_bypassed")

EXIT_OK = 0
EXIT_ERROR = 2
EXIT_LEAK = 3


class M7Error(Exception):
    """Validation / contract failure carrying a stable machine-readable code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


# --------------------------------------------------------------------------------------
# Shared validation helpers
# --------------------------------------------------------------------------------------
def _require_int(value: Any, field: str) -> int:
    if value is None:
        raise M7Error("MISSING_FIELD", f"{field} is required")
    if isinstance(value, bool) or not isinstance(value, int):
        raise M7Error("NOT_INTEGER", f"{field} must be an int, got {type(value).__name__}")
    return value


def _require_bool(value: Any, field: str) -> bool:
    if value is None:
        raise M7Error("MISSING_FIELD", f"{field} is required")
    if not isinstance(value, bool):
        raise M7Error("NOT_BOOL", f"{field} must be a bool, got {type(value).__name__}")
    return value


def _require_str(value: Any, field: str) -> str:
    if value is None:
        raise M7Error("MISSING_FIELD", f"{field} is required")
    if not isinstance(value, str) or not value.strip():
        raise M7Error("NOT_NON_EMPTY_STRING", f"{field} must be a non-empty string")
    return value


def _require_number(value: Any, field: str) -> float:
    if value is None:
        raise M7Error("MISSING_FIELD", f"{field} is required")
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise M7Error("NOT_A_NON_NEGATIVE_NUMBER", f"{field} must be a finite non-negative number, got {value!r}")
    return float(value)


def percentile(values: Any, q: float) -> float | None:
    """Linear-interpolation percentile on the sorted order statistics: rank = (n-1)*q.

    Returns None for an empty sample. Used for both the bootstrap interval and P50 / P95.
    """
    if isinstance(q, bool) or not isinstance(q, (int, float)) or not 0.0 <= q <= 1.0:
        raise M7Error("BAD_QUANTILE", f"q must lie within [0, 1], got {q!r}")
    xs = sorted(float(v) for v in values)
    if not xs:
        return None
    if len(xs) == 1:
        return xs[0]
    rank = (len(xs) - 1) * float(q)
    lo_i, hi_i = math.floor(rank), math.ceil(rank)
    if lo_i == hi_i:
        return xs[lo_i]
    return xs[lo_i] + (rank - lo_i) * (xs[hi_i] - xs[lo_i])


# --------------------------------------------------------------------------------------
# 1. Count-based proportion: two-sided 95% Wilson score interval
# --------------------------------------------------------------------------------------
def wilson_interval(k: int, n: int, z: float = WILSON_Z95) -> tuple[float | None, float | None]:
    """Wilson score interval, two-sided. ``n == 0`` -> ``(None, None)``.

    Same closed form as ``services/analysis_surface.py::wilson_interval`` (public reference).
    """
    if n == 0:
        return None, None
    p = k / n
    z2 = z * z
    denom = 1 + z2 / n
    center = (p + z2 / (2 * n)) / denom
    half = (z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n))) / denom
    return max(0.0, center - half), min(1.0, center + half)


def proportion_report(item: dict) -> dict:
    """Validate numerator / denominator and report rate + two-sided 95% Wilson interval.

    Rules: both must be ints (bool rejected), 0 <= k <= n. ``n == 0`` is an explicit ``undefined`` status,
    never a silent null or a zero. A missing field is a failure.
    """
    if not isinstance(item, dict):
        raise M7Error("NOT_AN_OBJECT", "proportion item must be an object")
    missing = [f for f in ("numerator", "denominator") if f not in item or item[f] is None]
    if missing:
        raise M7Error("MISSING_FIELD", f"missing {missing}")
    k = _require_int(item["numerator"], "numerator")
    n = _require_int(item["denominator"], "denominator")
    if n < 0:
        raise M7Error("NEGATIVE_DENOMINATOR", f"denominator must be >= 0, got {n}")
    if k < 0:
        raise M7Error("NEGATIVE_NUMERATOR", f"numerator must be >= 0, got {k}")
    if k > n:
        raise M7Error("NUMERATOR_EXCEEDS_DENOMINATOR", f"numerator {k} > denominator {n}")
    base = {"schema": SCHEMA_VERSION, "name": item.get("name"), "numerator": k, "denominator": n}
    if n == 0:
        return {**base, "status": "undefined", "rate": None, "wilson_lo": None, "wilson_hi": None,
                "interval": None, "reason": "denominator_is_zero"}
    lo, hi = wilson_interval(k, n)
    return {**base, "status": "ok", "rate": k / n, "wilson_lo": lo, "wilson_hi": hi,
            "interval": {"method": "wilson_score", "sides": "two_sided", "confidence": CONFIDENCE, "z": WILSON_Z95},
            "scope_note": "valid for counts of independent binary outcomes; must not be applied to an averaged recall"}


# --------------------------------------------------------------------------------------
# 1b. Per-question mean Recall@k with template-group cluster bootstrap
# --------------------------------------------------------------------------------------
def bootstrap_replicates(group_values: dict[str, list[float]], n_boot: int, seed: int) -> list[float]:
    """Draw ``len(groups)`` whole template groups with replacement, ``n_boot`` times; return the pooled per-question mean of each draw."""
    names = sorted(group_values)
    rng = random.Random(seed)
    out: list[float] = []
    for _ in range(n_boot):
        drawn = rng.choices(names, k=len(names))
        vals = [v for g in drawn for v in group_values[g]]
        out.append(sum(vals) / len(vals))
    return out


def recall_at_k_report(spec: dict, seed: int, n_boot: int, default_k: int = 5) -> dict:
    """Per-question recall = hits@k / |relevant| (a failed question scores 0 and stays in the denominator).

    macro = mean of per-question recall; the interval is a percentile cluster bootstrap over template
    groups (fixed seed, group count disclosed). This is NOT a binomial proportion, so no Wilson interval
    exists anywhere in this report.
    """
    if not isinstance(spec, dict):
        raise M7Error("NOT_AN_OBJECT", "recall input must be an object")
    k = _require_int(spec.get("k", default_k), "k")
    if k < 1:
        raise M7Error("BAD_K", f"k must be >= 1, got {k}")
    n_boot = _require_int(n_boot, "n_boot")
    if n_boot < 1:
        raise M7Error("BAD_N_BOOT", f"n_boot must be >= 1, got {n_boot}")
    seed = _require_int(seed, "seed")
    questions = spec.get("questions")
    if not isinstance(questions, list) or not questions:
        raise M7Error("EMPTY_QUESTIONS", "recall input must hold a non-empty 'questions' list")

    seen: set[str] = set()
    per: list[dict] = []
    groups: dict[str, list[float]] = defaultdict(list)
    failed = 0
    hits_total = 0
    rel_total = 0
    for q in questions:
        if not isinstance(q, dict):
            raise M7Error("NOT_AN_OBJECT", "every question must be an object")
        qid = _require_str(q.get("question_id"), "question_id")
        if qid in seen:
            raise M7Error("DUPLICATE_QUESTION_ID", "duplicate question_id in recall input")
        seen.add(qid)
        grp = _require_str(q.get("template_group"), "template_group")
        rel = _require_int(q.get("relevant_count"), "relevant_count")
        hits = _require_int(q.get("hits_at_k"), "hits_at_k")
        status = q.get("status", "ok")
        if status not in ("ok", "failed"):
            raise M7Error("BAD_STATUS", "status must be 'ok' or 'failed'")
        if rel < 1:
            raise M7Error("BAD_RELEVANT_COUNT", "relevant_count must be >= 1")
        if hits < 0 or hits > rel or hits > k:
            raise M7Error("BAD_HITS", "hits_at_k must lie within [0, min(relevant_count, k)]")
        if status == "failed" and hits != 0:
            raise M7Error("BAD_HITS", "a failed question must carry hits_at_k = 0")
        if status == "failed":
            failed += 1
        recall = hits / rel
        per.append({"question_id": qid, "template_group": grp, "relevant_count": rel,
                    "hits_at_k": hits, "status": status, "recall_at_k": recall})
        groups[grp].append(recall)
        hits_total += hits
        rel_total += rel

    macro = sum(p["recall_at_k"] for p in per) / len(per)
    micro = hits_total / rel_total
    replicates = bootstrap_replicates(groups, n_boot, seed)
    lo, hi = percentile(replicates, 0.025), percentile(replicates, 0.975)
    return {
        "schema": SCHEMA_VERSION, "metric": "recall_at_k", "k": k,
        "n_questions": len(per), "n_groups": len(groups),
        "group_sizes": {g: len(v) for g, v in sorted(groups.items())},
        "failed_questions": failed, "hits_total": hits_total, "relevant_total": rel_total,
        "macro_recall_at_k": macro, "micro_recall_at_k": micro,
        "interval": {
            "method": "cluster_bootstrap_percentile", "resample_unit": "template_group",
            "with_replacement": True, "n_boot": n_boot, "seed": seed, "confidence": CONFIDENCE,
            "lo": lo, "hi": hi, "percentile_method": PERCENTILE_METHOD,
        },
        "per_question": per,
        "scope_note": "macro = mean of per-question recall; micro = sum(hits)/sum(relevant); they differ by "
                      "construction and are reported apart. The interval resamples whole template groups because "
                      "same-template questions are correlated. A mean recall is not a binomial proportion: no "
                      "Wilson interval is computed or permitted for it.",
    }


# --------------------------------------------------------------------------------------
# 2. Same-question paired binary ablation + exact two-sided McNemar
# --------------------------------------------------------------------------------------
def _index_arm(arm: str, results: Any) -> dict[str, dict]:
    if not isinstance(results, list) or not results:
        raise M7Error("EMPTY_RESULTS", f"{arm} results must be a non-empty list")
    idx: dict[str, dict] = {}
    for r in results:
        if not isinstance(r, dict):
            raise M7Error("NOT_AN_OBJECT", f"{arm} results entries must be objects")
        qid = _require_str(r.get("question_id"), f"{arm}.question_id")
        if qid in idx:
            raise M7Error("DUPLICATE_QUESTION_ID", f"{arm} arm has a duplicate question_id")
        idx[qid] = {"template_group": _require_str(r.get("template_group"), f"{arm}.template_group"),
                    "success": _require_bool(r.get("success"), f"{arm}.success")}
    return idx


def mcnemar_exact_two_sided(wins: int, losses: int) -> dict:
    """Exact two-sided McNemar on discordant pairs: p = min(1, 2 * P(X <= min(b, c))), X ~ Binomial(b+c, 1/2).

    Computed with exact integer / Fraction arithmetic; the float is only the final rendering.
    No discordant pairs -> p = 1.0 (nothing to test), stated explicitly.
    """
    n_disc = wins + losses
    if n_disc == 0:
        return {"discordant_pairs": 0, "p_value": 1.0, "p_value_fraction": "1/1", "note": "no_discordant_pairs"}
    tail = sum(math.comb(n_disc, i) for i in range(min(wins, losses) + 1))
    frac = min(Fraction(1), Fraction(2 * tail, 2 ** n_disc))
    return {"discordant_pairs": n_disc, "p_value": float(frac),
            "p_value_fraction": f"{frac.numerator}/{frac.denominator}"}


def _require_config_value(key: str, value: Any, arm: str) -> None:
    """A fixed metadata value must be a non-empty value of its own type (checked per arm).

    Both arms being null / "" / [] at once is not a fixed setting but an undeclared one, so equality of the two
    arms alone is not enough. ``temperature`` must be a finite real number (bool, NaN and inf are rejected).
    """
    where = f"{arm}.config.{key}"
    if value is None or (isinstance(value, str) and not value.strip()) or (
            isinstance(value, (list, tuple, set, frozenset, dict)) and len(value) == 0):
        raise M7Error("CONFIG_VALUE_INVALID", f"{where} must be a non-empty value (got {value!r})")
    if key == "temperature":
        if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
            raise M7Error("CONFIG_VALUE_INVALID", f"{where} must be a finite number (got {value!r})")
    if isinstance(value, float) and not math.isfinite(value):
        raise M7Error("CONFIG_VALUE_INVALID", f"{where} must be finite (NaN / inf are not a setting)")


def paired_ablation(spec: dict) -> tuple[dict, list[dict]]:
    """Return ``(summary, per_question_rows)``. The summary never contains per-question data.

    Contract checks before any arithmetic: both arms declare and agree on question_set_id, data_version,
    model, prompt_version, permission_set and temperature, each with a non-empty valid value; no duplicate
    ids; identical question sets; identical template_group per question.

    Inference: the exact McNemar p-value is always computed from the discordant pairs. ``significant_at_0.05``
    is a boolean only when every question carries its own template_group; when several questions share a
    template_group the independence condition is not met, the flag is null and ``inference.reason`` says why.
    """
    if not isinstance(spec, dict):
        raise M7Error("NOT_AN_OBJECT", "paired input must be an object")
    for arm in ("baseline", "treatment"):
        if not isinstance(spec.get(arm), dict) or not isinstance(spec[arm].get("config"), dict):
            raise M7Error("ARM_INVALID", f"{arm} must be an object with a 'config' object and a 'results' list")
    cb, ct = spec["baseline"]["config"], spec["treatment"]["config"]
    for key in PAIRED_REQUIRED_CONFIG_KEYS:
        if key not in cb or key not in ct:
            raise M7Error("CONFIG_KEY_MISSING", f"both arms must declare config.{key}")
    for key in PAIRED_REQUIRED_CONFIG_KEYS:
        _require_config_value(key, cb[key], "baseline")
        _require_config_value(key, ct[key], "treatment")
    mismatched = [k for k in PAIRED_REQUIRED_CONFIG_KEYS if cb[k] != ct[k]]
    if mismatched:
        raise M7Error("CONFIG_MISMATCH", f"arms must be fixed on {mismatched} (only the ablated component may differ)")
    ib = _index_arm("baseline", spec["baseline"].get("results"))
    it = _index_arm("treatment", spec["treatment"].get("results"))
    missing_b = sorted(set(it) - set(ib))
    missing_t = sorted(set(ib) - set(it))
    if missing_b or missing_t:
        raise M7Error("QUESTION_SET_MISMATCH",
                      f"{len(missing_b)} question(s) missing in baseline, {len(missing_t)} missing in treatment")

    rows: list[dict] = []
    for qid in sorted(ib):
        b, t = ib[qid], it[qid]
        if b["template_group"] != t["template_group"]:
            raise M7Error("GROUP_MISMATCH", "template_group differs between arms for at least one question")
        if b["success"] == t["success"]:
            outcome = "tie"
        elif t["success"]:
            outcome = "win"
        else:
            outcome = "loss"
        rows.append({"question_id": qid, "template_group": b["template_group"],
                     "baseline_success": b["success"], "treatment_success": t["success"], "outcome": outcome})

    wins = sum(r["outcome"] == "win" for r in rows)
    losses = sum(r["outcome"] == "loss" for r in rows)
    ties = sum(r["outcome"] == "tie" for r in rows)
    both_pass = sum(r["outcome"] == "tie" and r["baseline_success"] for r in rows)
    both_fail = ties - both_pass
    n = len(rows)
    mc = mcnemar_exact_two_sided(wins, losses)
    other_keys = sorted(k for k in (set(cb) | set(ct)) - set(PAIRED_REQUIRED_CONFIG_KEYS) if cb.get(k) != ct.get(k))
    groups = Counter(r["template_group"] for r in rows)
    shared = [{"template_group": g, "n_questions": groups[g]} for g in sorted(groups) if groups[g] > 1]
    independent = not shared
    if independent:
        reason = ("every question carries its own template_group; pairs are treated as independent for the "
                  "exact McNemar inference")
    else:
        reason = (f"{n} paired questions span {len(groups)} template_group(s) and {len(shared)} of them hold "
                  "several questions; same-template outcomes may be correlated, so the independence condition "
                  "is not met, significant_at_0.05 is withheld (null) and p_value is descriptive only")
    summary = {
        "schema": SCHEMA_VERSION, "metric": "paired_binary_ablation", "n_pairs": n,
        "shared_config": {k: cb[k] for k in PAIRED_REQUIRED_CONFIG_KEYS},
        "other_config_keys_differing": other_keys,
        "wins": wins, "losses": losses, "ties": ties,
        "ties_both_pass": both_pass, "ties_both_fail": both_fail,
        "baseline_pass_rate": (both_pass + losses) / n,
        "treatment_pass_rate": (both_pass + wins) / n,
        "net_change": wins - losses,
        "net_change_rate": (wins - losses) / n,
        "mcnemar": {"test": "exact_mcnemar_two_sided", "b_wins": wins, "c_losses": losses, **mc,
                    "significant_at_0.05": (mc["p_value"] < 0.05) if independent else None,
                    "significance": "computed" if independent else "withheld"},
        "inference": {
            "test_assumption": "each paired question is an independent observation",
            "template_group_count": len(groups),
            "questions_per_template_group_max": max(groups.values()),
            "template_groups_with_multiple_questions": shared,
            "condition_satisfied": independent,
            "reason": reason,
        },
        "per_question_saved": False, "per_question_path": None,
        "scope_note": "exact McNemar applies to paired binary outcomes on independent questions; when several "
                      "questions share a template_group the condition is not satisfied and no significance flag "
                      "is issued - the per-question win/tie/loss counts and the p-value stay descriptive",
    }
    return summary, rows


# --------------------------------------------------------------------------------------
# 3. Development feedback: predefined error-category counts only
# --------------------------------------------------------------------------------------
def validate_feedback_schema(report: dict) -> None:
    """The feedback document may contain nothing but the fixed keys."""
    extra = sorted(set(report) - set(FEEDBACK_TOP_KEYS))
    missing = sorted(set(FEEDBACK_TOP_KEYS) - set(report))
    if extra or missing:
        raise M7Error("FEEDBACK_SCHEMA_VIOLATION",
                      f"top-level keys must be exactly {list(FEEDBACK_TOP_KEYS)}; extra={extra} missing={missing}")
    if not isinstance(report["categories"], dict):
        raise M7Error("FEEDBACK_SCHEMA_VIOLATION", "categories must be an object")
    for name, body in report["categories"].items():
        if name == MERGED_KEY:
            expected = {"count", "merged_distinct_labels"}
        elif name in PREDEFINED_CATEGORIES:
            expected = {"count"}
        else:
            raise M7Error("FEEDBACK_SCHEMA_VIOLATION", "categories may only contain predefined names or other_merged")
        if set(body) != expected:
            raise M7Error("FEEDBACK_SCHEMA_VIOLATION", f"categories.{name} must have exactly the keys {sorted(expected)}")
    merged_pre = report["merged_predefined"]
    if (not isinstance(merged_pre, list) or any(x not in PREDEFINED_CATEGORIES for x in merged_pre)
            or len(set(merged_pre)) != len(merged_pre)):
        raise M7Error("FEEDBACK_SCHEMA_VIOLATION",
                      "merged_predefined must be a list of distinct predefined category names")
    if set(merged_pre) & set(report["categories"]):
        raise M7Error("FEEDBACK_SCHEMA_VIOLATION", "a merged predefined category must not also appear in categories")


def forbidden_tokens(items: list) -> set[str]:
    """Collect every string (len >= MIN_TOKEN_LEN) under the identifying fields of the input items."""
    tokens: set[str] = set()

    def walk(v: Any) -> None:
        if isinstance(v, str):
            s = v.strip()
            if len(s) >= MIN_TOKEN_LEN:
                tokens.add(s)
        elif isinstance(v, (list, tuple)):
            for x in v:
                walk(x)
        elif isinstance(v, dict):
            for x in v.values():
                walk(x)

    for it in items:
        if isinstance(it, dict):
            for field in FORBIDDEN_SOURCE_FIELDS:
                if field in it:
                    walk(it[field])
    return tokens


def scan_forbidden(text: str, tokens: set[str]) -> None:
    """Defence in depth: refuse to emit if any identifying token from the input is present in the output."""
    hits = sorted(t for t in tokens if t in text)
    if hits:
        raise M7Error("FORBIDDEN_CONTENT_LEAK",
                      f"{len(hits)} forbidden token(s) from the input appear in the feedback output; refusing to emit")


def build_feedback(items: Any, min_count: int = DEFAULT_MIN_COUNT) -> dict:
    """Error-category counts only.

    Predefined categories (route / computation / retrieval / citation / refusal) whose count is zero or at
    least ``min_count`` appear in ``categories``. A predefined label below ``min_count`` is merged into
    ``other_merged`` and named in ``merged_predefined`` (the name comes from the fixed vocabulary, so nothing
    identifying is revealed). Non-predefined labels are merged and never named: ``other_merged`` carries only
    the merged count and the number of distinct merged labels. No id, question text, entity, month, sample
    or free text from the input is copied; the serialized document is scanned against the input tokens
    before it is returned.

    Default ``min_count`` is DEFAULT_MIN_COUNT (3, the R2 rare-category merge); the value in force is
    disclosed in the output as ``min_count``. This document is the only thing handed to the developer side.
    """
    if not isinstance(items, list):
        raise M7Error("NOT_A_LIST", "items must be a list")
    mc = _require_int(min_count, "min_count")
    if mc < 1:
        raise M7Error("BAD_MIN_COUNT", "min_count must be >= 1")
    counts: Counter = Counter()
    for it in items:
        if not isinstance(it, dict):
            raise M7Error("NOT_AN_OBJECT", "every item must be an object")
        label = it.get("error_category")
        if not isinstance(label, str) or not label.strip():
            raise M7Error("BAD_CATEGORY", "error_category must be a non-empty string on every item")
        counts[label.strip()] += 1

    categories: dict[str, dict] = {}
    merged_count = 0
    merged_labels = 0
    merged_predefined: list[str] = []
    for cat in PREDEFINED_CATEGORIES:
        c = counts.get(cat, 0)
        if c == 0 or c >= mc:
            categories[cat] = {"count": c}
        else:
            merged_count += c
            merged_labels += 1
            merged_predefined.append(cat)
    for label, c in counts.items():
        if label not in PREDEFINED_CATEGORIES:
            merged_count += c
            merged_labels += 1
    categories[MERGED_KEY] = {"count": merged_count, "merged_distinct_labels": merged_labels}

    report = {
        "schema": FEEDBACK_SCHEMA, "generated_by": "evaluation/m7/m7_eval.py",
        "total_items": len(items), "min_count": mc,
        "predefined_categories": list(PREDEFINED_CATEGORIES),
        "merged_predefined": merged_predefined, "categories": categories,
    }
    validate_feedback_schema(report)
    scan_forbidden(json.dumps(report, ensure_ascii=False), forbidden_tokens(items))
    return report


# --------------------------------------------------------------------------------------
# 4a. Reproducible interleaved benchmark schedule
# --------------------------------------------------------------------------------------
def benchmark_schedule(spec: dict) -> dict:
    """first_run (each pair once, un-warmed) -> warmup x N -> steady x R, every repetition a seeded-shuffled pass over all pairs."""
    if not isinstance(spec, dict):
        raise M7Error("NOT_AN_OBJECT", "schedule input must be an object")
    sql_ids, engines = spec.get("sql_ids"), spec.get("engines")
    for name, lst in (("sql_ids", sql_ids), ("engines", engines)):
        if not isinstance(lst, list) or not lst:
            raise M7Error("EMPTY_LIST", f"{name} must be a non-empty list")
        for x in lst:
            _require_str(x, name)
        if len(set(lst)) != len(lst):
            raise M7Error("DUPLICATE_ENTRY", f"{name} contains duplicates")
    warmup = _require_int(spec.get("warmup", 3), "warmup")
    steady_reps = _require_int(spec.get("steady_reps", 20), "steady_reps")
    if warmup < 1 or steady_reps < 1:
        raise M7Error("BAD_REP_COUNT", "warmup and steady_reps must be >= 1")
    seed = _require_int(spec.get("seed"), "seed")

    pairs = [(s, e) for s in sql_ids for e in engines]
    rng = random.Random(seed)

    def one_pass() -> list[tuple[str, str]]:
        lst = list(pairs)
        rng.shuffle(lst)
        return lst

    steps: list[dict] = []

    def add(phase: str, lst: list[tuple[str, str]]) -> None:
        for s, e in lst:
            steps.append({"seq": len(steps), "phase": phase, "sql_id": s, "engine": e})

    add("first_run", one_pass())
    for _ in range(warmup):
        add("warmup", one_pass())
    for _ in range(steady_reps):
        add("steady", one_pass())

    return {
        "schema": SCHEMA_VERSION, "kind": "benchmark_schedule",
        "seed": seed, "warmup": warmup, "steady_reps": steady_reps,
        "sql_ids": list(sql_ids), "engines": list(engines),
        "phase_counts": {"first_run": len(pairs), "warmup": warmup * len(pairs), "steady": steady_reps * len(pairs)},
        "n_steps": len(steps),
        "interleaving": "each warmup / steady repetition is one seeded-shuffled pass over all (sql_id, engine) pairs",
        "plan_conforms_to_r2": {"warmup_3": warmup == 3, "steady_20_to_30": 20 <= steady_reps <= 30,
                                "sql_count_10_to_15": 10 <= len(sql_ids) <= 15},
        "first_run_semantics": "one un-warmed timing per (sql_id, engine); cache state is not controlled by this "
                               "tool and is disclosed as such",
        "steps": steps,
    }


def synthesize_samples(schedule: dict, seed: int, failure_rate: float = 0.02) -> dict:
    """SYNTHETIC latency fixtures for CLI verification only. Not a connector, not a measurement."""
    if not isinstance(schedule, dict) or not isinstance(schedule.get("steps"), list) or not schedule["steps"]:
        raise M7Error("BAD_SCHEDULE", "input must be the output of benchmark-schedule")
    seed = _require_int(seed, "seed")
    if isinstance(failure_rate, bool) or not isinstance(failure_rate, (int, float)) or not 0 <= failure_rate < 1:
        raise M7Error("BAD_FAILURE_RATE", "failure_rate must lie within [0, 1)")
    rng = random.Random(seed * 1000003 + 7919)
    base = {"doris": 140.0, "mysql": 230.0}
    samples: list[dict] = []
    for st in schedule["steps"]:
        phase, sql_id, engine = st["phase"], st["sql_id"], st["engine"]
        ok = rng.random() >= failure_rate
        lat = None
        if ok:
            b = base.get(engine, 180.0)
            lat = max(1.0, rng.gauss(b, b * 0.12))
            if phase == "first_run":
                lat *= 1.7
            lat = round(lat, 3)
        samples.append({"seq": st["seq"], "phase": phase, "sql_id": sql_id, "engine": engine,
                        "ok": ok, "latency_ms": lat, "error": None if ok else "SYNTHETIC_FAILURE"})
    return {"schema": SCHEMA_VERSION, "synthetic": True,
            "note": "SYNTHETIC latency fixtures for CLI verification only; not a measurement of any system",
            "seed": seed, "failure_rate": failure_rate, "samples": samples}


# --------------------------------------------------------------------------------------
# 4b. Offline benchmark summary (first_run / warmup / steady kept apart)
# --------------------------------------------------------------------------------------
def normalize_verification(v: Any) -> dict:
    """Model / hardware / session-cache verification must be supplied as input; nothing is assumed."""
    if v is None:
        raise M7Error("VERIFICATION_REQUIRED",
                      "--verification is required: model / hardware / session-cache verification must be supplied as input")
    if not isinstance(v, dict):
        raise M7Error("VERIFICATION_INVALID", "verification must be an object")
    missing = [k for k in VERIFICATION_TOP_KEYS if k not in v]
    if missing:
        raise M7Error("VERIFICATION_INCOMPLETE", f"verification is missing keys {missing}")
    status = v["status"]
    if status not in ("verified", "partially_verified", "unverified"):
        raise M7Error("VERIFICATION_INVALID", "status must be verified | partially_verified | unverified")
    for name in ("model", "hardware", "doris", "mysql"):
        if not isinstance(v[name], dict):
            raise M7Error("VERIFICATION_INVALID", f"verification.{name} must be an object")
    model, hardware, doris, mysql = v["model"], v["hardware"], v["doris"], v["mysql"]
    model_name = _require_str(model.get("name"), "verification.model.name")
    model_ok = _require_bool(model.get("verified"), "verification.model.verified")
    hw_desc = hardware.get("description", "")
    if not isinstance(hw_desc, str):
        raise M7Error("NOT_A_STRING", "verification.hardware.description must be a string")
    hw_ok = _require_bool(hardware.get("verified"), "verification.hardware.verified")
    doris_ver = _require_str(doris.get("version"), "verification.doris.version")
    sql_cache = _require_bool(doris.get("enable_sql_cache"), "verification.doris.enable_sql_cache")
    q_cache = _require_bool(doris.get("enable_query_cache"), "verification.doris.enable_query_cache")
    readback = _require_bool(doris.get("readback_verified"), "verification.doris.readback_verified")
    mysql_ver = _require_str(mysql.get("version"), "verification.mysql.version")
    bypass = _require_bool(v["app_result_cache_bypassed"], "verification.app_result_cache_bypassed")
    conditions = {
        "status_is_verified": status == "verified",
        "model_verified": model_ok,
        "hardware_verified": hw_ok,
        "doris_enable_sql_cache_false": sql_cache is False,
        "doris_enable_query_cache_false": q_cache is False,
        "doris_cache_readback_verified": readback,
        "app_result_cache_bypassed": bypass,
    }
    return {
        "status": status,
        "model": {"name": model_name, "verified": model_ok},
        "hardware": {"description": hw_desc, "verified": hw_ok},
        "doris": {"version": doris_ver, "enable_sql_cache": sql_cache, "enable_query_cache": q_cache,
                  "readback_verified": readback},
        "mysql": {"version": mysql_ver},
        "app_result_cache_bypassed": bypass,
        "comparability_conditions": conditions,
        "comparable": all(conditions.values()),
    }


def benchmark_summary(samples_doc: dict, verification: Any, schedule: dict | None = None) -> dict:
    """Summarize raw samples per (sql_id, engine): first_run apart, warmup excluded, P50/P95 on steady only."""
    if not isinstance(samples_doc, dict) or not isinstance(samples_doc.get("samples"), list) or not samples_doc["samples"]:
        raise M7Error("EMPTY_SAMPLES", "samples document must hold a non-empty 'samples' list")
    ver = normalize_verification(verification)
    expected = None
    if schedule is not None:
        if not isinstance(schedule, dict) or not isinstance(schedule.get("steps"), list):
            raise M7Error("BAD_SCHEDULE", "schedule must be the output of benchmark-schedule")
        expected = {int(st["seq"]): st for st in schedule["steps"]}

    seen: set[int] = set()
    mismatches = 0
    by: dict[tuple[str, str], dict[str, list[dict]]] = defaultdict(lambda: {p: [] for p in PHASES})
    for s in samples_doc["samples"]:
        if not isinstance(s, dict):
            raise M7Error("NOT_AN_OBJECT", "each sample must be an object")
        phase = s.get("phase")
        if phase not in PHASES:
            raise M7Error("BAD_PHASE", f"sample phase must be one of {PHASES}")
        ok = _require_bool(s.get("ok"), "sample.ok")
        lat = s.get("latency_ms")
        if ok:
            lat = _require_number(lat, "sample.latency_ms")
        elif lat is not None:
            raise M7Error("FAILED_SAMPLE_HAS_LATENCY", "a failed sample must carry latency_ms = null")
        key = (_require_str(s.get("sql_id"), "sample.sql_id"), _require_str(s.get("engine"), "sample.engine"))
        by[key][phase].append({"ok": ok, "latency_ms": lat, "error": s.get("error")})
        if expected is not None:
            seq = _require_int(s.get("seq"), "sample.seq")
            if seq in seen:
                raise M7Error("DUPLICATE_SEQ", f"duplicate sample seq {seq}")
            seen.add(seq)
            st = expected.get(seq)
            if st is None or st["phase"] != phase or st["sql_id"] != key[0] or st["engine"] != key[1]:
                mismatches += 1

    per: list[dict] = []
    anomalies: list[dict] = []
    for key in sorted(by):
        rec = by[key]
        fr, wu, st = rec["first_run"], rec["warmup"], rec["steady"]
        st_lat = [r["latency_ms"] for r in st if r["ok"]]
        if len(fr) != 1:
            anomalies.append({"sql_id": key[0], "engine": key[1], "issue": "first_run_sample_count", "n": len(fr)})
        first = fr[0] if len(fr) == 1 else {"ok": None, "latency_ms": None}
        per.append({
            "sql_id": key[0], "engine": key[1],
            "first_run": {"n": len(fr), "ok": first["ok"], "latency_ms": first["latency_ms"],
                          "cache_state": FIRST_RUN_CACHE_STATE, "included_in_steady_percentiles": False},
            "warmup": {"n": len(wu), "failure_count": sum(not r["ok"] for r in wu),
                       "included_in_steady_percentiles": False},
            "steady": {"n": len(st), "failure_count": sum(not r["ok"] for r in st),
                       "percentile_sample_count": len(st_lat),
                       "p50_ms": percentile(st_lat, 0.5), "p95_ms": percentile(st_lat, 0.95),
                       "min_ms": min(st_lat) if st_lat else None, "max_ms": max(st_lat) if st_lat else None},
            "failures_total": sum(not r["ok"] for p in PHASES for r in rec[p]),
        })

    if expected is None:
        schedule_check = {"checked": False}
    else:
        schedule_check = {"checked": True, "scheduled_steps": len(expected), "samples": len(seen),
                          "missing_steps": len(set(expected) - seen), "extra_samples": len(seen - set(expected)),
                          "phase_or_target_mismatches": mismatches}
    warnings = [f"verification condition not met: {name}" for name, ok in ver["comparability_conditions"].items() if not ok]
    if not ver["comparable"]:
        warnings.append("cross-engine timing is NOT directly comparable until every verification condition holds")
    warnings.append("first_run samples are un-warmed timings with uncontrolled cache state; they are kept apart "
                    "from steady-state percentiles")
    return {
        "schema": SCHEMA_VERSION, "kind": "benchmark_summary",
        "synthetic": bool(samples_doc.get("synthetic", False)),
        "n_samples": len(samples_doc["samples"]),
        "percentile_method": PERCENTILE_METHOD, "percentile_phase": "steady_only",
        "verification": ver, "comparable_across_engines": ver["comparable"],
        "schedule_check": schedule_check, "anomalies": anomalies, "warnings": warnings,
        "per_sql_engine": per,
    }


# --------------------------------------------------------------------------------------
# 4c. Doris / MySQL result equivalence reconciliation
# --------------------------------------------------------------------------------------
def _canon_decimal(v: Any, col: str) -> Decimal:
    if isinstance(v, bool):
        raise M7Error("BAD_DECIMAL", f"decimal column {col}: bool is not a decimal")
    try:
        if isinstance(v, Decimal):
            d = v
        elif isinstance(v, int):
            d = Decimal(v)
        elif isinstance(v, float):
            d = Decimal(repr(v))
        elif isinstance(v, str):
            d = Decimal(v.strip())
        else:
            raise M7Error("BAD_DECIMAL", f"decimal column {col}: unsupported type {type(v).__name__}")
    except (InvalidOperation, ValueError):
        raise M7Error("BAD_DECIMAL", f"decimal column {col}: unparsable value") from None
    if not d.is_finite():
        raise M7Error("BAD_DECIMAL", f"decimal column {col}: non-finite value")
    return d


def _canon_cell(v: Any, col: str, decimal_cols: set[str]) -> tuple:
    if v is None:
        return ("null",)
    if col in decimal_cols:
        return ("dec", _canon_decimal(v, col))
    if isinstance(v, bool):
        return ("bool", v)
    if isinstance(v, int):
        return ("int", v)
    if isinstance(v, Decimal):
        # Outside decimal_columns a JSON number keeps float semantics (type-strict int != float), exactly as
        # before the exact-decimal parse: it is keyed by the repr of its float value.
        return ("float", repr(float(v)))
    if isinstance(v, float):
        return ("float", repr(v))
    if isinstance(v, str):
        return ("str", v)
    raise M7Error("UNSUPPORTED_CELL_TYPE", f"column {col}: unsupported type {type(v).__name__}")


def _canon_row(row: dict, columns: list[str], decimal_cols: set[str]) -> tuple:
    return tuple(_canon_cell(row[c], c, decimal_cols) for c in columns)


def _columns_of(rows: Any, side: str) -> list[str]:
    if not isinstance(rows, list):
        raise M7Error("NOT_A_LIST", f"{side}_rows must be a list")
    cols: frozenset | None = None
    for r in rows:
        if not isinstance(r, dict):
            raise M7Error("NOT_AN_OBJECT", f"{side}_rows entries must be objects")
        if not all(isinstance(key, str) for key in r):
            raise M7Error("BAD_ROW_COLUMNS", f"{side}_rows column names must be strings")
        ks = frozenset(r)
        if cols is None:
            cols = ks
        elif ks != cols:
            raise M7Error("INCONSISTENT_COLUMNS", f"{side}_rows entries have differing column sets")
    return sorted(cols) if cols else []


SQL_COLUMN_TYPES = frozenset({"BIGINT", "BOOLEAN", "DATE", "DATETIME", "DECIMAL", "VARCHAR"})


def _column_schema(spec: dict, side: str) -> list[tuple[str, str]] | None:
    field = f"{side}_columns"
    if field not in spec:
        return None
    columns = spec[field]
    if not isinstance(columns, list) or not columns:
        raise M7Error("BAD_COLUMN_SCHEMA", f"{field} must be a non-empty list of name/type objects")
    schema = []
    names = set()
    for column in columns:
        if not isinstance(column, dict) or column.keys() != {"name", "type"}:
            raise M7Error("BAD_COLUMN_SCHEMA", f"{field} entries must contain name and type")
        name, kind = column["name"], column["type"]
        if not isinstance(name, str) or not name or name != name.strip() or name.casefold() in names:
            raise M7Error("BAD_COLUMN_SCHEMA", f"{field} names must be non-empty, unpadded and unique")
        if not isinstance(kind, str) or kind not in SQL_COLUMN_TYPES:
            raise M7Error("BAD_COLUMN_SCHEMA", f"{field} entries must have a supported SQL type")
        names.add(name.casefold())
        schema.append((name, kind))
    return schema


def _cmp_cell(a: Any, b: Any, col: str, decimal_cols: set[str]) -> int:
    if a is None and b is None:
        return 0
    if a is None:
        return -1  # NULL orders first under ASC
    if b is None:
        return 1
    if col in decimal_cols:
        da, db = _canon_decimal(a, col), _canon_decimal(b, col)
        return (da > db) - (da < db)
    if type(a) is not type(b):
        raise M7Error("SORT_TYPE_MISMATCH", f"sort column {col}: mixed types {type(a).__name__} / {type(b).__name__}")
    return (a > b) - (a < b)


def _check_sorted(rows: list[dict], contract: list, decimal_cols: set[str]) -> bool:
    for i in range(1, len(rows)):
        prev, cur = rows[i - 1], rows[i]
        for col, direction in contract:
            c = _cmp_cell(prev.get(col), cur.get(col), col, decimal_cols)
            if direction == "desc":
                c = -c
            if c > 0:  # previous > current after direction handling: a descent, i.e. a contract violation
                return False
            if c < 0:  # strictly increasing on this key: the pair is fine whatever the later keys hold
                break
    return True


def equivalence_report(spec: dict, max_detail: int = 5) -> dict:
    """Reconcile two row sets before any timing comparison.

    Rows are an unordered multiset (multiplicity must match). ``decimal_columns`` compare by exact Decimal
    equality (123.450 == 123.45; 100.00 != 100.01); NULL equals NULL only; other columns are type-strict.
    With a ``sort_contract`` each side must additionally satisfy the contract; tie order stays free.
    ``doris_columns`` and ``mysql_columns`` carry ordered name/type metadata. Matching schemas are required
    for two empty results when either schema or a decimal/sort contract is supplied.
    ``equivalent`` requires multiset equality AND (no contract OR both sides sorted).
    """
    if not isinstance(spec, dict):
        raise M7Error("NOT_AN_OBJECT", "equivalence input must be an object")
    rows_a, rows_b = spec.get("doris_rows"), spec.get("mysql_rows")
    md = _require_int(max_detail, "max_detail")
    if md < 0:
        raise M7Error("BAD_MAX_DETAIL", "max_detail must be >= 0")
    if any(side in spec and spec[side] is not False for side in ("doris_truncated", "mysql_truncated")):
        raise M7Error("INCOMPLETE_SQL_RESULT", "result completion must be verified before comparison")
    cols_a, cols_b = _columns_of(rows_a, "doris"), _columns_of(rows_b, "mysql")
    if rows_a and rows_b and cols_a != cols_b:
        raise M7Error("COLUMN_MISMATCH", "doris_rows and mysql_rows have different column sets")
    schema_a, schema_b = _column_schema(spec, "doris"), _column_schema(spec, "mysql")
    schema = schema_a or schema_b
    raw_dec = spec.get("decimal_columns")
    if raw_dec is None:
        raw_dec = []
    if not isinstance(raw_dec, list) or not all(isinstance(c, str) for c in raw_dec):
        raise M7Error("BAD_DECIMAL_COLUMNS", "decimal_columns must be a list of column names")
    contract = spec.get("sort_contract")
    if not rows_a and not rows_b and (schema or raw_dec or contract is not None) and (schema_a is None or schema_b is None):
        raise M7Error("MISSING_COLUMN_SCHEMA", "typed empty results require explicit column schemas on both sides")
    if schema_a is not None and schema_b is not None and schema_a != schema_b:
        raise M7Error("COLUMN_SCHEMA_MISMATCH", "column schema names, types or order differ")
    columns = cols_a or cols_b
    if schema is not None:
        declared = sorted(name for name, _ in schema)
        if (rows_a or rows_b) and columns != declared:
            raise M7Error("COLUMN_SCHEMA_MISMATCH", "declared columns do not match the row columns")
        columns = declared
    decimal_cols = set(raw_dec)
    unknown = sorted(decimal_cols - set(columns))
    if unknown:
        raise M7Error("BAD_DECIMAL_COLUMNS", f"decimal_columns not present in rows: {unknown}")
    if schema is not None and any(name in decimal_cols and kind != "DECIMAL" for name, kind in schema):
        raise M7Error("BAD_DECIMAL_COLUMNS", "decimal_columns must have the declared type DECIMAL")
    if contract is not None:
        if not isinstance(contract, list) or not contract:
            raise M7Error("BAD_SORT_CONTRACT", "sort_contract must be a non-empty list of [column, asc|desc]")
        for entry in contract:
            if not (isinstance(entry, (list, tuple)) and len(entry) == 2 and entry[0] in columns
                    and entry[1] in ("asc", "desc")):
                raise M7Error("BAD_SORT_CONTRACT", "each sort_contract entry must be [column, asc|desc] with a known column")
        contract = [[entry[0], entry[1]] for entry in contract]

    keys_a = Counter(_canon_row(r, columns, decimal_cols) for r in rows_a)
    keys_b = Counter(_canon_row(r, columns, decimal_cols) for r in rows_b)
    only_a, only_b = keys_a - keys_b, keys_b - keys_a
    multiset_equal = not only_a and not only_b
    sort_satisfied = None
    if contract is not None:
        sort_satisfied = {"doris": _check_sorted(rows_a, contract, decimal_cols),
                          "mysql": _check_sorted(rows_b, contract, decimal_cols)}
    sort_ok = sort_satisfied is None or (sort_satisfied["doris"] and sort_satisfied["mysql"])
    rep_a: dict[tuple, dict] = {}
    rep_b: dict[tuple, dict] = {}
    for r in rows_a:
        rep_a.setdefault(_canon_row(r, columns, decimal_cols), r)
    for r in rows_b:
        rep_b.setdefault(_canon_row(r, columns, decimal_cols), r)
    # Decimal-column values that reached us as Python floats were already rounded upstream (API callers who ran
    # json.loads themselves); the CLI path parses them as exact Decimal instead. The report says which one.
    saw_float = any(isinstance(r.get(c), float) for c in decimal_cols for r in rows_a) or \
        any(isinstance(r.get(c), float) for c in decimal_cols for r in rows_b)

    def display(row: dict) -> dict:
        return {c: (v if (c in decimal_cols or not isinstance(v, Decimal)) else float(v)) for c, v in row.items()}

    def detail(only: Counter, rep: dict) -> list[dict]:
        keys = sorted(only, key=repr)[:md]
        return [{"row": display(rep[k]), "missing_copies": only[k]} for k in keys]

    return {
        "schema": SCHEMA_VERSION, "kind": "doris_mysql_equivalence", "sql_id": spec.get("sql_id"),
        "columns": columns, "decimal_columns": sorted(decimal_cols),
        "decimal_input_precision": {
            "mode": "float_repr_mixed" if saw_float else "exact_decimal",
            "note": ("exact_decimal: every decimal-column value is an exact Decimal (CLI parses JSON number "
                     "text straight into Decimal; API callers pass Decimal / int / numeric str)"
                     if not saw_float else
                     "float_repr_mixed: at least one decimal-column value arrived as a Python float, whose "
                     "precision was lost before this comparison; such cells compare as Decimal(repr(float)) and "
                     "distinct high-precision amounts may collapse into equality"),
        },
        "row_count_doris": len(rows_a), "row_count_mysql": len(rows_b),
        "multiset_equal": multiset_equal,
        "only_in_doris_count": sum(only_a.values()), "only_in_mysql_count": sum(only_b.values()),
        "only_in_doris": detail(only_a, rep_a), "only_in_mysql": detail(only_b, rep_b),
        "detail_truncated": len(only_a) > md or len(only_b) > md,
        "ordering": {"mode": "sort_contract" if contract is not None else "unordered_multiset",
                     "contract": contract, "satisfied": sort_satisfied},
        "comparison_contract": {
            "decimal": "exact Decimal equality on decimal_columns (123.450 == 123.45; 100.00 != 100.01; "
                       "9007199254740992.01 != 9007199254740992.03)",
            "decimal_detail_rendering": "decimal-column values in detail rows are exact decimal strings",
            "null": "NULL equals NULL only; NULL != 0 and NULL != ''",
            "duplicates": "row multiplicity must match (multiset comparison)",
            "non_decimal_types": "type-strict (int != float != str != bool)",
            "ordering": "rows compared as an unordered multiset; with a sort_contract each side must also satisfy it (tie order is free)",
        },
        "equivalent": multiset_equal and sort_ok,
    }


# --------------------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------------------
def _load_json(path: Any, exact_decimals: bool = False) -> Any:
    """Read a JSON file.

    ``exact_decimals=True`` turns JSON number text with a fraction or exponent into ``Decimal`` directly, so
    no binary-float rounding happens before a decimal column is compared. Only the equivalence command uses
    it; every other command keeps the default ``json.loads`` behaviour.
    """
    p = Path(path)
    if not p.is_file():
        raise M7Error("INPUT_NOT_FOUND", f"{p} is not a file")
    try:
        text = p.read_text(encoding="utf-8")
        return json.loads(text, parse_float=Decimal) if exact_decimals else json.loads(text)
    except (OSError, ValueError) as e:
        raise M7Error("INPUT_READ_ERROR", f"{p}: {e}") from None


def _json_default(o: Any) -> str:
    if isinstance(o, Decimal):
        return str(o)
    raise TypeError(f"not JSON serializable: {type(o).__name__}")


def _emit(obj: Any) -> None:
    sys.stdout.write(json.dumps(obj, indent=2, default=_json_default) + "\n")


def _items_of(doc: Any, what: str) -> list:
    items = doc.get("items") if isinstance(doc, dict) else doc
    if not isinstance(items, list) or not items:
        raise M7Error("BAD_INPUT", f"input must hold a non-empty list of {what}")
    return items


def cmd_proportion(a: argparse.Namespace) -> int:
    if a.input:
        reports = [proportion_report(it) for it in _items_of(_load_json(a.input), "proportion items")]
    else:
        reports = [proportion_report({"name": a.name, "numerator": a.k, "denominator": a.n})]
    _emit({"schema": SCHEMA_VERSION, "kind": "proportion", "reports": reports})
    return EXIT_OK


def cmd_recall(a: argparse.Namespace) -> int:
    _emit(recall_at_k_report(_load_json(a.input), seed=a.seed, n_boot=a.n_boot))
    return EXIT_OK


def cmd_paired(a: argparse.Namespace) -> int:
    summary, rows = paired_ablation(_load_json(a.input))
    if a.restricted_out_dir:
        target = Path(a.restricted_out_dir)
        target.mkdir(parents=True, exist_ok=True)
        path = target / "per_question.json"
        path.write_text(json.dumps({"schema": SCHEMA_VERSION, "restricted": True, "rows": rows}, indent=2) + "\n",
                        encoding="utf-8")
        summary["per_question_saved"] = True
        summary["per_question_path"] = str(path)
    _emit(summary)
    return EXIT_OK


def cmd_feedback(a: argparse.Namespace) -> int:
    _emit(build_feedback(_items_of(_load_json(a.input), "feedback items"), min_count=a.min_count))
    return EXIT_OK


def cmd_benchmark_schedule(a: argparse.Namespace) -> int:
    spec = _load_json(a.input)
    if not isinstance(spec, dict):
        raise M7Error("NOT_AN_OBJECT", "schedule input must be an object")
    for key, val in (("seed", a.seed), ("steady_reps", a.steady_reps), ("warmup", a.warmup)):
        if val is not None:
            spec[key] = val
    _emit(benchmark_schedule(spec))
    return EXIT_OK


def cmd_benchmark_samples(a: argparse.Namespace) -> int:
    _emit(synthesize_samples(_load_json(a.input), seed=a.seed, failure_rate=a.failure_rate))
    return EXIT_OK


def cmd_benchmark_summary(a: argparse.Namespace) -> int:
    samples = _load_json(a.samples)
    verification = _load_json(a.verification) if a.verification else None
    schedule = _load_json(a.schedule) if a.schedule else None
    _emit(benchmark_summary(samples, verification, schedule))
    return EXIT_OK


def cmd_equivalence(a: argparse.Namespace) -> int:
    _emit(equivalence_report(_load_json(a.input, exact_decimals=True), max_detail=a.max_detail))
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="m7_eval", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True, metavar="COMMAND")

    sp = sub.add_parser("proportion", help="counts -> rate + two-sided 95% Wilson interval (n=0 -> undefined)")
    sp.add_argument("--k", type=int, default=None, help="numerator (integer)")
    sp.add_argument("--n", type=int, default=None, help="denominator (integer)")
    sp.add_argument("--name", default=None, help="optional label echoed in the report")
    sp.add_argument("--input", default=None, help='JSON file {"items": [{"name", "numerator", "denominator"}, ...]}')
    sp.set_defaults(func=cmd_proportion)

    sp = sub.add_parser("recall", help="per-question mean Recall@k + template-group bootstrap interval (never Wilson)")
    sp.add_argument("--input", required=True,
                    help='JSON file {"k": 5, "questions": [{"question_id", "template_group", "relevant_count", "hits_at_k", "status"}]}')
    sp.add_argument("--seed", type=int, default=20261219, help="bootstrap seed (always disclosed in the output)")
    sp.add_argument("--n-boot", dest="n_boot", type=int, default=2000)
    sp.set_defaults(func=cmd_recall)

    sp = sub.add_parser("paired", help="same-question binary ablation: win/tie/loss, net change, exact McNemar")
    sp.add_argument("--input", required=True, help='JSON file {"baseline": {"config", "results"}, "treatment": {"config", "results"}}')
    sp.add_argument("--restricted-out-dir", dest="restricted_out_dir", default=None,
                    help="restricted directory; per-question rows are written ONLY here, and only when given")
    sp.set_defaults(func=cmd_paired)

    sp = sub.add_parser("feedback", help="error-category counts only (no ids / text / entities / months)")
    sp.add_argument("--input", required=True, help='JSON file {"items": [...]} or a bare list of items')
    sp.add_argument("--min-count", dest="min_count", type=int, default=DEFAULT_MIN_COUNT,
                    help="categories below this count are merged into other_merged (default 3 = R2 rare-category "
                         "merge; 1 keeps every predefined label separate)")
    sp.set_defaults(func=cmd_feedback)

    sp = sub.add_parser("benchmark-schedule", help="reproducible interleaved first_run / warmup / steady schedule")
    sp.add_argument("--input", required=True, help='JSON file {"sql_ids", "engines", "warmup", "steady_reps", "seed"}')
    sp.add_argument("--seed", type=int, default=None)
    sp.add_argument("--steady-reps", dest="steady_reps", type=int, default=None)
    sp.add_argument("--warmup", type=int, default=None)
    sp.set_defaults(func=cmd_benchmark_schedule)

    sp = sub.add_parser("benchmark-samples", help="SYNTHETIC latency fixtures from a schedule (CLI verification only)")
    sp.add_argument("--input", required=True, help="schedule JSON (output of benchmark-schedule)")
    sp.add_argument("--seed", type=int, default=20261219)
    sp.add_argument("--failure-rate", dest="failure_rate", type=float, default=0.02)
    sp.set_defaults(func=cmd_benchmark_samples)

    sp = sub.add_parser("benchmark-summary", help="P50/P95 on steady samples only + failure counts + verification gates")
    sp.add_argument("--samples", required=True, help="samples JSON")
    sp.add_argument("--verification", default=None, help="verification JSON (required; model/hardware/cache status is input)")
    sp.add_argument("--schedule", default=None, help="schedule JSON used to cross-check sample coverage")
    sp.set_defaults(func=cmd_benchmark_summary)

    sp = sub.add_parser("equivalence", help="Doris vs MySQL row reconciliation (exact decimal, NULL, multiset, sort contract)")
    sp.add_argument("--input", required=True)
    sp.add_argument("--max-detail", dest="max_detail", type=int, default=5)
    sp.set_defaults(func=cmd_equivalence)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except M7Error as e:
        sys.stderr.write(json.dumps({"error": {"code": e.code, "message": e.message}}, indent=2) + "\n")
        return EXIT_LEAK if e.code == "FORBIDDEN_CONTENT_LEAK" else EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
