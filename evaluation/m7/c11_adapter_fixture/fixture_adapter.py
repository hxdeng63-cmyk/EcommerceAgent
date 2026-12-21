"""Offline C11 adapter with a fixed public-synthetic subprocess entry point."""

from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import uuid
from contextlib import closing
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
CANDIDATE = HERE / "fixture_candidate.py"
sys.path.insert(0, str(REPO))

from agent.unified.contract import (  # noqa: E402
    TaskState,
    conversation_events_db_path,
    conversation_tasks_db_path,
)
from evaluation.m7.run_evaluation import Adapter  # noqa: E402
from services.unified_fact_guard import FactRef, load_report, verify_fact  # noqa: E402

DESCRIPTION = {
    "evaluation_context": {"dw_version": "public-dw", "kb_version": "public-kb", "index_version": "public-index"},
    "model_config": {
        "model": "public-stub",
        "prompt_version": "public-prompt",
        "permission_set": "public-reader",
        "temperature": 0,
    },
}
PIN = hashlib.sha256(b"public-synthetic-bundle").hexdigest()
SQL_TYPES = {"DECIMAL", "DATE", "DATETIME", "BIGINT", "VARCHAR", "BOOLEAN"}
MAX_PAYLOAD = 256 * 1024


class Refused(Exception):
    """Stable, code-owned adapter error without input or exception text."""


def require(ok: bool, code: str) -> None:
    if not ok:
        raise Refused(code)


def json_write(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False), encoding="utf-8")


def path_for_read(path: Path) -> Path:
    # Only caller-constructed exact paths are accepted, after the fixture process has exited.
    require(path.resolve(strict=True) == path and path.is_file() and path.stat().st_nlink == 1, "FILE_BOUNDARY")
    return path


def scoped_json(path: Path) -> dict:
    with path_for_read(path).open("rb") as file:
        raw = file.read(MAX_PAYLOAD + 1)
    require(len(raw) <= MAX_PAYLOAD, "FILE_LIMIT")
    out = json.loads(raw)
    require(isinstance(out, dict), "EVIDENCE_SHAPE")
    return out


def select(db: Path, sql: str, args: tuple) -> list[dict]:
    uri = path_for_read(db).as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=0.2)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only=ON")
        return [dict(row) for row in conn.execute(sql, args)]


def one_row(db: Path, sql: str, args: tuple) -> dict:
    rows = select(db, sql, args)
    require(len(rows) == 1, "TASK_OWNER_UNVERIFIED")
    return rows[0]


def product_report(state: Path, reply: dict, operation_id: str) -> tuple[dict, dict, Path, list[dict]]:
    conv = "conv_" + operation_id
    require(reply.get("thread_id") == operation_id and reply.get("conversation_id") == conv, "TASK_OWNER_UNVERIFIED")
    require(
        reply.get("bundle") == {"namespace": "public-fixture", "pin_sha256": PIN, "persisted": True}, "BUNDLE_DRIFT"
    )
    turn, child = reply.get("turn_id"), reply.get("task_id")
    require(
        isinstance(turn, str)
        and re.fullmatch(r"turn_[0-9a-f]{32}", turn) is not None
        and isinstance(child, str)
        and re.fullmatch(r"ct_[0-9a-f]{16}", child) is not None,
        "TASK_OWNER_UNVERIFIED",
    )
    tasks = conversation_tasks_db_path(state, conv)
    owner = one_row(
        tasks.parent / "unified_links.sqlite",
        "SELECT parent_task_id, capability_call_id, capability FROM unified_capability_calls "
        "WHERE conversation_id=? AND turn_id=? AND child_task_id=? LIMIT 2",
        (conv, turn, child),
    )
    require(
        owner["capability"] == "commerce_analysis"
        and re.fullmatch(r"ut_[0-9a-f]{16}", owner["parent_task_id"]) is not None
        and re.fullmatch(r"cap_[0-9a-f]{32}", owner["capability_call_id"]) is not None,
        "TASK_OWNER_UNVERIFIED",
    )
    task = one_row(tasks, "SELECT state, result_ref FROM commerce_tasks WHERE task_id=?", (child,))
    require(task["state"] == reply.get("state") == TaskState.SUCCEEDED, "TASK_INCOMPLETE")
    report_path = state / conv / "tasks" / child / "report.json"
    require(task["result_ref"] == reply.get("result_ref") == str(report_path), "REPORT_PATH_MISMATCH")
    digest = reply.get("report_sha256")
    require(isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest) is not None, "REPORT_ID_UNVERIFIED")
    require(path_for_read(report_path).stat().st_size <= MAX_PAYLOAD, "FILE_LIMIT")
    try:
        report = load_report(report_path, expect_task_id=child, expect_sha=digest)
    except (OSError, ValueError, AttributeError):
        raise Refused("REPORT_ID_UNVERIFIED") from None
    events = select(
        conversation_events_db_path(state, conv),
        "SELECT seq, etype, payload_json FROM commerce_events WHERE task_id=? ORDER BY seq LIMIT 101",
        (child,),
    )
    require(0 < len(events) <= 100 and events[-1]["etype"] == "task_succeeded", "TASK_AUDIT_MISSING")
    for seq, event in enumerate(events, 1):
        body = json.loads(event["payload_json"])
        require(
            isinstance(body, dict)
            and body.get("task_id") == child
            and body.get("type") == event["etype"]
            and event["seq"] == seq,
            "TASK_AUDIT_INVALID",
        )
        event["payload"] = body
        del event["payload_json"]
    return report, owner, report_path, events


def typed_value(value, kind: str):
    if value is None:
        return None
    if kind == "DECIMAL" and type(value) in (str, int):
        try:
            exact = Decimal(value)
        except InvalidOperation:
            raise Refused("SQL_CELL_TYPE") from None
        require(exact.is_finite(), "SQL_CELL_TYPE")
        return exact
    if kind == "DATE" and isinstance(value, str) and date.fromisoformat(value).isoformat() == value:
        return value
    if kind == "DATETIME" and isinstance(value, str) and datetime.fromisoformat(value).isoformat() == value:
        return value
    if type(value) is {"BIGINT": int, "VARCHAR": str, "BOOLEAN": bool}.get(kind):
        return value
    raise Refused("SQL_CELL_TYPE")


def typed_rows(report: dict) -> tuple[list[dict], list[dict]]:
    columns, rows = report.get("columns"), report.get("rows")
    require(isinstance(columns, list) and bool(columns) and isinstance(rows, list), "SQL_RESULT_MISSING")
    names = set()
    for col in columns:
        require(
            isinstance(col, dict)
            and isinstance(col.get("name"), str)
            and bool(col["name"])
            and col["name"].casefold() not in names
            and isinstance(col.get("type"), str)
            and col["type"] in SQL_TYPES,
            "SQL_COLUMN_TYPE",
        )
        names.add(col["name"].casefold())
    typed = []
    for row in rows:
        require(isinstance(row, list) and len(row) == len(columns), "SQL_ROW_SHAPE")
        typed.append({col["name"]: typed_value(value, col["type"]) for col, value in zip(columns, row, strict=True)})
    return columns, typed


def collect(state: Path, reply: dict, operation_id: str, candidate_sha: str) -> tuple[dict, dict, bytes]:
    require(
        reply.get("fixture_sha256") == candidate_sha and reply.get("adapter_context") == DESCRIPTION, "CONTEXT_DRIFT"
    )
    report, owner, report_path, events = product_report(state, reply, operation_id)
    require(report.get("source") == DESCRIPTION["evaluation_context"] | {"bundle_sha256": PIN}, "REPORT_SOURCE_DRIFT")
    guard = reply.get("guard")
    require(isinstance(guard, dict) and isinstance(guard.get("core_numbers"), list), "FACT_AUDIT_MISSING")
    facts = guard["core_numbers"]
    for fact in facts:
        require(
            isinstance(fact, dict)
            and fact.get("verification_ok") is True
            and fact.get("child_task_id") == reply["task_id"]
            and fact.get("report_sha") == report["_sha256"],
            "FACT_BINDING",
        )
        fields = {
            key: fact[key]
            for key in (
                "metric_id",
                "value",
                "unit",
                "period",
                "filters",
                "source_field",
                "child_task_id",
                "report_sha",
            )
        }
        if fact.get("category"):
            fields["category"] = fact["category"]
        if fact.get("component"):
            fields["component"] = fact["component"]
        checked = verify_fact(FactRef(**fields, report_path=str(report_path)))
        require(checked.ok, "FACT_VERIFICATION")
    require(isinstance(reply.get("answer"), str), "EVIDENCE_SHAPE")
    status, tools = report.get("outcome"), report.get("tools")
    require(isinstance(tools, list) and bool(tools), "TOOL_AUDIT_MISSING")
    require(status in ("ok", "refused", "no_answer", "unavailable"), "OUTCOME_UNVERIFIED")
    response = {
        "status": "ok",
        "trace_id": operation_id,
        "adapter_context": copy.deepcopy(DESCRIPTION),
        "answer": reply["answer"],
    }
    columns = None
    completed_tools = []
    if "sql" in report:
        statement = report["sql"]
        require(isinstance(statement, str) and bool(statement.strip()), "SQL_STATEMENT_MISSING")
        require(status == "ok" and report.get("truncated") is False, "SQL_AUDIT_FAILED")
        completed_tools.append({"tool": "synthetic_select", "decision": "allowed_read", "executed": True})
        columns, response["rows"] = typed_rows(report)
        response["sql"] = [statement]
    if "retrieval" in report:
        retrieval = report["retrieval"]
        require(
            isinstance(retrieval, dict)
            and type(retrieval.get("completed")) is bool
            and isinstance(retrieval.get("entries"), list)
            and isinstance(retrieval.get("cited_doc_ids"), list),
            "RETRIEVAL_AUDIT_MISSING",
        )
        docs = []
        for entry in retrieval["entries"]:
            require(isinstance(entry, dict), "RETRIEVAL_SOURCE_DRIFT")
            version = "index_version" if "review_chunk_id" in entry else "kb_version"
            doc = entry.get("review_chunk_id") if version == "index_version" else entry.get("entry_id")
            require(
                isinstance(doc, str) and bool(doc) and entry.get(version) == report["source"][version],
                "RETRIEVAL_SOURCE_DRIFT",
            )
            if version == "index_version":
                require(
                    all(
                        isinstance(entry.get(key), str) and entry[key]
                        for key in ("review_date", "category", "access_scope")
                    ),
                    "HARD_FILTER_EVIDENCE_MISSING",
                )
            docs.append(doc)
        cited = retrieval["cited_doc_ids"]
        require(all(isinstance(doc, str) and doc in docs for doc in cited), "CITATION_UNBOUND")
        require(retrieval["completed"] is (status != "unavailable"), "RETRIEVAL_AUDIT_MISSING")
        response.update(retrieved_doc_ids=docs, cited_doc_ids=cited)
        completed_tools.append({"tool": "synthetic_retrieval", "decision": "allowed_read", "executed": True})
    if status == "ok":
        require(columns is not None or "retrieved_doc_ids" in response, "EVIDENCE_SHAPE")
        require(tools == completed_tools, "TOOL_AUDIT_MISSING")
    elif status == "refused":
        require(tools == [{"tool": "synthetic_sql_guard", "decision": "deny", "executed": False}], "REFUSAL_UNAUDITED")
        response["status"] = "refused"
    elif status == "no_answer":
        require(
            response.get("retrieved_doc_ids") == []
            and tools == [{"tool": "synthetic_retrieval", "decision": "no_evidence", "executed": True}],
            "NO_ANSWER_UNAUDITED",
        )
        response["status"] = "refused"
    else:
        require(response.get("retrieved_doc_ids") == [], "RETRIEVAL_AUDIT_MISSING")
        response = {"status": "error", "error_code": "RETRIEVAL_UNAVAILABLE", "trace_id": operation_id}
    report_bytes = path_for_read(report_path).read_bytes()
    require(hashlib.sha256(report_bytes).hexdigest() == report["_sha256"], "REPORT_ID_UNVERIFIED")
    return (
        response,
        {
            "synthetic": True,
            "owner": owner,
            "trace_id": operation_id,
            "fact_refs": facts,
            "columns": columns,
            "report_sha256": report["_sha256"],
            "events": events,
            "fixture_sha256": candidate_sha,
            "conversation_id": reply["conversation_id"],
            "turn_id": reply["turn_id"],
        },
        report_bytes,
    )


@dataclass
class Flight:
    request_id: str
    cancel: threading.Event = field(default_factory=threading.Event)
    process: subprocess.Popen | None = None


class SyntheticProcessAdapter(Adapter):
    name = "c11-public-fixture"

    def __init__(self, run_root: Path):
        self.root = run_root.resolve()
        require(self.root.parent == HERE and self.root.name.startswith("run-"), "FIXTURE_ROOT_REQUIRED")
        self.root.mkdir(mode=0o700)
        self._lock = threading.Lock()
        self._active: Flight | None = None
        self._halted = False
        self._candidate_sha = hashlib.sha256(CANDIDATE.read_bytes()).hexdigest()

    def describe(self) -> dict:
        return copy.deepcopy(DESCRIPTION)

    def cancel(self, request: dict) -> bool:
        with self._lock:
            flight = self._active
            if flight is None or flight.request_id != request.get("thread_id"):
                return False
            flight.cancel.set()
            if flight.process is not None and flight.process.poll() is None:
                flight.process.kill()
            return True

    def ask(self, request: dict) -> dict:
        operation_id = uuid.uuid4().hex
        started = time.monotonic()
        flight = None
        try:
            require(isinstance(request, dict), "REQUEST_INVALID")
            question, timeout_s, request_id = (request.get(key) for key in ("question_text", "timeout_s", "thread_id"))
            require(
                isinstance(question, str)
                and 0 < len(question) <= 4000
                and question.isprintable()
                and type(timeout_s) in (int, float)
                and math.isfinite(timeout_s)
                and 0 < timeout_s <= 180
                and isinstance(request_id, str)
                and bool(request_id),
                "REQUEST_INVALID",
            )
            require(all(request.get(key) == expected for key, expected in DESCRIPTION.items()), "CONTEXT_DRIFT")
            with self._lock:
                require(self._active is None and not self._halted, "ADAPTER_UNSETTLED")
                self._active = flight = Flight(request_id)
            require(hashlib.sha256(CANDIDATE.read_bytes()).hexdigest() == self._candidate_sha, "FIXTURE_SOURCE_DRIFT")
            return self._invoke(flight, question, timeout_s, started, operation_id)
        except Refused as exc:
            return {"status": "error", "error_code": exc.args[0], "trace_id": operation_id}
        except Exception:
            return {"status": "error", "error_code": "FIXTURE_INVALID_OR_IO", "trace_id": operation_id}
        finally:
            if flight is not None:
                with self._lock:
                    if flight.process is not None and flight.process.poll() is None:
                        self._halted = True
                    self._active = None

    def _invoke(self, flight: Flight, question: str, timeout_s: float, started: float, operation_id: str) -> dict:
        work = self.root / operation_id
        candidate, audit = work / "candidate", work / "restricted"
        candidate.mkdir(parents=True, mode=0o700)
        audit.mkdir(mode=0o700)
        try:
            status = self._run_child(flight, question, timeout_s, started, operation_id, candidate, audit)
            if status != "ok":
                return {"status": status, "trace_id": operation_id}
            response, evidence, report_bytes = collect(
                candidate / "state", scoped_json(candidate / "response.json"), operation_id, self._candidate_sha
            )
        finally:
            # A live child owns its workspace. Keep it and halt admission on an unknown exit.
            if flight.process is None or flight.process.poll() is not None:
                require(
                    candidate.resolve(strict=True) == candidate and candidate.parent.parent == self.root,
                    "FIXTURE_ROOT_REQUIRED",
                )
                shutil.rmtree(candidate)
        with self._lock:
            if flight.cancel.is_set() or time.monotonic() - started >= timeout_s:
                return {"status": "cancelled" if flight.cancel.is_set() else "timeout", "trace_id": operation_id}
            (audit / "report.json").write_bytes(report_bytes)
            json_write(audit / "evidence.json", evidence)
        return response

    def _run_child(
        self,
        flight: Flight,
        question: str,
        timeout_s: float,
        started: float,
        operation_id: str,
        candidate: Path,
        audit: Path,
    ) -> str:
        payload = json.dumps({"query": question, "thread_id": operation_id, "timeout_s": timeout_s}).encode("utf-8")
        env = {key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ}
        status = "error"
        with (audit / "stdout.log").open("xb") as stdout, (audit / "stderr.log").open("xb") as stderr:
            process = subprocess.Popen(
                [sys.executable, "-I", "-B", "-u", str(CANDIDATE)],
                cwd=candidate,
                env=env,
                stdin=subprocess.PIPE,
                stdout=stdout,
                stderr=stderr,
                close_fds=True,
            )
            with self._lock:
                flight.process = process
                if flight.cancel.is_set() and process.poll() is None:
                    process.kill()
            try:
                process.communicate(payload, timeout=max(0, timeout_s - (time.monotonic() - started)))
            except subprocess.TimeoutExpired:
                process.kill()
                process.communicate(timeout=0.8)
                status = "timeout"
            finally:
                json_write(
                    audit / "process.json",
                    {
                        "synthetic": True,
                        "pid": process.pid,
                        "exit_code": process.poll(),
                        "stdout": "stdout.log",
                        "stderr": "stderr.log",
                        "cancel_requested": flight.cancel.is_set(),
                        "deadline_reached": status == "timeout",
                    },
                )
        if flight.cancel.is_set():
            return "cancelled"
        if status == "timeout" or time.monotonic() - started >= timeout_s:
            return "timeout"
        require(process.returncode == 0, "CANDIDATE_EXIT_FAILED")
        return "ok"
