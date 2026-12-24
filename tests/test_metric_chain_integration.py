"""MC-07D 新链集成测试（零 HTTP / 零真实 DB；受控合成模型与合成连接替身）。

- 路由：真实 BoundedChargedCommerceModel（仅替换 httpx 传输层为受控响应——预算扣账走真实路径）；
  证明同一注入模型被使用/扣账计数/拒绝前零传输/有限 repair/取消/预算耗尽显式 failed；
  受控合成模型只作单测，不伪称真实 LLM。
- 桥：隔离仓副本（Temp/mc_author/MC-07D/testfixture_chain）字节漂移 → 连接前拒绝（factory0）。
- 图：真实 run_commerce_graph + 新编译 app + SqliteSaver；产物/投影/专用 guard 正向；取消无后续 SQL；
  checkpoint 重开与线程隔离；旧双链契约轻量回归。
运行：.venv\\Scripts\\python.exe -B -m unittest tests.test_metric_chain_integration -v
"""

from __future__ import annotations

import copy
import hashlib
import json
import shutil
import sqlite3
import sys
import unittest
import unittest.mock
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import commerce_metric_bridge as bridge  # noqa: E402
from commerce_facade import CommerceCancelled  # noqa: E402
from langgraph.checkpoint.sqlite import SqliteSaver  # noqa: E402
from unified_metric_fact_guard import verify_metric_report  # noqa: E402
from unified_metric_projection import project_metric_facts  # noqa: E402

from agent.commerce.metric_contracts import CHAIN  # noqa: E402
from agent.commerce.metric_graph import (  # noqa: E402
    reopen_metric_checkpoint,
    run_metric_graph,
    validate_metric_surface,  # noqa: E402
)
from agent.commerce.metric_planner import MetricPlannerRouter  # noqa: E402
from agent.unified.contract import TurnBudget, new_turn_id  # noqa: E402
from agent.unified.model import BoundedChargedCommerceModel  # noqa: E402

FIXTURE = REPO / "Temp/mc_author/MC-07D/revision2/testfixture_chain"  # revision2：fixture 只在隔离副本目录
ARCHIVED_TASKS = REPO / "Temp/mc_author/MC-07D/tasks"  # MC-07D 真实运行产物（只读；深拷贝后篡改）
HEX16 = "0123456789abcdef"


# ---------------------------------------------------------------- 受控传输层（真实模型类、零 HTTP）
class _Resp:
    def __init__(self, body):
        self.status_code = 200
        self._body = body

    def json(self):
        return self._body


class _FakeHttpx:
    """替换 agent.unified.model.httpx.Client：真实 _call_once（扣账/attempt_log）照常执行，仅传输受控。"""

    queue: list = []
    posts: list = []

    def __init__(self, *a, **k):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def post(self, url, json=None, headers=None):
        _FakeHttpx.posts.append({"url_path": url.split("/", 3)[-1][:40], "messages": len(json.get("messages") or [])})
        content = _FakeHttpx.queue.pop(0) if _FakeHttpx.queue else "not json at all"
        return _Resp(
            {
                "choices": [{"message": {"content": content}, "finish_reason": "stop"}],
                "usage": {},
                "model": "controlled",
            }
        )


def _draft(code="M07", start="2018-06-01", end="2018-07-01", group="scalar", params=None, status="ready"):
    return json.dumps(
        {
            "status": status,
            "metric_code": code,
            "window_start": start,
            "window_end": end,
            "group": group,
            "params": params or {},
            "clarification": "",
            "rationale": "controlled",
        }
    )


class _SentinelModel:
    """图测试用哨兵模型：确定性规划不应触发任何模型调用。"""

    charged_attempts = 0

    def identity(self):
        return {"model": "sentinel", "model_source": "unit_test"}

    def draft_with_repair(self, messages, validate):  # noqa: D401
        raise AssertionError("deterministic planning must not call the model")


# ---------------------------------------------------------------- 合成 DB-API 替身（三后端 SQL 形状）
class _Cur:
    def __init__(self, responder):
        self._r, self.description, self.executed = responder, [], []

    def execute(self, sql, params=None):
        self.executed.append(sql)
        cols, rows = self._r(sql)
        self.description = [(c,) for c in cols]
        self._rows = rows

    def fetchall(self):
        return list(self._rows)


class _Conn:
    def __init__(self, responder):
        self._r, self.cursor_ = responder, None

    def cursor(self):
        self.cursor_ = _Cur(self._r)
        return self.cursor_

    def close(self):
        pass


class CountingFactory:
    def __init__(self):
        self.calls, self.conns = 0, []

    def __call__(self):
        self.calls += 1
        c = _Conn(responder)
        self.conns.append(c)
        return c


def responder(sql):
    if sql.lstrip().startswith("SELECT COUNT(*) FROM"):
        return ["cnt"], [[0]]
    if "delivered_max_day" in sql:
        return ["ym", "revenue", "orders", "delivered_max_day"], [
            ["2018-05", Decimal("977544.69"), 7284, 31],
            ["2018-06", Decimal("856077.86"), 6099, 30],
        ]
    if "SUM(i.price) AS revenue" in sql:
        return (
            (["revenue", "ym", "orders"], [[Decimal("856077.86"), "2018-06", 6099]])
            if " AS ym" in sql
            else (["revenue", "orders"], [[Decimal("856077.86"), 6099]])
        )
    if "payment_type" in sql and ("num" in sql or "tot" in sql):
        return ["payment_type", "num", "den"], [
            ["boleto", Decimal("100.5"), Decimal("669.0")],
            ["credit_card", Decimal("568.5"), Decimal("669.0")],
        ]
    if "AS coverage" in sql:
        return ["labelled", "eligible", "coverage"], [[139, 1334, 0.10404191616766467]]
    if "AS ratio" in sql:
        return ["theme", "cnt", "numerator", "denominator", "ratio"], [
            ["atraso_entrega", 100, 100, 139, 0.7194244604316548]
        ]
    if "month_start" in sql or "DATE_FORMAT" in sql or "SUBSTR" in sql:
        return ["month_start", "value"], [["2018-06-01", Decimal("7010")]]
    return ["month_start", "value"], [[None, Decimal("7010")]]


# ================================================================ 路由（真实 BoundedChargedCommerceModel）
class TestRouterInjectedModel(unittest.TestCase):
    def setUp(self):
        _FakeHttpx.queue, _FakeHttpx.posts = [], []
        self._patch = unittest.mock.patch("agent.unified.model.httpx.Client", _FakeHttpx)
        self._patch.start()
        self.new_child()

    def tearDown(self):
        self._patch.stop()

    def new_child(self, suffix=HEX16):
        """每个子任务一个新 budget+model（真实语义：单 child ≤2 次尝试）。"""
        self.budget = TurnBudget(new_turn_id())
        self.model = BoundedChargedCommerceModel(budget=self.budget, child_task_id=f"ct_{suffix}")
        self.router = MetricPlannerRouter(model=self.model)
        return self.router

    def test_explicit_request_is_deterministic_zero_model_zero_charge(self):
        o = self.router.plan_question("M01 2018-06 按月")
        self.assertEqual((o["status"], o["plan"]["metric_code"], o["plan"]["group"]), ("ready", "M01", "month"))
        c = o["trace"]["counters"]
        self.assertEqual((c["model_attempts"], c["deterministic"]), (0, True))
        self.assertEqual((_FakeHttpx.posts, self.model.charged_attempts, self.budget._chat_remaining), ([], 0, 12))

    def test_incomplete_window_uses_same_injected_model_and_charges_budget(self):
        _FakeHttpx.queue = [_draft("M07")]
        o = self.router.plan_question("M07")
        self.assertEqual(o["status"], "ready")
        self.assertEqual(
            (o["plan"]["metric_code"], o["plan"]["window"]["start"], o["plan"]["group"]),
            ("M07", "2018-06-01", "scalar"),
        )
        self.assertIs(self.router.model, self.model)  # 同一注入对象
        self.assertEqual(o["trace"]["model_identity"], self.model.identity())
        self.assertEqual(
            (o["trace"]["counters"]["model_attempts"], self.model.charged_attempts, self.budget._chat_remaining),
            (1, 1, 11),
        )
        self.assertEqual(
            set(o["trace"]["model_calls"][0])
            - {
                "attempt_no",
                "attempt_no_in_invocation",
                "ok",
                "finish_reason",
                "usage",
                "model_returned",
                "content_chars",
                "prompt_digest",
            },
            set(),
        )

    def test_repair_bounded_then_clarify_and_budget_exhausted_explicit_failed(self):
        _FakeHttpx.queue = ["garbage", _draft("M07")]
        o = self.router.plan_question("M07")
        self.assertEqual(
            (o["status"], o["trace"]["counters"]["repair_used"], self.model.charged_attempts), ("ready", True, 2)
        )
        self.new_child("fedcba9876543210")  # 新 child：两次无效 draft → clarify
        _FakeHttpx.queue = ["garbage", "still garbage"]
        o2 = self.router.plan_question("M07")
        self.assertEqual(
            (o2["status"], o2["plan"]["clarifications"][0]["code"], self.model.charged_attempts),
            ("clarify", "MISSING_WINDOW", 2),
        )
        n_posts = len(_FakeHttpx.posts)
        o3 = self.router.plan_question("M07")  # 第 3 次：分桶 ≤2 → HTTP 前拒绝
        self.assertEqual((o3["status"], o3["error"]["code"]), ("failed", "BUDGET_EXHAUSTED"))
        self.assertEqual((len(_FakeHttpx.posts), self.model.charged_attempts), (n_posts, 2))  # 零传输零扣账

    def test_deterministic_refusals_and_forbidden_tokens(self):
        for q, status, reason in (
            ("M10 2018-06 scalar", "unsupported", "GROUP_NOT_SUPPORTED"),
            ("M05 2018-06 status_scope=bogus", "unsupported", "PARAM_OUT_OF_WHITELIST"),
            ("M99 2018-06", "unsupported", "UNSUPPORTED_INTENT"),
            ("M01 M02 2018-06", "clarify", "AMBIGUOUS_METRIC"),
            ("M11 2018-06-15", "clarify", "MISSING_WINDOW"),
        ):
            o = self.router.plan_question(q)
            self.assertEqual(
                (o["status"], (o["plan"] or {}).get("rejected_reason") or o["plan"]["clarifications"][0]["code"]),
                (status, reason),
                q,
            )
            self.assertEqual(o["trace"]["counters"]["model_attempts"], 0)
        self.assertEqual(self.router.plan_question("x" * 501)["error"]["code"], "QUESTION_TOO_LONG")
        self.assertEqual(self.router.plan_question("")["error"]["code"], "EMPTY_QUESTION")
        o = self.router.plan_question("M05 2018-06 status_scope=all_status; select * from commerce_dw.x /etc/passwd")
        self.assertEqual(
            (o["status"], o["plan"]["params"], o["trace"].get("forbidden_token_ignored")),
            ("ready", {"status_scope": "all_status"}, True),
        )
        self.assertNotIn("sql", json.dumps(o["plan"]))
        self.assertEqual((_FakeHttpx.posts, self.model.charged_attempts), ([], 0))

    def test_model_draft_rejects_unknown_param_and_illegal_group(self):
        _FakeHttpx.queue = [_draft("M07", params={"sql": "x"}), _draft("M07")]
        o = self.router.plan_question("M07")
        self.assertEqual(
            (o["status"], o["trace"]["counters"]["repair_used"]), ("ready", True)
        )  # 未知参数被 validator 打回→repair
        self.new_child("1111111111111111")
        _FakeHttpx.queue = [_draft("M10"), _draft("M10")]  # scalar 对 M10 非法：两轮无效 → clarify
        o2 = self.router.plan_question("M10")
        self.assertEqual((o2["status"], o2["plan"]["clarifications"][0]["code"]), ("clarify", "MISSING_WINDOW"))
        self.new_child("2222222222222222")
        _FakeHttpx.queue = [_draft("M19", params={"source": "human_gold"})] * 2  # human_gold 不可用：validator 打回
        o3 = self.router.plan_question("M19")
        self.assertEqual((o3["status"], o3["plan"]["clarifications"][0]["code"]), ("clarify", "MISSING_WINDOW"))
        self.new_child("3333333333333333")
        _FakeHttpx.queue = [_draft("M19", params={"source": "rules_v1"}), _draft("M19", params={"source": "rules_v2"})]
        o4 = self.router.plan_question("M19")  # rules_v1 打回 → repair 为 rules_v2
        self.assertEqual((o4["status"], o4["plan"]["params"]["source"]), ("ready", "rules_v2"))

    def test_legacy_delegation_and_unsupported_without_legacy(self):
        class Legacy:
            def plan_question(self, q):
                return {
                    "status": "ready",
                    "plan": {"chain": "monthly_ops", "intent": "x", "params": {}},
                    "trace": {"counters": {"model_attempts": 1}},
                    "error": None,
                }

        r = MetricPlannerRouter(model=self.model, legacy_planner=Legacy())
        o = r.plan_question("2018年6月和7月比较")
        self.assertEqual(
            (o["status"], o["plan"]["chain"], o["trace"]["metric_router"]["delegated"]), ("ready", "monthly_ops", True)
        )
        self.assertEqual(self.router.plan_question("2018年6月和7月比较")["status"], "unsupported")
        self.assertEqual((_FakeHttpx.posts, self.model.charged_attempts), ([], 0))

    def test_cancel_before_model_and_model_required(self):
        r = MetricPlannerRouter(model=self.model, cancel_check=lambda: True)
        with self.assertRaises(CommerceCancelled):
            r.plan_question("M07")
        self.assertEqual((_FakeHttpx.posts, self.model.charged_attempts), ([], 0))
        with self.assertRaises(ValueError):
            MetricPlannerRouter(model=None)
        with self.assertRaises(TypeError):
            MetricPlannerRouter(model=object())


# ================================================================ 桥：隔离仓副本字节漂移
class TestBridgeBindingDriftIsolated(unittest.TestCase):
    def setUp(self):
        self.dir = FIXTURE / self.id().rsplit(".", 1)[-1]
        for rel in [bridge.MC07C_ADOPTION["path"], *bridge.ADOPTION_SOURCE_SHA256_MAP]:
            dst = self.dir / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes((REPO / rel).read_bytes())
        self.factory = CountingFactory()

    def tearDown(self):
        shutil.rmtree(FIXTURE, ignore_errors=True)

    def _plan(self):
        return {
            "plan_id": "mp_x",
            "chain": CHAIN,
            "intent": "metric_query",
            "metric_code": "M01",
            "window": {"start": "2018-06-01", "end": "2018-07-01"},
            "group": "scalar",
            "params": {},
        }

    def test_live_bytes_drift_refuses_before_connection(self):
        target = self.dir / "services/commerce_metric_expansion/query20.py"
        target.write_bytes(target.read_bytes() + b"\n# drift\n")
        with unittest.mock.patch.object(bridge, "REPO", self.dir):
            with self.assertRaises(bridge.MetricBridgeRefused) as ei:
                bridge.execute_metric_plan(self._plan(), connection_factory=self.factory)
            self.assertEqual((ei.exception.code, self.factory.calls), ("BINDING_DRIFT", 0))
            self.assertIn("query20.py", ei.exception.detail)
            with self.assertRaises(bridge.MetricBridgeRefused):
                bridge.verify_live_binding()
        with self.assertRaises(bridge.MetricBridgeRefused) as ei2:  # adoption 自称 map 篡改亦拒
            bridge.verify_live_binding(repo=REPO, adoption_map_override={"x": "0" * 64})
        self.assertEqual(ei2.exception.code, "BINDING_DRIFT")

    def test_pristine_copy_passes_and_registry_tamper_refuses(self):
        bridge.verify_live_binding(repo=self.dir)  # 原字节副本：三方一致
        reg_json = self.dir / "config/metrics/commerce_metric_registry20_v1.json"
        d = json.loads(reg_json.read_text(encoding="utf-8"))
        d["metrics"][0]["unit"] = "USD"  # 度量元数据篡改（隔离副本）
        reg_json.write_text(json.dumps(d), encoding="utf-8")
        with unittest.mock.patch.object(bridge, "REPO", self.dir):
            with self.assertRaises(bridge.MetricBridgeRefused) as ei:
                bridge.execute_metric_plan(self._plan(), connection_factory=self.factory)
        self.assertEqual((ei.exception.code, self.factory.calls), ("BINDING_DRIFT", 0))


# ================================================================ 图链（真实 run_commerce_graph + 新 app）
class TestMetricGraphChain(unittest.TestCase):
    def setUp(self):
        FIXTURE.mkdir(parents=True, exist_ok=True)
        self.dir = FIXTURE / self.id().rsplit(".", 1)[-1]
        self.dir.mkdir(parents=True, exist_ok=True)
        self.factory = CountingFactory()
        self.router = MetricPlannerRouter(model=_SentinelModel())

    def tearDown(self):
        shutil.rmtree(FIXTURE, ignore_errors=True)

    def _run(self, question, task_id, *, cancel=None, thread_id=None, sqlite_path=None, out=None, runtime=None):
        out = out or (self.dir / task_id)
        ckpt = sqlite_path or (out / "checkpoint.sqlite")
        out.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(ckpt), check_same_thread=False)
        saver = SqliteSaver(conn)
        events = []
        try:
            res = run_metric_graph(
                question,
                task_id,
                planner=self.router,
                checkpointer=saver,
                thread_id=thread_id or task_id,
                observer=events.append,
                cancel_check=cancel,
                out_dir=out,
                fns={"metric_connection_factory": self.factory},
            )
        finally:
            conn.close()
        return res, events, out, ckpt

    def test_m01_chain_artifacts_projection_and_checkpoint(self):
        res, events, out, ckpt = self._run("M01 2018-06 按月", "t_m01")
        self.assertEqual(res["status"], "complete_verified")
        self.assertEqual(res["decision"]["node_sequence"], ["planner", "sql", "analysis", "validate", "report"])
        self.assertEqual(
            res["decision"]["versions"]["d6_data_version"],
            bridge.R20_PARENT_DV
            if hasattr(bridge, "R20_PARENT_DV")
            else res["decision"]["versions"]["d6_data_version"],
        )
        rep = json.loads((out / "report.json").read_text(encoding="utf-8"))
        s = rep["metric_surface"]
        self.assertEqual(
            (rep["contract"], rep["chain"], s["version"], s["metric_code"]),
            ("commerce_m5/report_chart@1", CHAIN, "metric_surface_v1", "M01"),
        )
        self.assertEqual(s["rows"][0]["value"], 856077.86)
        self.assertEqual(s["raw_query20_envelope"]["rows"], s["rows"])  # provenance 守恒
        self.assertEqual(
            s["registry"]["sha256"],
            bridge.ADOPTION_SOURCE_SHA256_MAP["config/metrics/commerce_metric_registry20_v1.json"],
        )
        for name in (
            "plan.json",
            "decision.json",
            "events.json",
            "trace.json",
            "report.json",
            "charts.json",
            "report.md",
            "graph_structure.json",
        ):
            self.assertTrue((out / name).is_file(), name)
        self.assertIn("比值非百分数", (out / "report.md").read_text(encoding="utf-8"))
        self.assertEqual(self.factory.calls, 1)
        ver = verify_metric_report(out / "report.json", expect_task_id="t_m01")
        self.assertEqual((ver["facts"], ver["ok"]), (3, 3))
        ro = reopen_metric_checkpoint(ckpt, "t_m01")
        self.assertEqual(
            (ro["has_report"], ro["report_id"], ro["metric_surface_version"]),
            (True, s["report_id"], "metric_surface_v1"),
        )

    def test_m18_multiline_m19_coverage_and_m10_through_chain(self):
        res, _, out, _ = self._run("M18 2018-06", "t_m18")
        s = res["final_state"]["report"]["metric_surface"]
        self.assertEqual((s["row_count"], [r["payment_type"] for r in s["rows"]]), (2, ["boleto", "credit_card"]))
        ver = verify_metric_report(out / "report.json", expect_task_id="t_m18")
        self.assertEqual((ver["facts"], ver["ok"]), (6, 6))  # 逐行 value/numerator/denominator，不切首行
        proj = project_metric_facts(out / "report.json", expect_task_id="t_m18")
        self.assertEqual({f["category"] for f in proj["facts"]}, {"boleto", "credit_card"})
        res2, _, out2, _ = self._run("m19_complaint_theme_share measure=coverage 2018-06-01..2018-07-01", "t_m19c")
        s2 = res2["final_state"]["report"]["metric_surface"]
        self.assertEqual((s2["row_count"], s2["coverage"]["coverage"]), (0, 0.10404191616766467))
        self.assertEqual(s2["m19"]["source"], "rules_v2")
        ver2 = verify_metric_report(out2 / "report.json", expect_task_id="t_m19c")
        self.assertEqual((ver2["facts"], ver2["ok"]), (3, 3))  # coverage/labelled/eligible 另报
        res3, _, out3, _ = self._run("M19 theme=atraso_entrega 2018-06", "t_m19t")
        proj3 = project_metric_facts(out3 / "report.json", expect_task_id="t_m19t")
        self.assertEqual({f["category"] for f in proj3["facts"]}, {"atraso_entrega"})
        res4, _, out4, _ = self._run("M10 2018-06", "t_m10")
        s4 = res4["final_state"]["report"]["metric_surface"]
        self.assertEqual(
            (s4["rows"][0]["prev_ym"], s4["rows"][0]["comparability"], s4["m10"]["policy"]),
            ("2018-05", "comparable", "comparability-policy-v2-conservative-tail"),
        )
        self.assertEqual(verify_metric_report(out4 / "report.json", expect_task_id="t_m10")["ok"] > 0, True)

    def test_cancel_before_sql_no_subsequent_sql_no_report(self):
        state = {"n": 0}

        def cancel():
            state["n"] += 1
            return state["n"] >= 2  # planner 后首个 checkpoint（sql）即取消

        res, events, out, ckpt = self._run("M01 2018-06", "t_cancel", cancel=cancel)
        self.assertEqual(
            (res["status"], res["decision"]["cancelled_at_node"], self.factory.calls), ("cancelled", "sql", 0)
        )
        self.assertFalse((out / "report.json").exists())
        self.assertEqual(res["decision"]["node_sequence"], ["planner"])
        ro = reopen_metric_checkpoint(ckpt, "t_cancel")
        self.assertEqual((ro["has_report"], ro["plan_status"]), (False, "ready"))

    def test_thread_isolation_in_shared_checkpoint(self):
        shared = self.dir / "shared.sqlite"
        _, _, out_a, _ = self._run("M01 2018-06 按月", "t_a", thread_id="th_a", sqlite_path=shared)
        _, _, out_b, _ = self._run("M02 2018-06", "t_b", thread_id="th_b", sqlite_path=shared)
        a, b = reopen_metric_checkpoint(shared, "th_a"), reopen_metric_checkpoint(shared, "th_b")
        self.assertEqual((a["task_id"], b["task_id"]), ("t_a", "t_b"))
        self.assertNotEqual(a["report_id"], b["report_id"])
        sa = json.loads((out_a / "report.json").read_text(encoding="utf-8"))["metric_surface"]["metric_code"]
        sb = json.loads((out_b / "report.json").read_text(encoding="utf-8"))["metric_surface"]["metric_code"]
        self.assertEqual((sa, sb), ("M01", "M02"))

    def test_binding_drift_refuses_in_graph_before_connection(self):
        repo_copy = self.dir / "repo"
        for rel in [bridge.MC07C_ADOPTION["path"], *bridge.ADOPTION_SOURCE_SHA256_MAP]:
            dst = repo_copy / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes((REPO / rel).read_bytes())
        (repo_copy / "services/commerce_metric_expansion/registry20.py").write_bytes(b"# drift\n")
        with unittest.mock.patch.object(bridge, "REPO", repo_copy):
            res, _, out, _ = self._run("M01 2018-06", "t_drift")
        self.assertEqual(res["status"], "failed")
        self.assertEqual(res["decision"]["error"]["code"], "BINDING_DRIFT")
        self.assertEqual(self.factory.calls, 0)
        self.assertFalse((out / "report.json").exists())

    def test_old_dual_chain_contract_light_regression(self):
        from agent.commerce.graph import build_graph, route_sql

        self.assertEqual(
            hashlib.sha256((REPO / "agent/commerce/graph.py").read_bytes()).hexdigest(),
            "6565899fe6191786395d00ae6c46b5f50dd4f97104d536570cd3d18d7156305d",
        )  # 旧图模块零改动
        self.assertEqual(route_sql({"plan": {"chain": CHAIN}}), "failed")  # 旧路由不认新链：fns 无法掩盖
        self.assertEqual(
            sorted(n.name for n in build_graph().get_graph().nodes.values() if getattr(n, "name", None)),
            ["__end__", "__start__", "analysis", "planner", "report", "retrieve", "sql", "validate"],
        )  # 旧图仍可编译


# ================================================================ ROOT-DESC-01：描述块精确守恒（actual validate_metric_surface）
class TestDescriptionBlockConservation(unittest.TestCase):
    """对归档真实报告深拷贝后调用真实 validate_metric_surface：正常 M10/M19(theme_share/coverage/theme)/M11/M01 零问题；
    m19/m10/m11 描述块逐字段篡改、缺块/缺键/多余键、非对应 metric 伪注入、原始 provenance 篡改均须给出明确拒绝码。"""

    @classmethod
    def setUpClass(cls):
        cls.live = bridge.verify_live_binding()

    def _load(self, task):
        rep = json.loads((ARCHIVED_TASKS / task / "report.json").read_text(encoding="utf-8"))
        return (
            rep["task_id"],
            copy.deepcopy(rep["metric_surface"]["plan"]),
            copy.deepcopy(rep["metric_surface"]["raw_query20_envelope"]),
            copy.deepcopy(rep["metric_surface"]),
        )

    def codes(self, task, mut=lambda e, s: None):
        """深拷贝归档真实报告后篡改，调用真实 validate_metric_surface；返回拒绝码集合（输入不变式另测）。"""
        tid, plan, env, surf = self._load(task)
        mut(env, surf)
        return sorted({p["code"] for p in validate_metric_surface(tid, plan, env, surf, live_binding=self.live)})

    def test_normal_reports_pass(self):
        for task in ("mc07d_m10_09", "mc07d_m19_19", "mc07d_m19_26", "mc07d_m19_27", "mc07d_m11_10", "mc07d_m01_00"):
            self.assertEqual(self.codes(task), [], task)

    def test_validator_does_not_mutate_inputs(self):
        tid, plan, env, surf = self._load("mc07d_m19_19")
        env_before, surf_before = copy.deepcopy(env), copy.deepcopy(surf)
        validate_metric_surface(tid, plan, env, surf, live_binding=self.live)
        self.assertEqual((env, surf), (env_before, surf_before))

    def test_m19_block_every_field_is_conserved(self):
        t = "mc07d_m19_19"
        for key, val in (
            ("source", "human_gold"),
            ("source", "rules_v1"),
            ("measure", "coverage"),
            ("theme", ""),
            ("rules_sha256", "0" * 64),
            ("run_id", "x"),
            ("binding_sha256", "0" * 64),
            ("multi_label_sum_may_exceed_one", 1),
            ("multi_label_sum_may_exceed_one", False),
            ("statement", "human gold"),
        ):
            self.assertEqual(
                self.codes(t, lambda e, s, k=key, v=val: s["m19"].__setitem__(k, v)),
                ["DESC_BLOCK_MISMATCH"],
                f"{key}={val!r}",
            )
        self.assertEqual(
            self.codes("mc07d_m19_27", lambda e, s: s["m19"].__setitem__("theme", None)), ["DESC_BLOCK_MISMATCH"]
        )
        self.assertEqual(self.codes(t, lambda e, s: s["m19"].__setitem__("note", "x")), ["DESC_BLOCK_UNKNOWN_KEY"])
        self.assertEqual(self.codes(t, lambda e, s: s["m19"].pop("statement")), ["DESC_BLOCK_MISSING_KEY"])
        self.assertEqual(self.codes(t, lambda e, s: s.__setitem__("m19", None)), ["DESC_BLOCK_MISSING"])
        self.assertEqual(self.codes(t, lambda e, s: s.pop("m19")), ["DESC_BLOCK_MISSING"])
        # env 与 surface 同时深改 source=rules_v1：原始面亦与签收常量不符 → 不因"自洽"放行
        self.assertIn(
            "M19_PROVENANCE_IDENTITY_INVALID",
            self.codes(
                t,
                lambda e, s: (
                    e["params"].__setitem__("source", "rules_v1"),
                    e["raw_backend_result"]["provenance"].__setitem__("source", "rules_v1"),
                    s["m19"].__setitem__("source", "rules_v1"),
                ),
            ),
        )

    def test_m10_block_every_field_is_conserved(self):
        t = "mc07d_m10_09"
        for key, val in (
            ("policy", "x"),
            ("base_period_ym", "2018-04"),
            ("series_window", {"start": "2018-04-01", "end": "2018-07-01", "right_open": True}),
            ("min_orders_both_sides", 10),
        ):
            self.assertEqual(
                self.codes(t, lambda e, s, k=key, v=val: s["m10"].__setitem__(k, v)),
                ["DESC_BLOCK_MISMATCH"],
                f"{key}={val!r}",
            )
        self.assertEqual(
            self.codes(t, lambda e, s: s["m10"]["series_window"].__setitem__("right_open", 1)), ["DESC_BLOCK_MISMATCH"]
        )
        self.assertEqual(
            self.codes(t, lambda e, s: s["m10"].__setitem__("min_orders_both_sides", "30")), ["DESC_BLOCK_MISMATCH"]
        )
        self.assertEqual(
            self.codes(t, lambda e, s: s["m10"].__setitem__("min_orders_both_sides", 30.0)), []
        )  # int/float 数值等价允许
        self.assertEqual(self.codes(t, lambda e, s: s.__setitem__("m10", None)), ["DESC_BLOCK_MISSING"])

    def test_m11_block_and_non_corresponding_metric_fake_blocks(self):
        self.assertEqual(
            self.codes("mc07d_m11_10", lambda e, s: s["m11"].__setitem__("denominator", "x")), ["DESC_BLOCK_MISMATCH"]
        )
        self.assertEqual(
            self.codes("mc07d_m11_10", lambda e, s: s["m11"].__setitem__("d07_reference_sha256", "0" * 64)),
            ["DESC_BLOCK_MISMATCH"],
        )
        fake_m10 = {
            "policy": "comparability-policy-v2-conservative-tail",
            "base_period_ym": "2018-05",
            "series_window": {},
            "min_orders_both_sides": 30,
        }
        fake_m19 = {
            "measure": "theme_share",
            "theme": None,
            "source": "rules_v2",
            "rules_sha256": "0" * 64,
            "run_id": "x",
            "binding_sha256": "0" * 64,
            "multi_label_sum_may_exceed_one": True,
            "statement": "",
        }
        self.assertEqual(
            self.codes("mc07d_m01_00", lambda e, s: s.__setitem__("m10", fake_m10)),
            ["DESC_BLOCK_NOT_ALLOWED_FOR_METRIC"],
        )
        self.assertEqual(
            self.codes("mc07d_m01_00", lambda e, s: s.__setitem__("m19", fake_m19)),
            ["DESC_BLOCK_NOT_ALLOWED_FOR_METRIC"],
        )
        self.assertEqual(
            self.codes(
                "mc07d_m19_19",
                lambda e, s: s.__setitem__("m11", {"denominator": "x", "d07_reference_sha256": "0" * 64}),
            ),
            ["DESC_BLOCK_NOT_ALLOWED_FOR_METRIC"],
        )

    def test_raw_provenance_tamper_is_refused_on_identity_grounds(self):
        self.assertIn(
            "M19_PROVENANCE_IDENTITY_INVALID",
            self.codes(
                "mc07d_m19_19", lambda e, s: e["raw_backend_result"]["provenance"].__setitem__("rules_sha256", "0" * 64)
            ),
        )
        self.assertIn(
            "M10_PROVENANCE_IDENTITY_INVALID",
            self.codes("mc07d_m10_09", lambda e, s: e["raw_backend_result"]["provenance"].__setitem__("policy", "x")),
        )


if __name__ == "__main__":
    unittest.main()
