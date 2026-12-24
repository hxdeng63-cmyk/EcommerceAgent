# -*- coding: utf-8 -*-
"""M6-B5 candidate3 新增真实状态流回归（B5-CLARIFICATION-03）。

范围（与原 40 测试互补，不改其断言）：
- 真实 UnifiedTaskSpace + 真实 CommerceWorker（candidate3 源）+ 真实 GlobalExecutionDispatcher
  + 真实 unified_commerce_adapter + 真实 ConversationSession（candidate3 源）串联；
- 仅模型/SQL/连接工厂为离线替身（FakeModel / FakeRunTool / RefusingConnectionFactory，
  与原测试同一套 fakes）；零真实 HTTP/SQL/RAGFlow/embedding/模型/provider/子代理；
- direct 与 mixed 两条分支均覆盖；mixed 走真实 specialists summary 桥
  （commerce_compiled_subagent → capability.submit → 真实 worker → verified_result_ref）；
- 澄清码按类型化判定恢复参数（非 ANALYSIS_ 前缀），不统填月份、不猜日期。

钉死面：本模块额外把 agent.unified.conversation / unified_tasks / commerce_worker
钉到 candidate3/source（必须在导入原测试模块之前安装 finder）。
"""
from __future__ import annotations

import hashlib
import importlib
import importlib.abc
import importlib.util
import json
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent            # <candidate>/source/tests
SRC = HERE.parent                                  # <candidate>/source
CAND = SRC.parent                                  # <candidate>
ROOT = CAND.parents[2]                             # 项目根（只读复用）

for _p in (str(ROOT), str(ROOT / "services")):
    while _p in sys.path:
        sys.path.remove(_p)
sys.path[:0] = [str(SRC / "services"), str(SRC), str(ROOT / "services"), str(ROOT)]

# ---------------------------------------------------------------------------
# 额外钉死：本轮修改的三个模块必须来自 candidate3/source（root 同名模块不得截胡）
# ---------------------------------------------------------------------------
_EXTRA_CAND_FILES = {
    "agent.unified.conversation": SRC / "agent" / "unified" / "conversation.py",
    "unified_tasks": SRC / "services" / "unified_tasks.py",
    "commerce_worker": SRC / "services" / "commerce_worker.py",
}


class _ExtraCandidateFinder(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):   # noqa: D401
        f = _EXTRA_CAND_FILES.get(name)
        return importlib.util.spec_from_file_location(name, f) if f is not None else None


sys.meta_path.insert(0, _ExtraCandidateFinder())

import test_m6_b5_analysis_entry as BASE        # noqa: E402  (复用其钉死/fakes/AS 见证)
import agent.unified.conversation as UCOV       # noqa: E402  (candidate3)
import unified_tasks as UT                      # noqa: E402  (candidate3)
import commerce_worker as CW                    # noqa: E402  (candidate3)
import unified_dispatcher as UD                 # noqa: E402  (root，只读复用)
from agent.unified.contract import (            # noqa: E402
    new_capability_call_id,
    new_conversation_id,
    new_parent_task_id,
    new_turn_id,
)

AS = BASE.AS
ASE = BASE.ASE
CAE = BASE.CAE
CME = BASE.CME
UCA = BASE.UCA
USPEC = BASE.USPEC
UCTX = BASE.UCTX

ANALYSIS_CHAIN = "analysis_surface_v1"
PROD_METRIC_ENTRY_SHA256 = "3b484b42cab1ce68f4d8bd15c32f3554ee37e2c6d11317b997cfe73854f1c2e4"
SETTLED = {"succeeded", "failed", "cancelled", "awaiting_clarification", "interrupted"}


class _Budget:
    """turn 预算替身（无模型计费；仅需 turn_id 通过 validate_id）。"""

    def __init__(self, turn_id: str):
        self.turn_id = turn_id


class _Deadline:
    def __init__(self, seconds: float = 60.0):
        self._s = seconds

    def remaining_s(self) -> float:
        return self._s


def _wait_state(space, task_id: str, *, timeout_s: float = 30.0) -> str:
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        row = space.tasks.get(task_id)
        if row is not None and row["state"] in SETTLED:
            return row["state"]
        time.sleep(0.05)
    raise AssertionError(f"task not settled within {timeout_s}s: {task_id}")


class _FlowBase(unittest.TestCase):
    """真实链路装配（每 open() 一组新对象 = 模拟一次进程/会话重启）。"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="m6b5c3_flow_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.conv_root = self.tmp / "conversations"
        self.conv_id = new_conversation_id()
        self.run_tool = BASE.FakeRunTool()

    def _open(self, *, orchestrator=None):
        dispatcher = UD.GlobalExecutionDispatcher()
        cap = UCA.CommerceAnalysisCapability(
            self.conv_root, dispatcher=dispatcher,
            planner_factory=lambda: BASE.FakeEntryPlanner(),
            recover_on_open=True, require_turn_budget=False)
        space = cap.space(self.conv_id)
        fns = BASE.refusing_fns(self.run_tool)

        def _runner(question_raw, task_id, **kw):
            # 唯一离线缝：注入 fake 工具/连接工厂；分类/规划/图/worker/持久全为真实实现
            kw["fns"] = fns
            return cap._effective_runner(question_raw, task_id, **kw)

        space.runner = _runner
        session = UCOV.ConversationSession(
            self.conv_root, self.conv_id, capability=cap, recover=True,
            orchestrator=orchestrator)
        return dispatcher, cap, session

    def _close(self, dispatcher, session):
        try:
            session.shutdown()
        finally:
            dispatcher.shutdown()

    def _ask(self, session, text: str) -> dict:
        return session.ask(text, budget=_Budget(new_turn_id()), deadline=_Deadline(60.0))

    def _diag(self, cap, out: dict) -> str:
        """失败时给出有界证据（真实 task row + 本轮澄清对象），不吞错误。"""
        row = None
        try:
            r = cap.space(self.conv_id).tasks.get(out.get("task_id"))
            row = ({k: r[k] for k in ("state", "error_code", "error_message_masked",
                                      "progress_node", "plan_ref", "result_ref")}
                   if r is not None else None)
        except Exception as e:  # noqa: BLE001
            row = f"diag_error: {e!r}"
        return json.dumps({"out_state": out.get("state"), "row": row,
                           "clarification": out.get("clarification")}, ensure_ascii=False)


class T09Provenance(_FlowBase):
    def test_new_modules_pinned_to_candidate_source(self):
        for name, mod in (("agent.unified.conversation", UCOV), ("unified_tasks", UT),
                          ("commerce_worker", CW)):
            p = Path(mod.__file__).resolve()
            self.assertTrue(str(p).startswith(str(SRC.resolve())), (name, str(p)))
        # 真实 dispatcher 使用的 Worker 类即候选 Worker（root dispatcher 只读复用）
        self.assertIs(UD.CommerceWorker, CW.CommerceWorker)
        self.assertEqual(CW.ANALYSIS_CHAIN, ASE.CHAIN)
        self.assertEqual(CW.ANALYSIS_CHAIN, ANALYSIS_CHAIN)

    def test_root_dependencies_stay_root_and_production_entry_restored(self):
        for mod in (AS, UD, importlib.import_module("agent.unified.contract")):
            p = Path(mod.__file__).resolve()
            self.assertTrue(str(p).startswith(str(ROOT)), str(p))
        entry = SRC / "services" / "commerce_metric_entry.py"
        self.assertEqual(hashlib.sha256(entry.read_bytes()).hexdigest(),
                         PROD_METRIC_ENTRY_SHA256)
        self.assertIs(CAE._CME, CME)   # 组合入口委托生产入口，未复制分叉


class T10DirectClarificationStateFlow(_FlowBase):
    """direct 分支：缺 as_of → 持久 pending → 重启会话 → 补 as_of → 原工具计划 ready。"""

    Q1 = "商品 ABC 分级 start=2018-01-01"
    Q2 = "as_of=2018-08-01"

    def test_missing_as_of_persists_then_restart_supplies_as_of_ready(self):
        d1, cap1, s1 = self._open()
        try:
            out1 = self._ask(s1, self.Q1)
            self.assertEqual(out1["state"], "awaiting_clarification", self._diag(cap1, out1))
            self.assertTrue(out1["clarified"])
            clar1 = out1["clarification"]
            self.assertEqual(clar1["code"], "ANALYSIS_PARAM_MISSING")
            self.assertEqual(clar1.get("chain"), ANALYSIS_CHAIN)
            self.assertEqual(clar1.get("tool"), "abc_product")
            self.assertIn("as_of", clar1["message"])
            self.assertNotIn("订单差评率", json.dumps(clar1, ensure_ascii=False))
            self.assertEqual(self.run_tool.calls, [])          # 澄清轮零工具/零 SQL
            row = cap1.space(self.conv_id).tasks.get(out1["task_id"])
            self.assertEqual(row["state"], "awaiting_clarification")
            self.assertEqual(row["error_code"], "ANALYSIS_PARAM_MISSING")   # 原码未被 generic 化
            self.assertTrue(row["plan_ref"])
            v = cap1.verified_result_ref(self.conv_id, out1["task_id"])
            self.assertFalse(v["verified"])
            self.assertEqual(v["clarification"]["code"], "ANALYSIS_PARAM_MISSING")
        finally:
            self._close(d1, s1)

        # ---- 重启：新 dispatcher/adapter/session，同一 SQLite ----
        d2, cap2, s2 = self._open()
        try:
            hist = s2.history()
            self.assertTrue(hist[-1].clarify_pending)
            self.assertEqual(hist[-1].pending_clarification["code"], "ANALYSIS_PARAM_MISSING")
            self.assertEqual(hist[-1].pending_clarification.get("tool"), "abc_product")
            out2 = self._ask(s2, self.Q2)
            self.assertEqual(out2["state"], "succeeded")
            self.assertNotEqual(out2["task_id"], out1["task_id"])
            self.assertEqual(len(self.run_tool.calls), 1)
            call = self.run_tool.calls[0]
            self.assertEqual(call["tool"], "abc_product")       # 原工具
            self.assertEqual(call["params"]["start"], "2018-01-01")
            self.assertEqual(call["params"]["as_of"], "2018-08-01")
            rep = json.loads(Path(out2["result_ref"]).read_text(encoding="utf-8"))
            surf = rep.get("analysis_surface") or {}
            self.assertEqual(surf.get("tool"), "abc_product")
            self.assertEqual((surf.get("params") or {}).get("as_of"), "2018-08-01")
        finally:
            self._close(d2, s2)

    def test_ambiguous_params_keep_typed_code_and_never_fill_month(self):
        for question, code in (
                ("卖家 abc 分级 start=2018-01-01 2018-08-01 2018-09-01", "ANALYSIS_PARAM_AMBIGUOUS"),):
            with self.subTest(code=code):
                self.run_tool.calls.clear()
                d, cap, s = self._open()
                try:
                    out = self._ask(s, question)
                    self.assertEqual(out["state"], "awaiting_clarification",
                                     self._diag(cap, out))
                    self.assertEqual(out["clarification"]["code"], code)
                    self.assertEqual(out["clarification"].get("chain"), ANALYSIS_CHAIN)
                    self.assertEqual(self.run_tool.calls, [])
                    # 月份-only 追问不得被改写成旧口径问句（原 legacy 规则 3 不适用）
                    ctx = UCTX.resolve_turn(s.history(), "2018年6月。")
                    self.assertEqual(ctx.resolved_question, "2018年6月。")
                    self.assertEqual(ctx.detail.get("rule"), "analysis_clarify_followup_unresolved")
                    self.assertEqual(ctx.action, "commerce")
                finally:
                    self._close(d, s)

    def test_unknown_param_is_refused_with_typed_reason_not_month_clarification(self):
        # 分析面固定算法（analysis_surface_entry.build_params）：SPECS 白名单外参数 =
        # AnalysisRefused（fail-closed，不静默丢弃）→ unsupported → failed。类型化原因留在
        # plan.json 的 rejected_reason；不得落 generic 澄清、不得挂缺月 pending、不得改写后续月份追问。
        question = "rfm_segment start=2018-01-01 as_of=2018-08-01 foo=1"
        d, cap, s = self._open()
        try:
            out = self._ask(s, question)
            self.assertEqual(out["state"], "failed", self._diag(cap, out))
            self.assertFalse(out.get("clarified"))
            self.assertIsNone(out.get("clarification"))
            row = cap.space(self.conv_id).tasks.get(out["task_id"])
            self.assertEqual(row["error_code"], "UNSUPPORTED_INTENT")   # worker failed 分支生产行为
            plan = json.loads(Path(row["plan_ref"]).read_text(encoding="utf-8"))
            self.assertEqual(plan["rejected_reason"], "ANALYSIS_PARAM_UNKNOWN")
            self.assertEqual(plan["chain"], ANALYSIS_CHAIN)
            self.assertEqual(plan["tool"], "rfm_segment")
            self.assertEqual(plan["clarifications"], [])
            self.assertEqual(self.run_tool.calls, [])
            self.assertFalse(s.history()[-1].clarify_pending)
        finally:
            self._close(d, s)


class T11MixedClarificationViaRealSummaryBridge(_FlowBase):
    """mixed 分支：真实 specialists summary 桥（不 fake summary 字段）。"""

    # 首个统计分句必须**就是**分析问句（_commerce_question 取首个统计分句交给 commerce
    # 能力）：「经营概况」=统计锚位（commerce），「解释一下口径」=知识分句（knowledge）
    # → needs=[commerce, knowledge] → mixed；分析参数仍缺 as_of → 原工具澄清。
    Q1 = "abc_product 经营概况 start=2018-01-01，并解释一下口径"
    Q2 = "as_of=2018-08-01"

    @staticmethod
    def _orchestrator(session, ctx, budget, deadline):
        from langchain_core.messages import HumanMessage
        runnable = USPEC.commerce_compiled_subagent(
            session.capability, default_budget=budget, default_deadline=deadline)["runnable"]
        cfg = {"configurable": {
            "u1_budget": budget, "u1_deadline": deadline,
            "u1_conversation_id": session.conversation_id,
            "u1_turn_questions": {
                "raw_question": ctx.raw_question,
                "resolved_question": ctx.resolved_question,
                "commerce_question": (ctx.detail or {}).get("commerce_question"),
                "context": ctx.as_dict()}}}
        out = runnable.invoke({"messages": [HumanMessage(ctx.raw_question)]}, cfg)
        summary = json.loads(out["messages"][-1].content)
        return {"commerce_summary": summary, "sources": [],
                "routed": ["commerce_analysis_agent"], "guard": {"status": "offline_fake"}}

    def test_mixed_clarification_survives_summary_bridge_and_restart(self):
        d1, cap1, s1 = self._open(orchestrator=self._orchestrator)
        try:
            out1 = self._ask(s1, self.Q1)
            self.assertEqual(out1["action"], "mixed", self._diag(cap1, out1))
            self.assertEqual(out1["entry_route"], "conversation_orchestrated")
            self.assertEqual(out1["state"], "awaiting_clarification", self._diag(cap1, out1))
            summary = out1["commerce_summary"]
            self.assertEqual(summary["clarification"]["code"], "ANALYSIS_PARAM_MISSING")
            self.assertEqual(summary["clarification"]["tool"], "abc_product")
            self.assertEqual(summary["clarification"]["chain"], ANALYSIS_CHAIN)
            pend = out1["clarification"]
            self.assertEqual(pend["topic"], "mixed")
            self.assertEqual(pend["code"], "ANALYSIS_PARAM_MISSING")
            self.assertEqual(pend["deferred_question"], self.Q1)
            self.assertEqual(self.run_tool.calls, [])
        finally:
            self._close(d1, s1)

        d2, cap2, s2 = self._open(orchestrator=self._orchestrator)
        try:
            self.assertTrue(s2.history()[-1].clarify_pending)
            out2 = self._ask(s2, self.Q2)
            self.assertEqual(out2["action"], "mixed", self._diag(cap2, out2))
            self.assertEqual(out2["state"], "succeeded", self._diag(cap2, out2))
            self.assertEqual(len(self.run_tool.calls), 1)
            self.assertEqual(self.run_tool.calls[0]["tool"], "abc_product")
            self.assertEqual(self.run_tool.calls[0]["params"]["as_of"], "2018-08-01")
            # 本轮补充随 commerce 子问题一起提交（不丢在混合句的知识分句里）
            self.assertIn("as_of=2018-08-01", out2["commerce_summary"]["question_binding"]["resolved_question"])
        finally:
            self._close(d2, s2)


class T12LegacyCompatibility(_FlowBase):
    """旧链澄清保持 generic AWAITING_CLARIFICATION（worker 逐字兼容）。"""

    def test_worker_keeps_generic_code_for_non_analysis_chain(self):
        space = UT.UnifiedTaskSpace(self.conv_root, self.conv_id, recover=False)

        def _legacy_runner(question_raw, task_id, **kw):
            return {"status": "clarify",
                    "decision": {"status": "clarify", "task_id": task_id},
                    "final_state": {"plan": {"chain": "monthly_ops",
                                             "clarifications": [{"code": "MISSING_MONTH",
                                                                 "message": "缺少统计月份"}]}}}

        worker = CW.CommerceWorker(task_store=space.tasks, event_store=space.events,
                                   output_root=space.output_root, runner=_legacy_runner,
                                   atomic=space.atomic)
        worker.start()
        try:
            q = "看一下经营概况"
            res = space.tasks.create_or_reuse(q, body_hash=UT.canonical_request_hash(q, None))
            tid = res["row"]["task_id"]
            space.register_capability_call(
                turn_id=new_turn_id(), parent_task_id=new_parent_task_id(),
                capability_call_id=new_capability_call_id(), capability="commerce_analysis",
                user_utterance=q, resolved_question=q,
                body_hash=UT.canonical_request_hash(q, None), dedup_key="legacy-dedup",
                child_task_id=tid, store_outcome=res["outcome"])
            worker.submit(tid, q)
            self.assertEqual(_wait_state(space, tid), "awaiting_clarification")
            row = space.tasks.get(tid)
            self.assertEqual(row["error_code"], "AWAITING_CLARIFICATION")
            v = space.verified_result_ref(tid)
            self.assertFalse(v["verified"])
            self.assertEqual(v["clarification"]["code"], "AWAITING_CLARIFICATION")
            self.assertEqual(v["clarification"]["message"], "缺少统计月份")
        finally:
            worker.shutdown(wait=True)

    def test_legacy_missing_month_followup_unchanged(self):
        hist = [UCTX.TurnContext(turn_index=0, raw_question="看一下订单差评率的近况。",
                                 resolved_question="看一下订单差评率的近况。", action="commerce",
                                 clarify_pending=True,
                                 pending_clarification={"topic": "cohort", "code": "MISSING_MONTH",
                                                        "message": "等待用户补充月份"})]
        ctx = UCTX.resolve_turn(hist, "2018年6月。")
        self.assertEqual(ctx.action, "commerce")
        self.assertEqual(ctx.resolved_question, "2018年6月的订单差评率是多少？")
        self.assertEqual(ctx.detail.get("rule"), "clarify_followup")


if __name__ == "__main__":
    unittest.main(verbosity=2)
