"""Layer 3B: Real V1 Delegation Backend abstraction (`V1DelegateBackend`).

Implementations:
1. `HttpLoopbackV1Delegate` (Stage C1 shadow mode):
   - Delegates strictly to loopback `http://127.0.0.1:8774` using `httpx.Client(trust_env=False)`.
   - Sync path: POST /api/unified/ask
   - Async path: POST /api/unified/ask/async + progressive-backoff polling GET /api/unified/ui/submission/{ref}
     (0.1s -> 0.5s -> 1.0s, aligned to request timeout_s default 120s / max 180s — NO 10s hardcoded timeout,
     NO `asyncio.run` inside worker threads!).
2. `InProcessV1Delegate` (Stage C2 future cutover):
   - Reuses same-process `UnifiedRuntime` + `unified_ui_router` directly.
   - Sync path executes `analyze_intent(..., enable_l3_llm=True)` + `unsupported_dimension` short-circuit
     before `rt.ask(...)` so sync and async delegation behave identically!
3. `OfflineV1Delegate` (offline unit tests only):
   - Delegates cleanly to `OfflineV1BaselineRuntime` without `asyncio.run` bugs or global env mutation.

Also includes `sanitize_public_query(query, principal)` for Decision D4a when explicit
external research is ever enabled (strips internal figures and unauthorized categories).
"""

from __future__ import annotations

import re
import tempfile
import threading
import time
from dataclasses import dataclass, field
from functools import wraps
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlparse

import httpx

from services.answer_v2.auth import Principal
from services.answer_v2.execution import call_if_active
from services.answer_v2.models import EvidenceItem
from services.answer_v2.permissions import KNOWN_OLIST_CATEGORIES
from services.answer_v2.providers.request_transport import RequestTransport

_ALLOWED_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost"})
_INTERNAL_NUMBER_RE = re.compile(r"\b\d[\d,.]*\s*(?:元|BRL|雷亚尔|万元|亿元|件|单|%)\b", re.I)


def _utc_iso_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def sanitize_public_query(query: str, principal: Principal) -> str:
    """Sanitize a query before any outbound external/web research (Decision D4a).

    Strips internal currency/order numbers and any unauthorized category names so
    private enterprise data is NEVER leaked outbound.
    """
    text = str(query or "").strip()
    text = _INTERNAL_NUMBER_RE.sub(" ", text)
    if principal.role == "ops":
        unauth = KNOWN_OLIST_CATEGORIES - principal.allowed_categories
        for cat in unauth:
            text = re.sub(rf"(?<![A-Za-z0-9_]){re.escape(cat)}(?![A-Za-z0-9_])", " ", text, flags=re.I)
    elif principal.role == "manager":
        for cat in KNOWN_OLIST_CATEGORIES:
            text = re.sub(rf"(?<![A-Za-z0-9_]){re.escape(cat)}(?![A-Za-z0-9_])", " ", text, flags=re.I)
    return re.sub(r"\s+", " ", text).strip()


@dataclass(frozen=True)
class V1DelegateResult:
    ok: bool
    mapped_unified_endpoint: str
    v1_ref: str
    v1_route: str
    v1_answer: str
    v1_state: str = ""
    guard_status: str = ""
    v1_conversation_id: str | None = None
    v1_thread_id: str | None = None
    verified_refs: list[dict[str, Any]] = field(default_factory=list)
    boundary_guidance: dict[str, Any] | None = None
    error_code: str | None = None
    simulated: bool = False
    processing_completed: bool = True
    business_ok: bool = True
    answer_truncated: bool = False
    core_numbers: list[dict[str, Any]] = field(default_factory=list)
    sources: list[dict[str, Any]] = field(default_factory=list)

    def valid_receipt(self) -> bool:
        if (
            self.v1_ref == "inproc_boundary"
            and self.v1_state == "unsupported_boundary"
            and self.guard_status == "refused_boundary"
            and self.v1_route == "unsupported_dimension"
            and not self.verified_refs
            and not self.core_numbers
            and not self.sources
        ):
            return True
        if self.mapped_unified_endpoint == "/api/unified/ask":
            return bool(_TURN.fullmatch(self.v1_ref))
        return self.mapped_unified_endpoint == "/api/unified/ask/async" and bool(_SUBMISSION.fullmatch(self.v1_ref))

    def to_evidence_items(self) -> list[EvidenceItem]:
        now = _utc_iso_now()
        items: list[EvidenceItem] = []
        if self.simulated:
            items.append(
                EvidenceItem(
                    id=f"V1-DELEGATE-{self.v1_ref[:16]}",
                    source=f"v1_offline_delegation:{self.mapped_unified_endpoint}",
                    detail=f"离线模拟委托回执（route={self.v1_route}）：{self.v1_answer[:220]}",
                )
            )
            return items

        if not self.business_ok or not self.valid_receipt() or self.v1_ref == "inproc_boundary":
            return items

        prefix = f"V1-REF-{self.v1_ref}"
        items.append(
            EvidenceItem(
                id=prefix,
                source=f"v1_unified:{self.mapped_unified_endpoint}",
                detail=(
                    f"真实 V1 委托回执 (route={self.v1_route or 'v1'}, state={self.v1_state or '-'}, "
                    f"guard={self.guard_status or '-'}, truncated={self.answer_truncated}): "
                    f"{self.v1_answer[:220]}"
                ),
                retrieved_at=now,
            )
        )
        for idx, ref in enumerate(self.verified_refs[:5]):
            if not isinstance(ref, dict):
                continue
            rid = str(ref.get("entry_id") or ref.get("task_id") or ref.get("ref_id") or f"ref{idx}")
            sha = str(ref.get("report_sha256") or ref.get("content_sha256") or "")[:12]
            items.append(
                EvidenceItem(
                    id=f"V1-REF-{rid[:24]}",
                    source=f"v1_unified:{self.mapped_unified_endpoint}:verified_ref",
                    detail=f"V1 证据引用 id={rid} sha={sha or '-'}",
                    retrieved_at=now,
                )
            )
        return items


class V1DelegateBackend(Protocol):
    is_simulated: bool

    def delegate_sync(
        self,
        *,
        principal: Principal,
        scoped_thread_id: str,
        query: str,
        timeout_s: float = 120.0,
        capability: str = "auto",
    ) -> V1DelegateResult: ...

    def delegate_async(
        self,
        *,
        principal: Principal,
        scoped_thread_id: str,
        query: str,
        timeout_s: float = 120.0,
        capability: str = "auto",
    ) -> V1DelegateResult: ...


_SUBMISSION = re.compile(r"sub_[0-9a-f]{24}")
_CONVERSATION = re.compile(r"conv_[0-9a-f]{32}")
_TURN = re.compile(r"turn_[0-9a-f]{32}")


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _routed_route(routed: Any, fallback: str) -> str:
    """Normalize V1 ``routed`` which may be a list, dict, or string."""
    if isinstance(routed, str) and routed.strip():
        return routed.strip()
    if isinstance(routed, dict):
        return str(routed.get("primary_route") or routed.get("route") or routed.get("capability") or fallback)
    if isinstance(routed, list):
        names: list[str] = []
        for item in routed:
            if isinstance(item, str) and item.strip():
                name = item.strip()
            elif isinstance(item, dict):
                name = str(item.get("primary_route") or item.get("route") or item.get("subagent_type") or "").strip()
            else:
                name = ""
            if name and name not in names:
                names.append(name)
        return ",".join(names) or fallback
    return fallback


def _valid_task_binding(data: dict[str, Any], poll: bool) -> bool:
    """Validate the native commerce child receipt. Never open or expose its path."""
    task = data.get("task_id")
    live = data.get("task_live")
    if not task or (not poll and live is not None):
        return False
    if not re.fullmatch(r"ct_[0-9a-f]{16}", str(task)):
        return False
    meta = _as_dict(live) if poll else data
    if poll:
        if (
            meta.get("task_id") != task
            or meta.get("child_task_id") != task
            or meta.get("state") != data.get("turn_state")
            or (meta.get("error_message_masked") not in (None, f"state={data.get('turn_state')}"))
            or meta.get("cancel_requested")
            or any(meta.get(k) for k in ("error", "error_code", "error_detail", "cutoff"))
        ):
            return False
    elif not _TURN.fullmatch(str(data.get("owner_turn_id", ""))):
        return False
    expected = [data["conversation_id"], "tasks", task, "report.json"]
    ok = bool(
        re.fullmatch(r"[a-f0-9]{64}", str(meta.get("report_sha256", "")))
        and str(meta.get("result_ref", "")).replace("\\", "/").split("/")[-4:] == expected
    )

    return ok


def _v1_failure(data: dict[str, Any], state: str, guard: str, answer: str) -> str | None:
    """Only return local codes. A terminal transport status never overrides a failed turn."""
    verification = _as_dict(data.get("guard")).get("verify")
    if guard == "verification_failed" or (verification is not None and _as_dict(verification).get("ok") is not True):
        return "V1_VERIFICATION_FAILED"
    if (
        data.get("status") not in (None, "resolved")
        or data.get("ok", True) is not True
        or any(
            data.get(k)
            for k in ("error", "error_code", "error_detail", "cutoff", "cancel_requested", "error_message_masked")
        )
        or _as_dict(verification).get("problems")
        or ("verify" in _as_dict(data.get("guard")) and verification is None)
        or state in ("failed", "cancelled", "interrupted", "error")
        or guard == "failed"
    ):
        return "V1_FAILED"
    if state not in ("succeeded", "awaiting_clarification", "unsupported_boundary"):
        return "V1_BUSINESS_STATE_UNVERIFIED"
    if state == "succeeded" and guard not in ("published", "partial_failure"):
        return "V1_BUSINESS_STATE_UNVERIFIED"
    if state == "unsupported_boundary" and guard != "refused_boundary":
        return "V1_BUSINESS_STATE_UNVERIFIED"
    if state == "awaiting_clarification" and guard not in ("", "published", "awaiting_clarification"):
        return "V1_BUSINESS_STATE_UNVERIFIED"
    if (
        any(data[k] != state for k in ("turn_state", "state") if k in data)
        or data.get("guard_status", guard) != guard
        or ("guard" in data and not isinstance(data["guard"], dict))
    ):
        return "V1_BUSINESS_STATE_UNVERIFIED"
    if not answer.strip():
        return "V1_EMPTY_ANSWER"
    return None


def _v1_result_from_payload(
    data: dict[str, Any],
    *,
    endpoint: str,
    ref: str,
    request: dict[str, Any],
    conversation_id: str | None = None,
    answer_limit: int,
) -> V1DelegateResult:
    if not isinstance(data, dict):
        return V1DelegateResult(
            ok=False,
            mapped_unified_endpoint=endpoint,
            v1_ref=ref,
            v1_route="error",
            v1_answer="真实 V1 委托返回了非对象 JSON，已拒绝。",
            error_code="V1_INVALID_PAYLOAD",
            processing_completed=False,
            business_ok=False,
        )
    guard = _as_dict(data.get("guard"))
    routed = data.get("routed")
    value = data.get("answer_summary" if endpoint == "/api/unified/ask/async" else "answer")
    answer = value if isinstance(value, str) else ""
    state = str(data.get("turn_state") or data.get("state") or "")
    guard_status = str(guard.get("status") or data.get("guard_status") or "")
    failure = _v1_failure(data, state, guard_status, answer)
    poll = endpoint == "/api/unified/ask/async"
    ctx = _as_dict(data.get("context"))
    # Conversation mode has no routed list. Bind the answer to the scoped
    # request and the producer's actual action, never a generic fallback.
    action = data.get("capability_effective") if poll else (data.get("action") or data.get("capability_effective"))
    route = _routed_route(routed, "") if routed is not None else action
    boundary = state == "unsupported_boundary" and guard_status == "refused_boundary"
    if not failure and (
        data.get("thread_id") != request["thread_id"]
        or not _CONVERSATION.fullmatch(str(data.get("conversation_id", "")))
        or (not boundary and not _TURN.fullmatch(str(data.get("turn_id", ""))))
        or (
            poll
            and (
                data.get("conversation_id") != conversation_id
                or data.get("submission_ref") != ref
                or data.get("status") != "resolved"
                or any(data.get(key) != request[key] for key in ("query", "mode", "capability"))
            )
        )
        or ("context" in data and not isinstance(data["context"], dict))
        or ("context" in data and ctx.get("raw_question") != request["query"])
        or (
            route == "commerce"
            and not poll
            and (ctx.get("action") != route or ctx.get("resolved_question") != request["query"])
        )
        or (isinstance(routed, list) and len(routed) != 1)
        or (route == "commerce" and state == "succeeded" and not _valid_task_binding(data, poll))
        or not isinstance(route, str)
        or not route
        or (
            not boundary
            and any(
                value is not None and value != route
                for value in (data.get("action"), data.get("capability_effective"), ctx.get("action"))
            )
        )
        or (
            route == "commerce"
            and not poll
            and state == "succeeded"
            and _as_dict(guard.get("verify")).get("ok") is not True
        )
    ):
        failure = "V1_INVALID_PAYLOAD"
    # The UI submission view exposes background and core_numbers at the top
    # level. The synchronous router exposes evidence and guard.core_numbers.
    number_fields = (guard.get("core_numbers"), data.get("core_numbers"))
    source_fields = tuple(
        container.get(key) for container in (data, guard, ctx) for key in ("sources", "background", "evidence")
    )
    reference_fields = (
        data.get("verified_result_refs"),
        ctx.get("verified_result_refs"),
        guard.get("verified_result_refs"),
    )
    fields = (*reference_fields, *number_fields, *source_fields)
    if any(v is not None and (not isinstance(v, list) or any(not isinstance(x, dict) for x in v)) for v in fields):
        failure = "V1_INVALID_PAYLOAD"
    if not failure and "numbers_rows" in guard and guard["numbers_rows"] != len(guard.get("core_numbers") or []):
        failure = "V1_INVALID_PAYLOAD"
    if route == "commerce" and (
        ctx.get("inherited_filters")
        or ctx.get("explicit_filters")
        or ctx.get("resolved_question", request["query"]) != request["query"]
    ):
        failure = "V1_INVALID_PAYLOAD"
    if failure:
        return V1DelegateResult(
            ok=False,
            mapped_unified_endpoint=endpoint,
            v1_ref="",
            v1_route="error",
            v1_answer="",
            error_code=failure,
            processing_completed=False,
            business_ok=False,
        )
    return V1DelegateResult(
        ok=True,
        mapped_unified_endpoint=endpoint,
        v1_ref=ref,
        v1_route=route,
        v1_answer=answer,
        v1_state=state,
        guard_status=guard_status,
        v1_conversation_id=data.get("conversation_id"),
        v1_thread_id=data.get("thread_id"),
        verified_refs=[x for field in reference_fields for x in (field or [])],
        boundary_guidance=routed.get("boundary_guidance") if isinstance(routed, dict) else None,
        answer_truncated=bool(data.get("answer_truncated")) or len(answer) >= answer_limit,
        core_numbers=[x for field in number_fields for x in (field or [])],
        sources=[x for field in source_fields for x in (field or [])],
    )


def _invalid(endpoint: str) -> V1DelegateResult:
    return V1DelegateResult(
        False,
        endpoint,
        "",
        "error",
        "",
        error_code="V1_INVALID_PAYLOAD",
        processing_completed=False,
        business_ok=False,
    )


def _serialized(method):
    """Keep a dedup reply from overtaking its creator, without blocking other threads."""

    @wraps(method)
    def call(self, *, principal, scoped_thread_id, **kwargs):
        scope = (principal.subject_id, principal.role, principal.auth_mode, principal.allowed_categories)
        endpoint = "/api/unified/ask" + ("/async" if method.__name__ == "delegate_async" else "")
        with self._binding_lock:
            original, lock = self._threads.setdefault(scoped_thread_id, (scope, threading.Lock()))
        if original != scope:
            return _invalid(endpoint)
        with lock:
            return method(self, principal=principal, scoped_thread_id=scoped_thread_id, **kwargs)

    return call


@dataclass(frozen=True)
class _Binding:
    thread: str
    capability: str
    query: str
    conversation: str
    task: str
    owner: str
    path: str
    digest: str


def _prove_turn(data, result, request, history, poll) -> _Binding | None:
    """UI views echo the submitted query. Only persisted turns describe execution."""
    conv, task, turn = data["conversation_id"], data["task_id"], data["turn_id"]
    meta = data["task_live"] if poll else data
    idx = data.get("turn_index") if poll else data["context"].get("turn_index")
    if (
        type(idx) is not int
        or idx < 1
        or history.get("conversation_id") != conv
        or any(history.get(k) for k in ("error", "error_code", "error_detail"))
        or history.get("ok", True) is not True
    ):
        return None
    turns = history["turns"]
    matches = [row for row in turns if row.get("turn_index") == idx]
    if len(matches) != 1:
        return None
    row = matches[0]
    if (
        row.get("task_id") != task
        or row.get("state") != "succeeded"
        or row.get("capability") != "commerce"
        or row.get("raw_question") != request["query"]
        or row.get("resolved_question") != request["query"]
        or row.get("explicit")
        or row.get("inherited")
        or row.get("clarify_pending")
        or row.get("pending_clarification")
        or row.get("refusal")
        or row.get("guard_status", result.guard_status) != result.guard_status
        or row.get("error")
        or row.get("error_code")
        or row.get("turn_id") != (turn if poll else None)
        or row.get("submission_ref") != (result.v1_ref if poll else None)
        or (poll and row.get("answer_summary") != result.v1_answer)
    ):
        return None
    refs = row.get("verified_result_refs")
    if not isinstance(refs, list) or len(refs) != 1:
        return None
    ref = refs[0]
    owner = ref.get("owner_turn_id")
    if not isinstance(owner, str) or not _TURN.fullmatch(owner):
        return None
    expected = {
        "child_task_id": task,
        "state": "succeeded",
        "result_ref": meta["result_ref"],
        "report_sha256": meta["report_sha256"],
        "owner_turn_id": owner,
    }
    created = owner == turn
    outcome = "created" if created else "dedup_existing"
    if (
        ref != expected
        or any(k in data and data[k] != v for k, v in expected.items())
        or any(k in meta and meta[k] != v for k, v in expected.items())
        or data.get("outcome", outcome if poll else None) != outcome
        or any(r != expected for r in result.verified_refs)
        or (created and any(r.get("task_id") == task and r["turn_index"] < idx for r in turns))
    ):
        return None
    for number in result.core_numbers:
        if (
            number.get("child_task_id") != task
            or number.get("report_sha") != meta["report_sha256"]
            or number.get("verification_ok", True) is not True
            or ("verification" in number and _as_dict(number["verification"]).get("ok") is not True)
            or (not poll and number.get("verification_ok") is not True)
            or (poll and _as_dict(number.get("verification")).get("ok") is not True)
        ):
            return None
    return _Binding(
        request["thread_id"],
        request["capability"],
        request["query"],
        conv,
        task,
        owner,
        meta["result_ref"],
        meta["report_sha256"],
    )


class _NativeDelegate:
    """Authenticate session scope before dispatch, then atomically admit a proven turn."""

    def __init__(self):
        self._binding_lock = threading.Lock()
        self._threads: dict[str, tuple[tuple, threading.Lock]] = {}
        self._bindings: dict[str, _Binding] = {}
        self._questions: dict[tuple[str, str, str], str] = {}
        self._turns: set[str] = set()
        self._indices: set[tuple[str, int]] = set()
        self._conversations: dict[str, str] = {}

    def _history(self, client, conversation):
        raise NotImplementedError

    def _report(self, client, binding: _Binding) -> bytes:
        raise NotImplementedError

    def _verified_delivery(self, client, binding, result, poll):
        """Rebuild the native delivery from facts verified against the bound artifact.

        History authenticates execution, but sync history does not attest the answer.
        Neither a submitted report_path nor a receipt's verification flag is authority.
        """
        from services.unified_fact_guard import FactRef, verify_fact
        from services.unified_response import delivery_summary

        rows = result.core_numbers
        if not rows:
            return False
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.json"
            path.write_bytes(call_if_active(self._report, client, binding))
            for row in rows:
                ref = FactRef(
                    metric_id=row["metric_id"],
                    value=row["value"],
                    unit=row["unit"],
                    period=row["period"],
                    filters=row["filters"],
                    category=row.get("category") or "",
                    component=row.get("component") or "",
                    source_field=row["source_field"],
                    child_task_id=binding.task,
                    report_sha=binding.digest,
                    report_path=str(path),
                )
                if not verify_fact(ref).ok:
                    return False
        expected = delivery_summary(rows, status=result.guard_status, unavailable=[])
        return result.v1_answer == (expected[:400] if poll else expected)

    def _validated(self, client, data, payload, *, submission=None):
        poll = submission is not None
        endpoint = "/api/unified/ask" + ("/async" if poll else "")
        result = _v1_result_from_payload(
            data,
            endpoint=endpoint,
            request=payload,
            answer_limit=400 if poll else 2000,
            ref=submission["submission_ref"] if poll else str(_as_dict(data).get("turn_id") or ""),
            conversation_id=submission["conversation_id"] if poll else None,
        )
        if not result.ok:
            return result
        if result.v1_route != "commerce" or result.v1_state != "succeeded":
            if any(data.get(k) for k in ("task_id", "task_live", "owner_turn_id", "report_sha256", "result_ref")):
                return _invalid(endpoint)
            return result
        try:
            history = call_if_active(self._history, client, result.v1_conversation_id)
            binding = _prove_turn(data, result, payload, history, poll)
            if not binding or not self._verified_delivery(client, binding, result, poll):
                return _invalid(endpoint)
        except (httpx.HTTPError, OSError, ValueError, TypeError, AttributeError, KeyError):
            return _invalid(endpoint)

        # The thread has an immutable authenticated scope. Neither a previous
        # owner from another process nor a replay of an old turn can enroll it.
        key = (binding.thread, binding.capability, binding.query)
        turn = data["turn_id"]
        with self._binding_lock:
            prior = self._bindings.get(binding.task)
            position = (binding.conversation, data["turn_index"] if poll else data["context"]["turn_index"])
            if (
                turn in self._turns
                or position in self._indices
                or self._conversations.get(binding.thread, binding.conversation) != binding.conversation
            ):
                return _invalid(endpoint)
            if binding.owner == turn:
                if prior or key in self._questions:
                    return _invalid(endpoint)
                self._bindings[binding.task] = binding
                self._questions[key] = binding.task
            elif prior != binding or self._questions.get(key) != binding.task:
                return _invalid(endpoint)
            self._turns.add(turn)
            self._indices.add(position)
            self._conversations[binding.thread] = binding.conversation
        return result


class HttpLoopbackV1Delegate(_NativeDelegate):
    """Stage C1 shadow-mode V1 delegate talking strictly to loopback 127.0.0.1:8774."""

    is_simulated = False

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8774",
        *,
        default_timeout_s: float = 120.0,
        qualitative_capability: bool = True,
    ) -> None:
        parsed = urlparse(base_url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme not in ("http", "https") or host not in _ALLOWED_LOOPBACK_HOSTS:
            raise ValueError(f"HttpLoopbackV1Delegate only allows loopback base_url; got {base_url!r}")
        self.base_url = base_url.rstrip("/")
        self.default_timeout_s = max(5.0, min(180.0, float(default_timeout_s)))
        self.qualitative_capability = bool(qualitative_capability)
        super().__init__()

    def _report(self, client, binding):
        response = call_if_active(
            client.get,
            f"{self.base_url}/api/unified/conversations/{binding.conversation}"
            f"/tasks/{binding.task}/artifacts/report.json",
        )
        response.raise_for_status()
        return response.content

    def _history(self, client, conversation):
        response = call_if_active(client.get, f"{self.base_url}/api/unified/conversations/{conversation}/history")
        return response.json() if response.status_code == 200 else {}

    @_serialized
    def delegate_sync(
        self,
        *,
        principal: Principal,
        scoped_thread_id: str,
        query: str,
        timeout_s: float | None = None,
        capability: str = "auto",
    ) -> V1DelegateResult:
        eff_timeout = max(5.0, min(180.0, float(timeout_s or self.default_timeout_s)))
        url = f"{self.base_url}/api/unified/ask"
        payload = {
            "query": query,
            "thread_id": scoped_thread_id,
            "capability": capability,
            "mode": "conversation",
            "timeout_s": int(eff_timeout),
        }
        try:
            with httpx.Client(
                transport=RequestTransport(), trust_env=False, timeout=httpx.Timeout(eff_timeout + 10.0, connect=5.0)
            ) as client:
                resp = call_if_active(client.post, url, json=payload)
                if resp.status_code == 200:
                    return self._validated(client, resp.json(), payload)
            return V1DelegateResult(
                ok=False,
                mapped_unified_endpoint="/api/unified/ask",
                v1_ref="http_error",
                v1_route="error",
                v1_answer=f"真实 V1 同步委托返回 HTTP {resp.status_code}。",
                error_code=f"V1_HTTP_{resp.status_code}",
            )
        except Exception:  # noqa: BLE001
            return V1DelegateResult(
                ok=False,
                mapped_unified_endpoint="/api/unified/ask",
                v1_ref="transport_error",
                v1_route="error",
                v1_answer="真实 V1 同步委托调用异常。",
                error_code="V1_TRANSPORT_ERROR",
            )

    @_serialized
    def delegate_async(
        self,
        *,
        principal: Principal,
        scoped_thread_id: str,
        query: str,
        timeout_s: float | None = None,
        capability: str = "auto",
    ) -> V1DelegateResult:
        eff_timeout = max(5.0, min(180.0, float(timeout_s or self.default_timeout_s)))
        submit_url = f"{self.base_url}/api/unified/ask/async"
        payload = {
            "query": query,
            "thread_id": scoped_thread_id,
            "capability": capability,
            "mode": "conversation",
            "timeout_s": int(eff_timeout),
        }
        try:
            with httpx.Client(
                transport=RequestTransport(), trust_env=False, timeout=httpx.Timeout(30.0, connect=5.0)
            ) as client:
                sub_resp = call_if_active(client.post, submit_url, json=payload)
                if sub_resp.status_code != 200:
                    return V1DelegateResult(
                        ok=False,
                        mapped_unified_endpoint="/api/unified/ask/async",
                        v1_ref="http_error",
                        v1_route="error",
                        v1_answer=f"真实 V1 异步委托提交失败（HTTP {sub_resp.status_code}）。",
                        error_code=f"V1_ASYNC_HTTP_{sub_resp.status_code}",
                    )
                accepted = sub_resp.json()
                sub_ref = str(_as_dict(accepted).get("submission_ref") or "")
                if (
                    not _SUBMISSION.fullmatch(sub_ref)
                    or accepted.get("ok", True) is not True
                    or accepted.get("status") != "accepted"
                    or accepted.get("thread_id") != scoped_thread_id
                    or not _CONVERSATION.fullmatch(str(accepted.get("conversation_id", "")))
                    or any(accepted.get(k) for k in ("error", "error_code", "error_detail"))
                ):
                    return V1DelegateResult(
                        ok=False,
                        mapped_unified_endpoint="/api/unified/ask/async",
                        v1_ref="missing_ref",
                        v1_route="error",
                        v1_answer="真实 V1 异步委托未返回 submission_ref。",
                        error_code="V1_ASYNC_NO_REF",
                    )

                # Progressive backoff polling (0.1s -> 0.5s -> 1.0s), aligned to eff_timeout
                deadline = time.monotonic() + eff_timeout
                sleep_s = 0.1
                last_view: dict[str, Any] = {}
                while time.monotonic() < deadline:
                    poll_resp = call_if_active(client.get, f"{self.base_url}/api/unified/ui/submission/{sub_ref}")
                    if poll_resp.status_code != 200:
                        return V1DelegateResult(
                            ok=False,
                            mapped_unified_endpoint="/api/unified/ask/async",
                            v1_ref="",
                            v1_route="error",
                            v1_answer="",
                            error_code="V1_FAILED",
                            processing_completed=False,
                            business_ok=False,
                        )
                    last_view = poll_resp.json()
                    if not isinstance(last_view, dict) or last_view.get("status") not in (
                        "accepted",
                        "queued",
                        "running",
                        "pending",
                    ):
                        break
                    if (
                        any(last_view.get(k) != accepted[k] for k in ("submission_ref", "thread_id", "conversation_id"))
                        or last_view.get("ok", True) is not True
                        or any(last_view.get(k) for k in ("error", "error_code", "error_detail"))
                    ):
                        break
                    time.sleep(sleep_s)
                    if sleep_s < 0.5:
                        sleep_s = 0.5
                    elif sleep_s < 1.0:
                        sleep_s = 1.0
                else:
                    return V1DelegateResult(
                        ok=False,
                        mapped_unified_endpoint="/api/unified/ask/async",
                        v1_ref=sub_ref,
                        v1_route="timeout",
                        v1_answer=f"真实 V1 异步委托在 {int(eff_timeout)}s 内未完成（TIMEOUT）。",
                        error_code="TIMEOUT",
                    )
                return self._validated(client, last_view, payload, submission=accepted)
        except Exception:  # noqa: BLE001
            return V1DelegateResult(
                ok=False,
                mapped_unified_endpoint="/api/unified/ask/async",
                v1_ref="transport_error",
                v1_route="error",
                v1_answer="真实 V1 异步委托调用异常。",
                error_code="V1_ASYNC_TRANSPORT_ERROR",
            )


class InProcessV1Delegate(_NativeDelegate):
    """Stage C2 in-process V1 delegate reusing same-process `UnifiedRuntime`.

    Aligns sync and async entry points by running `analyze_intent(..., enable_l3_llm=True)`
    before `runtime.ask(...)` so sync delegation has the exact same boundary guard as
    `api/unified_ui_router._run_submission`.
    """

    is_simulated = False

    def __init__(
        self,
        runtime: Any,
        *,
        enable_l3_llm: bool = True,
        qualitative_capability: bool = False,
    ) -> None:
        super().__init__()
        self.runtime = runtime
        self.enable_l3_llm = bool(enable_l3_llm)
        self.qualitative_capability = bool(qualitative_capability)
        self._closing = threading.Event()
        self._inflight_lock = threading.Lock()
        self._inflight_threads: set[str] = set()

    def cancel_inflight(self, scoped_thread_id: str | None = None) -> list[dict[str, Any]]:
        """Best-effort cancellation of active V1 child tasks for tracked in-process threads."""
        with self._inflight_lock:
            targets = [scoped_thread_id] if scoped_thread_id is not None else list(self._inflight_threads)
        cancelled: list[dict[str, Any]] = []
        thread_status_fn = getattr(self.runtime, "thread_status", None)
        cancel_task_fn = getattr(self.runtime, "cancel_task", None)
        if not callable(thread_status_fn) or not callable(cancel_task_fn):
            return cancelled
        for tid in targets:
            if not tid:
                continue
            try:
                status = thread_status_fn(tid)
            except Exception:  # noqa: BLE001
                continue
            for task in status.get("tasks") or []:
                task_id = task.get("task_id")
                state = task.get("state")
                if task_id and state in ("queued", "running", "awaiting_clarification"):
                    try:
                        cancelled.append(cancel_task_fn(task_id))
                    except Exception:  # noqa: BLE001
                        continue
        return cancelled

    def begin_shutdown(self) -> list[dict[str, Any]]:
        """Stop accepting new in-process delegations and cancel active V1 tasks."""
        self._closing.set()
        return self.cancel_inflight()

    def _report(self, client, binding):
        root = self.runtime.root.resolve(strict=True)
        path = root / binding.conversation / "tasks" / binding.task / "report.json"
        if path.resolve(strict=True) != path:
            raise ValueError("Unexpected report location")
        return path.read_bytes()

    def _history(self, client, conversation):
        # No UI registry exists for a direct runtime.ask. Read the persisted
        # session turn and its verified child reference, just as the UI does.
        rows = []
        for ctx in self.runtime._session(conversation).history():
            refs = ctx.verified_result_refs
            ref = refs[0] if len(refs) == 1 else {}
            rows.append(
                dict(
                    turn_index=ctx.turn_index,
                    raw_question=ctx.raw_question,
                    resolved_question=ctx.resolved_question,
                    capability=ctx.action,
                    explicit=ctx.explicit_filters,
                    inherited=ctx.inherited_filters,
                    clarify_pending=ctx.clarify_pending,
                    pending_clarification=ctx.pending_clarification,
                    task_id=ref.get("child_task_id"),
                    state=ref.get("state"),
                    verified_result_refs=refs,
                )
            )
        return {"conversation_id": conversation, "turns": rows}

    def _run_in_process(
        self,
        *,
        endpoint_label: str,
        scoped_thread_id: str,
        query: str,
        timeout_s: float,
        capability: str,
    ) -> V1DelegateResult:
        if self._closing.is_set():
            return V1DelegateResult(
                ok=False,
                mapped_unified_endpoint=endpoint_label,
                v1_ref="",
                v1_route="error",
                v1_answer="",
                error_code="V1_SHUTTING_DOWN",
                processing_completed=False,
                business_ok=False,
            )

        from services.intent_pipeline_v2 import analyze_intent

        decision = call_if_active(
            analyze_intent,
            query,
            capability=capability,
            mode="conversation",
            enable_l3_llm=self.enable_l3_llm,
        )
        if decision.primary_route == "unsupported_dimension":
            guidance = decision.boundary_guidance or {}
            return V1DelegateResult(
                ok=True,
                mapped_unified_endpoint=endpoint_label,
                v1_ref="inproc_boundary",
                v1_route="unsupported_dimension",
                v1_answer=str(guidance.get("reason") or decision.reasoning),
                v1_state="unsupported_boundary",
                guard_status="refused_boundary",
                boundary_guidance=guidance,
            )

        if decision.effective_query != query:
            return _invalid(endpoint_label)
        if self._closing.is_set():
            return V1DelegateResult(
                ok=False,
                mapped_unified_endpoint=endpoint_label,
                v1_ref="",
                v1_route="error",
                v1_answer="",
                error_code="V1_SHUTTING_DOWN",
                processing_completed=False,
                business_ok=False,
            )
        with self._inflight_lock:
            self._inflight_threads.add(scoped_thread_id)
        try:
            out = call_if_active(
                self.runtime.ask,
                query,
                thread_id=scoped_thread_id,
                capability=decision.effective_capability,
                mode=decision.effective_mode,
                deadline_seconds=int(max(5.0, min(180.0, timeout_s))),
            )
            # Both outer channels call ask directly. Its real receipt is a turn,
            # never an asynchronous UI submission.
            return self._validated(None, out, dict(query=query, thread_id=scoped_thread_id, capability=capability))
        except Exception:  # noqa: BLE001
            return _invalid(endpoint_label)
        finally:
            with self._inflight_lock:
                self._inflight_threads.discard(scoped_thread_id)

    @_serialized
    def delegate_sync(
        self,
        *,
        principal: Principal,
        scoped_thread_id: str,
        query: str,
        timeout_s: float = 120.0,
        capability: str = "auto",
    ) -> V1DelegateResult:
        return self._run_in_process(
            endpoint_label="/api/unified/ask",
            scoped_thread_id=scoped_thread_id,
            query=query,
            timeout_s=timeout_s,
            capability=capability,
        )

    @_serialized
    def delegate_async(
        self,
        *,
        principal: Principal,
        scoped_thread_id: str,
        query: str,
        timeout_s: float = 120.0,
        capability: str = "auto",
    ) -> V1DelegateResult:
        return self._run_in_process(
            endpoint_label="/api/unified/ask/async",
            scoped_thread_id=scoped_thread_id,
            query=query,
            timeout_s=timeout_s,
            capability=capability,
        )


class OfflineV1Delegate:
    """Offline synthetic unit-test delegate (strictly for offline_synthetic mode)."""

    is_simulated = True

    def __init__(self, baseline_runtime: Any) -> None:
        self.baseline_runtime = baseline_runtime

    def delegate_sync(
        self,
        *,
        principal: Principal,
        scoped_thread_id: str,
        query: str,
        timeout_s: float = 10.0,
        capability: str = "auto",
    ) -> V1DelegateResult:
        v1_out = call_if_active(
            self.baseline_runtime.ask,
            query,
            thread_id=scoped_thread_id,
            capability=capability,
            mode="conversation",
        )
        return V1DelegateResult(
            ok=True,
            mapped_unified_endpoint="/api/unified/ask",
            v1_ref=str(v1_out.get("turn_id") or v1_out.get("conversation_id") or "sync_turn"),
            v1_route=str((v1_out.get("routed") or {}).get("primary_route") or v1_out.get("action") or "v1"),
            v1_answer=str(v1_out.get("answer") or ""),
            v1_state=str(v1_out.get("state") or ""),
            guard_status=str((v1_out.get("guard") or {}).get("status") or ""),
            v1_conversation_id=v1_out.get("conversation_id"),
            v1_thread_id=v1_out.get("thread_id"),
            simulated=True,
        )

    def delegate_async(
        self,
        *,
        principal: Principal,
        scoped_thread_id: str,
        query: str,
        timeout_s: float = 10.0,
        capability: str = "auto",
    ) -> V1DelegateResult:
        v1_out = call_if_active(
            self.baseline_runtime.ask,
            query,
            thread_id=scoped_thread_id,
            capability=capability,
            mode="conversation",
        )
        return V1DelegateResult(
            ok=True,
            mapped_unified_endpoint="/api/unified/ask/async",
            v1_ref=str(v1_out.get("turn_id") or v1_out.get("conversation_id") or "async_turn"),
            v1_route=str((v1_out.get("routed") or {}).get("primary_route") or v1_out.get("action") or "v1_async"),
            v1_answer=str(v1_out.get("answer") or ""),
            v1_state=str(v1_out.get("state") or ""),
            guard_status=str((v1_out.get("guard") or {}).get("status") or ""),
            v1_conversation_id=v1_out.get("conversation_id"),
            v1_thread_id=v1_out.get("thread_id"),
            simulated=True,
        )
