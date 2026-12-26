# -*- coding: utf-8 -*-
"""Layer 2: Real RAGFlow Knowledge Adapter (kb514).

Strictly reuses the locked V1 knowledge chain without modifying any locked files:
- `services.commerce_bundle_runtime.KB514_NAMESPACE_DIR`
- `services.commerce_knowledge_v2.CommerceKnowledgeV2.query` (with full released
  authority validation + post-query drift verification + fail-closed evidence check)

Guarantees:
1. Maps `entry_id`, `provenance`, `content_sha256`, `similarity` into V2 `EvidenceItem` (`KB-*`).
2. Preserves `KnowledgeNotReady` and transport exception fail-closed semantics.
3. Explicitly tags all returned hits as `evidence_kind="concept_definition"` so the
   engine NEVER substitutes a concept definition for an actual company metric value
   and marks `status="answered"`.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol

from services.answer_v2.models import EvidenceItem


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
    ) -> KnowledgeSearchResult:
        ...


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
        except Exception as exc:  # noqa: BLE001
            code = getattr(exc, "code", type(exc).__name__)
            return False, {"error_code": str(code)}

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
            reader = self._get_reader()
            kb_res = reader.query(
                knowledge_type,
                q,
                top_k=int(top_k),
                similarity_threshold=float(similarity_threshold),
            )
        except Exception as exc:  # noqa: BLE001 — fail-closed on KnowledgeNotReady / TransportError
            err_code = str(getattr(exc, "code", None) or type(exc).__name__)
            return KnowledgeSearchResult(
                ok=False,
                error_code=f"KNOWLEDGE_SEMANTIC_UNAVAILABLE:{err_code}",
                error_detail=(
                    f"KNOWLEDGE_SEMANTIC_UNAVAILABLE：知识库检索服务暂不可用或权威校验漂移（{err_code}），"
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
            sim_str = f"{float(sim):.3f}" if isinstance(sim, (int, float)) else "-"
            excerpt = text[:260] + ("…" if len(text) > 260 else "")

            ev_id = eid if eid.startswith("KB-") else f"KB-{eid}"
            evidence.append(
                EvidenceItem(
                    id=ev_id,
                    source=f"ragflow:{namespace}:{kb_version}@seq{release_seq}:{ktype}",
                    detail=f"[{title}] {excerpt} (metric={code}, sim={sim_str}, sha={sha[:12]})",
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
