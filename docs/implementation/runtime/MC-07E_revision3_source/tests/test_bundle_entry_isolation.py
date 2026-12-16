# -*- coding: utf-8 -*-
"""MC-07E bundle 入口隔离测试（隔离 Temp；kb514 用 Temp 严格 released 样例 + 忠实 RF 替身——合成审批，不触碰真实 namespace/原 49 draft）。
覆盖：requested 枚举/非法字段 HTTP 前拒；kb514 未发布如实 notready；draft/gate 关/manifest 漂移在连接前拒；
已 pin 与未 pin 隔离；同 thread 第二 turn 继承与重启恢复；alias 不同 thread 不串；CAS 切换/回滚；supervisor/knowledge 同 pin；
knowledge identity 隔离（无全局 singleton）；metrics 端点如实。"""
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

import commerce_bundle_runtime as B  # noqa: E402
import tests.test_commerce_knowledge_v2 as KB  # noqa: E402 — 只读复用已签 released-namespace 构造器与 RF 替身

CONV = lambda i: "conv_" + f"{i:032x}"   # noqa: E731


class BundleResolveIsolation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name)
        self.convroot = self.root / "conversations"; self.convroot.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_requested_enum_and_notready(self):
        with self.assertRaises(B.BundleNotReady) as c:
            B.resolve_turn_snapshot(CONV(1), self.convroot, requested="evil")
        self.assertEqual(c.exception.code, "REQUESTED_INVALID")
        with self.assertRaises(B.BundleNotReady) as c:
            B.resolve_turn_snapshot(CONV(1), self.convroot, requested="kb514")
        self.assertEqual(c.exception.code, "KB514_FIRST_PIN_REQUIRES_PIN_KB514")
        # 未发布 namespace（Temp 空目录，确定性）→ 首 pin 如实 notready；不写死 live 状态（并行线程可能已发布真实 namespace）
        empty_ns = self.root / "commerce_kb_514_empty"; empty_ns.mkdir()
        with mock.patch.object(B, "KB514_NAMESPACE_DIR", empty_ns):
            with self.assertRaises(B.BundleNotReady) as c:
                B.pin_kb514_for_conversation(CONV(1), self.convroot)
            self.assertTrue(c.exception.code.startswith("KB514_"))
        # 观察时点：live namespace 若已由并行线程发布，首 pin 可成功（仅观察，不覆盖、不断言成败）
        try:
            live = B.pin_kb514_for_conversation(CONV(2), self.convroot)
            self._live_observation = {"published_by_other": True, "namespace": live.namespace, "kb_version": live.pin["kb"]["kb_version"]}
        except B.BundleNotReady as e:
            self._live_observation = {"published_by_other": False, "code": e.code}

    def test_unpinned_session_is_legacy_and_pinned_is_isolated(self):
        s1 = B.resolve_turn_snapshot(CONV(1), self.convroot)
        self.assertEqual((s1.namespace, s1.persisted), ("legacy", False))
        # 同一会话首 pin（Temp released 样例；合成审批）→ 另一会话仍 legacy（隔离）
        ns = KB._NS(self.root)
        with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
            s_pin = B.pin_kb514_for_conversation(CONV(2), self.convroot)
            self.assertEqual(s_pin.namespace, "kb514"); self.assertTrue(s_pin.persisted)
            s2a = B.resolve_turn_snapshot(CONV(2), self.convroot)
            self.assertEqual(s2a.identity, s_pin.identity); self.assertEqual(s2a.seq, 1)
            # 已 pin 会话忽略 requested=legacy（不隐式切换）
            s2b = B.resolve_turn_snapshot(CONV(2), self.convroot, requested="legacy")
            self.assertEqual((s2b.namespace, s2b.requested_ignored), ("kb514", True))
        s1b = B.resolve_turn_snapshot(CONV(1), self.convroot)
        self.assertEqual((s1b.namespace, s1b.identity), ("legacy", s1.identity))
        self.assertNotEqual(s1b.identity, s_pin.identity)

    def test_draft_gate_closed_manifest_drift_rejected_before_any_retrieval(self):
        for kw, code in ((dict(publish_ready=False), "DRAFT_NOT_READABLE"), (dict(gate_open=False), "KNOWLEDGE_GATE_CLOSED"),
                         (dict(drift="manifest_sha"), "KNOWLEDGE_MANIFEST_DRIFT")):
            ns = KB._NS(self.root, **kw)
            with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
                with self.assertRaises(B.BundleNotReady) as c:
                    B.pin_kb514_for_conversation(CONV(3), self.convroot)
                self.assertEqual(c.exception.code, "KB514_" + code, kw)

    def test_every_turn_reverifies_pin_against_authority(self):
        ns = KB._NS(self.root)
        with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
            B.pin_kb514_for_conversation(CONV(4), self.convroot)
            s = B.resolve_turn_snapshot(CONV(4), self.convroot)
            self.assertEqual(s.namespace, "kb514")
            g = ns.nd / "release" / "gate.json"; d = json.loads(g.read_text()); d["state"] = "closed"; g.write_text(json.dumps(d))
            with self.assertRaises(B.BundleNotReady) as c:
                B.resolve_turn_snapshot(CONV(4), self.convroot)
            self.assertEqual(c.exception.code, "PIN_VERIFY_FAILED")     # gate 中途关闭 → 模型/SQL/检索前拒

    def test_switch_cas_and_rollback(self):
        from knowledge_bundle_selector import history
        ns = KB._NS(self.root)
        with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
            B.pin_kb514_for_conversation(CONV(5), self.convroot)
            cur = B.resolve_turn_snapshot(CONV(5), self.convroot)
            with self.assertRaises(B.BundleNotReady) as c:
                B.switch_conversation_bundle(CONV(5), self.convroot, "legacy", expected_pin_sha256="0" * 64, reason="r")   # CAS 失败
            self.assertEqual(c.exception.code, "PIN_CAS_FAILED")
            sw = B.switch_conversation_bundle(CONV(5), self.convroot, "legacy", expected_pin_sha256=cur.pin_sha256, reason="explicit_switch")
            self.assertEqual((sw.namespace, sw.seq), ("legacy", 2))
            self.assertEqual(len(history(CONV(5), self.convroot)), 2)
            back = B.switch_conversation_bundle(CONV(5), self.convroot, "kb514", expected_pin_sha256=sw.pin_sha256, reason="switch_back")
            self.assertEqual((back.namespace, back.seq), ("kb514", 3))


class RuntimeEntryIsolation(unittest.TestCase):
    """UnifiedRuntime 真实入口：thread/alias/restart/supervisor/knowledge 同 pin；requested 经 API 400/BUNDLE_NOT_READY。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name)
        from unified_runtime import UnifiedRuntime
        self.rt = UnifiedRuntime(self.root / "conversations", self.root / "runtime", dispatcher_capacity=2)

    def tearDown(self):
        self.tmp.cleanup()

    def test_ask_bundle_field_and_restart_recovery_and_alias_isolation(self):
        # B2 生效：metric 问句在 legacy pin 下拒绝（DW_OWNER_MISMATCH）；这里用 legacy 问句验证 thread/alias/恢复语义
        o1 = self.rt.ask("2018年6月和7月比较", thread_id="t-alpha", capability="commerce", deadline_seconds=120)
        self.assertEqual(o1["bundle"]["namespace"], "legacy")
        conv_a = o1["conversation_id"]
        o2 = self.rt.ask("2018年6月和7月比较", thread_id="t-alpha", capability="commerce", deadline_seconds=120)
        self.assertEqual(o2["conversation_id"], conv_a); self.assertEqual(o2["bundle"]["pin_sha256"], o1["bundle"]["pin_sha256"])
        o3 = self.rt.ask("2018年6月和7月比较", thread_id="t-beta", capability="commerce", deadline_seconds=120)
        self.assertNotEqual(o3["conversation_id"], conv_a)
        from unified_runtime import UnifiedRuntime
        rt2 = UnifiedRuntime(self.root / "conversations", self.root / "runtime", dispatcher_capacity=2)
        conv_b, created = rt2.resolve_conversation("t-alpha")
        self.assertEqual((conv_b, created), (conv_a, False))
        s = B.resolve_turn_snapshot(conv_a, self.root / "conversations")
        self.assertEqual(s.identity, f"legacy:{o1['bundle']['pin_sha256']}")

    def test_legacy_pin_metric_refused_before_sql(self):
        o = self.rt.ask("M02 2018-06", thread_id="t-lm", capability="commerce", deadline_seconds=120)
        self.assertEqual((o["state"], o["bundle"]["namespace"]), ("failed", "legacy"))

    def test_requested_via_api(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        import unified_router as UR
        app = FastAPI(); app.include_router(UR.router)
        orig = UR._runtime; UR._runtime = lambda: self.rt
        try:
            c = TestClient(app)
            self.assertEqual(c.post("/api/unified/ask", json={"query": "M02 2018-06", "requested": "evil"}).status_code, 400)
            self.assertEqual(c.post("/api/unified/ask", json={"query": "M02 2018-06", "db": "commerce_dw"}).status_code, 400)
            r = c.post("/api/unified/ask", json={"query": "M02 2018-06", "requested": "kb514"})
            self.assertEqual(r.status_code, 200)
            b = r.json()
            # 观察时点语义：真实 namespace 若未发布（无记录会话首 pin kb514）→ 如实 BUNDLE_NOT_READY；若并行线程已发布且该会话无记录，
            # selector 仍要求显式首 pin（KB514_FIRST_PIN_REQUIRES_PIN_KB514）→ 同样结构化拒绝、无任务产生。不写死 live 状态。
            self.assertIn(b.get("error"), ("BUNDLE_NOT_READY", None))
            if b.get("error") == "BUNDLE_NOT_READY":
                self.assertEqual(b["bundle"]["ready"], False); self.assertNotIn("task_id", b)
        finally:
            UR._runtime = orig

    def test_knowledge_identity_propagates_across_run_bounded_and_is_isolated(self):
        """B1（revision2）：真实 rt.ask 跨 _run_bounded 线程边界 → knowledge runnable 收到 owner snapshot 的 identity；两会话并发不串。"""
        ns = KB._NS(self.root)
        with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
            o = self.rt.ask("解释 M01 口径", thread_id="t-kb", capability="knowledge", deadline_seconds=60)
            conv = o["conversation_id"]
            snap = B.pin_kb514_for_conversation(conv, self.root / "conversations")
            B.knowledge_for_snapshot(snap)
            import agent.unified.specialists as SP
            import threading
            captured = []
            orig = SP.knowledge_single_shot_subagent
            def rec(*, budget, deadline=None, model_name=None, bundle_identity=None):
                captured.append((threading.get_ident(), bundle_identity))
                return orig(budget=budget, deadline=deadline, model_name=model_name, bundle_identity=bundle_identity)
            with mock.patch.object(SP, "knowledge_single_shot_subagent", rec):
                self.rt.ask("解释 M01 口径", thread_id="t-kb", capability="knowledge", deadline_seconds=60)
                self.rt.ask("解释 M01 口径", thread_id="t-leg", capability="knowledge", deadline_seconds=60)
            ids = [b for _, b in captured]
            self.assertEqual(ids[-2], snap.identity)                      # kb514 会话：真实跨线程 identity
            self.assertTrue(ids[-1].startswith("legacy:"))                 # legacy 会话：legacy identity
            self.assertNotEqual(ids[-2], ids[-1])
            # 并发两会话：各自 identity，不串
            conc = []
            def run(tid):
                with mock.patch.object(SP, "knowledge_single_shot_subagent", lambda **kw: conc.append(kw.get("bundle_identity")) or orig(**kw)):
                    self.rt.ask("解释 M01 口径", thread_id=tid, capability="knowledge", deadline_seconds=60)
            ts = [threading.Thread(target=run, args=("t-kb",)), threading.Thread(target=run, args=("t-leg",))]
            [t.start() for t in ts]; [t.join() for t in ts]
            self.assertEqual(sorted(str(x).split(":")[0] for x in conc), ["kb514", "legacy"])

    def test_in_flight_owner_not_changed_by_switch(self):
        """在途 owner：switch 改变下一 turn 的 snapshot，已取 snapshot 对象（在途 task owner 绑定）不变。"""
        ns = KB._NS(self.root)
        with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
            o = self.rt.ask("解释 M01 口径", thread_id="t-sw", capability="knowledge", deadline_seconds=60)
            conv = o["conversation_id"]
            s1 = B.pin_kb514_for_conversation(conv, self.root / "conversations")
            in_flight = B.resolve_turn_snapshot(conv, self.root / "conversations")
            s2 = B.switch_conversation_bundle(conv, self.root / "conversations", "legacy", expected_pin_sha256=in_flight.pin_sha256, reason="r2")
            self.assertEqual(s2.namespace, "legacy")
            self.assertEqual(in_flight.namespace, "kb514"); self.assertEqual(in_flight.pin_sha256, s1.pin_sha256)   # 在途不变
            nxt = B.resolve_turn_snapshot(conv, self.root / "conversations")
            self.assertEqual((nxt.namespace, nxt.seq), ("legacy", 2))                                                     # 下一 turn 生效

    def test_pinned_kb514_thread_routes_knowledge_to_same_bundle(self):
        """kb514 pin 下 knowledge_explain 工具以显式 bundle identity（owner snapshot）检索 → 命中同一 bundle（忠实 RF 替身）；
        不在测试线程手设 contextvar。"""
        ns = KB._NS(self.root)
        with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
            o = self.rt.ask("解释 M01 口径", thread_id="t-kb", capability="knowledge", deadline_seconds=60)
            conv = o["conversation_id"]
            snap = B.pin_kb514_for_conversation(conv, self.root / "conversations")
            kn = B.knowledge_for_snapshot(snap)
            kn.rf = KB._Rf(ns.table)                                   # 忠实 RF 替身（零实际 RF HTTP）
            from agent.unified.specialists import make_knowledge_explain_tool, _knowledge
            tool = make_knowledge_explain_tool(None, bundle_identity=snap.identity)   # 显式绑定（与 runtime 注入同一 identity）
            res = tool.invoke({"query": "取消率口径", "top_k": 3})
            self.assertIn("kb_version", json.dumps(res, ensure_ascii=False))
            self.assertIs(_knowledge(snap.identity), kn)
            self.assertEqual(kn.pointer["kb_version"], KB.KBV)
            self.assertIsNot(_knowledge("legacy"), kn)
        o_leg = self.rt.ask("解释 M01 口径", thread_id="t-leg", capability="knowledge", deadline_seconds=60)
        self.assertEqual(o_leg["bundle"]["namespace"], "legacy")

    def test_kb_evidence_provenance_from_pin_not_hardcoded(self):
        ns = KB._NS(self.root)
        with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
            snap = B.pin_kb514_for_conversation(CONV(9), self.root / "conversations")
            ev = snap.kb_evidence()
            self.assertEqual((ev["namespace"], ev["kb_version"], ev["source"]), ("kb514", KB.KBV, "commerce_kb_514"))
            self.assertEqual(ev["manifest_sha256"], snap.pin["kb"]["manifest_sha256"])
        self.assertEqual(B.resolve_turn_snapshot(CONV(8), self.root / "conversations").kb_evidence()["kb_version"], "commerce-m5-kb-v1")


if __name__ == "__main__":
    unittest.main(verbosity=2)
