"""C11 M7 unified-entry adapter skeleton (development / mock ONLY).

Implements the ``run_evaluation.Adapter`` protocol without registering itself in
``CERTIFIED_FORMAL_ADAPTERS`` (so ``formal_ready`` remains False until an independent
real-adapter review certifies a live candidate).

Hard isolation guardrails:
  - Refuses any request targeting ``holdout`` split, ``formal_holdout`` purpose, or
    any path referencing ``m7_holdout_private`` / ``gold_sealed`` / ``C15``.
  - Defaults to an offline mock transport with zero network or database IO.
"""

from __future__ import annotations

import threading
import uuid
from collections.abc import Callable
from typing import Any

from evaluation.m7.run_evaluation import Adapter, RunnerError

_FORBIDDEN_MARKERS = ("m7_holdout_private", "gold_sealed", "holdout_v1_response", "m7_formal_holdout")


def _assert_dev_only_request(request: dict[str, Any]) -> None:
    split = str(request.get("split") or "").lower()
    purpose = str(request.get("purpose") or "").lower()
    if split == "holdout" or purpose == "formal_holdout":
        raise RunnerError("HOLDOUT_REFUSED_IN_DEV_SKELETON", "dev/mock skeleton cannot run formal holdout")
    blob = str(request).lower()
    for marker in _FORBIDDEN_MARKERS:
        if marker in blob:
            raise RunnerError("HOLDOUT_PATH_REFUSED_IN_DEV_SKELETON", "sealed holdout reference refused")


class UnifiedEntryAdapterSkeleton(Adapter):
    """Dev/mock skeleton adapting unified-entry responses into M7 runner records."""

    name = "unified_entry_v1_skeleton"

    def __init__(
        self,
        *,
        transport: Callable[[dict[str, Any], threading.Event], dict[str, Any]],
        evaluation_context: dict[str, str] | None = None,
        model_config: dict[str, str] | None = None,
    ) -> None:
        self._transport = transport
        self._context = dict(
            evaluation_context
            or {
                "dw_version": "dev_mock_dw",
                "kb_version": "dev_mock_kb",
                "index_version": "dev_mock_index",
            }
        )
        self._model = dict(
            model_config
            or {
                "model": "dev_mock_model",
                "prompt_version": "dev_mock_prompt",
                "permission_set": "readonly_dev_mock",
            }
        )
        self._lock = threading.Lock()
        self._cancel_events: dict[str, threading.Event] = {}

    def describe(self) -> dict[str, Any]:
        return {
            "evaluation_context": dict(self._context),
            "model_config": dict(self._model),
        }

    def _event_for(self, question_id: str) -> threading.Event:
        with self._lock:
            ev = self._cancel_events.get(question_id)
            if ev is None:
                ev = threading.Event()
                self._cancel_events[question_id] = ev
            return ev

    def ask(self, request: dict[str, Any]) -> dict[str, Any]:
        _assert_dev_only_request(request)
        qid = str(request.get("question_id") or "")
        cancel_ev = self._event_for(qid)
        raw = self._transport(request, cancel_ev)
        if cancel_ev.is_set() and raw.get("status") == "ok":
            return {"status": "cancelled", "trace_id": str(raw.get("trace_id") or uuid.uuid4().hex)}
        return {
            "status": str(raw.get("status") or "ok"),
            "trace_id": str(raw.get("trace_id") or uuid.uuid4().hex),
            "sql": raw.get("sql"),
            "rows": raw.get("rows"),
            "column_types": raw.get("column_types"),
            "cited_docs": raw.get("cited_docs"),
            "retrieved_docs": raw.get("retrieved_docs"),
            "refused": bool(raw.get("refused", False)),
            "refusal_code": raw.get("refusal_code"),
            "error_code": raw.get("error_code"),
        }

    def cancel(self, request: dict[str, Any]) -> bool:
        qid = str(request.get("question_id") or "")
        self._event_for(qid).set()
        return True
