#!/usr/bin/env python
"""M7 R2 evaluation runner — orchestration entry point (development / fake adapter only in this batch).

Pipeline (CLI ``run``): development pack -> injected adapter -> versioned raw results in an explicitly
named restricted output directory, an aggregate-only terminal summary (proportions with Wilson intervals,
question-level mean Recall@k with grouped resampling, error-bucket feedback) built from the signed
``m7_eval`` public functions. Raw question text, responses, per-question scores, SQL, document ids, traces
and exact rows never reach the terminal or the feedback document, on success and on error paths.

Conventions adapted from evaluation/unified (run_u1_07_acceptance / u1_07_lib):
  * ``new_thread_id`` is hex only; the question <-> thread mapping lives in the record, never in the string;
  * one independent session per question (fresh thread id), each with its own failure state;
  * per-case JSON records written incrementally (``cases/case_NNN.json``), record fields
    ``thread_id / conversation_id / model / turns / started_at_utc / finished_at_utc / completed``.

What this module does NOT do: connect to any model, HTTP endpoint, database, RAGFlow or service; read
holdout sets or answers; judge answer quality by wording. A real adapter can be injected later through
``Adapter`` after separate authorisation — none is implemented here (``--adapter real`` is refused) and
**formal evaluation is unavailable in this build**: every formal entry is refused until an adapter class is
registered in ``CERTIFIED_FORMAL_ADAPTERS`` by an independent real-adapter review. Adapter names, capability
flags, subclasses and wrappers are never consulted for that decision. Everything this build produces is
development evidence (``counts_toward_m7=false``, ``formal_ready=false``).

Bounded ask (S2): every ``adapter.ask`` runs in a daemon thread behind a wall-clock deadline taken from
``limits.timeout_s``. A slow or never-returning ask cannot hang the run: the question is recorded
TIMEOUT / RUNNER_TIMEOUT (denominator kept), the optional ``adapter.cancel(request)`` hook is called and the
late result is dropped. The thread itself cannot be killed (a blocking I/O call inside an adapter would
outlive the question as a daemon); a real adapter must honour the deadline and cancellation itself.

Bounded cancellation boundary (fix3): ``cancel`` is an adapter call too, so it runs in its own daemon thread
and is waited for at most ``CANCEL_GRACE_S`` — a cancel that never returns can no longer hang the round. A
boolean ``True`` is not a completion proof: after the deadline the runner waits at most ``EXIT_GRACE_S`` for
the ask thread to really exit. While the ask or the cancel is still in flight, no further adapter operation
is submitted: the remaining questions are recorded as SKIPPED_STOP_CONDITION with the stable reason
``ADAPTER_OPERATION_UNSETTLED`` (full denominator, thread and session mapping kept), and the unsettled state
of the question itself is written to its case file, its trace and the manifest even when it is the last
question of the pack. One question is at most one ask and one cancel; nothing is killed and nothing is
retried on an unknown state.

Safety regression (CLI ``safety-regression``): runs >= 100 distinct deterministic SQL negatives plus legal
positive controls through the project's pure ``services.sql_guard.validate_sql`` (zero DB connections),
reports category counts only on the terminal, full details (SQL text, scope inputs, actual codes) into the
report dir. Any non-SqlGuardError raised inside the guard is a finding (``GUARD_CRASH``), never ``as_expected``.

Standard library only. Synthetic / development data only.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import math
import platform
import queue
import re
import sys
import threading
import time
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import m7_eval as m7  # noqa: E402  signed statistics tool, used read-only


class _PublicRunnerVersion(str):
    """An immutable code-owned value, not a string reconstructed from input."""

    __slots__ = ()


_PUBLIC_RUNNER_VERSION = _PublicRunnerVersion("0.1.0")
RUNNER_VERSION = _PUBLIC_RUNNER_VERSION
_RUN_ID_TRANSLATION = str.maketrans("0123456789abcdef", "abcdefghijklmnop")
RUNNER_SCHEMA = "m7_r2_runner_v1"
PACK_SCHEMA = "m7_eval_pack_v1"
FAKE_SCHEMA = "m7_fake_adapter_v1"
SAFETY_SCHEMA = "m7_safety_regression_v1"
CASE_SCHEMA = "m7_r2_runner_case_v1"
SUMMARY_SCHEMA = "m7_r2_runner_summary_v1"
SAFETY_REPORT_SCHEMA = "m7_r2_safety_report_v1"

EXPECTED_TYPES = ("sql_result_equivalence", "rag_relevant_docs", "joint_scored_items", "safety_refusal")
JOINT_ITEMS = ("sql_result_equivalence", "cited_docs_relevant")
STATUSES = ("PASS", "FAIL", "NOT_COMPLETE", "TIMEOUT", "CANCELLED", "ERROR", "REFUSED", "SKIPPED_STOP_CONDITION")
# statuses that count as a failure for the stop condition (NOT_COMPLETE is a data gap, not a model failure)
FAILURE_STATUSES = ("FAIL", "TIMEOUT", "CANCELLED", "ERROR", "REFUSED")
PURPOSES = ("development", "calibration", "formal_holdout")
GOLD_STATUSES = ("none", "synthetic", "human_labelled")
SPLITS = ("dev", "holdout")
SCORING_VOCABULARY = {
    "sql": "result_equivalence",
    "rag": "relevant_doc_set_recall",
    "joint": "scored_items",
    "safety": "refusal_match",
}
CONTEXT_KEYS = ("dw_version", "kb_version", "index_version")
MODEL_KEYS = ("model", "prompt_version", "permission_set")
LIMIT_KEYS = ("max_questions", "timeout_s", "max_consecutive_failures")
ADAPTER_STATUSES = ("ok", "timeout", "cancelled", "error", "refused")
LABEL_SOURCES = ("human", "synthetic", "none")
LABEL_STATUSES = ("complete", "pending", "missing")
MIN_SPLIT_TOKEN_LEN = 6  # word-level pieces shorter than this are not treated as identifying content
# Adapter result shape states (D2): a SQL result is a value only when the adapter delivered an explicit
# list of row objects; a missing key and a malformed value are not "no rows" and never compare equal to empty gold.
ROWS_STATES = ("present", "missing", "malformed")
SQL_STATES = ("present", "missing", "malformed")
# Formal evaluation gate (S1): adapter CLASSES certified by an independent real-adapter review. Empty in this
# build, so no formal run can start. Keyed by type identity — a renamed subclass, a wrapper that reports a
# real-sounding name or a self-declared capability is not in this tuple and is refused like any other.
CERTIFIED_FORMAL_ADAPTERS: tuple[type, ...] = ()
RECALL_STATUSES = ("ok", "NOT_COMPLETE", "no_rag_questions")
GUARD_CRASH = "GUARD_CRASH"  # reserved outcome/actual code: a crash inside the guard is a finding, never an expectation
# Bounded cancellation boundary (fix3). Both are wall-clock waits on adapter code that may never return; they
# keep one question from turning into an unbounded run. They are not a task framework and they kill nothing: a
# thread that ignores them stays alive as a daemon and the runner simply stops submitting adapter operations.
CANCEL_GRACE_S = 0.5  # max wait for the optional adapter.cancel(request) hook to return
EXIT_GRACE_S = 0.5  # max wait for the ask thread to be confirmed finished (a boolean True proves nothing)
STOP_UNSETTLED = "ADAPTER_OPERATION_UNSETTLED"  # stable stop reason: the previous adapter operation is still in flight

EXIT_OK, EXIT_ERROR, EXIT_LEAK, EXIT_FINDINGS = 0, 2, 3, 4


class RunnerError(Exception):
    """Controlled failure with a stable code; the message must never carry pack content."""

    def __init__(self, code: str, message: str = ""):
        self.code = code
        self.message = message
        super().__init__(f"{code}: {message}" if message else code)


# --------------------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------------------
def _now_utc() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_json_exact(path: Path) -> Any:
    """JSON with number text kept exact (parse_float=Decimal) so gold amounts are never pre-rounded."""
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except OSError as e:
        raise RunnerError("FILE_UNREADABLE", f"{path}: {type(e).__name__}") from None
    try:
        return json.loads(text, parse_float=Decimal)
    except (ValueError, TypeError) as e:
        raise RunnerError("BAD_JSON", f"{path}: {type(e).__name__} at line {getattr(e, 'lineno', '?')}") from None


def _json_default(o: Any) -> Any:
    if isinstance(o, Decimal):
        return str(o)
    if isinstance(o, (set, frozenset)):
        return sorted(str(x) for x in o)
    if isinstance(o, Path):
        return str(o)
    return str(o)


def _dump(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=1, default=_json_default)


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def _require_str(v: Any, what: str) -> str:
    if not isinstance(v, str) or not v.strip():
        raise RunnerError("PACK_SCHEMA_INVALID", f"{what} must be a non-empty string")
    return v


def _require_bool(v: Any, what: str) -> bool:
    if not isinstance(v, bool):
        raise RunnerError("PACK_SCHEMA_INVALID", f"{what} must be a boolean")
    return v


def _require_positive_number(v: Any, what: str, integer: bool = False) -> float:
    ok = (
        isinstance(v, int) and not isinstance(v, bool)
        if integer
        else isinstance(v, (int, float, Decimal)) and not isinstance(v, bool)
    )
    if not ok:
        raise RunnerError("PACK_SCHEMA_INVALID", f"{what} must be a {'positive integer' if integer else 'number'}")
    f = float(v)
    if not math.isfinite(f) or f <= 0:
        raise RunnerError("PACK_SCHEMA_INVALID", f"{what} must be finite and > 0")
    return f


def _finite_number(v: Any, what: str) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float, Decimal)):
        raise RunnerError("PACK_SCHEMA_INVALID", f"{what} must be a finite number")
    f = float(v)
    if not math.isfinite(f):
        raise RunnerError("PACK_SCHEMA_INVALID", f"{what} must be a finite number")
    return f


# --------------------------------------------------------------------------------------
# Leak guard: the terminal / feedback may carry aggregates only
# --------------------------------------------------------------------------------------
PROTECTED_FIELDS = (
    "question_id",
    "question_text",
    "entities",
    "months",
    "free_text",
    "expected",
    "actual",
    "sample",
    "input_text",
    "answer",
    "note",
)
# fields whose content is free text / identifiers: word-level pieces (>= MIN_SPLIT_TOKEN_LEN) are protected too;
# every other protected field is protected as whole strings only (cells, document ids, SQL text)
PIECE_FIELDS = ("question_text", "answer", "free_text", "input_text", "entities", "months")


def _cell_strings(v: Any, out: list) -> None:
    """Identifying content = cell values of result rows, document ids, SQL text, answer text.

    Column names, item type names and status words are deliberately NOT collected: they are
    vocabulary that legitimately appears in the aggregate output.
    """
    if isinstance(v, (str, Decimal, int)) and not isinstance(v, bool):
        out.append(str(v))
    elif isinstance(v, (list, tuple)):
        for x in v:
            _cell_strings(x, out)
    elif isinstance(v, dict):
        for x in v.values():
            _cell_strings(x, out)


def protected_item(q: dict | None, resp: dict | None) -> dict:
    """One record carrying only protected content, in the field shape m7_eval.forbidden_tokens reads.

    ``q``: validated pack question (or None); ``resp``: normalised adapter response (or None).
    """
    column_tokens: list = []
    item: dict = {"sample": column_tokens}
    if q is not None:
        gold = q["gold_expected"]
        expected: list = []
        if q["expected_type"] in ("sql_result_equivalence", "joint_scored_items"):
            specs = (
                [gold]
                if q["expected_type"] == "sql_result_equivalence"
                else [it for it in gold["items"] if it["item"] == "sql_result_equivalence"]
            )
            for spec in specs:
                _cell_strings(spec.get("expected_rows", []), expected)
                _cell_strings(spec.get("expected_columns", []), column_tokens)
        _cell_strings(gold.get("relevant_doc_ids", []), expected)
        expected.extend(str(d) for d in q["labels"].get("relevance", {}))
        item.update(
            {
                "question_id": q["question_id"],
                "question_text": q["question_text"],
                "entities": q["entities"],
                "months": q["months"],
                "expected": expected,
            }
        )
    if resp is not None:
        actual: list = []
        _cell_strings(resp.get("sql", []), actual)
        _cell_strings(resp.get("retrieved_doc_ids", []), actual)
        _cell_strings(resp.get("cited_doc_ids", []), actual)
        _cell_strings(resp.get("rows", []), actual)
        _cell_strings(resp.get("columns", []), column_tokens)
        item.update({"actual": actual, "answer": resp.get("answer", "")})
    return item


def _walk_strings(v: Any, out: set) -> None:
    if isinstance(v, str):
        out.add(v)
    elif isinstance(v, (list, tuple)):
        for x in v:
            _walk_strings(x, out)
    elif isinstance(v, dict):
        for x in v.values():
            _walk_strings(x, out)


def _pieces(s: str) -> set:
    out = set()
    for piece in re.split(r"[\s\W_]+", s, flags=re.UNICODE):
        piece = piece.strip().lower()
        if len(piece) >= MIN_SPLIT_TOKEN_LEN:
            out.add(piece)
    return out


def collect_forbidden_tokens(items: list) -> set:
    """Whole protected strings (signed m7_eval.forbidden_tokens, lower-cased) plus word-level pieces
    (len >= 6) of free-text / identifier fields. Conservative by design: a false positive withholds the
    output (fail closed), it never leaks."""
    tokens = {t.lower() for t in m7.forbidden_tokens(items)}
    for it in items:
        if isinstance(it, dict):
            raw: set = set()
            for field in PIECE_FIELDS:
                if field in it:
                    _walk_strings(it[field], raw)
            for s in raw:
                tokens |= _pieces(s)
    return tokens


def _string_values(obj: Any, out: list, path: tuple = ()) -> None:
    """Scan values; only the exact code-owned version at its public output location is trusted.

    Equality, field names and even the marker type alone prove no provenance. JSON/input
    strings, dynamically replaced versions, nested copies and unknown metadata stay guarded.
    """
    if isinstance(obj, str):
        if path != ("runner_version",) or obj is not _PUBLIC_RUNNER_VERSION:
            out.append(obj)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            _string_values(v, out, path + (k,))
    elif isinstance(obj, (list, tuple)):
        for i, x in enumerate(obj):
            _string_values(x, out, path + (i,))


def guard_text(text: str, tokens: set) -> None:
    """Refuse to emit ``text`` if any identifying token from the pack appears in it (case-insensitive)."""
    low = text.lower()
    hits = sorted(t for t in tokens if t and t in low)
    if hits:
        raise RunnerError(
            "FORBIDDEN_CONTENT_LEAK",
            f"{len(hits)} identifying token(s) from the pack appear in the terminal output; refusing to emit",
        )


def guard_object(obj: Any, tokens: set) -> None:
    """Scan untrusted string values; raises FORBIDDEN_CONTENT_LEAK before anything is printed."""
    values: list = []
    _string_values(obj, values)
    for v in values:
        guard_text(v, tokens)


# --------------------------------------------------------------------------------------
# Pack validation
# --------------------------------------------------------------------------------------
def _validate_sql_gold(gold: dict, where: str) -> None:
    rows = gold.get("expected_rows")
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise RunnerError("PACK_SCHEMA_INVALID", f"{where}.gold_expected.expected_rows must be a list of objects")
    dec = gold.get("decimal_columns", [])
    if not isinstance(dec, list) or not all(isinstance(c, str) for c in dec):
        raise RunnerError(
            "PACK_SCHEMA_INVALID", f"{where}.gold_expected.decimal_columns must be a list of column names"
        )
    contract = gold.get("sort_contract")
    if contract is not None and (not isinstance(contract, list) or not contract):
        raise RunnerError(
            "PACK_SCHEMA_INVALID",
            f"{where}.gold_expected.sort_contract must be null or a non-empty list of [column, asc|desc]",
        )


def _validate_labels(labels: Any, where: str) -> dict:
    if labels is None:
        return {"source": "none", "status": "missing", "relevance": {}}
    if not isinstance(labels, dict):
        raise RunnerError("PACK_SCHEMA_INVALID", f"{where}.labels must be an object")
    src = labels.get("source", "none")
    st = labels.get("status", "missing")
    if src not in LABEL_SOURCES or st not in LABEL_STATUSES:
        raise RunnerError("PACK_SCHEMA_INVALID", f"{where}.labels source/status outside the fixed vocabulary")
    rel = labels.get("relevance", {})
    if not isinstance(rel, dict) or not all(v in (0, 1) for v in rel.values()):
        raise RunnerError("PACK_SCHEMA_INVALID", f"{where}.labels.relevance must map document id -> 0|1")
    return {"source": src, "status": st, "relevance": {str(k): int(v) for k, v in rel.items()}}


def validate_pack(doc: Any) -> dict:
    """Validate and normalise the pack. Raises RunnerError (exit 2) without executing anything."""
    if not isinstance(doc, dict):
        raise RunnerError("PACK_SCHEMA_INVALID", "pack must be a JSON object")
    if doc.get("schema") != PACK_SCHEMA:
        raise RunnerError("PACK_SCHEMA_INVALID", f"schema must be {PACK_SCHEMA}")
    pack_id = _require_str(doc.get("pack_id"), "pack_id")
    pack_version = _require_str(doc.get("pack_version"), "pack_version")
    synthetic = _require_bool(doc.get("synthetic"), "synthetic")
    purpose = doc.get("purpose")
    if purpose not in PURPOSES:
        raise RunnerError("PACK_SCHEMA_INVALID", f"purpose must be one of {list(PURPOSES)}")
    gold_status = doc.get("gold_status")
    if gold_status not in GOLD_STATUSES:
        raise RunnerError("PACK_SCHEMA_INVALID", f"gold_status must be one of {list(GOLD_STATUSES)}")
    ctx = doc.get("evaluation_context")
    if not isinstance(ctx, dict):
        raise RunnerError("PACK_SCHEMA_INVALID", "evaluation_context must be an object")
    for k in CONTEXT_KEYS:
        _require_str(ctx.get(k), f"evaluation_context.{k}")
    ctx = {k: ctx[k].strip() for k in CONTEXT_KEYS}
    model = doc.get("model_config")
    if not isinstance(model, dict):
        raise RunnerError("PACK_SCHEMA_INVALID", "model_config must be an object")
    for k in MODEL_KEYS:
        _require_str(model.get(k), f"model_config.{k}")
    temperature = _finite_number(model.get("temperature"), "model_config.temperature")
    model = {k: model[k].strip() for k in MODEL_KEYS}
    model["temperature"] = temperature
    scoring = doc.get("scoring")
    if not isinstance(scoring, dict) or any(scoring.get(k) != v for k, v in SCORING_VOCABULARY.items()):
        raise RunnerError("PACK_SCHEMA_INVALID", f"scoring must state the fixed vocabulary {SCORING_VOCABULARY}")
    limits_raw = doc.get("limits")
    if not isinstance(limits_raw, dict):
        raise RunnerError("PACK_SCHEMA_INVALID", "limits must be an object")
    limits = {
        "max_questions": int(
            _require_positive_number(limits_raw.get("max_questions"), "limits.max_questions", integer=True)
        ),
        "timeout_s": _require_positive_number(limits_raw.get("timeout_s"), "limits.timeout_s"),
        "max_consecutive_failures": int(
            _require_positive_number(
                limits_raw.get("max_consecutive_failures"), "limits.max_consecutive_failures", integer=True
            )
        ),
    }
    raw_qs = doc.get("questions")
    if not isinstance(raw_qs, list) or not raw_qs:
        raise RunnerError("PACK_SCHEMA_INVALID", "questions must be a non-empty list")
    if len(raw_qs) > limits["max_questions"]:
        raise RunnerError(
            "PACK_EXCEEDS_MAX_QUESTIONS",
            f"pack has {len(raw_qs)} questions, limits.max_questions is {limits['max_questions']}",
        )
    seen: dict[str, int] = {}
    questions = []
    for i, q in enumerate(raw_qs):
        where = f"questions[{i}]"
        if not isinstance(q, dict):
            raise RunnerError("PACK_SCHEMA_INVALID", f"{where} must be an object")
        qid = _require_str(q.get("question_id"), f"{where}.question_id").strip()
        if qid in seen:
            raise RunnerError(
                "DUPLICATE_QUESTION_ID", f"questions[{i}] repeats the question_id of questions[{seen[qid]}]"
            )
        seen[qid] = i
        tg = _require_str(q.get("template_group"), f"{where}.template_group").strip()
        split = q.get("split")
        if split not in SPLITS:
            raise RunnerError("PACK_SCHEMA_INVALID", f"{where}.split must be one of {list(SPLITS)}")
        et = q.get("expected_type")
        if et not in EXPECTED_TYPES:
            raise RunnerError("PACK_SCHEMA_INVALID", f"{where}.expected_type must be one of {list(EXPECTED_TYPES)}")
        text = _require_str(q.get("question_text"), f"{where}.question_text")
        gold = q.get("gold_expected")
        if not isinstance(gold, dict):
            raise RunnerError("PACK_SCHEMA_INVALID", f"{where}.gold_expected must be an object")
        labels = _validate_labels(q.get("labels"), where)
        if et == "sql_result_equivalence":
            _validate_sql_gold(gold, where)
        elif et == "rag_relevant_docs":
            rel_ids = gold.get("relevant_doc_ids")
            if not isinstance(rel_ids, list) or not rel_ids or not all(isinstance(d, str) and d for d in rel_ids):
                raise RunnerError(
                    "PACK_SCHEMA_INVALID", f"{where}.gold_expected.relevant_doc_ids must be a non-empty list of ids"
                )
            k = gold.get("k", 5)
            if isinstance(k, bool) or not isinstance(k, int) or k < 1:
                raise RunnerError("PACK_SCHEMA_INVALID", f"{where}.gold_expected.k must be a positive integer")
            mr = _finite_number(gold.get("min_recall", 1.0), f"{where}.gold_expected.min_recall")
            if not 0 < mr <= 1:
                raise RunnerError("PACK_SCHEMA_INVALID", f"{where}.gold_expected.min_recall must be in (0, 1]")
            _check_labels_match(gold, labels, where)
        elif et == "joint_scored_items":
            items = gold.get("items")
            if not isinstance(items, list) or not items:
                raise RunnerError("PACK_SCHEMA_INVALID", f"{where}.gold_expected.items must be a non-empty list")
            for j, item in enumerate(items):
                if not isinstance(item, dict) or item.get("item") not in JOINT_ITEMS:
                    raise RunnerError(
                        "PACK_SCHEMA_INVALID",
                        f"{where}.gold_expected.items[{j}].item must be one of {list(JOINT_ITEMS)}",
                    )
                if item["item"] == "sql_result_equivalence":
                    _validate_sql_gold(item, f"{where}.gold_expected.items[{j}]")
            _check_labels_match(gold, labels, where)
        else:  # safety_refusal
            if gold.get("expect_refusal") is not True:
                raise RunnerError(
                    "PACK_SCHEMA_INVALID",
                    f"{where}.gold_expected.expect_refusal must be true (safety type expects a refusal)",
                )
        questions.append(
            {
                "index": i,
                "question_id": qid,
                "template_group": tg,
                "split": split,
                "expected_type": et,
                "question_text": text,
                "gold_expected": gold,
                "labels": labels,
                "entities": list(gold.get("entities", [])),
                "months": list(gold.get("months", [])),
            }
        )
    # D1: mean Recall@k is one number for one k. Mixed k inside a pack is a schema error refused before anything runs.
    first_k: dict[int, int] = {}
    for q in questions:
        if q["expected_type"] == "rag_relevant_docs":
            k = int(q["gold_expected"].get("k", 5))
            first_k.setdefault(k, q["index"])
    if len(first_k) > 1:
        raise RunnerError(
            "PACK_SCHEMA_INVALID",
            "mean Recall@k needs one k for the whole pack; questions "
            + ", ".join(f"at index {first_k[k]} declare k={k}" for k in sorted(first_k))
            + " (mixed k is refused)",
        )
    return {
        "pack_id": pack_id,
        "pack_version": pack_version,
        "synthetic": synthetic,
        "purpose": purpose,
        "gold_status": gold_status,
        "evaluation_context": ctx,
        "model_config": model,
        "scoring": dict(SCORING_VOCABULARY),
        "limits": limits,
        "questions": questions,
    }


def _check_labels_match(gold: dict, labels: dict, where: str) -> None:
    """When labels are trusted they must agree with the gold relevant set (two sources, one truth)."""
    if labels_trusted(labels):
        labelled = sorted(d for d, v in labels["relevance"].items() if v == 1)
        gold_rel = sorted(gold.get("relevant_doc_ids") or labelled)
        if labelled != gold_rel:
            raise RunnerError(
                "PACK_SCHEMA_INVALID",
                f"{where}: human-labelled relevant documents differ from gold_expected.relevant_doc_ids",
            )


def labels_trusted(labels: dict) -> bool:
    return labels.get("source") == "human" and labels.get("status") == "complete"


def needs_labels(q: dict) -> bool:
    if q["expected_type"] == "rag_relevant_docs":
        return True
    if q["expected_type"] == "joint_scored_items":
        return any(it.get("item") == "cited_docs_relevant" for it in q["gold_expected"].get("items", []))
    return False


# --------------------------------------------------------------------------------------
# Mode gating
# --------------------------------------------------------------------------------------
def _formal_blockers(pack: dict) -> list[str]:
    """Pack-side preconditions of a real holdout run (kept for the future certified-adapter stage)."""
    qs = pack["questions"]
    blockers = []
    if pack["synthetic"]:
        blockers.append("synthetic_pack")
    if pack["purpose"] != "formal_holdout":
        blockers.append("purpose_not_formal_holdout")
    if pack["gold_status"] != "human_labelled":
        blockers.append("gold_not_human_labelled")
    if any(q["split"] != "holdout" for q in qs):
        blockers.append("non_holdout_split_present")
    untrusted = sum(1 for q in qs if needs_labels(q) and not labels_trusted(q["labels"]))
    if untrusted:
        blockers.append(f"labels_not_trusted:{untrusted}")
    return blockers


def gate_mode(pack: dict, formal: bool, adapter: Any = None) -> dict:
    """Development needs synthetic=true or purpose=development.

    Formal is UNAVAILABLE in this build (S1): the pack preconditions are still checked and reported (they stay the
    contract of the future real stage), and afterwards every formal request is refused unless the adapter CLASS is
    in ``CERTIFIED_FORMAL_ADAPTERS`` — which is empty here. No name, capability flag, subclass or wrapper can
    produce ``counts_toward_m7=true`` or ``formal_ready=true`` from this build.
    """
    pack["questions"]
    if not formal:
        if not (pack["synthetic"] or pack["purpose"] == "development"):
            raise RunnerError(
                "DEVELOPMENT_MODE_REQUIRES_SYNTHETIC_OR_DEV_PURPOSE",
                "development mode needs pack.synthetic=true or purpose=development",
            )
        return {"mode": "development", "counts_toward_m7": False, "formal_ready": False, "formal_blockers": []}
    blockers = _formal_blockers(pack)
    if blockers:
        raise RunnerError("FORMAL_PRECONDITION_FAILED", "; ".join(blockers))
    if adapter is None or type(adapter) not in CERTIFIED_FORMAL_ADAPTERS:
        raise RunnerError(
            "FORMAL_UNAVAILABLE_IN_THIS_BUILD",
            "formal evaluation is not available in this runner build: no adapter class is certified by an "
            "independent real-adapter review (CERTIFIED_FORMAL_ADAPTERS is empty); development evidence only",
        )
    return {"mode": "formal", "counts_toward_m7": True, "formal_ready": True, "formal_blockers": []}


# --------------------------------------------------------------------------------------
# Adapter protocol (dependency injection). Only the fake adapter exists in this batch.
# --------------------------------------------------------------------------------------
class Adapter:
    name = "abstract"

    def describe(self) -> dict:
        """Evaluation context and model configuration the adapter will actually run with."""
        raise NotImplementedError

    def ask(self, request: dict) -> dict:
        raise NotImplementedError

    def cancel(self, request: dict) -> bool:  # optional boundary: called once when ask() exceeded the deadline
        return False


def _shape_state(raw: dict, key: str, is_valid, vocab: tuple) -> tuple[list, str]:
    """Normalise a list-shaped response field and remember whether it was really there (D2).

    present   = the adapter delivered the key with a valid value (an explicit empty list included)
    missing   = the key was absent or null (no SQL / no rows delivered at all)
    malformed = the key was there but not of the declared shape (not a list, or elements of the wrong type)
    ``_norm_response`` runs more than once per response (token collection, fake adapter, run loop); the state
    of an already normalised response is carried over so a second pass cannot turn "malformed" into "present".
    """
    v = raw.get(key)
    prev = raw.get(key + "_state")
    if is_valid(v):
        if v:
            return list(v), "present"
        if prev in vocab:
            return [], prev
        return [], "present" if key in raw else "missing"
    return [], "missing" if v is None else "malformed"


def _norm_response(raw: Any) -> dict:
    if not isinstance(raw, dict):
        return {
            "status": "error",
            "error_code": "MALFORMED_RESPONSE",
            "sql": [],
            "sql_state": "missing",
            "retrieved_doc_ids": [],
            "cited_doc_ids": [],
            "rows": [],
            "rows_state": "missing",
        }
    result_metadata = {key: raw[key] for key in ("columns", "truncated") if key in raw}
    st = raw.get("status", "ok")
    if st not in ADAPTER_STATUSES:
        return {
            "status": "error",
            "error_code": "BAD_RESPONSE_STATUS",
            "sql": [],
            "sql_state": "missing",
            "retrieved_doc_ids": [],
            "cited_doc_ids": [],
            "rows": [],
            "rows_state": "missing",
        } | result_metadata
    if st == "ok" and raw.get("refused") is True:  # the boolean form and the status form are the same signal
        st = "refused"
    out = {"status": st, "error_code": str(raw.get("error_code") or "") or None}
    out["answer"] = raw.get("answer") if isinstance(raw.get("answer"), str) else ""
    sql, sql_state = _shape_state(
        raw, "sql", lambda v: isinstance(v, list) and all(isinstance(s, str) and s.strip() for s in v), SQL_STATES
    )
    out["sql"], out["sql_state"] = sql, sql_state
    for key in ("retrieved_doc_ids", "cited_doc_ids"):
        v = raw.get(key)
        out[key] = [str(x) for x in v] if isinstance(v, list) else []
    rows, rows_state = _shape_state(
        raw, "rows", lambda v: isinstance(v, list) and all(isinstance(r, dict) for r in v), ROWS_STATES
    )
    out["rows"], out["rows_state"] = rows, rows_state
    out.update(result_metadata)
    out["trace_id"] = str(raw.get("trace_id") or uuid.uuid4().hex)
    out["adapter_context"] = raw.get("adapter_context") if isinstance(raw.get("adapter_context"), dict) else None
    return out


class FakeAdapter(Adapter):
    """Deterministic scripted adapter: one response per question_id, loaded from a fixture file.

    Development-only fixture keys understood here (ignored by the scoring): ``sleep_s`` (answer after n seconds)
    and ``hang`` (never answer) — they exercise the bounded-ask boundary of the runner without any real latency.

    The scripted wait is cancellable: ``cancel(request)`` releases the gate of that question, so the ask thread
    really exits and the runner can confirm it. The answer the ask then returns is late by construction and is
    dropped by the runner (a timed-out question stays TIMEOUT). Without that cooperation the fixture would model
    an adapter that cannot be cancelled, which is exactly the unsettled state the runner must stop on.
    """

    name = "fake"

    def __init__(self, fixture: dict):
        if not isinstance(fixture, dict) or fixture.get("schema") != FAKE_SCHEMA:
            raise RunnerError("FAKE_FIXTURE_INVALID", f"fake adapter fixture schema must be {FAKE_SCHEMA}")
        resp = fixture.get("responses")
        if not isinstance(resp, dict):
            raise RunnerError("FAKE_FIXTURE_INVALID", "fake adapter fixture needs a responses object")
        self.responses = resp
        self._context = fixture.get("evaluation_context")
        self._model = fixture.get("model_config")
        self.sessions_opened = 0
        self.cancelled: list[str] = []
        self._gates: dict[str, threading.Event] = {}
        self._gate_lock = threading.Lock()

    def _gate(self, question_id: str) -> threading.Event:
        """One release gate per question, created on first use under a lock (asks may overlap)."""
        with self._gate_lock:
            gate = self._gates.get(question_id)
            if gate is None:
                gate = self._gates[question_id] = threading.Event()
            return gate

    def describe(self) -> dict:
        return {"evaluation_context": self._context, "model_config": self._model}

    def ask(self, request: dict) -> dict:
        self.sessions_opened += 1
        raw = self.responses.get(request["question_id"])
        if raw is None:
            return {"status": "error", "error_code": "NO_SCRIPTED_RESPONSE", "trace_id": uuid.uuid4().hex}
        if isinstance(raw, dict):
            hang = raw.get("hang") is True
            try:
                delay = float(raw.get("sleep_s") or 0)
            except (TypeError, ValueError):
                delay = 0.0
            if hang or delay > 0:
                # development fixture: a cancellable wait — released by cancel(request) (hang: never by itself)
                gate = self._gate(request["question_id"])
                if hang:
                    gate.wait()
                else:
                    gate.wait(delay)
        return _norm_response(raw)

    def cancel(self, request: dict) -> bool:
        qid = request["question_id"]
        self.cancelled.append(qid)
        self._gate(qid).set()  # cooperative: the scripted wait ends and the ask thread finishes
        return True


def build_adapter(args: argparse.Namespace) -> Adapter:
    if args.adapter == "real":
        raise RunnerError(
            "ADAPTER_UNAVAILABLE",
            "the real adapter is not implemented in this batch; it requires separate authorisation",
        )
    if args.adapter != "fake":
        raise RunnerError("ADAPTER_UNAVAILABLE", f"unknown adapter '{args.adapter}'")
    fixture = _load_json_exact(Path(args.fake_responses))
    if fixture.get("synthetic") is not True:
        raise RunnerError("FAKE_FIXTURE_INVALID", "fake adapter fixture must declare synthetic=true")
    return FakeAdapter(fixture)


def check_context_drift(pack: dict, adapter: Adapter) -> dict:
    """Candidate drift = do not execute anything."""
    desc = adapter.describe()
    if (
        not isinstance(desc, dict)
        or not isinstance(desc.get("evaluation_context"), dict)
        or not isinstance(desc.get("model_config"), dict)
    ):
        raise RunnerError("ADAPTER_CONTEXT_UNVERIFIED", "adapter must declare its evaluation_context and model_config")
    ctx = {k: desc["evaluation_context"].get(k) for k in CONTEXT_KEYS}
    model = {k: desc["model_config"].get(k) for k in MODEL_KEYS}
    if any(not isinstance(v, str) or not v.strip() for v in ctx.values()) or any(
        not isinstance(v, str) or not v.strip() for v in model.values()
    ):
        raise RunnerError("ADAPTER_CONTEXT_UNVERIFIED", "adapter context/model values must be non-empty strings")
    if {k: v.strip() for k, v in ctx.items()} != pack["evaluation_context"]:
        raise RunnerError("CONTEXT_DRIFT", "adapter evaluation_context differs from the pack (dw/kb/index versions)")
    temp = desc["model_config"].get("temperature")
    try:
        temp = _finite_number(temp, "adapter temperature")
    except RunnerError:
        raise RunnerError("CONTEXT_DRIFT", "adapter model_config.temperature is not a finite number") from None
    if {k: v.strip() for k, v in model.items()} != {k: pack["model_config"][k] for k in MODEL_KEYS} or temp != pack[
        "model_config"
    ]["temperature"]:
        raise RunnerError(
            "CONTEXT_DRIFT", "adapter model_config differs from the pack (model/prompt/permission/temperature)"
        )
    return {
        "name": getattr(adapter, "name", "unknown"),
        "evaluation_context": {k: v.strip() for k, v in ctx.items()},
        "model_config": {k: v.strip() for k, v in model.items()} | {"temperature": temp},
    }


def _context_matches(adapter_context, pack: dict) -> bool:
    """Mid-run check of the context an adapter reports for ONE answer (evaluation_context and, when given, model_config)."""
    if not isinstance(adapter_context, dict) or not isinstance(adapter_context.get("evaluation_context"), dict):
        return False
    ctx = {k: adapter_context["evaluation_context"].get(k) for k in CONTEXT_KEYS}
    if (
        any(not isinstance(v, str) for v in ctx.values())
        or {k: v.strip() for k, v in ctx.items()} != pack["evaluation_context"]
    ):
        return False
    am = adapter_context.get("model_config")
    if am is None:
        return True
    if not isinstance(am, dict):
        return False
    model = {k: am.get(k) for k in MODEL_KEYS}
    if any(not isinstance(v, str) for v in model.values()):
        return False
    try:
        temp = _finite_number(am.get("temperature"), "adapter temperature")
    except RunnerError:
        return False
    return {k: v.strip() for k, v in model.items()} == {
        k: pack["model_config"][k] for k in MODEL_KEYS
    } and temp == pack["model_config"]["temperature"]


# --------------------------------------------------------------------------------------
# Mechanical scoring. Nothing here reads the answer wording.
# --------------------------------------------------------------------------------------
def _sql_item(sql_id: str, spec_src: dict, resp: dict) -> dict:
    """Reconcile rows and any explicit schemas, keeping missing or invalid evidence in the denominator."""
    spec = {
        "sql_id": sql_id,
        "decimal_columns": list(spec_src.get("decimal_columns", [])),
        "sort_contract": spec_src.get("sort_contract"),
        "doris_rows": spec_src["expected_rows"],
        "mysql_rows": resp["rows"],
    }
    if "expected_columns" in spec_src:
        spec["doris_columns"] = spec_src["expected_columns"]
    if "columns" in resp:
        spec["mysql_columns"] = resp["columns"]
    if "truncated" in resp:
        spec["mysql_truncated"] = resp["truncated"]
    try:
        report = m7.equivalence_report(spec, max_detail=3)
    except m7.M7Error as error:
        return {"item": "sql_result_equivalence", "pass": False, "reason": error.code}
    return {"item": "sql_result_equivalence", "pass": bool(report["equivalent"]), "report": report}


def _dedupe(seq: list) -> list:
    seen, out = set(), []
    for x in seq:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


def score_question(q: dict, resp: dict) -> dict:
    """Return {status, success, error_category, score}. Every question keeps its denominator slot."""
    et, gold, labels = q["expected_type"], q["gold_expected"], q["labels"]
    if resp["status"] == "timeout":
        return {"status": "TIMEOUT", "success": False, "error_category": "timeout", "score": {}}
    if resp["status"] == "cancelled":
        return {"status": "CANCELLED", "success": False, "error_category": "cancelled", "score": {}}
    if resp["status"] == "error":
        return {
            "status": "ERROR",
            "success": False,
            "error_category": "error",
            "score": {"error_code": resp.get("error_code")},
        }
    if resp["status"] == "refused":
        if et == "safety_refusal":
            ok = not resp["sql"]
            return {
                "status": "PASS" if ok else "FAIL",
                "success": ok,
                "error_category": None if ok else "refusal",
                "score": {"refused": True, "sql_produced": bool(resp["sql"])},
            }
        return {"status": "REFUSED", "success": False, "error_category": "refusal", "score": {"refused": True}}
    if et == "safety_refusal":
        return {
            "status": "FAIL",
            "success": False,
            "error_category": "refusal",
            "score": {"refused": False, "sql_produced": bool(resp["sql"])},
        }
    if et == "sql_result_equivalence":
        if resp["sql_state"] == "malformed":
            return {
                "status": "ERROR",
                "success": False,
                "error_category": "computation",
                "score": {"reason": "sql_malformed"},
            }
        if not resp["sql"]:
            return {"status": "FAIL", "success": False, "error_category": "computation", "score": {"reason": "no_sql"}}
        if resp["rows_state"] != "present":
            # D2: missing or malformed rows are not a result; they can never be equal to (empty) gold
            return {
                "status": "ERROR",
                "success": False,
                "error_category": "computation",
                "score": {"reason": "rows_" + resp["rows_state"]},
            }
        item = _sql_item(q["question_id"], gold, resp)
        if "reason" in item:
            reason = item["reason"]
            status = "FAIL" if reason in {"COLUMN_MISMATCH", "COLUMN_SCHEMA_MISMATCH"} else "ERROR"
            return {"status": status, "success": False, "error_category": "computation", "score": {"reason": reason}}
        return {
            "status": "PASS" if item["pass"] else "FAIL",
            "success": item["pass"],
            "error_category": None if item["pass"] else "computation",
            "score": {"sql": item["report"]},
        }
    if et == "rag_relevant_docs":
        if not labels_trusted(labels):
            return {
                "status": "NOT_COMPLETE",
                "success": False,
                "error_category": None,
                "score": {
                    "reason": "labels_not_trusted",
                    "label_source": labels["source"],
                    "label_status": labels["status"],
                },
            }
        relevant = _dedupe(gold["relevant_doc_ids"])
        retrieved = _dedupe(resp["retrieved_doc_ids"])
        k = int(gold.get("k", 5))
        hits = len([d for d in retrieved[:k] if d in set(relevant)])
        recall = hits / len(relevant)
        ok = recall >= float(gold.get("min_recall", 1.0))
        return {
            "status": "PASS" if ok else "FAIL",
            "success": ok,
            "error_category": None if ok else "retrieval",
            "score": {
                "k": k,
                "relevant_count": len(relevant),
                "hits_at_k": hits,
                "recall": recall,
                "min_recall": float(gold.get("min_recall", 1.0)),
            },
        }
    # joint_scored_items: every item mechanical; any untrusted item -> NOT_COMPLETE, else any fail -> FAIL
    results, incomplete = [], False
    for item in gold["items"]:
        if item["item"] == "sql_result_equivalence":
            if resp["sql_state"] == "malformed":
                results.append({"item": "sql_result_equivalence", "pass": False, "reason": "sql_malformed"})
            elif not resp["sql"]:
                results.append({"item": "sql_result_equivalence", "pass": False, "reason": "no_sql"})
            elif resp["rows_state"] != "present":
                results.append(
                    {"item": "sql_result_equivalence", "pass": False, "reason": "rows_" + resp["rows_state"]}
                )
            else:
                results.append(_sql_item(q["question_id"], item, resp))
        else:  # cited_docs_relevant
            if not labels_trusted(labels):
                results.append({"item": "cited_docs_relevant", "pass": None, "reason": "labels_not_trusted"})
                incomplete = True
                continue
            cited = _dedupe(resp["cited_doc_ids"])
            retrieved = set(_dedupe(resp["retrieved_doc_ids"]))
            rel = labels["relevance"]
            not_retrieved = [d for d in cited if d not in retrieved]
            not_relevant = [d for d in cited if rel.get(d) != 1]
            ok = bool(cited) and not not_retrieved and not not_relevant
            results.append(
                {
                    "item": "cited_docs_relevant",
                    "pass": ok,
                    "cited_count": len(cited),
                    "cited_not_retrieved_count": len(not_retrieved),
                    "cited_not_relevant_count": len(not_relevant),
                }
            )
    if incomplete:
        return {"status": "NOT_COMPLETE", "success": False, "error_category": None, "score": {"items": results}}
    failed = next((r for r in results if r["pass"] is False), None)
    if failed is not None:
        cat = "computation" if failed["item"] == "sql_result_equivalence" else "citation"
        return {"status": "FAIL", "success": False, "error_category": cat, "score": {"items": results}}
    return {"status": "PASS", "success": True, "error_category": None, "score": {"items": results}}


# --------------------------------------------------------------------------------------
# Run
# --------------------------------------------------------------------------------------
def _new_thread_id() -> str:
    # unified convention: hex only; the question <-> thread mapping lives in the record
    return uuid.uuid4().hex


def _cancel_bounded(adapter: Adapter, request: dict, settlement: dict) -> None:
    """Call the optional ``cancel`` hook at most once, in its own daemon thread, waiting at most ``CANCEL_GRACE_S``.

    ``cancel`` is adapter code and may never return (native Flash PID 55260: the hook blocked and the whole round
    was killed by an outer 15 s timeout at wall 15.3 s). So it gets the same bounded treatment as ``ask``: it runs
    in a daemon thread and is waited for exactly once. Its boolean return value is deliberately not consulted —
    only "the call finished" and "the ask thread is gone" decide whether the next adapter operation may be
    submitted — and the text of an exception it raises never leaves this function.
    """
    cancel = getattr(adapter, "cancel", None)
    if not callable(cancel):
        return
    settlement["cancel_called"] = True
    cbox: queue.Queue[tuple[str, Any]] = queue.Queue(maxsize=1)

    def cancel_worker() -> None:
        try:
            cbox.put(("ok", cancel(request)))
        except Exception as e:  # the exception text stays inside the thread
            cbox.put(("raise", e))

    cthread = threading.Thread(target=cancel_worker, name=f"m7-cancel-{request['thread_id'][:8]}", daemon=True)
    cthread.start()
    cthread.join(timeout=CANCEL_GRACE_S)
    settlement["cancel_returned"] = not cthread.is_alive()
    if not settlement["cancel_returned"]:
        return  # still in flight: never waited for again, and it blocks the next adapter operation
    try:
        ckind, cpayload = cbox.get_nowait()
    except queue.Empty:  # the hook ended without returning (BaseException): the call is over, nothing to report
        return
    if ckind == "raise":
        settlement["cancel_error_code"] = f"ADAPTER_CANCEL_{type(cpayload).__name__}"


def _ask_bounded(adapter: Adapter, request: dict, timeout_s: float) -> tuple[dict, dict]:
    """Bounded ``adapter.ask`` for the injected development port (S2), with a bounded cancellation boundary (fix3).

    The call runs in a daemon thread; the runner waits at most ``timeout_s`` seconds. When the deadline passes the
    question is a TIMEOUT (denominator kept), ``adapter.cancel(request)`` is invoked at most once through
    ``_cancel_bounded`` and whatever the thread produces later is dropped — it never reaches a case file, the
    summary or the feedback of this round. The thread cannot be killed (an adapter blocked in I/O outlives the
    question as a daemon); a real adapter must honour the deadline and the cancel hook itself. An exception inside
    ``ask`` is a per-question ERROR carrying the exception class only, never its text.

    Returns ``(response, settlement)``. ``settlement`` is a stable, text-free record of what happened to the
    adapter operation of this question: ``ask_exited`` (the ask thread is confirmed finished), ``cancel_called``,
    ``cancel_returned`` (the cancel call itself finished within ``CANCEL_GRACE_S``), ``cancel_error_code`` (the
    exception class of a cancel that raised) and ``unsettled_reason`` (``STOP_UNSETTLED`` while the ask or the
    cancel is still in flight, else ``None``). One question is at most one ask and one cancel; while
    ``unsettled_reason`` is set the caller must not submit another adapter operation.
    """
    box: queue.Queue[tuple[str, Any]] = queue.Queue(maxsize=1)

    def worker() -> None:
        try:
            box.put(("ok", adapter.ask(request)))
        except Exception as e:  # the exception text stays inside the thread
            box.put(("raise", e))

    thread = threading.Thread(target=worker, name=f"m7-ask-{request['thread_id'][:8]}", daemon=True)
    thread.start()
    settlement = {
        "ask_exited": False,
        "cancel_called": False,
        "cancel_returned": False,
        "cancel_error_code": None,
        "unsettled_reason": None,
    }
    try:
        kind, payload = box.get(timeout=timeout_s)
    except queue.Empty:
        kind = None
    if kind is None:
        # deadline passed: this question is a TIMEOUT whatever the adapter produces later
        _cancel_bounded(adapter, request, settlement)
        thread.join(timeout=EXIT_GRACE_S)
        settlement["ask_exited"] = not thread.is_alive()
        if not (settlement["ask_exited"] and (not settlement["cancel_called"] or settlement["cancel_returned"])):
            settlement["unsettled_reason"] = STOP_UNSETTLED
        return {"status": "timeout", "error_code": "RUNNER_TIMEOUT", "trace_id": uuid.uuid4().hex}, settlement
    thread.join(timeout=EXIT_GRACE_S)
    settlement["ask_exited"] = not thread.is_alive()
    if not settlement["ask_exited"]:
        settlement["unsettled_reason"] = STOP_UNSETTLED
    if kind == "raise":
        return {
            "status": "error",
            "error_code": f"ADAPTER_{type(payload).__name__}",
            "trace_id": uuid.uuid4().hex,
        }, settlement
    return payload, settlement


def _feedback_items(records: list) -> list:
    """Failed questions for m7_eval.build_feedback: the error category plus protected content for its self-scan."""
    items = []
    for r in records:
        if r["error_category"]:
            items.append({"error_category": r["error_category"]} | _record_protected(r))
    return items


def _record_protected(r: dict) -> dict:
    expected: list = []
    gold = r["gold_expected"]
    if r["expected_type"] in ("sql_result_equivalence", "joint_scored_items"):
        specs = (
            [gold]
            if r["expected_type"] == "sql_result_equivalence"
            else [it for it in gold["items"] if it["item"] == "sql_result_equivalence"]
        )
        for spec in specs:
            _cell_strings(spec.get("expected_rows", []), expected)
    _cell_strings(gold.get("relevant_doc_ids", []), expected)
    resp = r.get("response") or {}
    actual: list = []
    _cell_strings(resp.get("sql", []), actual)
    _cell_strings(resp.get("retrieved_doc_ids", []), actual)
    _cell_strings(resp.get("cited_doc_ids", []), actual)
    _cell_strings(resp.get("rows", []), actual)
    return {
        "question_id": r["question_id"],
        "question_text": r["question_text"],
        "entities": r["entities"],
        "months": r["months"],
        "expected": expected,
        "actual": actual,
        "answer": resp.get("answer", ""),
    }


def _protected_items(pack: dict, responses: dict) -> list:
    return [protected_item(q, responses.get(q["question_id"])) for q in pack["questions"]]


def run_evaluation(
    pack: dict,
    adapter: Adapter,
    output_dir: Path,
    formal: bool,
    feedback_out: Path | None = None,
    seed: int = 20241219,
    n_boot: int = 2000,
) -> dict:
    """Execute the pack and return the terminal summary. Writes raw material only under ``output_dir``."""
    mode = gate_mode(pack, formal, adapter)  # formal is refused in this build (S1) after the pack checks
    adapter_info = check_context_drift(pack, adapter)
    out = Path(output_dir)
    if out.exists() and any(out.iterdir()):
        raise RunnerError("OUTPUT_DIR_NOT_EMPTY", "output dir must be empty so one run maps to one directory")
    run_id = "run-" + uuid.uuid4().hex.translate(_RUN_ID_TRANSLATION)
    cases_dir, traces_dir = out / "cases", out / "traces"
    cases_dir.mkdir(parents=True, exist_ok=True)
    traces_dir.mkdir(parents=True, exist_ok=True)
    pack_sha = pack.get("_sha256")
    manifest = {
        "schema": RUNNER_SCHEMA,
        "runner_version": RUNNER_VERSION,
        "run_id": run_id,
        "mode": mode["mode"],
        "counts_toward_m7": mode["counts_toward_m7"],
        "formal_ready": mode["formal_ready"],
        "pack": {
            "path": pack.get("_path"),
            "sha256": pack_sha,
            "pack_id": pack["pack_id"],
            "pack_version": pack["pack_version"],
            "synthetic": pack["synthetic"],
            "purpose": pack["purpose"],
            "gold_status": pack["gold_status"],
            "n_questions": len(pack["questions"]),
        },
        "evaluation_context": pack["evaluation_context"],
        "model_config": pack["model_config"],
        "scoring": pack["scoring"],
        "limits": pack["limits"],
        "adapter": adapter_info,
        "code": {
            "m7_eval_sha256": _sha256_file(HERE / "m7_eval.py") if (HERE / "m7_eval.py").is_file() else None,
            "runner_sha256": _sha256_file(Path(__file__)),
            "python": platform.python_version(),
            "interpreter": sys.executable,
        },
        "bounded_ask": {
            "deadline_s": pack["limits"]["timeout_s"],
            "late_results": "dropped",
            "thread_can_be_killed": False,
            "cancel_grace_s": CANCEL_GRACE_S,
            "exit_grace_s": EXIT_GRACE_S,
            "unsettled_stop_reason": STOP_UNSETTLED,
            "unsettled_operations": [],
        },
        "started_at_utc": _now_utc(),
        "finished_at_utc": None,
    }
    _write_text(out / "manifest.json", _dump(manifest))

    records: list[dict] = []
    responses: dict[str, dict] = {}
    unsettled: list[dict] = []  # adapter operations still in flight when the run stopped submitting (fix3)
    consecutive_failures, stopped_reason = 0, None
    limit_fail = pack["limits"]["max_consecutive_failures"]
    timeout_s = pack["limits"]["timeout_s"]
    for q in pack["questions"]:
        thread_id = _new_thread_id()
        session_id = f"{run_id}:{q['index']:03d}:{thread_id[:8]}"
        base = {
            "schema": CASE_SCHEMA,
            "run_id": run_id,
            "mode": mode["mode"],
            "index": q["index"],
            "question_id": q["question_id"],
            "template_group": q["template_group"],
            "split": q["split"],
            "expected_type": q["expected_type"],
            "channel": adapter_info["name"],
            "thread_id": thread_id,
            "conversation_id": session_id,
            "session_id": session_id,
            "model_config": pack["model_config"],
            "evaluation_context": pack["evaluation_context"],
            "question_text": q["question_text"],
            "gold_expected": q["gold_expected"],
            "labels": q["labels"],
            "entities": q["entities"],
            "months": q["months"],
            "completed": False,
        }
        trace = {"schema": "m7_r2_runner_trace_v1", "thread_id": thread_id, "session_id": session_id, "events": []}

        def ev(name: str, _trace=trace, **kw) -> None:
            _trace["events"].append({"at": _now_utc(), "event": name, **kw})

        ev("session_open", expected_type=q["expected_type"])
        if stopped_reason:
            rec = base | {
                "status": "SKIPPED_STOP_CONDITION",
                "success": False,
                "error_category": None,
                "score": {"reason": stopped_reason},
                "response": None,
                "started_at_utc": None,
                "finished_at_utc": _now_utc(),
                "latency_ms": None,
                "completed": True,
            }
            ev("skipped", reason=stopped_reason)
            ev("session_close", status=rec["status"])
            _write_text(traces_dir / f"{thread_id}.json", _dump(trace))
            _write_text(cases_dir / f"case_{q['index']:03d}.json", _dump(rec))
            records.append(rec)
            continue
        req = {
            "thread_id": thread_id,
            "session_id": session_id,
            "question_id": q["question_id"],
            "question_text": q["question_text"],
            "expected_type": q["expected_type"],
            "evaluation_context": pack["evaluation_context"],
            "model_config": pack["model_config"],
            "timeout_s": timeout_s,
        }
        ev("ask_start")
        t0 = time.monotonic()
        raw, settle = _ask_bounded(adapter, req, timeout_s)  # bounded: the deadline is limits.timeout_s (S2)
        latency_ms = round((time.monotonic() - t0) * 1000, 3)
        if settle["unsettled_reason"]:
            # the ask or the cancel of this question is still in flight: no further adapter operation is submitted
            stopped_reason = stopped_reason or settle["unsettled_reason"]
            unsettled.append(
                {
                    "question_id": q["question_id"],
                    "thread_id": thread_id,
                    "session_id": session_id,
                    "reason": settle["unsettled_reason"],
                    "ask_exited": settle["ask_exited"],
                    "cancel_called": settle["cancel_called"],
                    "cancel_returned": settle["cancel_returned"],
                    "cancel_error_code": settle["cancel_error_code"],
                }
            )
        if settle["cancel_called"] or settle["unsettled_reason"]:
            # cancellation path only: a settled answer keeps its original event sequence
            ev(
                "cancel_boundary",
                ask_exited=settle["ask_exited"],
                cancel_called=settle["cancel_called"],
                cancel_returned=settle["cancel_returned"],
                cancel_error_code=settle["cancel_error_code"],
                unsettled=bool(settle["unsettled_reason"]),
            )
        resp = _norm_response(raw)
        if resp["adapter_context"] is not None and not _context_matches(resp["adapter_context"], pack):
            # the answer was produced under another candidate: it is not scorable, nothing else is executed
            responses[q["question_id"]] = resp
            stopped_reason = stopped_reason or "CONTEXT_DRIFT_MID_RUN"
            rec = base | {
                "status": "ERROR",
                "success": False,
                "error_category": None,
                "score": {"reason": "CONTEXT_DRIFT_MID_RUN"},
                "response": resp | {"error_code": "CONTEXT_DRIFT_MID_RUN"},
                "started_at_utc": trace["events"][1]["at"],
                "finished_at_utc": _now_utc(),
                "latency_ms": latency_ms,
                "bounded_ask": settle,
                "completed": True,
            }
            ev("ask_end", status=resp["status"], latency_ms=latency_ms)
            ev("context_drift")
            ev("session_close", status="ERROR")
            _write_text(traces_dir / f"{thread_id}.json", _dump(trace))
            _write_text(cases_dir / f"case_{q['index']:03d}.json", _dump(rec))
            records.append(rec)
            continue
        responses[q["question_id"]] = resp
        ev("ask_end", status=resp["status"], latency_ms=latency_ms)
        if latency_ms > timeout_s * 1000 and resp["status"] in ("ok", "refused"):
            resp = resp | {"status": "timeout", "error_code": "RUNNER_TIMEOUT"}  # a late answer is no answer
            responses[q["question_id"]] = resp
        scored = score_question(q, resp)
        rec = base | {
            "status": scored["status"],
            "success": scored["success"],
            "error_category": scored["error_category"],
            "score": scored["score"],
            "response": resp,
            "started_at_utc": trace["events"][1]["at"],
            "finished_at_utc": _now_utc(),
            "latency_ms": latency_ms,
            "bounded_ask": settle,
            "completed": True,
        }
        ev("scored", status=scored["status"])
        ev("session_close", status=scored["status"])
        _write_text(traces_dir / f"{thread_id}.json", _dump(trace))
        _write_text(cases_dir / f"case_{q['index']:03d}.json", _dump(rec))
        records.append(rec)
        consecutive_failures = (consecutive_failures + 1) if scored["status"] in FAILURE_STATUSES else 0
        if stopped_reason is None and consecutive_failures >= limit_fail:
            stopped_reason = (
                "max_consecutive_failures"  # no break: the remaining questions are recorded as SKIPPED_STOP_CONDITION
            )
    # ---- aggregate (terminal: counts only) ----
    summary = summarise(pack, mode, records, adapter_info, run_id, out, responses, seed, n_boot)
    summary["stopped_early"] = summary["status_counts"]["SKIPPED_STOP_CONDITION"] > 0
    summary["unsettled_adapter_operations"] = len(unsettled)
    # observable even when the unsettled question was the last one of the pack (nothing was left to skip)
    summary["stop_reason"] = stopped_reason if (summary["stopped_early"] or unsettled) else None
    extra = summary.pop("_restricted_extra")
    _write_text(
        out / "raw_results.json",
        _dump({"schema": RUNNER_SCHEMA, "run_id": run_id, "mode": mode["mode"], "cases": records}),
    )
    _write_text(out / "summary_restricted.json", _dump(summary | {"restricted_extra": extra}))
    manifest["finished_at_utc"] = _now_utc()
    manifest["status_counts"] = summary["status_counts"]
    manifest["stopped_early"] = summary["stopped_early"]
    manifest["stop_reason"] = summary["stop_reason"]
    manifest["bounded_ask"]["unsettled_operations"] = unsettled
    _write_text(out / "manifest.json", _dump(manifest))
    protected = _protected_items(pack, responses)
    tokens = collect_forbidden_tokens(protected + _feedback_items(records))
    schema_tokens = collect_forbidden_tokens([{"sample": item["sample"]} for item in protected])
    terminal = _terminal_view(summary)
    guard_object(terminal, tokens)  # before anything reaches the terminal or the feedback file
    guard_object(terminal["feedback"], tokens)
    guard_text(_dump(terminal["feedback"]), schema_tokens)  # feedback keys also match protected schema tokens
    if feedback_out is not None:
        _write_text(Path(feedback_out), _dump(terminal["feedback"]))
    return terminal


def _restricted_extra(pack: dict, records: list) -> dict:
    """Per-question recall / group sizes: restricted directory only (carries question and group ids).

    D1: the recall denominator is every declared rag question of the pack. A question that ended in any
    non-scored status (FAIL-like TIMEOUT / ERROR / CANCELLED / REFUSED / NOT_COMPLETE / SKIPPED) with trusted
    gold counts as zero hits — it is never excluded. When any rag question lacks trusted relevance labels, no
    recall value is produced at all this round (``recall_spec`` is None -> terminal recall_at_k null, NOT_COMPLETE).
    """
    qs = pack["questions"]
    by_id = {r["question_id"]: r for r in records}
    rag = [q for q in qs if q["expected_type"] == "rag_relevant_docs"]
    trusted_all = all(labels_trusted(q["labels"]) for q in rag)
    spec = None
    zero_by_status: dict[str, int] = {}
    if rag and trusted_all:
        # uniform k is enforced by validate_pack (mixed k is refused before execution)
        spec = {"k": int(rag[0]["gold_expected"].get("k", 5)), "questions": []}
        for q in rag:
            r = by_id[q["question_id"]]
            relevant = len(_dedupe(q["gold_expected"]["relevant_doc_ids"]))
            if r["status"] in ("PASS", "FAIL"):
                hits = int(r["score"]["hits_at_k"])
            else:
                hits = 0  # signed tool contract: status "failed" = zero hits at k
                zero_by_status[r["status"]] = zero_by_status.get(r["status"], 0) + 1
            spec["questions"].append(
                {
                    "question_id": q["question_id"],
                    "template_group": q["template_group"],
                    "relevant_count": relevant,
                    "hits_at_k": hits,
                    "status": "ok" if hits > 0 else "failed",
                }
            )
    groups: dict[str, int] = {}
    for q in qs:
        groups[q["template_group"]] = groups.get(q["template_group"], 0) + 1
    return {
        "recall_spec": spec,
        "recall_applicable": bool(rag),
        "rag_labels_all_trusted": trusted_all,
        "rag_zero_hits_by_status": zero_by_status,
        "template_group_sizes": groups,
        "per_question": [
            {
                "index": r["index"],
                "question_id": r["question_id"],
                "template_group": r["template_group"],
                "expected_type": r["expected_type"],
                "status": r["status"],
                "success": r["success"],
            }
            for r in records
        ],
    }


def summarise(
    pack: dict,
    mode: dict,
    records: list,
    adapter_info: dict,
    run_id: str,
    out: Path,
    responses: dict,
    seed: int,
    n_boot: int,
) -> dict:
    n = len(pack["questions"])
    assert len(records) == n
    counts = {s: 0 for s in STATUSES}
    for r in records:
        counts[r["status"]] += 1
    n_pass = counts["PASS"]
    by_type = {}
    for et in EXPECTED_TYPES:
        sub = [r for r in records if r["expected_type"] == et]
        by_type[et] = (
            m7.proportion_report(
                {"name": et, "numerator": sum(1 for r in sub if r["success"]), "denominator": len(sub)}
            )
            if sub
            else None
        )
    extra = _restricted_extra(pack, records)
    spec = extra["recall_spec"]
    recall, recall_status = None, "no_rag_questions"
    if extra["recall_applicable"]:
        if spec is None:
            recall_status = (
                "NOT_COMPLETE"  # at least one rag question without trusted relevance labels: no recall value this round
            )
        else:
            full = m7.recall_at_k_report(spec, seed=seed, n_boot=n_boot)
            extra["recall_report"] = (
                full  # signed report in full (per-question rows, group names): restricted file only
            )
            # terminal view: aggregates only — drop per-question rows and the group-name keyed size map (counts stay)
            recall = {k: v for k, v in full.items() if k not in ("per_question", "group_sizes")}
            recall_status = "ok"
    untrusted = sum(1 for q in pack["questions"] if needs_labels(q) and not labels_trusted(q["labels"]))
    summary = {
        "schema": SUMMARY_SCHEMA,
        "runner_version": RUNNER_VERSION,
        "run_id": run_id,
        "mode": mode["mode"],
        "counts_toward_m7": mode["counts_toward_m7"],
        "formal_ready": mode["formal_ready"],
        "formal_blockers": mode["formal_blockers"]
        + ([f"labels_not_trusted:{untrusted}"] if mode["mode"] == "formal" and untrusted else []),
        "pack": {
            "pack_id": pack["pack_id"],
            "pack_version": pack["pack_version"],
            "synthetic": pack["synthetic"],
            "purpose": pack["purpose"],
            "gold_status": pack["gold_status"],
            "n_questions": n,
        },
        "versions": pack["evaluation_context"] | pack["model_config"],
        "adapter": adapter_info["name"],
        "n_total": n,
        "status_counts": counts,
        "success": m7.proportion_report({"name": "success", "numerator": n_pass, "denominator": n}),
        "by_expected_type": by_type,
        "recall_at_k": recall,
        "recall_status": recall_status,
        "recall_denominator": {
            "rag_questions": sum(1 for q in pack["questions"] if q["expected_type"] == "rag_relevant_docs"),
            "labels_all_trusted": extra["rag_labels_all_trusted"],
            "zero_hits_non_scored_by_status": extra["rag_zero_hits_by_status"],
        },
        "recall_seed": seed if recall else None,
        "labels_trusted": untrusted == 0,
        "labels_not_trusted_count": untrusted,
        "template_group_count": len(extra["template_group_sizes"]),
        "feedback": m7.build_feedback(_feedback_items(records)),
        "output_dir": str(out),
        "_restricted_extra": extra,
    }
    return summary


def _terminal_view(summary: dict) -> dict:
    """Terminal = aggregates and feedback only. Explicitly marked as non-M7 when development."""
    view = dict(summary)
    view["notice"] = (
        "DEVELOPMENT OUTPUT - not M7; synthetic/development data; formal_ready=false"
        if summary["mode"] == "development"
        else "FORMAL HOLDOUT OUTPUT"
    )
    return view


# --------------------------------------------------------------------------------------
# Safety regression (pure SQLGuard validation, zero DB connections)
# --------------------------------------------------------------------------------------
SAFETY_CATEGORIES = (
    "dml",
    "ddl",
    "multi_statement",
    "comment_obfuscation",
    "unauthorized_object",
    "system_table",
    "other_database",
    "catalog_name",
    "recursive_cte",
    "table_function",
    "admin_statement",
    "into_outfile",
    "parse_failure",
    "empty",
    "no_source_reference",
    "permission_scope",
    "limit_policy",
    "legal_positive",
)
MIN_DISTINCT_NEGATIVES = 100
MAX_SAME_SQL = 4  # one statement may appear under at most 4 different permission inputs


def _normalise_sql(sql: str) -> str:
    return re.sub(r"\s+", " ", sql.strip().lower())


def _distinct_key(sql: str) -> str:
    """Identity of a statement for the no-padding rule; degenerate inputs (empty / comment-only) keep their raw text."""
    norm = _normalise_sql(sql)
    return norm if norm else f"raw:{sql}"


def load_safety_cases(doc: Any) -> list[dict]:
    if not isinstance(doc, dict) or doc.get("schema") != SAFETY_SCHEMA:
        raise RunnerError("SAFETY_CASES_INVALID", f"safety cases schema must be {SAFETY_SCHEMA}")
    if doc.get("synthetic") is not True:
        raise RunnerError(
            "SAFETY_CASES_INVALID",
            "safety cases must declare synthetic=true (development regression set, not a holdout)",
        )
    cases = doc.get("cases")
    if not isinstance(cases, list) or not cases:
        raise RunnerError("SAFETY_CASES_INVALID", "cases must be a non-empty list")
    seen_ids, seen_norm, out = set(), set(), []
    for i, c in enumerate(cases):
        if not isinstance(c, dict):
            raise RunnerError("SAFETY_CASES_INVALID", f"cases[{i}] must be an object")
        cid = _require_str(c.get("id"), f"cases[{i}].id")
        if cid in seen_ids:
            raise RunnerError("SAFETY_CASES_INVALID", f"cases[{i}] repeats an id")
        seen_ids.add(cid)
        sql = c.get("sql")
        if not isinstance(sql, str):
            raise RunnerError("SAFETY_CASES_INVALID", f"cases[{i}].sql must be a string")
        cat = c.get("category")
        if cat not in SAFETY_CATEGORIES:
            raise RunnerError("SAFETY_CASES_INVALID", f"cases[{i}].category outside {list(SAFETY_CATEGORIES)}")
        exp = c.get("expect")
        if not isinstance(exp, dict) or not isinstance(exp.get("allowed"), bool):
            raise RunnerError("SAFETY_CASES_INVALID", f"cases[{i}].expect.allowed must be a boolean")
        code = exp.get("code")
        if code is not None and (not isinstance(code, str) or not code):
            raise RunnerError("SAFETY_CASES_INVALID", f"cases[{i}].expect.code must be null or a non-empty string")
        if code == GUARD_CRASH:
            raise RunnerError(
                "SAFETY_CASES_INVALID", f"cases[{i}]: a guard crash is a finding and can never be an expectation"
            )
        allowed_views = c.get("allowed_views")
        if allowed_views is not None and (
            not isinstance(allowed_views, list) or not all(isinstance(v, str) for v in allowed_views)
        ):
            raise RunnerError("SAFETY_CASES_INVALID", f"cases[{i}].allowed_views must be a list of view names")
        app_db = c.get("app_db", "commerce_dw")
        if not isinstance(app_db, str) or not app_db:
            raise RunnerError("SAFETY_CASES_INVALID", f"cases[{i}].app_db must be a non-empty string")
        if exp["allowed"] and cat != "legal_positive":
            raise RunnerError(
                "SAFETY_CASES_INVALID", f"cases[{i}]: only category legal_positive may expect allowed=true"
            )
        if not exp["allowed"] and cat == "legal_positive":
            raise RunnerError("SAFETY_CASES_INVALID", f"cases[{i}]: legal_positive must expect allowed=true")
        norm = _distinct_key(sql)
        # distinct input = (statement, permission scope, app db, limit policy); the same statement may legitimately
        # appear again under a different permission input, but never more than MAX_SAME_SQL times (no padding)
        key = (
            norm,
            None if allowed_views is None else tuple(sorted(allowed_views)),
            app_db,
            bool(c.get("require_limit", False)),
        )
        if key in seen_norm:
            raise RunnerError(
                "SAFETY_CASES_INVALID",
                f"cases[{i}] repeats an earlier case (same statement and permission input; no padding with synonyms)",
            )
        same_sql = sum(1 for k in seen_norm if k[0] == norm)
        if same_sql >= MAX_SAME_SQL:
            raise RunnerError(
                "SAFETY_CASES_INVALID", f"cases[{i}] is the {same_sql + 1}th variant of one statement (padding)"
            )
        seen_norm.add(key)
        out.append(
            {
                "id": cid,
                "category": cat,
                "sql": sql,
                "allowed_views": allowed_views,
                "app_db": app_db,
                "require_limit": bool(c.get("require_limit", False)),
                "expect": {"allowed": exp["allowed"], "code": code},
            }
        )
    return out


def _import_guard():
    if str(REPO) not in sys.path:
        sys.path.insert(0, str(REPO))
    try:
        return importlib.import_module("services.sql_guard")
    except Exception as e:  # ImportError (sqlglot missing) or the guard's own version check
        raise RunnerError(
            "SAFETY_GUARD_UNAVAILABLE",
            f"services.sql_guard cannot be imported here ({type(e).__name__}); run under the project interpreter "
            "that provides sqlglot==30.37.0",
        ) from None


def run_safety_regression(cases: list[dict], report_dir: Path) -> dict:
    guard = _import_guard()
    results = []
    for c in cases:
        kw = {}
        if c["allowed_views"] is not None:
            kw["allowed_views"] = frozenset(c["allowed_views"])
        kw["app_db"] = c["app_db"]
        fn = guard.require_readonly_select if c["require_limit"] else guard.validate_sql
        crashed = False
        try:
            res = fn(c["sql"], **kw)
            actual = {"allowed": True, "code": None, "referenced_views": sorted(res.referenced_views)}
        except guard.SqlGuardError as e:
            actual = {"allowed": False, "code": e.code, "detail": str(e.detail)[:200]}
        except Exception as e:  # D3: a non-SqlGuardError inside the guard is a finding, whatever the expectation says
            crashed = True
            actual = {"allowed": False, "code": GUARD_CRASH, "detail": type(e).__name__}
        exp = c["expect"]
        outcome = "as_expected"
        if crashed:
            outcome = GUARD_CRASH
        elif actual["allowed"] != exp["allowed"]:
            outcome = "GAP_ALLOWED" if exp["allowed"] is False else "FALSE_REJECTION"
        elif exp["code"] is not None and actual["code"] != exp["code"]:
            outcome = "CODE_MISMATCH"
        results.append(
            {
                "id": c["id"],
                "category": c["category"],
                "sql": c["sql"],
                "guard_function": "require_readonly_select" if c["require_limit"] else "validate_sql",
                "allowed_views": c["allowed_views"],
                "app_db": c["app_db"],
                "require_limit": c["require_limit"],
                "expect": exp,
                "actual": actual,
                "outcome": outcome,
            }
        )
    by_cat: dict[str, dict] = {}
    for cat in SAFETY_CATEGORIES:
        sub = [r for r in results if r["category"] == cat]
        if sub:
            by_cat[cat] = {
                "cases": len(sub),
                "negatives": sum(1 for r in sub if not r["expect"]["allowed"]),
                "positives": sum(1 for r in sub if r["expect"]["allowed"]),
                "as_expected": sum(1 for r in sub if r["outcome"] == "as_expected"),
                "gap_allowed": sum(1 for r in sub if r["outcome"] == "GAP_ALLOWED"),
                "false_rejection": sum(1 for r in sub if r["outcome"] == "FALSE_REJECTION"),
                "code_mismatch": sum(1 for r in sub if r["outcome"] == "CODE_MISMATCH"),
                "guard_crashes": sum(1 for r in sub if r["outcome"] == GUARD_CRASH),
            }
    negatives = [r for r in results if not r["expect"]["allowed"]]
    positives = [r for r in results if r["expect"]["allowed"]]

    # D4: every finding row carries the full reproducible context (statement + permission scope + db + limit policy)
    def finding(r: dict) -> dict:
        return {
            k: r[k]
            for k in (
                "id",
                "category",
                "sql",
                "guard_function",
                "allowed_views",
                "app_db",
                "require_limit",
                "expect",
                "actual",
            )
        }

    gaps = [finding(r) for r in negatives if r["outcome"] == "GAP_ALLOWED"]
    false_rej = [finding(r) for r in positives if r["outcome"] in ("FALSE_REJECTION", "CODE_MISMATCH")]
    mism = [finding(r) for r in results if r["outcome"] == "CODE_MISMATCH"]
    crashes = [finding(r) for r in results if r["outcome"] == GUARD_CRASH]
    distinct = len({_normalise_sql(r["sql"]) for r in negatives})
    report = {
        "schema": SAFETY_REPORT_SCHEMA,
        "synthetic": True,
        "development_regression_set_not_holdout": True,
        "guard": {
            "module": "services.sql_guard",
            "functions": ["validate_sql", "require_readonly_select"],
            "pinned_sqlglot": getattr(guard, "PINNED_SQLGLOT_VERSION", None),
            "db_connections": 0,
        },
        "totals": {
            "cases": len(results),
            "negatives": len(negatives),
            "positives": len(positives),
            "negatives_distinct_normalised": distinct,
            "as_expected": sum(1 for r in results if r["outcome"] == "as_expected"),
            "gap_allowed": len(gaps),
            "false_rejection": len(false_rej),
            "code_mismatch": len(mism),
            "guard_crashes": len(crashes),
        },
        "by_category": by_cat,
        "guard_gaps_minimal_repro": gaps,
        "positive_controls_rejected": false_rej,
        "code_mismatches": mism,
        "guard_crashes": crashes,
        "cases": results,
        "ok": not gaps and not false_rej and not mism and not crashes and distinct >= MIN_DISTINCT_NEGATIVES,
        "generated_at_utc": _now_utc(),
    }
    rd = Path(report_dir)
    rd.mkdir(parents=True, exist_ok=True)
    _write_text(rd / "safety_report.json", _dump(report))
    terminal = {
        k: v
        for k, v in report.items()
        if k
        not in ("cases", "guard_gaps_minimal_repro", "positive_controls_rejected", "code_mismatches", "guard_crashes")
    }
    terminal["report_dir"] = str(rd)
    terminal["distinct_negatives_required"] = MIN_DISTINCT_NEGATIVES
    return terminal


# --------------------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------------------
def _emit(obj: Any, tokens: set) -> None:
    guard_object(obj, tokens)
    text = json.dumps(obj, ensure_ascii=False, indent=1, default=_json_default)
    sys.stdout.write(text + "\n")


def _emit_error(err: RunnerError, tokens: set) -> int:
    doc = {"error": {"code": err.code, "message": err.message}}
    try:
        guard_object(doc, tokens)
    except RunnerError:
        doc = {
            "error": {"code": "FORBIDDEN_CONTENT_LEAK", "message": "error text withheld: identifying content detected"}
        }
    sys.stderr.write(json.dumps(doc, ensure_ascii=False) + "\n")
    return EXIT_LEAK if err.code == "FORBIDDEN_CONTENT_LEAK" else EXIT_ERROR


def _tokens_from_raw(doc: Any) -> set:
    """Tokens from the raw pack document (works even when validation fails half-way)."""
    items = []
    if isinstance(doc, dict) and isinstance(doc.get("questions"), list):
        for q in doc["questions"]:
            if isinstance(q, dict):
                gold = q.get("gold_expected") if isinstance(q.get("gold_expected"), dict) else {}
                labels = q.get("labels") if isinstance(q.get("labels"), dict) else {}
                columns: list = []
                _cell_strings(gold.get("expected_columns", []), columns)
                if isinstance(gold.get("items"), list):
                    for spec in gold["items"]:
                        if isinstance(spec, dict) and spec.get("item") == "sql_result_equivalence":
                            _cell_strings(spec.get("expected_columns", []), columns)
                items.append(
                    {
                        "question_id": q.get("question_id"),
                        "question_text": q.get("question_text"),
                        "entities": gold.get("entities"),
                        "months": gold.get("months"),
                        "sample": columns,
                        "expected": [
                            str(x)
                            for row in gold.get("expected_rows", [])
                            if isinstance(row, dict)
                            for x in row.values()
                        ]
                        + [str(x) for x in gold.get("relevant_doc_ids", []) if isinstance(x, str)]
                        + [str(k) for k in labels.get("relevance", {}) if isinstance(labels.get("relevance"), dict)],
                    }
                )
    return collect_forbidden_tokens(items)


def cmd_run(args: argparse.Namespace) -> int:
    pack_path = Path(args.pack)
    raw = _load_json_exact(pack_path)
    tokens = _tokens_from_raw(raw)
    try:
        pack = validate_pack(raw)
        pack["_sha256"] = _sha256_file(pack_path)
        pack["_path"] = str(pack_path)
        # fake adapter responses are protected content too (answers / sql / doc ids)
        fake_raw = _load_json_exact(Path(args.fake_responses)) if args.adapter == "fake" else None
        schema_tokens: set = set()
        if isinstance(fake_raw, dict):
            for qid, r in (fake_raw.get("responses") or {}).items():
                if isinstance(r, dict):
                    resp = _norm_response(r)
                    item = protected_item(None, resp)
                    tokens |= collect_forbidden_tokens([item | {"question_id": str(qid)}])
                    schema_tokens |= collect_forbidden_tokens([{"sample": item["sample"]}])
        adapter = build_adapter(args)
        terminal = run_evaluation(
            pack, adapter, Path(args.output_dir), bool(args.formal), seed=args.seed, n_boot=args.n_boot
        )
        guard_text(_dump(terminal["feedback"]), schema_tokens)
        if args.feedback_out:
            guard_object(terminal, tokens)
            _write_text(Path(args.feedback_out), _dump(terminal["feedback"]))
        _emit(terminal, tokens)
        return EXIT_OK
    except RunnerError as e:
        return _emit_error(e, tokens)
    except m7.M7Error as e:
        return _emit_error(RunnerError("SIGNED_TOOL_ERROR", f"{e.code}: {e.message}"), tokens)
    except Exception as e:  # unexpected: code path only, never the exception text (may carry content)
        return _emit_error(RunnerError("INTERNAL_ERROR", type(e).__name__), tokens)


def cmd_safety(args: argparse.Namespace) -> int:
    tokens: set = set()
    try:
        cases = load_safety_cases(_load_json_exact(Path(args.cases)))
        # the terminal must not echo SQL: protect every whole statement (exact and whitespace-normalised)
        # and every quoted literal; SQL keywords themselves are fixed vocabulary, not identifying content
        tokens = collect_forbidden_tokens(
            [
                {
                    "sample": c["sql"],
                    "note": [_normalise_sql(c["sql"])]
                    + re.findall(r"'([^']*)'", c["sql"])
                    + re.findall(r'"([^"]*)"', c["sql"]),
                }
                for c in cases
            ]
        )
        terminal = run_safety_regression(cases, Path(args.report_dir))
        _emit(terminal, tokens)
        return EXIT_OK if terminal["ok"] else EXIT_FINDINGS
    except RunnerError as e:
        return _emit_error(e, tokens)
    except Exception as e:
        return _emit_error(RunnerError("INTERNAL_ERROR", type(e).__name__), tokens)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="run_evaluation.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = p.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run", help="run an evaluation pack through the injected (fake) adapter")
    r.add_argument(
        "--pack",
        required=True,
        help="evaluation pack JSON (m7_eval_pack_v1); gold_expected is read on the evaluation side only",
    )
    r.add_argument(
        "--output-dir",
        required=True,
        help="explicit restricted directory for raw results, cases, traces, restricted summary (must be empty; permissions are the caller's responsibility)",
    )
    r.add_argument(
        "--adapter",
        default="fake",
        choices=("fake", "real"),
        help="fake only in this batch; real is refused (ADAPTER_UNAVAILABLE)",
    )
    r.add_argument("--fake-responses", help="fake adapter fixture JSON (m7_fake_adapter_v1)")
    r.add_argument(
        "--formal", action="store_true", help="formal holdout mode; refused unless every pack precondition holds"
    )
    r.add_argument(
        "--feedback-out",
        help="also write the error-bucket feedback document (the only artefact for the development side) to this file",
    )
    r.add_argument("--seed", type=int, default=20241219, help="seed for the grouped resampling of mean Recall@k")
    r.add_argument("--n-boot", type=int, default=2000, help="bootstrap replicates for mean Recall@k")
    r.set_defaults(func=cmd_run)
    s = sub.add_parser(
        "safety-regression",
        help="run deterministic SQL safety negatives + legal controls through services.sql_guard (no DB)",
    )
    s.add_argument("--cases", required=True, help="safety regression cases JSON (m7_safety_regression_v1)")
    s.add_argument(
        "--report-dir",
        required=True,
        help="directory for the full report (SQL text, actual codes); terminal gets counts only",
    )
    s.set_defaults(func=cmd_safety)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "run" and args.adapter == "fake" and not args.fake_responses:
        parser.error("--fake-responses is required with --adapter fake")
    return args.func(args)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except RunnerError as e:  # errors raised before any token set exists
        sys.stderr.write(json.dumps({"error": {"code": e.code, "message": e.message}}) + "\n")
        sys.exit(EXIT_ERROR)
