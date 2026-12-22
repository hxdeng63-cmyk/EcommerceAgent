"""MC-07E/revision3 bundle 隔离测试（4 文件 scope 内）。
R2-B1/R2-B2 闭合验证——关键正向 case 在**独立冷进程**执行（本文件以 `python -B tests/test_bundle_entry_isolation.py R3CASE <name>` 自调用），
避免 cache/前序降级造成假通过；组合套件再跑一遍。零 HTTP：bounded_post_chat 与 BoundedChargedCommerceModel._call_once 两路径
本地有界 stub + 计数；RF 经已签 make_client 接缝注入忠实 retrieve stub。不以 FakeKN/只校 identity 作验收。"""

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

CONV = lambda i: "conv_" + f"{i:032x}"  # noqa: E731
PY = str(REPO / ".venv/Scripts/python.exe")


# ------------------------------------------------------------------ 冷进程 case 实现（被自调用执行）
def _case_knowledge_legacy_real_turn(out_path: str):
    """legacy 真实 rt.ask(knowledge)：tool 真实返回（旧版本/条目/直方图）、query>0、无降级、传输计数=1（仅知识汇总）。"""
    TK.TK_RF_TABLE["by_dataset"].update(TK.build_legacy_rf_table())  # 真实 legacy KB → 忠实 RF 表
    TK.install_stubs()
    TK.reset_counts(allow_knowledge_model=True)
    import unified_runtime as UR

    import agent.unified.specialists as SP

    captured = []
    root = TK.temp_root("r3cold_legacy_")
    rt = UR.UnifiedRuntime(root / "c", root / "r", dispatcher_capacity=2)
    _mk = SP.make_knowledge_explain_tool

    def cap(deadline=None, bundle_identity=None):
        t = _mk(deadline, bundle_identity)
        f = t.func

        def w(*a, **k):
            r = f(*a, **k)
            captured.append(r)
            return r

        t.func = w
        return t

    with mock.patch.object(SP, "make_knowledge_explain_tool", cap):
        o = rt.ask("解释 M01 口径", thread_id="t", capability="knowledge", deadline_seconds=60)
    c = TK.counts()
    TK.uninstall_stubs()
    res = {
        "turn_action": o.get("action"),
        "turn_error": o.get("error"),
        "bundle": (o.get("bundle") or {}).get("namespace"),
        "tool_results": len(captured),
        "tool": {
            k: v
            for k, v in (captured[0] if captured else {}).items()
            if k
            in (
                "kb_version",
                "entry_count_total",
                "degraded",
                "error",
                "manifest_entry_histogram_by_ktype",
                "dataset_id",
                "data_version",
            )
        },
        "tool_entries": len((captured[0] if captured else {}).get("entries") or []),
        "counts": c,
    }
    shutil.rmtree(root, ignore_errors=True)
    Path(out_path).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


def _case_knowledge_kb514_real_turn(out_path: str):
    """kb514 真实 rt.ask(knowledge)（Temp 严格 released + RF 忠实 stub）：无 manifest 崩溃、tool 真实返回 V2 版本/条目/直方图、query>0。"""
    TK.install_stubs()
    TK.reset_counts(allow_knowledge_model=True)
    import unified_runtime as UR

    import agent.unified.specialists as SP

    captured = []
    TK.TK_RF_TABLE["by_dataset"].update(TK.build_legacy_rf_table())
    root = TK.temp_root("r3cold_kb514_")
    rt = UR.UnifiedRuntime(root / "c", root / "r", dispatcher_capacity=2)
    ns = KB._NS(root)
    with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
        o0 = rt.ask("解释 M01 口径", thread_id="t", capability="knowledge", deadline_seconds=60)  # legacy pin（成功）
        conv = o0["conversation_id"]
        snap = B.pin_kb514_for_conversation(conv, root / "c")
        B.knowledge_for_snapshot(snap)  # 预加载（released 验证）
        TK.TK_RF_TABLE["by_dataset"][ns.man["dataset_id"]] = (
            ns.table
        )  # 忠实 RF stub（经 make_client 接缝；按 dataset 分区）
        TK.reset_counts(allow_knowledge_model=True)
        _mk = SP.make_knowledge_explain_tool

        def cap(deadline=None, bundle_identity=None):
            t = _mk(deadline, bundle_identity)
            f = t.func

            def w(*a, **k):
                r = f(*a, **k)
                captured.append(r)
                return r

            t.func = w
            return t

        with mock.patch.object(SP, "make_knowledge_explain_tool", cap):
            o = rt.ask("解释 M01 口径", thread_id="t", capability="knowledge", deadline_seconds=60)
        c = TK.counts()
        ev = o.get("evidence") or []
    TK.uninstall_stubs()
    res = {
        "turn_action": o.get("action"),
        "turn_error": o.get("error"),
        "bundle": (o.get("bundle") or {}).get("namespace"),
        "tool_results": len(captured),
        "tool": {
            k: v
            for k, v in (captured[0] if captured else {}).items()
            if k
            in (
                "kb_version",
                "entry_count_total",
                "degraded",
                "error",
                "manifest_entry_histogram_by_ktype",
                "dataset_id",
            )
        },
        "tool_entries": len((captured[0] if captured else {}).get("entries") or []),
        "evidence_kb": [e.get("kb_version") for e in ev if e.get("kind") == "kb"],
        "counts": c,
    }
    shutil.rmtree(root, ignore_errors=True)
    Path(out_path).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


def _case_concurrent_two_sessions(out_path: str):
    """kb514 与 legacy 两会话并发：各自 turn 成功、各自工具返回各自版本、identity 不串（模块级捕获；turn 线程名不区分会话）。"""
    import threading

    TK.TK_RF_TABLE["by_dataset"].update(TK.build_legacy_rf_table())
    TK.install_stubs()
    TK.reset_counts(allow_knowledge_model=True)
    import unified_runtime as UR

    import agent.unified.specialists as SP

    root = TK.temp_root("r3cold_conc_")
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

    with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd), mock.patch.object(SP, "make_knowledge_explain_tool", cap):
        o0 = rt.ask("解释 M01 口径", thread_id="t-kb", capability="knowledge", deadline_seconds=60)
        snap = B.pin_kb514_for_conversation(o0["conversation_id"], root / "c")
        B.knowledge_for_snapshot(snap)
        TK.TK_RF_TABLE["by_dataset"][ns.man["dataset_id"]] = ns.table
        seen.clear()
        TK.reset_counts(allow_knowledge_model=True)
        outs = {}

        def run(tid):
            outs[tid] = rt.ask("解释 M01 口径", thread_id=tid, capability="knowledge", deadline_seconds=60)

        ts = [threading.Thread(target=run, args=("t-kb",)), threading.Thread(target=run, args=("t-leg",))]
        [t.start() for t in ts]
        [t.join() for t in ts]
        c = TK.counts()
    TK.uninstall_stubs()
    res = {
        "kb_turn": {
            "action": outs["t-kb"].get("action"),
            "error": outs["t-kb"].get("error"),
            "bundle": outs["t-kb"]["bundle"]["namespace"],
        },
        "leg_turn": {
            "action": outs["t-leg"].get("action"),
            "error": outs["t-leg"].get("error"),
            "bundle": outs["t-leg"]["bundle"]["namespace"],
        },
        "tool_versions": sorted({x["kb_version"] for x in seen}),
        "tool_identities_distinct": len({x["identity"] for x in seen}) == 2,
        "any_degraded": any(x["degraded"] or x["error"] for x in seen),
        "tool_calls": len(seen),
        "counts": c,
    }
    shutil.rmtree(root, ignore_errors=True)
    Path(out_path).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


def _case_unexpected_transport_fails(out_path: str):
    """negative：未显式允许传输时，知识 turn 的模型汇总若触达 bounded_post_chat → 记为 unexpected（测试侧必须失败）。"""
    TK.install_stubs()
    TK.reset_counts(allow_knowledge_model=False, allow_planner_model=False)
    import unified_runtime as UR

    root = TK.temp_root("r3cold_neg_")
    rt = UR.UnifiedRuntime(root / "c", root / "r", dispatcher_capacity=2)
    o = rt.ask("解释 M01 口径", thread_id="t", capability="knowledge", deadline_seconds=60)
    c = TK.counts()
    TK.uninstall_stubs()
    shutil.rmtree(root, ignore_errors=True)
    Path(out_path).write_text(
        json.dumps(
            {"unexpected": c["unexpected_transport"], "bpc": c["bounded_post_chat"], "turn_error": o.get("error")},
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )


CASES = {
    "legacy_real_turn": _case_knowledge_legacy_real_turn,
    "kb514_real_turn": _case_knowledge_kb514_real_turn,
    "concurrent": _case_concurrent_two_sessions,
    "unexpected_transport": _case_unexpected_transport_fails,
}


def _run_cold(name: str) -> dict:
    out = BATCH / f"cold_{name}.json"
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
        raise AssertionError(f"cold case {name} failed rc={r.returncode}\n{r.stderr[-1500:]}")
    return json.loads(out.read_text(encoding="utf-8"))


if __name__ == "__main__" and len(sys.argv) >= 4 and sys.argv[1] == "R3CASE":
    CASES[sys.argv[2]](sys.argv[3])
    sys.exit(0)


# ------------------------------------------------------------------ 组合套件（unittest）
class R3KnowledgeConsumers(unittest.TestCase):
    """每个关键正向在独立冷进程执行后断言（不以 FakeKN/只校 identity 作验收）。"""

    def test_legacy_real_turn_retrieves_and_returns_old_version(self):
        r = _run_cold("legacy_real_turn")
        self.assertEqual((r["turn_action"], r["turn_error"]), ("knowledge", None))
        self.assertEqual(r["bundle"], "legacy")
        self.assertEqual(r["tool_results"], 1)
        self.assertNotIn("degraded", r["tool"])
        self.assertNotIn("error", r["tool"])
        self.assertEqual(r["tool"]["kb_version"], "commerce-m5-kb-v1")
        self.assertEqual(r["tool"]["entry_count_total"], 28)
        self.assertEqual(r["tool"]["manifest_entry_histogram_by_ktype"], {"schema": 12, "metric": 11, "method": 5})
        self.assertTrue(r["tool_entries"] > 0)
        self.assertEqual(r["counts"]["unexpected_transport"], [])
        self.assertEqual(r["counts"]["bounded_post_chat"], 1)  # 恰 1 次知识汇总（有界 stub）

    def test_kb514_real_turn_no_manifest_crash_and_v2_version(self):
        r = _run_cold("kb514_real_turn")
        self.assertEqual((r["turn_action"], r["turn_error"]), ("knowledge", None), r)
        self.assertEqual(r["bundle"], "kb514")
        self.assertEqual(r["tool_results"], 1)
        self.assertNotIn("error", r["tool"])
        self.assertNotIn("degraded", r["tool"])
        self.assertEqual(r["tool"]["kb_version"], "commerce-kb-514-v1")
        self.assertEqual(r["tool"]["entry_count_total"], 2)
        self.assertEqual(r["tool"]["manifest_entry_histogram_by_ktype"], {"metric": 1, "schema": 1})
        self.assertTrue(r["tool_entries"] > 0)
        self.assertEqual(r["evidence_kb"], ["commerce-kb-514-v1"])  # 证据 provenance 来自 pin（非硬编码旧版本）
        self.assertGreaterEqual(r["counts"].get("rf_retrieve", 0), 1)  # 真实 RF 检索发生（非降级）
        self.assertEqual(r["counts"]["unexpected_transport"], [])

    def test_concurrent_kb514_and_legacy_sessions_isolated(self):
        r = _run_cold("concurrent")
        self.assertEqual(r["kb_turn"], {"action": "knowledge", "error": None, "bundle": "kb514"})
        self.assertEqual(r["leg_turn"], {"action": "knowledge", "error": None, "bundle": "legacy"})
        self.assertEqual(r["tool_versions"], ["commerce-kb-514-v1", "commerce-m5-kb-v1"])
        self.assertTrue(r["tool_identities_distinct"])
        self.assertFalse(r["any_degraded"])
        self.assertEqual(r["tool_calls"], 2)
        self.assertEqual(r["counts"]["unexpected_transport"], [])

    def test_unexpected_transport_is_detected(self):
        r = _run_cold("unexpected_transport")
        self.assertEqual(r["unexpected"], ["bounded_post_chat"])  # 未允许 → 被计数并可见（测试侧据此失败）


class BundleResolveIsolation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.convroot = self.root / "conversations"
        self.convroot.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_requested_enum_and_notready(self):
        with self.assertRaises(B.BundleNotReady) as c:
            B.resolve_turn_snapshot(CONV(1), self.convroot, requested="evil")
        self.assertEqual(c.exception.code, "REQUESTED_INVALID")
        with self.assertRaises(B.BundleNotReady) as c:
            B.resolve_turn_snapshot(CONV(1), self.convroot, requested="kb514")
        self.assertEqual(c.exception.code, "KB514_FIRST_PIN_REQUIRES_PIN_KB514")
        empty_ns = self.root / "commerce_kb_514_empty"
        empty_ns.mkdir()
        with mock.patch.object(B, "KB514_NAMESPACE_DIR", empty_ns):
            with self.assertRaises(B.BundleNotReady) as c:
                B.pin_kb514_for_conversation(CONV(1), self.convroot)
            self.assertTrue(c.exception.code.startswith("KB514_"))
        try:
            live = B.pin_kb514_for_conversation(CONV(2), self.convroot)
            self._live = {"published_by_other": True, "kb_version": live.pin["kb"]["kb_version"]}
        except B.BundleNotReady as e:
            self._live = {"published_by_other": False, "code": e.code}

    def test_draft_gate_closed_manifest_drift_rejected_before_any_retrieval(self):
        for kw, code in (
            (dict(publish_ready=False), "DRAFT_NOT_READABLE"),
            (dict(gate_open=False), "KNOWLEDGE_GATE_CLOSED"),
            (dict(drift="manifest_sha"), "KNOWLEDGE_MANIFEST_DRIFT"),
        ):
            ns = KB._NS(self.root, **kw)
            with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
                with self.assertRaises(B.BundleNotReady) as c:
                    B.pin_kb514_for_conversation(CONV(3), self.convroot)
                self.assertEqual(c.exception.code, "KB514_" + code, kw)

    def test_in_flight_owner_not_changed_by_switch(self):
        ns = KB._NS(self.root)
        with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
            s1 = B.pin_kb514_for_conversation(CONV(5), self.convroot)
            in_flight = B.resolve_turn_snapshot(CONV(5), self.convroot)
            s2 = B.switch_conversation_bundle(
                CONV(5), self.convroot, "legacy", expected_pin_sha256=in_flight.pin_sha256, reason="r3"
            )
            self.assertEqual(s2.namespace, "legacy")
            self.assertEqual((in_flight.namespace, in_flight.pin_sha256), ("kb514", s1.pin_sha256))
            self.assertEqual(
                (
                    B.resolve_turn_snapshot(CONV(5), self.convroot).namespace,
                    B.resolve_turn_snapshot(CONV(5), self.convroot).seq,
                ),
                ("legacy", 2),
            )

    def test_restart_recovers_bundle_record(self):
        ns = KB._NS(self.root)
        with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
            s = B.pin_kb514_for_conversation(CONV(6), self.convroot)
            s2 = B.resolve_turn_snapshot(CONV(6), self.convroot)  # 新调用：持久记录恢复（每 turn 重验同一 authority）
        self.assertEqual((s2.namespace, s2.identity), ("kb514", s.identity))


if __name__ == "__main__":
    unittest.main(verbosity=2)
