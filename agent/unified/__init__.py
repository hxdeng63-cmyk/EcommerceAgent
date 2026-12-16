# -*- coding: utf-8 -*-
"""U1 统一层契约包（所有权：agent/unified/，A 新增）。

U1-00 冻结：Conversation/Turn/CapabilityCall/FactRef/Response/Event 契约、五类 ID、
状态转移、conversation namespace、并发/超时/去重/预算策略、许可观测规则与旧 API 兼容边界。
本包为契约定义（数据类+常量+纯函数校验），不实现生产调度/传输/业务逻辑（后续阶段接线）。
"""
from agent.unified.contract import (  # noqa: F401
    CONTRACT_ID,
    CAPABILITY_SUBMIT_BUDGET_PER_TURN,
    CHAT_BUDGET_BY_ROLE,
    CHAT_REQUEST_BUDGET_PER_TURN,
    COMMERCE_CHILDREN_PER_TURN,
    CONNECT_TIMEOUT_S,
    GLOBAL_GRAPH_CAPACITY,
    READ_TIMEOUT_S,
    TOOL_CALL_BUDGET_PER_TURN,
    TURN_DEADLINE_S,
    AgentCapability,
    BudgetExhausted,
    CapabilityCall,
    CapabilityCallState,
    Conversation,
    ErrorCode,
    EventEnvelope,
    FactRef,
    FilterResolution,
    PolicyViolation,
    ResponseEnvelope,
    TaskState,
    Turn,
    TurnBudget,
    TurnFifoRule,
    TurnState,
    conversation_dedup_key,
    conversation_events_db_path,
    conversation_tasks_db_path,
    normalize_resolved_question,
    validate_conversation_id,
    validate_transition,
)
