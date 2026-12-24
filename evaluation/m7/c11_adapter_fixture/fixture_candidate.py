"""Fixed, public-synthetic stand-in for the normal UnifiedRuntime.ask response."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import sys
import time
from datetime import date
from decimal import Decimal
from pathlib import Path

SOURCE = {"dw_version": "public-dw", "kb_version": "public-kb", "index_version": "public-index"}
MODEL = {"model": "public-stub", "prompt_version": "public-prompt", "permission_set": "public-reader", "temperature": 0}
PIN = hashlib.sha256(b"public-synthetic-bundle").hexdigest()
AMOUNT = Decimal("9007199254740992.01")
SQL = "SELECT ym, revenue, orders FROM dws_sales_monthly LIMIT 10"
SCENARIOS = {
    "joint",
    "retrieval",
    "empty_sql",
    "refuse",
    "no_answer",
    "unavailable",
    "error",
    "cancel",
    "foreign_conversation",
    "wrong_turn",
    "foreign_path",
    "bad_sha",
    "drift",
    "source_drift",
    "foreign_document",
    "missing_filter",
    "missing_rows",
    "invalid_decimal",
    "truncated",
    "no_refusal_audit",
    "bad_fact",
    "missing_event",
    "queued",
}


def put(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False), encoding="utf-8")


def report_for(scenario: str, task_id: str) -> dict:
    source = SOURCE | {"bundle_sha256": PIN}
    if scenario == "source_drift":
        source["dw_version"] = "foreign"
    report = {
        "task_id": task_id,
        "chain": "monthly_ops",
        "source": source,
        "outcome": "ok",
        "intent": "public commerce fixture",
        "limitations": ["synthetic rows only"],
        "recommendations": ["verify scope before comparison"],
    }
    if scenario in ("refuse", "no_refusal_audit"):
        report.update(
            outcome="refused",
            tools=[{"tool": "synthetic_sql_guard", "decision": "deny", "executed": scenario == "no_refusal_audit"}],
        )
        return report
    if scenario in ("no_answer", "unavailable"):
        completed = scenario == "no_answer"
        report.update(
            outcome="no_answer" if completed else "unavailable",
            retrieval={"completed": completed, "entries": [], "cited_doc_ids": []},
            tools=[
                {
                    "tool": "synthetic_retrieval",
                    "decision": "no_evidence" if completed else "unavailable",
                    "executed": completed,
                }
            ],
        )
        return report
    if scenario not in ("retrieval", "foreign_document", "missing_filter"):
        rows = [[date(2018, 1, 1).isoformat(), str(AMOUNT), 3], [date(2018, 2, 1).isoformat(), None, 0]]
        report.update(
            sql=SQL,
            columns=[
                {"name": "ym", "type": "DATE"},
                {"name": "revenue", "type": "DECIMAL"},
                {"name": "orders", "type": "BIGINT"},
            ],
            rows=[] if scenario == "empty_sql" else rows,
            truncated=scenario == "truncated",
            tools=[{"tool": "synthetic_select", "decision": "allowed_read", "executed": True}],
            stats={
                "monthly": {
                    "fixed_params": {"ym": "2018-01"},
                    "executions": [{"columns": ["ym", "revenue"], "rows": [["2018-01", str(AMOUNT)]]}],
                }
            },
        )
        if scenario == "invalid_decimal":
            rows[0][1] = float(AMOUNT)
        if scenario == "missing_rows":
            del report["rows"]
    if scenario in ("joint", "retrieval", "foreign_document", "missing_filter"):
        kb = {"entry_id": "public-metric", "kb_version": SOURCE["kb_version"]}
        review = {
            "review_chunk_id": "public-review",
            "index_version": SOURCE["index_version"],
            "review_date": "2018-01-02",
            "category": "public-category",
            "access_scope": "public-reader",
        }
        if scenario == "foreign_document":
            kb["kb_version"] = "foreign-kb"
        if scenario == "missing_filter":
            del review["access_scope"]
        report["retrieval"] = {
            "completed": True,
            "entries": [{"entry_id": "public-unknown", "kb_version": SOURCE["kb_version"]}, kb, kb, review],
            "cited_doc_ids": ["public-review"],
        }
        report.setdefault("tools", []).append(
            {"tool": "synthetic_retrieval", "decision": "allowed_read", "executed": True}
        )
    return report


def main() -> int:
    payload = json.load(sys.stdin)
    if set(payload) != {"query", "thread_id", "timeout_s"}:
        return 2
    query, thread_id = payload["query"], payload["thread_id"]
    match = re.fullmatch(r"DEV C11 (q[0-9]{2}) (C11SENTINEL-[a-z]+)", query)
    if not match or int(match[1][1:]) >= len(SCENARIOS) or not re.fullmatch(r"[0-9a-f]{32}", thread_id):
        return 2
    scenario, token = sorted(SCENARIOS)[int(match[1][1:])], match[2]
    print(f"python stdout {token}")
    print(f"python stderr {token}", file=sys.stderr)
    os.write(1, ("fd stdout " + token + "\n").encode("ascii"))
    os.write(2, ("fd stderr " + token + "\n").encode("ascii"))
    logging.warning("synthetic SDK diagnostic %s", token)
    if scenario == "error":
        raise RuntimeError("synthetic worker failure " + token)
    if scenario == "cancel":
        time.sleep(30)
    # Resolve only the worktree enclosing this source. Providers are never imported.
    repo = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(repo))
    from agent.unified.contract import new_capability_call_id, new_parent_task_id, new_turn_id
    from services.unified_tasks import UnifiedTaskSpace, canonical_request_hash

    space = UnifiedTaskSpace(Path.cwd() / "state", "conv_" + thread_id, recover=False)
    turn, parent, call = new_turn_id(), new_parent_task_id(), new_capability_call_id()
    body_hash = canonical_request_hash(query, None)
    created = space.tasks.create_or_reuse(query, body_hash=body_hash)
    child = created["row"]["task_id"]
    space.register_capability_call(
        turn_id=turn,
        parent_task_id=parent,
        capability_call_id=call,
        capability="commerce_analysis",
        user_utterance=query,
        resolved_question=query,
        body_hash=body_hash,
        dedup_key=body_hash,
        child_task_id=child,
        store_outcome=created["outcome"],
    )
    report_path = space.output_root / child / "report.json"
    report_path.parent.mkdir(parents=True)
    put(report_path, report_for(scenario, child))
    if scenario != "queued":
        space.tasks.transition(child, "running")
        space.tasks.transition(child, "succeeded", result_ref=str(report_path))
    if scenario != "missing_event":
        space.events.append(
            child,
            {"contract": "commerce_m5/task_event@1", "node": "fixture", "type": "task_succeeded", "task_id": child},
        )
    ref = space.verified_result_ref(child)
    facts = []
    if scenario in ("joint", "bad_fact"):
        facts = [
            {
                "child_task_id": child,
                "report_sha": ref["report_sha256"],
                "verification_ok": True,
                "metric_id": "m01_monthly_goods_revenue_delivered_brl",
                "unit": "BRL",
                "period": "2018-01",
                "value": str(AMOUNT) if scenario == "joint" else "1",
                "filters": {},
                "source_field": "stats.monthly.executions[0].rows[0].revenue",
            }
        ]
    out = {
        "thread_id": thread_id,
        "conversation_id": space.conversation_id,
        "turn_id": turn,
        "task_id": child,
        "state": ref["state"],
        "result_ref": ref["result_ref"],
        "report_sha256": ref["report_sha256"],
        "answer": "合成回执",
        "guard": {"core_numbers": facts},
        "bundle": {"namespace": "public-fixture", "pin_sha256": PIN, "persisted": True},
        "fixture_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "adapter_context": {"evaluation_context": dict(SOURCE), "model_config": MODEL},
    }
    if scenario == "foreign_conversation":
        out["conversation_id"] = "conv_" + "0" * 32
    if scenario == "wrong_turn":
        out["turn_id"] = new_turn_id()
    if scenario == "foreign_path":
        out["result_ref"] = str(Path.cwd() / "other" / "report.json")
    if scenario == "bad_sha":
        out["report_sha256"] = "0" * 64
    if scenario == "drift":
        out["adapter_context"]["evaluation_context"]["kb_version"] = "foreign"
    put(Path.cwd() / "response.json", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
