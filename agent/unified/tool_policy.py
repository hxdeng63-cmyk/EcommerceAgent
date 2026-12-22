# -*- coding: utf-8 -*-
"""U1-02 父子工具策略生产类 rev2（所有权：agent/unified/tool_policy.py）。

rev2（U1-02-R1 修复）：
- 预算接线：每个放行工具调用在 handler 前 charge_tool_call（全 turn 12；第13个
  零 handler IO）；task 分派在入口 charge_capability_submit（Commerce2/K1/R1——
  第二次 K/R 在 child 入口前拒绝）；拒绝零副作用零 handler。
- 截止接线：每次工具调用 handler 前先查 TurnDeadline；过期一律拒绝
  （DEADLINE_EXCEEDED，零新 IO——含 search/fetch/新 child/新 HTTP）。
- 显式白名单：allowed_tools 给定时，未登记工具（含未知已注册管理 canary）
  在 handler 前拒绝（未知工具零 IO）；denied 工具双层拒绝；GP/子层再 task 拒绝。
- sync/async 与同响应多 tool_calls：框架对每个 tool_call 独立进入中间件，
  双路径各自拦截/扣账，批量并发计数准确（RLock 由契约 TurnBudget 保证）。
- 聊天只在实际 HTTP 层预扣（UnifiedBoundedChatModel / BoundedChargedCommerceModel），
  本中间件不扣 chat——无双扣。
- StateBackend：由工厂显式传入 backend 工厂（virtual 默认），并以真实 canary
  （写文件落图内 state、磁盘零写入）验证，不用静态 assert 充当验证。
"""
from __future__ import annotations

import json

from langchain.agents.middleware.types import AgentMiddleware
from langchain_core.messages import ToolMessage

from agent.unified.contract import AgentCapability  # noqa: F401  （能力名单一来源）

SUPERVISOR_TASK_TARGETS = (
    "commerce_analysis_agent",
    "business_knowledge_agent",
    "web_research_agent",
)
# 确定性别名归一（模型无关鲁棒性）：仅映射到同三个已允许能力，不扩大任何面
TASK_TARGET_ALIASES = {
    "commerce_analysis": "commerce_analysis_agent",
    "business_knowledge": "business_knowledge_agent",
    "web_research": "web_research_agent",
}
# task subagent_type → 契约 capability_submit 桶键（Commerce2/K1/R1）
TASK_TARGET_CAPABILITY = {
    "commerce_analysis_agent": AgentCapability.COMMERCE_ANALYSIS,      # commerce_analysis: 2/turn
    "business_knowledge_agent": AgentCapability.BUSINESS_KNOWLEDGE,    # business_knowledge: 1/turn
    "web_research_agent": AgentCapability.WEB_RESEARCH,                # web_research: 1/turn
}
DENIED_TOOLS_ANYWHERE = ("execute", "bash", "shell", "python_repl",
                          "run_command", "sql", "free_sql")
# deepagents 框架默认虚拟面工具（StateBackend 图内虚拟；execute 除外且被 denied）
FRAMEWORK_DEFAULT_TOOLS = ("write_todos", "ls", "read_file", "write_file",
                            "edit_file", "glob", "grep")
POLICY_REJECTED = "POLICY_REJECTED"
BUDGET_EXHAUSTED = "BUDGET_EXHAUSTED"
DEADLINE_EXCEEDED = "DEADLINE_EXCEEDED"


class ToolPolicyMiddleware(AgentMiddleware):
    """父子策略中间件 rev2：白名单 + 截止 + 预算（tool/capability）三重前置门。"""

    def __init__(self, *, allowed_task_targets: tuple = (), denied_tools: tuple = (),
                 tag: str = "policy", allowed_tools: tuple | None = None,
                 budget=None, deadline=None,
                 capability_for_task: dict | None = None):
        self.policy_tag = tag
        self.allowed_task_targets = set(allowed_task_targets)
        self.denied_tools = set(denied_tools) | set(DENIED_TOOLS_ANYWHERE)
        # 显式白名单：None=仅按 denied 拒绝（单测用）；生产工厂必须给定元组
        self.allowed_tools = set(allowed_tools) if allowed_tools is not None else None
        self.budget = budget
        self.deadline = deadline
        self.capability_for_task = dict(capability_for_task or {})
        self.intercepted: list[dict] = []

    # ---- 拒绝构造（零 handler、零 IO；单条记录，防重复记账） ----
    def _reject(self, request, where: str, code: str,
                extra: dict | None = None) -> ToolMessage:
        tc = request.tool_call
        rec = {"tag": self.policy_tag, "tool": str(tc.get("name") or ""),
                "subagent_type": (tc.get("args") or {}).get("subagent_type"),
                "where": where, "handler_called": False, "code": code}
        if extra:
            rec.update(extra)
        self.intercepted.append(rec)
        payload = json.dumps({"status": "rejected", "code": code,
                               "tool": str(tc.get("name") or ""),
                               "subagent_type": (tc.get("args") or {}).get("subagent_type"),
                               "policy_tag": self.policy_tag,
                               "detail": f"intercepted before execution ({code})"},
                              ensure_ascii=False)
        return ToolMessage(content=payload, tool_call_id=str(tc.get("id") or ""),
                            name=str(tc.get("name") or ""), status="error")

    def _check(self, request, where: str):
        tc = request.tool_call
        name = str(tc.get("name") or "")
        # ① 截止门：过期后任何工具调用零新 IO（不计费）
        if self.deadline is not None and self.deadline.remaining_s() <= 0:
            return self._reject(request, where, DEADLINE_EXCEEDED)
        # ② denied 双层拒绝
        if name in self.denied_tools:
            return self._reject(request, where, POLICY_REJECTED)
        # ③ 显式白名单（未登记的已注册 canary 在 handler 前拒；未知工具零 IO）
        if self.allowed_tools is not None and name not in self.allowed_tools \
                and name != "task":
            return self._reject(request, where, POLICY_REJECTED)
        # ④ task 目标白名单 + 三能力分派配额（入口前拒绝）；别名确定性归一
        if name == "task":
            st = (tc.get("args") or {}).get("subagent_type")
            if st in TASK_TARGET_ALIASES:
                try:
                    tc["args"]["subagent_type"] = TASK_TARGET_ALIASES[st]
                    st = tc["args"]["subagent_type"]
                except Exception:  # noqa: BLE001 — 不可变请求则按原样走校验
                    st = TASK_TARGET_ALIASES[st]
            if st not in self.allowed_task_targets:
                return self._reject(request, where, POLICY_REJECTED)
            if self.budget is not None:
                cap = self.capability_for_task.get(st)
                if cap is None:
                    return self._reject(request, where, POLICY_REJECTED)
                try:
                    self.budget.charge_capability_submit(cap)
                except Exception as e:  # noqa: BLE001 — 契约 BudgetExhausted
                    return self._reject(request, where, BUDGET_EXHAUSTED,
                                         {"budget_error": str(e)[:120],
                                          "capability": cap})
            return None
        # ⑤ 框架工具全 turn 计数（12；第13个零 handler IO）
        if self.budget is not None:
            try:
                self.budget.charge_tool_call(name)
            except Exception as e:  # noqa: BLE001
                return self._reject(request, where, BUDGET_EXHAUSTED,
                                     {"budget_error": str(e)[:120]})
        return None

    def wrap_tool_call(self, request, handler):
        rejected = self._check(request, "sync")
        if rejected is not None:
            return rejected
        return handler(request)

    async def awrap_tool_call(self, request, handler):
        rejected = self._check(request, "async")
        if rejected is not None:
            return rejected
        return await handler(request)

    def snapshot(self) -> list[dict]:
        return list(self.intercepted)


def _tagged_cls(tag: str):
    safe = "".join(c if c.isalnum() else "_" for c in tag)
    return type(f"ToolPolicyMiddleware_{safe}", (ToolPolicyMiddleware,), {})


def parent_policy(tag: str = "parent", *, budget=None, deadline=None,
                   allowed_tools=None) -> ToolPolicyMiddleware:
    """父层策略：task 三名硬名单+三能力入口配额；工具显式白名单（默认=框架虚拟面）。"""
    return _tagged_cls(tag)(allowed_task_targets=SUPERVISOR_TASK_TARGETS,
                             tag=tag,
                             allowed_tools=tuple(FRAMEWORK_DEFAULT_TOOLS)
                             if allowed_tools is None else allowed_tools,
                             budget=budget, deadline=deadline,
                             capability_for_task=TASK_TARGET_CAPABILITY)


def child_policy(tag: str = "child", *, budget=None, deadline=None,
                  allowed_tools=None) -> ToolPolicyMiddleware:
    """子层策略：targets=() 禁扩散；显式白名单（框架虚拟面+自身工具由调用方合并）。"""
    return _tagged_cls(tag)(allowed_task_targets=(), tag=tag,
                             allowed_tools=allowed_tools,
                             budget=budget, deadline=deadline,
                             capability_for_task={})
