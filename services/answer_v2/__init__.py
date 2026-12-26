# -*- coding: utf-8 -*-
"""CommerceAgent Answer Engine V2 (Stage C1 real-dependency outer package)."""
from services.answer_v2.auth import (
    AuthProvider,
    AuthResult,
    DevDemoHeaderAuthProvider,
    HmacTokenAuthProvider,
    Principal,
    build_auth_provider,
)
from services.answer_v2.engine import AnswerV2Engine
from services.answer_v2.models import (
    EvidenceItem,
    ResultRow,
    TerminalResponse,
    VALID_ROLES,
    VALID_ROW_CATEGORIES,
    VALID_SCENARIOS,
    VALID_STATUSES,
)
from services.answer_v2.nlu_llm import BoundedNluLlmClient
from services.answer_v2.session_store import SessionContextStore

__all__ = [
    "AnswerV2Engine",
    "AuthProvider",
    "AuthResult",
    "BoundedNluLlmClient",
    "DevDemoHeaderAuthProvider",
    "EvidenceItem",
    "HmacTokenAuthProvider",
    "Principal",
    "ResultRow",
    "SessionContextStore",
    "TerminalResponse",
    "VALID_ROLES",
    "VALID_ROW_CATEGORIES",
    "VALID_SCENARIOS",
    "VALID_STATUSES",
    "build_auth_provider",
]
