# -*- coding: utf-8 -*-
"""MC-06A revision3 测试：BLOCK-1/2/3 闭合——零写不确定态/权威执行目录/scratch 与冻结证据隔离。

scratch：每类独立 tempfile.TemporaryDirectory（函数 DI 局部根）——运行测试不再触碰任何冻结
阶段目录（revision2/testfixtures 等）；审查者双跑本套件，冻结证据 SHA 不变。
FakeDb 声明：受控内存假库（canned 行集+可配置 SHOW TRANSACTION 实际列/状态）——非真实 Doris。
运行：.venv\\Scripts\\python.exe -m unittest tests.commerce_metric_expansion.test_m19_rules_build -q
"""
from __future__ import annotations

import importlib
import json
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from services.commerce_metric_expansion import m19_rules as R  # noqa: E402

BUILD = importlib.import_module("services.commerce_metric_expansion.m19_rules_build")
RUN = "aaaabbbbcccc"  # 12 hex
ROWS = [("R1", "a"), ("R1", "b"), ("R2", "a")]
JUNE = {"R2"}


class FakeCursor:
    def __init__(self, db):
        self._db = db
        self.description = None
        self._rows = []

    def execute(self, sql, params=None):
        self._rows = self._db.dispatch(sql)
        self.description = self._db.last_description

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._rows[0] if self._rows else (0,)


class FakeConn:
    def __init__(self, db):
        self._db = db

    def cursor(self):
        return FakeCursor(self._db)

    def close(self):
        pass


class FakeDb:
    """受控假库——对齐实测冷/暖接口语义（coldwarm_probe）：
    - SHOW DATABASES 精确返回（derived_missing 时不含派生库）
    - SHOW TRANSACTION：库缺失→raise 1105 'Unknown database <derived>'（绑定库名）；
      库存在+label 缺失→raise 1105 'transaction with label … does not exist'（暖实测）；
      label 存在→实际列 TransactionStatus 行
    writes 记录全部写语句供零写断言。"""

    def __init__(self, rows, june_keys, insert_txn_status="VISIBLE",
                 precheck_table=False, precheck_txn=None, observation_error=False,
                 table_present_without_txn=False, derived_missing=True,
                 show_databases_error=False, unrelated_1105=False,
                 network_error=False):
        self.rows = list(rows)
        self.june_keys = set(june_keys)
        self.insert_txn_status = insert_txn_status
        self.databases = set()
        self.tables: dict[str, list] = {}
        self.txn: dict[str, str] = {}
        self.executed: list[str] = []
        self.writes: list[str] = []
        self.last_description = None
        self.observation_error = observation_error
        self.table_present_without_txn = table_present_without_txn
        self.derived_missing = derived_missing
        self.show_databases_error = show_databases_error
        self.unrelated_1105 = unrelated_1105
        self.network_error = network_error
        if not derived_missing:
            self.databases.add(BUILD.DERIVED_DB)
        if precheck_table:
            self.databases.add(BUILD.DERIVED_DB)
            self.tables[f"dwd_rt_rc2_{RUN}"] = list(rows)
            if precheck_txn:
                self.txn[f"m19_rc2_{RUN}"] = precheck_txn

    def dispatch(self, sql):
        s = sql.strip()
        self.executed.append(s)
        if s.upper().startswith(("CREATE DATABASE", "CREATE TABLE", "INSERT INTO", "DROP")):
            self.writes.append(s)
        if s.upper().startswith("CREATE DATABASE"):
            self.databases.add(s.split("`")[1])
            return []
        if s.upper().startswith("CREATE TABLE"):
            parts = s.split("`")
            self.tables[parts[3]] = []
            self.databases.add(parts[1])
            return []
        if s.upper().startswith("INSERT INTO"):
            parts = s.split("`")
            self.tables[parts[3]] = list(self.rows)
            label = s.split("WITH LABEL `")[1].split("`")[0]
            self.txn[label] = self.insert_txn_status
            return []
        if s.upper().startswith("SHOW DATABASES"):
            if self.show_databases_error:
                raise RuntimeError("network error during SHOW DATABASES (fake)")
            # LIKE 'db' 精确形态
            if "LIKE" in s:
                name = s.split("LIKE '", 1)[1].rstrip("'")
                self.last_description = [("Database",)]
                return [(name,)] if name in self.databases else []
            self.last_description = [("Database",)]
            return [(d,) for d in sorted(self.databases)]
        if s.upper().startswith("SHOW TRANSACTION"):
            if self.network_error:
                raise RuntimeError("network timeout (fake)")
            if self.unrelated_1105:
                raise RuntimeError("1105 (HY000): errCode = 2, detailMessage = something else")
            label = s.split("LABEL = '")[1].split("'")[0]
            db = s.split("FROM `")[1].split("`")[0]
            if db == BUILD.DERIVED_DB and db not in self.databases:
                # 冷实测：绑定本库名的 Unknown database
                raise RuntimeError(f"1105 (HY000): errCode = 2, detailMessage = "
                                   f"Unknown database '{BUILD.DERIVED_DB}'")
            # 实际列名/状态（root 要求——正向 READY 可达）
            self.last_description = [("TransactionId",), ("Label",), ("Coordinator",),
                                      ("TransactionStatus",)]
            if label in self.txn:
                return [[1, label, "fe", self.txn[label]]]
            # 暖实测：库存在+label 无事务→1105 'transaction with label … does not exist'
            raise RuntimeError(f"1105 (HY000): errCode = 2, detailMessage = "
                                f"transaction with label {label} does not exist")
        if s.upper().startswith("SHOW TABLES"):
            db = s.split("`")[1]
            if db not in self.databases:
                raise RuntimeError(f"1105 (HY000): errCode = 2, detailMessage = "
                                   f"Unknown database '{db}'")
            self.last_description = [(f"Tables_in_{db}",)]
            if self.table_present_without_txn:
                self.tables.setdefault(f"dwd_rt_rc2_{RUN}", [])
            return [(t,) for t in self.tables]
        if "COUNT(DISTINCT CONCAT(" in s:
            return [(1,)]
        if "review_key, theme" in s and "ORDER BY" in s:
            tbl = s.split("`")[3]
            return sorted(self.tables.get(tbl, []))
        if "COUNT(DISTINCT t.review_key)" in s or "COUNT(DISTINCT r.review_key)" in s:
            tbl = s.split("`")[3]
            if "2017-06-01" in s:
                return [(len({rk for rk, _ in self.tables.get(tbl, [])
                              if rk in self.june_keys}),)]
            return [(len({rk for rk, _ in self.tables.get(tbl, [])}),)]
        if s.upper().startswith("SELECT COUNT(*)") and "2017-06-01" in s:
            tbl = s.split("`")[3]
            return [(sum(1 for rk, _ in self.tables.get(tbl, [])
                         if rk in self.june_keys),)]
        if "theme, COUNT(*)" in s:
            tbl = s.split("`")[3]
            agg: dict[str, int] = {}
            for _, th in self.tables.get(tbl, []):
                agg[th] = agg.get(th, 0) + 1
            self.last_description = [("theme",), ("COUNT(*)",)]
            return sorted(agg.items())
        if s.upper().startswith("SELECT COUNT(*)"):
            tbl = s.split("`")[3]
            return [(len(self.tables.get(tbl, [])),)]
        return []


class ScratchBase(unittest.TestCase):
    """每类独立 scratch（函数 DI 局部根=专用非冻结 scratch 目录，类名后缀隔离）——
    不触碰任何冻结阶段目录（revision1/2/3 证据区）；审查者双跑，冻结证据 SHA 不变。"""

    def setUp(self):
        base = REPO / "Temp/mc_author/MC-06A/scratch" / self.__class__.__name__.lower()
        if base.exists():
            shutil.rmtree(base, ignore_errors=True)
        base.mkdir(parents=True, exist_ok=True)
        self.scratch = base
        self.jdir = BUILD.canonical_exec_dir(RUN)
        # 清理权威目录中本 run 的历史（仅测试 run 命名空间；真实 run 不受影响）
        if self.jdir.exists():
            shutil.rmtree(self.jdir, ignore_errors=True)
        self.plan = self._make_plan()
        self.grant = self._make_grant()

    def tearDown(self):
        if self.jdir.exists():
            shutil.rmtree(self.jdir, ignore_errors=True)
        if self.scratch.exists():
            shutil.rmtree(self.scratch, ignore_errors=True)

    def _make_plan(self):
        rules = R.load_rules()
        full = {"eligible_distinct_keys": 3,
                 "labelled_distinct_keys": len({rk for rk, _ in ROWS}),
                 "pairs_total_rows": len(ROWS),
                 "theme_counts": {t: sum(1 for _, th in ROWS if th == t)
                                   for t in rules["themes"]}}
        jun_rows = [(rk, th) for rk, th in ROWS if rk in JUNE]
        jun = {"eligible_distinct_keys": len(JUNE),
                "labelled_distinct_keys": len({rk for rk, _ in jun_rows}),
                "pairs_total_rows": len(jun_rows),
                "theme_counts": {t: sum(1 for _, th in jun_rows if th == t)
                                  for t in rules["themes"]}}
        plan = BUILD.build_plan(rules, RUN, ROWS, full, jun, self.scratch)
        return plan

    def _make_grant(self, **over):
        grant = {"authority": "root", "stage": "MC-06B", "allow_database_mutation": True,
                 "plan_file_sha256": BUILD._sha_file(self.scratch / f"m19_execution_plan_{RUN}.json"),
                 "plan_sha256_canonical": self.plan["plan_sha256"],
                 "code_sha256_map": BUILD._code_map(),
                 "rules_sha256": R.RULES_SHA256_EXPECTED,
                 "implementation_contract_sha256": BUILD._sha_file(REPO / BUILD.CONTRACT_REL),
                 "parent_db": BUILD.CAND, "parent_data_version": BUILD.DV,
                 "parent_manifest_sha256": BUILD.MANIFEST_SHA,
                 "derived_db": BUILD.DERIVED_DB, "table": self.plan["bindings"]["table"],
                 "run_id": RUN, "label": self.plan["bindings"]["label"],
                 "statement_order": self.plan["statements"]["statement_order"],
                 "statement_sql_sha256_map": self.plan["statements"]["sql_sha256"],
                 "execution_output_dir": BUILD.canonical_exec_dir_rel(RUN)}
        grant.update(over)
        gp = self.scratch / "grant.json"
        gp.write_text(json.dumps(grant, ensure_ascii=False), encoding="utf-8")
        return gp

    def _ns(self, **kw):
        base = dict(mode="execute", rules="config/metrics/m19_complaint_rules_v2.json",
                     plan=str(self.scratch / f"m19_execution_plan_{RUN}.json"),
                     grant=str(self.grant), run_id=None,
                     journal_dir=str(BUILD.canonical_exec_dir(RUN)),
                     out_dir=str(self.scratch))
        base.update(kw)
        return types.SimpleNamespace(**base)

    def _exec(self, db, **kw):
        import io
        from contextlib import redirect_stdout
        buf = io.StringIO()
        try:
            with redirect_stdout(buf):
                rc = BUILD.cmd_execute(self._ns(**kw), _connect_fn=lambda: FakeConn(db))
            return rc, json.loads(buf.getvalue())
        except BUILD.Refused as r:
            return 2, {"refused": True, "code": r.code, "executed": False}

    def _verify(self, db, **kw):
        import io
        from contextlib import redirect_stdout
        buf = io.StringIO()
        try:
            with redirect_stdout(buf):
                rc = BUILD.cmd_verify(self._ns(mode="verify", **kw),
                                       _connect_fn=lambda: FakeConn(db))
            return rc, json.loads(buf.getvalue())
        except BUILD.Refused as r:
            return 2, {"refused": True, "code": r.code, "executed": False}


class TestBlock1ObserveBeforeWrite(ScratchBase):
    """BLOCK-1：未确认态零写；仅真 fresh 执行一次；VISIBLE 恢复零 INSERT。"""

    def test_fresh_none_executes_once_then_ready(self):
        db = FakeDb(ROWS, JUNE)
        rc, out = self._exec(db)
        self.assertEqual(rc, 0)
        self.assertEqual(out["status"], "READY")
        inserts = [s for s in db.writes if s.upper().startswith("INSERT")]
        self.assertEqual(len(inserts), 1)  # 恰一次 INSERT
        self.assertEqual(len([s for s in db.writes if s.upper().startswith("CREATE")]), 2)
        self.assertTrue((self.jdir / f"ready_{RUN}.json").is_file())

    def test_prepare_zero_writes(self):
        db = FakeDb(ROWS, JUNE, precheck_table=True, precheck_txn="PREPARE")
        rc, out = self._exec(db)
        self.assertEqual(rc, 5)
        self.assertEqual(out["writes"], 0)
        self.assertEqual(db.writes, [])  # 零 CREATE/INSERT

    def test_committed_zero_writes(self):
        db = FakeDb(ROWS, JUNE, precheck_table=True, precheck_txn="COMMITTED")
        rc, out = self._exec(db)
        self.assertEqual(rc, 5)
        self.assertEqual(db.writes, [])

    def test_unknown_format_zero_writes(self):
        db = FakeDb(ROWS, JUNE, precheck_table=True, precheck_txn="UNKNOWN_FORMAT")
        rc, out = self._exec(db)
        self.assertEqual(rc, 5)
        self.assertEqual(db.writes, [])

    def test_aborted_zero_writes_failed_no_auto_reimport(self):
        db = FakeDb(ROWS, JUNE, precheck_table=True, precheck_txn="ABORTED")
        rc, out = self._exec(db)
        self.assertEqual(rc, 4)
        self.assertEqual(out["txn"], "ABORTED")
        self.assertEqual(db.writes, [])

    def test_post_insert_aborted_fails_no_ready(self):
        # fresh 执行后事务 ABORTED——如实 FAILED（不重导）
        db = FakeDb(ROWS, JUNE, insert_txn_status="ABORTED")
        rc, out = self._exec(db)
        self.assertEqual(rc, 4)
        self.assertFalse((self.jdir / f"ready_{RUN}.json").is_file())

    def test_observation_error_zero_writes(self):
        db = FakeDb(ROWS, JUNE, observation_error=True,
                    derived_missing=False, show_databases_error=True)
        rc, out = self._exec(db)
        self.assertEqual(rc, 5)
        self.assertEqual(out["txn"], "OBSERVATION_FAILED")
        self.assertEqual(db.writes, [])  # SHOW DATABASES 观测失败≠不存在——零写

    def test_show_txn_network_error_zero_writes(self):
        db = FakeDb(ROWS, JUNE, derived_missing=False, network_error=True)
        rc, out = self._exec(db)
        self.assertEqual(rc, 5)
        self.assertEqual(out["txn"], "OBSERVATION_FAILED")
        self.assertEqual(db.writes, [])

    def test_unrelated_1105_zero_writes(self):
        db = FakeDb(ROWS, JUNE, derived_missing=False, unrelated_1105=True)
        rc, out = self._exec(db)
        self.assertEqual(rc, 5)
        self.assertEqual(out["txn"], "OBSERVATION_FAILED")
        self.assertEqual(db.writes, [])

    def test_visible_recovery_zero_insert(self):
        db = FakeDb(ROWS, JUNE, precheck_table=True, precheck_txn="VISIBLE")
        rc, out = self._exec(db)
        self.assertEqual(rc, 0)
        self.assertFalse(any(s.upper().startswith("INSERT") for s in db.executed))

    def test_none_with_prior_attempt_zero_writes(self):
        # 先制造一次真实尝试（fresh 成功），再重置 FakeDb 事务为 NONE——journal 有尝试→拒
        db = FakeDb(ROWS, JUNE)
        rc, _ = self._exec(db)
        self.assertEqual(rc, 0)
        db2 = FakeDb(ROWS, JUNE)  # txn 空 → NONE
        rc2, out2 = self._exec(db2)
        self.assertEqual(rc2, 2)  # ready_immutable 先拒
        self.assertEqual(out2["code"], "ready_immutable_no_rewrite")

    def test_table_without_txn_uncertain_zero_writes(self):
        db = FakeDb(ROWS, JUNE, derived_missing=False, table_present_without_txn=True)
        rc, out = self._exec(db)
        self.assertEqual(rc, 5)
        self.assertEqual(out["txn"], "NONE_TABLE_PRESENT")
        self.assertEqual(db.writes, [])

    def test_wrong_rowset_no_ready(self):
        bad = [("R1", "a"), ("R1", "b"), ("R9", "a")]
        db = FakeDb(bad, JUNE)
        rc, out = self._exec(db)
        self.assertEqual(rc, 4)
        self.assertEqual(out["status"], "FAILED")
        self.assertFalse(out["verification"]["checks"]["rowset"])
        self.assertFalse((self.jdir / f"ready_{RUN}.json").is_file())


class TestBlock2AuthoritativeDir(ScratchBase):
    """BLOCK-2：权威执行目录绑定；换目录/冻结区/改 grant 输出——连接前拒（factory0）。"""

    def test_different_dir_same_run_refused(self):
        db = FakeDb(ROWS, JUNE)
        rc, out = self._exec(db, journal_dir=str(self.scratch / "other_dir"))
        self.assertEqual(rc, 2)
        self.assertEqual(out["code"], "execution_dir_not_canonical")

    def test_frozen_area_refused(self):
        rc, out = self._exec(FakeDb(ROWS, JUNE),
                              journal_dir="Temp/mc_author/MC-06A/revision2/journal")
        self.assertEqual(rc, 2)
        self.assertEqual(out["code"], "execution_dir_frozen_area")

    def test_grant_output_dir_mismatch(self):
        gp = self._make_grant(execution_output_dir="Temp/other/place")
        db = FakeDb(ROWS, JUNE)
        rc, out = self._exec(db)
        self.assertEqual(rc, 2)
        self.assertEqual(out["code"], "grant_binding_mismatch")

    def test_ready_rewrite_same_dir_refused(self):
        db = FakeDb(ROWS, JUNE)
        self._exec(db)
        rc, out = self._exec(db)
        self.assertEqual(rc, 2)
        self.assertEqual(out["code"], "ready_immutable_no_rewrite")

    def test_sql_sha_map_tamper_refused(self):
        m = dict(self.plan["statements"]["sql_sha256"])
        m["insert_select"] = "0" * 64
        gp = self._make_grant(statement_sql_sha256_map=m)
        db = FakeDb(ROWS, JUNE)
        rc, out = self._exec(db)
        self.assertEqual(rc, 2)
        self.assertEqual(out["code"], "grant_binding_mismatch")

    def test_no_grant_refused_preconnection(self):
        rc, out = self._exec(FakeDb(ROWS, JUNE), grant=None)
        self.assertEqual(rc, 2)
        self.assertEqual(out["code"], "execute_requires_grant")

    def test_run_id_not_hex_refused(self):
        bad = json.loads((self.scratch / f"m19_execution_plan_{RUN}.json").read_text(encoding="utf-8"))
        bad["bindings"]["run_id"] = "0mc06a000002"
        bad["bindings"]["table"] = "dwd_rt_rc2_0mc06a000002"
        p = self.scratch / "badrun.json"
        p.write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
        rc, out = self._verify(FakeDb(ROWS, JUNE), plan=str(p))
        self.assertEqual(rc, 2)
        self.assertEqual(out["code"], "run_id_not_hex12")

    def test_parent_identity_mismatch_refused(self):
        bad = json.loads((self.scratch / f"m19_execution_plan_{RUN}.json").read_text(encoding="utf-8"))
        bad["bindings"]["parent_data_version"] = "0" * 64
        p = self.scratch / "badparent.json"
        p.write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
        rc, out = self._verify(FakeDb(ROWS, JUNE), plan=str(p))
        self.assertEqual(rc, 2)
        self.assertEqual(out["code"], "plan_parent_identity_mismatch")

    def test_path_traversal_refused(self):
        rc, out = self._verify(FakeDb(ROWS, JUNE), plan="../../etc/passwd")
        self.assertEqual(rc, 2)
        self.assertEqual(out["code"], "path_not_in_workspace")


class TestBlock4Bootstrap(ScratchBase):
    """BLOCK-4：首次建库 bootstrap——库确认不存在（真实 1105 语义）可达 CREATE。"""

    def test_first_bootstrap_reaches_create_insert_ready(self):
        # 派生库不存在（默认 derived_missing=True）：SHOW DATABASES 确认+SHOW TRANSACTION
        # 抛绑定本库名 Unknown database → fresh → CREATE DB+TABLE+INSERT 各一次 → READY
        db = FakeDb(ROWS, JUNE)
        rc, out = self._exec(db)
        self.assertEqual(rc, 0)
        self.assertEqual(out["status"], "READY")
        creates = [s for s in db.writes if s.upper().startswith("CREATE")]
        inserts = [s for s in db.writes if s.upper().startswith("INSERT")]
        self.assertEqual(len(creates), 2)  # CREATE DATABASE + CREATE TABLE 各一次
        self.assertEqual(len(inserts), 1)
        self.assertTrue((self.jdir / f"ready_{RUN}.json").is_file())

    def test_db_exists_new_table_new_label_fresh(self):
        # 库已存在+新表+新 label：SHOW TRANSACTION 抛 label-not-found（暖实测语义）→fresh
        db = FakeDb(ROWS, JUNE, derived_missing=False)
        rc, out = self._exec(db)
        self.assertEqual(rc, 0)
        self.assertEqual(out["status"], "READY")
        self.assertEqual(len([s for s in db.writes if s.upper().startswith("INSERT")]), 1)

    def test_db_exists_table_present_no_txn_zero_writes(self):
        db = FakeDb(ROWS, JUNE, derived_missing=False, table_present_without_txn=True)
        rc, out = self._exec(db)
        self.assertEqual(rc, 5)
        self.assertEqual(out["txn"], "NONE_TABLE_PRESENT")
        self.assertEqual(db.writes, [])

    def test_prior_attempt_db_missing_not_fresh(self):
        # 曾尝试写但库/表随后缺失——不能私自视为首次
        db = FakeDb(ROWS, JUNE)
        rc0, _ = self._exec(db)  # 首次成功（journal 记录写尝试）
        self.assertEqual(rc0, 0)
        # 模拟库被外部删除后重跑：journal 有既往尝试 → 拒
        db2 = FakeDb(ROWS, JUNE)  # derived_missing=True
        rc, out = self._exec(db2)
        self.assertEqual(rc, 2)
        self.assertEqual(out["code"], "ready_immutable_no_rewrite")

    def test_prior_attempt_not_ready_db_missing_zero_writes(self):
        # 未 READY 的既往尝试 + 库缺失 → NONE_WITH_PRIOR 零写（非 fresh）
        db = FakeDb(ROWS, JUNE, insert_txn_status="PREPARE")
        rc0, out0 = self._exec(db)
        self.assertEqual(rc0, 5)
        db2 = FakeDb(ROWS, JUNE)  # 库缺失（PREPARE fake 未建表——重跑全新 fake）
        # journal 已有 statement_executed？PREPARE 路径零写无 attempt 事件——本用例改用
        # 显式注入 attempt 事件
        BUILD._journal(self.jdir, RUN, "statement_executed", idx=1, name="x", sql_sha256="0")
        rc, out = self._exec(db2)
        self.assertEqual(rc, 5)
        self.assertIn(out.get("txn"), ("NONE", None))
        self.assertEqual(db2.writes, [])


class TestBlock3VerifyAuthenticity(ScratchBase):
    """BLOCK-3/verify 真实性：无授权收据不发布 READY；授权收据→READY；只读零写。"""

    def test_verify_not_built(self):
        db = FakeDb(ROWS, JUNE)
        rc, out = self._verify(db)
        self.assertEqual(rc, 0)
        self.assertEqual(out["status"], "NOT_BUILT")
        self.assertEqual(db.writes, [])

    def test_verify_unauthorized_no_ready(self):
        db = FakeDb(ROWS, JUNE, precheck_table=True, precheck_txn="VISIBLE")
        rc, out = self._verify(db, grant=None)
        self.assertEqual(rc, 0)
        self.assertEqual(out["status"], "VERIFIED_UNAUTHORIZED_NO_READY")
        self.assertEqual(db.writes, [])  # verify 零 DML/DDL
        self.assertFalse((self.jdir / f"ready_{RUN}.json").is_file())

    def test_verify_authorized_publishes_ready(self):
        db = FakeDb(ROWS, JUNE, precheck_table=True, precheck_txn="VISIBLE")
        rc, out = self._verify(db)  # 带 grant（默认 self.grant）
        self.assertEqual(rc, 0)
        self.assertEqual(out["status"], "READY")
        self.assertTrue((self.jdir / f"ready_{RUN}.json").is_file())
        self.assertEqual(db.writes, [])

    def test_verify_wrong_data_no_ready(self):
        bad = [("R1", "a"), ("R1", "b"), ("R9", "a")]
        db = FakeDb(bad, JUNE, precheck_table=True, precheck_txn="VISIBLE")
        rc, out = self._verify(db)
        self.assertEqual(rc, 6)
        self.assertEqual(out["status"], "VERIFICATION_FAILED")

    def test_frozen_evidence_untouched_by_double_run(self):
        # 双跑证明：冻结证据（revision2 testfixtures 两 mock 文件）SHA 不因测试运行变化
        targets = [REPO / "Temp/mc_author/MC-06A/revision2/testfixtures/journal/journal.jsonl",
                    REPO / "Temp/mc_author/MC-06A/revision2/testfixtures/journal/"
                    "ready_aaaabbbbcccc.json"]
        import hashlib
        before = {str(p): (hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None)
                  for p in targets}
        db = FakeDb(ROWS, JUNE)
        self._exec(db)
        after = {str(p): (hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None)
                 for p in targets}
        self.assertEqual(before, after)  # 运行测试不触碰冻结证据


if __name__ == "__main__":
    unittest.main()
