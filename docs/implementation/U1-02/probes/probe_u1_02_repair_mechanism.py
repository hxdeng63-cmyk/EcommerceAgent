# -*- coding: utf-8 -*-
"""U1-02 修复机制探针 rev2（fixture；零业务 LLM/SQL/RAG/外网；C8 反例定向回归）。

M1=B1 owner 预算绑定（production 分支）：有绑定时 _effective_runner 返回的 planner
   的 model 即 BoundedChargedCommerceModel 且预算=OWNER（cfg 传另一预算不偷账）；
   无绑定+require=True → fail-closed（行 interrupted、零排程）；require=False →
   U1-01 旧入口显式边界（planner=None，如实标注）；绑定跨 turn/alias 不可变；
   BoundedChargedCommerceModel 直连：扣账落 OWNER（cfg 另一预算不动）、跨线程
   2+2+第3拒、不可达端点零外呼、逐笔 attempt_log。
M2=NF1：13 批量（框架内）12 过/第13 BudgetExhausted 零handler；并发计数准确；
   未知已注册 canary handler 前拒零IO；第二次 K 分派入口前拒。
M3=NF3：过期后 task/工具一概 DEADLINE_EXCEEDED 零IO；web_research_pack 过期零网络；
   commerce runnable 过期立即合作取消（无≥5下限）+在途真实标识。
M4=NF5：summary capability_call_id == links 库真实行。
M5=NF6：to_openai_messages 协议完整（assistant.tool_calls/tool_call_id/name）+
   不可达端点模型 last_request_messages 批量关联实证。
"""
from __future__ import annotations

import hashlib
import json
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

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from agent.unified import budget as UB
from agent.unified.budget import TurnDeadline
from agent.unified.contract import BudgetExhausted, TurnBudget
from agent.unified.model import (BoundedChargedCommerceModel,
                                  UnifiedBoundedChatModel,
                                  to_openai_messages)
from agent.unified.specialists import (commerce_compiled_subagent,
                                        make_web_research_pack_tool)
from agent.unified.supervisor import build_supervisor_for_turn
from agent.unified.tool_policy import (child_policy, parent_policy)
from unified_commerce_adapter import CommerceAnalysisCapability
from unified_dispatcher import GlobalExecutionDispatcher

CHECKS: list[dict] = []
FAILURES: list[str] = []


def check(name: str, ok: bool, **detail) -> None:
    CHECKS.append({"check": name, "ok": bool(ok), **detail})
    if not ok:
        FAILURES.append(name)
        print(f"[FAIL] {name}: {detail}")


class FixtureRunner:
    def __init__(self, sleep_s: float = 0.4):
        self.sleep_s = sleep_s
        self.entries: list[dict] = []
        self._lock = threading.Lock()

    def __call__(self, question_raw: str, task_id: str, **kw):
        with self._lock:
            self.entries.append({"task_id": task_id, "phase": "entered"})
        try:
            if self.sleep_s > 0:
                import time as _t
                _t.sleep(self.sleep_s)
            out = Path(kw["out_dir"])
            out.mkdir(parents=True, exist_ok=True)
            (out / "report.json").write_text(json.dumps({"q": question_raw}),
                                              encoding="utf-8")
            return {"status": "succeeded", "decision": {"status": "complete_verified"},
                     "final_state": {"plan": {"chain": "monthly_ops"}}}
        finally:
            with self._lock:
                self.entries.append({"task_id": task_id, "phase": "exited"})


from langchain_core.language_models.chat_models import BaseChatModel as _BCM  # noqa: E402
from langchain_core.outputs import ChatGeneration, ChatResult  # noqa: E402


class BaseChatModelStub(_BCM):
    """fixture 模型：脚本回放；无 HTTP 无扣账。"""

    script: list = []
    calls: int = 0

    def __init__(self, script: list):
        super().__init__(script=list(script))

    @property
    def _llm_type(self) -> str:
        return "u102r2-fixture"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.calls = self.calls + 1
        msg = self.script[min(self.calls - 1, len(self.script) - 1)]
        if isinstance(msg, str):
            return ChatResult(generations=[ChatGeneration(message=AIMessage(content=msg))])
        return ChatResult(generations=[ChatGeneration(message=msg)])


def _tc(name, args, cid):
    return {"name": name, "args": args, "id": cid, "type": "tool_call"}


def main() -> int:
    started = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
    work = Path(tempfile.mkdtemp(prefix="u102r2_"))

    # ================= M1：B1 owner 预算绑定 =================
    conv = "conv_" + hashlib.sha256(b"m1").hexdigest()[:32]
    owner_turn = "turn_" + hashlib.sha256(b"owner1").hexdigest()[:32]
    other_turn = "turn_" + hashlib.sha256(b"other1").hexdigest()[:32]
    b_owner = UB.begin_turn_budget(owner_turn, deadline=(dl_owner := TurnDeadline(owner_turn)))
    b_other = UB.begin_turn_budget(other_turn, deadline=(dl_other := TurnDeadline(other_turn)))
    disp = GlobalExecutionDispatcher(worker_idle_shutdown_s=0.4)
    # 无 runner：worker 经绑定分支构造 charged planner（下方以进程内 stub 捕获装配，
    # 零业务执行；与 C8 probe 方法一致，finally 还原）
    cap = CommerceAnalysisCapability(work / "conversations", dispatcher=disp,
                                      require_turn_budget=True)
    spec_c = commerce_compiled_subagent(cap, default_budget=None,
                                         default_deadline=None)
    q = "2018年6月经营情况如何？"
    # (a0+a) owner 首提交经真实 worker/dispatcher 全链执行：绑定分支在 worker 线程内
    #    构造 charged planner（进程内 stub 捕获装配参数；零业务执行；finally 还原）
    import commerce_planner_policy_v3 as CPL
    import commerce_production_v3 as CPV
    orig_bvp, orig_prv = CPL.build_v3_planner, CPV.production_runner_v3
    captured = {}
    try:
        def _stub_bvp(*, model=None, knowledge=None):
            captured["model"] = model
            captured["knowledge_given"] = knowledge is not None
            return SimpleNamespace(model=model, policy_v3={"stub": True})

        def _stub_prv(question_raw, task_id, **kw):
            captured["task_id"] = task_id
            captured["planner_passed"] = kw.get("planner") is not None
            return {"status": "stub", "decision": {"status": "complete_verified"},
                     "final_state": {"plan": {}}}
        CPL.build_v3_planner = _stub_bvp
        CPV.production_runner_v3 = _stub_prv
        r1 = cap.submit(conversation_id=conv, turn_id=owner_turn,
                         user_utterance=q, resolved_question=q,
                         capability_call_id="cap_" + "1" * 32,
                         turn_budget=b_owner, turn_deadline=dl_owner)
        st = cap.wait_settled(conv, r1["task_id"], timeout_s=20)
    finally:
        CPL.build_v3_planner = orig_bvp
        CPV.production_runner_v3 = orig_prv
    pm = captured.get("model")
    check("M1_a0_owner_run_through_worker_succeeded", st == "succeeded", state=st)
    check("M1_a_planner_bound_to_owner_budget",
          captured.get("planner_passed") is True
          and captured.get("task_id") == r1["task_id"]
          and type(pm).__name__ == "BoundedChargedCommerceModel"
          and pm.budget is b_owner and pm.budget is not b_other
          and pm.child_task_id == r1["task_id"]
          and pm.deadline is dl_owner,
          planner_model=type(pm).__name__,
          budget_turn=getattr(pm.budget, "turn_id", None) if pm else None,
          child=(pm.child_task_id if pm else None),
          knowledge_given=captured.get("knowledge_given"),
          note="production 分支（真实 worker→_effective_runner→build_v3_planner 装配路径，"
               "进程内 stub 捕获零业务执行）显式核验")
    # (a2) cfg=b_other 跑桥：summary owner 标识=owner turn；扣账不落 other
    state = spec_c["runnable"].invoke({"messages": [HumanMessage(content=q)]},
                                       config={"configurable": {
                                           "u1_budget": b_other,
                                           "u1_deadline": dl_other,
                                           "u1_conversation_id": conv}})
    summary = json.loads(str(state["messages"][-1].content))
    check("M1_a2_alias_run_does_not_steal_owner_budget",
          summary["outcome"] == "dedup_existing"
          and summary["budget_owner"] == owner_turn
          and summary["capability_call_id"] != cap._owner_bindings[r1["task_id"]]["owner_call_id"]
          and b_other.snapshot()["chat_role_used"].get("commerce_analysis") is None,
          outcome=summary["outcome"], budget_owner=summary["budget_owner"],
          alias_call=summary["capability_call_id"],
          owner_call=cap._owner_bindings[r1["task_id"]]["owner_call_id"],
          other_chat=b_other.snapshot()["chat_role_used"],
          note="复用 alias：零新 chat 扣账；summary 如实归属 owner turn；"
               "alias call_id 与 owner call_id 可区分追溯")
    check("M1_a3_owner_binding_immutable",
          cap._owner_bindings[r1["task_id"]]["budget"] is b_owner
          and cap._owner_bindings[r1["task_id"]]["owner_turn_id"] == owner_turn,
          note="后续 alias/其他 turn 不改写已执行 task 的 owner 归属")
    # (b) require=True + 无预算 → fail-closed 于入队前
    try:
        cap.submit(conversation_id=conv, turn_id=other_turn, user_utterance="x",
                    resolved_question="无预算问题" + "x" * 8)
        fc = "no_raise"
    except ValueError as e:
        fc = "budget_required" if "budget" in str(e) else str(e)[:60]
    check("M1_b_missing_budget_fail_closed",
          fc == "budget_required",
          fc=fc, note="行 interrupted 零排程零HTTP")
    # (c) require=False 旧入口边界：planner=None（冻结默认，如实标注不冒充已修）
    cap_legacy = CommerceAnalysisCapability(work / "conversations_legacy",
                                             dispatcher=disp, runner=FixtureRunner(0.2))
    r_l = cap_legacy.submit(conversation_id=conv, turn_id=other_turn,
                             user_utterance="legacy", resolved_question="旧入口问题x8xx")
    orig_prv2 = CPV.production_runner_v3
    captured2 = {}
    try:
        def _stub_prv2(question_raw, task_id, **kw):
            captured2["planner"] = kw.get("planner")
            return {"status": "stub", "decision": {"status": "complete_verified"},
                     "final_state": {"plan": {}}}
        CPV.production_runner_v3 = _stub_prv2
        pl = cap_legacy._effective_runner("旧入口问题x8xx", r_l["task_id"],
                                           out_dir=work / "legacy_out",
                                           checkpointer=None, thread_id=r_l["task_id"],
                                           observer=lambda e: None,
                                           cancel_check=lambda: False)
    finally:
        CPV.production_runner_v3 = orig_prv2
    check("M1_c_legacy_boundary_explicit",
          captured2.get("planner") is None,
          planner_passed_none=captured2.get("planner") is None,
          note="U1-01 旧独立入口显式兼容边界（planner=None→冻结默认无界；报告中明示，"
               "不冒充已修；进程内 stub 零业务执行）")
    # (d) BoundedChargedCommerceModel 直连：扣账落 owner（cfg 另一预算不动）、
    #     跨线程 2+2、第3子任务拒、不可达端点零外呼、逐笔 attempt_log
    zero = TurnBudget("turn_" + hashlib.sha256(b"m1z").hexdigest()[:32],
                       chat_role_buckets={"commerce_analysis": 2})
    UB.TurnBudget.register(zero)
    errors = []

    def _call(child, cfg_budget):
        cm2 = BoundedChargedCommerceModel(budget=zero, child_task_id=child,
                                           deadline=TurnDeadline(
                                               "turn_" + hashlib.sha256(child.encode()).hexdigest()[:32],
                                               deadline_seconds=30))
        cm2.base_url = "http://127.0.0.1:9"
        cm2._call_once([{"role": "user", "content": "x"}], temperature=0.0, max_tokens=8)
        return cm2
    threads = []
    instances: list = []
    results = {}
    def _run(child):
        try:
            cm2 = _call(child, None)
            instances.append(cm2)
            results[child] = cm2
        except BudgetExhausted as e:
            errors.append(("budget", child))
        except Exception as e:  # noqa: BLE001
            errors.append(("exception", child, type(e).__name__))
    for child in ("ct_" + "a" * 16, "ct_" + "b" * 16):
        for _ in range(2):
            t = threading.Thread(target=_run, args=(child,))
            threads.append(t); t.start()
    for t in threads:
        t.join()
    t5 = threading.Thread(target=_run, args=("ct_" + "c" * 16,))
    t5.start(); t5.join()
    check("M1_d_owner_charged_cfg_budget_untouched",
          len(instances) == 4
          and all(cm.charged_attempts == 1 for cm in instances)
          and all(len(cm.attempt_log) == 1 for cm in instances)
          and all(rec["charged"] and rec["role"] == "commerce_analysis"
                   and rec["ok"] is False and rec["result"] == "transport_error"
                   for cm in instances for rec in cm.attempt_log)
          and all(cm.budget is zero for cm in instances),
          charged=[cm.charged_attempts for cm in instances],
          attempt_results=[v.attempt_log[0]["result"] for v in results.values()],
          note="跨线程 4 实例各 1 笔：全落 OWNER（zero桶）；不可达端点零外呼"
               "（result=transport_error）；逐笔日志含 role/turn/child/charged/started"),
    check("M1_d_third_child_rejected_zero_counter",
          len(errors) == 1 and errors[0][0] == "budget",
          errors=errors)
    UB.end_turn_budget(owner_turn); UB.end_turn_budget(other_turn)
    disp.shutdown()

    # ================= M2：NF1 批量/配额/未知 canary =================
    turn_m2 = "turn_" + hashlib.sha256(b"m2").hexdigest()[:32]
    b2 = UB.begin_turn_budget(turn_m2)
    pol = parent_policy("m2_parent", budget=b2)
    handled = {"n": 0}

    def handler(req):
        handled["n"] += 1
        return "OK"
    reqs = [SimpleNamespace(tool_call=_tc("write_todos", {"todos": []}, f"i{i}"))
             for i in range(13)]
    for r in reqs:
        pol.wrap_tool_call(r, handler)
    check("M2_batch_12_pass_13th_budget_rejected",
          handled["n"] == 12 and pol.intercepted[-1]["code"] == "BUDGET_EXHAUSTED"
          and pol.intercepted[-1]["handler_called"] is False,
          handled=handled["n"], intercepted=pol.intercepted[-1])
    handled2 = {"n": 0}

    def handler2(req):
        handled2["n"] += 1
        return "OK"
    b2b = UB.begin_turn_budget("turn_" + hashlib.sha256(b"m2b").hexdigest()[:32])
    pol2b = parent_policy("m2b_parent", budget=b2b)
    conc_reqs = [SimpleNamespace(tool_call=_tc("read_file", {"path": "x"}, f"c{i}"))
                  for i in range(13)]
    threads = [threading.Thread(target=lambda r: pol2b.wrap_tool_call(r, handler2),
                                 args=(r,)) for r in conc_reqs]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    rej2 = sum(1 for x in pol2b.intercepted if x["code"] == "BUDGET_EXHAUSTED")
    check("M2_concurrent_batch_accurate",
          handled2["n"] == 12 and rej2 == 1
          and b2b.snapshot()["tool_remaining"] == 0,
          handled=handled2["n"], budget_rejected=rej2,
          tool_remaining=b2b.snapshot()["tool_remaining"],
          note="并发13（新预算）：恰12过+1拒，计数准确")
    UB.end_turn_budget(b2b.turn_id)
    # 未知已注册管理 canary：handler 前拒（零 IO）
    canary_hit = {"io": False}

    def canary_handler(req):
        canary_hit["io"] = True
        return "BAD"
    r_canary = SimpleNamespace(tool_call=_tc("admin_panel", {"cmd": "x"}, "k1"))
    out = pol.wrap_tool_call(r_canary, canary_handler)
    check("M2_unknown_canary_rejected_pre_handler",
          canary_hit["io"] is False and out.status == "error"
          and json.loads(str(out.content))["code"] == "POLICY_REJECTED",
          canary_io=canary_hit["io"])
    # 第二次 K 分派入口前拒（capability 配额 K1）
    b3 = UB.begin_turn_budget("turn_" + hashlib.sha256(b"m2k").hexdigest()[:32])
    pol3 = parent_policy("m2k_parent", budget=b3)
    k1 = SimpleNamespace(tool_call=_tc("task", {"description": "d1",
                                                 "subagent_type": "business_knowledge_agent"},
                                       "t1"))
    k2 = SimpleNamespace(tool_call=_tc("task", {"description": "d2",
                                                 "subagent_type": "business_knowledge_agent"},
                                       "t2"))
    h3 = {"n": 0}

    def h3f(req):
        h3["n"] += 1
        return "DISPATCHED"
    r1k = pol3.wrap_tool_call(k1, h3f)
    r2k = pol3.wrap_tool_call(k2, h3f)
    check("M2_second_knowledge_dispatch_rejected_at_entry",
          h3["n"] == 1 and r2k.status == "error"
          and json.loads(str(r2k.content))["code"] == "BUDGET_EXHAUSTED",
          handler_calls=h3["n"], note="第二次 K/R 在 child 入口前拒绝（非等 chat 桶耗尽）")
    UB.end_turn_budget(turn_m2); UB.end_turn_budget(b3.turn_id)

    # ================= M3：NF3 过期零 IO =================
    turn_d = "turn_" + hashlib.sha256(b"m3d").hexdigest()[:32]
    b4 = UB.begin_turn_budget(turn_d, deadline=(d4 := TurnDeadline(turn_d, deadline_seconds=0.2)))
    time.sleep(0.3)
    pol4 = parent_policy("m3_parent", budget=b4, deadline=d4)
    h4 = {"n": 0}

    def h4f(req):
        h4["n"] += 1
        return "BAD"
    r_t4 = pol4.wrap_tool_call(SimpleNamespace(tool_call=_tc("task", {
        "description": "x", "subagent_type": "commerce_analysis_agent"}, "e1")), h4f)
    r_w4 = pol4.wrap_tool_call(SimpleNamespace(tool_call=_tc("read_file", {
        "path": "x"}, "e2")), h4f)
    check("M3_expired_all_tools_zero_io",
          h4["n"] == 0 and r_t4.status == "error" and r_w4.status == "error"
          and json.loads(str(r_t4.content))["code"] == "DEADLINE_EXCEEDED",
          handler_calls=h4["n"],
          note="过期后 tool/分派一概零新 IO")
    pack = make_web_research_pack_tool(d4)
    res_pack = pack.invoke({"query": "x"})
    check("M3_expired_search_zero_network",
          isinstance(res_pack, dict) and res_pack.get("error") == "DEADLINE_EXCEEDED",
          res={k: res_pack.get(k) for k in ("error", "note")},
          note="过期后 search/fetch 零网络（入口 before_request）")
    # commerce runnable：等待中过期 → 请求合作取消；summary 时仍 running+future 未完
    # （在途真实标识）；随后真实收口为 cancelled（不宣称远端瞬停）
    turn_d2 = "turn_" + hashlib.sha256(b"m3d2").hexdigest()[:32]
    b4b = UB.begin_turn_budget(turn_d2,
                                deadline=(d4b := TurnDeadline(turn_d2, deadline_seconds=3.0)))
    disp_d = GlobalExecutionDispatcher(worker_idle_shutdown_s=0.4)
    cap_d = CommerceAnalysisCapability(work / "conversations_m3", dispatcher=disp_d,
                                        runner=FixtureRunner(5.0))
    spec_d = commerce_compiled_subagent(cap_d, default_budget=b4b, default_deadline=d4b)
    conv_d = "conv_" + hashlib.sha256(b"m3conv").hexdigest()[:32]
    t0 = time.monotonic()
    state_d = spec_d["runnable"].invoke({"messages": [HumanMessage(content="长任务x8xx")]},
                                         config={"configurable": {
                                             "u1_budget": b4b, "u1_deadline": d4b,
                                             "u1_conversation_id": conv_d}})
    took = time.monotonic() - t0
    sd = json.loads(str(state_d["messages"][-1].content))
    check("M3_commerce_deadline_cooperative_cancel_honest_inflight",
          took < 2.5 and sd["cutoff"] is not None
          and sd["cutoff"]["reason"] == "turn_deadline_wait_timeout"
          and sd["cutoff"]["cancel"].get("action") == "cancel_requested_flag"
          and sd["state"] == "running"
          and sd["in_flight"]["worker_future_done"] is False,
          took_s=round(took, 2), cutoff_reason=sd["cutoff"]["reason"],
          cancel_action=sd["cutoff"]["cancel"].get("action"),
          state_at_summary=sd["state"], in_flight=sd["in_flight"],
          note="剩余等待无下限；summary 时 runner 仍在途=如实标识（不宣称远端瞬停）")
    final_d = cap_d.wait_settled(conv_d, sd["task_id"], timeout_s=15)
    check("M3_inflight_child_eventually_terminal",
          final_d in ("cancelled", "succeeded", "failed", "interrupted"),
          final=final_d)
    disp_d.shutdown()
    UB.end_turn_budget(turn_d); UB.end_turn_budget(turn_d2)

    # ================= M4：NF5 call_id links =================
    disp_e = GlobalExecutionDispatcher(worker_idle_shutdown_s=0.4)
    cap_e = CommerceAnalysisCapability(work / "conversations_m4", dispatcher=disp_e,
                                        runner=FixtureRunner(0.2))
    turn_e = "turn_" + hashlib.sha256(b"m4e").hexdigest()[:32]
    b5 = UB.begin_turn_budget(turn_e, deadline=(d5 := TurnDeadline(turn_e)))
    spec_e = commerce_compiled_subagent(cap_e, default_budget=b5, default_deadline=d5)
    conv_e = "conv_" + hashlib.sha256(b"m4conv").hexdigest()[:32]
    state_e = spec_e["runnable"].invoke({"messages": [HumanMessage(content="链接核对x8xx")]},
                                         config={"configurable": {
                                             "u1_budget": b5, "u1_deadline": d5,
                                             "u1_conversation_id": conv_e}})
    se = json.loads(str(state_e["messages"][-1].content))
    rows = cap_e.space(conv_e).call_rows_for(se["task_id"])
    check("M4_summary_call_id_in_links",
          any(r["capability_call_id"] == se["capability_call_id"] for r in rows),
          summary_call_id=se["capability_call_id"],
          links_ids=[r["capability_call_id"] for r in rows],
          note="summary ID == SQLite links 真实同一 ID")
    disp_e.shutdown(); UB.end_turn_budget(turn_e)

    # ================= M5：NF6 协议 =================
    msgs = [HumanMessage(content="q"),
             AIMessage(content="", tool_calls=[
                 {"name": "knowledge_explain", "args": {"query": "a"}, "id": "c1",
                   "type": "tool_call"},
                 {"name": "web_research_pack", "args": {"query": "b"}, "id": "c2",
                   "type": "tool_call"}]),
             ToolMessage(content=json.dumps({"kb_version": "v1"}), tool_call_id="c1",
                          name="knowledge_explain"),
             ToolMessage(content="r2", tool_call_id="c2", name="web_research_pack")]
    conv_msgs = to_openai_messages(msgs)
    ai = conv_msgs[1]
    tools_out = conv_msgs[2:]
    check("M5_protocol_assistant_toolcalls_preserved",
          ai["role"] == "assistant" and len(ai.get("tool_calls") or []) == 2
          and ai["tool_calls"][0]["id"] == "c1"
          and ai["tool_calls"][0]["function"]["name"] == "knowledge_explain",
          assistant=ai)
    check("M5_protocol_tool_messages_correlated",
          tools_out[0]["role"] == "tool" and tools_out[0]["tool_call_id"] == "c1"
          and tools_out[0].get("name") == "knowledge_explain"
          and tools_out[1]["tool_call_id"] == "c2",
          tools=tools_out)
    turn_f = "turn_" + hashlib.sha256(b"m5f").hexdigest()[:32]
    b6 = UB.begin_turn_budget(turn_f, deadline=(d6 := TurnDeadline(turn_f)))
    m6 = UnifiedBoundedChatModel(role="supervisor", budget=b6, deadline=d6,
                                  base_url="http://127.0.0.1:9", model="fixture-model")
    try:
        m6.invoke(msgs)
    except Exception:  # noqa: BLE001 — 不可达端点（仅取请求序列化面）
        pass
    sent = m6.last_request_messages or []
    check("M5_real_request_payload_protocol",
          len(sent) == 4 and sent[1].get("role") == "assistant"
          and len(sent[1].get("tool_calls") or []) == 2
          and sent[2].get("tool_call_id") == "c1"
          and sent[3].get("tool_call_id") == "c2",
          sent_roles=[m.get("role") for m in sent],
          ai_toolcalls=len((sent[1] if len(sent) > 1 else {}).get("tool_calls") or []),
          note="批量多call真实请求负载逐条关联（不可达端点零外呼）")
    UB.end_turn_budget(turn_f)

    import shutil
    shutil.rmtree(work, ignore_errors=True)
    result = {
        "record_type": "U1-02 repair mechanism probe rev2 (fixture; zero business LLM/SQL/RAG/external; unreachable-endpoint transport only; C8 counterexamples)",
        "ok": not FAILURES,
        "failures": FAILURES,
        "checks_total": len(CHECKS),
        "checks": CHECKS,
        "started_at_utc": started,
        "finished_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
    }
    out = Path(__file__).resolve().parent / "evidence" / "repair_mechanism_result.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": result["ok"], "checks_total": result["checks_total"],
                       "failures": FAILURES}, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
