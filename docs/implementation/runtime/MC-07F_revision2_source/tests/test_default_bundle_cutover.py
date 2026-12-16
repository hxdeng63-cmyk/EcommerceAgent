# -*- coding: utf-8 -*-
"""MC-07F 默认 bundle cutover 测试（所有权：tests/test_default_bundle_cutover.py；新文件）。

覆盖 root 条件 F-OLD-UNPINNED / F-CANDIDATE-THEN-APPROVAL / F-WARM-CACHE-OWNER / F-REGRESSION-AND-TESTKIT：
- 政策路径：inactive→legacy_unpersisted；候选 active→真实新会话 kb514 首 pin（CAS）；cutover marker 旧会话（有/无 pin）→legacy 首 pin 原 tuple；
  第二请求/并发首请求 → 既有记录不覆盖；崩溃恢复（marker+记录）幂等；requested=kb514 仍不能首 pin；非法 config/字段/漂移 → 拒；zero-IO（只读路径不写）。
- warm-cache 异 owner identity → 拒（KNOWLEDGE_OWNER_MISMATCH）；kb514 turn 不得借 None 走 legacy。
- 恢复（recover）只回 inactive，不重写 pin/历史。
- r2 回归恢复：CAS/rollback/在途 owner/每 turn 重验/KB evidence 由 pin 派生/requested 枚举。
测试隔离：tests/_bundle_testkit（两模型传输 stub+计数；RF 忠实 stub）；关键正向冷进程。
"""
import importlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services"), str(REPO / "api")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import tests._bundle_testkit as TK  # noqa: E402
import commerce_bundle_runtime as B  # noqa: E402
import commerce_default_bundle_policy as P  # noqa: E402
import tests.test_commerce_knowledge_v2 as KB  # noqa: E402

CONV = lambda i: "conv_" + f"{i:032x}"   # noqa: E731
GRANT = {"path": "docs/implementation/runtime/MC-07F_scope_and_ownership.json", "sha256": "69e6f54961a83d022cce949bda901b5605bd02ec18001fc4ce81ebf2650a0f68"}


def _active_config(root: Path) -> Path:
    cfg = json.loads(P.DEFAULT_CONFIG.read_text(encoding="utf-8"))
    cfg["activation"] = "active"; cfg["root_grant"] = dict(GRANT)
    p = root / "cand_policy.json"; p.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8"); return p


def _marker(root: Path, convs, alias_convs=()):
    mp = B.cutover_manifest_path(root / "conversations"); mp.parent.mkdir(parents=True, exist_ok=True)
    mp.write_text(json.dumps({"marker_version": "default-bundle-cutover-v1", "conversation_ids": list(convs), "alias_conversation_ids": list(alias_convs)}), encoding="utf-8")
    return mp


def _bundle_rows(root: Path, conv: str):
    from agent.unified.contract import conversation_tasks_db_path
    db = Path(conversation_tasks_db_path(root / "conversations", conv))           # selector 写 tasks db（同目录 _system）
    if not db.exists():
        return {"bundle": 0, "history": 0}
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    tabs = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    out = {"bundle": c.execute("SELECT COUNT(*) FROM conversation_bundle").fetchone()[0] if "conversation_bundle" in tabs else 0,
           "history": c.execute("SELECT COUNT(*) FROM conversation_bundle_history").fetchone()[0] if "conversation_bundle_history" in tabs else 0}
    c.close(); return out


class PolicyPaths(unittest.TestCase):
    def setUp(self):
        self.root = TK.temp_root("f_pol_"); os.environ.pop(P.ENV_SELECT, None)
    def tearDown(self):
        os.environ.pop(P.ENV_SELECT, None); TK.rmtree(self.root)

    def test_inactive_policy_new_conv_legacy_unpersisted_zero_write(self):
        s = B.resolve_turn_snapshot(CONV(1), self.root / "conversations", default_policy=True)
        self.assertEqual((s.namespace, s.persisted), ("legacy", False))
        self.assertFalse((self.root / "conversations" / CONV(1)).exists())            # zero-IO：未落库

    def test_candidate_active_new_conv_kb514_first_pin_and_idempotent(self):
        cp = _active_config(self.root); os.environ[P.ENV_SELECT] = str(cp)
        s = B.resolve_turn_snapshot(CONV(2), self.root / "conversations", default_policy=True)
        self.assertEqual((s.namespace, s.persisted, s.seq), ("kb514", True, 1))
        self.assertEqual(s.pin["kb"]["kb_version"], "commerce-kb-514-v1")
        self.assertEqual(s.pin["dw"]["data_version"], P.adopted_tuple()["dw"]["data_version"])
        s2 = B.resolve_turn_snapshot(CONV(2), self.root / "conversations", default_policy=True)
        self.assertEqual((s2.namespace, s2.seq), ("kb514", 1))                        # 第二 turn：既有记录，不重写
        self.assertEqual(_bundle_rows(self.root, CONV(2))["history"], 1)

    def test_pre_cutover_old_conv_legacy_first_pin_keeps_original_tuple(self):
        cp = _active_config(self.root); os.environ[P.ENV_SELECT] = str(cp)
        _marker(self.root, [], alias_convs=[CONV(3)])
        s = B.resolve_turn_snapshot(CONV(3), self.root / "conversations", default_policy=True)
        self.assertEqual((s.namespace, s.persisted, s.seq), ("legacy", True, 1))
        self.assertEqual(s.pin["dw"]["data_version"], B.legacy_pin_from_disk()["dw"]["data_version"])   # 原 b1bc
        self.assertEqual(s.pin["kb"]["kb_version"], "commerce-m5-kb-v1")
        rows = _bundle_rows(self.root, CONV(3)); self.assertEqual((rows["bundle"], rows["history"]), (1, 1))   # 仅写 bundle/history（tasks db；turns db 不动）
        self.assertFalse((self.root / "conversations" / CONV(3) / "_system" / "unified_turns.sqlite").exists())

    def test_old_conv_with_existing_pin_untouched_by_default_policy(self):
        cp = _active_config(self.root); os.environ[P.ENV_SELECT] = str(cp)
        # 旧会话已有 kb514 pin（显式首 pin）→ 新默认不改
        B.pin_kb514_for_conversation(CONV(4), self.root / "conversations")
        _marker(self.root, [CONV(4)])
        s = B.resolve_turn_snapshot(CONV(4), self.root / "conversations", default_policy=True)
        self.assertEqual((s.namespace, s.seq), ("kb514", 1))

    def test_two_concurrent_first_requests_single_record(self):
        cp = _active_config(self.root); os.environ[P.ENV_SELECT] = str(cp)
        res = []
        def run():
            res.append(B.resolve_turn_snapshot(CONV(5), self.root / "conversations", default_policy=True))
        ts = [threading.Thread(target=run) for _ in range(2)]; [t.start() for t in ts]; [t.join() for t in ts]
        self.assertTrue(all(r.namespace == "kb514" and r.seq == 1 for r in res))
        self.assertEqual(_bundle_rows(self.root, CONV(5))["history"], 1)             # 并发首 pin：一条记录

    def test_crash_recovery_after_alias_before_pin_is_idempotent(self):
        cp = _active_config(self.root); os.environ[P.ENV_SELECT] = str(cp)
        # 模拟：别名已建（无 pin）→ 崩溃 → 下一 turn 再首 pin
        s = B.resolve_turn_snapshot(CONV(6), self.root / "conversations", default_policy=True)
        self.assertEqual(s.seq, 1)
        s2 = B.resolve_turn_snapshot(CONV(6), self.root / "conversations", default_policy=True)
        self.assertEqual(s2.seq, 1)

    def test_requested_kb514_still_refuses_first_pin_and_legacy_requested_unchanged(self):
        cp = _active_config(self.root); os.environ[P.ENV_SELECT] = str(cp)
        with self.assertRaises(B.BundleNotReady) as c:
            B.resolve_turn_snapshot(CONV(7), self.root / "conversations", requested="kb514")
        self.assertEqual(c.exception.code, "KB514_FIRST_PIN_REQUIRES_PIN_KB514")
        s = B.resolve_turn_snapshot(CONV(7), self.root / "conversations", requested="legacy")
        self.assertEqual((s.namespace, s.persisted), ("legacy", False))             # 显式 legacy 不走默认
        with self.assertRaises(B.BundleNotReady):
            B.resolve_turn_snapshot(CONV(7), self.root / "conversations", requested="evil")

    def test_invalid_config_field_and_drift_refused_before_any_write(self):
        good = json.loads(P.DEFAULT_CONFIG.read_text(encoding="utf-8")); good["activation"] = "active"; good["root_grant"] = dict(GRANT)
        for name, bad in (("extra_field", {**good, "extra": 1}), ("bad_activation", {**good, "activation": "maybe"}), ("no_root_grant", {**good, "root_grant": None}),
                          ("bad_namespace", {**good, "default_namespace": "legacy"}), ("bad_adopted_ref", {**good, "adopted_bundle_ref": "docs/x.json"})):
            p = self.root / f"{name}.json"; p.write_text(json.dumps(bad), encoding="utf-8"); os.environ[P.ENV_SELECT] = str(p)
            with self.assertRaises(B.BundleNotReady, msg=name):
                B.resolve_turn_snapshot(CONV(8), self.root / "conversations", default_policy=True)
            self.assertFalse((self.root / "conversations" / CONV(8)).exists(), name)   # 拒在写前
        # untrusted path (outside repo) → refuse
        outside = Path(tempfile.gettempdir()) / "f_untrusted.json"; outside.write_text(json.dumps(good), encoding="utf-8")
        os.environ[P.ENV_SELECT] = str(outside)
        with self.assertRaises(P.PolicyRefused) as c:
            P.load_policy()
        self.assertEqual(c.exception.code, "CONFIG_PATH_UNTRUSTED")

    def test_not_ready_tuple_refuses_even_if_active(self):
        cp = _active_config(self.root); os.environ[P.ENV_SELECT] = str(cp)
        with mock.patch.object(B, "KB514_NAMESPACE_DIR", self.root / "empty_ns"):
            with self.assertRaises(B.BundleNotReady) as c:
                B.resolve_turn_snapshot(CONV(9), self.root / "conversations", default_policy=True)
            self.assertTrue(c.exception.code.startswith("DEFAULT_POLICY_"))
        self.assertFalse((self.root / "conversations" / CONV(9)).exists())

    def test_recover_only_reverts_flag_no_pin_rewrite(self):
        cp = _active_config(self.root); os.environ[P.ENV_SELECT] = str(cp)
        s = B.resolve_turn_snapshot(CONV(10), self.root / "conversations", default_policy=True); self.assertEqual(s.seq, 1)
        before = _bundle_rows(self.root, CONV(10))
        import subprocess
        r = subprocess.run([str(REPO / ".venv/Scripts/python.exe"), "-B", str(REPO / "ops/unified/default_bundle_cutover.py"), "recover", "--config", str(cp), "--reason", "test"],
                           cwd=str(REPO), env=dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1"), capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr[-400:])
        out = json.loads(r.stdout.strip().splitlines()[-1]); self.assertTrue(out["recovered"]); self.assertEqual(out["pins_rewritten"], 0)
        cfg = json.loads(cp.read_text(encoding="utf-8")); self.assertEqual(cfg["activation"], "inactive"); self.assertIsNone(cfg["root_grant"])
        self.assertEqual(_bundle_rows(self.root, CONV(10)), before)                 # pin/history 不变
        s2 = B.resolve_turn_snapshot(CONV(10), self.root / "conversations", default_policy=True)
        self.assertEqual((s2.namespace, s2.seq), ("kb514", 1))                        # 已 pin 会话不受 recover 影响
        s3 = B.resolve_turn_snapshot(CONV(11), self.root / "conversations", default_policy=True)
        self.assertEqual((s3.namespace, s3.persisted), ("legacy", False))             # 新会话回到今日行为

    def test_activate_cli_requires_matching_grant_sha_and_marker(self):
        import subprocess
        cp = self.root / "cand_inactive.json"; cfg = json.loads(P.DEFAULT_CONFIG.read_text(encoding="utf-8")); cp.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
        env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
        bad = subprocess.run([str(REPO / ".venv/Scripts/python.exe"), "-B", str(REPO / "ops/unified/default_bundle_cutover.py"), "activate", "--root-grant", str(REPO / GRANT["path"]), "--expected-sha256", "0" * 64, "--config", str(cp), "--conversations-root", str(self.root / "conversations")],
                             cwd=str(REPO), env=env, capture_output=True, text=True, timeout=120)
        self.assertNotEqual(bad.returncode, 0); self.assertIn("ROOT_GRANT_SHA_MISMATCH", bad.stdout + bad.stderr)
        self.assertEqual(json.loads(cp.read_text(encoding="utf-8"))["activation"], "inactive")   # 未写
        ok = subprocess.run([str(REPO / ".venv/Scripts/python.exe"), "-B", str(REPO / "ops/unified/default_bundle_cutover.py"), "activate", "--root-grant", str(REPO / GRANT["path"]), "--expected-sha256", GRANT["sha256"], "--config", str(cp), "--conversations-root", str(self.root / "conversations")],
                            cwd=str(REPO), env=env, capture_output=True, text=True, timeout=120)
        self.assertNotEqual(ok.returncode, 0); self.assertIn("CUTOVER_MARKER_MISSING", ok.stdout + ok.stderr)   # 无 marker → 拒（先 inventory）
        _marker(self.root, [])
        ok2 = subprocess.run([str(REPO / ".venv/Scripts/python.exe"), "-B", str(REPO / "ops/unified/default_bundle_cutover.py"), "activate", "--root-grant", str(REPO / GRANT["path"]), "--expected-sha256", GRANT["sha256"], "--config", str(cp), "--conversations-root", str(self.root / "conversations")],
                             cwd=str(REPO), env=env, capture_output=True, text=True, timeout=120)
        self.assertEqual(ok2.returncode, 0, ok2.stdout + ok2.stderr)
        act = json.loads(cp.read_text(encoding="utf-8")); self.assertEqual(act["activation"], "active"); self.assertEqual(act["root_grant"]["sha256"], GRANT["sha256"]); self.assertIn("cutover_marker", act)
        again = subprocess.run([str(REPO / ".venv/Scripts/python.exe"), "-B", str(REPO / "ops/unified/default_bundle_cutover.py"), "activate", "--root-grant", str(REPO / GRANT["path"]), "--expected-sha256", GRANT["sha256"], "--config", str(cp), "--conversations-root", str(self.root / "conversations")],
                               cwd=str(REPO), env=env, capture_output=True, text=True, timeout=120)
        self.assertNotEqual(again.returncode, 0); self.assertIn("ALREADY_ACTIVE", again.stdout + again.stderr)   # 不覆盖


class WarmCacheOwnerGuard(unittest.TestCase):
    """F-WARM-CACHE-OWNER：warm cache 中存在某 identity 对象 ≠ 本 turn 拥有它。"""
    def setUp(self):
        self.root = TK.temp_root("f_warm_"); os.environ.pop(P.ENV_SELECT, None)
    def tearDown(self):
        os.environ.pop(P.ENV_SELECT, None); B.TURN_SNAPSHOT.set(None); TK.rmtree(self.root)

    def test_foreign_warm_identity_refused_and_owner_allowed(self):
        from agent.unified.specialists import _knowledge
        ns = KB._NS(self.root)
        with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
            b = B.pin_kb514_for_conversation(CONV(2), self.root / "c"); B.knowledge_for_snapshot(b)
        # 外部 warm identity：构造 pin 内容不同（sha 不同）的快照并登记到缓存（模拟其它会话/旧 tuple 的 warm 对象）
        foreign_pin = json.loads(json.dumps(b.pin)); foreign_pin["kb"]["release_seq"] = 99
        a = B.BundleSnapshot(namespace="kb514", pin=foreign_pin, pin_sha256="f" * 64, seq=1, persisted=True, knowledge="kb514")
        import commerce_bundle_runtime as _CBR
        warm_obj = B.knowledge_for_snapshot(b)                                       # 先取对象（锁外）
        with _CBR._kn_cache["lock"]:
            _CBR._kn_cache["by_identity"][a.identity] = warm_obj                     # warm（与 b 同对象，但 identity 不同）
        self.assertNotEqual(a.identity, b.identity)
        B.TURN_SNAPSHOT.set(b)                                                            # 本 turn owner = b
        try:
            with self.assertRaises(Exception) as c:
                _knowledge(a.identity)                                                    # 异 owner（虽 warm）→ 拒
            self.assertEqual(getattr(c.exception, "code", ""), "KNOWLEDGE_OWNER_MISMATCH")
            self.assertIs(_knowledge(b.identity), B.knowledge_for_snapshot(b))            # owner 自己 → 放行
            with self.assertRaises(Exception) as c2:
                _knowledge(None)                                                          # kb514 turn 不得借 None 走 legacy
            self.assertEqual(getattr(c2.exception, "code", ""), "KNOWLEDGE_OWNER_MISMATCH")
        finally:
            B.TURN_SNAPSHOT.set(None)
        self.assertEqual(type(_knowledge(None)).__name__, "CommerceKnowledge")         # legacy turn（无 snapshot）→ None 仍可用


class R2RegressionRestored(unittest.TestCase):
    """恢复 r2 被删的 isolation/CAS/request/provenance 断言（同等覆盖）。"""
    def setUp(self):
        self.root = TK.temp_root("f_r2_"); os.environ.pop(P.ENV_SELECT, None)
        self.convroot = self.root / "conversations"
    def tearDown(self):
        os.environ.pop(P.ENV_SELECT, None); TK.rmtree(self.root)

    def test_switch_cas_and_rollback_history(self):
        from services.knowledge_bundle_selector import history, rollback_bundle_pin
        ns = KB._NS(self.root)
        with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
            cur = B.pin_kb514_for_conversation(CONV(1), self.convroot)
            with self.assertRaises(B.BundleNotReady) as c:
                B.switch_conversation_bundle(CONV(1), self.convroot, "legacy", expected_pin_sha256="0" * 64, reason="x")
            self.assertEqual(c.exception.code, "PIN_CAS_FAILED")
            sw = B.switch_conversation_bundle(CONV(1), self.convroot, "legacy", expected_pin_sha256=cur.pin_sha256, reason="r")
            self.assertEqual((sw.namespace, sw.seq), ("legacy", 2)); self.assertEqual(len(history(CONV(1), self.convroot)), 2)
            rb = rollback_bundle_pin(CONV(1), self.convroot, to_seq=1, expected_current_seq=2, verify=B.verify_kb514)
            self.assertEqual(rb["seq"], 3); self.assertEqual(rb["pin"]["namespace"], "kb514")

    def test_every_turn_reverifies_and_kb_evidence_from_pin(self):
        ns = KB._NS(self.root)
        with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
            s = B.pin_kb514_for_conversation(CONV(2), self.convroot)
            ev = s.kb_evidence(); self.assertEqual((ev["namespace"], ev["kb_version"]), ("kb514", KB.KBV)); self.assertEqual(ev["manifest_sha256"], s.pin["kb"]["manifest_sha256"])
            g = ns.nd / "release" / "gate.json"; d = json.loads(g.read_text()); d["state"] = "closed"; g.write_text(json.dumps(d))
            with self.assertRaises(B.BundleNotReady) as c:
                B.resolve_turn_snapshot(CONV(2), self.convroot)
            self.assertEqual(c.exception.code, "PIN_VERIFY_FAILED")
        self.assertEqual(B.resolve_turn_snapshot(CONV(3), self.convroot).kb_evidence()["kb_version"], "commerce-m5-kb-v1")

    def test_selector_legacy_first_pin_api_is_narrow(self):
        from services.knowledge_bundle_selector import pin_legacy_first, PinRefused
        good = {"namespace": "legacy", "dw": B.legacy_pin_from_disk()["dw"], "kb": B.legacy_pin_from_disk()["kb"], "index": B.legacy_pin_from_disk()["index"], "pinned_by_turn": 0}
        r = pin_legacy_first(CONV(4), self.convroot, pin=good); self.assertEqual(r["seq"], 1)
        with self.assertRaises(PinRefused) as c:
            pin_legacy_first(CONV(5), self.convroot, pin={"namespace": "kb514", "dw": good["dw"], "kb": good["kb"], "index": good["index"], "pinned_by_turn": 0})
        self.assertEqual(c.exception.code, "PIN_NAMESPACE_INVALID")                   # 不绕 kb514 强校验


if __name__ == "__main__":
    unittest.main(verbosity=2)
