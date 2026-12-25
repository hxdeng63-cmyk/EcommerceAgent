"""Non-destructive ContextVar bridge for P0+P1 intent pipeline & threshold pass-through.

Lives strictly outside V1.0.0 byte-pinned files. Because UnifiedRuntime._run_bounded
propagates context via contextvars.copy_context(), setting these ContextVars in
api/unified_ui_router._run_submission automatically reaches specialists.knowledge_explain
without touching unified_runtime.py or commerce_knowledge_v2.py.
"""

from __future__ import annotations

from contextvars import ContextVar, Token

MIN_SIMILARITY_THRESHOLD = 0.05
MAX_SIMILARITY_THRESHOLD = 0.95
DEFAULT_SIMILARITY_THRESHOLD = 0.28

_SIMILARITY_THRESHOLD: ContextVar[float | None] = ContextVar("COMMERCE_INTENT_SIMILARITY_THRESHOLD", default=None)
_INTENT_DECISION: ContextVar[dict | None] = ContextVar("COMMERCE_INTENT_DECISION_V2", default=None)


def clamp_similarity_threshold(value: float | int | str | None) -> float | None:
    """Validate and clamp similarity_threshold into [0.05, 0.95], or None."""
    if value is None or value == "":
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if v != v:  # NaN
        return None
    return round(max(MIN_SIMILARITY_THRESHOLD, min(MAX_SIMILARITY_THRESHOLD, v)), 4)


def set_turn_similarity_threshold(value: float | int | str | None) -> Token:
    return _SIMILARITY_THRESHOLD.set(clamp_similarity_threshold(value))


def reset_turn_similarity_threshold(token: Token) -> None:
    _SIMILARITY_THRESHOLD.reset(token)


def get_turn_similarity_threshold(default: float = 0.2) -> float:
    val = _SIMILARITY_THRESHOLD.get()
    return float(val) if val is not None else float(default)


def set_turn_intent_decision(decision: dict | None) -> Token:
    return _INTENT_DECISION.set(decision)


def reset_turn_intent_decision(token: Token) -> None:
    _INTENT_DECISION.reset(token)


def get_turn_intent_decision() -> dict | None:
    return _INTENT_DECISION.get()


_HOOK_INSTALLED = False


def install_runtime_threshold_hook() -> bool:
    """Idempotently wrap CommerceKnowledgeV2.query in memory so ContextVar threshold applies
    without modifying any V1.0.0 byte-pinned files on disk."""
    global _HOOK_INSTALLED
    if _HOOK_INSTALLED:
        return True
    try:
        from services.commerce_knowledge_v2 import CommerceKnowledgeV2

        orig_query = CommerceKnowledgeV2.query
        if getattr(orig_query, "_intent_threshold_wrapped", False):
            _HOOK_INSTALLED = True
            return True

        def _wrapped_query(self, knowledge_type, question, *, top_k=5, similarity_threshold=0.2):
            override = _SIMILARITY_THRESHOLD.get()
            effective_st = float(override) if override is not None else similarity_threshold
            return orig_query(
                self,
                knowledge_type,
                question,
                top_k=top_k,
                similarity_threshold=effective_st,
            )

        _wrapped_query._intent_threshold_wrapped = True  # type: ignore[attr-defined]
        CommerceKnowledgeV2.query = _wrapped_query  # type: ignore[method-assign]
        _HOOK_INSTALLED = True
        return True
    except Exception:  # noqa: BLE001 — non-fatal fallback
        return False
