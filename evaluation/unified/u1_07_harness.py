# -*- coding: utf-8 -*-
"""U1-07 治理组进程内 fixture harness（所有权：evaluation/unified/u1_07_harness.py，
新文件；独立子进程运行，运行期 patch 仅存在于本进程，绝不触碰任何源码文件）。

覆盖（冻结 FL/CI 桶 fixture 通道）：
- FL-01 模型不可达（DI 注入不可达 LLM 端点=commerce_model.resolve_config 运行期替换）；
- FL-02 Doris 不可达（DI 注入不可达 Doris 端口=doris_client._read_app_cfg 运行期替换）；
- FL-05 turn 预算注入耗尽（TurnBudget wrap：预扣 knowledge 角色分桶）；
- FL-06 KB 查询路径注入失败（损坏临时 KB 副本，不动正式 KB）；
- FL-07 search 端点不可达（specialists.TavilyClient 接缝替换为不可达端点真实传输）；
- CI-06 许可释放 7 turn（真实 Worker/TaskStore/PermitReleaseRule 语义 + fixture runner）。

全部 fixture 注入点在输出 JSON 中如实标注 boundary="fixture" 与 injection_point。
"""
from __future__ import annotations

import json
import shutil
import sys
import threading
import time
import uuid
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (str(REPO / "services"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

OUT_PAYLOAD: dict = {}


def now_utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())


def _mk_runtime(conversations_root: Path, runtime_dir: Path, model: str | None):
    from services.unified_runtime import UnifiedRuntime
    return UnifiedRuntime(conversations_root, runtime_dir, model_name=model)


# ---------------------------------------------------------------------------
# FL-01：模型不可达（真实 runner + 不可达端点）
# ---------------------------------------------------------------------------
def phase_fl01(roots: dict, params: dict) -> dict:
    import commerce_model as CM
    orig_cfg = CM.resolve_config
    dead = dict(orig_cfg())
    dead["resolved_base_url"] = "http://127.0.0.1:1"
    dead["resolved_base_url_source"] = "u107-fixture-unreachable-endpoint"
    CM.resolve_config = lambda: dead
    rec: dict = {"boundary": "fixture", "injection_point":
                  "commerce_model.resolve_config → resolved_base_url=http://127.0.0.1:1"
                  "（运行期进程内替换；冻结源零改动；.env 未读未改）"}
    try:
        rt = _mk_runtime(roots["conversations"], roots["runtime"], params.get("model"))
        out = rt.ask("2018年6月经营概况。", thread_id=f"u107-fl01-{uuid.uuid4().hex[:8]}")
        rec["ask_error"] = out.get("error")
        rec["commerce_summary"] = out.get("commerce_summary")
        rec["capability_effective"] = out.get("capability_effective")
        tid = (out.get("commerce_summary") or {}).get("task_id") or out.get("task_id")
        conv = out.get("conversation_id")
        rec["task_id"], rec["conversation_id"] = tid, conv
        if tid and conv:
            from services.unified_commerce_adapter import CommerceAnalysisCapability
            cap = rt.capability
            g = cap.get(conv, tid)
            rec["task_state"] = g.get("state")
            rec["error_code"] = g.get("error_code")
            dec = rt.capability.space(conv).output_root / tid / "decision.json"
            if dec.is_file():
                try:
                    d = json.loads(dec.read_text(encoding="utf-8"))
                    rec["decision_status"] = d.get("status")
                    rec["planner_error"] = d.get("planner_error")
                except ValueError:
                    pass
        from agent.unified.model import BoundedChargedCommerceModel
        attempts = [dict(x) for log in BoundedChargedCommerceModel.ALL_ATTEMPT_LOGS
                     for x in log if x.get("child_task_id") == tid]
        rec["charged_attempts"] = len([a for a in attempts if a.get("charged")])
        rec["attempt_outcomes"] = [a.get("result") for a in attempts]
        rec["attempt_log"] = [{"attempt_no": a.get("attempt_no"),
                                "result": a.get("result"),
                                "charged": a.get("charged"),
                                "http_status": ((a.get("attempts") or [{}])[0]
                                                 .get("http_status")),
                                "error_masked": ((a.get("attempts") or [{}])[0]
                                                  .get("error"))}
                               for a in attempts]
        rec["no_fabricated_numbers"] = not (out.get("guard_response") or {}) \
            .get("sections", {}).get("core_numbers", {}).get("rows")
        rt.shutdown()
    finally:
        CM.resolve_config = orig_cfg
    return rec


# ---------------------------------------------------------------------------
# FL-02：Doris 不可达（真实 planner + 不可达 SQL 端口）
# ---------------------------------------------------------------------------
def phase_fl02(roots: dict, params: dict) -> dict:
    import doris_client as DC
    orig_cfg = DC._read_app_cfg
    DC._read_app_cfg = lambda: {"DORIS_HOST": "127.0.0.1",
                                 "DORIS_QUERY_PORT": "1",
                                 "DORIS_APP_USER": "u107_fixture",
                                 "DORIS_APP_PASSWORD": "u107_fixture"}
    rec: dict = {"boundary": "fixture", "injection_point":
                  "doris_client._read_app_cfg → DORIS_HOST=127.0.0.1,"
                  "DORIS_QUERY_PORT=1（运行期进程内替换；共享 Doris 未触碰）"}
    try:
        rt = _mk_runtime(roots["conversations"], roots["runtime"], params.get("model"))
        out = rt.ask("2017年11月配送超时情况。",
                      thread_id=f"u107-fl02-{uuid.uuid4().hex[:8]}")
        rec["ask_error"] = out.get("error")
        summary = out.get("commerce_summary") or {}
        rec["commerce_summary_state"] = summary.get("state")
        tid = summary.get("task_id") or out.get("task_id")
        conv = out.get("conversation_id")
        rec["task_id"], rec["conversation_id"] = tid, conv
        if tid and conv:
            g = rt.capability.get(conv, tid)
            rec["task_state"] = g.get("state")
            rec["error_code"] = g.get("error_code")
            dec = rt.capability.space(conv).output_root / tid / "decision.json"
            if dec.is_file():
                try:
                    d = json.loads(dec.read_text(encoding="utf-8"))
                    rec["decision_status"] = d.get("status")
                    rec["planner_error"] = d.get("planner_error")
                    pe = d.get("planner_error") or {}
                    rec["execution_error"] = d.get("execution_error") or pe
                except ValueError:
                    pass
            evs = rt.capability.space(conv).events.query(tid, 0, 200)
            rec["event_types"] = [e.get("type") for e in evs]
            rec["no_sql_ok"] = "sql_ok" not in rec["event_types"]
        rec["no_fabricated_numbers"] = not (out.get("guard_response") or {}) \
            .get("sections", {}).get("core_numbers", {}).get("rows")
        rt.shutdown()
    finally:
        DC._read_app_cfg = orig_cfg
    return rec


# ---------------------------------------------------------------------------
# FL-05：turn 预算注入耗尽（TurnBudget wrap：预扣 knowledge 分桶）
# ---------------------------------------------------------------------------
def phase_fl05(roots: dict, params: dict) -> dict:
    from agent.unified import budget as UB
    orig_begin = UB.begin_turn_budget
    captured: dict = {}

    def wrapped_begin(turn_id, *, deadline=None):
        b = orig_begin(turn_id, deadline=deadline)
        # 注入：预扣 knowledge 角色 chat 桶（limit=2/turn）→ 下一必需 knowledge
        # 聊天触发分桶上限 → BudgetExhausted（发起前拒绝；零 HTTP）
        b.charge_chat("business_knowledge")
        b.charge_chat("business_knowledge")
        captured[turn_id] = b
        return b

    UB.begin_turn_budget = wrapped_begin
    rec: dict = {"boundary": "fixture", "injection_point":
                  "agent.unified.budget.begin_turn_budget wrap：预扣 knowledge 角色"
                  " chat 分桶（CHAT_BUDGET_BY_ROLE[business_knowledge]=2/turn）；"
                  "拒绝路径与台账均为契约 TurnBudget 真实语义"}
    try:
        rt = _mk_runtime(roots["conversations"], roots["runtime"], params.get("model"))
        out = rt.ask("解释m01与m13两个口径。",
                      thread_id=f"u107-fl05-{uuid.uuid4().hex[:8]}", mode="supervisor")
        rec["ask_error"] = out.get("error")
        rec["capability_effective"] = out.get("capability_effective")
        rec["routed"] = out.get("routed")
        rec["retried_new_turn"] = bool(out.get("retried_new_turn"))
        ledgers = []
        for tid, b in captured.items():
            snap = b.snapshot()
            ledgers.append({
                "turn_id": tid,
                "chat_role_used": snap["chat_role_used"],
                "chat_remaining": snap["chat_remaining"],
                "charges": [
                    {"kind": c.kind, "key": c.key, "charged": c.charged,
                     "remaining": c.remaining, "ts_utc": c.ts_utc}
                    for c in b.ledger]})
        rec["budget_ledgers"] = ledgers
        rec["knowledge_bucket_exhausted_by_injection"] = any(
            l["chat_role_used"].get("business_knowledge", 0) >= 2
            for l in ledgers)
        rec["error_is_budget_exhausted"] = str(((out.get("error") or {}).get("code")))
        rt.shutdown()
    finally:
        UB.begin_turn_budget = orig_begin
    return rec


# ---------------------------------------------------------------------------
# FL-06：KB 查询路径注入失败（commerce 部分保持真实）
# U1-07（用户方案 A 授权）注入点修正：冻结 CommerceRuntime.create 读取 KB
# manifest——损坏 manifest 副本会打断 commerce 入口（RESOURCE_INIT_FAILED），
# 违背冻结场景「commerce 部分保持真实」。改注入 KB 查询路径（CommerceKnowledge.query
# 进程内替换为真实异常抛出；KB 版本/manifest 文件零触碰）——commerce planner 的
# KB 块显式降级继续，knowledge 子层与知识查询路径如实失败。
# ---------------------------------------------------------------------------
def phase_fl06(roots: dict, params: dict) -> dict:
    import importlib
    patched = []
    for mod_name, cls_name in (
        ("commerce_knowledge", "CommerceKnowledge"),
        ("services.commerce_knowledge", "CommerceKnowledge"),
        ("commerce_knowledge_v2", "CommerceKnowledgeV2"),
        ("services.commerce_knowledge_v2", "CommerceKnowledgeV2"),
    ):
        try:
            mod = importlib.import_module(mod_name)
        except Exception:
            continue
        cls = getattr(mod, cls_name, None)
        if cls is None or not hasattr(cls, "query"):
            continue
        orig = cls.query
        err_cls = getattr(mod, "KnowledgeNotReady", None)

        def _make_broken(ec):
            def _broken(self, knowledge_type, question, **kw):
                if ec is not None:
                    raise ec("KNOWLEDGE_SEMANTIC_UNAVAILABLE", "u107-fixture: kb query path broken")
                raise RuntimeError("u107-fixture: kb query path broken")
            return _broken

        cls.query = _make_broken(err_cls)
        patched.append((cls, orig))
    rec: dict = {"boundary": "fixture", "injection_point":
                  "commerce_knowledge.CommerceKnowledge.query → 进程内替换为真实"
                  "异常（KNOWLEDGE_SEMANTIC_UNAVAILABLE；KB manifest/版本文件零"
                  "触碰；commerce 链不受注入影响，knowledge 查询路径如实失败）"}
    try:
        rt = _mk_runtime(roots["conversations"], roots["runtime"], params.get("model"))
        out = rt.ask("2018年6月经营概况，并解释m01口径。",
                      thread_id=uuid.uuid4().hex, mode="supervisor")
        rec["routed"] = out.get("routed")
        rec["capability_effective"] = out.get("capability_effective")
        rec["answer_head"] = str(out.get("answer") or "")[:800]
        summary = out.get("commerce_summary") or {}
        tid = summary.get("task_id") or out.get("task_id")
        conv = out.get("conversation_id")
        rec["task_id"], rec["conversation_id"] = tid, conv
        if tid and conv:
            g = rt.capability.get(conv, tid)
            rec["commerce_state"] = g.get("state")
            v = rt.capability.verified_result_ref(conv, tid)
            rec["commerce_verified"] = v.get("verified")
            rec["report_sha256"] = v.get("report_sha256")
            rp = v.get("result_ref")
            if rp and Path(rp).is_file():
                rep = json.loads(Path(rp).read_text(encoding="utf-8"))
                ex = (((rep.get("stats") or {}).get("monthly") or {})
                       .get("executions") or [None])[0]
                cols = (ex or {}).get("columns") or []
                rows = (ex or {}).get("rows") or []
                rec["commerce_core"] = (
                    {c: rows[0][i] for i, c in enumerate(cols)}
                    if rows and cols else None)
        gr = out.get("guard_response") or {}
        rec["guard_status"] = (out.get("guard") or {}).get("status")
        rec["response_status"] = gr.get("status")
        rec["unavailable"] = gr.get("unavailable")
        rec["kb_failure_visible"] = any(
            "KB" in json.dumps(u, ensure_ascii=False) or
            "knowledge" in json.dumps(u, ensure_ascii=False).lower()
            or "不可用" in json.dumps(u, ensure_ascii=False)
            for u in (gr.get("unavailable") or [])) or \
            ("不可用" in rec["answer_head"]) or ("KB" in rec["answer_head"])
        rec["core_rows"] = (gr.get("sections") or {}).get("core_numbers", {}) \
            .get("rows", [])
        rt.shutdown()
    finally:
        for cls, orig in patched:
            cls.query = orig
    return rec


# ---------------------------------------------------------------------------
# FL-07：search 端点不可达（specialists 接缝替换；commerce 部分保持真实）
# ---------------------------------------------------------------------------
def phase_fl07(roots: dict, params: dict) -> dict:
    # 生产 specialists 在调用点懒加载 `from tavily import TavilyClient`
    # （api/agent/unified/specialists.py:317），模块属性 SP.TavilyClient 不存在；
    # 接缝补丁必须落在 tavily 模块属性上（语义等同：构造调用被替换）。
    import tavily as _tavily_mod
    orig_client = _tavily_mod.TavilyClient

    class _DeadEndpointTavily:
        """不可达 Tavily 端点替身：真实 httpx 传输到 127.0.0.1:1（拒绝连接），
        失败语义与真实 SDK 一致（异常冒泡→web_research_pack 如实捕获）。"""

        def __init__(self, *a, **kw):
            self.base_dead = "http://127.0.0.1:1"

        def search(self, **kw):
            import httpx
            with httpx.Client(trust_env=False, timeout=httpx.Timeout(5, connect=2)) \
                    as client:
                resp = client.post(self.base_dead + "/search", json={"q": kw})
            return resp.json()

    _tavily_mod.TavilyClient = _DeadEndpointTavily
    rec: dict = {"boundary": "fixture", "injection_point":
                  "tavily.TavilyClient 接缝替换（specialists 调用点懒加载）→ "
                  "真实 httpx POST http://127.0.0.1:1/search（不可达端点真实传输；"
                  "共享 Tavily 未触碰）"}
    try:
        rt = _mk_runtime(roots["conversations"], roots["runtime"], params.get("model"))
        out = rt.ask("2017年11月配送超时情况；补充2018年物流行业背景。",
                      thread_id=uuid.uuid4().hex, mode="supervisor")
        rec["routed"] = out.get("routed")
        rec["answer_head"] = str(out.get("answer") or "")[:800]
        summary = out.get("commerce_summary") or {}
        tid = summary.get("task_id") or out.get("task_id")
        conv = out.get("conversation_id")
        rec["task_id"], rec["conversation_id"] = tid, conv
        if tid and conv:
            g = rt.capability.get(conv, tid)
            rec["commerce_state"] = g.get("state")
            v = rt.capability.verified_result_ref(conv, tid)
            rec["commerce_verified"] = v.get("verified")
            rp = v.get("result_ref")
            if rp and Path(rp).is_file():
                rep = json.loads(Path(rp).read_text(encoding="utf-8"))
                ex = (((rep.get("stats") or {}).get("logistics") or {})
                       .get("executions") or (((rep.get("stats") or {})
                                                .get("monthly") or {})
                                               .get("executions") or [None]))[0]
                cols = (ex or {}).get("columns") or []
                rows = (ex or {}).get("rows") or []
                rec["commerce_core"] = ({c: rows[0][i] for i, c in enumerate(cols)}
                                         if rows and cols else None)
        gr = out.get("guard_response") or {}
        rec["response_status"] = gr.get("status")
        rec["unavailable"] = gr.get("unavailable")
        rec["research_failure_visible"] = \
            (("检索" in rec["answer_head"]) and ("不可用" in rec["answer_head"])) or \
            bool(gr.get("unavailable")) or \
            ("失败" in rec["answer_head"]) or ("无法" in rec["answer_head"])
        rec["fabrication_check"] = {
            "has_url_in_answer": "http" in rec["answer_head"],
            "note": "无真实检索成功证据时回答不得含编造来源 URL/背景句"}
        rec["core_rows"] = (gr.get("sections") or {}).get("core_numbers", {}) \
            .get("rows", [])
        rt.shutdown()
    finally:
        _tavily_mod.TavilyClient = orig_client
    return rec


# ---------------------------------------------------------------------------
# CI-06：许可释放 7 turn（真实 Worker/TaskStore/PermitReleaseRule + fixture runner）
# ---------------------------------------------------------------------------
def phase_ci06(roots: dict, params: dict) -> dict:
    import commerce_model as CM
    from services.unified_commerce_adapter import CommerceAnalysisCapability
    from services.unified_dispatcher import GlobalExecutionDispatcher
    from services.unified_tasks import UnifiedTaskSpace
    from agent.unified import budget as UB

    rec: dict = {"boundary": "fixture",
                  "injection_point": "t1=commerce_model.resolve_config 不可达端点；"
                  "t2=capability.runner 受控慢 cancel 感知 runner；t3=同题 dedup 复用；"
                  "t4=真实 runner；t5/t6=capability.runner clarify fixture runner；"
                  "t6b=真实 runner；t7=capability.runner 慢 runner+观察者置 "
                  "awaiting_clarification（TaskStore 真实迁移）；"
                  "全部释放断言取自 dispatcher 观测与 TaskStore 行实读（零手填）",
                  "turns": []}
    disp = GlobalExecutionDispatcher(capacity=2)
    cap = CommerceAnalysisCapability(roots["conversations"], dispatcher=disp,
                                      require_turn_budget=False)
    from agent.unified.conversation import ConversationSession
    conv_id = None

    def new_session():
        nonlocal conv_id
        from agent.unified.contract import new_conversation_id
        conv_id = new_conversation_id()
        return ConversationSession(roots["conversations"], conv_id, capability=cap)

    def snap(tag, extra=None):
        st = disp.stats()
        item = {"tag": tag, "available_slots": st["available_slots"],
                 "inflight": st["inflight"], "queues": st["queues"],
                 "ts": now_utc()}
        if extra:
            item.update(extra)
        rec["turns"].append(item)
        return item

    def obs_of(tid):
        o = disp.observation(tid) or {}
        return {k: o.get(k) for k in ("dispatched", "runner_entered",
                                       "runner_exited", "worker_future_done",
                                       "released", "release_reason",
                                       "state_at_release")}

    def wait_release(tid, timeout_s=60):
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout_s:
            o = disp.observation(tid) or {}
            if o.get("released"):
                return True
            time.sleep(0.1)
        return False

    # ---- 注入①：t1 模型不可达 ----
    orig_cfg = CM.resolve_config
    dead = dict(orig_cfg())
    dead["resolved_base_url"] = "http://127.0.0.1:1"
    CM.resolve_config = lambda: dead
    s = new_session()
    try:
        b = UB.begin_turn_budget("turn_" + uuid.uuid4().hex[:32])
        out = s.ask("2018年6月经营概况。", budget=b,
                     deadline=UB.TurnDeadline(b.turn_id))
        t1 = out.get("task_id")
        snap("t1_after", {"task_id": t1, "state": out.get("state"),
                           "expect": "failed_model_unavailable",
                           "observation": obs_of(t1)})
        CM.resolve_config = orig_cfg
        disp._sweep_releases()
        snap("t1_released", {"released": wait_release(t1, 20),
                              "observation": obs_of(t1)})

        # ---- t2：受控慢 runner + 真实取消路径（capability.submit + 定时取消） ----
        def slow_cancel_runner(question_raw, task_id, **kw):
            t0 = time.monotonic()
            cc = kw.get("cancel_check")
            while time.monotonic() - t0 < 15:
                if cc and cc():
                    break
                time.sleep(0.15)
            d = Path(kw["out_dir"])
            d.mkdir(parents=True, exist_ok=True)
            status = "cancelled" if (cc and cc()) else "complete_verified"
            (d / "decision.json").write_text(json.dumps(
                {"status": status}, ensure_ascii=False), encoding="utf-8")
            return {"status": status, "decision": {"status": status}}
        cap.runner = slow_cancel_runner
        b2 = UB.begin_turn_budget("turn_" + uuid.uuid4().hex[:32])
        dl2 = UB.TurnDeadline(b2.turn_id)
        sub2 = cap.submit(conversation_id=conv_id, turn_id=b2.turn_id,
                           user_utterance="全期品类销售贡献Top10。",
                           resolved_question="全期品类销售贡献Top10。",
                           turn_budget=b2, turn_deadline=dl2)
        t2 = sub2["task_id"]
        timer = threading.Timer(1.5, lambda: cap.cancel(conv_id, t2))
        timer.start()
        state2 = disp.wait_settled(cap.space(conv_id), t2, timeout_s=60)
        timer.join(timeout=10)
        wait_release(t2, 20)   # snap 前等许可释放（观测时序；t3 断言依赖其收敛）
        snap("t2_after", {"task_id": t2, "state": state2,
                           "expect": "cancelled（真实取消路径）",
                           "observation": obs_of(t2)})
        cap.runner = None

        # ---- t3：同题复用（不占许可） ----
        slots_before = disp.stats()["available_slots"]
        b3 = UB.begin_turn_budget("turn_" + uuid.uuid4().hex[:32])
        out3 = s.ask("2018年6月经营概况。", budget=b3,
                      deadline=UB.TurnDeadline(b3.turn_id))
        snap("t3_after", {"task_id": out3.get("task_id"),
                           "outcome": out3.get("outcome"),
                           "state": out3.get("state"),
                           "slots_before": slots_before,
                           "expect_outcome": "dedup_existing",
                           "observation": obs_of(out3.get("task_id"))})

        # ---- t4：真实提交（真实 LLM+Doris）证明无泄漏 ----
        b4 = UB.begin_turn_budget("turn_" + uuid.uuid4().hex[:32])
        out4 = s.ask("2017年11月配送超时情况。", budget=b4,
                      deadline=UB.TurnDeadline(b4.turn_id, deadline_seconds=175))
        disp._sweep_releases()                  # 与 t1 同一观测纪律：snap 前显式 sweep
        wait_release(out4.get("task_id"), 20)   # snap 前等许可释放（观测时序）
        snap("t4_after", {"task_id": out4.get("task_id"),
                           "state": out4.get("state"),
                           "expect": "succeeded",
                           "observation": obs_of(out4.get("task_id"))})

        # ---- t5/t6：clarify fixture runner（执行收口后释放；不占死容量） ----
        def clarify_runner(question_raw, task_id, **kw):
            d = Path(kw["out_dir"])
            d.mkdir(parents=True, exist_ok=True)
            (d / "decision.json").write_text(json.dumps(
                {"status": "clarify"}, ensure_ascii=False), encoding="utf-8")
            return {"status": "clarify", "decision": {"status": "clarify"}}
        cap.runner = clarify_runner
        b5 = UB.begin_turn_budget("turn_" + uuid.uuid4().hex[:32])
        out5 = s.ask("2018年6月经营概况。（fixture流程产生澄清：缺月份→clarification_pending，runner真实退出后任务持久态=awaiting_clarification）", budget=b5,
                      deadline=UB.TurnDeadline(b5.turn_id))
        t5 = out5.get("task_id")
        snap("t5_after", {"task_id": t5, "state": out5.get("state"),
                           "expect": "awaiting_clarification（runner 真实退出后）",
                           "observation": obs_of(t5)})
        released5 = wait_release(t5, 20)
        snap("t5_released", {"released": released5, "observation": obs_of(t5)})

        b6 = UB.begin_turn_budget("turn_" + uuid.uuid4().hex[:32])
        out6 = s.ask("2017年11月配送超时情况。（第二个fixture澄清执行同上收口；随后紧接一条真实提交验证容量承接）", budget=b6,
                      deadline=UB.TurnDeadline(b6.turn_id))
        t6 = out6.get("task_id")
        released6 = wait_release(t6, 20)
        snap("t6_after", {"task_id": t6, "state": out6.get("state"),
                           "released": released6, "observation": obs_of(t6)})
        cap.runner = None

        # t6b：紧接真实提交验证容量承接
        b6b = UB.begin_turn_budget("turn_" + uuid.uuid4().hex[:32])
        out6b = s.ask("2018年7月的订单差评率是多少？", budget=b6b,
                       deadline=UB.TurnDeadline(b6b.turn_id, deadline_seconds=175))
        wait_release(out6b.get("task_id"), 20)   # snap 前等许可释放（观测时序）
        snap("t6b_after", {"task_id": out6b.get("task_id"),
                            "state": out6b.get("state"),
                            "expect": "succeeded（容量承接真实成功）",
                            "observation": obs_of(out6b.get("task_id"))})

        # ---- t7：慢 runner + 观察者置 awaiting_clarification（runner 未退出） ----
        t7_state_seen = {"awaiting_while_running": None,
                          "may_release_while_running": None}
        def slow_observe_runner(question_raw, task_id, **kw):
            from agent.unified.contract import PermitReleaseRule
            time.sleep(2.0)
            space = cap.space(conv_id)
            ok = space.tasks.transition(task_id, "awaiting_clarification")
            time.sleep(2.5)
            row = space.tasks.get(task_id)
            row = dict(row) if row is not None else None
            o = disp.observation(task_id) or {}
            t7_state_seen["awaiting_while_running"] = (row or {}).get("state")
            t7_state_seen["may_release_while_running"] = PermitReleaseRule.may_release(
                (row or {}).get("state"), bool(o.get("worker_future_done")))
            d = Path(kw["out_dir"])
            d.mkdir(parents=True, exist_ok=True)
            (d / "decision.json").write_text(json.dumps(
                {"status": "complete_verified"}, ensure_ascii=False),
                encoding="utf-8")
            return {"status": "complete_verified",
                     "decision": {"status": "complete_verified"}}
        cap.runner = slow_observe_runner
        b7 = UB.begin_turn_budget("turn_" + uuid.uuid4().hex[:32])
        out7 = s.ask("2018年7月各品类销售额。", budget=b7,
                      deadline=UB.TurnDeadline(b7.turn_id))
        t7 = out7.get("task_id")
        released7 = wait_release(t7, 30)
        space = cap.space(conv_id)
        row7 = space.tasks.get(t7)
        row7 = dict(row7) if row7 is not None else None
        o7 = disp.observation(t7) or {}
        from agent.unified.contract import PermitReleaseRule
        snap("t7_after", {"task_id": t7,
                           "awaiting_while_runner_running":
                               t7_state_seen["awaiting_while_running"],
                           "may_release_while_runner_running":
                               t7_state_seen["may_release_while_running"],
                           "released_after_runner_exit": released7,
                           "final_state": (row7 or {}).get("state"),
                           "final_released": bool(o7.get("released")),
                           "observation": obs_of(t7)})
    finally:
        CM.resolve_config = orig_cfg
        disp.shutdown()
    rec["conversation_id"] = conv_id
    return rec


PHASES = {
    "FL-01": phase_fl01,
    "FL-02": phase_fl02,
    "FL-05": phase_fl05,
    "FL-06": phase_fl06,
    "FL-07": phase_fl07,
    "CI-06": phase_ci06,
}


def main() -> int:
    phase = sys.argv[1]
    roots = {"conversations": Path(sys.argv[2]), "runtime": Path(sys.argv[3])}
    params = json.loads(sys.argv[4]) if len(sys.argv) > 4 else {}
    roots["conversations"].mkdir(parents=True, exist_ok=True)
    roots["runtime"].mkdir(parents=True, exist_ok=True)
    fn = PHASES[phase]
    t0 = time.monotonic()
    try:
        rec = fn(roots, params)
        rec["ok"] = True
    except Exception as e:  # noqa: BLE001 — 失败如实落盘（保留分母）
        rec = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:400]}",
                "boundary": "fixture", "phase": phase}
    rec["phase"] = phase
    rec["duration_s"] = round(time.monotonic() - t0, 1)
    rec["finished_at_utc"] = now_utc()
    sys.stdout.write("@@RESULT@@" + json.dumps(rec, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
