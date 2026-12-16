# -*- coding: utf-8 -*-
"""U1-02 统一 Supervisor rev2（所有权：agent/unified/supervisor.py）。

rev2（U1-02-R1 修复）：
- 工厂缺省建立并共享唯一 180s 截止时钟（TurnDeadline，常量=contract.TURN_DEADLINE_S；
  传入 deadline 时必须 ≤180s）——同一时钟对象贯穿父/子模型、中间件与工具闭包；
- 父层策略：task 三名硬名单 + 三能力入口配额（Commerce2/K1/R1，child 入口前拒）+
  工具显式白名单（框架虚拟面）+ 截止门（过期后任何工具/分派零新 IO）；
- 子层三能力 CompiledSubAgent（specialists rev2：显式 StateBackend 工厂、显式白名单、
  commerce owner 预算绑定）；
- 可注入 deep_agent_factory；不触碰旧 get_main_agent；无 checkpointer（运行对象
  不进 checkpoint）。
"""
from __future__ import annotations

from typing import Any

SUPERVISOR_SYSTEM_PROMPT = (
    "你是统一 Supervisor。把用户请求路由给且仅给三个专业子能力之一：\n"
    "- commerce_analysis_agent：巴西电商经营分析/数值报表（真实Doris Graph）\n"
    "- business_knowledge_agent：业务口径/指标解释（只读知识库与注册表，引用entry_id/kb_version）\n"
    "- web_research_agent：公开网络资料检索（真实Tavily，引用URL与检索时间）\n"
    "严格纪律（必须遵守）：\n"
    "1. 第一轮就必须发出 task 工具调用完成路由；禁止先直接回答、禁止反问澄清。\n"
    "2. 收到 task 结果后，必须立即输出最终回答并结束（不再调用任何工具——"
    "包括 read_file/ls/glob/write_todos 等一切浏览/整理工具；结果摘要已在"
    " tool 消息中，直接转述即可）。每能力配额每轮仅1-2次，重复派发会被预算拒绝。\n"
    "3. 数值/分析类问题必须经 commerce_analysis_agent，禁止自己直接作答数值。\n"
    "4. task 的 description 只允许逐字原文包裹用户原始问题（如「2018年6月经营概况。」），"
    "禁止添加任何执行指令/要求/维度扩大（breakdown、同比环比、字段清单等）；"
    "一切执行规则由子能力自身负责——混入扩大范围会被子能力按纪律 fail-closed 拒绝"
    "（如 OUT_OF_SCOPE_FIELD）。\n"
    "5. 子能力返回失败/不足时如实转述，不伪装成功、不编造来源。")


def build_supervisor_for_turn(*, capability, budget, deadline=None,
                               conversations_root: str | None = None,
                               deep_agent_factory=None, model=None,
                               model_name: str | None = None):
    """编译本 turn 的统一 Supervisor rev2。

    deadline 缺省时创建并共享唯一 180s 时钟（本 turn 唯一；父/子/工具/中间件同源）。
    model_name（turn10 用户授权透传，默认 None=既有默认行为不变）作用于父/子有界模型。
    返回 (compiled_graph, compiled_subagents, deadline)。"""
    from deepagents import create_deep_agent
    from deepagents.backends import StateBackend
    from agent.unified.model import UnifiedBoundedChatModel
    from agent.unified.budget import TurnDeadline, TURN_DEADLINE_S
    from agent.unified.specialists import build_turn_subagents
    from agent.unified.tool_policy import parent_policy

    if deadline is None:
        deadline = TurnDeadline(budget.turn_id)
    else:
        if deadline.deadline_seconds > TURN_DEADLINE_S:
            raise ValueError("deadline exceeds contract TURN_DEADLINE_S")
    factory = deep_agent_factory or create_deep_agent
    parent_model = model or UnifiedBoundedChatModel(role="supervisor",
                                                     budget=budget, deadline=deadline,
                                                     model=model_name)
    subs = build_turn_subagents(capability=capability, budget=budget, deadline=deadline,
                                 model_name=model_name)
    policy = parent_policy("supervisor_parent", budget=budget, deadline=deadline)
    graph = factory(model=parent_model,
                     subagents=subs,
                     middleware=[policy],
                     system_prompt=SUPERVISOR_SYSTEM_PROMPT,
                     backend=lambda rt: StateBackend(rt))
    return graph, subs, deadline


def supervisor_config(*, budget, deadline=None, conversation_id: str | None = None) -> dict:
    """invoke 用 configurable（预算/截止/会话显式传递，跨线程不丢上下文）。"""
    cfg: dict[str, Any] = {"u1_budget": budget}
    if deadline is not None:
        cfg["u1_deadline"] = deadline
    if conversation_id is not None:
        cfg["u1_conversation_id"] = conversation_id
    return {"configurable": cfg}
