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
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Protocol
from urllib.parse import urlparse

import httpx

from services.answer_v2.auth import Principal
from services.answer_v2.models import EvidenceItem
from services.answer_v2.permissions import KNOWN_OLIST_CATEGORIES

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

        if not self.business_ok or not self.valid_receipt():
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


def _valid_task_binding(data: dict[str, Any], poll: bool, *, reuse_owner: str | None = None) -> bool:
    """Validate optional child receipt metadata. Never open or expose its path."""
    task = data.get("task_id")
    live = data.get("task_live")
    if not task:
        return not live and not any(data.get(key) for key in ("owner_turn_id", "result_ref", "report_sha256"))
    if not re.fullmatch(r"ct_[0-9a-f]{16}", str(task)):
        return False
    meta = _as_dict(live) if poll else data
    if poll:
        if (
            meta.get("task_id") != task
            or meta.get("child_task_id") != task
            or meta.get("state") != data.get("turn_state")
            or (
                meta.get("error_message_masked")
                not in (None, f"state={data.get('turn_state')}")
            )
            or meta.get("cancel_requested")
            or meta.get("error_code")
        ):
            return False
    elif data.get("owner_turn_id") != data.get("turn_id") and data.get("owner_turn_id") != reuse_owner:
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
        or any(data.get(k) for k in ("error", "error_code", "error_detail", "cutoff"))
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
    reuse_owner: str | None = None,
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
    action = data.get("capability_effective") if poll else data.get("action")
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
        or (route == "commerce" and state == "succeeded" and not _valid_task_binding(data, poll, reuse_owner=reuse_owner))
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
    if not failure and reuse_owner == "" and not poll:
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


class HttpLoopbackV1Delegate:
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
        self._binding_lock = threading.Lock()
        self._bindings: dict[tuple[str, str, str, str, str], dict[str, str]] = {}

    def _binding_key(self, principal: Principal, scoped_thread_id: str, query: str, capability: str) -> tuple[str, str, str, str, str]:
        return (
            principal.subject_id, principal.role, principal.auth_mode,
            scoped_thread_id, f"{capability}|{query}",
        )

    def _reuse_owner(self, key: tuple[str, str, str, str, str], data: dict[str, Any]) -> str | None:
        if not isinstance(data, dict):
            return None
        task = str(data.get("task_id") or _as_dict(data.get("task_live")).get("task_id") or "")
        if not task:
            return None
        with self._binding_lock:
            prior = self._bindings.get(key)
            if prior is None:
                if any(item["task_id"] == task and item["conversation_id"] == str(data.get("conversation_id") or "")
                       for item in self._bindings.values()):
                    return ""
                return None
            if prior["task_id"] != task or prior["conversation_id"] != str(data.get("conversation_id") or ""):
                return ""
            return prior["owner_turn_id"]

    def _remember_binding(self, key: tuple[str, str, str, str, str], data: dict[str, Any]) -> None:
        if not isinstance(data, dict):
            return
        task = str(data.get("task_id") or _as_dict(data.get("task_live")).get("task_id") or "")
        conv = str(data.get("conversation_id") or "")
        turn = str(data.get("turn_id") or "")
        if task and conv and turn:
            with self._binding_lock:
                self._bindings.setdefault(key, {"task_id": task, "conversation_id": conv, "owner_turn_id": turn})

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
            with httpx.Client(trust_env=False, timeout=httpx.Timeout(eff_timeout + 10.0, connect=5.0)) as client:
                resp = client.post(url, json=payload)
            if resp.status_code != 200:
                return V1DelegateResult(
                    ok=False,
                    mapped_unified_endpoint="/api/unified/ask",
                    v1_ref="http_error",
                    v1_route="error",
                    v1_answer=f"真实 V1 同步委托返回 HTTP {resp.status_code}。",
                    error_code=f"V1_HTTP_{resp.status_code}",
                )
            data = resp.json()
        except Exception:  # noqa: BLE001
            return V1DelegateResult(
                ok=False,
                mapped_unified_endpoint="/api/unified/ask",
                v1_ref="transport_error",
                v1_route="error",
                v1_answer="真实 V1 同步委托调用异常。",
                error_code="V1_TRANSPORT_ERROR",
            )

        key = self._binding_key(principal, scoped_thread_id, query, capability)
        reuse_owner = self._reuse_owner(key, data)
        result = _v1_result_from_payload(
            data,
            endpoint="/api/unified/ask",
            ref=str(_as_dict(data).get("turn_id") or ""),
            request=payload,
            answer_limit=2000,
            reuse_owner=reuse_owner,
        )
        if result.ok:
            self._remember_binding(key, data)
        return result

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
            with httpx.Client(trust_env=False, timeout=httpx.Timeout(30.0, connect=5.0)) as client:
                sub_resp = client.post(submit_url, json=payload)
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
                    poll_resp = client.get(f"{self.base_url}/api/unified/ui/submission/{sub_ref}")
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
        except Exception:  # noqa: BLE001
            return V1DelegateResult(
                ok=False,
                mapped_unified_endpoint="/api/unified/ask/async",
                v1_ref="transport_error",
                v1_route="error",
                v1_answer="真实 V1 异步委托调用异常。",
                error_code="V1_ASYNC_TRANSPORT_ERROR",
            )

        key = self._binding_key(principal, scoped_thread_id, query, capability)
        reuse_owner = self._reuse_owner(key, last_view)
        result = _v1_result_from_payload(
            last_view,
            endpoint="/api/unified/ask/async",
            ref=sub_ref,
            request=payload,
            conversation_id=accepted["conversation_id"],
            answer_limit=400,
            reuse_owner=reuse_owner,
        )
        if result.ok:
            self._remember_binding(key, last_view)
        return result


class InProcessV1Delegate:
    """Stage C2 in-process V1 delegate reusing same-process `UnifiedRuntime`.

    Aligns sync and async entry points by running `analyze_intent(..., enable_l3_llm=True)`
    before `runtime.ask(...)` so sync delegation has the exact same boundary guard as
    `api/unified_ui_router._run_submission`.
    """

    is_simulated = False

    def __init__(self, runtime: Any, *, enable_l3_llm: bool = True) -> None:
        self.runtime = runtime
        self.enable_l3_llm = bool(enable_l3_llm)

    def _run_in_process(
        self,
        *,
        endpoint_label: str,
        scoped_thread_id: str,
        query: str,
        timeout_s: float,
        capability: str,
    ) -> V1DelegateResult:
        from services.intent_pipeline_v2 import analyze_intent

        decision = analyze_intent(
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

        out = self.runtime.ask(
            decision.effective_query,
            thread_id=scoped_thread_id,
            capability=decision.effective_capability,
            mode=decision.effective_mode,
            deadline_seconds=int(max(5.0, min(180.0, timeout_s))),
        )
        routed = out.get("routed") or {}
        guard = out.get("guard") or {}
        return V1DelegateResult(
            ok=True,
            mapped_unified_endpoint=endpoint_label,
            v1_ref=str(out.get("turn_id") or out.get("conversation_id") or "inproc_turn"),
            v1_route=str(routed.get("primary_route") or decision.primary_route or out.get("action") or "v1"),
            v1_answer=str(out.get("answer") or ""),
            v1_state=str(out.get("state") or ""),
            guard_status=str(guard.get("status") or ""),
            v1_conversation_id=out.get("conversation_id"),
            v1_thread_id=out.get("thread_id"),
            verified_refs=list(out.get("verified_result_refs") or []),
            boundary_guidance=routed.get("boundary_guidance") if isinstance(routed, dict) else None,
        )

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
        v1_out = self.baseline_runtime.ask(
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
        v1_out = self.baseline_runtime.ask(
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
