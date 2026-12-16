# -*- coding: utf-8 -*-
"""MC-07E/revision2 metric entry 装配测试（隔离 Temp + 真 Doris 只读；零外部模型/RF）。
B1：contextvar 真实穿透 _run_bounded；B2：执行 DW==owner snapshot（legacy pin 下 metric → DW_OWNER_MISMATCH 在 SQL 前；
新 20 真实正向 = Temp 严格 kb514 snapshot（DW 514 由 reader 权威 tuple 构造）+ 真实新 app 514 工厂，RF 忠实 stub）；
N1：coverage 篡改拒；N2：dispatch end/metric/code 篡改拒；legacy8 路径不变。"""
import copy
import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services"), str(REPO / "api")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import tests.test_commerce_knowledge_v2 as KB  # noqa: E402 — 只读复用已签 released-namespace 构造器与 RF 替身

DORIS_UP = True
try:
    import commerce_runtime_readonly as _R
    _R.public_status(os.path.join(os.environ["LOCALAPPDATA"], "CommerceAgent", "doris514-readonly.json"), repo=REPO,
                     expected_plan_sha256="f92a556224572d7b9e685c35faeceb706ec8596bba3a8ff894431359bc35ab33")["ready"] or (_ for _ in ()).throw(RuntimeError("not ready"))
except Exception:  # noqa: BLE001
    DORIS_UP = False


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
        from commerce_metric_entry import build_entry_planner, MetricEntryRefused
        with self.assertRaises(MetricEntryRefused):
            build_entry_planner(kind="metric", model=None)


@unittest.skipUnless(DORIS_UP, "real readonly Doris (final profile) not ready")
class EntryChainAssemblyTests(unittest.TestCase):
    """真实统一入口链（隔离 conversations root；TestClient 同路由 + runtime + dispatcher + 旧任务持久层）。
    B2：metric 链只在 kb514 pin（DW 514）下执行；legacy pin 下拒绝。"""

    @classmethod
    def setUpClass(cls):
        cls.root = Path(tempfile.mkdtemp(prefix="m7er2_asm_"))
        from unified_runtime import UnifiedRuntime
        cls.rt = UnifiedRuntime(cls.root / "conversations", cls.root / "runtime", dispatcher_capacity=2)
        import commerce_bundle_runtime as B
        cls.B = B
        cls.ns = KB._NS(cls.root)                           # Temp 严格 released 样例（合成审批；DW==权威 514）
        cls._patch = mock.patch.object(B, "KB514_NAMESPACE_DIR", cls.ns.nd)
        cls._patch.start()
        # 建 conv 并首 pin kb514（reader 权威 tuple）
        o0 = cls.rt.ask("M02 2018-06", thread_id="t-kb", capability="commerce", deadline_seconds=120)
        assert o0["state"] == "failed", o0                      # legacy pin → DW_OWNER_MISMATCH（SQL 前）
        cls.conv = o0["conversation_id"]
        cls.snap = B.pin_kb514_for_conversation(cls.conv, cls.root / "conversations")
        B.knowledge_for_snapshot(cls.snap)                    # RF 忠实 stub 注入（零实际 RF HTTP）
        from commerce_knowledge_v2 import CommerceKnowledgeV2
        kn = B.knowledge_for_snapshot(cls.snap)
        kn.rf = KB._Rf(cls.ns.table)

    @classmethod
    def tearDownClass(cls):
        cls._patch.stop()
        shutil.rmtree(cls.root, ignore_errors=True)

    def test_20_metrics_through_real_entry_chain_under_kb514_pin(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        import unified_router as UR
        app = FastAPI(); app.include_router(UR.router)
        orig = UR._runtime; UR._runtime = lambda: self.rt
        try:
            client = TestClient(app)
            # 新会话首 pin kb514（reader 权威 tuple；Temp 严格 released）→ 20 项在该 pin 下执行。
            # conv 仅经别名建立（不先发 metric 问句，避免 TaskStore 幂等复用 setUpClass 之前的 legacy-pin 失败行）。
            conv20, _ = self.rt.resolve_conversation("t-kb-20")
            snap = self.B.pin_kb514_for_conversation(conv20, self.root / "conversations")
            self.B.knowledge_for_snapshot(snap)
            ok = []
            for i in range(1, 21):
                r = client.post("/api/unified/ask", json={"query": f"M{i:02d} 2018-06", "thread_id": "t-kb-20", "capability": "commerce", "timeout_s": 150})
                self.assertEqual(r.status_code, 200, r.text[:200])
                body = r.json()
                mp = body.get("metric_projection") or {}; g = body.get("guard") or {}
                self.assertEqual(body.get("state"), "succeeded", f"M{i:02d}: {body.get('error')}")
                self.assertEqual(body["bundle"]["namespace"], "kb514")
                self.assertTrue(mp.get("facts", 0) > 0 and mp.get("report_sha256"))
                self.assertEqual(g.get("status"), "published")
                rep = json.loads(Path(body["result_ref"]).read_text(encoding="utf-8"))
                self.assertEqual(rep["metric_surface"]["parent"]["data_version"], snap.pin["dw"]["data_version"])   # 执行 DW == owner snapshot
                self.assertEqual(body["report_sha256"], hashlib.sha256(Path(body["result_ref"]).read_bytes()).hexdigest())
                ok.append(body["task_id"])
            self.assertEqual(len(set(ok)), 20)
        finally:
            UR._runtime = orig

    def test_legacy_pin_metric_refused_before_sql_and_legacy_question_uses_legacy_chain(self):
        o = self.rt.ask("M05 2018-06 r2", thread_id="t-legacy-r2", capability="commerce", deadline_seconds=120)
        self.assertEqual(o["state"], "failed"); self.assertEqual(o["bundle"]["namespace"], "legacy")
        o2 = self.rt.ask("2018年6月和7月比较", thread_id="t-legacy-r2", capability="commerce", deadline_seconds=120)
        self.assertIn(o2.get("action"), ("commerce", "unsupported"))
        self.assertEqual(o2["bundle"]["namespace"], "legacy")
        if o2.get("state") == "succeeded" and o2.get("result_ref"):
            rep = json.loads(Path(o2["result_ref"]).read_text(encoding="utf-8"))
            self.assertNotEqual((rep.get("metric_surface") or {}).get("version"), "metric_surface_v1")

    def test_tampered_report_rejects_numbers_fail_closed(self):
        o = self.rt.ask("M02 2018-06 篡改基线 r2", thread_id="t-kb", capability="commerce", deadline_seconds=120)
        self.assertEqual(o["state"], "succeeded")
        rp = Path(o["result_ref"]); orig = json.loads(rp.read_text(encoding="utf-8"))
        muts = {
            "value": lambda r: r["metric_surface"]["rows"][0].__setitem__(list(r["metric_surface"]["rows"][0].keys())[-1], 999999.99),
            "unit": lambda r: r["metric_surface"].__setitem__("unit", "USD"),
            "window": lambda r: r["metric_surface"]["window"].__setitem__("start", "2018-05-01"),
            "dispatch_end": lambda r: r["metric_surface"]["provenance"]["dispatch"]["kwargs_without_factory"].__setitem__("end", "2018-08-01"),
            "dispatch_metric": lambda r: r["metric_surface"]["provenance"]["dispatch"]["kwargs_without_factory"].__setitem__("metric", "M01"),
            "locator": lambda r: r["metric_surface"].__setitem__("rows", r["metric_surface"]["rows"] * 2),
            "registry": lambda r: r["metric_surface"]["registry"].__setitem__("sha256", "0" * 64),
            "parent_dv": lambda r: r["metric_surface"]["parent"].__setitem__("data_version", "0" * 64),
        }
        for name, mut in muts.items():
            r = copy.deepcopy(orig); mut(r)
            d = self.root / f"tam_{name}"; d.mkdir(); tp = d / "report.json"
            tp.write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
            res = self.rt._with_guard({"action": "commerce", "state": "succeeded", "task_id": o["task_id"], "result_ref": str(tp),
                                       "report_sha256": hashlib.sha256(tp.read_bytes()).hexdigest(), "capability_effective": "commerce"}, self.conv)
            self.assertEqual((res.get("guard") or {}).get("status"), "verification_failed", name)
            self.assertEqual(len(_rows(res.get("guard"))), 0, name)

    def test_m19_coverage_tamper_rejected(self):
        o = self.rt.ask("m19_complaint_theme_share measure=coverage 2018-06 r2", thread_id="t-kb", capability="commerce", deadline_seconds=120)
        self.assertEqual(o["state"], "succeeded", o.get("error"))
        rp = Path(o["result_ref"]); orig = json.loads(rp.read_text(encoding="utf-8"))
        from unified_metric_projection import project_metric_facts
        from unified_metric_fact_guard import verify_metric_fact
        for name, mut in {"coverage": lambda c: c.__setitem__("coverage", 0.5), "labelled": lambda c: c.__setitem__("labelled", 279),
                          "eligible_bool": lambda c: c.__setitem__("eligible", True), "consistent_fake": lambda c: c.update({"labelled": 100, "eligible": 200, "coverage": 0.5})}.items():
            r = copy.deepcopy(orig); mut(r["metric_surface"]["coverage"])
            d = self.root / f"cov_{name}"; d.mkdir(); tp = d / "report.json"
            tp.write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
            proj = project_metric_facts(tp, expect_task_id=o["task_id"], expect_sha=hashlib.sha256(tp.read_bytes()).hexdigest())
            covf = [f for f in proj["fact_objects"] if ".coverage." in str(f.source_field)]
            self.assertTrue(covf)
            self.assertTrue(all(not verify_metric_fact(f).ok for f in covf), name)
        proj0 = project_metric_facts(rp, expect_task_id=o["task_id"], expect_sha=o["report_sha256"])
        self.assertTrue(all(verify_metric_fact(f).ok for f in proj0["fact_objects"] if ".coverage." in str(f.source_field)))

    def test_managed_verify_fact_routes_new_namespace_only(self):
        from unified_fact_guard import verify_fact, FactRef
        from unified_metric_projection import project_metric_facts
        o = self.rt.ask("M02 2018-06 路由 r2", thread_id="t-kb", capability="commerce", deadline_seconds=120)
        proj = project_metric_facts(Path(o["result_ref"]), expect_task_id=o["task_id"], expect_sha=o["report_sha256"])
        for f in proj["fact_objects"]:
            self.assertTrue(verify_fact(f).ok)
        old = FactRef(metric_id="m13_delivery_late_rate_naturaldays", value="0.5", unit="ratio", period="2018-06", source_field="stats.cohort.foo",
                      child_task_id=o["task_id"], report_sha=proj["report_sha"], report_path=o["result_ref"])
        self.assertNotEqual(verify_fact(old).code, "OK")

    def test_metric_endpoint_honest_about_activation(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        import unified_router as UR
        app = FastAPI(); app.include_router(UR.router)
        orig = UR._runtime; UR._runtime = lambda: self.rt
        try:
            b = TestClient(app).get("/api/unified/metrics").json()
            self.assertEqual(b["registered_n"], 20)
            self.assertFalse(b["default_activated"]); self.assertFalse(b["default_chat20_implemented"])
            self.assertEqual(b["local_default_metric_coverage"], "8/20")
            self.assertIn("kb514_bundle_ready", b)   # 如实反映观察时点（不写死）
        finally:
            UR._runtime = orig

    def test_cancel_non_succeeded_publishes_zero_numbers(self):
        o = self.rt.ask("M02 2018-06 取消 r2", thread_id="t-kb", capability="commerce", deadline_seconds=120)
        c = self.rt.capability.cancel(o["conversation_id"], o["task_id"])
        self.assertIn(c.get("action"), ("terminal_noop", "cancel_terminal_from_queued", "cancel_terminal_from_awaiting"))
        bad = self.rt._with_guard({"action": "commerce", "state": "cancelled", "task_id": o["task_id"], "result_ref": o["result_ref"],
                                   "report_sha256": o["report_sha256"], "capability_effective": "commerce"}, o["conversation_id"])
        self.assertEqual(len(_rows(bad.get("guard"))), 0)


class ContextPropagationTests(unittest.TestCase):
    def test_run_bounded_propagates_turn_snapshot_across_thread(self):
        import commerce_bundle_runtime as B
        from unified_runtime import UnifiedRuntime
        from agent.unified import budget as UB
        root = Path(tempfile.mkdtemp(prefix="m7er2_ctx_"))
        try:
            rt = UnifiedRuntime(root / "c", root / "r", dispatcher_capacity=2)
            B.TURN_SNAPSHOT.set("MARK_X")
            seen = {}
            rt._run_bounded(lambda: seen.__setitem__("v", B.TURN_SNAPSHOT.get("<default>")) or {}, UB.TurnDeadline("t", deadline_seconds=30))
            B.TURN_SNAPSHOT.set(None)
            self.assertEqual(seen.get("v"), "MARK_X")
        finally:
            shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
