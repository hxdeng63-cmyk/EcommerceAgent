# -*- coding: utf-8 -*-
"""Real-mode dependency providers for Answer V2 (Doris, RAGFlow, V1 delegation)."""
from services.answer_v2.providers.doris_provider import (
    MetricQueryRequest,
    RealDorisWarehouseAdapter,
    WarehouseProvider,
    WarehouseQueryResult,
)
from services.answer_v2.providers.ragflow_provider import (
    KnowledgeProvider,
    KnowledgeSearchResult,
    RealRagflowKnowledgeAdapter,
)
from services.answer_v2.providers.v1_delegate import (
    HttpLoopbackV1Delegate,
    InProcessV1Delegate,
    OfflineV1Delegate,
    V1DelegateBackend,
    V1DelegateResult,
    sanitize_public_query,
)

__all__ = [
    "HttpLoopbackV1Delegate",
    "InProcessV1Delegate",
    "KnowledgeProvider",
    "KnowledgeSearchResult",
    "MetricQueryRequest",
    "OfflineV1Delegate",
    "RealDorisWarehouseAdapter",
    "RealRagflowKnowledgeAdapter",
    "V1DelegateBackend",
    "V1DelegateResult",
    "WarehouseProvider",
    "WarehouseQueryResult",
    "sanitize_public_query",
]
