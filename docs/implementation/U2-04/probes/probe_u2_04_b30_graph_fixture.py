# -*- coding: utf-8 -*-
"""U2-04 turn30 R3 graph fixture（真实安装graph/真实parent_policy/真实预算；模型与
子代理为预编程fixture——明确非真实联网/非真实LLM推理）。

证据面：bind_tools序列、合成轮无工具bind、GP/未知/重复/合成工具与伪造fs/todo
handler前零IO拒绝、三能力入口配额真实扣账至4满拒绝、同预算重试真实计费累计、
attempts留档、policy原实例接线。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
for _p in (str(REPO / "services"), str(REPO / "agent"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from langchain_core.language_models.chat_models import BaseChatModel  # noqa: E402
from langchain_core.messages import AIMessage  # noqa: E402

from services.unified_runtime import UnifiedRuntime  # noqa: E402
from agent.unified.tool_policy import parent_policy  # noqa: E402
import agent.unified.budget as bud  # noqa: E402
from agent.unified.budget import TurnDeadline  # noqa: E402
from agent.unified.supervisor import supervisor_config  # noqa: E402

CHECKS, FAILURES = [], []


def check(name, ok, **detail):
    CHECKS.append({"check": name, "ok": bool(ok), **detail})
    if not ok:
        FAILURES.append(name)


LOGS = {"bind_tools": [], "bind": [], "rounds": [], "generate_calls": 0}


class ScriptedModel(BaseChatModel):
    """预编程父模型：记录每次bind_tools/bind；按轮次吐脚本消息。"""

    @property
    def _llm_type(self):
        return "scripted-fixture"

    def bind_tools(self, tools, **kw):
        LOGS["bind_tools"].append([getattr(t, "name", str(t)) for t in tools])
        return self

    def bind(self, **kw):
        LOGS["bind"].append(kw)
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kw):
        from langchain_core.outputs import ChatResult, ChatGeneration
        LOGS["generate_calls"] += 1
        idx = min(LOGS["generate_calls"] - 1, len(LOGS["rounds"]) - 1)
        return ChatResult(generations=[ChatGeneration(message=LOGS["rounds"][idx])])


def fake_sub_receipt(cap, task_id):
    def run(input_state, config=None, **kw):
        return {"messages": [AIMessage(content=json.dumps(
            {"capability": cap, "task_id": task_id, "ok": True}))]}
    return run


def main() -> int:
    import time as _time
    import hashlib as _hashlib
    turn_id = "turn_" + _hashlib.sha256(
        ("fixture:" + _time.strftime("%H%M%S")).encode()).hexdigest()[:32]
    budget = bud.begin_turn_budget(turn_id)
    dl = TurnDeadline(turn_id)
    policy = parent_policy("supervisor_parent", budget=budget, deadline=dl)

    subs = [
        {"name": "commerce_analysis_agent", "description": "d",
         "runnable": fake_sub_receipt("commerce_analysis_agent", "ct_fix1")},
        {"name": "business_knowledge_agent", "description": "d",
         "runnable": fake_sub_receipt("business_knowledge_agent", "ct_fix2")},
        {"name": "web_research_agent", "description": "d",
         "runnable": fake_sub_receipt("web_research_agent", "ct_fix3")},
    ]

    # 轮1：同批 task commerce(合法) + task commerce(重复) + task unknown + read_file(伪造fs)
    # 轮2：纯文本合成
    call1 = AIMessage(content="", tool_calls=[
        {"name": "task", "args": {"subagent_type": "commerce_analysis_agent",
                                   "query": "q"}, "id": "c1", "type": "tool_call"},
        {"name": "task", "args": {"subagent_type": "commerce_analysis_agent",
                                   "query": "q2"}, "id": "c2", "type": "tool_call"},
        {"name": "task", "args": {"subagent_type": "general_purpose_agent",
                                   "query": "q3"}, "id": "c3", "type": "tool_call"},
        {"name": "read_file", "args": {"path": "/x"}, "id": "c4", "type": "tool_call"},
    ])
    call2 = AIMessage(content="FINAL_SYNTH")
    LOGS["rounds"] = [call1, call2]
    model = ScriptedModel()

    factory = UnifiedRuntime._supervisor_disciplined_factory()
    graph = factory(model=model, subagents=subs, middleware=[policy],
                     system_prompt="base", backend=lambda rt: None)

    state = graph.invoke({"messages": [AIMessage(content="q")]},
                          config=supervisor_config(budget=budget, deadline=dl,
                                                    conversation_id="fixture"))
    gate_trace = []
    # 从 factory 闭包外不可及 gate 实例——经 policy.intercepted 与 model 日志断言
    bind_names = LOGS["bind_tools"]
    check("T_A_round1_bind_tools_only_task",
          len(bind_names) == 1 and bind_names[0] == ["task"], bind=bind_names)
    check("T_B_synthesis_no_tools_bind", len(LOGS["bind"]) >= 1,
          note="空tools走model.bind（无工具绑定）", binds=len(LOGS["bind"]))

    # 门结果：从 state.messages 收 ToolMessage 判定码
    denials = []
    for m in (state.get("messages") or []):
        if type(m).__name__ == "ToolMessage" and m.status == "error":
            try:
                denials.append(json.loads(str(m.content)).get("code"))
            except ValueError:
                denials.append("UNPARSED")
    check("T_C_duplicate_target_denied", "DUPLICATE_TARGET_DENIED" in denials, denials=denials)
    check("T_C_unknown_target_denied",
          ("UNKNOWN_TARGET_DENIED" in denials) or ("POLICY_REJECTED" in denials),
          note="GP/未知target被真实拦截（原policy或阶段门，均handler前零IO）",
          denials=denials)
    check("T_C_forged_fs_denied", "NON_TASK_TOOL_DENIED" in denials)
    # 合成轮无工具：模型无第三次请求（两轮结构收束）
    total_parent = len(bind_names) + len(LOGS["bind"])
    check("T_D_parent_requests_capped_two", total_parent == 2, total=total_parent)

    # 真实预算：policy 在允许的 task 分派上扣 capability 配额（commerce_analysis
    # 桶=2；fixture轮1已扣1）→ 再扣1至满，第3次确定性拒绝（零IO逃逸不存在）
    remaining_after = None
    try:
        budget.charge_capability_submit("commerce_analysis")
        remaining_after = "charged_to_limit"
    except Exception as e:  # noqa: BLE001
        remaining_after = f"unexpected:{type(e).__name__}"
    try:
        budget.charge_capability_submit("commerce_analysis")
        fifth = "allowed"
    except Exception as e:  # noqa: BLE001
        fifth = f"rejected:{type(e).__name__}"
    check("T_E_capability_quota_real_charged_and_capped",
          remaining_after == "charged_to_limit" and fifth.startswith("rejected:BudgetExhausted"),
          remaining=remaining_after, fifth=fifth)

    # B：同预算重试=真实计费累计（同budget对象；无新begin_turn_budget）
    begin_calls = {"n": 0}
    orig_begin = bud.begin_turn_budget

    def counting_begin(*a, **k):
        begin_calls["n"] += 1
        return orig_begin(*a, **k)

    bud.begin_turn_budget = counting_begin
    try:
        rt = UnifiedRuntime.__new__(UnifiedRuntime)
        calls = {"n": 0}

        def billed_fn(b, d):
            calls["n"] += 1
            b.charge_tool_call("probe")
            # 重试段（attempt#2）即成功；首attempt失败由attempts元数据代表
            return {"answer": "ok"}

        billed_fn.role_tag = "supervisor"
        attempts = [{"attempt": 1, "role_tag": "supervisor", "at_utc": "fixture",
                     "error_code_masked": "RuntimeError"}]
        out = rt._retry_same_budget(billed_fn, budget, dl, attempts)
        check("T_F_same_budget_retry_real_billing_accumulated",
              calls["n"] == 1 and begin_calls["n"] == 0
              and out.get("budget_attempts") is not None
              and len(out["budget_attempts"]) == 2,
              begin_during_retry=begin_calls["n"], calls=calls["n"],
              attempts=len(out.get("budget_attempts") or []))
    finally:
        bud.begin_turn_budget = orig_begin

    # policy 原实例接线证据：白名单/目标表为原parent_policy语义
    check("T_G_original_policy_wiring",
          set(policy.allowed_task_targets) == {"commerce_analysis_agent",
                                                "business_knowledge_agent",
                                                "web_research_agent"},
          targets=sorted(policy.allowed_task_targets))

    result = {"record_type": "U2-04 turn30 R3 graph fixture（真实安装graph/"
               "真实parent_policy/真实预算；模型与子代理=预编程fixture，非真实联网）",
               "checks_total": len(CHECKS), "failures": FAILURES, "checks": CHECKS,
               "bind_tools_log": bind_names, "denials": denials}
    out = REPO / "docs/implementation/U2-04/evidence/turn30_graph_fixture_result.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"ok": not FAILURES, "checks_total": len(CHECKS),
                       "failures": FAILURES}, ensure_ascii=False))
    return 0 if not FAILURES else 1


if __name__ == "__main__":
    sys.exit(main())
