"""U3-01 默认入口整合回归（控制性离线集成；不调用真实模型/Doris/检索）。

覆盖：auto 混合请求经持久历史→resolve_turn→既有 Supervisor 的真实路由入口；
缺月先澄清（零 submit/零 SQL）与补月后恢复原混合意图；换月继承；纯研究/纯口径
不误澄清；同 thread 同题去重；thread 隔离；无 thread 回显续接；重启恢复语义；
显式 mode/capability 兼容；HTTP 面 thread_id 校验与异步受理落库。

控制性接缝（均在本测试内注入，生产源码零 fixture）：
- 父模型：脚本化 BaseChatModel（第 1 次请求发 task 路由批，第 2 次合成文本）；
- 研究/知识子层：记录型 RunnableLambda（不触网、不调模型）；
- commerce runner：fixture runner（写受控 report.json；标记 fixture，非实库成绩）。
commerce 提交/去重/links/turns/事件/恢复均为真实 TaskStore 与 dispatcher 路径。
"""

from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from langchain_core.language_models.chat_models import BaseChatModel  # noqa: E402
from langchain_core.messages import AIMessage, HumanMessage  # noqa: E402
from langchain_core.outputs import ChatGeneration, ChatResult  # noqa: E402
from langchain_core.runnables import RunnableLambda  # noqa: E402

from agent.unified.context import resolve_turn  # noqa: E402

MIXED = "2018年6月经营概况，并补充同期巴西物流背景"
MIXED_NO_MONTH = "经营概况，并补充同期巴西物流背景"
WEB_ENV = {
    "capability": "web_research_agent",
    "ok": True,
    "answer": "同期巴西物流背景（测试桩）。",
    "sources": [
        {
            "kind": "web",
            "title": "fixture-source",
            "url": "https://example.invalid/fixture",
            "published_date": "2018-07-13",
        }
    ],
}


def _tc(name, args, cid):
    return {"name": name, "args": args, "id": cid, "type": "tool_call"}


class ScriptedModel(BaseChatModel):
    """脚本化父模型：第 n 次请求回放 script[n-1]（无 HTTP）。"""

    script: list = []
    calls: int = 0

    def __init__(self, script):
        super().__init__(script=list(script))

    @property
    def _llm_type(self) -> str:
        return "u301-fixture-scripted"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        type(self).calls = type(self).calls + 1
        msg = self.script[min(type(self).calls - 1, len(self.script) - 1)]
        msg = AIMessage(content=msg) if isinstance(msg, str) else msg
        return ChatResult(generations=[ChatGeneration(message=msg)])


def _parent_model_for(targets_with_text):
    """targets_with_text=[(subagent_type, description), ...] → 路由批 + 合成文本。"""
    return ScriptedModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    _tc("task", {"description": d, "subagent_type": t}, f"call_{i}")
                    for i, (t, d) in enumerate(targets_with_text)
                ],
            ),
            "已完成路由与汇总（测试桩文本，不含数字）。",
        ]
    )


class _Harness:
    """一次性受控环境：UnifiedRuntime + 父模型/子层/runner 接缝。"""

    def __init__(self):
        self.root = Path(tempfile.mkdtemp(prefix="u301_conv_"))
        self.rtdir = Path(tempfile.mkdtemp(prefix="u301_rt_"))
        self.runner_calls: list[str] = []
        self.research_inputs: list[str] = []
        self.sql_calls = 0
        self.model_calls_at = {}
        self.clarify = False

    def runner(self, question_raw, task_id, **kw):
        self.runner_calls.append(question_raw)
        d = Path(kw["out_dir"])
        d.mkdir(parents=True, exist_ok=True)
        if self.clarify:
            # 受控：真实 planner 的缺月澄清收口形态（decision=clarify，无报告）
            (d / "decision.json").write_text(json.dumps({"status": "clarify"}), encoding="utf-8")
            return {"status": "clarify", "decision": {"status": "clarify"}}
        month = "2018-06"
        import re

        m = re.search(r"(20\d{2})年(\d{1,2})月", question_raw)
        if m:
            month = f"{m.group(1)}-{int(m.group(2)):02d}"
        (d / "report.json").write_text(
            json.dumps(
                {
                    "task_id": task_id,
                    "fixture": True,
                    "note": "U3-01 控制性测试报告，非实库成绩",
                    "chain": "monthly_ops",
                    "stats": {
                        "monthly": {
                            "fixed_params": {"month": month},
                            "executions": [{"columns": ["ym", "revenue", "orders"], "rows": [[month, 1.0, 1]]}],
                        }
                    },
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        return {"status": "complete_verified", "decision": {"status": "complete_verified"}}

    def install(self):
        import agent.unified.specialists as spec
        import agent.unified.supervisor as sup
        from services.unified_runtime import UnifiedRuntime

        real_build = sup.build_supervisor_for_turn
        real_subs = spec.build_turn_subagents
        h = self

        def fake_subs(*, capability, budget, deadline=None, model_name=None):
            subs = real_subs(capability=capability, budget=budget, deadline=deadline, model_name=model_name)
            out = []
            for s in subs:
                if s["name"] == "web_research_agent":

                    def _r(state, config=None):
                        h.research_inputs.append(state["messages"][-1].content)
                        return {"messages": [AIMessage(content=json.dumps(WEB_ENV, ensure_ascii=False))]}

                    out.append({**s, "runnable": RunnableLambda(_r)})
                elif s["name"] == "business_knowledge_agent":
                    out.append(
                        {
                            **s,
                            "runnable": RunnableLambda(
                                lambda state, config=None: {"messages": [AIMessage(content="口径解答（测试桩）。")]}
                            ),
                        }
                    )
                else:
                    out.append(s)
            return out

        def fake_build(**kw):
            ScriptedModel.calls = 0
            if h._model is not None:
                return real_build(**{**kw, "model": h._model})
            return real_build(**kw)

        self._model = None
        self.patches = [
            mock.patch.object(sup, "build_supervisor_for_turn", fake_build),
            mock.patch.object(spec, "build_turn_subagents", fake_subs),
        ]
        for p in self.patches:
            p.start()
        self.rt = UnifiedRuntime(self.root, self.rtdir, runner=self.runner)
        return self

    def script(self, targets_with_text):
        """为本 turn 装配脚本化父模型（经 build_supervisor_for_turn 的 model 形参）。"""
        self._model = _parent_model_for(targets_with_text)
        ScriptedModel.calls = 0

    def stop(self):
        for p in self.patches:
            p.stop()
        self.rt.shutdown()


def _rows(db, sql, args=()):
    conn = sqlite3.connect(str(db))
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]
    finally:
        conn.close()


class TestResolve(unittest.TestCase):
    """解析层（纯函数）：路由/澄清/补全/继承。"""

    def _ctx(self, hist, q):
        return resolve_turn(hist, q)

    def _done(self, q, action="commerce"):
        c = self._ctx([], q)
        c.action = action
        c.verified_result_refs = [{"child_task_id": "ct_x"}]
        return c

    def test_mixed_routes_to_supervisor_with_commerce_clause(self):
        c = self._ctx([], MIXED)
        self.assertEqual(c.action, "mixed")
        self.assertEqual(c.detail["needs"], ["commerce", "research"])
        self.assertEqual(c.detail["commerce_question"], "2018年6月经营概况")
        self.assertEqual(c.raw_question, MIXED)
        self.assertEqual(c.explicit_filters, {"period": "2018-06"})
        for q, cq in (
            (
                "分析2018年6月经营情况，并补充当时（2018年5-6月）巴西物流行业背景，要带官方来源和时间。",
                "分析2018年6月经营情况",
            ),
            ("2017年11月配送超时情况；另外当时（2018年5-6月）巴西物流有什么行业背景？", "2017年11月配送超时情况"),
            ("2018年6月经营概况，并解释其中商品销售额(m01)的口径。", "2018年6月经营概况"),
        ):
            with self.subTest(q=q):
                cc = self._ctx([], q)
                self.assertEqual((cc.action, cc.detail["commerce_question"]), ("mixed", cq))

    def test_pure_paths_and_fast_path_unchanged(self):
        cases = {
            "2018年6月经营概况：金额、订单数、客单价": "commerce",
            "2017年11月配送超时情况": "commerce",
            "全期品类销售贡献Top10": "commerce",
            "2018年6月按卖家所在州（seller_state）拆分的销售额": "unsupported",
            "商品销售额（m01）这个指标是怎么算的？": "knowledge",
            "订单差评率的分母是什么口径？和全评价行差评率有什么区别？": "knowledge",
            "2018年巴西卡车司机罢工是从什么时候开始的？给官方来源和发布时间。": "research",
        }
        for q, action in cases.items():
            with self.subTest(q=q):
                c = self._ctx([], q)
                self.assertEqual(c.action, action)
                self.assertFalse(c.clarify_pending)

    def test_missing_month_clarifies_then_restores_mixed_intent(self):
        c0 = self._ctx([], MIXED_NO_MONTH)
        self.assertTrue(c0.clarify_pending)
        self.assertEqual(c0.pending_clarification["code"], "MISSING_MONTH")
        self.assertEqual(c0.pending_clarification["deferred_question"], MIXED_NO_MONTH)
        c1 = self._ctx([c0], "2018年6月。")
        self.assertEqual(c1.action, "mixed")
        self.assertEqual(c1.raw_question, "2018年6月。")
        self.assertEqual(c1.resolved_question, MIXED)
        self.assertEqual(c1.detail["commerce_question"], "2018年6月经营概况")
        self.assertEqual(c1.explicit_filters, {"period": "2018-06"})
        self.assertEqual(c1.detail["rule"], "clarify_followup")
        # 纯口径/纯公开资料缺月不拦截
        for q in ("订单差评率的分母是什么口径？", "巴西卡车司机罢工的背景"):
            self.assertFalse(self._ctx([], q).clarify_pending, q)

    def test_near_term_boundaries(self):
        # U3-01-PRE-01：纯公开资料的「最近情况」不得改判为经营月份澄清
        pure = self._ctx([], "检索巴西电商最近情况的公开资料")
        self.assertEqual((pure.action, pure.clarify_pending), ("research", False))
        q = "看一下经营近况，并检索同期物流背景"
        c0 = self._ctx([], q)
        self.assertTrue(c0.clarify_pending)
        self.assertEqual(c0.pending_clarification["deferred_question"], q)
        self.assertEqual(self._ctx([c0], "2018年6月。").action, "mixed")
        self.assertEqual(self._ctx([c0], "2018年6月。").resolved_question, "2018年6月" + q)
        # 冻结 MT05 纯经营近况澄清语义不变
        m = self._ctx([], "看一下订单差评率的近况。")
        self.assertEqual(
            (m.action, m.detail["rule"], m.pending_clarification["topic"]),
            ("commerce", "clarify_needed_no_month", "cohort"),
        )
        self.assertEqual(self._ctx([m], "2018年6月。").action, "commerce")

    def test_month_override_and_inherit_on_mixed_base(self):
        base = self._done(MIXED, "mixed")
        c = self._ctx([base], "换成7月呢")
        self.assertEqual(c.action, "mixed")
        self.assertEqual(c.resolved_question, "2018年7月经营概况，并补充同期巴西物流背景")
        self.assertEqual(c.explicit_filters["period"], ["2018-07"])
        self.assertEqual(c.inherited_filters["source_turn"], base.turn_index)
        pure = self._done("2018年6月经营概况。")
        c2 = self._ctx([pure], MIXED_NO_MONTH)
        self.assertEqual(c2.action, "mixed")
        self.assertEqual(c2.resolved_question, MIXED)
        self.assertEqual(c2.inherited_filters, {"period": "2018-06", "source_turn": 1})
        # 既有纯经营多轮语义不变
        m = self._ctx([pure], "换成7月呢")
        self.assertEqual(
            (m.action, m.detail["rule"], m.resolved_question), ("commerce", "month_override", "2018年7月经营概况。")
        )
        k = self._ctx([pure], "客单价这个指标是怎么算的？")
        self.assertEqual(k.action, "knowledge")


class TestRuntime(unittest.TestCase):
    """运行时集成（控制性接缝；真实 TaskStore/links/turns/dispatcher）。"""

    @classmethod
    def setUpClass(cls):
        cls.h = _Harness().install()
        cls.rt = cls.h.rt

    @classmethod
    def tearDownClass(cls):
        cls.h.stop()

    def _ask(self, q, thread=None, **kw):
        self.h.script([("commerce_analysis_agent", "x"), ("web_research_agent", "y")])
        out = self.rt.ask(q, thread_id=thread, **kw)
        self.assertNotIn("error", out, out.get("error"))
        return out

    def _conv(self, thread):
        return self.rt.resolve_conversation(thread)[0]

    def _tasks(self, conv):
        return _rows(
            self.rt.root / conv / "_system" / "commerce_tasks.sqlite",
            "SELECT task_id, state, question_raw FROM commerce_tasks",
        )

    def _turns(self, conv):
        return _rows(
            self.rt.root / conv / "_system" / "unified_turns.sqlite", "SELECT * FROM unified_turns ORDER BY turn_index"
        )

    def test_01_mixed_default_entry_one_task_and_thread_echo(self):
        out = self._ask(MIXED)
        self.assertEqual(out["context"]["action"], "mixed")
        self.assertEqual(out["capability_effective"], "commerce_analysis_agent")
        self.assertEqual(sorted(out["routed"]), ["commerce_analysis_agent", "web_research_agent"])
        self.assertTrue(out["thread_id"])
        conv = self._conv(out["thread_id"])
        self.assertEqual(conv, out["conversation_id"])
        tasks = self._tasks(conv)
        self.assertEqual(len(tasks), 1, tasks)
        self.assertEqual(tasks[0]["state"], "succeeded")
        s = out["commerce_summary"]
        self.assertEqual(s["outcome"], "created")
        self.assertEqual(s["question_binding"]["user_utterance"], MIXED)
        self.assertEqual(s["question_binding"]["resolved_question"], "2018年6月经营概况")
        self.assertEqual(s["conversation_id"], conv)
        link = _rows(
            self.rt.root / conv / "_system" / "unified_links.sqlite",
            "SELECT user_utterance, resolved_question, child_task_id FROM unified_capability_calls",
        )
        self.assertEqual([(r["user_utterance"], r["resolved_question"]) for r in link], [(MIXED, "2018年6月经营概况")])
        t = self._turns(conv)[-1]
        self.assertEqual((t["action"], t["task_id"], t["state"]), ("mixed", s["task_id"], "succeeded"))
        self.assertEqual((t["raw_question"], t["resolved_question"]), (MIXED, MIXED))
        refs = json.loads(t["refs_json"])
        self.assertEqual(refs[0]["child_task_id"], s["task_id"])
        self.assertTrue(Path(refs[0]["result_ref"]).is_file())
        detail = json.loads(t["detail_json"])
        self.assertTrue(detail["research_sources"][0]["url"].startswith("https://"))
        self.assertEqual(out["sources"][0]["url"], WEB_ENV["sources"][0]["url"])
        self.assertGreaterEqual(out["guard"]["numbers_rows"], 2)  # fixture 报告 revenue/orders
        self.assertEqual(out["guard"]["status"], "published", out["guard"]["unavailable"])
        self.assertTrue(out["guard"]["verify"]["ok"])
        self.assertEqual(out["evidence"][0]["url"], WEB_ENV["sources"][0]["url"])
        self.assertEqual(out["category_projection"]["requested_period"], "2018-06")

    def test_02_same_thread_same_question_dedup(self):
        out1 = self._ask(MIXED)
        conv = self._conv(out1["thread_id"])
        out2 = self._ask(MIXED, thread=out1["thread_id"])
        self.assertEqual(out2["conversation_id"], conv)
        self.assertEqual(out2["commerce_summary"]["outcome"], "dedup_existing")
        self.assertEqual(out2["commerce_summary"]["task_id"], out1["commerce_summary"]["task_id"])
        self.assertEqual(len(self._tasks(conv)), 1)
        self.assertEqual(len(self._turns(conv)), 2)

    def test_03_month_override_same_thread(self):
        out = self._ask(MIXED)
        tid = out["thread_id"]
        n0 = len(self.h.runner_calls)
        o2 = self._ask("换成7月呢", thread=tid)
        self.assertEqual(o2["context"]["action"], "mixed")
        self.assertEqual(o2["context"]["resolved_question"], "2018年7月经营概况，并补充同期巴西物流背景")
        self.assertEqual(len(self._tasks(self._conv(tid))), 2)
        self.assertEqual(self.h.runner_calls[n0:], ["2018年7月经营概况"])

    def test_04_clarify_zero_submit_then_one_task(self):
        o1 = self._ask(MIXED_NO_MONTH)
        tid = o1["thread_id"]
        conv = self._conv(tid)
        self.assertEqual((o1["state"], o1["task_id"]), ("awaiting_clarification", None))
        n0 = len(self.h.runner_calls)
        self.assertEqual(self._tasks(conv), [])
        self.assertEqual(ScriptedModel.calls, 0)  # 未进父模型
        t0 = self._turns(conv)[0]
        self.assertTrue(t0["clarify_pending"])
        self.assertEqual(json.loads(t0["pending_json"])["deferred_question"], MIXED_NO_MONTH)
        o2 = self._ask("2018年6月。", thread=tid)
        self.assertEqual(o2["context"]["action"], "mixed")
        self.assertEqual(len(self._tasks(conv)), 1)
        self.assertEqual(self.h.runner_calls[n0:], ["2018年6月经营概况"])
        t1 = self._turns(conv)[1]
        self.assertEqual((t1["raw_question"], t1["resolved_question"]), ("2018年6月。", MIXED))

    def test_05_thread_isolation(self):
        a = self._ask(MIXED_NO_MONTH)
        b = self._ask(MIXED)
        self.assertNotEqual(a["conversation_id"], b["conversation_id"])
        self.assertEqual(self._tasks(a["conversation_id"]), [])
        self.assertEqual(len(self._tasks(b["conversation_id"])), 1)
        self.assertEqual(len(self._turns(a["conversation_id"])), 1)

    def test_06_research_and_knowledge_not_intercepted(self):
        self.rt._research_runnable = lambda budget, deadline: RunnableLambda(
            lambda state: {
                "messages": [AIMessage(content=json.dumps(WEB_ENV))],
                "research_pack": {"results": [dict(WEB_ENV["sources"][0], content="背景正文")]},
            }
        )
        o = self._ask("2018年巴西卡车司机罢工是从什么时候开始的？给官方来源和发布时间。")
        self.assertEqual((o["context"]["action"], o.get("task_id")), ("research", None))
        self.assertEqual(o["capability_effective"], "web_research_agent")
        self.assertEqual(self._turns(o["conversation_id"])[0]["action"], "research")
        self.rt._knowledge_factory = lambda budget, deadline: RunnableLambda(
            lambda state: {"messages": [HumanMessage(content="q"), AIMessage(content="口径解答（测试桩）。")]}
        )
        k = self._ask("客单价这个指标是怎么算的？")
        self.assertEqual((k["context"]["action"], k["answer"]), ("knowledge", "口径解答（测试桩）。"))

    def test_07_explicit_mode_and_capability_compat(self):
        o = self._ask(MIXED, mode="supervisor")
        self.assertEqual(o["mode"], "supervisor")
        self.assertNotIn("entry_route", o)
        n = len(self.h.runner_calls)
        c = self._ask("巴西卡车司机罢工的背景", capability="commerce")
        self.assertEqual(c["capability_effective"], "commerce")
        self.assertEqual(len(self.h.runner_calls), n + 1)
        r = self._ask("巴西卡车司机罢工的背景", capability="research")
        self.assertEqual(r["mode"], "research")
        k = self._ask("2018年6月经营概况", capability="knowledge")
        self.assertEqual(k["capability_effective"], "knowledge")

    def test_08_orchestrated_failure_persisted_no_retry(self):
        calls = []

        def boom(session, ctx, budget, deadline):
            calls.append(1)
            raise RuntimeError("fixture orchestrator failure")

        self.rt._orchestrate_turn = boom
        self.h.script([("commerce_analysis_agent", "x")])
        try:
            o = self.rt.ask(MIXED)
        finally:
            del self.rt._orchestrate_turn
        self.assertEqual(len(calls), 1)
        self.assertEqual(o["error"]["code"], "RuntimeError")
        t = self._turns(o["conversation_id"])[0]
        self.assertEqual((t["action"], t["state"]), ("mixed", "failed"))
        self.assertEqual(self._tasks(o["conversation_id"]), [])

    def test_11_child_awaiting_clarification_keeps_mixed_intent(self):
        # U3-01-PRE-02：真实子任务澄清态 → 持久 pending + 原混合意图；补月恢复 mixed
        self.h.clarify = True
        try:
            o1 = self.h.script([("commerce_analysis_agent", "x")]) or self._ask(MIXED)
        finally:
            self.h.clarify = False
        conv = self._conv(o1["thread_id"])
        self.assertEqual(o1["state"], "awaiting_clarification")
        self.assertTrue(o1["task_id"])
        self.assertTrue(o1["clarified"])
        stored = self._turns(conv)[0]
        self.assertTrue(stored["clarify_pending"])
        pend = json.loads(stored["pending_json"])
        self.assertEqual(
            (pend["deferred_question"], pend["state"], pend["child_task_id"]),
            (MIXED, "awaiting_clarification", o1["task_id"]),
        )
        self.assertEqual(json.loads(stored["refs_json"])[0]["child_task_id"], o1["task_id"])
        # 同月重申：补全问题与原任务同题 → 幂等复用同一澄清态任务（不新建、不假成功）
        o_same = self._ask("2018年6月。", thread=o1["thread_id"])
        self.assertEqual((o_same["context"]["action"], o_same["context"]["resolved_question"]), ("mixed", MIXED))
        self.assertEqual(
            (o_same["commerce_summary"]["outcome"], o_same["state"]), ("dedup_existing", "awaiting_clarification")
        )
        self.assertEqual(len(self._tasks(conv)), 1)
        # 换月补答：原混合意图的月份被替换 → 新任务，mixed 恢复
        o2 = self._ask("2018年7月。", thread=o1["thread_id"])
        self.assertEqual(o2["context"]["action"], "mixed")
        self.assertEqual(o2["context"]["resolved_question"], MIXED.replace("6月", "7月"))
        self.assertEqual(len(self._tasks(conv)), 2)
        self.assertEqual(o2["commerce_summary"]["question_binding"]["resolved_question"], "2018年7月经营概况")

    def _persist_fault(self):
        thread = "fault-" + uuid.uuid4().hex
        session = self.rt._session(self.rt.resolve_conversation(thread)[0])

        def boom(*a, **kw):
            raise sqlite3.OperationalError("controlled post-orchestration persistence fault")

        session._persist = boom
        return thread, session

    def test_12_post_orchestration_persist_fault_no_retry(self):
        # U3-01-PRE-03：编排成功后落库失败 → 诚实错误、不重试、不二次 submit/编排
        thread, s = self._persist_fault()
        conv = s.conversation_id
        n0 = len(self.h.runner_calls)
        o = self.rt.ask(MIXED, thread_id=thread)
        self.assertEqual(o["conversation_id"], conv)
        self.assertEqual(o["error"]["code"], "OperationalError")
        self.assertEqual(o["orchestrated_turn_not_retried"], True)
        self.assertTrue(o["orchestrated_child_task_id"])
        self.assertEqual(len(o["budget_attempts"]), 1)
        self.assertEqual(len(self.h.runner_calls), n0 + 1)
        self.assertEqual(len(self._tasks(conv)), 1)  # 已有子任务保留
        self.assertEqual(ScriptedModel.calls, 2)  # 路由批+合成，各一次

    def test_13_orchestrator_and_persist_both_fail_no_retry(self):
        thread, s = self._persist_fault()
        calls = []

        def boom(session, ctx, budget, deadline):
            calls.append(1)
            raise RuntimeError("controlled orchestrator failure")

        s.orchestrator = boom
        o = self.rt.ask(MIXED, thread_id=thread)
        self.assertEqual(o["error"]["code"], "RuntimeError")  # 原错不被落库错掩盖
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(o["budget_attempts"]), 1)
        self.assertEqual(self._tasks(s.conversation_id), [])

    def test_10_zero_route_is_honest_not_out_of_scope(self):
        self.h._model = ScriptedModel(["直接作答，不派发。"])
        n0 = len(self.h.runner_calls)
        o = self.rt.ask(MIXED)
        self.assertEqual(o["routed"], [])
        self.assertEqual(o["refusal"]["rule"], "orchestrated_no_route")
        self.assertIn("orchestrated_no_route", o["answer"])
        self.assertEqual(o["context"]["action"], "mixed")  # 会话解析轮如实保留
        self.assertEqual(len(self.h.runner_calls), n0)
        self.assertEqual(self._turns(o["conversation_id"])[0]["state"], None)

    def test_09_restart_recovery_interrupted_no_replay(self):
        from services.unified_runtime import UnifiedRuntime

        o = self._ask(MIXED)
        conv = self._conv(o["thread_id"])
        db = self.rt.root / conv / "_system" / "commerce_tasks.sqlite"
        conn = sqlite3.connect(str(db), isolation_level=None)
        conn.execute("UPDATE commerce_tasks SET state='running' WHERE task_id=?", (o["commerce_summary"]["task_id"],))
        conn.close()
        n0 = len(self.h.runner_calls)
        rt2 = UnifiedRuntime(self.h.root, self.h.rtdir, runner=self.h.runner)
        try:
            st = rt2.task_status(o["commerce_summary"]["task_id"])
            self.assertEqual(st["state"], "interrupted")
            self.assertEqual(len(self.h.runner_calls), n0)  # 不自动重放
            self.assertEqual(len(rt2._session(conv).history()), 1)  # turns 可续
        finally:
            rt2.shutdown()


class TestHttp(unittest.TestCase):
    """HTTP 面：thread_id 校验/回显续接/异步受理落库。"""

    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient

        import api.unified_ui_router as uir
        from api.unified_ui_app import create_ui_app

        uir._STATE = None
        cls.h = _Harness().install()
        cls.h.rt.shutdown()
        cls.app = create_ui_app(conversations_root=cls.h.root, runtime_dir=cls.h.rtdir)
        cls.client = TestClient(cls.app)

    def setUp(self):
        self.client.__enter__()
        self.rt = self.app.state.runtime
        self.rt.capability.runner = self.h.runner

    def tearDown(self):
        self.client.__exit__(None, None, None)

    @classmethod
    def tearDownClass(cls):
        import api.unified_ui_router as uir

        uir._STATE = None
        cls.h.stop()

    def _post(self, body):
        self._script()
        return self.client.post("/api/unified/ask", json=body)

    def _script(self):
        self.h.script([("commerce_analysis_agent", "x"), ("web_research_agent", "y")])

    def test_sync_thread_echo_continuation_and_validation(self):
        r1 = self._post({"query": MIXED})
        self.assertEqual(r1.status_code, 200, r1.text)
        b1 = r1.json()
        self.assertNotIn("guard_response", b1)
        self.assertEqual(b1["context"]["action"], "mixed")
        r2 = self._post({"query": MIXED, "thread_id": b1["thread_id"]})
        self.assertEqual(r2.json()["conversation_id"], b1["conversation_id"])
        self.assertEqual(r2.json()["commerce_summary"]["outcome"], "dedup_existing")
        st = self.client.get(f"/api/unified/thread/{b1['thread_id']}/status").json()
        self.assertEqual(len(st["tasks"]), 1)
        hist = self.client.get(f"/api/unified/conversations/{b1['conversation_id']}/history").json()
        self.assertEqual([t["capability"] for t in hist["turns"]], ["mixed", "mixed"])
        self.assertEqual(hist["turns"][0]["raw_question"], MIXED)
        for bad in ({"query": MIXED, "thread_id": ""}, {"query": MIXED, "thread_id": 5}):
            self.assertEqual(self.client.post("/api/unified/ask", json=bad).status_code, 400)
        task = self.client.get(f"/api/unified/ui/task/{b1['commerce_summary']['task_id']}").json()
        self.assertEqual(task["conversation_id"], b1["conversation_id"])

    def test_async_default_submission_persists_turn(self):
        self._script()
        r = self.client.post(
            "/api/unified/ask/async", json={"query": MIXED, "capability": "auto", "mode": "conversation"}
        )
        self.assertEqual(r.status_code, 200, r.text)
        a = r.json()
        self.assertEqual(a["status"], "accepted")
        rec = None
        for _ in range(600):
            rec = self.client.get(f"/api/unified/ui/submission/{a['submission_ref']}").json()
            if rec["status"] == "resolved":
                break
            import time

            time.sleep(0.1)
        self.assertEqual(rec["status"], "resolved", rec)
        self.assertIsNotNone(rec["turn_index"])
        self.assertEqual(rec["routed"], ["commerce_analysis_agent", "web_research_agent"])
        self.assertEqual(rec["turn_state"], "succeeded")
        self.assertEqual(rec["background"][0]["url"], WEB_ENV["sources"][0]["url"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
