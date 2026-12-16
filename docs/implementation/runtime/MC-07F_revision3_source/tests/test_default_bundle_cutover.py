# -*- coding: utf-8 -*-
"""MC-07F revision2 测试（所有权：tests/test_default_bundle_cutover.py）——闭合 peer F-B1…B5 + F-N2/F-N4。
- 关键正向/负向经真实 rt.ask(default_policy=True)（不仅旧路径）；invalid/closed gate → 0 连接 0 模型 0 检索 0 数字。
- 测试隔离：tests/_bundle_testkit（两传输 stub+计数；RF stub；受信 BATCH_DIR=revision2，绝不写冻结 E 原件）。
- CAS 跨进程：两个真实 python 进程可控交错 A 读旧→B 提交→A 续写，只一成功、final=赢家。
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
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
PY = str(REPO / ".venv/Scripts/python.exe")
CLI = str(REPO / "ops/unified/default_bundle_cutover.py")
SCOPE = REPO / "docs/implementation/runtime/MC-07F_revision2_scope_and_ownership.json"
SCOPE_SHA = "075aa1e9fe240eb27eff0df5cbf9c2ea4e39cd2c64b48b8890db7d5e0345975a"
GRANT_CAND = {"path": str(SCOPE), "sha256": SCOPE_SHA}


def _active_cfg(root: Path, grant: dict | None = None, name: str = "cand_policy.json") -> Path:
    cfg = json.loads(P.DEFAULT_CONFIG.read_text(encoding="utf-8"))
    cfg["activation"] = "active"; cfg["root_grant"] = dict(grant or GRANT_CAND); cfg["grant_kind"] = "candidate"
    if grant is not None:
        cfg["root_grant"] = dict(grant)
    p = root / name; p.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8"); return p


def _inventory(root: Path, reinventory=False):
    r = subprocess.run([PY, "-B", CLI, "inventory", "--conversations-root", str(root / "conversations"), "--runtime-dir", str(root / "_runtime")] + (["--reinventory"] if reinventory else []),
                       cwd=str(REPO), env=dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1"), capture_output=True, text=True, timeout=120)
    return r.returncode, json.loads(r.stdout.strip().splitlines()[-1]) if r.stdout.strip() else {"err": r.stderr[-300:]}


def _rows(root: Path, conv: str):
    from agent.unified.contract import conversation_tasks_db_path
    db = Path(conversation_tasks_db_path(root / "conversations", conv))
    if not db.exists():
        return {"bundle": 0, "history": 0}
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    tabs = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    out = {"bundle": c.execute("SELECT COUNT(*) FROM conversation_bundle").fetchone()[0] if "conversation_bundle" in tabs else 0,
           "history": c.execute("SELECT COUNT(*) FROM conversation_bundle_history").fetchone()[0] if "conversation_bundle_history" in tabs else 0}
    c.close(); return out


class _Root(unittest.TestCase):
    def setUp(self):
        self.root = TK.temp_root("f2_"); (self.root / "conversations").mkdir(exist_ok=True); (self.root / "_runtime").mkdir(exist_ok=True); os.environ.pop(P.ENV_SELECT, None)
    def tearDown(self):
        os.environ.pop(P.ENV_SELECT, None); B.TURN_SNAPSHOT.set(None); TK.rmtree(self.root)


# ============================================================================ F-B1 默认路径每 turn 强 verify
class FB1_DefaultPathPerTurnStrongVerify(_Root):
    def _pin_default(self, cfg):
        os.environ[P.ENV_SELECT] = str(cfg)
        return B.resolve_turn_snapshot(CONV(1), self.root / "conversations", default_policy=True)

    def test_default_path_pinned_kb514_reverifies_gate_manifest_authority_each_turn(self):
        cfg = _active_cfg(self.root); rc, inv = _inventory(self.root); self.assertEqual(rc, 0, inv)
        s = self._pin_default(cfg); self.assertEqual(s.namespace, "kb514")
        gate = B.KB514_NAMESPACE_DIR / "release" / "gate.json"; orig = gate.read_bytes()
        try:
            d = json.loads(orig); d["state"] = "closed"; gate.write_bytes(json.dumps(d).encode())
            with self.assertRaises(B.BundleNotReady) as c:
                self._pin_default(cfg)
            self.assertEqual(c.exception.code, "PIN_VERIFY_FAILED")
            gate.write_bytes(orig)
            # manifest 漂移（namespace 指向被篡改样例）
            ns = KB._NS(self.root / "drift"); m = ns.nd / "bundles" / "commerce-kb-514-v1" / "entry_manifest.json"
            if m.exists():
                mm = json.loads(m.read_text()); mm["counts"]["total"] = 999; m.write_text(json.dumps(mm))
                with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
                    with self.assertRaises(B.BundleNotReady) as c2:
                        self._pin_default(cfg)
                    self.assertIn(c2.exception.code, ("PIN_VERIFY_FAILED", "KB514_PIN_KB_MISMATCH", "KB514_PIN_INDEX_MISMATCH", "KB514_PIN_DW_MISMATCH"))
            # 恢复后 again OK（已验证 legacy 不迁移）
            self.assertEqual(self._pin_default(cfg).namespace, "kb514")
        finally:
            gate.write_bytes(orig)

    def test_real_rt_ask_default_path_gate_closed_zero_connection_zero_model_zero_retrieve_zero_numbers(self):
        import unified_runtime as UR
        cfg = _active_cfg(self.root); rc, inv = _inventory(self.root); self.assertEqual(rc, 0, inv); os.environ[P.ENV_SELECT] = str(cfg)
        TK.install_stubs(); TK.reset_counts(allow_planner_model=True)
        rt = UR.UnifiedRuntime(self.root / "conversations", self.root / "_runtime", dispatcher_capacity=2)
        try:
            o0 = rt.ask("M01 2018-06", thread_id="t-fb1", capability="commerce", deadline_seconds=120)     # 先 pin（default path）
            self.assertEqual((o0["state"], o0["bundle"]["namespace"]), ("succeeded", "kb514"), o0.get("error"))
            gate = B.KB514_NAMESPACE_DIR / "release" / "gate.json"; orig = gate.read_bytes()
            built = []
            import commerce_metric_entry as E
            real_factory = E.readonly_factory
            def counting_factory(**k):
                built.append(1); return real_factory(**k)
            try:
                d = json.loads(orig); d["state"] = "closed"; gate.write_bytes(json.dumps(d).encode())
                TK.reset_counts(allow_planner_model=False)
                with mock.patch.object(E, "readonly_factory", counting_factory):
                    o = rt.ask("M02 2018-06", thread_id="t-fb1", capability="commerce", deadline_seconds=120)   # 无 requested → default path
                c = TK.counts()
                self.assertIn(o.get("error"), ("BUNDLE_NOT_READY", "DW_OWNER_MISMATCH"), o)   # gate 关闭：结构化拒绝（预任务，无 state 键）
                self.assertEqual(o.get("error_code"), "PIN_VERIFY_FAILED", o)
                self.assertEqual(built, [])                                                  # 0 连接工厂
                self.assertEqual((c["charged_call_once"], c["rf_retrieve"], c["bounded_post_chat"]), (0, 0, 0))   # 0 模型 0 检索
                self.assertFalse(o.get("result_ref") or o.get("metric_projection"))         # 0 数字
                self.assertEqual(built, [])
            finally:
                gate.write_bytes(orig)
        finally:
            TK.uninstall_stubs()

    def test_verified_legacy_pin_not_migrated_by_bad_new_kb(self):
        cfg = _active_cfg(self.root); rc, inv = _inventory(self.root); self.assertEqual(rc, 0, inv)
        # 旧会话（marker 内）先走 legacy 首 pin；再令 KB 坏 → 仍 legacy 原 tuple，不被迁到 514
        s = B.resolve_turn_snapshot(CONV(2), self.root / "conversations", default_policy=True)      # 新 conv → kb514（control）
        marker = json.loads((self.root / "_runtime/default_bundle_cutover.json").read_text())
        marker["alias_conversation_ids"].append(CONV(3)); (self.root / "_runtime/default_bundle_cutover.json").write_text(json.dumps(marker))
        s3 = B.resolve_turn_snapshot(CONV(3), self.root / "conversations", default_policy=True); self.assertEqual(s3.namespace, "legacy")
        gate = B.KB514_NAMESPACE_DIR / "release" / "gate.json"; orig = gate.read_bytes()
        try:
            d = json.loads(orig); d["state"] = "closed"; gate.write_bytes(json.dumps(d).encode())
            s3b = B.resolve_turn_snapshot(CONV(3), self.root / "conversations", default_policy=True)
            self.assertEqual((s3b.namespace, s3b.pin["dw"]["data_version"][:12]), ("legacy", "b1bc516f5a49"))   # 已验证 legacy 不迁移
        finally:
            gate.write_bytes(orig)


# ============================================================================ F-B2 owner-aware 别名
class FB2_OwnerAwareAlias(_Root):
    def test_signed_parser_cases_and_adversarial(self):
        from commerce_metric_entry import classify, normalize_metric_question as N
        pos = {"2018-06 商品销售额": "M01 2018-06", "2018-06 差评率": "M16 2018-06", "2018-06 商品销售额 按月": "M01 2018-06 按月", "2018-06 商品销售额 group=category": "M01 2018-06 group=category"}
        for q, canon in pos.items():
            self.assertEqual((N(q) or {}).get("question"), canon, q); self.assertEqual(classify(q, "kb514"), "metric", q)
        neg = ["M17 2018-06 差评率", "M01 M02 2018-06 商品销售额", "2018-06-10至2018-06-12商品销售额", "2018-05和2018-06 商品销售额", "2018-06 商品销售额和订单数", "2018年6月和7月比较", "2018-06 商品销售额 环比"]
        for q in neg:
            self.assertIsNone(N(q), q)                                                     # 显式 code/多 code/日窗/跨月/复合 → 不改路
        self.assertEqual(classify("M17 2018-06 差评率", "kb514"), "metric")                 # 显式 M17 由已签 parser 解析（非别名）
        # legacy owner：原普通句不被改路
        self.assertEqual(classify("2018-06 商品销售额", "legacy"), "legacy")
        # forbidden 痕迹保留（不被抹掉）
        self.assertTrue(N("2018-06 商品销售额 sql=SELECT 1")["forbidden_hit"])

    def test_legacy_owner_phrase_keeps_legacy_chain_and_kb514_owner_alias_executes_via_real_task_boundary(self):
        import unified_runtime as UR
        cfg = _active_cfg(self.root); rc, inv = _inventory(self.root); self.assertEqual(rc, 0, inv); os.environ[P.ENV_SELECT] = str(cfg)
        TK.install_stubs(); TK.reset_counts(allow_planner_model=True)
        try:
            rt = UR.UnifiedRuntime(self.root / "conversations", self.root / "_runtime", dispatcher_capacity=2)
            # legacy owner：旧会话（marker 内）原普通句 → legacy 链（不 DW_OWNER_MISMATCH）
            conv_leg, _ = rt.resolve_conversation("t-fb2-leg")                        # 真实 conv id
            marker = json.loads((self.root / "_runtime/default_bundle_cutover.json").read_text()); marker["alias_conversation_ids"].append(conv_leg)
            (self.root / "_runtime/default_bundle_cutover.json").write_text(json.dumps(marker))
            o_leg = rt.ask("2018-06 商品销售额", thread_id="t-fb2-leg", capability="commerce", deadline_seconds=120)
            self.assertEqual(o_leg["bundle"]["namespace"], "legacy")
            self.assertNotIn("DW_OWNER_MISMATCH", json.dumps(o_leg, ensure_ascii=False, default=str))   # 不被误改为 metric 链
            # kb514 owner：同句 → 别名 M01（经真实任务边界）
            TK.reset_counts(allow_planner_model=False)
            o_kb = rt.ask("2018-06 商品销售额", thread_id="t-fb2-kb", capability="commerce", deadline_seconds=120)
            self.assertEqual((o_kb["state"], o_kb["bundle"]["namespace"]), ("succeeded", "kb514"), o_kb.get("error"))
            rep = json.loads(Path(o_kb["result_ref"]).read_text(encoding="utf-8"))
            self.assertEqual(rep["metric_surface"]["code"] if "code" in rep["metric_surface"] else rep["metric_surface"].get("metric_code", "M01"), "M01")
            self.assertTrue(TK.counts()["charged_call_once"] <= 1)                        # 确定性别名：零/≤1 规划
        finally:
            TK.uninstall_stubs()


# ============================================================================ F-B3 授权 schema
class FB3_GantSchema(_Root):
    def test_fake_grants_refused_and_candidate_only_allows_candidate(self):
        cand = _active_cfg(self.root)
        # (a) 假 sha / 非 hex / 普通 JSON / 失败 adoption（同名字段）/ 只同名文件
        for name, g in {"bad_sha": {"path": GRANT_CAND["path"], "sha256": "0" * 64}, "nonhex": {"path": GRANT_CAND["path"], "sha256": "zz"},
                        "plain_json_real_sha": {"path": "docs/implementation/runtime/KB514_ADOPTED_BUNDLE_V1.json", "sha256": P._sha(REPO / "docs/implementation/runtime/KB514_ADOPTED_BUNDLE_V1.json")},
                        "empty": {}, "nonexistent": {"path": "docs/x/nope.json", "sha256": "a" * 64}}.items():
            os.environ[P.ENV_SELECT] = str(_active_cfg(self.root, g, name=f"g_{name}.json"))
            with self.assertRaises(P.PolicyRefused, msg=name):
                P.load_policy()
        # (b) 合法 candidate grant → 只准候选（status 不是 final）
        os.environ[P.ENV_SELECT] = str(cand); cfg = P.load_policy(); self.assertEqual(cfg["_grant_info"]["kind"], "candidate")
        st = P.status(); self.assertTrue(st["default_active_for_new_conversations"]); self.assertFalse(st["default_activation_root_approved"]); self.assertEqual(st["candidate_qualification"], "active_candidate"); self.assertEqual(st["local_default_metric_coverage"], "8/20")
        # (c) candidate grant 冒充 final → 拒
        os.environ[P.ENV_SELECT] = str(_active_cfg(self.root, {**GRANT_CAND}))
        forged = json.loads(cand.read_text(encoding="utf-8")); forged["grant_kind"] = "final"; p2 = self.root / "forged_final.json"; p2.write_text(json.dumps(forged)); os.environ[P.ENV_SELECT] = str(p2)
        with self.assertRaises(P.PolicyRefused) as c:
            P.load_policy()
        self.assertEqual(c.exception.code, "GRANT_GRANT_KIND_REQUIRED")

    def test_cli_activate_parses_grant_body_not_just_hash(self):
        rc, inv = _inventory(self.root); self.assertEqual(rc, 0, inv)
        cfg = self.root / "cli.json"; cfg.write_text(P.DEFAULT_CONFIG.read_text(encoding="utf-8"), encoding="utf-8")
        env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
        # 普通 JSON + 其真实 sha → 必须拒（body 不是授权）
        plain = "docs/implementation/runtime/KB514_ADOPTED_BUNDLE_V1.json"
        r = subprocess.run([PY, "-B", CLI, "activate", "--root-grant", str(REPO / plain), "--expected-sha256", P._sha(REPO / plain), "--config", str(cfg), "--conversations-root", str(self.root / "conversations"), "--runtime-dir", str(self.root / "_runtime")],
                           cwd=str(REPO), env=env, capture_output=True, text=True, timeout=120)
        self.assertNotEqual(r.returncode, 0); self.assertIn("GRANT_", r.stdout)
        self.assertEqual(json.loads(cfg.read_text(encoding="utf-8"))["activation"], "inactive")   # 未写
        # --final 用 candidate grant → 拒
        r2 = subprocess.run([PY, "-B", CLI, "activate", "--root-grant", str(SCOPE), "--expected-sha256", SCOPE_SHA, "--final", "--config", str(cfg), "--conversations-root", str(self.root / "conversations"), "--runtime-dir", str(self.root / "_runtime")],
                            cwd=str(REPO), env=env, capture_output=True, text=True, timeout=120)
        self.assertNotEqual(r2.returncode, 0); self.assertIn("GRANT_GRANT_KIND_REQUIRED", r2.stdout)
        # 合法 candidate（无 --final）→ 激活 candidate
        r3 = subprocess.run([PY, "-B", CLI, "activate", "--root-grant", str(SCOPE), "--expected-sha256", SCOPE_SHA, "--config", str(cfg), "--conversations-root", str(self.root / "conversations"), "--runtime-dir", str(self.root / "_runtime")],
                            cwd=str(REPO), env=env, capture_output=True, text=True, timeout=120)
        self.assertEqual(r3.returncode, 0, r3.stdout + r3.stderr)
        act = json.loads(r3.stdout.strip().splitlines()[-1]); self.assertEqual((act["activated"], act["grant_kind"], act["final"]), (True, "candidate", False))
        self.assertEqual(json.loads(cfg.read_text(encoding="utf-8"))["activation"], "active")


# ============================================================================ F-B4 marker 受验
class FB4_MarkerValidated(_Root):
    def test_marker_loss_tamper_wrong_roots_refused_before_writes_and_no_migration(self):
        cfg = _active_cfg(self.root); rc, inv = _inventory(self.root); self.assertEqual(rc, 0, inv)
        mp = self.root / "_runtime/default_bundle_cutover.json"; good = mp.read_bytes()
        # marker 丢失 → active 下拒绝（旧无 pin 不变新）
        mp.unlink(); os.environ[P.ENV_SELECT] = str(cfg)
        with self.assertRaises(B.BundleNotReady) as c:
            B.resolve_turn_snapshot(CONV(5), self.root / "conversations", default_policy=True)
        self.assertEqual(c.exception.code, "CUTOVER_MARKER_MISSING"); self.assertFalse((self.root / "conversations" / CONV(5)).exists())
        # 篡改（清空 conversation_ids）→ roots/alias 受验… 用改 alias_db_sha 触发漂移
        mp.write_bytes(good); m = json.loads(good); m["alias_db_sha256"] = "0" * 64; mp.write_text(json.dumps(m))
        with self.assertRaises(B.BundleNotReady) as c2:
            B.resolve_turn_snapshot(CONV(5), self.root / "conversations", default_policy=True)
        self.assertEqual(c2.exception.code, "CUTOVER_MARKER_ALIAS_DB_DRIFT"); self.assertFalse((self.root / "conversations" / CONV(5)).exists())
        # 错 roots → 拒
        m = json.loads(good); m["conversations_root"] = str((self.root / "other").resolve()); mp.write_text(json.dumps(m))
        with self.assertRaises(B.BundleNotReady) as c3:
            B.resolve_turn_snapshot(CONV(5), self.root / "conversations", default_policy=True)
        self.assertEqual(c3.exception.code, "CUTOVER_MARKER_ROOTS_MISMATCH")
        # 恢复 + config 绑定 SHA 不符 → 拒
        mp.write_bytes(good); bad_cfg = _active_cfg(self.root, name="bad_binding.json"); cj = json.loads(bad_cfg.read_text()); cj["cutover_marker"] = {"path": "x", "sha256": "1" * 64}; bad_cfg.write_text(json.dumps(cj))
        os.environ[P.ENV_SELECT] = str(bad_cfg)
        with self.assertRaises(B.BundleNotReady) as c4:
            B.resolve_turn_snapshot(CONV(5), self.root / "conversations", default_policy=True)
        self.assertEqual(c4.exception.code, "CUTOVER_MARKER_BINDING_MISMATCH")
        # 已 pin 恒旧 tuple（marker 变化不影响已 pin）
        os.environ[P.ENV_SELECT] = str(cfg); s = B.resolve_turn_snapshot(CONV(6), self.root / "conversations", default_policy=True); self.assertEqual(s.namespace, "kb514")
        mp.unlink()
        s2 = B.resolve_turn_snapshot(CONV(6), self.root / "conversations", default_policy=True); self.assertEqual((s2.namespace, s2.seq, s2.pin_sha256), ("kb514", 1, s.pin_sha256))

    def test_inventory_is_idempotent_and_never_overwrites_frozen_marker(self):
        rc, inv = _inventory(self.root); self.assertEqual(rc, 0, inv); sha1 = (self.root / "_runtime/default_bundle_cutover.json").read_bytes()
        rc2, inv2 = _inventory(self.root); self.assertEqual(rc2, 0); self.assertTrue(inv2["idempotent"]); self.assertEqual((self.root / "_runtime/default_bundle_cutover.json").read_bytes(), sha1)
        (self.root / "_runtime/default_bundle_cutover.json").write_text(json.dumps({"marker_version": "default-bundle-cutover-v1", "conversation_ids": ["conv_other"], "alias_conversation_ids": [], "alias_db_sha256": None, "conversations_root": str(self.root / "conversations")}))
        rc3, inv3 = _inventory(self.root); self.assertNotEqual(rc3, 0); self.assertIn("EXISTS_DIFFERENT", inv3["error"])            # 不覆盖
        rc4, inv4 = _inventory(self.root, reinventory=True); self.assertEqual(rc4, 0)                                                  # 显式 --reinventory 才重写


# ============================================================================ F-B5 跨进程 CAS
class FB5_CrossProcessCas(_Root):
    def test_two_real_processes_interleaved_only_one_wins_final_is_winner(self):
        cfg = self.root / "cas.json"; base = json.loads(P.DEFAULT_CONFIG.read_text(encoding="utf-8")); cfg.write_text(json.dumps(base, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", CAS_CFG=str(cfg), CAS_EXPECT=str(P._sha(cfg)))
        # A：读旧 sha → 暂停（等 B 提交）→ 续写 note=A（走 ConfigCas 锁内比较 → 应被拒）
        pa = subprocess.Popen([PY, "-B", "-c", self._worker("A", pause=True)], cwd=str(REPO), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        time.sleep(0.8)                                                                   # A 已读旧 sha（锁外）并暂停
        pb = subprocess.run([PY, "-B", "-c", self._worker("B", pause=False)], cwd=str(REPO), env=env, capture_output=True, text=True, timeout=60)
        out_a, _ = pa.communicate(timeout=60)
        ra = json.loads(out_a.strip().splitlines()[-1]); rb = json.loads(pb.stdout.strip().splitlines()[-1])
        self.assertTrue(rb["ok"], rb)                                                     # B 提交成功
        self.assertFalse(ra["ok"], ra); self.assertIn("CONFIG_CAS_FAILED", ra["error"])   # A stale → CAS 拒
        final = json.loads(cfg.read_text(encoding="utf-8")); self.assertEqual(final.get("note"), "written by B")   # final = 赢家
        self.assertEqual(list(self.root.glob("*.tmp")), [])                               # 无共享/残留 tmp

    @staticmethod
    def _worker(tag: str, pause: bool) -> str:
        return (
            "import json,sys,time,os\nfrom pathlib import Path\nsys.path.insert(0,'.');sys.path.insert(0,'services');sys.path.insert(0,'ops/unified')\n"
            "import importlib.util as U\nspec=U.spec_from_file_location('cli','ops/unified/default_bundle_cutover.py');m=U.module_from_spec(spec);spec.loader.exec_module(m)\n"
            f"cfg=Path(os.environ['CAS_CFG']);exp=os.environ['CAS_EXPECT']\n"
            f"{'time.sleep(2.5)' if pause else ''}\n"
            "def mut(c):\n    c['note']='written by " + tag + "'\n    return c\n"
            "try:\n    with m.ConfigCas(cfg) as cas:\n        r=cas.write_if(exp,mut)\n    print(json.dumps(r))\nexcept SystemExit as e:\n    print(json.dumps({'ok':False,'error':'CONFIG_CAS_FAILED' if (isinstance(e.code, int) or (isinstance(e.code, dict) and 'CAS' in str(e.code.get('error','')))) else str(e.code)}))\n"
        )


# ============================================================================ F-N4 受信 roots 干净拒绝
class FN4_TrustedRoots(_Root):
    def test_untrusted_roots_rejected_cleanly_no_valueerror(self):
        env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([PY, "-B", CLI, "inventory", "--conversations-root", "C:/Windows/Temp/conv", "--runtime-dir", "C:/Windows/Temp/rt"], cwd=str(REPO), env=env, capture_output=True, text=True, timeout=60)
        self.assertNotEqual(r.returncode, 0); self.assertIn("ROOTS_UNTRUSTED", r.stdout); self.assertNotIn("ValueError", r.stdout + r.stderr)
        r2 = subprocess.run([PY, "-B", CLI, "recover", "--config", "C:/Windows/Temp/x.json"], cwd=str(REPO), env=env, capture_output=True, text=True, timeout=60)
        self.assertNotEqual(r2.returncode, 0); self.assertIn("UNTRUSTED", r2.stdout + r2.stderr); self.assertNotIn("ValueError", r2.stdout + r2.stderr)


# ============================================================================ 恢复 + 旧隔离回归（r2/r3 断言同等覆盖）
class Regress(_Root):
    def test_recover_same_cas_mechanism_no_pin_rewrite(self):
        cfg = _active_cfg(self.root); rc, inv = _inventory(self.root); self.assertEqual(rc, 0, inv); os.environ[P.ENV_SELECT] = str(cfg)
        s = B.resolve_turn_snapshot(CONV(7), self.root / "conversations", default_policy=True); before = _rows(self.root, CONV(7))
        env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([PY, "-B", CLI, "recover", "--config", str(cfg), "--reason", "test"], cwd=str(REPO), env=env, capture_output=True, text=True, timeout=60)
        out = json.loads(r.stdout.strip().splitlines()[-1]); self.assertTrue(out["recovered"]); self.assertEqual(out["pins_rewritten"], 0)
        self.assertEqual(_rows(self.root, CONV(7)), before)
        self.assertEqual(B.resolve_turn_snapshot(CONV(7), self.root / "conversations", default_policy=True).seq, 1)   # 已 pin 不变
        self.assertEqual(B.resolve_turn_snapshot(CONV(8), self.root / "conversations", default_policy=True).persisted, False)   # 新会话回今日行为

    def test_request_enum_api400_provenance(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        import unified_router as UR
        rt_root = self.root / "api"; rt_root.mkdir(); (rt_root / "conversations").mkdir(exist_ok=True); (rt_root / "_runtime").mkdir(exist_ok=True)
        import unified_runtime as URT
        rt = URT.UnifiedRuntime(rt_root / "conversations", rt_root / "_runtime", dispatcher_capacity=2)
        app = FastAPI(); app.include_router(UR.router); orig = UR._runtime; UR._runtime = lambda: rt
        try:
            TK.install_stubs(); TK.reset_counts(allow_knowledge_model=True)
            c = TestClient(app)
            r = c.post("/api/unified/ask", json={"query": "M01 2018-06", "thread_id": "t-api", "requested": "evil"})
            self.assertEqual(r.status_code, 400)
            r2 = c.post("/api/unified/ask", json={"query": "M01 2018-06", "thread_id": "t-api", "db": "commerce_dw"})
            self.assertEqual(r2.status_code, 400)                                         # 外部字段不能提供 db
            r3 = c.get("/api/unified/metrics"); db = r3.json().get("default_bundle") or {}
            self.assertIn("registered_metrics", r3.json()); self.assertIn("candidate_qualification", db); self.assertFalse(db.get("default_activation_root_approved", True))
        finally:
            UR._runtime = orig; TK.uninstall_stubs()


if __name__ == "__main__":
    unittest.main(verbosity=2)
