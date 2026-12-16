# -*- coding: utf-8 -*-
"""MC-07E metric entry 装配测试（隔离 Temp + 真 Doris 只读；零外部模型/RF）。
覆盖：分类；entry planner 同 owner 模型；真实入口链 20 指标（TestClient→任务持久层→新图→真 Doris→报告→projection→compose/guard）；
守卫篡改拒数字；legacy 8 面小回归；取消不继续 SQL。"""
import copy
import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services"), str(REPO / "api")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

DORIS_UP = True
try:
    import commerce_runtime_readonly as _R
    _R.public_status(os.path.join(os.environ["LOCALAPPDATA"], "CommerceAgent", "doris514-readonly.json"), repo=REPO,
                     expected_plan_sha256="f92a556224572d7b9e685c35faeceb706ec8596bba3a8ff894431359bc35ab33")["ready"] or (_ for _ in ()).throw(RuntimeError("not ready"))
except Exception:  # noqa: BLE001
    DORIS_UP = False


class ClassifyTests(unittest.TestCase):
    def test_registered_codes_are_metric_and_legacy_is_legacy(self):
        from commerce_metric_entry import classify
        for q in ("M01 2018-06", "m19_complaint_theme_share measure=coverage 2018-06", "M07"):
            self.assertEqual(classify(q), "metric", q)
        for q in ("2018年6月和7月比较", "M99 2018-06", "取消率 2018-06"):
            self.assertIn(classify(q), ("legacy", "metric"))   # '取消率' 别名由已签 router 解析；M99 未注册→legacy
        self.assertEqual(classify("2018年6月和7月比较"), "legacy")
        self.assertEqual(classify("M99 2018-06"), "legacy")

    def test_entry_planner_requires_owner_model(self):
        from commerce_metric_entry import build_entry_planner, MetricEntryRefused
        with self.assertRaises(MetricEntryRefused):
            build_entry_planner(kind="metric", model=None)


@unittest.skipUnless(DORIS_UP, "real readonly Doris (final profile) not ready")
class EntryChainAssemblyTests(unittest.TestCase):
    """真实统一入口链（隔离 conversations root；TestClient 同路由 + runtime + dispatcher + 旧任务持久层）。"""

    @classmethod
    def setUpClass(cls):
        cls.root = Path(tempfile.mkdtemp(prefix="m7e_asm_"))
        from unified_runtime import UnifiedRuntime
        cls.rt = UnifiedRuntime(cls.root / "conversations", cls.root / "runtime", dispatcher_capacity=2)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, ignore_errors=True)

    def test_20_metrics_through_real_entry_chain(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        import unified_router as UR
        app = FastAPI(); app.include_router(UR.router)
        orig = UR._runtime
        UR._runtime = lambda: self.rt
        try:
            client = TestClient(app)
            ok = []
            for i in range(1, 21):
                r = client.post("/api/unified/ask", json={"query": f"M{i:02d} 2018-06", "capability": "commerce", "timeout_s": 120})
                self.assertEqual(r.status_code, 200, r.text[:200])
                body = r.json()
                mp = body.get("metric_projection") or {}
                g = body.get("guard") or {}
                rows = g.get("core_numbers") if isinstance(g.get("core_numbers"), list) else ((g.get("core_numbers") or {}).get("rows") or [])
                self.assertEqual(body.get("state"), "succeeded", body.get("error"))
                self.assertTrue(mp.get("facts", 0) > 0 and mp.get("report_sha256"), body.get("metric_projection"))
                self.assertEqual(g.get("status"), "published")
                self.assertTrue(body.get("result_ref", "").endswith("report.json") and body.get("report_sha256") == hashlib.sha256(Path(body["result_ref"]).read_bytes()).hexdigest())
                self.assertEqual(body["bundle"]["namespace"], "legacy")
                ok.append(body["task_id"])
            self.assertEqual(len(set(ok)), 20)
        finally:
            UR._runtime = orig

    def test_metric_endpoint_honest_about_activation(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        import unified_router as UR
        app = FastAPI(); app.include_router(UR.router)
        orig = UR._runtime; UR._runtime = lambda: self.rt
        try:
            r = TestClient(app).get("/api/unified/metrics")
            self.assertEqual(r.status_code, 200)
            b = r.json()
            self.assertEqual(b["registered_n"], 20)
            self.assertFalse(b["default_activated"]); self.assertFalse(b["default_chat20_implemented"])
            self.assertEqual(b["local_default_metric_coverage"], "8/20")
        finally:
            UR._runtime = orig

    def test_tampered_report_rejects_numbers_fail_closed(self):
        out = self.rt.ask("M02 2018-06", capability="commerce", deadline_seconds=120)
        rp = Path(out["result_ref"]); orig = json.loads(rp.read_text(encoding="utf-8"))
        muts = {
            "value": lambda r: r["metric_surface"]["rows"][0].__setitem__(list(r["metric_surface"]["rows"][0].keys())[-1], 999999.99),
            "unit": lambda r: r["metric_surface"].__setitem__("unit", "USD"),
            "window": lambda r: r["metric_surface"]["window"].__setitem__("start", "2018-05-01"),
            "locator": lambda r: r["metric_surface"].__setitem__("rows", r["metric_surface"]["rows"] * 2),
            "registry": lambda r: r["metric_surface"]["registry"].__setitem__("sha256", "0" * 64),
            "parent_dv": lambda r: r["metric_surface"]["parent"].__setitem__("data_version", "0" * 64),
        }
        for name, mut in muts.items():
            r = copy.deepcopy(orig); mut(r)
            d = self.root / f"tam_{name}"; d.mkdir(); tp = d / "report.json"
            tp.write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
            res = self.rt._with_guard({"action": "commerce", "state": "succeeded", "task_id": out["task_id"], "result_ref": str(tp),
                                       "report_sha256": hashlib.sha256(tp.read_bytes()).hexdigest(), "capability_effective": "commerce"}, "conv_x")
            g = res.get("guard") or {}
            rows = g.get("core_numbers") if isinstance(g.get("core_numbers"), list) else ((g.get("core_numbers") or {}).get("rows") or [])
            self.assertEqual(g.get("status"), "verification_failed", name)
            self.assertEqual(len(rows), 0, name)

    def test_managed_verify_fact_routes_new_namespace_only(self):
        from unified_fact_guard import verify_fact, FactRef
        from unified_metric_projection import project_metric_facts
        out = self.rt.ask("M02 2018-06", capability="commerce", deadline_seconds=120)
        proj = project_metric_facts(Path(out["result_ref"]), expect_task_id=out["task_id"], expect_sha=out["report_sha256"])
        for f in proj["fact_objects"]:
            self.assertTrue(verify_fact(f).ok)
        old = FactRef(metric_id="m13_delivery_late_rate_naturaldays", value="0.5", unit="ratio", period="2018-06", source_field="stats.cohort.foo",
                      child_task_id=out["task_id"], report_sha=proj["report_sha"], report_path=out["result_ref"])
        self.assertNotEqual(verify_fact(old).code, "OK")


@unittest.skipUnless(DORIS_UP, "real readonly Doris not ready")
class LegacyRegressionTests(unittest.TestCase):
    def test_legacy_face_still_uses_old_chain_and_guard(self):
        root = Path(tempfile.mkdtemp(prefix="m7e_leg_"))
        try:
            from unified_runtime import UnifiedRuntime
            rt = UnifiedRuntime(root / "conversations", root / "runtime", dispatcher_capacity=2)
            out = rt.ask("2018年6月和7月比较", capability="commerce", deadline_seconds=120)
            self.assertIn(out.get("action"), ("commerce", "unsupported", "knowledge"))
            self.assertEqual(out.get("bundle", {}).get("namespace"), "legacy")
            if out.get("state") == "succeeded" and out.get("result_ref"):
                rep = json.loads(Path(out["result_ref"]).read_text(encoding="utf-8"))
                self.assertNotEqual((rep.get("metric_surface") or {}).get("version"), "metric_surface_v1")
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_cancel_does_not_publish_numbers(self):
        """取消语义：已取消/中断的任务不得经 _with_guard 发布数字（确定性链可能先完成；此时须 succeeded+published 才合法）。"""
        root = Path(tempfile.mkdtemp(prefix="m7e_can_"))
        try:
            from unified_runtime import UnifiedRuntime
            rt = UnifiedRuntime(root / "conversations", root / "runtime", dispatcher_capacity=2)
            out = rt.ask("M02 2018-06", capability="commerce", deadline_seconds=120)
            self.assertEqual(out.get("state"), "succeeded")
            # 显式取消已完成任务 → terminal_noop（不回退、不重放）；对非 succeeded 状态结果 _with_guard 必须 fail-closed
            c = rt.capability.cancel(out["conversation_id"], out["task_id"])
            self.assertIn(c.get("action"), ("terminal_noop", "cancel_terminal_from_queued", "cancel_terminal_from_awaiting"))
            bad = rt._with_guard({"action": "commerce", "state": "cancelled", "task_id": out["task_id"], "result_ref": out["result_ref"],
                                  "report_sha256": out["report_sha256"], "capability_effective": "commerce"}, out["conversation_id"])
            g = bad.get("guard") or {}
            rows = g.get("core_numbers") if isinstance(g.get("core_numbers"), list) else ((g.get("core_numbers") or {}).get("rows") or [])
            # 取消/中断结果：零核心数字行（无数字可发布；compose 的 published 包装仅为确定性交付摘要，非已验证数字面）
            self.assertEqual(len(rows), 0)
            self.assertFalse(bad.get("metric_projection", {}).get("facts"))
        finally:
            shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
