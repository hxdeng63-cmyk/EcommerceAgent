"""MC-07F revision3 测试（所有权：tests/test_default_bundle_cutover.py）——闭合 review2 F-B4r + root 升级 F-N2 / F-N1。
- 真实 rt.ask(default_policy=True) / API：**非空旧 alias 开局** → 连续新线程 default pin 514 → 同线程下一 turn → 旧 thread 原 legacy/历史不变；旧 mapping 改动反向。
- 子进程纪律：严格 parent/child 入口——child 分支在任何可能改 sys.argv 的 import 之前判别并 sys.exit；subprocess 子数 ≤2、每个 timeout ≤30s；
  不复用旧递归坏原型；不做全 scratch 递归 cleanup。
- 输出：TK.BATCH_DIR（revision3 默认；绝不写冻结 E/F 原件）。transport 2 seams + RF stub 计数；未预期出站 fail。
"""

import json
import os
import sqlite3
import subprocess
import sys
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services"), str(REPO / "api")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import commerce_bundle_runtime as B  # noqa: E402
import commerce_default_bundle_policy as P  # noqa: E402

import tests._bundle_testkit as TK  # noqa: E402

CONV = lambda i: "conv_" + f"{i:032x}"  # noqa: E731
PY = str(REPO / ".venv/Scripts/python.exe")
CLI = str(REPO / "ops/unified/default_bundle_cutover.py")
SCOPE = REPO / "docs/implementation/runtime/MC-07F_revision3_scope_and_ownership.json"
SCOPE_SHA = "1b79a95820adc57eca9688e441b80237c2b8428ed827d7aeeee93409312bcc7b"
GRANT_CAND = {"path": str(SCOPE), "sha256": SCOPE_SHA}
ENV = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")

# ---------------------------------------------------------------- child 入口（CAS 交错 worker）；必须在任何 import 之前判别
if __name__ == "__main__" and len(sys.argv) >= 4 and sys.argv[1] == "R3CAS":
    _tag, _cfg, _exp = sys.argv[2], sys.argv[3], sys.argv[4]
    sys.path.insert(0, str(REPO))
    sys.path.insert(0, str(REPO / "services"))
    import importlib.util as _U

    _spec = _U.spec_from_file_location("cli", CLI)
    _m = _U.module_from_spec(_spec)
    _spec.loader.exec_module(_m)
    if _tag == "A":
        time.sleep(3)  # A：先由父进程校验旧 sha 已读，暂停让 B 提交
    try:
        with _m.ConfigCas(Path(_cfg)) as _cas:
            _r = _cas.write_if(_exp, lambda c: {**c, "note": f"written by {_tag}"})
        print(json.dumps(_r))
    except SystemExit as _e:
        print(
            json.dumps(
                {"ok": False, "tag": _tag, "error": "CONFIG_CAS_FAILED" if "CAS" in str(_e.code) else str(_e.code)[:80]}
            )
        )
    sys.exit(0)


def _cli(*args):
    r = subprocess.run([PY, "-B", CLI, *args], cwd=str(REPO), env=ENV, capture_output=True, text=True, timeout=30)
    try:
        return r.returncode, json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        return r.returncode, {"stdout": r.stdout[-300:], "stderr": r.stderr[-300:]}


def _seed_old_alias(root: Path, thread: str, conv: str):
    c = sqlite3.connect(root / "_runtime/unified_thread_alias.sqlite")
    c.execute(
        "CREATE TABLE IF NOT EXISTS thread_alias(thread_id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL, created_at_utc TEXT)"
    )
    c.execute("INSERT OR REPLACE INTO thread_alias VALUES(?,?,?)", (thread, conv, "2026-01-01T00:00:00+00:00"))
    c.commit()
    c.close()


def _alias_rows(root: Path):
    c = sqlite3.connect(f"file:{root / '_runtime/unified_thread_alias.sqlite'}?mode=ro", uri=True)
    rows = dict(c.execute("SELECT thread_id, conversation_id FROM thread_alias"))
    c.close()
    return rows


def _active_cfg(root: Path, name="cand_policy.json"):
    """候选 config 初始 **inactive**（由 CLI activate 校验 grant/marker 后 CAS 置 active）。返回 path。"""
    cfg = json.loads(P.DEFAULT_CONFIG.read_text(encoding="utf-8"))
    p = root / name
    p.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def _rows(root: Path, conv: str):
    from agent.unified.contract import conversation_tasks_db_path

    db = Path(conversation_tasks_db_path(root / "conversations", conv))
    if not db.exists():
        return {"bundle": 0, "history": 0}
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    tabs = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    out = {
        "bundle": c.execute("SELECT COUNT(*) FROM conversation_bundle").fetchone()[0]
        if "conversation_bundle" in tabs
        else 0,
        "history": c.execute("SELECT COUNT(*) FROM conversation_bundle_history").fetchone()[0]
        if "conversation_bundle_history" in tabs
        else 0,
    }
    c.close()
    return out


def _bind_lineage(root: Path, cfg_path: Path):
    """activate 走 CLI（写 config 绑定 v2）；此处仅返回 lineage path。"""
    return B.lineage_marker_path(root / "conversations")


class _Root(unittest.TestCase):
    def setUp(self):
        self.root = TK.temp_root("f3t_")
        (self.root / "conversations").mkdir(exist_ok=True)
        (self.root / "_runtime").mkdir(exist_ok=True)
        os.environ.pop(P.ENV_SELECT, None)

    def tearDown(self):
        os.environ.pop(P.ENV_SELECT, None)
        B.TURN_SNAPSHOT.set(None)
        TK.rmtree(self.root)

    def _setup_active(self):
        old_conv = CONV(1)
        (self.root / "conversations" / old_conv).mkdir()
        _seed_old_alias(self.root, "old-thread", old_conv)
        rc, inv = _cli(
            "inventory",
            "--conversations-root",
            str(self.root / "conversations"),
            "--runtime-dir",
            str(self.root / "_runtime"),
        )
        self.assertEqual(rc, 0, inv)
        self.assertEqual(inv.get("old_alias_lineage_n", 1), 1)
        cfg = _active_cfg(self.root)
        rc, act = _cli(
            "activate",
            "--root-grant",
            str(SCOPE),
            "--expected-sha256",
            SCOPE_SHA,
            "--config",
            str(cfg),
            "--conversations-root",
            str(self.root / "conversations"),
            "--runtime-dir",
            str(self.root / "_runtime"),
        )
        self.assertEqual(rc, 0, act)
        os.environ[P.ENV_SELECT] = str(cfg)
        return old_conv, cfg


class FB4r_LineageMarker(unittest.TestCase):
    """F-B4r：非空旧 alias 开局 → 连续新线程 default pin 514 → 同线程下一 turn → 旧 thread 原 legacy/历史不变（真实 API）；旧 mapping 改动反向。"""

    def setUp(self):
        self.root = TK.temp_root("f3r_")
        (self.root / "conversations").mkdir()
        (self.root / "_runtime").mkdir()
        os.environ.pop(P.ENV_SELECT, None)

    def tearDown(self):
        os.environ.pop(P.ENV_SELECT, None)
        TK.rmtree(self.root)

    def test_nonempty_old_alias_new_threads_default_514_old_thread_legacy_and_tamper_refused(self):
        import unified_router as URt
        import unified_runtime as UR
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        old_conv = CONV(1)
        (self.root / "conversations" / old_conv).mkdir()
        _seed_old_alias(self.root, "old-thread", old_conv)
        rc, inv = _cli(
            "inventory",
            "--conversations-root",
            str(self.root / "conversations"),
            "--runtime-dir",
            str(self.root / "_runtime"),
        )
        self.assertEqual(rc, 0, inv)
        self.assertEqual(inv.get("old_alias_lineage_n"), 1)
        self.assertTrue(B.lineage_marker_path(self.root / "conversations").is_file())
        cfg = _active_cfg(self.root)
        rc, act = _cli(
            "activate",
            "--root-grant",
            str(SCOPE),
            "--expected-sha256",
            SCOPE_SHA,
            "--config",
            str(cfg),
            "--conversations-root",
            str(self.root / "conversations"),
            "--runtime-dir",
            str(self.root / "_runtime"),
        )
        self.assertEqual(rc, 0, act)
        os.environ[P.ENV_SELECT] = str(cfg)
        TK.install_stubs()
        TK.reset_counts(allow_planner_model=True)
        try:
            rt = UR.UnifiedRuntime(self.root / "conversations", self.root / "_runtime", dispatcher_capacity=2)
            app = FastAPI()
            app.include_router(URt.router)
            orig = URt._runtime
            URt._runtime = lambda: rt
            try:
                c = TestClient(app)
                # 旧 thread（marker 内）：原 legacy、历史不变
                r_old = c.post(
                    "/api/unified/ask", json={"query": "M01 2018-06", "thread_id": "old-thread", "timeout_s": 120}
                ).json()
                self.assertEqual((r_old.get("bundle") or {}).get("namespace"), "legacy", r_old)
                # 连续新线程：default pin 514（无 requested）
                convs = set()
                for i in range(3):
                    tid = f"new-thread-{i}"
                    o = c.post(
                        "/api/unified/ask", json={"query": "M01 2018-06", "thread_id": tid, "timeout_s": 150}
                    ).json()
                    self.assertEqual(
                        (o.get("state"), (o.get("bundle") or {}).get("namespace")),
                        ("succeeded", "kb514"),
                        o.get("error") or o,
                    )
                    self.assertNotIn("CUTOVER_", json.dumps(o, ensure_ascii=False, default=str))
                    convs.add(o["conversation_id"])
                self.assertEqual(len(convs), 3)  # 新增 3 条 alias（合法写入）全部放行
                # 同线程下一 turn：仍 kb514，seq 不变（既有记录）
                o2 = c.post(
                    "/api/unified/ask", json={"query": "M02 2018-06", "thread_id": "new-thread-0", "timeout_s": 150}
                ).json()
                self.assertEqual(
                    (o2.get("state"), (o2.get("bundle") or {}).get("namespace"), o2["bundle"]["seq"]),
                    ("succeeded", "kb514", 1),
                )
                # 旧 thread 下一 turn：仍 legacy 原 tuple
                r_old2 = c.post(
                    "/api/unified/ask", json={"query": "M01 2018-06", "thread_id": "old-thread", "timeout_s": 120}
                ).json()
                self.assertEqual(
                    (r_old2.get("bundle") or {}).get("pin_sha256"), (r_old.get("bundle") or {}).get("pin_sha256")
                )
                self.assertEqual((r_old2.get("bundle") or {}).get("namespace"), "legacy")
                # 旧历史：bundle/history 行不变（旧 conv 1 行 seq1）
                self.assertEqual(_rows(self.root, old_conv), {"bundle": 1, "history": 1})
            finally:
                URt._runtime = orig
        finally:
            TK.uninstall_stubs()
        # 反向：故意改旧 mapping → 全部 default 请求 before 写入拒
        _seed_old_alias(self.root, "old-thread", CONV(9))  # 改旧 thread 映射
        try:
            B.resolve_turn_snapshot(CONV(5), self.root / "conversations", default_policy=True)
            self.fail("tamper accepted")
        except B.BundleNotReady as e:
            self.assertEqual(e.code, "CUTOVER_LINEAGE_ALIAS_MAPPING_CHANGED")
        self.assertFalse((self.root / "conversations" / CONV(5)).exists())  # 拒在写入前
        # 恢复旧 mapping → 继续
        _seed_old_alias(self.root, "old-thread", old_conv)
        self.assertEqual(
            B.resolve_turn_snapshot(CONV(5), self.root / "conversations", default_policy=True).namespace, "kb514"
        )

    def test_lineage_marker_missing_tamper_roots_binding_refused_and_v1_preserved(self):
        old_conv = CONV(2)
        (self.root / "conversations" / old_conv).mkdir()
        _seed_old_alias(self.root, "o2", old_conv)
        rc, inv = _cli(
            "inventory",
            "--conversations-root",
            str(self.root / "conversations"),
            "--runtime-dir",
            str(self.root / "_runtime"),
        )
        self.assertEqual(rc, 0)
        v1 = self.root / "_runtime/default_bundle_cutover.json"
        self.assertTrue(v1.is_file())
        v1_bytes = v1.read_bytes()
        cfg = _active_cfg(self.root)
        rc, act = _cli(
            "activate",
            "--root-grant",
            str(SCOPE),
            "--expected-sha256",
            SCOPE_SHA,
            "--config",
            str(cfg),
            "--conversations-root",
            str(self.root / "conversations"),
            "--runtime-dir",
            str(self.root / "_runtime"),
        )
        self.assertEqual(rc, 0, act)
        os.environ[P.ENV_SELECT] = str(cfg)
        lp = B.lineage_marker_path(self.root / "conversations")
        lp.unlink()
        with self.assertRaises(B.BundleNotReady) as c:
            B.resolve_turn_snapshot(CONV(3), self.root / "conversations", default_policy=True)
        self.assertEqual(c.exception.code, "CUTOVER_LINEAGE_MARKER_MISSING")
        self.assertFalse((self.root / "conversations" / CONV(3)).exists())
        m = json.loads(json.dumps(inv))
        lm = json.loads(lp.read_text()) if lp.exists() else None
        # 重建（inventory 幂等/重建）→ 篡改 roots → 拒
        rc, inv2 = _cli(
            "inventory",
            "--conversations-root",
            str(self.root / "conversations"),
            "--runtime-dir",
            str(self.root / "_runtime"),
        )
        self.assertEqual(rc, 0, inv2)
        lm = json.loads(lp.read_text())
        lm["conversations_root"] = str(self.root / "other")
        lp.write_text(json.dumps(lm))
        with self.assertRaises(B.BundleNotReady) as c2:
            B.resolve_turn_snapshot(CONV(3), self.root / "conversations", default_policy=True)
        self.assertEqual(c2.exception.code, "CUTOVER_LINEAGE_MARKER_ROOTS_MISMATCH")
        # 绑定漂移：config 绑定 sha 与 v2 字节不符 → 拒
        rc, inv3 = _cli(
            "inventory",
            "--conversations-root",
            str(self.root / "conversations"),
            "--runtime-dir",
            str(self.root / "_runtime"),
        )
        self.assertEqual(rc, 0, inv3)
        cj = json.loads(cfg.read_text())
        cj["cutover_marker"]["sha256"] = "0" * 64
        cfg.write_text(json.dumps(cj))
        with self.assertRaises(B.BundleNotReady) as c3:
            B.resolve_turn_snapshot(CONV(3), self.root / "conversations", default_policy=True)
        self.assertEqual(c3.exception.code, "CUTOVER_LINEAGE_MARKER_BINDING_MISMATCH")
        self.assertEqual(v1.read_bytes(), v1_bytes)  # v1 历史不改写


class FN2_LegacyNativeHitWords(unittest.TestCase):
    def test_legacy_owner_signed_parser_native_hits_keep_legacy_chain_via_real_task(self):
        import unified_runtime as UR

        root = TK.temp_root("f3n2_")
        (root / "conversations").mkdir()
        (root / "_runtime").mkdir()
        try:
            old_conv = CONV(4)
            (root / "conversations" / old_conv).mkdir()
            _seed_old_alias(root, "leg-thread", old_conv)
            rc, inv = _cli(
                "inventory",
                "--conversations-root",
                str(root / "conversations"),
                "--runtime-dir",
                str(root / "_runtime"),
            )
            self.assertEqual(rc, 0, inv)
            cfg = _active_cfg(root)
            rc, act = _cli(
                "activate",
                "--root-grant",
                str(SCOPE),
                "--expected-sha256",
                SCOPE_SHA,
                "--config",
                str(cfg),
                "--conversations-root",
                str(root / "conversations"),
                "--runtime-dir",
                str(root / "_runtime"),
            )
            self.assertEqual(rc, 0, act)
            os.environ[P.ENV_SELECT] = str(cfg)
            TK.install_stubs()
            TK.reset_counts(allow_planner_model=True)
            try:
                rt = UR.UnifiedRuntime(root / "conversations", root / "_runtime", dispatcher_capacity=2)
                for q in (
                    "2018-06 商品销售额",
                    "客单价 2018-06",
                    "aov_month 2018-06",
                    "2018-06 订单数",
                    "差评率 2018-06",
                    "物流超时率 2018-06",
                    "取消率 2018-06",
                ):
                    o = rt.ask(q, thread_id="leg-thread", capability="commerce", deadline_seconds=120)
                    body = json.dumps(o, ensure_ascii=False, default=str)
                    self.assertEqual(o["bundle"]["namespace"], "legacy", q)
                    self.assertNotIn("DW_OWNER_MISMATCH", body, q)  # 不被 native 命中改路到 metric 链
                    self.assertNotIn("alias_applied", body)  # legacy owner 无别名
                # 显式 Mxx 在旧 pin 下仍按已审 B2 拒绝（task failed；MISMATCH 码在 task_status 面，ask 体按既有 failed-task 契约 NF2 掩码——N-r2-4）
                o_m = rt.ask("M01 2018-06", thread_id="leg-thread", capability="commerce", deadline_seconds=120)
                self.assertEqual((o_m["state"], o_m["bundle"]["namespace"]), ("failed", "legacy"))
                self.assertIsNone(o_m.get("result_ref"))
                st = rt.task_status(o_m["task_id"]) if hasattr(rt, "task_status") else {}
                self.assertIn(
                    "DW_OWNER_MISMATCH", json.dumps(st, ensure_ascii=False, default=str)
                )  # 拒绝码在任务状态面可核
            finally:
                TK.uninstall_stubs()
        finally:
            os.environ.pop(P.ENV_SELECT, None)
            TK.rmtree(root)

    def test_kb514_owner_semantics_unchanged(self):
        from commerce_metric_entry import classify
        from commerce_metric_entry import normalize_metric_question as N

        self.assertEqual(classify("2018-06 商品销售额", "kb514"), "metric")
        self.assertEqual((N("2018-06 商品销售额") or {}).get("code"), "M01")
        self.assertEqual(classify("M17 2018-06 差评率", "kb514"), "metric")
        self.assertIsNone(N("M17 2018-06 差评率"))  # M17 保真
        self.assertIsNone(N("2018-06-10至2018-06-12商品销售额"))
        self.assertIsNone(N("2018-05和2018-06 商品销售额"))  # 日窗/跨月不改路
        self.assertTrue(N("2018-06 商品销售额 sql=SELECT 1")["forbidden_hit"])


class FN1_FinalRegistry(unittest.TestCase):
    def _final_body(self, root: Path, verdict="pass", bindings_complete=True, review_ok=True) -> Path:
        a = P.adopted_tuple()
        fb = {s: P._sha(REPO / s) for s in P.REQUIRED_FINAL_SOURCE_BINDINGS}
        if not bindings_complete:
            fb.pop("services/unified_fact_guard.py")
        review = root / "fake_review.json"
        review.write_text(json.dumps({"verdict": "pass"}), encoding="utf-8")
        body = {
            "stage": "MC-07F",
            "authority": "root",
            "grant_kind": "final_default_adoption",
            "producer_session": P.PRODUCER_SESSION,
            "producer_expected_actual_turn": 99,
            "immutable_source_witnesses": {
                "docs/implementation/runtime/KB514_ADOPTED_BUNDLE_V1.json": P._sha(
                    REPO / "docs/implementation/runtime/KB514_ADOPTED_BUNDLE_V1.json"
                )
            },
            "allow_final_root_activation": True,
            "default_activation": True,
            "verdict": verdict,
            "final_tuple": a,
            "final_source_bindings": fb,
            "independent_review": {
                "path": str(review.relative_to(REPO)).replace("\\", "/") if REPO in review.parents else str(review),
                "sha256": P._sha(review) if review_ok else "0" * 64,
            },
            "scope": {"path": str(SCOPE.relative_to(REPO)).replace("\\", "/"), "sha256": SCOPE_SHA},
        }
        fp = root / "fake_final.json"
        fp.write_text(json.dumps(body, ensure_ascii=False, indent=1), encoding="utf-8")
        return fp

    def test_fake_final_refused_flags_verdict_sources_review_registry(self):
        root = TK.temp_root("f3n1_")
        try:
            # verdict refused + flags true（root 观察：曾被接受）→ 必须拒
            fp = self._final_body(root, verdict="refused")
            with self.assertRaises(P.PolicyRefused) as c:
                P.validate_grant(
                    fp, P._sha(fp), require_kind="final_default_adoption", registry_path=root / "no_registry.json"
                )
            self.assertEqual(c.exception.code, "GRANT_FINAL_VERDICT_INVALID")
            # verdict pass 但未登记（registry 不存在）→ 拒
            fp2 = self._final_body(root)
            with self.assertRaises(P.PolicyRefused) as c2:
                P.validate_grant(
                    fp2, P._sha(fp2), require_kind="final_default_adoption", registry_path=root / "no_registry.json"
                )
            self.assertEqual(c2.exception.code, "GRANT_FINAL_NOT_REGISTERED")
            # 源绑定不完整（缺 1 个 production 源）→ 拒
            fp3 = self._final_body(root, bindings_complete=False)
            with self.assertRaises(P.PolicyRefused) as c3:
                P.validate_grant(
                    fp3, P._sha(fp3), require_kind="final_default_adoption", registry_path=root / "reg.json"
                )
            self.assertEqual(c3.exception.code, "GRANT_FINAL_BINDINGS_INCOMPLETE")
            # review sha 不实 → 拒
            fp4 = self._final_body(root, review_ok=False)
            with self.assertRaises(P.PolicyRefused) as c4:
                P.validate_grant(
                    fp4, P._sha(fp4), require_kind="final_default_adoption", registry_path=root / "reg.json"
                )
            self.assertEqual(c4.exception.code, "GRANT_FINAL_REVIEW_UNVERIFIED")
            # 登记存在但登记 sources/tuple 与 grant 不一致 → 拒
            fp5 = self._final_body(root)
            b5 = json.loads(fp5.read_text())
            reg = {
                "approvals": [
                    {
                        "verdict": "pass",
                        "grant": {"path": str(fp5.relative_to(REPO)).replace("\\", "/"), "sha256": P._sha(fp5)},
                        "bindings": {
                            "scope": b5["scope"],
                            "review": b5["independent_review"],
                            "tuple": {**b5["final_tuple"], "kb": {"x": 1}},
                            "sources": b5["final_source_bindings"],
                        },
                    }
                ]
            }
            (root / "reg_bad.json").write_text(json.dumps(reg), encoding="utf-8")
            with self.assertRaises(P.PolicyRefused) as c5:
                P.validate_grant(
                    fp5, P._sha(fp5), require_kind="final_default_adoption", registry_path=root / "reg_bad.json"
                )
            self.assertEqual(c5.exception.code, "GRANT_FINAL_REGISTRY_BINDING_MISMATCH")
            # 登记一致（fixture only）→ 通过；status 推导 final（仅 fixture 注入；生产 registry 固定路径当前不存在 → 拒）
            reg_ok = {
                "approvals": [
                    {
                        "verdict": "pass",
                        "grant": {"path": str(fp5.relative_to(REPO)).replace("\\", "/"), "sha256": P._sha(fp5)},
                        "bindings": {
                            "scope": b5["scope"],
                            "review": b5["independent_review"],
                            "tuple": b5["final_tuple"],
                            "sources": b5["final_source_bindings"],
                        },
                    }
                ]
            }
            (root / "reg_ok.json").write_text(json.dumps(reg_ok), encoding="utf-8")
            info = P.validate_grant(
                fp5, P._sha(fp5), require_kind="final_default_adoption", registry_path=root / "reg_ok.json"
            )
            self.assertEqual(info["kind"], "final")
            # 生产固定 registry 不存在 → 同一 grant 拒
            self.assertFalse(P.ROOT_APPROVAL_REGISTRY.exists())
            with self.assertRaises(P.PolicyRefused) as c6:
                P.validate_grant(fp5, P._sha(fp5), require_kind="final_default_adoption")
            self.assertEqual(c6.exception.code, "GRANT_FINAL_NOT_REGISTERED")
        finally:
            TK.rmtree(root)

    def test_real_candidate_scope_still_valid_and_status_consistent(self):
        info = P.validate_grant(SCOPE, SCOPE_SHA)
        self.assertEqual(info["kind"], "candidate")
        st = P.status()
        self.assertFalse(st["default_activation_root_approved"])
        self.assertEqual(st["local_default_metric_coverage"], "8/20")
        self.assertEqual(st["candidate_qualification"], "not_started")


class CAS_StaleButAliveLock(unittest.TestCase):
    def test_old_mtime_alive_holder_lock_not_stolen_and_dead_holder_recovered(self):
        root = TK.temp_root("f3cas_")
        cfg = root / "cas.json"
        cfg.write_text(P.DEFAULT_CONFIG.read_text(encoding="utf-8"), encoding="utf-8")
        exp = P._sha(cfg)
        lock = cfg.with_suffix(cfg.suffix + ".lock")  # 与 ConfigCas 同路径（.json.lock）
        # 活持有者 + 旧 mtime（构造 mtime，不等 60s）：锁不得被偷
        lock.write_text(json.dumps({"pid": os.getpid(), "ts": time.time()}), encoding="utf-8")
        old = time.time() - 3600
        os.utime(lock, (old, old))
        import importlib.util as U

        spec = U.spec_from_file_location("cli", CLI)
        m = U.module_from_spec(spec)
        spec.loader.exec_module(m)
        self.assertFalse(m.ConfigCas(cfg)._stale())  # 持有者（本进程）存活 → 非陈旧
        # 死持有者 + 旧 mtime → 陈旧可回收
        lock.write_text(json.dumps({"pid": 99999999, "ts": time.time()}), encoding="utf-8")
        os.utime(lock, (old, old))
        self.assertTrue(m.ConfigCas(cfg)._stale())
        with m.ConfigCas(cfg) as cas:  # 回收死锁后正常 CAS
            r = cas.write_if(exp, lambda c: {**c, "note": "recovered"})
        self.assertTrue(r["ok"])
        self.assertEqual(json.loads(cfg.read_text(encoding="utf-8"))["note"], "recovered")
        self.assertFalse(lock.exists())
        TK.rmtree(root)

    def test_two_children_interleaved_only_one_wins_strict_entry(self):
        root = TK.temp_root("f3cas2_")
        cfg = root / "cas.json"
        cfg.write_text(P.DEFAULT_CONFIG.read_text(encoding="utf-8"), encoding="utf-8")
        exp = P._sha(cfg)
        env = dict(ENV, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
        pa = subprocess.Popen(
            [PY, "-B", __file__, "R3CAS", "A", str(cfg), exp],
            cwd=str(REPO),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )  # child 1/2
        time.sleep(0.6)
        pb = subprocess.run(
            [PY, "-B", __file__, "R3CAS", "B", str(cfg), exp],
            cwd=str(REPO),
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )  # child 2/2
        out_a, _ = pa.communicate(timeout=30)
        ra = json.loads(out_a.strip().splitlines()[-1])
        rb = json.loads(pb.stdout.strip().splitlines()[-1])
        self.assertTrue(rb["ok"], rb)
        self.assertFalse(ra["ok"], ra)
        self.assertEqual(json.loads(cfg.read_text(encoding="utf-8"))["note"], "written by B")
        self.assertEqual(list(root.glob("*.tmp")), [])
        self.assertFalse(cfg.with_suffix(".lock").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
