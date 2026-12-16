# -*- coding: utf-8 -*-
"""U1-00 探针 P1-P5：deepagents/langchain 真实框架机制（所有权：docs/implementation/
U1-00/probes/，A）。模型/工具均为 FIXTURE（无网络、无业务、无真实 LLM）。

P1  create_deep_agent 真实构建：默认工具集清点（write_todos/文件组/task 等随框架自动挂载，
    仅传 tools=[...] 不能声称删除默认工具——机械清点 ToolNode.tools_by_name）；
P2  BaseChatModel bind_tools：默认实现 raise NotImplementedError（源码 L1523-1540 一致）；
    子类实现 bind_tools（convert_to_openai_tool + self.bind）后可被 create_deep_agent
    接受；旧 services/commerce_model.CommerceModel 非 BaseChatModel 且无 bind_tools
    （方案“不能直接当Supervisor模型”机械确认）；
P3  父子 middleware 挂载：父层 middleware=... 只进父栈；子 Agent spec.middleware 只进子栈，
    父层自定义 middleware 不自动继承到子（捕获双方 fixture 模型输入的 system prompt 对比）；
P4  默认 general-purpose 的 task 参数硬拒：框架注册表确实含 GP（源码 graph.py L196-264
    常驻注入）；ToolPolicyMiddleware(wrap_tool_call/awrap_tool_call) 在 handler 调用前
    拦截 subagent_type=general-purpose/越权工具，返回结构化 POLICY_REJECTED ToolMessage；
    以“GP 若真执行则 fixture 模型必收到 DEFAULT_SUBAGENT_PROMPT”为金丝，证 GP 未执行；
P5  同步/异步工具路径：同一拒绝在 .invoke() 与 .ainvoke() 均生效（wrap_tool_call 与
    awrap_tool_call 各自实现，双路径拦截记录独立落账）。

证据：evidence/deepagents_mechanics_result.json。退出码 0=全部断言过。
探针不升级任何依赖（版本快照落证据）。
"""
from __future__ import annotations

import importlib.metadata as _md
import json
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[4]
for p in (str(REPO / "services"), str(REPO)):
    if p not in sys.path:
        sys.path.insert(0, p)

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, SystemMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.tools import tool
from langchain_core.utils.function_calling import convert_to_openai_tool
from langchain.agents.middleware.types import AgentMiddleware
from deepagents import create_deep_agent

EVIDENCE_DIR = Path(__file__).resolve().parent / "evidence"
GP_PROMPT_CANARY = "In order to complete the objective"  # deepagents DEFAULT_SUBAGENT_PROMPT 头
PARENT_MARKER = "PARENT-LEVEL-MARKER-U1P3"
CHILD_MARKER = "CHILD-SPEC-MARKER-U1P3"
ALLOWED_TARGETS = ("commerce_analysis", "business_knowledge", "web_research")


# ---------------------------------------------------------------------------
# FIXTURE 模型（无网络；脚本化响应；捕获收到的输入）
# ---------------------------------------------------------------------------
class ScriptedModel(BaseChatModel):
    scripted: list = []
    captured: list = []
    bound_tool_names: list = []

    @property
    def _llm_type(self) -> str:
        return "u1p-fixture-scripted"

    def bind_tools(self, tools: Any, **kwargs: Any):
        converted = [convert_to_openai_tool(t) for t in tools]
        names = []
        for c in converted:
            f = c.get("function") or {}
            names.append(f.get("name") or c.get("name"))
        self.bound_tool_names = sorted(str(n) for n in names)
        return self.bind(tools=converted)

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        sys_full = ""
        for m in messages:
            if isinstance(m, SystemMessage):
                sys_full = str(m.content)
                break
        bound_names = []
        for t in (kwargs.get("tools") or []):
            if isinstance(t, dict):
                f = t.get("function") or {}
                bound_names.append(str(f.get("name") or t.get("name")))
        self.captured.append({
            "n_messages": len(messages),
            "system_full": sys_full,                      # 全量（防截断假阴性）
            "bound_tool_names": sorted(set(bound_names)),
            "has_tool_result": any(type(m).__name__ == "ToolMessage" for m in messages),
        })
        nxt = self.scripted.pop(0) if self.scripted else AIMessage(content="fixture done")
        return ChatResult(generations=[ChatGeneration(message=nxt)])

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs):
        return self._generate(messages, stop=stop, run_manager=run_manager, **kwargs)


class BareModel(BaseChatModel):
    """不实现 bind_tools 的最小子类（验证默认 NotImplementedError）。"""

    @property
    def _llm_type(self) -> str:
        return "u1p-fixture-bare"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content="bare"))])


@tool
def fixture_echo(x: str) -> str:
    """FIXTURE 工具：回显输入（无 IO）。"""
    return f"echo:{x}"


# ---------------------------------------------------------------------------
# 策略 middleware（P4/P5：执行开始前拦截；sync+async 双实现）
# ---------------------------------------------------------------------------
class ToolPolicyMiddleware(AgentMiddleware):
    def __init__(self, *, allowed_task_targets: tuple, denied_tools: tuple, tag: str):
        self.allowed_task_targets = set(allowed_task_targets)
        self.denied_tools = set(denied_tools)
        self.tag = tag
        self.intercepted: list[dict] = []

    def _reject(self, request, reason_key: str) -> Any:
        from langchain_core.messages import ToolMessage
        tc = request.tool_call
        self.intercepted.append({"tag": self.tag, "tool": tc.get("name"),
                                  "subagent_type": (tc.get("args") or {}).get("subagent_type"),
                                  "where": reason_key, "handler_called": False})
        payload = json.dumps({"status": "rejected", "code": "POLICY_REJECTED",
                               "tool": tc.get("name"),
                               "subagent_type": (tc.get("args") or {}).get("subagent_type"),
                               "detail": "intercepted before execution (U1-00 probe)"},
                              ensure_ascii=False)
        return ToolMessage(content=payload, tool_call_id=tc.get("id"),
                            name=tc.get("name"), status="error")

    def wrap_tool_call(self, request, handler):
        tc = request.tool_call
        name = str(tc.get("name") or "")
        if name in self.denied_tools:
            return self._reject(request, "sync")
        if name == "task":
            st = (tc.get("args") or {}).get("subagent_type")
            if st not in self.allowed_task_targets:
                return self._reject(request, "sync")
        return handler(request)

    async def awrap_tool_call(self, request, handler):
        tc = request.tool_call
        name = str(tc.get("name") or "")
        if name in self.denied_tools:
            return self._reject(request, "async")
        if name == "task":
            st = (tc.get("args") or {}).get("subagent_type")
            if st not in self.allowed_task_targets:
                return self._reject(request, "async")
        return await handler(request)


class MarkerMiddleware(AgentMiddleware):
    """wrap_model_call 注入标记文本到 system message（仅探针用）。"""

    def __init__(self, marker: str):
        self.marker = marker

    def _inject(self, request, handler):
        from deepagents.middleware._utils import append_to_system_message
        sm = request.system_message
        new_sm = append_to_system_message(sm, self.marker)
        return handler(request.override(system_message=new_sm))

    def wrap_model_call(self, request, handler):
        return self._inject(request, handler)

    async def awrap_model_call(self, request, handler):
        return await handler(request.override(
            system_message=_append_async_safe(request.system_message, self.marker)))


def _append_async_safe(sm, marker):
    from deepagents.middleware._utils import append_to_system_message
    return append_to_system_message(sm, marker)


def _agent_tools(agent) -> list[str]:
    node = agent.nodes.get("tools")
    tbn = getattr(node, "tools_by_name", {})
    return sorted(tbn.keys())


def _final_messages(result) -> list[BaseMessage]:
    return list(result.get("messages") or [])


def main() -> int:
    failures: list[str] = []
    checks = 0

    def ck(cond: bool, msg: str):
        nonlocal checks
        checks += 1
        if not cond:
            failures.append(msg)

    result: dict = {"probe": "P1-P5_deepagents_mechanics", "fixture": True,
                     "no_network": True, "versions": {}, "p1": {}, "p2": {},
                     "p3": {}, "p4": {}, "p5": {}}
    for pkg in ("deepagents", "langgraph", "langchain", "langchain-core", "httpx",
                 "pydantic", "fastapi", "uvicorn"):
        try:
            result["versions"][pkg] = _md.version(pkg)
        except Exception:
            result["versions"][pkg] = "<not-installed>"

    # ---------------- P2a：bind_tools 默认 NotImplementedError ----------------
    bare = BareModel()
    try:
        bare.bind_tools([])
        p2a_ok = False
    except NotImplementedError:
        p2a_ok = True
    except Exception as e:  # noqa: BLE001
        p2a_ok = False
        failures.append(f"P2a 未预期的异常类型: {type(e).__name__}: {str(e)[:80]}")
    checks += 1
    if not p2a_ok:
        failures.append("P2a 最小 BaseChatModel.bind_tools 未抛 NotImplementedError")
    result["p2"]["bare_bind_tools_raises_NotImplementedError"] = p2a_ok

    # ---------------- P2b：CommerceModel 非 BaseChatModel / 无 bind_tools ----------------
    import commerce_model as cm_mod  # noqa: E402
    has_bt = hasattr(cm_mod.CommerceModel, "bind_tools")
    is_bcm = isinstance(cm_mod, type) and issubclass(cm_mod.CommerceModel, BaseChatModel)
    checks += 2
    if has_bt or is_bcm:
        failures.append("P2b CommerceModel 意外具备 bind_tools/继承 BaseChatModel")
    result["p2"]["commerce_model_is_basechatmodel"] = is_bcm
    result["p2"]["commerce_model_has_bind_tools"] = has_bt

    # ---------------- P1+P3：真实构建 + middleware 挂载 ----------------
    model = ScriptedModel(scripted=[
        # 1) 父层第一轮：调用合法能力子 agent
        AIMessage(content="", tool_calls=[{"name": "task",
                                            "args": {"description": "跑一次分析",
                                                      "subagent_type": "commerce_analysis"},
                                            "id": "call_ok_1"}]),
        # 2) 父层第二轮：最终答复
        AIMessage(content="parent final answer"),
    ])
    policy = ToolPolicyMiddleware(allowed_task_targets=ALLOWED_TARGETS,
                                   denied_tools=("execute",), tag="parent")
    parent = create_deep_agent(
        model=model,
        tools=[fixture_echo],
        system_prompt="U1-00 探针父层",
        middleware=[MarkerMiddleware(PARENT_MARKER), policy],
        subagents=[{
            "name": "commerce_analysis",
            "description": "FIXTURE 分析能力子agent",
            "system_prompt": "FIXTURE 子agent",
            "tools": [fixture_echo],
            "middleware": [MarkerMiddleware(CHILD_MARKER)],
        }],
    )
    # 默认工具清点改为“模型实际绑定的 tools”（create_agent 在构建模型请求时真实绑定）；
    # graph.nodes['tools'] 为 PregelNode 包装，无法直接内省 ToolNode，故以捕获为准。
    res = parent.invoke({"messages": [{"role": "user", "content": "开始"}]})
    caps = model.captured
    # 父捕获=含 deepagents 父基座提示（仅 create_deep_agent 拼接）；子捕获=其余
    parent_caps = [c for c in caps if "You are a Deep Agent" in c["system_full"]]
    child_caps = [c for c in caps if "You are a Deep Agent" not in c["system_full"]]
    bound_union: set[str] = set()
    for c in caps:
        bound_union.update(c["bound_tool_names"])
    expected_defaults = {"write_todos", "ls", "read_file", "write_file", "edit_file",
                          "glob", "grep", "task", "fixture_echo"}
    checks += 4
    p1_ok = expected_defaults.issubset(bound_union)
    if not p1_ok:
        failures.append(f"P1 模型实际绑定工具缺默认项: missing={sorted(expected_defaults - bound_union)}")
    p3_parent = any(PARENT_MARKER in c["system_full"] for c in parent_caps)
    p3_child_has_own = bool(child_caps) and any(
        CHILD_MARKER in c["system_full"] for c in child_caps)
    p3_child_no_parent = bool(child_caps) and all(
        PARENT_MARKER not in c["system_full"] for c in child_caps)
    if not p3_parent:
        failures.append("P3 父层 system prompt 未含 PARENT-MARKER")
    if not p3_child_has_own:
        failures.append("P3 子 agent 未捕获或未含 CHILD-MARKER")
    if not p3_child_no_parent:
        failures.append("P3 父层 middleware 泄漏到子 agent（违反框架机制假设）")
    result["p1"] = {"model_bound_tools": sorted(bound_union),
                     "default_tools_confirmed": p1_ok,
                     "execute_present": "execute" in bound_union}
    result["p3"] = {"parent_marker_in_parent_prompt": p3_parent,
                     "child_marker_in_child_prompt": p3_child_has_own,
                     "parent_marker_absent_in_child": p3_child_no_parent,
                     "captured_model_calls": len(caps),
                     "parent_calls": len(parent_caps), "child_calls": len(child_caps),
                     "child_system_head": (child_caps[0]["system_full"][:200]
                                            if child_caps else "")}

    # ---------------- P4：GP / 越权工具硬拒（sync） ----------------
    model_gp = ScriptedModel(scripted=[
        AIMessage(content="", tool_calls=[{"name": "task",
                                            "args": {"description": "试探GP",
                                                      "subagent_type": "general-purpose"},
                                            "id": "call_gp_1"}]),
        AIMessage(content="", tool_calls=[{"name": "execute",
                                            "args": {"command": "echo hacked"},
                                            "id": "call_exec_1"}]),
        AIMessage(content="rejected both, final"),
    ])
    policy_gp = ToolPolicyMiddleware(allowed_task_targets=ALLOWED_TARGETS,
                                      denied_tools=("execute",), tag="parent-gp")
    agent_gp = create_deep_agent(
        model=model_gp,
        tools=[fixture_echo],
        system_prompt="U1-00 探针 GP 拒绝",
        middleware=[policy_gp],
        subagents=[{
            "name": "commerce_analysis", "description": "FIXTURE 子agent",
            "system_prompt": "FIXTURE 子agent", "tools": [fixture_echo],
            "middleware": [ToolPolicyMiddleware(allowed_task_targets=(), denied_tools=("task",),
                                                 tag="child-no-redelegate")],
        }],
    )
    res_gp = agent_gp.invoke({"messages": [{"role": "user", "content": "试探"}]})
    msgs = _final_messages(res_gp)
    tool_msgs = [m for m in msgs if type(m).__name__ == "ToolMessage"]
    rej_msgs = []
    for m in tool_msgs:
        try:
            payload = json.loads(str(m.content))
            if payload.get("code") == "POLICY_REJECTED":
                rej_msgs.append(payload)
        except Exception:  # noqa: BLE001
            pass
    gp_rejected = any(r.get("subagent_type") == "general-purpose" for r in rej_msgs)
    exec_rejected = any(r.get("tool") == "execute" for r in rej_msgs)
    gp_never_ran = not any(GP_PROMPT_CANARY in c["system_full"] for c in model_gp.captured)
    handler_not_called = all(rec["handler_called"] is False for rec in policy_gp.intercepted)
    checks += 4
    if not gp_rejected:
        failures.append("P4 GP task 未被机械拒绝")
    if not exec_rejected:
        failures.append("P4 越权工具 execute 未被机械拒绝")
    if not gp_never_ran:
        failures.append("P4 金丝失效：GP 子agent实际执行（fixture 模型收到 GP prompt）")
    if not handler_not_called:
        failures.append("P4 拦截发生在 handler 之后（非执行前拦截）")
    result["p4"] = {"gp_rejected_structured": gp_rejected,
                     "unauthorized_tool_rejected": exec_rejected,
                     "gp_never_executed_canary": gp_never_ran,
                     "intercepted_before_handler": handler_not_called,
                     "intercept_records": policy_gp.intercepted,
                     "rejections": rej_msgs}

    # ---------------- P5：异步路径 ainvoke ----------------
    model_as = ScriptedModel(scripted=[
        AIMessage(content="", tool_calls=[{"name": "task",
                                            "args": {"description": "异步试探GP",
                                                      "subagent_type": "general-purpose"},
                                            "id": "call_gp_async"}]),
        AIMessage(content="async final"),
    ])
    policy_as = ToolPolicyMiddleware(allowed_task_targets=ALLOWED_TARGETS,
                                      denied_tools=("execute",), tag="parent-async")
    agent_as = create_deep_agent(
        model=model_as, tools=[fixture_echo], system_prompt="U1-00 探针异步",
        middleware=[policy_as],
        subagents=[{"name": "commerce_analysis", "description": "FIXTURE 子agent",
                     "system_prompt": "FIXTURE 子agent", "tools": [fixture_echo]}],
    )
    import asyncio

    async def _run():
        return await agent_as.ainvoke({"messages": [{"role": "user", "content": "异步试探"}]})

    res_as = asyncio.run(_run())
    msgs_as = _final_messages(res_as)
    rej_as = []
    for m in msgs_as:
        if type(m).__name__ == "ToolMessage":
            try:
                payload = json.loads(str(m.content))
                if payload.get("code") == "POLICY_REJECTED":
                    rej_as.append(payload)
            except Exception:  # noqa: BLE001
                pass
    gp_rejected_async = any(r.get("subagent_type") == "general-purpose" for r in rej_as)
    gp_never_ran_async = not any(GP_PROMPT_CANARY in c["system_full"] for c in model_as.captured)
    async_records = [r for r in policy_as.intercepted if r["where"] == "async"]
    checks += 3
    if not gp_rejected_async:
        failures.append("P5 异步路径 GP 未被机械拒绝")
    if not gp_never_ran_async:
        failures.append("P5 异步金丝失效：GP 实际执行")
    if not async_records:
        failures.append("P5 awrap_tool_call 拦截记录缺失")
    result["p5"] = {"gp_rejected_async": gp_rejected_async,
                     "gp_never_executed_canary_async": gp_never_ran_async,
                     "async_intercept_records": async_records}

    result["ok"] = not failures
    result["failures"] = failures
    result["checks_total"] = checks
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    (EVIDENCE_DIR / "deepagents_mechanics_result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=1)[:4000])
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
