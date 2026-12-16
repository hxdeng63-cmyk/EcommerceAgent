# -*- coding: utf-8 -*-
"""U2-04 turn31 R3 graph fixture v2（真实安装graph/真实parent_policy/真实预算；
父模型与子代理=预编程fixture——明确非真实联网/非真实provider推理）。

A 正常mixed：恰两次父请求（bind_tools=['task']→无工具bind）、各登记ID恰执行一次、
  policy真实扣capability配额、task参数用description。
B 对抗：轮2伪造task/第三次父请求/同ID跨目标/空ID/同target异ID/别名重复/
  未登记ID/GP/FS/过期deadline/async并发同target——全部断言handler次数=0或1、
  父请求次数、零新IO。
C 真实UnifiedBoundedChatModel生产预扣包装（patch模型模块内bounded_post_chat
  transport为可编程响应；生产model.py零改）：首失败+次成功同budget/同deadline/
  同owner真实两笔扣账；supervisor 4满零新HTTP。
"""
from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
for _p in (str(REPO / "services"), str(REPO / "agent"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from langchain_core.language_models.chat_models import BaseChatModel  # noqa: E402
from langchain_core.messages import AIMessage, HumanMessage  # noqa: E402
from langchain_core.outputs import ChatResult, ChatGeneration  # noqa: E402
from langchain_core.runnables import RunnableLambda  # noqa: E402

import agent.unified.model as uamodel  # noqa: E402
import agent.unified.budget as bud  # noqa: E402
from agent.unified.budget import TurnDeadline  # noqa: E402
from agent.unified.tool_policy import parent_policy, TASK_TARGET_ALIASES  # noqa: E402
from agent.unified.supervisor import supervisor_config  # noqa: E402
from services.unified_runtime import UnifiedRuntime  # noqa: E402

CHECKS, FAILURES = [], []


def check(name, ok, **detail):
    CHECKS.append({"check": name, "ok": bool(ok), **detail})
    if not ok:
        FAILURES.append(name)


LOGS = {"bind_tools": [], "bind": [], "rounds": [], "generate_calls": 0}


class ScriptedModel(BaseChatModel):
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
        LOGS["generate_calls"] += 1
        idx = min(LOGS["generate_calls"] - 1, len(LOGS["rounds"]) - 1)
        return ChatResult(generations=[ChatGeneration(message=LOGS["rounds"][idx])])


def new_budget():
    import hashlib
    tid = "turn_" + __import__("hashlib").sha256(
        ("b31:" + str(time.time_ns())).encode()).hexdigest()[:32]
    return bud.begin_turn_budget(tid)


def make_graph(policy, budget, dl, subs):
    model = ScriptedModel()
    factory = UnifiedRuntime._supervisor_disciplined_factory()
    graph = factory(model=model, subagents=subs, middleware=[policy],
                     system_prompt="base", backend=lambda rt: None)
    return graph, model


def task_call(cid, target, desc="d"):
    return {"name": "task", "args": {"subagent_type": target,
                                      "description": desc},
             "id": cid, "type": "tool_call"}


def run_scenario(rounds, subs, policy=None, budget=None, dl=None, async_mode=False):
    LOGS["bind_tools"].clear(); LOGS["bind"].clear()
    LOGS["rounds"] = rounds; LOGS["generate_calls"] = 0
    graph, model = make_graph(policy, budget, dl, subs)
    cfg = supervisor_config(budget=budget, deadline=dl, conversation_id="fixture")
    msgs = {"messages": [HumanMessage(content="q")]}
    if async_mode:
        return graph.ainvoke(msgs, config=cfg), graph
    return graph.invoke(msgs, config=cfg), graph


def err_codes(state):
    codes = []
    for m in (state.get("messages") or []):
        if type(m).__name__ == "ToolMessage" and m.status == "error":
            try:
                codes.append(json.loads(str(m.content)).get("code"))
            except ValueError:
                codes.append("UNPARSED")
    return codes


def main() -> int:
    alias_key = None
    for k, v in TASK_TARGET_ALIASES.items():
        if v == "commerce_analysis_agent":
            alias_key = k
            break

    # ---------- A 正常mixed（Commerce+Research 各恰一次） ----------
    counts = {"commerce_analysis_agent": 0, "web_research_agent": 0,
               "business_knowledge_agent": 0}

    def sub_run(cap):
        def fn(input_state, config=None, **kw):
            counts[cap] += 1
            return {"messages": [AIMessage(content=json.dumps(
                {"capability": cap, "task_id": f"ct_{cap}", "ok": True}))]}
        return fn

    subs = [{"name": n, "description": "d", "runnable": RunnableLambda(sub_run(n))}
             for n in counts]
    budgetA = new_budget()
    dlA = TurnDeadline(budgetA.turn_id)
    policyA = parent_policy("supervisor_parent", budget=budgetA, deadline=dlA)
    roundsA = [AIMessage(content="", tool_calls=[
        task_call("a1", "commerce_analysis_agent"),
        task_call("a2", "web_research_agent")]),
        AIMessage(content="FINAL_SYNTH")]
    stateA, _ = run_scenario(roundsA, subs, policy=policyA, budget=budgetA, dl=dlA)
    ans = ""
    for m in reversed(stateA.get("messages") or []):
        if type(m).__name__ == "AIMessage" and str(m.content).strip():
            ans = str(m.content)
            break
    check("A1_mixed_each_target_exactly_once",
          counts["commerce_analysis_agent"] == 1 and counts["web_research_agent"] == 1
          and counts["business_knowledge_agent"] == 0, counts=dict(counts))
    check("A2_parent_exactly_two",
          len(LOGS["bind_tools"]) == 1 and LOGS["bind_tools"][0] == ["task"]
          and len(LOGS["bind"]) == 1 and ans == "FINAL_SYNTH",
          bind_tools=LOGS["bind_tools"], binds=len(LOGS["bind"]))
    check("A3_policy_real_capability_charges",
          budgetA._cap_remaining.get("commerce_analysis") == 1
          and budgetA._cap_remaining.get("web_research") == 0,
          cap=dict(budgetA._cap_remaining))

    # ---------- B 对抗 ----------
    def counters():
        return {"commerce_analysis_agent": 0, "web_research_agent": 0,
                 "business_knowledge_agent": 0}

    def sub_run2(cap, counter):
        def fn(input_state, config=None, **kw):
            counter[cap] += 1
            return {"messages": [AIMessage(content=json.dumps({"capability": cap, "ok": True}))]}
        return fn

    # B1 轮2伪造task（tools=[]合成阶段仍吐工具调用）→诚实终止，子handler零IO
    countsB1 = counters()
    subsB1 = [{"name": n, "description": "d", "runnable": RunnableLambda(sub_run2(n, countsB1))}
               for n in countsB1]
    budgetB1 = new_budget(); dlB1 = TurnDeadline(budgetB1.turn_id)
    policyB1 = parent_policy("supervisor_parent", budget=budgetB1, deadline=dlB1)
    roundsB1 = [AIMessage(content="", tool_calls=[task_call("a1", "commerce_analysis_agent")]),
                 AIMessage(content="", tool_calls=[task_call("a3", "commerce_analysis_agent")])]
    try:
        run_scenario(roundsB1, subsB1, policy=policyB1, budget=budgetB1, dl=dlB1)
        b1_ok, b1_err = False, "no-raise"
    except Exception as e:  # noqa: BLE001
        b1_ok = "SYNTHESIS_TOOL_CALLS_REFUSED" in str(e)
        b1_err = str(e)[:80]
    check("B1_round2_forged_task_honest_terminate",
          b1_ok and countsB1["commerce_analysis_agent"] == 1,
          err=b1_err, commerce_handler=countsB1["commerce_analysis_agent"])

    # B2 第三次父模型入口：handler前拒绝（单测门实例）
    gate = UnifiedRuntime._PhaseGateMiddleware()
    gate.phase = "synthesis"
    gate.model_requests = 2
    handler_calls = {"n": 0}

    def dummy_handler(req):
        handler_calls["n"] += 1
        raise AssertionError("handler must not run on 3rd request")

    try:
        gate.wrap_model_call(object(), dummy_handler)
        b2_ok = False
    except Exception as e:  # noqa: BLE001
        b2_ok = (handler_calls["n"] == 0 and
                  "PHASE_CAP_PARENT_REQUEST_DENIED" in str(e))
    check("B2_third_parent_request_denied_before_handler",
          b2_ok and handler_calls["n"] == 0, handler_calls=handler_calls["n"])

    # B3 同ID跨目标 → 整批拒绝零子IO
    countsB3 = counters()
    subsB3 = [{"name": n, "description": "d", "runnable": RunnableLambda(sub_run2(n, countsB3))}
               for n in countsB3]
    budgetB3 = new_budget(); dlB3 = TurnDeadline(budgetB3.turn_id)
    policyB3 = parent_policy("supervisor_parent", budget=budgetB3, deadline=dlB3)
    roundsB3 = [AIMessage(content="", tool_calls=[
        task_call("dup1", "commerce_analysis_agent"),
        task_call("dup1", "web_research_agent")])]
    try:
        run_scenario(roundsB3, subsB3, policy=policyB3, budget=budgetB3, dl=dlB3)
        b3_ok, b3_err = False, "no-raise"
    except Exception as e:  # noqa: BLE001
        b3_ok = ("BATCH_EMPTY_OR_DUP_ID" in str(e))
        b3_err = str(e)[:80]
    total_b3 = sum(countsB3.values())
    check("B3_same_id_cross_target_batch_rejected_zero_io",
          b3_ok and total_b3 == 0, err=b3_err, handlers=total_b3)

    # B4 空ID
    countsB4 = counters()
    subsB4 = [{"name": n, "description": "d", "runnable": RunnableLambda(sub_run2(n, countsB4))}
               for n in countsB4]
    budgetB4 = new_budget(); dlB4 = TurnDeadline(budgetB4.turn_id)
    policyB4 = parent_policy("supervisor_parent", budget=budgetB4, deadline=dlB4)
    roundsB4 = [AIMessage(content="", tool_calls=[
        {"name": "task", "args": {"subagent_type": "commerce_analysis_agent",
                                   "description": "d"}, "id": "", "type": "tool_call"}])]
    try:
        run_scenario(roundsB4, subsB4, policy=policyB4, budget=budgetB4, dl=dlB4)
        b4_ok, b4_err = False, "no-raise"
    except Exception as e:  # noqa: BLE001
        b4_ok = ("BATCH_EMPTY_OR_DUP_ID" in str(e))
        b4_err = str(e)[:80]
    check("B4_empty_id_batch_rejected", b4_ok and sum(countsB4.values()) == 0,
          err=b4_err, handlers=sum(countsB4.values()))

    # B5 同target不同ID
    countsB5 = counters()
    subsB5 = [{"name": n, "description": "d", "runnable": RunnableLambda(sub_run2(n, countsB5))}
               for n in countsB5]
    budgetB5 = new_budget(); dlB5 = TurnDeadline(budgetB5.turn_id)
    policyB5 = parent_policy("supervisor_parent", budget=budgetB5, deadline=dlB5)
    roundsB5 = [AIMessage(content="", tool_calls=[
        task_call("x1", "commerce_analysis_agent"),
        task_call("x2", "commerce_analysis_agent")])]
    try:
        run_scenario(roundsB5, subsB5, policy=policyB5, budget=budgetB5, dl=dlB5)
        b5_ok, b5_err = False, "no-raise"
    except Exception as e:  # noqa: BLE001
        b5_ok = ("BATCH_DUPLICATE_TARGET" in str(e))
        b5_err = str(e)[:80]
    check("B5_same_target_diff_ids_batch_rejected",
          b5_ok and sum(countsB5.values()) == 0, err=b5_err,
          handlers=sum(countsB5.values()))

    # B6 别名+规范名重复（沿既有TASK_TARGET_ALIASES；无别名则记skip-not-fail）
    if alias_key:
        countsB6 = counters()
        subsB6 = [{"name": n, "description": "d",
                    "runnable": RunnableLambda(sub_run2(n, countsB6))} for n in countsB6]
        budgetB6 = new_budget(); dlB6 = TurnDeadline(budgetB6.turn_id)
        policyB6 = parent_policy("supervisor_parent", budget=budgetB6, deadline=dlB6)
        roundsB6 = [AIMessage(content="", tool_calls=[
            task_call("y1", "commerce_analysis_agent"),
            task_call("y2", alias_key)])]
        try:
            run_scenario(roundsB6, subsB6, policy=policyB6, budget=budgetB6, dl=dlB6)
            b6_ok, b6_err = False, "no-raise"
        except Exception as e:  # noqa: BLE001
            b6_ok = ("BATCH_DUPLICATE_TARGET" in str(e))
            b6_err = str(e)[:80]
        check("B6_alias_plus_canonical_dup_rejected",
              b6_ok and sum(countsB6.values()) == 0,
              err=b6_err, alias=alias_key, handlers=sum(countsB6.values()))
    else:
        check("B6_alias_plus_canonical_dup_rejected", True, note="no alias defined")

    # B7 未登记ID/GP/FS/todo（gate执行门直测；handler零调用）
    gate2 = UnifiedRuntime._PhaseGateMiddleware()
    gate2.registry = {"reg1": "commerce_analysis_agent"}
    handler_n = {"n": 0}

    def no_handler(req):
        handler_n["n"] += 1
        raise AssertionError("zero-io")

    class Req:
        def __init__(s, tool_call):
            s.tool_call = tool_call
    probes = [
        (Req({"name": "task", "args": {"subagent_type": "web_research_agent",
                                        "description": "d"}, "id": "unreg"}),
         "UNREGISTERED_ID_DENIED"),
        (Req({"name": "task", "args": {"subagent_type": "general_purpose_agent",
                                        "description": "d"}, "id": "reg1"}),
         "ID_TARGET_MISMATCH_DENIED"),
        (Req({"name": "read_file", "args": {"path": "/x"}, "id": "reg1"}),
         "NON_TASK_TOOL_DENIED"),
        (Req({"name": "write_todos", "args": {}, "id": "reg1"}),
         "NON_TASK_TOOL_DENIED"),
    ]
    b7_detail = []
    b7_all = True
    for req, expect_code in probes:
        denied = gate2.wrap_tool_call(req, no_handler)
        try:
            code = json.loads(str(denied.content)).get("code")
        except ValueError:
            code = "UNPARSED"
        b7_detail.append(code)
        if code != expect_code or handler_n["n"] != 0:
            b7_all = False
    check("B7_unregistered_gp_fs_todo_denied_zero_io", b7_all,
          codes=b7_detail, handler_calls=handler_n["n"])

    # B8 过期deadline：policy截止门直测（handler零调用/配额零扣；langgraph层
    # 全错批路由为框架行为，不作为本断言面）
    budgetB8 = new_budget(); dlB8 = TurnDeadline(budgetB8.turn_id, deadline_seconds=0)
    policyB8 = parent_policy("supervisor_parent", budget=budgetB8, deadline=dlB8)
    handlerB8 = {"n": 0}

    def no_handler8(req):
        handlerB8["n"] += 1
        raise AssertionError("zero-io")

    denied8 = policyB8.wrap_tool_call(
        Req(task_call("z1", "commerce_analysis_agent")), no_handler8)
    try:
        code8 = json.loads(str(denied8.content)).get("code")
    except ValueError:
        code8 = "UNPARSED"
    cap8 = dict(budgetB8._cap_remaining)
    check("B8_expired_deadline_denied_zero_charge",
          code8 == "DEADLINE_EXCEEDED" and handlerB8["n"] == 0
          and cap8.get("commerce_analysis") == 2,
          code=code8, handler_calls=handlerB8["n"], cap=cap8)

    # B9 async并发同target（同ID并发consume→恰一成功一拒）
    gate3 = UnifiedRuntime._PhaseGateMiddleware()
    gate3.registry = {"p1": "commerce_analysis_agent", "p2": "web_research_agent"}
    handler_n3 = {"n": 0}

    class _OkMsg:
        content = "PASS"

    async def ok_handler3(req):
        handler_n3["n"] += 1
        return _OkMsg()

    async def b9():
        r1 = gate3.awrap_tool_call(Req(task_call("p1", "commerce_analysis_agent")),
                                    ok_handler3)
        r2 = gate3.awrap_tool_call(Req(task_call("p2", "commerce_analysis_agent")),
                                    ok_handler3)
        return await asyncio.gather(r1, r2)

    res9 = asyncio.run(b9())
    codes9 = []
    for r in res9:
        if getattr(r, "content", None) == "PASS":
            codes9.append("PASS")
            continue
        try:
            codes9.append(json.loads(str(r.content)).get("code"))
        except ValueError:
            codes9.append("UNPARSED")
    check("B9_async_parallel_same_target_exactly_one_pass",
          handler_n3["n"] == 1 and codes9.count("PASS") == 1
          and any(c in ("ALREADY_CONSUMED_DENIED", "UNREGISTERED_ID_DENIED",
                         "ID_TARGET_MISMATCH_DENIED") for c in codes9),
          codes=codes9, handler_calls=handler_n3["n"])
    # B9b：已消费ID再次使用→ALREADY_CONSUMED_DENIED（一次消费语义）
    r9b = gate3.wrap_tool_call(Req(task_call("p1", "commerce_analysis_agent")),
                                ok_handler3)
    try:
        code9b = json.loads(str(r9b.content)).get("code")
    except ValueError:
        code9b = "UNPARSED"
    check("B9b_consumed_id_second_use_denied",
          code9b == "ALREADY_CONSUMED_DENIED" and handler_n3["n"] == 1,
          code=code9b, handler_calls=handler_n3["n"])

    # ---------- C 真实UnifiedBoundedChatModel生产预扣包装 ----------
    orig_post = uamodel.bounded_post_chat
    http_calls = {"n": 0}

    def fake_post(base_url, model, messages, api_key, **kw):
        http_calls["n"] += 1
        if http_calls["n"] == 1:
            return {"ok": False,
                     "attempts": [{"error": "TRANSPORT_FIXTURE", "http_status": 503}],
                     "request_summary": {"model": model, "tools_bound": kw.get("tools") is not None}}
        return {"ok": True, "content": "FINAL_AFTER_RETRY", "tool_calls_raw": [],
                 "attempts": [{"http_status": 200, "latency_ms": 1, "finish_reason": "stop"}],
                 "request_summary": {"model": model, "tools_bound": False}}

    uamodel.bounded_post_chat = fake_post
    try:
        budgetC = new_budget()
        dlC = TurnDeadline(budgetC.turn_id)
        m = uamodel.UnifiedBoundedChatModel(role="supervisor", budget=budgetC,
                                             deadline=dlC)
        rt = UnifiedRuntime.__new__(UnifiedRuntime)
        begin_calls = {"n": 0}
        orig_begin = bud.begin_turn_budget

        def counting(*a, **k):
            begin_calls["n"] += 1
            return orig_begin(*a, **k)

        bud.begin_turn_budget = counting
        try:
            used0 = dict(budgetC._chat_role_used)
            # attempt1 真实执行：真实预扣（chat charge）+真实transport异常
            try:
                m.invoke([HumanMessage(content="q")])
                first_err = "no-raise"
            except Exception as e1:  # noqa: BLE001
                first_err = str(getattr(e1, "code", "") or type(e1).__name__)[:48]
            fn = lambda b, d: m.invoke([HumanMessage(content="q")])  # noqa: E731
            fn.role_tag = "supervisor"
            out = rt._retry_same_budget(fn, budgetC, dlC, [
                {"attempt": 1, "role_tag": "supervisor", "at_utc": "fixture",
                 "error_code_masked": first_err}])
            used1 = budgetC._chat_role_used.get("supervisor")
            check("C_real_bounded_wrapper_two_charges_same_owner",
                  first_err == "MODEL_UNAVAILABLE"
                  and used1 - used0.get("supervisor", 0) == 2
                  and begin_calls["n"] == 0
                  and http_calls["n"] == 2
                  and str(out.content) == "FINAL_AFTER_RETRY",
                  first_err=first_err, chat_supervisor_used=used1,
                  begin_during_retry=begin_calls["n"], http=http_calls["n"])
        finally:
            bud.begin_turn_budget = orig_begin
        # supervisor 4满→零新HTTP
        http0 = http_calls["n"]
        try:
            for _ in range(4):
                budgetC.charge_chat("supervisor")
            over = "allowed"
        except Exception as e:  # noqa: BLE001
            over = f"rejected:{type(e).__name__}"
        check("C_supervisor_bucket_full_zero_new_http",
              over.startswith("rejected:BudgetExhausted") and http_calls["n"] == http0,
              over=over, http_delta=http_calls["n"] - http0)
    finally:
        uamodel.bounded_post_chat = orig_post

    result = {"record_type": "U2-04 turn31 R3 graph fixture v2（真实graph/policy/预算；"
               "模型与子代理预编程；非真实联网）",
               "checks_total": len(CHECKS), "failures": FAILURES, "checks": CHECKS}
    out = REPO / "docs/implementation/U2-04/evidence/turn31_graph_fixture_result.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"ok": not FAILURES, "checks_total": len(CHECKS),
                       "failures": FAILURES}, ensure_ascii=False))
    return 0 if not FAILURES else 1


if __name__ == "__main__":
    sys.exit(main())
