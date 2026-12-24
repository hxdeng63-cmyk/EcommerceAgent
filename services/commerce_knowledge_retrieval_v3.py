"""C06 5-class knowledge retrieval reranker & similarity no-answer gate (V3).

Operates read-only on RAGFlow retrieval chunks from ``commerce-kb-514-v2`` (93 docs)
without modifying any V1 byte-pinned modules or touching C04 review indexes.
"""

from __future__ import annotations

import re
from typing import Any

FIVE_KB_CLASSES = (
    "Schema_KB",
    "Metrics_KB",
    "Analysis_KB",
    "Business_KB",
    "Reports_KB",
)

DEFAULT_MIN_SIMILARITY = 0.28

_HEADER_RE = re.compile(
    r"\[commerce_kb\]\s*entry_id=(?P<entry_id>[^\s|]+)\s*\|\s*ktype=(?P<ktype>[^\s|]+)\s*\|\s*kb_class=(?P<kb_class>[^\s|]+)(?:\s*\|\s*kb_version=(?P<kb_version>[^\s|]+))?",
    re.IGNORECASE,
)

_METRIC_CODE_RE = re.compile(r"\b(M(?:0[1-9]|1[0-9]|20))\b", re.IGNORECASE)
_TABLE_NAME_RE = re.compile(r"\b((?:ods|dwd|dim|ads|bridge)_[a-z0-9_]+|m4_v_[a-z0-9_]+)\b", re.IGNORECASE)

_CLASS_HINTS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Schema_KB", re.compile(r"表结构|字段|主键|外键|DDL|schema|dwd_|ods_|dim_|ads_|bridge_|数据字典", re.IGNORECASE)),
    (
        "Metrics_KB",
        re.compile(r"\bM(?:0[1-9]|1[0-9]|20)\b|指标|口径|成交额|客单价|复购率|支付方式占比|GMV", re.IGNORECASE),
    ),
    (
        "Analysis_KB",
        re.compile(r"\b(?:RFM|ABC|cohort)\b|分析工具|归因方法|分层|漏斗|异动扫描|同比|环比", re.IGNORECASE),
    ),
    ("Business_KB", re.compile(r"业务背景|业务规则|法规|合规|Olist|巴西电商|行业规范|平台政策|decreto", re.IGNORECASE)),
    (
        "Reports_KB",
        re.compile(r"报告模板|经营报告|月报|周报|归因报告|事件报告|报告事实|汇报结构|报告规范|report", re.IGNORECASE),
    ),
)

_TOOL_TOKENS = (
    "rfm",
    "abc",
    "cohort",
    "anomaly",
    "sales_decomp",
    "logistics",
    "funnel",
    "monthly_ops",
)


def parse_chunk_metadata(chunk: dict[str, Any]) -> dict[str, Any]:
    """Extract structured ``[commerce_kb]`` metadata from a RAGFlow chunk dict."""
    content = str(chunk.get("content") or chunk.get("snippet") or "")
    doc_name = str(chunk.get("document_keyword") or chunk.get("document_name") or chunk.get("doc_name") or "")
    sim = float(chunk.get("similarity") or 0.0)
    m = _HEADER_RE.search(content)
    if m:
        entry_id = m.group("entry_id")
        ktype = m.group("ktype")
        kb_class = m.group("kb_class")
        kb_version = m.group("kb_version") or ""
    else:
        entry_id = ""
        ktype = ""
        kb_class = _infer_class_from_doc_name(doc_name)
        kb_version = ""
    return {
        "entry_id": entry_id,
        "ktype": ktype,
        "kb_class": kb_class,
        "kb_version": kb_version,
        "doc_name": doc_name,
        "document_id": str(chunk.get("document_id") or ""),
        "chunk_id": str(chunk.get("id") or chunk.get("chunk_id") or ""),
        "similarity": round(sim, 6),
        "snippet": content[:220],
    }


def _infer_class_from_doc_name(doc_name: str) -> str:
    low = doc_name.lower()
    if "__schema_" in low:
        return "Schema_KB"
    if "__metric_" in low:
        return "Metrics_KB"
    if "__method_" in low:
        return "Analysis_KB"
    if "__business_" in low:
        return "Business_KB"
    if "__report_" in low or "__reports_" in low:
        return "Reports_KB"
    return "Unknown_KB"


def infer_query_target_classes(query: str) -> list[str]:
    """Infer ordered target KB classes from explicit query signals."""
    matched: list[str] = []
    for kb_class, pat in _CLASS_HINTS:
        if pat.search(query):
            matched.append(kb_class)
    return matched


def rerank_and_gate(
    query: str,
    raw_chunks: list[dict[str, Any]],
    *,
    min_similarity: float = DEFAULT_MIN_SIMILARITY,
    top_k: int = 5,
    expected_class: str | None = None,
) -> dict[str, Any]:
    """Apply similarity no-answer gate and deterministic metadata-aware reranking.

    - Any chunk below ``min_similarity`` (default 0.28, cleanly blocking 0.24 noise) is rejected.
    - If no chunk survives the gate, returns ``answered=False`` with ``NO_EVIDENCE_BELOW_SIMILARITY_THRESHOLD``.
    - Surviving chunks are reranked using exact identifier matches (metric code, table name, tool keyword)
      and target KB class alignment so Top1 reflects the true document rather than generic scope docs.
    """
    parsed = [parse_chunk_metadata(c) for c in raw_chunks]
    max_raw_sim = max((c["similarity"] for c in parsed), default=0.0)

    eligible = [c for c in parsed if c["similarity"] >= min_similarity]
    if not eligible:
        return {
            "query": query,
            "answered": False,
            "refusal_reason": "NO_EVIDENCE_BELOW_SIMILARITY_THRESHOLD",
            "min_similarity": min_similarity,
            "max_raw_similarity": round(max_raw_sim, 6),
            "raw_hit_count": len(parsed),
            "eligible_hit_count": 0,
            "top_hits": [],
            "citations": [],
        }

    target_classes = [expected_class] if expected_class else infer_query_target_classes(query)
    metric_codes = {m.lower() for m in _METRIC_CODE_RE.findall(query)}
    table_names = {t.lower() for t in _TABLE_NAME_RE.findall(query)}
    query_low = query.lower()
    tool_hits = {tok for tok in _TOOL_TOKENS if tok in query_low}

    scored: list[dict[str, Any]] = []
    for item in eligible:
        boost = 0.0
        reasons: list[str] = []
        id_blob = f"{item['entry_id']} {item['doc_name']}".lower()

        if target_classes and item["kb_class"] in target_classes:
            boost += 0.15 if item["kb_class"] == target_classes[0] else 0.06
            reasons.append(f"class_match:{item['kb_class']}")

        for code in metric_codes:
            if f"_{code}_" in id_blob or id_blob.endswith(f"_{code}.txt") or f":{code}_" in id_blob:
                boost += 0.25
                reasons.append(f"metric_code_exact:{code.upper()}")

        for tbl in table_names:
            if tbl in id_blob:
                boost += 0.25
                reasons.append(f"table_exact:{tbl}")

        for tok in tool_hits:
            if tok in id_blob:
                boost += 0.18
                reasons.append(f"tool_exact:{tok}")

        # Mild penalty for generic scope/limits meta-docs when user asks a specific metric/tool/table
        if (metric_codes or table_names or tool_hits) and "scope_and_limits" in id_blob:
            boost -= 0.08
            reasons.append("generic_scope_penalty")

        rerank_score = round(item["similarity"] + boost, 6)
        enriched = dict(item)
        enriched["rerank_score"] = rerank_score
        enriched["rerank_boost"] = round(boost, 6)
        enriched["rerank_reasons"] = reasons
        scored.append(enriched)

    scored.sort(key=lambda x: (-x["rerank_score"], -x["similarity"], x["doc_name"]))
    top_hits = scored[:top_k]
    citations = [
        {
            "entry_id": h["entry_id"],
            "kb_class": h["kb_class"],
            "kb_version": h["kb_version"],
            "doc_name": h["doc_name"],
            "similarity": h["similarity"],
            "rerank_score": h["rerank_score"],
        }
        for h in top_hits
    ]
    return {
        "query": query,
        "answered": True,
        "refusal_reason": None,
        "min_similarity": min_similarity,
        "max_raw_similarity": round(max_raw_sim, 6),
        "raw_hit_count": len(parsed),
        "eligible_hit_count": len(eligible),
        "inferred_classes": target_classes,
        "top_hits": top_hits,
        "citations": citations,
    }
