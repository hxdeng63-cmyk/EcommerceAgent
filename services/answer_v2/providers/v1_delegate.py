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

        if not self.business_ok:
            return items

        prefix = f"V1-REF-{self.v1_ref[:20]}" if self.v1_ref else "V1-REF-real"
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


_V1_FAILURE_STATES = frozenset({"failed", "cancelled", "interrupted", "error"})
_V1_FAILURE_GUARD = frozenset({"failed", "verification_failed"})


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


def _v1_error_code(data: dict[str, Any], fallback: str) -> str:
    error = data.get("error")
    if isinstance(error, dict):
        return str(error.get("code") or fallback)
    if isinstance(error, str) and error.strip():
        return error.strip()[:80]
    return str(data.get("error_code") or fallback)


def _v1_outcome(
    data: dict[str, Any],
    *,
    answer: str,
    fallback_code: str,
    answer_limit: int,
) -> tuple[bool, bool, bool, str | None]:
    """Return ``(processing_completed, business_ok, answer_truncated, error_code)``.

    HTTP 200 / async ``resolved`` only prove transport/processing completion.  Business
    success additionally requires an explicit V1 success signal (``ok=true``, a
    successful turn state, or guard ``published``), a non-empty answer, and no
    failure guard.  Ambiguous payloads are rejected instead of shown as success.
    """
    guard = _as_dict(data.get("guard"))
    guard_status = str(guard.get("status") or data.get("guard_status") or "").strip()
    state = str(data.get("turn_state") or data.get("state") or "").strip()
    status = str(data.get("status") or "").strip()
    error_code = _v1_error_code(data, fallback_code) if (data.get("error") or data.get("error_code")) else None
    processing_completed = status != "error"
    explicit_ok = (
        data.get("ok") is True
        or state in ("succeeded", "awaiting_clarification", "unsupported_boundary")
        or guard_status in ("published", "partial_failure", "refused_boundary")
    )
    failure = (
        data.get("ok") is False
        or bool(data.get("error"))
        or state in _V1_FAILURE_STATES
        or guard_status in _V1_FAILURE_GUARD
    )
    ambiguous = not explicit_ok and not failure
    business_ok = processing_completed and not failure and not ambiguous and bool(answer.strip())
    truncated = bool(data.get("answer_truncated")) or len(answer.strip()) >= answer_limit
    if failure:
        failure_state = guard_status if guard_status in _V1_FAILURE_GUARD else state
        error_code = error_code or f"V1_{failure_state.upper() or 'FAILED'}"
    elif ambiguous:
        error_code = error_code or "V1_BUSINESS_STATE_UNVERIFIED"
    elif not answer.strip():
        error_code = error_code or "V1_EMPTY_ANSWER"
    return processing_completed, business_ok, truncated, error_code


def _v1_result_from_payload(
    data: dict[str, Any],
    *,
    endpoint: str,
    ref: str,
    fallback_route: str,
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
    answer = str(data.get("answer") or data.get("answer_summary") or data.get("error_detail") or "")
    state = str(data.get("turn_state") or data.get("state") or "")
    guard_status = str(guard.get("status") or data.get("guard_status") or "")
    processing_completed, business_ok, truncated, error_code = _v1_outcome(
        data,
        answer=answer,
        fallback_code="V1_BUSINESS_FAILED",
        answer_limit=answer_limit,
    )
    return V1DelegateResult(
        ok=processing_completed,
        mapped_unified_endpoint=endpoint,
        v1_ref=ref,
        v1_route=_routed_route(routed, fallback_route),
        v1_answer=answer,
        v1_state=state,
        guard_status=guard_status,
        v1_conversation_id=data.get("conversation_id"),
        v1_thread_id=data.get("thread_id"),
        verified_refs=[x for x in (data.get("verified_result_refs") or []) if isinstance(x, dict)],
        boundary_guidance=routed.get("boundary_guidance") if isinstance(routed, dict) else None,
        error_code=error_code,
        processing_completed=processing_completed,
        business_ok=business_ok,
        answer_truncated=truncated,
        core_numbers=[x for x in (guard.get("core_numbers") or []) if isinstance(x, dict)],
        sources=[x for x in (data.get("sources") or []) if isinstance(x, dict)],
    )


class HttpLoopbackV1Delegate:
    """Stage C1 shadow-mode V1 delegate talking strictly to loopback 127.0.0.1:8774."""

    is_simulated = False

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8774",
        *,
        default_timeout_s: float = 120.0,
    ) -> None:
        parsed = urlparse(base_url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme not in ("http", "https") or host not in _ALLOWED_LOOPBACK_HOSTS:
            raise ValueError(f"HttpLoopbackV1Delegate only allows loopback base_url; got {base_url!r}")
        self.base_url = base_url.rstrip("/")
        self.default_timeout_s = max(5.0, min(180.0, float(default_timeout_s)))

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
        except Exception as exc:  # noqa: BLE001
            return V1DelegateResult(
                ok=False,
                mapped_unified_endpoint="/api/unified/ask",
                v1_ref="transport_error",
                v1_route="error",
                v1_answer=f"真实 V1 同步委托调用异常（{type(exc).__name__}）。",
                error_code=f"V1_TRANSPORT_{type(exc).__name__}",
            )

        return _v1_result_from_payload(
            data,
            endpoint="/api/unified/ask",
            ref=str(data.get("turn_id") or data.get("conversation_id") or "sync_turn"),
            fallback_route=str(data.get("action") or "v1_sync"),
            answer_limit=2000,
        )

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
                sub_ref = str(accepted.get("submission_ref") or "")
                if not sub_ref:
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
                    if poll_resp.status_code == 200:
                        last_view = poll_resp.json()
                        if last_view.get("status") in ("resolved", "error"):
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
        except Exception as exc:  # noqa: BLE001
            return V1DelegateResult(
                ok=False,
                mapped_unified_endpoint="/api/unified/ask/async",
                v1_ref="transport_error",
                v1_route="error",
                v1_answer=f"真实 V1 异步委托调用异常（{type(exc).__name__}）。",
                error_code=f"V1_ASYNC_TRANSPORT_{type(exc).__name__}",
            )

        return _v1_result_from_payload(
            last_view,
            endpoint="/api/unified/ask/async",
            ref=sub_ref,
            fallback_route=str(last_view.get("capability_effective") or "v1_async"),
            answer_limit=400,
        )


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
