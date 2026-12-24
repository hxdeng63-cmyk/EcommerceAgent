# -*- coding: utf-8 -*-
"""U1-03 会话管理与持久化（所有权：agent/unified/conversation.py，新文件）。

- ConversationSession：每 conversation 独占 UnifiedTaskSpace（复用 U1-01 面：paired
  stores、构造期 recover queued/running→interrupted 不重放、worker future 真实收口）
  + 本文件自有 turns 持久库（同 _system 目录；跨真实子进程重启可续）；
- 多轮解析委托 context.resolve_turn（确定性规则）；原话/完整问题/显式与继承条件
  （含 source_turn）/pending_clarification/已验证结果引用全部逐 turn 持久化；
- ask()：knowledge 路由（真实聊天子层）｜unsupported 显式拒答｜commerce 经桥提交
  （本轮 owner 预算绑定，awaiting_clarification+runner 退出即释放许可、不阻挡
  后续答复——ROOT-U1-00-CLARIFY-PERMIT 落地面）；
- 不借用 M5 遗留任务行（store 即会话独占文件）；复用仅同 conversation 同
  resolved_question（冻结 TaskStore 三步语义）。
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (str(REPO / "services"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from unified_commerce_adapter import CommerceAnalysisCapability  # noqa: E402
from unified_tasks import TaskNotInConversation  # noqa: E402
from unified_tasks import UnifiedTaskSpace, now_utc  # noqa: E402

from agent.unified.specialists import _analysis_context_from_refs  # noqa: E402
from agent.unified.context import (  # noqa: E402
    TurnContext,
    _is_analysis_clarification,
    resolve_turn,
)
from agent.unified.contract import (  # noqa: F401
    new_conversation_id,
    validate_conversation_id,
)
# 用户 turn13 选项 A 授权（专门解决 U1-03-R1-B1）：U1 对话路径下注册
# month_overview_2018_07 受控目录键（复用冻结 month_overview 固定只读模板，
# 零新 SQL；645 保护文件字节不变；幂等+授权元数据可审计）
from agent.unified import catalog_ext  # noqa: E402

TURNS_DB_NAME = "unified_turns.sqlite"
BUSY_TIMEOUT_MS = 5000


class ConversationSession:
    """一个 conversation 的多轮会话面（真实子进程关闭重开后可续）。"""

    def __init__(self, conversations_root: str | Path, conversation_id: str | None = None,
                 *, capability: CommerceAnalysisCapability | None = None,
                 knowledge_factory=None, model_name: str | None = None,
                 dispatcher=None, recover: bool = True,
                 orchestrator=None):
        self.root = Path(conversations_root)
        self.conversation_id = validate_conversation_id(
            conversation_id or new_conversation_id())
        # U1 对话路径目录扩展（幂等注册；授权=用户 turn13 选项 A，针对 U1-03-R1-B1；
        # 仅本路径生效，Planner 上下文与 Executor 键查找均运行期可识别）
        self.catalog_extension = catalog_ext.register_authorized_extensions()
        self.space = UnifiedTaskSpace(self.root, self.conversation_id, recover=recover)
        self.turns_db = self.space.tasks_db.parent / TURNS_DB_NAME
        self.capability = capability
        # knowledge_factory(budget, deadline) -> compiled runnable（每轮以本轮 owner
        # 预算重建；模型/中间件同源绑定，不跨轮复用旧预算）
        self.knowledge_factory = knowledge_factory
        self.model_name = model_name
        # U3-01 默认入口编排钩子：orchestrator(session, ctx, budget, deadline) -> out
        # （context.resolve_turn 判为 mixed/research 的轮次经此进入既有能力组合；
        # 同一轮 owner 预算/同一绝对 deadline；None=未接线，诚实回执）
        self.orchestrator = orchestrator
        self._init_turns()

    # ---- 持久层 ----
    def _init_turns(self) -> None:
        self.turns_db.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.turns_db), timeout=BUSY_TIMEOUT_MS / 1000,
                                isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
            conn.execute("""CREATE TABLE IF NOT EXISTS unified_turns (
                turn_index INTEGER PRIMARY KEY,
                raw_question TEXT NOT NULL,
                resolved_question TEXT NOT NULL,
                action TEXT NOT NULL,
                explicit_json TEXT, inherited_json TEXT,
                pending_json TEXT, refs_json TEXT, detail_json TEXT,
                clarify_pending INTEGER NOT NULL DEFAULT 0,
                task_id TEXT, state TEXT,
                created_at_utc TEXT NOT NULL)""")
        finally:
            conn.close()

    def history(self) -> list[TurnContext]:
        conn = sqlite3.connect(str(self.turns_db), timeout=BUSY_TIMEOUT_MS / 1000,
                                isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
            rows = conn.execute("SELECT * FROM unified_turns ORDER BY turn_index").fetchall()
        finally:
            conn.close()
        out: list[TurnContext] = []
        for r in rows:
            out.append(TurnContext(
                turn_index=r["turn_index"], raw_question=r["raw_question"],
                resolved_question=r["resolved_question"], action=r["action"],
                explicit_filters=json.loads(r["explicit_json"] or "{}"),
                inherited_filters=json.loads(r["inherited_json"] or "{}"),
                pending_clarification=json.loads(r["pending_json"]) if r["pending_json"] else None,
                verified_result_refs=json.loads(r["refs_json"] or "[]"),
                clarify_pending=bool(r["clarify_pending"]),
                detail=json.loads(r["detail_json"] or "{}")))
        return out

    def _persist(self, ctx: TurnContext, *, task_id: str | None = None,
                  state: str | None = None) -> None:
        conn = sqlite3.connect(str(self.turns_db), timeout=BUSY_TIMEOUT_MS / 1000,
                                isolation_level=None)
        try:
            conn.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                "INSERT OR REPLACE INTO unified_turns(turn_index, raw_question,"
                " resolved_question, action, explicit_json, inherited_json,"
                " pending_json, refs_json, detail_json, clarify_pending,"
                " task_id, state, created_at_utc) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (ctx.turn_index, ctx.raw_question, ctx.resolved_question, ctx.action,
                  json.dumps(ctx.explicit_filters, ensure_ascii=False),
                  json.dumps(ctx.inherited_filters, ensure_ascii=False),
                  json.dumps(ctx.pending_clarification, ensure_ascii=False)
                  if ctx.pending_clarification else None,
                  json.dumps(ctx.verified_result_refs, ensure_ascii=False),
                  json.dumps(ctx.detail, ensure_ascii=False),
                  1 if ctx.clarify_pending else 0, task_id, state, now_utc()))
            conn.execute("COMMIT")
        finally:
            conn.close()

    # ---- 多轮入口 ----
    def ask(self, user_text: str, *, budget, deadline,
             force_action: str | None = None) -> dict:
        """处理一条用户消息：确定性解析→路由执行→持久化→返回逐项结果。
        预算/截止=本轮 owner（capability.submit 内绑定到实际 child）。
        force_action（U1-07 用户方案 A 授权）：显式能力路由透传（knowledge|
        commerce；默认 None=既有行为 100% 不变）。"""
        history = self.history()
        prior = next((turn for turn in reversed(history) if turn.action in ("commerce", "mixed")
                      and turn.verified_result_refs), None)
        actx = None
        refs = []
        if self.capability is not None and prior is not None:
            refs = ((prior.detail.get("analysis_source_refs") if prior.clarify_pending else None)
                    or prior.verified_result_refs)
            actx = _analysis_context_from_refs(self.capability, {"verified_result_refs": refs}, self.conversation_id)
        ctx = resolve_turn(history, user_text, force_action=force_action, analysis_context=actx)
        analysis_followup = ctx.detail.get("rule") in ("analysis_followup", "analysis_clarify_followup")
        if analysis_followup and actx:
            ctx.verified_result_refs = refs
            ctx.detail["analysis_source_refs"] = refs
        out: dict = {"context": ctx.as_dict(), "conversation_id": self.conversation_id}
        if ctx.clarify_pending and ctx.detail.get("rule") == "analysis_clarify_followup_unresolved":
            pending = ctx.pending_clarification
            self._persist(ctx, state="awaiting_clarification")
            out.update(action=ctx.action, task_id=None, state="awaiting_clarification",
                       clarified=True, clarification=pending, clarification_message=pending["message"])
            return out
        # ---- U3-01 默认入口：能力组合轮次（mixed=两阶段 Supervisor；research=研究
        # 子层）仍先经持久历史→resolve_turn，再交编排钩子；原话/补全问题/条件/任务
        # 状态/已验证引用逐 turn 持久化（不绕过 resolve_turn、不靠 UI 伪装多轮） ----
        if ctx.action in ("mixed", "research"):
            return self._ask_orchestrated(ctx, out, budget, deadline)
        if ctx.action == "unsupported":
            self._persist(ctx)
            out.update({"action": "unsupported", "refusal": ctx.detail,
                         "task_id": None, "state": None})
            return out
        if ctx.action == "knowledge":
            if self.knowledge_factory is None:
                self._persist(ctx)
                out.update({"action": "knowledge", "error": "KNOWLEDGE_FACTORY_MISSING"})
                return out
            from langchain_core.messages import HumanMessage
            runnable = self.knowledge_factory(budget, deadline)
            state = runnable.invoke(
                {"messages": [HumanMessage(content=ctx.resolved_question)]},
                config={"configurable": {"u1_budget": budget, "u1_deadline": deadline,
                                          "u1_conversation_id": self.conversation_id}})
            answer = ""
            for m in reversed(state.get("messages") or []):
                if type(m).__name__ == "AIMessage":
                    answer = str(m.content)[:2000]
                    break
            self._persist(ctx)
            out.update({"action": "knowledge", "answer": answer})
            return out
        # ---- commerce（真实桥） ----
        if self.capability is None:
            self._persist(ctx)
            out.update({"action": "commerce", "error": "CAPABILITY_MISSING"})
            return out
        # ---- U2-01：缺必需月份且无合法继承上下文 → 提交前先澄清（零child/零SQL） ----
        # ctx.clarify_pending 仅由 context.resolve_turn 规则4（近况/最近情况且无月
        # 份，rule=clarify_needed_no_month）置位；该规则先于规则5..9（品类并集/覆盖/
        # 换月/coref/新基线——均携合法继承或完整月份，从不置 clarify_pending）返回，
        # 故本门不会拦截可继承路径。澄清轮持久化 pending 并直接返回
        # awaiting_clarification（task_id=None，零 submit/零 worker/零 SQL）；下轮
        # 规则3（clarify_followup）以纯月补齐合并。旧 worker 真实 awaiting 通路
        # （下方 state==awaiting_clarification 分支）保持不变。
        if ctx.clarify_pending:
            self._persist(ctx, state="awaiting_clarification")
            out.update({"action": "commerce",
                         "state": "awaiting_clarification",
                         "clarified": True,
                         "clarification": ctx.pending_clarification,
                         "clarification_message":
                             "缺少统计月份，请补充要查看的年月（例如：2018年6月）。",
                         "answer": "缺少统计月份，请补充要查看的年月（例如：2018年6月）。",
                         "task_id": None, "outcome": None, "result_ref": None,
                         "report_sha256": None, "owner_turn_id": None,
                         "capability_call_id": None, "cutoff": None,
                         "in_flight": None})
            return out
        context_args = {"analysis_context": actx} if analysis_followup and actx else {}
        sub = self.capability.submit(conversation_id=self.conversation_id,
                                      turn_id=budget.turn_id,
                                      user_utterance=ctx.raw_question,
                                      resolved_question=ctx.resolved_question,
                                      turn_budget=budget, turn_deadline=deadline, **context_args)
        task_id = sub["task_id"]
        remaining = deadline.remaining_s() if deadline is not None else 300.0
        wait_s = max(0.0, min(remaining - 2.0, 300.0))
        cutoff = None
        if wait_s <= 0:
            cutoff = {"reason": "deadline_already_exceeded",
                       "cancel": self.capability.cancel(self.conversation_id, task_id)}
            state = self.capability.get(self.conversation_id, task_id)["state"]
        else:
            try:
                state = self.capability.wait_settled(self.conversation_id, task_id,
                                                      timeout_s=wait_s)
            except TimeoutError:
                cutoff = {"reason": "turn_deadline_wait_timeout",
                           "cancel": self.capability.cancel(self.conversation_id, task_id)}
                state = self.capability.get(self.conversation_id, task_id)["state"]
        v = self.capability.verified_result_ref(self.conversation_id, task_id)
        ref = {"child_task_id": task_id, "result_ref": v.get("result_ref"),
                "report_sha256": v.get("report_sha256"), "state": state,
                "owner_turn_id": sub.get("owner_turn_id")}
        ctx.verified_result_refs = [ref]
        if state == "awaiting_clarification":
            ctx.clarify_pending = True
            clar = v.get("clarification") if isinstance(v, dict) else None
            typed = clar if isinstance(clar, dict) else {}
            # M6-B5（候选）：分析澄清按类型保留（code/message/原链/原工具/原问题），不统填
            # cohort/MISSING_MONTH；类型判定复用 context._is_analysis_clarification（码集合 ∪
            # 原工具 ∪ 原链），不引入 analysis 入口依赖；旧 generic awaiting 行为逐字不变。
            if _is_analysis_clarification(typed):
                pend = {"topic": "analysis",
                        "code": str(typed.get("code") or v.get("error_code")
                                    or "AWAITING_CLARIFICATION")[:64],
                        "message": str(typed.get("message") or "等待用户补充参数")[:300],
                        "child_task_id": task_id, "state": state}
                for _k in ("chain", "tool", "deferred_question"):
                    if typed.get(_k):
                        pend[_k] = str(typed[_k])[:300]
                ctx.pending_clarification = pend
            elif ctx.pending_clarification is None:
                ctx.pending_clarification = {"topic": "cohort", "code": "MISSING_MONTH",
                                              "message": "等待用户补充月份"}
        self._persist(ctx, task_id=task_id, state=state)
        in_flight = None
        dispatcher = getattr(self.capability, "dispatcher", None)
        if dispatcher is not None:
            obs = dispatcher.observation(task_id)
            if obs is not None:
                in_flight = {"worker_future_done": bool(obs.get("worker_future_done")),
                              "released": bool(obs.get("released"))}
        out.update({"action": "commerce", "task_id": task_id,
                     "outcome": sub["outcome"], "state": state,
                     "result_ref": v.get("result_ref"),
                     "report_sha256": v.get("report_sha256"),
                     "owner_turn_id": sub.get("owner_turn_id"),
                     "capability_call_id": sub["capability_call_id"],
                     "cutoff": cutoff, "in_flight": in_flight})
        if state == "awaiting_clarification":
            # M6-B5（候选）：direct 分支同样展示澄清语义（类型化消息；旧 generic 落 cohort 文案）
            _pend = ctx.pending_clarification or {}
            out.update({"clarified": True,
                        "clarification": ctx.pending_clarification,
                        "clarification_message":
                            str(_pend.get("message") or "")[:300] or "等待用户补充参数"})
        return out

    # ---- U3-01 能力组合轮次 ----
    def _ask_orchestrated(self, ctx: TurnContext, out: dict, budget, deadline) -> dict:
        """mixed/research 轮：编排钩子以本轮 owner 预算/截止执行，结果回填并持久化。

        编排一旦开始，其后任意异常（编排本身/结果处理/最终落库/失败落库再失败）
        一律标记 orchestrated_turn：运行时不得整轮自动重试、不得再次调用编排或
        submit（U3-01-PRE-03）。错误原样上抛（不吞错、不假成功）；已产生的子任务
        与引用留在各自持久库，异常对象携带其 child_task_id 供回执透出。"""
        if self.orchestrator is None:
            self._persist(ctx, state="failed")
            out.update({"action": ctx.action, "state": "failed",
                        "task_id": None, "error": "ORCHESTRATOR_MISSING"})
            return out
        try:
            return self._ask_orchestrated_inner(ctx, out, budget, deadline)
        except Exception as e:  # noqa: BLE001 — 编排开始后任何异常均禁止整轮重试
            e.orchestrated_turn = True
            raise

    def _ask_orchestrated_inner(self, ctx: TurnContext, out: dict, budget,
                                deadline) -> dict:
        try:
            res = self.orchestrator(self, ctx, budget, deadline) or {}
        except Exception as e:  # noqa: BLE001 — 失败轮同样落库（落库失败不掩盖原错）
            ctx.detail = {**ctx.detail, "orchestrator_error":
                          str(getattr(e, "code", None) or type(e).__name__)[:64]}
            try:
                self._persist(ctx, state="failed")
            except Exception as pe:  # noqa: BLE001
                ctx.detail = {**ctx.detail, "failed_turn_persist_error":
                              f"{type(pe).__name__}: {str(pe)[:120]}"}
            raise
        res = {k: v for k, v in res.items() if k != "context"}
        summary = res.get("commerce_summary") or {}
        task_id = summary.get("task_id")
        state = summary.get("state")
        if summary.get("verified") and summary.get("result_ref"):
            ctx.verified_result_refs = [{
                "child_task_id": task_id,
                "result_ref": summary.get("result_ref"),
                "report_sha256": summary.get("report_sha256"),
                "state": state, "owner_turn_id": summary.get("budget_owner"),
                "capability": "commerce_analysis_agent",
                "outcome": summary.get("outcome")}]
        elif task_id:
            # 未验证/未成功的真实子任务引用同样保留（可续接、可核状态）
            ctx.verified_result_refs = [{
                "child_task_id": task_id, "result_ref": summary.get("result_ref"),
                "report_sha256": summary.get("report_sha256"), "state": state,
                "owner_turn_id": summary.get("budget_owner"),
                "capability": "commerce_analysis_agent",
                "outcome": summary.get("outcome"), "verified": False}]
        sources = []
        for s in (res.get("sources") or [])[:6]:
            if isinstance(s, dict):
                sources.append({k: s.get(k) for k in (
                    "kind", "doc_id", "publisher", "original_url", "archive_url",
                    "url", "title", "published_at", "published_date",
                    "event_period", "retrieved_at", "content_sha256") if s.get(k)})
        ctx.detail = {**ctx.detail, "routed": res.get("routed"),
                      "research_sources": sources,
                      "guard_status": (res.get("guard") or {}).get("status")}
        if state == "awaiting_clarification":
            # U3-01-PRE-02：真实子任务澄清态 → 持久 pending + 原混合意图挂起
            # （下一轮仅补月份即恢复 mixed；不只保存 state 字段）
            # M6-B5（候选）：消费 summary 桥透出的类型化澄清（specialists 透传），保留
            # code/message/原链/原工具，不统填月份文案；无类型化澄清时旧行为不变。
            ctx.clarify_pending = True
            clar = summary.get("clarification")
            typed = clar if isinstance(clar, dict) else {}
            if _is_analysis_clarification(typed or {"code": summary.get("error_code")}):
                try:
                    owned = self.capability.verified_result_ref(self.conversation_id, task_id)
                except (TaskNotInConversation, ValueError):
                    owned = {}
                same_call = any(
                    call["turn_id"] == budget.turn_id
                    and call["capability_call_id"] == summary.get("capability_call_id")
                    for call in self.space.call_rows_for(task_id)) if owned else False
                if owned.get("state") != "awaiting_clarification" or not same_call:
                    ctx.clarify_pending = False
                    ctx.verified_result_refs = []
                    self._persist(ctx, state="failed")
                    out.update(action=ctx.action, entry_route="conversation_orchestrated",
                               task_id=None, state="failed", error="CLARIFICATION_REFERENCE_INVALID")
                    return out
                typed = owned["clarification"]
            pend = {
                "topic": "mixed",
                "code": str(typed.get("code") or summary.get("error_code")
                            or "MISSING_MONTH")[:64],
                "message": str(typed.get("message")
                               or "经营分析子任务等待补充统计月份")[:300],
                "deferred_question": (ctx.resolved_question if ctx.resolved_question
                                      != ctx.raw_question else ctx.raw_question),
                "resolved_question": ctx.resolved_question,
                "needs": list((ctx.detail or {}).get("needs") or []),
                "child_task_id": task_id, "state": state}
            for _k in ("chain", "tool"):
                if typed.get(_k):
                    pend[_k] = str(typed[_k])[:300]
            ctx.pending_clarification = pend
        try:
            self._persist(ctx, task_id=task_id, state=state)
        except Exception as pe:  # noqa: BLE001 — 已执行子任务不得因落库失败被重跑
            pe.orchestrated_child_task_id = task_id
            raise
        out.update(res)
        out["action"] = ctx.action
        out["entry_route"] = "conversation_orchestrated"
        out["task_id"] = task_id
        out["state"] = state
        if ctx.clarify_pending:
            _pend = ctx.pending_clarification or {}
            # M6-B5（候选）：分析澄清展示原澄清消息；旧缺月澄清文案逐字不变
            _msg = (str(_pend.get("message") or "")[:300]
                    if _is_analysis_clarification(_pend) else "")
            out.update({"clarified": True,
                        "clarification": ctx.pending_clarification,
                        "clarification_message":
                            _msg or "缺少统计月份，请补充要查看的年月（例如：2018年6月）。"})
        return out

    def shutdown(self) -> None:
        dispatcher = getattr(self.capability, "dispatcher", None)
        if dispatcher is not None:
            dispatcher.shutdown()
