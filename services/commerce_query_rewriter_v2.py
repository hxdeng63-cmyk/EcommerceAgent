"""Non-destructive query rewriter facade (delegates to intent_pipeline_v2).

Lives strictly outside V1.0.0 byte-pinned files. Kept for backwards compatibility
with callers that import rewrite_query_for_routing(query, capability).
"""

from __future__ import annotations

from services.intent_pipeline_v2 import analyze_intent


def rewrite_query_for_routing(query: str, capability: str = "auto") -> str:
    """Return effective routing query using P0+P1 Hybrid Intent Pipeline V2."""
    decision = analyze_intent(
        query,
        capability=capability,
        mode="conversation",
        history=None,
        enable_l3_llm=False,
    )
    return decision.effective_query
