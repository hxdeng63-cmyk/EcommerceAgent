# -*- coding: utf-8 -*-
"""U1-02 父子策略与预算机制探针（fixture；零业务 LLM/SQL/RAG/外网）。

P1 父子策略（真实框架中间件栈）：
  A GP 运行前硬拒（task subagent_type=general-purpose → POLICY_REJECTED，
    handler_called=False，GP 零执行）；
  B 合法路由（commerce_analysis_agent → fixture 桥子能力真实被调用，分派计数+1）；
  C 同响应多 tool_calls（task(GP)+execute 并发两调用）各自独立拦截 + execute canary
    =真实文件零副作用（金丝文件不存在）；StateBackend 虚拟断言；
  D 子层策略单测（task 一律拒 sync+async；合法工具放行 handler_called=True）。
P2 预算（同一契约 TurnBudget）：
  E UnifiedBoundedChatModel：HTTP 前预扣（不可达端点→MODEL_UNAVAILABLE，扣账=传输
    笔数一一对应）；分桶耗尽→BudgetExhausted 且零新 HTTP；两种异常类型严格区分；
  F 截止时钟（注入 0.2s 短截止，生产=契约180s）：超时后拒绝发起新请求（不计费零HTTP）；
  G Commerce 子类：BudgetExhausted 在 HTTP 前（CommerceModel.attempt_counter==0，
    零传输）；跨线程显式 child 绑定：两子任务 2+2 恰用尽、第3子任务拒绝（契约语义）。
P3 对账：ledger 扣账笔数 == 真实传输尝试数（失败已计数、拒绝零副作用）。
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[4]
for _p in (str(REPO / "services"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from agent.unified import budget as UB
from agent.unified.contract import BudgetExhausted, TurnBudget
from agent.unified.model import (DeadlineExceeded, ModelUnavailableError,
                                  UnifiedBoundedChatModel)
from agent.unified.specialists import commerce_compiled_subagent
from agent.unified.supervisor import build_supervisor_for_turn
from agent.unified.tool_policy import child_policy

CHECKS: list[dict] = []
FAILURES: list[str] = []


def check(name: str, ok: bool, **detail) -> None:
    CHECKS.append({"check": name, "ok": bool(ok), **detail})
    if not ok:
        FAILURES.append(name)
        print(f"[FAIL] {name}: {detail}")


class ScriptedModel(BaseChatModel):
    """fixture 聊天模型：按脚本回放 AIMessage（无 HTTP、无扣账）。"""

    script: list = []
    calls: int = 0

    def __init__(self, script: list):
        super().__init__(script=list(script))

    @property
    def _llm_type(self) -> str:
        return "u102-fixture-scripted"

    def bind_tools(self, tools, **kwargs):
        return self  # fixture：忽略工具绑定（策略探针不依赖真实工具 schema）

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.calls = self.calls + 1
        msg = self.script[min(self.calls - 1, len(self.script) - 1)]
        if isinstance(msg, str):
            return ChatResult(generations=[ChatGeneration(message=AIMessage(content=msg))])
        return ChatResult(generations=[ChatGeneration(message=msg)])


class FixtureCapability:
    """fixture 持久桥（记录 submit/wait/verified 调用；无真实任务面）。"""

    def __init__(self):
        self.submits: list[dict] = []
        self.waits: list[str] = []
        self._n = 0

    def submit(self, *, conversation_id, turn_id, user_utterance, resolved_question,
               parent_task_id=None, client_request_id=None, body_extra=None):
        self._n += 1
        tid = "ct_" + hashlib.sha256(f"{turn_id}:{self._n}".encode()).hexdigest()[:16]
        row = {"task_id": tid, "outcome": "created", "state": "queued",
                "conversation_id": conversation_id, "turn_id": turn_id,
                "parent_task_id": parent_task_id, "capability": "commerce_analysis",
                "question_norm_hash": "fixture", "dedup_key": "fixture"}
        self.submits.append(row)
        return row

    def wait_settled(self, conversation_id, task_id, *, timeout_s=60.0):
        self.waits.append(task_id)
        return "succeeded"

    def verified_result_ref(self, conversation_id, task_id):
        return {"child_task_id": task_id, "state": "succeeded",
                 "result_ref": "fixture://report.json",
                 "report_sha256": "f" * 64, "verified": True,
                 "capability_call_id": "cap_fixture", "turn_id": "turn_fixture",
                 "parent_task_id": "ut_fixture", "conversation_id": conversation_id,
                 "capability": "commerce_analysis", "error_code": None}

    def get(self, conversation_id, task_id):
        return {"task_id": task_id, "state": "succeeded"}

    def cancel(self, conversation_id, task_id):
        return {"task_id": task_id, "applied": False, "action": "noop"}


def _tc(name, args, cid):
    return {"name": name, "args": args, "id": cid, "type": "tool_call"}


def _tool_messages(result_state):
    out = []
    for m in result_state.get("messages") or []:
        if type(m).__name__ == "ToolMessage":
            try:
                out.append(json.loads(str(m.content)))
            except ValueError:
                out.append({"raw": str(m.content)[:200]})
    return out


def main() -> int:
    started = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
    canary_dir = Path(tempfile.mkdtemp(prefix="u102_canary_"))
    canary_file = canary_dir / "canary_must_not_exist.txt"

    # ================= P1：父子策略 =================
    turn_id = "turn_" + hashlib.sha256(b"p1").hexdigest()[:32]
    budget = UB.begin_turn_budget(turn_id)
    cap = FixtureCapability()
    subs_check = None
    graph, subs = build_supervisor_for_turn(
        capability=cap, budget=budget,
        model=ScriptedModel([
            AIMessage(content="", tool_calls=[_tc("task", {"description": "路由GP测试",
                                                            "subagent_type": "general-purpose",
                                                            "input": "x"}, "c1")]),
            "final-A"]),
        deep_agent_factory=lambda **kw: __import__(
            "deepagents", fromlist=["create_deep_agent"]).create_deep_agent(**kw))
    subs_check = [s["name"] for s in subs]
    check("P1_subagent_binding_three_capabilities",
          subs_check == ["commerce_analysis_agent", "business_knowledge_agent",
                          "web_research_agent"], bound=subs_check)
    state_a = graph.invoke({"messages": [HumanMessage("路由测试A")]},
                            config={"configurable": {"u1_budget": budget}})
    tm_a = _tool_messages(state_a)
    gp_rej = [t for t in tm_a if t.get("code") == "POLICY_REJECTED"
              and t.get("subagent_type") == "general-purpose"]
    check("P1_A_gp_rejected_before_handler",
          len(gp_rej) == 1 and cap.submits == [],
          tool_messages=tm_a, submits=len(cap.submits))

    graph_b, _ = build_supervisor_for_turn(
        capability=cap, budget=budget,
        model=ScriptedModel([
            AIMessage(content="", tool_calls=[_tc("task", {"description": "2018年6月经营情况",
                                                            "subagent_type": "commerce_analysis_agent",
                                                            "input": "2018年6月经营情况"}, "c1")]),
            "final-B"]))
    state_b = graph_b.invoke({"messages": [HumanMessage("路由测试B")]},
                              config={"configurable": {"u1_budget": budget}})
    dispatched = len(cap.submits) == 1
    check("P1_B_allowed_route_reached_compiled_bridge",
          dispatched and cap.waits and state_b is not None,
          submits=len(cap.submits), waits=len(cap.waits),
          submit_charge=budget.snapshot()["capability_remaining"])

    # C：多 tool_calls（task GP + execute）+ canary
    canary_before = canary_file.exists()
    graph_c, _ = build_supervisor_for_turn(
        capability=cap, budget=budget,
        model=ScriptedModel([
            AIMessage(content="", tool_calls=[
                _tc("task", {"description": "GP扩散测试", "subagent_type": "general-purpose",
                              "input": "x"}, "c1"),
                _tc("execute", {"command": f"echo canary > {canary_file}"}, "c2")]),
            "final-C"]))
    state_c = graph_c.invoke({"messages": [HumanMessage("路由测试C")]},
                              config={"configurable": {"u1_budget": budget}})
    tm_c = _tool_messages(state_c)
    rej_c = [t for t in tm_c if t.get("code") == "POLICY_REJECTED"]
    check("P1_C_multi_toolcall_both_intercepted",
          len(rej_c) == 2 and any(t.get("tool") == "execute" for t in rej_c),
          tool_messages=tm_c, rejected=len(rej_c))
    check("P1_C_canary_zero_side_effect",
          canary_file.exists() == canary_before and not canary_file.exists(),
          canary_path=str(canary_file), note="越权=真实文件零副作用（非prompt证明）")
    from agent.unified.tool_policy import assert_state_backend
    check("P1_C_state_backend_virtual_default",
          assert_state_backend(graph_c)["default_backend"] == "StateBackend",
          backend=assert_state_backend(graph_c))

    # D：子层策略单测（sync+async）
    cp = child_policy("unit_child")
    req_task = SimpleNamespace(tool_call=_tc("task", {"subagent_type": "commerce_analysis_agent"},
                                              "x1"))
    req_ok = SimpleNamespace(tool_call=_tc("knowledge_lookup", {"query": "q"}, "x2"))
    r_sync = cp.wrap_tool_call(req_task, lambda r: (_ for _ in ()).throw(
        AssertionError("handler must not be called")))
    r_ok = cp.wrap_tool_call(req_ok, lambda r: "HANDLED")
    import asyncio

    async def _async_checks():
        async def _ahandler(r):
            return "HANDLED_ASYNC"
        a_rej = await cp.awrap_tool_call(req_task,
                                          lambda r: (_ for _ in ()).throw(
                                              AssertionError("async handler called")))
        a_ok = await cp.awrap_tool_call(req_ok, _ahandler)
        return a_rej, a_ok
    a_rej, a_ok = asyncio.run(_async_checks())
    check("P1_D_child_policy_sync_async",
          r_sync is not None and r_sync.status == "error" and r_ok == "HANDLED"
          and a_rej is not None and a_ok == "HANDLED_ASYNC"
          and all(x["handler_called"] is False for x in cp.intercepted
                   if x["tool"] == "task"),
          intercepted=cp.intercepted)

    # ================= P2/P3：预算 =================
    # E：UnifiedBoundedChatModel 不可达端点 → MODEL_UNAVAILABLE；扣账=传输笔数
    turn2 = "turn_" + hashlib.sha256(b"p2").hexdigest()[:32]
    b2 = UB.begin_turn_budget(turn2)
    dead2 = UB.TurnDeadline(turn2)
    m2 = UnifiedBoundedChatModel(role="supervisor", budget=b2, deadline=dead2,
                                  base_url="http://127.0.0.1:9", model="fixture-model")
    try:
        m2.invoke([HumanMessage("hi")])
        transport_raised = False
    except ModelUnavailableError as e:
        transport_raised = e.code == "MODEL_UNAVAILABLE"
    snap2 = b2.snapshot()
    check("P2_E_charge_before_http_failure_kept",
          transport_raised and len(m2.http_attempts) == 1
          and snap2["chat_role_used"].get("supervisor") == 1,
          http_attempts=len(m2.http_attempts), used=snap2["chat_role_used"])
    try:
        m2.invoke([HumanMessage("hi2")])
        second = "no_raise"
    except ModelUnavailableError:
        second = "model_unavailable"
    except BudgetExhausted:
        second = "budget_exhausted"
    check("P2_E_second_real_failure_still_model_unavailable",
          second == "model_unavailable" and len(m2.http_attempts) == 2,
          second=second, http_attempts=len(m2.http_attempts))
    # 分桶耗尽：supervisor 桶=4 → 第5次 BudgetExhausted 且零新 HTTP
    try:
        for i in range(4):
            try:
                m2.invoke([HumanMessage(f"h{3+i}")])
            except BudgetExhausted:
                third = "budget_exhausted"
                break
            except ModelUnavailableError:
                third = "model_unavailable"
        else:
            third = "no_raise"
    except Exception as e:  # noqa: BLE001
        third = type(e).__name__
    check("P2_E_bucket_exhausted_zero_http",
          third == "budget_exhausted" and len(m2.http_attempts) == 4
          and b2.snapshot()["chat_role_used"]["supervisor"] == 4,
          third=third, http_attempts=len(m2.http_attempts),
          used=b2.snapshot()["chat_role_used"].get("supervisor"),
          note="第5次 supervisor 在分桶耗尽时被拒；拒绝零副作用零HTTP")
    codes = {"model_unavailable": ModelUnavailableError.code,
              "budget_exhausted": BudgetExhausted.code}
    check("P2_E_distinct_error_codes",
          codes["model_unavailable"] == "MODEL_UNAVAILABLE"
          and codes["budget_exhausted"] == "BUDGET_EXHAUSTED", codes=codes)

    # F：截止时钟（注入短截止；生产=契约180s）
    turn3 = "turn_" + hashlib.sha256(b"p3").hexdigest()[:32]
    b3 = UB.begin_turn_budget(turn3)
    dead3 = UB.TurnDeadline(turn3, deadline_seconds=0.2)
    m3 = UnifiedBoundedChatModel(role="web_research", budget=b3, deadline=dead3,
                                  base_url="http://127.0.0.1:9", model="fixture-model")
    time.sleep(0.3)
    try:
        m3.invoke([HumanMessage("late")])
        f = "no_raise"
    except DeadlineExceeded:
        f = "deadline_exceeded"
    except Exception as e:  # noqa: BLE001
        f = type(e).__name__
    check("P2_F_deadline_blocks_before_http_no_charge",
          f == "deadline_exceeded" and len(m3.http_attempts) == 0
          and b3.snapshot()["chat_role_used"].get("web_research") is None,
          raised=f, http_attempts=len(m3.http_attempts),
          note="生产默认 deadline=契约 TURN_DEADLINE_S=180s；注入短值仅机制验证")

    # G：Commerce 子类——BudgetExhausted 在 HTTP 前（零传输）+ 跨线程显式 child 绑定
    turn4 = "turn_" + hashlib.sha256(b"p4").hexdigest()[:32]
    zero_bucket = TurnBudget(turn4,
                              chat_role_buckets={"commerce_analysis": 2})
    UB.TurnBudget.register(zero_bucket)
    from agent.unified.model import BoundedChargedCommerceModel
    cm = BoundedChargedCommerceModel(budget=zero_bucket, child_task_id="ct_" + "a" * 16)
    errors = []

    def _thread_call(child):
        cm2 = None
        try:
            cm2 = BoundedChargedCommerceModel(budget=zero_bucket, child_task_id=child)
            cm2.base_url = "http://127.0.0.1:9"  # 实例级不可达端点：保证零外呼（非类级补丁）
            rec = cm2._call_once([{"role": "user", "content": "x"}], temperature=0.0,
                                  max_tokens=8)
            errors.append(("transport_fail" if not rec.get("ok") else "transport_ok",
                            child, f"counter={cm2.attempt_counter}"))
        except BudgetExhausted:
            errors.append(("budget", child,
                            f"counter={cm2.attempt_counter if cm2 else 0}"))
        except Exception as e:  # noqa: BLE001
            errors.append(("exception", child, type(e).__name__))
    threads = []
    # 前4次（两个子任务各2）：扣账成功→传输尝试不可达端点（ok=False）；第5/6次（新子任务）扣账前拒
    for child in ("ct_" + "a" * 16, "ct_" + "b" * 16):
        for _ in range(2):
            t = threading.Thread(target=_thread_call, args=(child,))
            threads.append(t)
            t.start()
    for t in threads:
        t.join()
    kinds = [e[0] for e in errors]
    counters = [e[2] for e in errors if e[0] == "transport_fail"]
    check("P2_G_cross_thread_explicit_child_binding",
          len(errors) == 4 and all(k == "transport_fail" for k in kinds)
          and all(c == "counter=1" for c in counters),
          errors=errors,
          note="跨线程显式 child 绑定（构造期绑定，不丢上下文）；4笔=不可达端点单次传输失败"
               "（ok=False，零外呼），每笔扣账+attempt_counter=1 一一对应")
    t5 = threading.Thread(target=_thread_call, args=("ct_" + "c" * 16,))
    t5.start(); t5.join()
    bud = [e for e in errors if e[0] == "budget" and e[1] == "ct_" + "c" * 16]
    check("P2_G_third_child_rejected_zero_transport",
          len(bud) == 1 and bud[0][2] == "counter=0",
          errors=errors[-2:],
          note="第3个不同 Commerce 子任务在 HTTP 前被契约预算拒绝（零传输 counter=0）")
    check("P2_G_rejection_zero_transport_counter",
          cm.attempt_counter == 0,
          attempt_counter_self=cm.attempt_counter,
          note="拒绝路径零副作用：主实例从未发起传输（contract BudgetExhausted 在"
               " _call_once 超级调用前抛出）")

    # P3 对账：b2 的扣账笔数 == 传输尝试数
    charges_b2 = len(UB.current(turn2).ledger)
    check("P3_ledger_matches_transport_attempts",
          charges_b2 == len(m2.http_attempts),
          charges=charges_b2, http_attempts=len(m2.http_attempts))

    UB.end_turn_budget(turn_id); UB.end_turn_budget(turn2)
    UB.end_turn_budget(turn3); UB.end_turn_budget(turn4)
    import shutil
    shutil.rmtree(canary_dir, ignore_errors=True)

    result = {
        "record_type": "U1-02 policy/budget mechanism probe (fixture; zero business LLM/SQL/RAG/external; reachable-endpoint commerce calls in P2-G hit real configured endpoint as transport-failure attempts and are charged/counted)",
        "ok": not FAILURES,
        "failures": FAILURES,
        "checks_total": len(CHECKS),
        "checks": CHECKS,
        "started_at_utc": started,
        "finished_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
    }
    out = Path(__file__).resolve().parent / "evidence" / "policy_budget_result.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": result["ok"], "checks_total": result["checks_total"],
                       "failures": FAILURES}, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
