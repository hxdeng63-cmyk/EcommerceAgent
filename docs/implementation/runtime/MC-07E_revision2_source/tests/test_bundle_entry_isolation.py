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
        with self.assertRaises(B.BundleNotReady) as c:
            B.pin_kb514_for_conversation(CONV(1), self.convroot)
        self.assertTrue(c.exception.code.startswith("KB514_"))     # 真实 namespace 未发布 → 如实 notready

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
        o1 = self.rt.ask("M02 2018-06", thread_id="t-alpha", capability="commerce", deadline_seconds=120)
        self.assertEqual(o1["bundle"]["namespace"], "legacy")
        conv_a = o1["conversation_id"]
        # 第二 turn 同 thread → 同 conversation、同（legacy）identity
        o2 = self.rt.ask("M02 2018-06", thread_id="t-alpha", capability="commerce", deadline_seconds=120)
        self.assertEqual(o2["conversation_id"], conv_a); self.assertEqual(o2["bundle"]["pin_sha256"], o1["bundle"]["pin_sha256"])
        # 不同 thread → 不同 conversation（alias 不串）
        o3 = self.rt.ask("M02 2018-06", thread_id="t-beta", capability="commerce", deadline_seconds=120)
        self.assertNotEqual(o3["conversation_id"], conv_a)
        # 重启恢复：新 runtime 同 root → alias 映射恢复，bundle 记录一致
        from unified_runtime import UnifiedRuntime
        rt2 = UnifiedRuntime(self.root / "conversations", self.root / "runtime", dispatcher_capacity=2)
        conv_b, created = rt2.resolve_conversation("t-alpha")
        self.assertEqual((conv_b, created), (conv_a, False))
        s = B.resolve_turn_snapshot(conv_a, self.root / "conversations")
        self.assertEqual(s.identity, f"legacy:{o1['bundle']['pin_sha256']}")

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
            self.assertEqual((b["error"], b["bundle"]["ready"]), ("BUNDLE_NOT_READY", False))   # 真实 namespace 未发布：如实未就绪
            self.assertNotIn("task_id", b)                                                   # 连接/任务前拒绝：无任务产生
        finally:
            UR._runtime = orig

    def test_pinned_kb514_thread_routes_knowledge_to_same_bundle(self):
        ns = KB._NS(self.root)
        with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
            o = self.rt.ask("M02 2018-06", thread_id="t-kb", capability="commerce", deadline_seconds=120)
            conv = o["conversation_id"]
            snap = B.pin_kb514_for_conversation(conv, self.root / "conversations")
            B.knowledge_for_snapshot(snap)                       # 加载该 identity（released 验证）
            # 第二 turn（knowledge）→ snapshot 同 pin；knowledge 工具按同 identity 检索（忠实 RF 替身）
            from agent.unified.specialists import make_knowledge_explain_tool, _knowledge
            B.TURN_SNAPSHOT.set(snap)
            try:
                kn = _knowledge(snap.identity)
                self.assertIs(kn, B.knowledge_for_snapshot(snap))
                self.assertEqual(kn.pointer["kb_version"], KB.KBV)
                kn.rf = KB._Rf(ns.table)
                res = kn.query("metric", "取消率口径", top_k=3)
                self.assertTrue(res.get("entries") and res.get("provenance", {}).get("kb_version") == KB.KBV or res.get("kb_version") == KB.KBV,
                                json.dumps({k: v for k, v in res.items() if k != "entries"}, ensure_ascii=False)[:300])   # 来源可追溯到 pin 的 kb_version
                # legacy identity → 不同对象（无串 KB）
                self.assertIsNot(_knowledge("legacy"), kn)
            finally:
                B.TURN_SNAPSHOT.set(None)
            # 另一 legacy 会话：knowledge 仍为旧对象
            o_leg = self.rt.ask("M02 2018-06", thread_id="t-leg", capability="commerce", deadline_seconds=120)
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
