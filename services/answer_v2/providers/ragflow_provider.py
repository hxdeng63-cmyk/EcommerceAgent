"""Layer 2: Real RAGFlow Knowledge Adapter (kb514).

Strictly reuses the locked V1 knowledge chain without modifying any locked files:
- `services.commerce_bundle_runtime.KB514_NAMESPACE_DIR`
- `services.commerce_knowledge_v2.CommerceKnowledgeV2.query` (with full released
  authority validation + post-query drift verification + fail-closed evidence check)

Guarantees:
1. Maps `entry_id`, `provenance`, `content_sha256` into V2 `EvidenceItem` (`KB-*`).
2. Preserves `KnowledgeNotReady` and transport exception fail-closed semantics.
3. Explicitly tags all returned hits as `evidence_kind="concept_definition"` so the
   engine NEVER substitutes a concept definition for an actual company metric value
   and marks `status="answered"`.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable
from copy import copy
from dataclasses import dataclass, field, replace
from functools import partial
from typing import Any, Protocol

import httpx

from services.answer_v2.execution import call_if_active, current_abort
from services.answer_v2.models import EvidenceItem
from services.answer_v2.providers.request_transport import RequestTransport


def _retrieve_post(client: Any, path: str, *, json: dict[str, Any]) -> httpx.Response:
    # M4 closes over a private requests.Session with no injection point.
    # Keep its single retrieval POST, credentials and timeout policy, but
    # give this SDK copy an independently revocable socket transport.
    if path != "/retrieval":
        raise ValueError("unexpected retrieval path")
    policy = client.m4_transport_policy
    timeout = httpx.Timeout(policy.read_timeout_s, connect=policy.connect_timeout_s)
    with httpx.Client(transport=RequestTransport(), trust_env=False, timeout=timeout) as session:
        return call_if_active(session.post, client.api_url + path, headers=client.authorization_header, json=json)


class _Retrieval:
    """Gate both the signed reader's retrieval and the SDK's retrieval POST."""

    def __init__(self, reader: Any) -> None:
        self._reader = reader

    def retrieve(self, **kwargs: Any) -> Any:
        client = call_if_active(self._reader._rf)
        # The bounded SDK performs one POST, with no GET retry. Do not
        # replace methods on the shared client or on the SDK class.
        if hasattr(client, "post"):
            local = copy(client)
            if current_abort.get() is not None and hasattr(client, "m4_transport_policy"):
                local.post = partial(call_if_active, _retrieve_post, client)
            else:
                local.post = partial(call_if_active, client.post)
            client = local
        return call_if_active(client.retrieve, **kwargs)


def _utc_iso_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


@dataclass(frozen=True)
class KnowledgeSearchResult:
    ok: bool
    entries: list[dict[str, Any]] = field(default_factory=list)
    evidence: list[EvidenceItem] = field(default_factory=list)
    provenance: dict[str, Any] = field(default_factory=dict)
    evidence_kind: str = "concept_definition"
    note: str | None = None
    error_code: str | None = None
    error_detail: str | None = None


class KnowledgeProvider(Protocol):
    def search(
        self,
        query: str,
        *,
        knowledge_type: str = "all",
        top_k: int = 5,
        similarity_threshold: float = 0.2,
    ) -> KnowledgeSearchResult: ...


class RealRagflowKnowledgeAdapter:
    """Real RAGFlow kb514 reader wrapping locked `CommerceKnowledgeV2`."""

    def __init__(
        self,
        *,
        kb_reader_factory: Callable[[], Any] | None = None,
    ) -> None:
        self._kb_reader_factory = kb_reader_factory
        self._cached_reader: Any | None = None

    def _get_reader(self) -> Any:
        if self._kb_reader_factory is not None:
            return self._kb_reader_factory()
        if self._cached_reader is None:
            from services.commerce_bundle_runtime import KB514_NAMESPACE_DIR
            from services.commerce_knowledge_v2 import CommerceKnowledgeV2

            self._cached_reader = CommerceKnowledgeV2(KB514_NAMESPACE_DIR)
        return self._cached_reader

    def is_ready(self) -> tuple[bool, dict[str, Any]]:
        """Read-only readiness probe (zero remote HTTP calls)."""
        try:
            reader = self._get_reader()
            caps = reader.capabilities() if hasattr(reader, "capabilities") else {}
            return True, dict(caps)
        except Exception:  # noqa: BLE001
            return False, {"error_code": "KNOWLEDGE_SEMANTIC_UNAVAILABLE"}

    def search(
        self,
        query: str,
        *,
        knowledge_type: str = "all",
        top_k: int = 5,
        similarity_threshold: float = 0.2,
    ) -> KnowledgeSearchResult:
        q = str(query or "").strip()
        if not q:
            return KnowledgeSearchResult(
                ok=False,
                error_code="EMPTY_QUESTION",
                error_detail="知识库检索问句为空。",
            )
        try:
            from services.commerce_knowledge_v2 import CommerceKnowledgeV2

            reader = call_if_active(self._get_reader)
            if isinstance(reader, CommerceKnowledgeV2):
                local = copy(reader)
                local.rf = _Retrieval(reader)
                reader = local
            kb_res = call_if_active(
                reader.query,
                knowledge_type,
                q,
                top_k=int(top_k),
                similarity_threshold=float(similarity_threshold),
            )
        except Exception:  # noqa: BLE001 — fail-closed on KnowledgeNotReady / TransportError
            return KnowledgeSearchResult(
                ok=False,
                error_code="KNOWLEDGE_SEMANTIC_UNAVAILABLE",
                error_detail=(
                    "KNOWLEDGE_SEMANTIC_UNAVAILABLE：知识库检索服务暂不可用或权威校验漂移，"
                    "已按 fail-closed 原则阻断返回，不回退未认证来源。"
                ),
            )

        prov = dict(kb_res.get("provenance") or {})
        raw_entries = list(kb_res.get("entries") or [])
        namespace = str(prov.get("namespace") or "kb514")
        kb_version = str(prov.get("kb_version") or "unknown")
        release_seq = prov.get("release_seq", "?")
        retrieved_at = _utc_iso_now()

        if not raw_entries:
            return KnowledgeSearchResult(
                ok=True,
                entries=[],
                evidence=[],
                provenance=prov,
                evidence_kind="concept_definition",
                note="RAGFlow 当前知识库（kb514）未检索到匹配条目（诚实空结果，未回退未认证来源）。",
            )

        evidence: list[EvidenceItem] = []
        clean_entries: list[dict[str, Any]] = []
        for entry in raw_entries:
            eid = str(entry.get("entry_id") or "unknown")
            ktype = str(entry.get("ktype") or "metric")
            title = str(entry.get("title") or eid)
            text = str(entry.get("text") or "").strip()
            sha = str(entry.get("content_sha256") or "")
            code = entry.get("code") or "-"
            sim = entry.get("similarity")
            # Ranking scores vary across calls. Preserve them in entries only.
            excerpt = text[:260] + ("…" if len(text) > 260 else "")

            ev_id = eid if eid.startswith("KB-") else f"KB-{eid}"
            evidence.append(
                EvidenceItem(
                    id=ev_id,
                    source=f"ragflow:{namespace}:{kb_version}@seq{release_seq}:{ktype}",
                    detail=f"[{title}] {excerpt} (metric={code}, sha={sha[:12]})",
                    retrieved_at=retrieved_at,
                )
            )
            clean_entries.append(
                {
                    "entry_id": eid,
                    "ev_id": ev_id,
                    "ktype": ktype,
                    "title": title,
                    "text": text,
                    "code": entry.get("code"),
                    "metric_id": entry.get("metric_id"),
                    "content_sha256": sha,
                    "similarity": sim,
                }
            )

        return KnowledgeSearchResult(
            ok=True,
            entries=clean_entries,
            evidence=evidence,
            provenance=prov,
            evidence_kind="concept_definition",
        )


def _definition(entry: dict, *, amount_only: bool) -> tuple[str, str] | None:
    """Extract business rules, excluding backend metadata and unrelated examples."""
    lines = entry["body_lines"]
    text = entry["body"]
    if entry["code"] == "M11":
        # The ops amount is the numerator only. Its definition may not expose
        # the global population, relative contribution or category examples.
        if amount_only:
            if not all(
                term in text
                for term in (
                    "delivered 桥表",
                    "time_attribution: order_purchase_timestamp",
                    "grain: 月×类别",
                    "类别商品金额",
                    "由明细计算",
                )
            ):
                return None
            return "M11 品类商品金额", "按订单购买月份和品类汇总已送达订单的商品明细金额。"
        formula = re.search(r"^definition\(base contract\): ([^；\n]+)", text, re.M)
        denominator = re.search(r"^分母 = [^\n]+", text, re.M)
        if formula and denominator:
            return "M11 品类月贡献份额", f"{formula[1]}。{denominator[0]}"
        return None
    rules = [
        line for line in lines if line.startswith(("definition(base contract): ", "aggregation: ", "population: "))
    ]
    if not rules:
        return None
    return entry["title"], " ".join(rules).removeprefix("definition(base contract): ")


def metric_definition(
    result: KnowledgeSearchResult,
    code: str,
    *,
    amount_only: bool = False,
) -> tuple[dict, EvidenceItem] | None:
    """Select a retrieved, released metric and its own evidence, independent of rank."""
    from services.commerce_bundle_runtime import KB514_NAMESPACE_DIR
    from services.commerce_knowledge_v2 import load_bundle

    if not result.ok or not result.entries or result.evidence_kind != "concept_definition":
        return None
    try:
        release = load_bundle(KB514_NAMESPACE_DIR)
    except Exception:  # local authority changed or is no longer readable
        return None
    prov, pointer = result.provenance, release["pointer"]
    if (
        prov.get("namespace", "kb514") != "kb514"
        or prov.get("kb_version") != pointer["kb_version"]
        or any(prov.get(k, pointer[k]) != pointer[k] for k in ("release_seq", "manifest_sha256", "dataset_id"))
    ):
        return None
    source = f"ragflow:kb514:{pointer['kb_version']}@seq{prov.get('release_seq', '?')}:metric"
    for hit, ev in zip(result.entries, result.evidence, strict=False):
        if hit.get("code") != code or hit.get("ktype") != "metric":
            continue
        entry = release["entry_by_id"].get(hit.get("entry_id"))
        if not entry or any(hit.get(k) != entry[k] for k in ("ktype", "code", "metric_id", "content_sha256", "title")):
            continue
        digest = entry["content_sha256"][:12]
        if (
            hit.get("text") != entry["body"]
            or ev.id != hit.get("ev_id")
            or ev.id != f"KB-{entry['entry_id']}"
            or ev.source != source
            or not ev.detail.endswith(f"(metric={code}, sha={digest})")
        ):
            continue
        definition = _definition(entry, amount_only=amount_only)
        if definition:
            title, excerpt = definition
            detail = f"[{title}] {excerpt} (metric={code}, sha={digest})"
            return dict(hit, title=title, text=excerpt), replace(ev, detail=detail)
    return None
