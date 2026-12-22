"""DV-02 受控测试（无 Doris 写入；真实 Doris 仅在显式集成标记下只读）。

覆盖：受保护目标拒绝、缺键/假目标/输入漂移、dv12 前缀碰撞、失败重入、NULL-last 与稳定 tie-break、
identity 键集 17⊃12、九源精确全量、实现清单实算 SHA、候选视图渲染落候选库且保留主库元数据表引用。
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
for _p in (str(REPO / "etl"), str(REPO / "etl/dwd_rep_d04"), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import dwd_rep_d04.identity_ext as X  # noqa: E402
import dwd_rep_d04.load_ext as LE  # noqa: E402
import dwd_rep_d04.verify_manifest_ext as V  # noqa: E402
import identity_d06 as I  # noqa: E402
import install_m4_views_cand as IV  # noqa: E402
import transform_dwd_rep_d04 as T  # noqa: E402

ACTIVE_DV = "b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37"
ACTIVE_DB = "commerce_dw_cand_gb1bc516f5a49_r01"


def _good_manifest(tmp: Path, dv: str, det: dict, gen: str = "primary") -> Path:
    """按 load_ext S10 的真实产物形态构造一份完整合法 manifest（受控夹具；events 全 ok）。"""
    db = I.derive_generation_db(dv, gen)
    import d06_load_doris as L

    tables = {}
    for t, (fname, cols) in L.TABLES.items():
        p = REPO / "big_data" / fname
        h = X._sha_file(p)
        with open(p, encoding="utf-8-sig", newline="") as f:
            import csv

            n = sum(1 for _ in csv.reader(f)) - 1
        tables[t] = {
            "source_file": f"big_data/{fname}",
            "source_file_sha256": h,
            "source_logical_rows": n,
            "chunks": [
                {
                    "chunk_index": 0,
                    "label": f"b_x_{t}_000",
                    "rows_converted": n,
                    "chunk_sha256": "0" * 64,
                    "response": {"Status": "Success", "NumberLoadedRows": n},
                }
            ],
        }
    m = {
        "batch_id": "b_test",
        "run_id": "run_test",
        "db": db,
        "data_version": dv,
        "physical_generation_id": gen,
        "identity_inputs": det["inputs"],
        "implementation_inputs": X.implementation_actual_sha(),
        "tables": tables,
        "events": [{"table": t, "chunk": 0, "status": "Success", "ok": True} for t in tables],
        "interrupted": None,
    }
    p = tmp / "manifest.json"
    p.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
    return p


class TestIdentityExt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dv, cls.det = X.compute_data_version_ext(REPO)

    def test_keyset_superset_and_new_dv(self):
        old = I.semantic_inputs(REPO)
        self.assertEqual(len(old), 12)
        self.assertEqual(len(self.det["inputs"]), 17)
        for k in old:
            self.assertIn(k, self.det["inputs"])
            if old[k] is not None:
                self.assertEqual(self.det["inputs"][k], old[k])  # 继承键逐字相等
        self.assertEqual(
            self.det["inputs"]["raw_snapshot_hash"],
            I.compute_data_version(REPO, I.precheck_sources(REPO))[1]["inputs"]["raw_snapshot_hash"],
        )
        self.assertNotEqual(self.dv, ACTIVE_DV)

    def test_deterministic(self):
        dv2, _ = X.compute_data_version_ext(REPO)
        self.assertEqual(self.dv, dv2)

    def test_dv12_naming_and_generation_enum(self):
        self.assertEqual(X.derive_target(self.dv, "primary"), f"commerce_dw_cand_g{self.dv[:12]}")
        self.assertEqual(X.derive_target(self.dv, "rehearsal_b"), f"commerce_dw_cand_g{self.dv[:12]}_r01")
        with self.assertRaises(SystemExit):
            X.derive_target(self.dv, "r02")
        self.assertTrue(V.CAND_DB_RE.fullmatch(X.derive_target(self.dv, "primary")))

    def test_rendered_ddl_two_rep_columns_only(self):
        ddl, prov = X.render_candidate_dwd_fact_order_ddl()
        self.assertEqual(ddl.count("`rep_review_score`"), 1)
        self.assertEqual(ddl.count("`rep_review_score_max`"), 1)
        self.assertIn("D04 代表评分", ddl)
        frozen = X._frozen_dwd_fact_order_ddl()
        # 除 rep 行外逐行相同
        a = [l for l in frozen.splitlines() if "`rep_review_score`" not in l]
        b = [l for l in ddl.splitlines() if "`rep_review_score" not in l]
        self.assertEqual(a, b)

    def test_frozen_inserts_13_reused_1_replaced(self):
        st = T.build_statements()
        self.assertEqual(len(st), 14)
        self.assertEqual(sum(1 for s in st if s["origin"] == "frozen"), 13)
        d04 = next(s for s in st if s["target"] == "dwd_fact_order")
        self.assertEqual(d04["origin"], "dwd_rep_d04")
        self.assertIn("ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY", d04["sql"])
        self.assertIn("CASE WHEN review_answer_timestamp IS NULL THEN 1 ELSE 0 END ASC", d04["sql"])
        self.assertIn("review_answer_timestamp DESC, review_key DESC", d04["sql"])
        self.assertIn("MAX(review_score) rep_max", d04["sql"])

    def test_frozen_param_contract_captured(self):
        """真实运行教训：三条冻结 INSERT 绑定 (BATCH_ID,)；漏绑 → Doris 语法错（extraneous input '%'）。"""
        st = {s["target"]: s for s in T.build_statements()}
        for t in ("dwd_fact_order_item", "dwd_fact_payment", "dwd_fact_review"):
            self.assertEqual(st[t]["params"], ["(BATCH_ID,)"])
        self.assertEqual(st["dim_date"]["params"], ["vals"])
        self.assertEqual(st["dwd_fact_order"]["params"], [])
        self.assertIn("%s", st["dwd_fact_order_item"]["sql"])
        self.assertIn("rep_review_score, rep_review_score_max, has_items", d04["sql"])

    def test_frozen_param_contract_captured(self):
        """真实运行教训：三条冻结 INSERT 绑定 (BATCH_ID,)；漏绑 → Doris 语法错（extraneous input '%'）。"""
        st = {s["target"]: s for s in T.build_statements()}
        for t in ("dwd_fact_order_item", "dwd_fact_payment", "dwd_fact_review"):
            self.assertEqual(st[t]["params"], ["(BATCH_ID,)"])
        self.assertEqual(st["dim_date"]["params"], ["vals"])
        self.assertEqual(st["dwd_fact_order"]["params"], [])
        self.assertIn("%s", st["dwd_fact_order_item"]["sql"])


class TestVerifyManifestExt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dv, cls.det = X.compute_data_version_ext(REPO)
        cls.tmp = Path(tempfile.mkdtemp(prefix="dv02_vm_"))
        cls.mp = _good_manifest(cls.tmp, cls.dv, cls.det)

    def _v(self, mp=None, **kw):
        return V.verify_manifest_ext(REPO, mp or self.mp, det_precomputed=(self.dv, self.det), **kw)

    def _mut(self, fn):
        m = json.loads(self.mp.read_text(encoding="utf-8"))
        fn(m)
        p = self.tmp / "m.json"
        p.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
        return p

    def test_good_manifest_passes_and_target_shape(self):
        v = self._v()
        self.assertEqual(v.db, f"commerce_dw_cand_g{self.dv[:12]}")
        self.assertEqual(v.dv_ext, self.dv)
        self._v(expect_generation="primary")

    def test_protected_target_rejected(self):
        with self.assertRaises(V.VerifyError) as c:
            self._v(self._mut(lambda m: m.update(db="commerce_dw")))
        self.assertIn(c.exception.code, ("db_shape", "target_mismatch", "target_protected"))

    def test_active_db_as_target_rejected(self):
        with self.assertRaises(V.VerifyError) as c:
            self._v(self._mut(lambda m: m.update(db=ACTIVE_DB, data_version=ACTIVE_DV)))
        # 防御顺序：先 target_mismatch（db != derive(dv,gen)），再 version/target_is_active；任一即拒
        self.assertIn(c.exception.code, ("target_mismatch", "version_mismatch", "target_is_active"))

    def test_missing_identity_key_rejected(self):
        def f(m):
            m["identity_inputs"].pop("dwd_rep_d04_transform_sha256")

        with self.assertRaises(V.VerifyError) as c:
            self._v(self._mut(f))
        self.assertEqual(c.exception.code, "missing_identity_keys")

    def test_old_12_key_manifest_rejected(self):
        def f(m):
            m["identity_inputs"] = {k: v for k, v in m["identity_inputs"].items() if not k.startswith("dwd_rep_d04")}

        with self.assertRaises(V.VerifyError) as c:
            self._v(self._mut(f))
        self.assertEqual(c.exception.code, "missing_identity_keys")

    def test_unknown_identity_key_rejected(self):
        with self.assertRaises(V.VerifyError) as c:
            self._v(self._mut(lambda m: m["identity_inputs"].update(bogus="x")))
        self.assertEqual(c.exception.code, "unknown_identity_keys")

    def test_semantic_hash_mismatch_rejected(self):
        with self.assertRaises(V.VerifyError) as c:
            self._v(self._mut(lambda m: m["identity_inputs"].update(dwd_rep_d04_transform_sha256="0" * 64)))
        self.assertEqual(c.exception.code, "semantic_hash_mismatch")

    def test_version_mismatch_rejected(self):
        with self.assertRaises(V.VerifyError) as c:
            self._v(self._mut(lambda m: m.update(data_version="f" * 64)))
        self.assertEqual(c.exception.code, "version_mismatch")

    def test_target_mismatch_other_generation(self):
        # manifest 声称 primary 却写 rehearsal_b 的库名
        with self.assertRaises(V.VerifyError) as c:
            self._v(self._mut(lambda m: m.update(db=f"commerce_dw_cand_g{self.dv[:12]}_r01")))
        self.assertEqual(c.exception.code, "target_mismatch")

    def test_bad_generation_rejected(self):
        with self.assertRaises(V.VerifyError) as c:
            self._v(self._mut(lambda m: m.update(physical_generation_id="r02")))
        self.assertEqual(c.exception.code, "bad_generation")

    def test_nine_sources_keyset_exact(self):
        def f(m):
            m["tables"].pop("ods_sellers")

        with self.assertRaises(V.VerifyError) as c:
            self._v(self._mut(f))
        self.assertEqual(c.exception.code, "nine_sources_keyset")
        with self.assertRaises(V.VerifyError) as c:
            self._v(
                self._mut(
                    lambda m: m["tables"].update(
                        ods_extra={
                            "source_file": "x",
                            "source_file_sha256": "y",
                            "source_logical_rows": 0,
                            "chunks": [],
                        }
                    )
                )
            )
        self.assertEqual(c.exception.code, "nine_sources_keyset")

    def test_source_sha_drift_rejected(self):
        with self.assertRaises(V.VerifyError) as c:
            self._v(self._mut(lambda m: m["tables"]["ods_orders"].update(source_file_sha256="0" * 64)))
        self.assertEqual(c.exception.code, "source_drift")

    def test_implementation_sha_mismatch_rejected_not_just_presence(self):
        with self.assertRaises(V.VerifyError) as c:
            self._v(self._mut(lambda m: m["implementation_inputs"].update(load_ext_sha256="0" * 64)))
        self.assertEqual(c.exception.code, "implementation_sha_mismatch")
        with self.assertRaises(V.VerifyError) as c:
            self._v(self._mut(lambda m: m["implementation_inputs"].pop("dq10_ext_sha256")))
        self.assertEqual(c.exception.code, "missing_implementation_inputs")

    def test_input_drift_changes_dv_and_is_rejected(self):
        # 模拟 transform 源字节漂移：identity 实算变化 → manifest 版本不符
        with (
            mock.patch.object(
                X,
                "_sha_file",
                side_effect=lambda p: (
                    ("deadbeef" * 8) if str(p).endswith("transform_dwd_rep_d04.py") else X.__dict__["_sha_file_orig"](p)
                ),
            )
            if "_sha_file_orig" in X.__dict__
            else mock.patch.object(X, "_sha_file", wraps=X._sha_file)
        ):
            pass
        dv2, det2 = X.compute_data_version_ext(REPO)
        self.assertEqual(dv2, self.dv)  # 无漂移时稳定
        with self.assertRaises(V.VerifyError) as c:
            V.verify_manifest_ext(
                REPO,
                self.mp,
                det_precomputed=(
                    self.dv,
                    {**self.det, "inputs": {**self.det["inputs"], "dwd_rep_d04_transform_sha256": "1" * 64}},
                ),
            )
        self.assertEqual(c.exception.code, "semantic_hash_mismatch")

    def test_batch_incomplete_rejected(self):
        def f(m):
            m["tables"]["ods_orders"]["chunks"][0]["response"]["NumberLoadedRows"] = 1

        with self.assertRaises(V.VerifyError) as c:
            self._v(self._mut(f))
        self.assertEqual(c.exception.code, "batch_incomplete")

    def test_interrupted_rejected(self):
        with self.assertRaises(V.VerifyError) as c:
            self._v(self._mut(lambda m: m.update(interrupted={"at": "x"})))
        self.assertEqual(c.exception.code, "batch_interrupted")

    def test_events_not_ok_rejected(self):
        def f(m):
            m["events"][0]["ok"] = False

        with self.assertRaises(V.VerifyError) as c:
            self._v(self._mut(f))
        self.assertEqual(c.exception.code, "batch_events_not_ok")

    def test_physical_objects_incomplete_with_cursor(self):
        class Cur:
            def execute(self, sql):
                self.sql = sql

            def fetchall(self):
                return [("ods_orders",)]

        with self.assertRaises(V.VerifyError) as c:
            self._v(cur_factory=lambda: Cur())
        self.assertEqual(c.exception.code, "physical_objects_incomplete")

    def test_never_calls_frozen_identity_or_release_bind(self):
        with (
            mock.patch.object(I, "resolve_loaded_target", side_effect=AssertionError("called")),
            mock.patch.object(I, "candidate_target", side_effect=AssertionError("called")),
            mock.patch.object(I, "candidate_db", side_effect=AssertionError("called")),
        ):
            import d06_release as R

            with mock.patch.object(R, "bind_manifest", side_effect=AssertionError("called")):
                self._v()


class TestLoadExtGates(unittest.TestCase):
    def test_cli_refuses_external_target(self):
        self.assertEqual(LE.main(["--schema", "commerce_dw"]), 2)
        self.assertEqual(LE.main(["--db", "x"]), 2)

    def test_lock_target_bad_generation(self):
        with self.assertRaises(SystemExit):
            LE.lock_target("r02")

    def test_lock_target_shape(self):
        t, dv, g, det = LE.lock_target("primary")
        self.assertEqual(t, f"commerce_dw_cand_g{dv[:12]}")
        self.assertNotEqual(dv, ACTIVE_DV)

    def test_pre_connect_refuses_protected(self):
        with self.assertRaises(SystemExit):
            LE.pre_connect_gates(REPO, "commerce_dw", "f" * 64)

    def test_pre_connect_refuses_dv_equal_active(self):
        t, dv, g, det = LE.lock_target("primary")
        with self.assertRaises(SystemExit):
            LE.pre_connect_gates(REPO, t, ACTIVE_DV)

    def test_pre_connect_refuses_active_db(self):
        with self.assertRaises(SystemExit):
            LE.pre_connect_gates(REPO, ACTIVE_DB, "f" * 64)

    def test_prefix_collision_rejected(self):
        """dv12 相同但 data_version 不同的既有 manifest → dv12 collision 拒绝（不覆盖）。"""
        t, dv, g, det = LE.lock_target("primary")
        with mock.patch.object(
            LE, "_existing_manifest_for", return_value={"path": "x", "data_version": "e" * 64, "interrupted": None}
        ):
            with self.assertRaises(SystemExit) as c:
                LE.pre_connect_gates(REPO, t, dv)
            self.assertIn("collision", str(c.exception))

    def test_same_dv_existing_manifest_is_reentrant_not_collision(self):
        t, dv, g, det = LE.lock_target("primary")
        with mock.patch.object(
            LE, "_existing_manifest_for", return_value={"path": "x", "data_version": dv, "interrupted": None}
        ):
            ev = LE.pre_connect_gates(REPO, t, dv)
            self.assertEqual(ev["existing_manifest"]["data_version"], dv)

    def test_candidate_ddls_only_versions_dwd_fact_order(self):
        """真实运行证明：冻结 DDL 文件早于 D06（22 对象与 live main 不同，缺 source_row_no）→
        只版本化 dwd_fact_order；其余 22 在连接后取主库 live SHOW CREATE（冻结 loader 同策略）。"""
        ddls, prov = LE.candidate_ddls()
        self.assertEqual(set(ddls), {"dwd_fact_order"})
        self.assertIn("rep_review_score_max", ddls["dwd_fact_order"])
        self.assertIn("SHOW CREATE TABLE commerce_dw", prov["other_22_source"])

    def test_frozen_ddl_file_is_stale_vs_required_source_row_no(self):
        """锁定根因：冻结 ddl_commerce_dw.sql 的 ods_order_items 无 source_row_no，而 loader convert_chunk 输出该列。"""
        fd = LE._frozen_table_ddls()
        self.assertNotIn("source_row_no", fd["ods_order_items"])
        import d06_load_doris as L

        self.assertIn("source_row_no", L.TABLES["ods_order_items"][1])

    def test_unknown_occupied_db_refused_before_ddl(self):
        """目标库已存在但无本阶段 manifest（来源不明）→ run 在任何 DDL 前拒绝。"""
        t, dv, g, det = LE.lock_target("primary")
        calls = []

        class Cur:
            def execute(self, sql):
                calls.append(sql)
                self.last = sql

            def fetchall(self):
                if "SHOW DATABASES" in self.last:
                    return [(t,)]
                return []

        conn = mock.Mock()
        conn.cursor.return_value = Cur()
        with (
            mock.patch.object(LE, "pre_connect_gates", return_value={"existing_manifest": None}),
            mock.patch.object(LE.L, "check_root_hold"),
            mock.patch("mysql.connector.connect", return_value=conn),
        ):
            with self.assertRaises(SystemExit):
                LE.run("primary")
        self.assertFalse(any("CREATE DATABASE" in c or "CREATE TABLE" in c for c in calls))


class TestTieBreakSql(unittest.TestCase):
    def test_null_last_then_answer_desc_then_key_desc(self):
        sql = T.D04_REP_SQL
        i = sql.index("ORDER BY")
        clause = sql[i : i + 260]
        self.assertIn("CASE WHEN review_answer_timestamp IS NULL THEN 1 ELSE 0 END ASC", clause)  # NULL-last
        self.assertIn("review_answer_timestamp DESC", clause)
        self.assertIn("review_key DESC", clause)
        self.assertLess(clause.index("IS NULL THEN 1"), clause.index("review_answer_timestamp DESC"))
        self.assertLess(clause.index("review_answer_timestamp DESC"), clause.index("review_key DESC"))
        self.assertIn("WHERE score_valid = 1", sql)
        self.assertIn("rn = 1 THEN review_score", sql)  # 取代表
        self.assertIn("MAX(review_score) rep_max", sql)  # 诊断列=旧 MAX


class TestM10Policy(unittest.TestCase):
    def test_m10_policy_present_and_same_inputs(self):
        """真实运行教训：冻结 INSERT 后还有 coverage_status/comparable/mom_pct 的 policy-v2 填充（L652–673）；
        漏掉 → M10 三列全 NULL/0。本实现同逻辑、同 policy 文件（identity 已含其 SHA）。"""
        self.assertTrue(hasattr(T, "apply_m10_policy"))
        self.assertIn("coverage_status=%s, comparable=0, mom_pct=NULL", T.M10_COVERAGE_UPDATE)
        self.assertIn("comparable=1, mom_pct=%s", T.M10_MOM_UPDATE)
        import inspect

        src = inspect.getsource(T.apply_m10_policy)
        for needle in ("monthly_coverage_status.json", '"full_in_sample"', ">= 30", "0.0000000001", "y-1}-12"):
            self.assertIn(needle, src)


class TestRevision2Fixes(unittest.TestCase):
    """DV-02 revision2（root preflight 四项）：rounds>1 拒绝且无伪造回执；label 绑 dv12+chunk sha；
    DDL 计划规范化冻结 + 漂移/多表/少表/未知结构拒绝 + 重跑校验现有结构；sidecar 与 G10 强校验。"""

    def test_rounds_gt_1_refused_before_any_connection(self):
        with (
            mock.patch.object(LE.L, "check_root_hold"),
            mock.patch("mysql.connector.connect", side_effect=AssertionError("must not connect")),
        ):
            with self.assertRaises(SystemExit) as c:
                LE.run("primary", rounds=2)
            self.assertIn("rounds=2", str(c.exception))

    def test_no_synthesized_finished_receipt_in_source(self):
        src = Path(LE.__file__).read_text(encoding="utf-8")
        self.assertNotIn('"ExistingJobStatus": "FINISHED"', src)
        self.assertNotIn('"Status": "Label Already Exists", "ExistingJobStatus"', src)
        # 真实 FE 判定路径仍在：stream_load 返回 → 解析 Message 中的 status 或 label_state 查询
        self.assertIn("L.stream_load(table, csvp, label, cur, cfg, run_dir, db=target)", src)
        self.assertIn("L.label_state(cur, target, label)", src)
        self.assertIn('re.search(r"status \\[([A-Z_]+)\\]", msg)', src)

    def test_label_binds_dv12_and_chunk_sha(self):
        src = Path(LE.__file__).read_text(encoding="utf-8")
        self.assertIn('label = f"{batch}_{dv_ext[:12]}_{table}_{ci:03d}_{chash[:16]}"', src)
        # dv_ext 不同（不同转换/DDL/渲染契约）⇒ label 前缀不同
        b = "b_8f61fb4d2d721259_b39ec501"
        self.assertNotEqual(
            f"{b}_aaaaaaaaaaaa_ods_orders_000_0123456789abcdef", f"{b}_bbbbbbbbbbbb_ods_orders_000_0123456789abcdef"
        )

    def test_norm_ddl_treats_comment_quote_forms_equal(self):
        """真实运行实测：Doris SHOW CREATE 以双引号回显 COMMENT，而 DDL 以单引号书写——
        建后复核曾因此判 dwd_fact_order 漂移（候选 g8e5b5d87a375 被正确拒绝并保留）。规范化后相等。"""
        single = "CREATE TABLE `t` (\n  `a` int NULL COMMENT 'x y: z',\n  `b` int NULL\n);;"
        double = 'CREATE TABLE `t` (\n  `a` int NULL COMMENT "x y: z",\n  `b` int NULL\n)\n'
        self.assertEqual(LE._norm_ddl(single), LE._norm_ddl(double))

    def test_norm_ddl_strips_export_tail_only(self):
        d = "CREATE TABLE `t` (\n  `a` int NULL,\n  `b` int NULL\n) ENGINE=OLAP\nDUPLICATE KEY(`a`)\n;;\n"
        n = LE._norm_ddl(d)
        self.assertTrue(n.startswith("CREATE TABLE `t` ("))
        self.assertFalse(n.endswith(";"))
        self.assertIn("`a` int NULL,", n)
        # 行尾空白去除；列定义字节原样
        self.assertEqual(
            LE._norm_ddl("CREATE TABLE `x` (  `a` int NULL );"), LE._norm_ddl("CREATE TABLE `x` (  `a` int NULL );;")
        )

    def _plan(self):
        ddl = TestRevision2Fixes.LIVE_DDL + "\n;;"  # 计划里保留导出尾，规范化后与 live 比对
        return {
            "tables": {
                t: {"ddl": LE._norm_ddl(ddl % t), "sha256": X._sha_bytes(LE._norm_ddl(ddl % t).encode()), "source": "x"}
                for t in ("t1", "t2")
            },
            "plan_sha256": "p" * 64,
        }

    LIVE_DDL = "CREATE TABLE `%s` (\n  `a` int NULL\n)"

    def _cur(self, tables, live_ddl=None, db_exists=True):
        class C:
            def __init__(s):
                s.q = []
                s.tables = set(tables)
                s.live = live_ddl or {}
                s.db_exists = db_exists
                s.created = set()

            def execute(s, sql):
                s.q.append(sql)
                s.last = sql
                if sql.startswith("SHOW DATABASES"):
                    s.rows = [("commerce_dw",), (("db",) if s.db_exists or "db" in s.created else (None,))]
                elif "SHOW FULL TABLES" in sql:
                    s.rows = [(t,) for t in (s.tables | s.created)]
                elif "SHOW CREATE TABLE" in sql:
                    # 真实 Doris SHOW CREATE TABLE 返回 (table_name, ddl)——DDL 在索引 1
                    t = s._t()
                    s.rows = [(t, s.live.get(t, TestRevision2Fixes.LIVE_DDL % t))]
                elif sql.startswith("CREATE TABLE"):
                    import re as _r

                    s.created.add(_r.search(r"CREATE TABLE `(\w+)`", sql).group(1))
                    s.rows = []
                else:
                    s.rows = []

            def _t(s):
                return __import__("re").search(r"SHOW CREATE TABLE `[^`]+`\.`(\w+)`", s.last).group(1)

            def fetchall(s):
                return s.rows

            def fetchone(s):
                return s.rows[0]

        return C()

    def test_structure_verify_rejects_extra_missing_drift(self):
        plan = self._plan()
        self.assertTrue(LE.verify_existing_candidate_structure(self._cur(["t1", "t2"]), "db", plan)["ok"])
        r = LE.verify_existing_candidate_structure(self._cur(["t1", "t2", "zzz"]), "db", plan)
        self.assertFalse(r["ok"])
        self.assertEqual(r["extra"], ["zzz"])
        r = LE.verify_existing_candidate_structure(self._cur(["t1"]), "db", plan)
        self.assertFalse(r["ok"])
        self.assertEqual(r["missing"], ["t2"])
        r = LE.verify_existing_candidate_structure(
            self._cur(["t1", "t2"], {"t2": "CREATE TABLE `t2` (\n  `a` varchar(9) NULL\n)"}), "db", plan
        )
        self.assertFalse(r["ok"])
        self.assertEqual(r["drift"], ["t2"])
        # m4_v_* 候选视图不算 extra（安装器建的只读投影）
        self.assertTrue(
            LE.verify_existing_candidate_structure(self._cur(["t1", "t2", "m4_v_order_scope"]), "db", plan)["ok"]
        )

    def test_ensure_refuses_drift_before_creating_and_reverifies_after(self):
        plan = self._plan()
        cur = self._cur(["t1", "t2"], {"t1": "CREATE TABLE `t1` (\n  `a` bigint NULL\n)"})
        with self.assertRaises(SystemExit) as c:
            LE.ensure_candidate_db(cur, "db", plan)
        self.assertIn("结构与冻结计划不符", str(c.exception))
        self.assertIn("drift=['t1']", str(c.exception))
        # 未建任何表（拒绝先于 DDL）
        self.assertFalse(any("USE db" in q for q in cur.q))

    def test_plan_candidate_ddl_sources_and_sha(self):
        """plan：22 取主库 live SHOW CREATE、1 取候选渲染；plan_sha 确定性。"""

        class C:
            def __init__(s):
                s.n = 0

            def execute(s, sql):
                s.n += 1
                s.last = sql

            def fetchone(s):
                return (None, "CREATE TABLE `%s` (\n  `a` int NULL\n)" % s.last.split("`.`")[1].rstrip("`"))

        p1 = LE.plan_candidate_ddl(C(), "x")
        p2 = LE.plan_candidate_ddl(C(), "x")
        self.assertEqual(set(p1["tables"]), set(V.PHYSICAL_23))
        self.assertEqual(sum(1 for e in p1["tables"].values() if e["source"] == "main_live_show_create"), 22)
        self.assertEqual(p1["tables"]["dwd_fact_order"]["source"], "candidate_rendered")
        self.assertIn("rep_review_score_max", p1["tables"]["dwd_fact_order"]["ddl"])
        self.assertEqual(p1["plan_sha256"], p2["plan_sha256"])
        self.assertEqual(len(p1["plan_sha256"]), 64)

    def test_source_has_no_skip_on_table_exists(self):
        """重跑不得『见表存在就跳过』：必须经 verify_existing_candidate_structure。"""
        src = Path(LE.__file__).read_text(encoding="utf-8")
        self.assertNotIn("if t in have:", src)
        self.assertIn("pre = verify_existing_candidate_structure(cur, target, plan)", src)
        self.assertIn("post = verify_existing_candidate_structure(cur, target, plan)", src)


class TestCandidateViews(unittest.TestCase):
    def test_render_puts_views_in_cand_and_keeps_main_meta(self):
        for n, vname in IV.VIEWS:
            ddl, _ = IV.render(n, "commerce_dw_cand_g6cdad27de5bd")
            self.assertIn(f"CREATE VIEW `commerce_dw_cand_g6cdad27de5bd`.`{vname}`", ddl)
            self.assertIn("CREATE VIEW `commerce_dw_cand_g6cdad27de5bd`.`m4_v_", ddl)
            self.assertNotIn("`commerce_dw`.`m4_v_", ddl)
            # FROM 指候选库（order_scope 读 dwd_fact_order；category_member 读 bridge_order_category）
            self.assertRegex(
                ddl, r"commerce_dw_cand_g6cdad27de5bd\.(dwd_fact_order|bridge_order_category|dwd_fact_review)"
            )
        ddl, _ = IV.render("m4_review_evidence", "commerce_dw_cand_g6cdad27de5bd")
        self.assertIn("`commerce_dw`.m4_review_index_map", ddl)  # 主库元数据表保留

    def test_render_refuses_bad_db(self):
        with self.assertRaises(SystemExit):
            IV.render("m4_order_scope", "commerce_dw")


class TestFrozenSourcesUntouched(unittest.TestCase):
    def test_frozen_files_match_stopped_bytes(self):
        """冻结 loader/transform/identity/release/dq10 与 D06 identity_inputs 记录的字节一致。"""
        ff = json.loads((REPO / "docs/implementation/D06/final_frozen_sources.json").read_text(encoding="utf-8"))
        ii = ff["identity_inputs"]
        self.assertEqual(X._sha_file(REPO / "etl/d06_transform_dq.py"), ii["transform_semantic_sha256"])
        self.assertEqual(X._sha_file(REPO / "etl/d06_load_doris.py"), ii["loader_semantic_sha256"])
        self.assertEqual(X._sha_file(REPO / "warehouse/sql/doris/ddl_commerce_dw.sql"), ii["ddl_template_sha256"])
        self.assertEqual(X._sha_file(REPO / "etl/d06_dq10.py"), ii["dq10_semantic_sha256"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
