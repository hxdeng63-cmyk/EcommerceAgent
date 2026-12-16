# -*- coding: utf-8 -*-
"""DV-04 revision4 生产路径受控测试（hermetic——不触真实 Doris/生产对象）。

覆盖：
- CLI 生产入口可解析性与门控（--mode production 的 status/publish/recover/rollback/setup）
- 生产命名空间固定常量校验（拒绝 --state-dir/--view-db 覆盖）
- RX 写边界身份校验（混 journal / 过期 epoch / 错 target / state 门）——零写入拒绝
- epoch 备份含 journal/gate 原字节（state_pre 取证快照，D06 journal 保管权转移）
- 同命名空间操作锁互斥（并发写拒绝）
- CLI→RX 确定性 plan_hash 委托一致性

真实 SQL 的 production 模式演练（临时根 + DV-04 自有视图库）在
Temp/dv_author/DV-04/revision4/production_mode_drill.py 执行，不在本 hermetic 套件内。
"""
from __future__ import annotations
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (str(REPO / "etl"), str(REPO / "etl/dwd_rep_d04"), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import release_ext as RX  # noqa: E402
import dwd_rep_d04.dv04_cli as CLI  # noqa: E402


def _run_cli(argv):
    buf = io.StringIO()
    try:
        with redirect_stdout(buf):
            code = CLI.main(argv)
    except SystemExit as e:  # argparse 等
        code = int(e.code or 0)
        try:
            body = json.loads(buf.getvalue())
        except Exception:
            body = {}
        return code, body
    try:
        body = json.loads(buf.getvalue())
    except Exception:
        body = {}
    return code, body


def _tmp_prod_ns(root: Path) -> RX.Namespace:
    """生产模式命名空间（临时 state/backup/files_root——仅测身份与备份逻辑，不触真实路径）。"""
    return RX.Namespace("production", "commerce_dw", root / "state", root / "backup",
                        root / "files_mirror", "services/sql/d07_category_monthly.sql")


class TestCliProductionEntry(unittest.TestCase):
    """生产入口可解析 + 门控（不执行真实写）。"""

    def test_rollback_mode_production_parses_and_guards(self):
        # 可解析（root 预检缺口①：原版 rollback 无 --mode 不可解析）
        code, body = _run_cli(["rollback", "--mode", "production", "--execute",
                               "--expected-epoch", "3",
                               "--expected-target", "commerce_dw_cand_g514423729791"])
        # 真实生产 journal 无 mode=production → 混 journal 拒绝（期望 exit=2 refused，而非 argparse 错误）
        self.assertIn(code, (2, 4))
        self.assertIn(str(body.get("status") or body.get("error") or ""), ("refused", "guard_refused", "fail_closed"))

    def test_publish_production_requires_execute(self):
        code, body = _run_cli(["publish", "--mode", "production", "--manifest", "x.json"])
        self.assertEqual(code, 2)
        self.assertEqual(body.get("status"), "guard_refused")

    def test_publish_production_requires_expected(self):
        code, body = _run_cli(["publish", "--mode", "production", "--manifest", "x.json", "--execute"])
        self.assertEqual(code, 2)
        self.assertIn("expected-active", str(body.get("error")))

    def test_recover_rollback_require_expected_epoch_target(self):
        for cmd in ("recover", "rollback"):
            code, body = _run_cli([cmd, "--mode", "rehearsal", "--execute"])
            self.assertEqual(code, 2, cmd)
            self.assertIn("expected-epoch", str(body.get("error")))
            code, body = _run_cli([cmd, "--mode", "rehearsal", "--execute", "--expected-epoch", "1"])
            self.assertEqual(code, 2, cmd)
            self.assertIn("expected-target", str(body.get("error")))

    def test_setup_production_refused(self):
        code, body = _run_cli(["setup", "--mode", "production", "--execute"])
        self.assertEqual(code, 2)
        self.assertEqual(body.get("status"), "guard_refused")

    def test_production_namespace_overrides_refused(self):
        code, body = _run_cli(["status", "--mode", "production",
                               "--state-dir", str(REPO / "docs/implementation/DV-04/rehearsal")])
        self.assertEqual(code, 2)
        self.assertIn("固定", str(body.get("error")))
        code, body = _run_cli(["status", "--mode", "production", "--view-db", "commerce_dw_dv04_rehearsal"])
        self.assertEqual(code, 2)
        self.assertIn("固定", str(body.get("error")))

    def test_status_production_readonly_reads_d06(self):
        code, body = _run_cli(["status", "--mode", "production"])
        self.assertEqual(code, 0)
        self.assertEqual(body.get("mode"), "production")
        self.assertEqual(body.get("view_db"), "commerce_dw")
        self.assertEqual(body.get("writes"), "none")
        self.assertTrue(str(body.get("state_dir")).replace("\\", "/").endswith("docs/implementation/D06"))
        self.assertIn(body.get("journal_state"), ("released", "rolled_back", "switching", "rollback_failed", None))


class TestWriteBoundaryIdentity(unittest.TestCase):
    """RX journal 身份校验：混 journal / 过期 ABA / 错 target / state 门——全部零写入拒绝。"""

    def _ns_with_journal(self, journal: dict):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        ns = _tmp_prod_ns(root)
        ns.state_dir.mkdir(parents=True, exist_ok=True)
        RX.R6.atomic_write_json(ns.journal_path(), journal)
        return ns, journal

    def test_mixed_journal_refused_on_production_ns(self):
        ns, _ = self._ns_with_journal({"state": "released", "epoch": 7, "target": "db_x",
                                       "mode": "rehearsal"})
        with self.assertRaises(SystemExit):
            RX._assert_journal_identity(ns, {"state": "released", "epoch": 7, "target": "db_x",
                                             "mode": "rehearsal"}, expected_epoch=7, expected_target="db_x")

    def test_stale_epoch_and_wrong_target_refused(self):
        ns, j = self._ns_with_journal({"state": "released", "epoch": 7, "target": "db_x",
                                       "mode": "production"})
        with self.assertRaises(SystemExit):  # epoch 过期（ABA）
            RX._assert_journal_identity(ns, j, expected_epoch=6, expected_target="db_x")
        with self.assertRaises(SystemExit):  # 错 target
            RX._assert_journal_identity(ns, j, expected_epoch=7, expected_target="db_other")

    def test_rollback_requires_released_state(self):
        ns, j = self._ns_with_journal({"state": "switching", "epoch": 7, "target": "db_x",
                                       "mode": "production"})
        with self.assertRaises(SystemExit):
            RX._assert_journal_identity(ns, j, expected_epoch=7, expected_target="db_x",
                                        require_released=True)

    def test_matching_identity_passes(self):
        ns, j = self._ns_with_journal({"state": "released", "epoch": 7, "target": "db_x",
                                       "mode": "production"})
        RX._assert_journal_identity(ns, j, expected_epoch=7, expected_target="db_x",
                                    require_released=True)  # 不抛即通过


class TestBackupStatePre(unittest.TestCase):
    """epoch 备份含 journal/gate 原字节（D06 journal 保管权转移前取证快照）。"""

    def test_state_pre_snapshot_bytes_and_sha(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ns = _tmp_prod_ns(root)
            ns.state_dir.mkdir(parents=True, exist_ok=True)
            jbody = {"state": "released", "old_view_defs": {}, "note": "legacy-d06-journal"}
            gbody = {"gate_state": "open", "reason": "released"}
            RX.R6.atomic_write_json(ns.journal_path(), jbody)
            RX.R6.atomic_write_json(ns.gate_path(), gbody)
            rec = RX.backup_old_bytes(ns, 1, old_view_defs={"v": "CREATE VIEW v AS SELECT 1"},
                                      old_pointer={"active_data_version": "d"})
            self.assertIn("journal", rec["state_pre"])
            self.assertIn("gate", rec["state_pre"])
            jp = Path(rec["state_pre"]["journal"]["path"])
            gp = Path(rec["state_pre"]["gate"]["path"])
            self.assertEqual(json.loads(jp.read_text(encoding="utf-8")), jbody)
            self.assertEqual(json.loads(gp.read_text(encoding="utf-8")), gbody)
            import hashlib
            self.assertEqual(hashlib.sha256(jp.read_bytes()).hexdigest(), rec["state_pre"]["journal"]["sha256"])
            self.assertEqual(hashlib.sha256(gp.read_bytes()).hexdigest(), rec["state_pre"]["gate"]["sha256"])

    def test_state_pre_uses_preloaded_bytes_over_live(self):
        """gate_write 先于 backup 的场景：预捕获字节（关门前的原字节）必须优先于现场读取。"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ns = _tmp_prod_ns(root)
            ns.state_dir.mkdir(parents=True, exist_ok=True)
            RX.R6.atomic_write_json(ns.gate_path(), {"gate_state": "open", "reason": "released"})
            pre_gate = (ns.gate_path()).read_bytes()                    # 关门前捕获
            RX.gate_write(ns, "closed", "publish_start")                # 现场已是关门字节
            rec = RX.backup_old_bytes(ns, 1, old_view_defs={}, old_pointer=None,
                                      state_pre_bytes={"gate": pre_gate, "journal": None})
            import hashlib
            self.assertIn("gate", rec["state_pre"])
            self.assertNotIn("journal", rec["state_pre"])               # 无 journal 且未预载 → 不入
            self.assertEqual(hashlib.sha256(Path(rec["state_pre"]["gate"]["path"]).read_bytes()).hexdigest(),
                             hashlib.sha256(pre_gate).hexdigest())      # 预载字节（开门态）胜出


class TestOpLock(unittest.TestCase):
    """同命名空间写操作互斥：持锁期间第二个 acquire 拒绝（防并发写）。"""

    def test_second_acquire_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            ns = _tmp_prod_ns(Path(tmp))
            with RX._op_lock(ns, "publish"):
                with self.assertRaises(RX.ReleaseExtError):
                    with RX._op_lock(ns, "rollback"):
                        pass
            # 释放后可重新获取（无 stale-lock 死锁）
            with RX._op_lock(ns, "rollback"):
                pass


class TestPlanHashDelegation(unittest.TestCase):
    """CLI 薄委托与 RX 权威实现输出逐字节一致（preflight 与 publish 同源）。"""

    def test_delegation_identical(self):
        plan = {"v": {"class": "rewrite", "sha256": "a" * 64},
                "w": {"class": "follow", "sha256": "b" * 64}}
        m4 = {"new_corpus_version": "1" * 64, "new_index_version": "2" * 64,
              "new_corpus_manifest_sha256": "3" * 64, "new_index_manifest_sha256": "4" * 64}
        self.assertEqual(CLI.deterministic_plan_hash("db", "dv", plan, m4),
                         RX.deterministic_plan_hash("db", "dv", plan, m4))


if __name__ == "__main__":
    unittest.main(verbosity=2)
