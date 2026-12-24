"""MC-07E/revision3 metric entry 装配测试（4 文件 scope 内）。
测试隔离：bounded_post_chat 与 BoundedChargedCommerceModel._call_once 两路径本地有界 stub + 计数（正式 tests/_bundle_testkit.py）；
未显式允许的传输 → 计入 unexpected 并使测试失败；不读 env key、不发请求。RF 经已签 make_client 接缝注入忠实 retrieve stub。
复用 r2 真实 20 Doris 入口/owner DW 证据（同 SHA）；本批新增：mixed/supervisor 共享 tool 真实调用路径（本地 transport stub）。"""

import copy
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services"), str(REPO / "api")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import tests._bundle_testkit as TK  # noqa: E402  # 正式 helper（MC-07F F-REGRESSION-AND-TESTKIT：不再依赖被忽略的 Temp）

BATCH = TK.BATCH_DIR  # F-N2：受信输出目录（revision2 默认；绝不写冻结 E 原件）
import commerce_bundle_runtime as B  # noqa: E402

import tests.test_commerce_knowledge_v2 as KB  # noqa: E402

DORIS_UP = True
try:
    import commerce_runtime_readonly as _R

    _R.public_status(
        os.path.join(os.environ["LOCALAPPDATA"], "CommerceAgent", "doris514-readonly.json"),
        repo=REPO,
        expected_plan_sha256="f92a556224572d7b9e685c35faeceb706ec8596bba3a8ff894431359bc35ab33",
    )["ready"] or (_ for _ in ()).throw(RuntimeError("not ready"))
except Exception:  # noqa: BLE001
    DORIS_UP = False
PY = str(REPO / ".venv/Scripts/python.exe")


def _rows(g):
    cn = (g or {}).get("core_numbers")
    return cn if isinstance(cn, list) else ((cn or {}).get("rows") or [])


class ClassifyTests(unittest.TestCase):
    def test_registered_codes_are_metric_and_legacy_is_legacy(self):
        from commerce_metric_entry import classify

        for q in ("M01 2018-06", "m19_complaint_theme_share measure=coverage 2018-06", "M07"):
            self.assertEqual(classify(q), "metric", q)
        self.assertEqual(classify("2018年6月和7月比较"), "legacy")
        self.assertEqual(classify("M99 2018-06"), "legacy")

    def test_entry_planner_requires_owner_model(self):
        from commerce_metric_entry import MetricEntryRefused, build_entry_planner

        with self.assertRaises(MetricEntryRefused):
            build_entry_planner(kind="metric", model=None)

    def test_common_single_metric_alias_maps_to_signed_20_semantics_only(self):
        """MC-07F revision2 F-B2：常见单指标词 → 已签 20 语义，**仅 kb514 owner**（legacy owner 原句不改路）；
        显式 Mxx / 多 code / 日窗 / 跨月 / 语义改变词 永不被别名改写；分组/参数/forbidden 痕迹保留。"""
        from commerce_metric_entry import classify, normalize_metric_question

        pos = {
            "月度商品销售额 2018-06": "M01",
            "商品销售额 2018-06 按月": "M01",
            "差评率 2018-06": "M16",
            "有效订单数 2018年6月": "M02",
            "品类占比 2018-06": "M11",
        }
        for q, code in pos.items():
            self.assertEqual(classify(q, "kb514"), "metric", q)
            self.assertEqual((normalize_metric_question(q) or {}).get("code"), code, q)
            self.assertEqual(classify(q, "legacy"), "legacy", q)  # legacy owner：不被改路
        # 已签 parser 直通（status=ok → 别名不介入）：物流超时率/取消率/客单价 在 kb514 owner 由 parse_metric_request 命中
        for q in ("物流超时率 2018-06", "客单价 2018-06", "取消率 2018-06"):
            self.assertEqual(classify(q, "kb514"), "metric", q)
            self.assertIsNone(normalize_metric_question(q), q)
        # revision3 F-N2（root 升级为激活前条件）：legacy owner 下即便 signed parser 原生命中，普通词也必须走原 legacy 支持路径
        for q in ("物流超时率 2018-06", "客单价 2018-06", "取消率 2018-06", "aov_month 2018-06", "2018-06 订单数"):
            self.assertEqual(classify(q, "legacy"), "legacy", q)
        self.assertEqual(
            classify("M01 2018-06", "legacy"), "metric"
        )  # 仅显式 Mxx 在旧 pin 下判 metric（按已审 B2 拒绝）
        neg = [
            "2018年6月和7月比较",
            "2018年6月经营概况",
            "销售额环比 2018-06",
            "支付金额 2018-06",
            "销售额和订单数 2018-06",
            "商品销售额 2018-06（按品类Top5）",
            "M17 2018-06 差评率",
            "M01 M02 2018-06 商品销售额",
            "2018-06-10至2018-06-12商品销售额",
            "2018-05和2018-06 商品销售额",
        ]
        for q in neg:
            self.assertIsNone(normalize_metric_question(q), q)
        self.assertEqual(classify("M17 2018-06 差评率", "kb514"), "metric")  # 显式 M17 由已签 parser 直通
        self.assertEqual(
            classify("取消率 2018-06", "kb514"), "metric"
        )  # 已签 parse 直通（非别名）；legacy owner 下按 F-N2 走原 legacy 路径（见上）
        self.assertTrue(
            normalize_metric_question("2018-06 商品销售额 group=category")["question"].endswith("group=category")
        )
        self.assertTrue(
            normalize_metric_question("2018-06 商品销售额 sql=SELECT 1")["forbidden_hit"]
        )  # 痕迹保留→已签 parser 标记，不入 SQL


@unittest.skipUnless(DORIS_UP, "real readonly Doris (final profile) not ready")
class EntryChainAssemblyTests(unittest.TestCase):
    """真实统一入口链（TestClient 同路由 + runtime + dispatcher + 旧任务持久层 → 已签新图 → 真 Doris）。
    指标链确定性零 LLM：测试隔离下任何模型传输（planner _call_once）均计入 unexpected → 失败。"""

    @classmethod
    def setUpClass(cls):
        assert os.environ.get("PYTHONDONTWRITEBYTECODE") == "1"
        TK.install_stubs()
        TK.reset_counts(allow_knowledge_model=False, allow_planner_model=False)
        TK.TK_RF_TABLE["by_dataset"].update(TK.build_legacy_rf_table())
        cls.root = Path(tempfile.mkdtemp(prefix="m7er3_asm_", dir=str(BATCH)))
        from unified_runtime import UnifiedRuntime

        cls.rt = UnifiedRuntime(cls.root / "conversations", cls.root / "runtime", dispatcher_capacity=2)
        cls.ns = KB._NS(cls.root)
        cls._patch = mock.patch.object(B, "KB514_NAMESPACE_DIR", cls.ns.nd)
        cls._patch.start()
        conv20, _ = cls.rt.resolve_conversation("t-kb-20")
        cls.snap = B.pin_kb514_for_conversation(conv20, cls.root / "conversations")
        B.knowledge_for_snapshot(cls.snap)
        TK.TK_RF_TABLE["by_dataset"][cls.ns.man["dataset_id"]] = cls.ns.table

    @classmethod
    def tearDownClass(cls):
        cls._patch.stop()
        TK.uninstall_stubs()
        shutil.rmtree(cls.root, ignore_errors=True)

    def test_20_metrics_through_real_entry_chain_under_kb514_pin_zero_model_transport(self):
        TK.reset_counts(allow_knowledge_model=False, allow_planner_model=False)
        import unified_router as UR
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        app = FastAPI()
        app.include_router(UR.router)
        orig = UR._runtime
        UR._runtime = lambda: self.rt
        try:
            client = TestClient(app)
            ok = []
            for i in range(1, 21):
                r = client.post(
                    "/api/unified/ask",
                    json={
                        "query": f"M{i:02d} 2018-06",
                        "thread_id": "t-kb-20",
                        "capability": "commerce",
                        "timeout_s": 150,
                    },
                )
                self.assertEqual(r.status_code, 200, r.text[:200])
                body = r.json()
                mp = body.get("metric_projection") or {}
                g = body.get("guard") or {}
                self.assertEqual(body.get("state"), "succeeded", f"M{i:02d}: {body.get('error')}")
                self.assertEqual(body["bundle"]["namespace"], "kb514")
                self.assertTrue(mp.get("facts", 0) > 0 and mp.get("report_sha256"))
                self.assertEqual(g.get("status"), "published")
                rep = json.loads(Path(body["result_ref"]).read_text(encoding="utf-8"))
                self.assertEqual(rep["metric_surface"]["parent"]["data_version"], self.snap.pin["dw"]["data_version"])
                ok.append(body["task_id"])
            self.assertEqual(len(set(ok)), 20)
        finally:
            UR._runtime = orig
        TK.assert_no_unexpected_transport(self)
        self.assertEqual(TK.counts()["charged_call_once"], 0)  # 指标链确定性：零模型传输
        self.assertEqual(TK.counts()["bounded_post_chat"], 0)

    def test_legacy_pin_metric_refused_before_sql_and_legacy_question_uses_legacy_chain_with_bounded_planner_stub(self):
        TK.reset_counts(
            allow_knowledge_model=False, allow_planner_model=True
        )  # legacy planner 允许 1 次有界 stub 传输（显式）
        o = self.rt.ask("M05 2018-06 r3", thread_id="t-legacy-r3", capability="commerce", deadline_seconds=120)
        self.assertEqual((o["state"], o["bundle"]["namespace"]), ("failed", "legacy"))
        o2 = self.rt.ask("2018年6月和7月比较", thread_id="t-legacy-r3", capability="commerce", deadline_seconds=120)
        self.assertIn(o2.get("action"), ("commerce", "unsupported"))
        self.assertEqual(o2["bundle"]["namespace"], "legacy")
        if o2.get("state") == "succeeded" and o2.get("result_ref"):
            rep = json.loads(Path(o2["result_ref"]).read_text(encoding="utf-8"))
            self.assertNotEqual((rep.get("metric_surface") or {}).get("version"), "metric_surface_v1")
        TK.assert_no_unexpected_transport(self)
        self.assertLessEqual(
            TK.counts()["charged_call_once"], 3
        )  # legacy planner：有界 stub（planner 有界 repair 循环 ≤3；不读 env key）

    def test_tampered_report_rejects_numbers_fail_closed(self):
        o = self.rt.ask("M02 2018-06 篡改基线 r3", thread_id="t-kb-20", capability="commerce", deadline_seconds=120)
        self.assertEqual(o["state"], "succeeded")
        rp = Path(o["result_ref"])
        orig = json.loads(rp.read_text(encoding="utf-8"))
        muts = {
            "value": lambda r: r["metric_surface"]["rows"][0].__setitem__(
                list(r["metric_surface"]["rows"][0].keys())[-1], 999999.99
            ),
            "window": lambda r: r["metric_surface"]["window"].__setitem__("start", "2018-05-01"),
            "dispatch_end": lambda r: r["metric_surface"]["provenance"]["dispatch"][
                "kwargs_without_factory"
            ].__setitem__("end", "2018-08-01"),
            "locator": lambda r: r["metric_surface"].__setitem__("rows", r["metric_surface"]["rows"] * 2),
            "registry": lambda r: r["metric_surface"]["registry"].__setitem__("sha256", "0" * 64),
        }
        for name, mut in muts.items():
            r = copy.deepcopy(orig)
            mut(r)
            d = self.root / f"tam_{name}"
            d.mkdir()
            tp = d / "report.json"
            tp.write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
            res = self.rt._with_guard(
                {
                    "action": "commerce",
                    "state": "succeeded",
                    "task_id": o["task_id"],
                    "result_ref": str(tp),
                    "report_sha256": hashlib.sha256(tp.read_bytes()).hexdigest(),
                    "capability_effective": "commerce",
                },
                self.snap and self.rt.resolve_conversation("t-kb-20")[0],
            )
            self.assertEqual((res.get("guard") or {}).get("status"), "verification_failed", name)
            self.assertEqual(len(_rows(res.get("guard"))), 0, name)
        TK.assert_no_unexpected_transport(self)

    def test_m19_coverage_tamper_rejected(self):
        o = self.rt.ask(
            "m19_complaint_theme_share measure=coverage 2018-06 r3",
            thread_id="t-kb-20",
            capability="commerce",
            deadline_seconds=120,
        )
        self.assertEqual(o["state"], "succeeded", o.get("error"))
        rp = Path(o["result_ref"])
        orig = json.loads(rp.read_text(encoding="utf-8"))
        from unified_metric_fact_guard import verify_metric_fact
        from unified_metric_projection import project_metric_facts

        for name, mut in {
            "coverage": lambda c: c.__setitem__("coverage", 0.5),
            "labelled": lambda c: c.__setitem__("labelled", 279),
            "eligible_bool": lambda c: c.__setitem__("eligible", True),
        }.items():
            r = copy.deepcopy(orig)
            mut(r["metric_surface"]["coverage"])
            d = self.root / f"cov_{name}"
            d.mkdir()
            tp = d / "report.json"
            tp.write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
            proj = project_metric_facts(
                tp, expect_task_id=o["task_id"], expect_sha=hashlib.sha256(tp.read_bytes()).hexdigest()
            )
            covf = [f for f in proj["fact_objects"] if ".coverage." in str(f.source_field)]
            self.assertTrue(covf and all(not verify_metric_fact(f).ok for f in covf), name)
        TK.assert_no_unexpected_transport(self)

    def test_metric_endpoint_honest_about_activation(self):
        import unified_router as UR
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        app = FastAPI()
        app.include_router(UR.router)
        orig = UR._runtime
        UR._runtime = lambda: self.rt
        try:
            b = TestClient(app).get("/api/unified/metrics").json()
            self.assertEqual(b["registered_n"], 20)
            self.assertFalse(b["default_activated"])
            self.assertFalse(b["default_chat20_implemented"])
            self.assertEqual(b["local_default_metric_coverage"], "8/20")
            self.assertIn("kb514_bundle_ready", b)
        finally:
            UR._runtime = orig


class SharedToolPaths(unittest.TestCase):
    """R3：knowledge 单发 / mixed / supervisor 共享 tool 的真实调用路径（本地 transport stub；非真模型/研究 HTTP）。
    关键正向在独立冷进程执行（自调用 `python -B tests/test_metric_entry_assembly.py R3CASE <name> <out>`）。"""

    def _cold(self, name):
        out = BATCH / f"cold_tool_{name}.json"
        env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run(
            [PY, "-B", __file__, "R3CASE", name, str(out)],
            cwd=str(REPO),
            env=env,
            capture_output=True,
            text=True,
            timeout=600,
        )
        if r.returncode != 0:
            raise AssertionError(f"cold {name} rc={r.returncode}\n{r.stderr[-1500:]}")
        return json.loads(out.read_text(encoding="utf-8"))

    def test_single_shot_knowledge_tool_real_path(self):
        r = self._cold("single_shot")
        self.assertEqual(r["turn"], {"action": "knowledge", "error": None})
        self.assertEqual(r["bundle"], "kb514")
        self.assertEqual(r["tool"]["kb_version"], "commerce-kb-514-v1")
        self.assertEqual(r["tool_calls"], 1)
        self.assertEqual(r["counts"]["unexpected_transport"], [])
        self.assertEqual(r["counts"]["bounded_post_chat"], 1)

    def test_mixed_turn_uses_same_tool_and_bundle(self):
        r = self._cold("mixed")
        self.assertEqual(r["bundle"], "kb514")
        self.assertTrue(r["tool_calls"] >= 1, r)  # 知识分部真实经共享 tool
        self.assertEqual({t["kb_version"] for t in r["tools"]}, {"commerce-kb-514-v1"})  # 同 bundle（非 legacy 28）
        self.assertFalse(any(t["degraded"] or t["error"] for t in r["tools"]))
        self.assertEqual(r["counts"]["unexpected_transport"], [])

    def test_supervisor_turn_uses_same_tool_and_bundle(self):
        r = self._cold("supervisor")
        self.assertEqual(r["bundle"], "kb514")
        self.assertTrue(r["tool_calls"] >= 1, r)  # supervisor 派发 business_knowledge_agent → 共享 tool 真实调用
        self.assertEqual({t["kb_version"] for t in r["tools"]}, {"commerce-kb-514-v1"})
        self.assertFalse(any(t["degraded"] or t["error"] for t in r["tools"]))
        self.assertEqual(r["counts"]["unexpected_transport"], [])


# ------------------------------------------------------------------ 冷进程 case（被自调用执行）
def _shared_setup():
    TK.TK_RF_TABLE["by_dataset"].update(TK.build_legacy_rf_table())
    TK.install_stubs()
    TK.reset_counts(allow_knowledge_model=True, allow_planner_model=True)
    import unified_runtime as UR

    import agent.unified.specialists as SP

    root = TK.temp_root("r3tool_")
    rt = UR.UnifiedRuntime(root / "c", root / "r", dispatcher_capacity=2)
    ns = KB._NS(root)
    seen = []
    _mk = SP.make_knowledge_explain_tool

    def cap(deadline=None, bundle_identity=None):
        t = _mk(deadline, bundle_identity)
        f = t.func

        def w(*a, **k):
            r = f(*a, **k)
            seen.append(
                {
                    "identity": bundle_identity,
                    "kb_version": (r or {}).get("kb_version"),
                    "degraded": (r or {}).get("degraded"),
                    "error": (r or {}).get("error"),
                    "entries": len((r or {}).get("entries") or []),
                }
            )
            return r

        t.func = w
        return t

    return TK, B, UR, SP, KB, root, rt, ns, seen, cap


def _pin_kb(rt, root, ns, tid):
    o0 = rt.ask("解释 M01 口径", thread_id=tid, capability="knowledge", deadline_seconds=60)
    snap = B.pin_kb514_for_conversation(o0["conversation_id"], root / "c")
    B.knowledge_for_snapshot(snap)
    TK.TK_RF_TABLE["by_dataset"][ns.man["dataset_id"]] = ns.table
    return snap


def _case_single_shot(out_path):
    TK, B, UR, SP, KB, root, rt, ns, seen, cap = _shared_setup()
    with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd), mock.patch.object(SP, "make_knowledge_explain_tool", cap):
        _pin_kb(rt, root, ns, "t-ss")
        seen.clear()
        TK.reset_counts(allow_knowledge_model=True)
        o = rt.ask("解释 M01 口径", thread_id="t-ss", capability="knowledge", deadline_seconds=60)
        c = TK.counts()
    TK.uninstall_stubs()
    Path(out_path).write_text(
        json.dumps(
            {
                "turn": {"action": o.get("action"), "error": o.get("error")},
                "bundle": o["bundle"]["namespace"],
                "tools": seen,
                "tool": (seen[0] if seen else {}),
                "tool_calls": len(seen),
                "counts": c,
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    shutil.rmtree(root, ignore_errors=True)


def _case_mixed(out_path):
    """mixed 轮（经营+解释）：orchestrator 两阶段 Supervisor；路由 stub 使父模型派发 business_knowledge_agent（真实路由协议）→ 知识分部经同一 tool。"""
    TK, B, UR, SP, KB, root, rt, ns, seen, cap = _shared_setup()
    with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd), mock.patch.object(SP, "make_knowledge_explain_tool", cap):
        _pin_kb(rt, root, ns, "t-mx")
        seen.clear()
        TK.reset_counts(allow_knowledge_model=True, allow_planner_model=True)
        TK.TK_ROUTE.update({"enabled": True, "description": "解释 M01 口径", "query": "解释 M01 口径"})
        try:
            o = rt.ask("2018年6月经营概况，并解释 M01 口径", thread_id="t-mx", deadline_seconds=120)
        finally:
            TK.TK_ROUTE["enabled"] = False
        c = TK.counts()
    TK.uninstall_stubs()
    Path(out_path).write_text(
        json.dumps(
            {
                "bundle": (o.get("bundle") or {}).get("namespace"),
                "action": o.get("action"),
                "cap": o.get("capability_effective"),
                "turn_error": (o.get("error") if isinstance(o.get("error"), str) else None),
                "routed": (o.get("context") or {}).get("rule") if isinstance(o.get("context"), dict) else None,
                "tools": seen,
                "tool_calls": len(seen),
                "counts": c,
            },
            ensure_ascii=False,
            indent=1,
            default=str,
        ),
        encoding="utf-8",
    )
    shutil.rmtree(root, ignore_errors=True)


def _case_supervisor(out_path):
    TK, B, UR, SP, KB, root, rt, ns, seen, cap = _shared_setup()
    with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd), mock.patch.object(SP, "make_knowledge_explain_tool", cap):
        _pin_kb(rt, root, ns, "t-sv")
        seen.clear()
        TK.reset_counts(allow_knowledge_model=True, allow_planner_model=True)
        TK.TK_ROUTE.update({"enabled": True, "description": "解释 M01 口径", "query": "解释 M01 口径"})
        try:
            o = rt.ask("解释 M01 口径", thread_id="t-sv", mode="supervisor", deadline_seconds=120)
        finally:
            TK.TK_ROUTE["enabled"] = False
        c = TK.counts()
    TK.uninstall_stubs()
    Path(out_path).write_text(
        json.dumps(
            {
                "bundle": (o.get("bundle") or {}).get("namespace"),
                "action": o.get("action"),
                "cap": o.get("capability_effective"),
                "turn_error": (o.get("error") if isinstance(o.get("error"), str) else None),
                "routed": (o.get("context") or {}).get("rule") if isinstance(o.get("context"), dict) else None,
                "tools": seen,
                "tool_calls": len(seen),
                "counts": c,
            },
            ensure_ascii=False,
            indent=1,
            default=str,
        ),
        encoding="utf-8",
    )
    shutil.rmtree(root, ignore_errors=True)


TOOL_CASES = {"single_shot": _case_single_shot, "mixed": _case_mixed, "supervisor": _case_supervisor}

if __name__ == "__main__" and len(sys.argv) >= 4 and sys.argv[1] == "R3CASE":
    TOOL_CASES[sys.argv[2]](sys.argv[3])
    sys.exit(0)


class ContextPropagationTests(unittest.TestCase):
    def test_run_bounded_propagates_turn_snapshot_across_thread(self):
        from unified_runtime import UnifiedRuntime

        from agent.unified import budget as UB

        root = Path(tempfile.mkdtemp(prefix="m7er3_ctx_", dir=str(BATCH)))
        try:
            rt = UnifiedRuntime(root / "c", root / "r", dispatcher_capacity=2)
            B.TURN_SNAPSHOT.set("MARK_X")
            seen = {}
            rt._run_bounded(
                lambda: seen.__setitem__("v", B.TURN_SNAPSHOT.get("<default>")) or {},
                UB.TurnDeadline("turn_" + "b" * 32, deadline_seconds=30),
            )
            B.TURN_SNAPSHOT.set(None)
            self.assertEqual(seen.get("v"), "MARK_X")
        finally:
            shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
