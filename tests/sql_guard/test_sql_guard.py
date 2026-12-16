# -*- coding: utf-8 -*-
"""D07 SQL Guard 隔离回归（零 DB/零网络；纯解析层）。

运行：.venv/Scripts/python.exe -X utf8 tests/sql_guard/test_sql_guard.py
覆盖：合法形态；多语句/Block；写/管理语句（含本机实测 SHOW=Show 节点形态）；INTO；
     表函数/匿名调用；占位符/会话参数；三段名/catalog；候选物理库/主库基表/系统库；
     大小写变体；裸名物理表；CTE 白名单穿透（体内非白名单表）；UNION 混入非白名单；
     递归 CTE（with_.recursive 显式 + 无关键字自引用）；LIMIT 缺失（require_readonly_select）；
     版本固定（模拟错误版本模块 fail-closed）；空/纯注释。
"""
import sys
import types
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services"))

import sql_guard
from sql_guard import SqlGuardError, require_readonly_select, validate_sql

V = "commerce_dw.dws_sales_monthly"
V2 = "commerce_dw.v_order_logistics"
RANK = "commerce_dw.ads_v_category_ranking"


class TestAllow(unittest.TestCase):
    def test_simple_select(self):
        r = validate_sql(f"SELECT ym, revenue FROM {V} WHERE comparable = 1 ORDER BY ym LIMIT 30")
        self.assertTrue(r.ok)
        self.assertEqual(r.referenced_views, ["commerce_dw.dws_sales_monthly"])
        self.assertTrue(r.has_limit)

    def test_cte_over_allowed_view(self):
        r = validate_sql(f"WITH m AS (SELECT ym, revenue FROM {V}) SELECT * FROM m LIMIT 5")
        self.assertTrue(r.ok)

    def test_union_all_allowed(self):
        r = validate_sql(f"SELECT order_id FROM {V2} LIMIT 1 UNION ALL SELECT order_id FROM {V2} LIMIT 1")
        self.assertTrue(r.ok)

    def test_derived_table_allowed(self):
        r = validate_sql(f"SELECT t.ym FROM (SELECT ym FROM {V} LIMIT 5) t LIMIT 5")
        self.assertTrue(r.ok)

    def test_trailing_semicolon_single(self):
        r = validate_sql(f"SELECT ym FROM {V} LIMIT 1 ;")
        self.assertTrue(r.ok)

    def test_paren_wrapped(self):
        r = validate_sql(f"(SELECT ym FROM {V} LIMIT 1)")
        self.assertTrue(r.ok)

    def test_scalar_funcs_modeled(self):
        r = validate_sql(
            f"SELECT ym, ROUND(SUM(revenue),2), COALESCE(NULLIF(mom_pct,0),0) "
            f"FROM {V} GROUP BY ym, revenue LIMIT 5")
        self.assertTrue(r.ok)


class TestReject(unittest.TestCase):
    def _rej(self, sql, code):
        with self.assertRaises(SqlGuardError) as cm:
            validate_sql(sql)
        self.assertEqual(cm.exception.code, code, str(cm.exception))

    def test_multi_statement(self):
        self._rej(f"SELECT 1; SELECT 2", "MULTI_STATEMENT")

    def test_multi_with_drop(self):
        self._rej(f"SELECT * FROM {V} LIMIT 1; DROP TABLE {V}", "MULTI_STATEMENT")

    def test_update_delete_insert(self):
        self._rej(f"UPDATE {V} SET revenue=0", "TOP_LEVEL_NOT_READONLY")
        self._rej(f"DELETE FROM {V}", "TOP_LEVEL_NOT_READONLY")
        self._rej("INSERT INTO commerce_dw.dws_sales_monthly VALUES (1)", "TOP_LEVEL_NOT_READONLY")

    def test_show_describe_use_set_kill(self):
        # 本机 30.37.0 实测：SHOW 解析为 Show 节点（非 Command）——必须显式拒绝
        self._rej("SHOW TABLES", "TOP_LEVEL_NOT_READONLY")
        self._rej("SHOW CREATE VIEW commerce_dw.dws_sales_monthly", "TOP_LEVEL_NOT_READONLY")
        self._rej("DESCRIBE commerce_dw.dws_sales_monthly", "TOP_LEVEL_NOT_READONLY")
        self._rej("USE commerce_dw", "TOP_LEVEL_NOT_READONLY")
        self._rej("SET @x=1", "TOP_LEVEL_NOT_READONLY")
        self._rej("KILL QUERY 1", "TOP_LEVEL_NOT_READONLY")

    def test_grant_call_command(self):
        self._rej("GRANT SELECT ON *.* TO u", "TOP_LEVEL_NOT_READONLY")
        self._rej("CALL some_proc()", "TOP_LEVEL_NOT_READONLY")

    def test_ddl(self):
        self._rej(f"CREATE TABLE t AS SELECT * FROM {V}", "TOP_LEVEL_NOT_READONLY")

    def test_into_outfile(self):
        # 本机实测：doris 方言 INTO OUTFILE 解析失败 → PARSE_FAILED（fail-closed）
        self._rej(f"SELECT * FROM {V} INTO OUTFILE 'x'", "PARSE_FAILED")

    def test_table_function(self):
        # 本机 30.37.0：未建模表函数回退为 Anonymous 节点（FORBIDDEN_NODE），显式 Table 函数为 TABLE_FUNCTION
        with self.assertRaises(SqlGuardError) as cm:
            validate_sql("SELECT * FROM ods_orders() LIMIT 1")
        self.assertIn(cm.exception.code, ("TABLE_FUNCTION", "FORBIDDEN_NODE"))

    def test_parameter_session_var(self):
        self._rej(f"SELECT @x FROM {V} LIMIT 1", "FORBIDDEN_NODE")

    def test_three_part_internal_catalog(self):
        self._rej("SELECT * FROM `internal`.`commerce_dw`.`dws_sales_monthly` LIMIT 1",
                  "THREE_PART_NAME")

    def test_candidate_physical_db(self):
        self._rej("SELECT COUNT(*) FROM commerce_dw_cand_gb1bc516f5a49_r01.dwd_fact_order LIMIT 1",
                  "NON_WHITELIST_DB")

    def test_main_db_base_table(self):
        self._rej("SELECT COUNT(*) FROM commerce_dw.dwd_fact_order LIMIT 1", "NON_WHITELIST_OBJECT")

    def test_system_objects(self):
        self._rej("SELECT * FROM information_schema.tables LIMIT 1", "NON_WHITELIST_DB")
        self._rej("SELECT * FROM mysql.user LIMIT 1", "NON_WHITELIST_DB")
        self._rej("SELECT * FROM __internal_schema.audit_log LIMIT 1", "NON_WHITELIST_DB")

    def test_case_variant(self):
        self._rej("SELECT * FROM COMMERCE_DW.DWS_SALES_MONTHLY LIMIT 1", "NON_WHITELIST_DB")

    def test_bare_table_name(self):
        self._rej("SELECT * FROM ods_orders LIMIT 1", "NON_WHITELIST_DB")

    def test_cte_body_non_whitelist(self):
        self._rej(
            "WITH x AS (SELECT order_id FROM commerce_dw.dwd_fact_order) "
            "SELECT * FROM x LIMIT 1", "NON_WHITELIST_OBJECT")

    def test_union_mixed(self):
        self._rej(
            f"SELECT ym FROM {V} LIMIT 1 UNION ALL SELECT table_name FROM "
            "information_schema.tables LIMIT 1", "NON_WHITELIST_DB")

    def test_recursive_cte_keyword(self):
        self._rej(
            "WITH RECURSIVE t AS (SELECT 1 UNION ALL SELECT 1 FROM t) SELECT * FROM t LIMIT 1",
            "RECURSIVE_CTE")

    def test_recursive_cte_self_reference_no_keyword(self):
        # 无 RECURSIVE 关键字自引用：本机实测解析为裸名物理表（NON_WHITELIST_DB）——同为拒绝，
        # 安全属性=拒绝（具体 reason code 依解析形态 RECURSIVE_CTE 或 NON_WHITELIST_DB）
        with self.assertRaises(SqlGuardError):
            validate_sql("WITH t AS (SELECT 1 FROM t) SELECT * FROM t LIMIT 1")

    def test_parse_failure(self):
        self._rej("SELECT FROM WHERE &&&", "PARSE_FAILED")

    def test_empty(self):
        self._rej("   ", "EMPTY_SQL")

    def test_limit_required_policy(self):
        with self.assertRaises(SqlGuardError) as cm:
            require_readonly_select(f"SELECT ym FROM {V}")
        self.assertEqual(cm.exception.code, "LIMIT_REQUIRED")

    # ---- NB01 定向回归（D07-review-1）：建模 UDTF 按真实继承 API（exp.UDTF）拒绝 ----

    def test_nb01_bare_unnest_rejected(self):
        """审查实测形态：UNNEST 落在内层 scope、无 exp.Table 来源，原先被接受。"""
        self._rej("SELECT * FROM UNNEST(ARRAY(1,2)) LIMIT 1", "FORBIDDEN_NODE")

    def test_nb01_unnest_mixed_with_approved_view_rejected(self):
        self._rej(
            "SELECT x.n FROM commerce_dw.dws_sales_monthly m, UNNEST(ARRAY(1,2)) AS x LIMIT 1",
            "FORBIDDEN_NODE")

    def test_nb01_unnest_inside_cte_rejected(self):
        self._rej("WITH t AS (SELECT 1 FROM UNNEST(ARRAY(1))) SELECT * FROM t LIMIT 1",
                  "FORBIDDEN_NODE")

    def test_nb01_lateral_udtf_rejected(self):
        # LATERAL FLATTEN：Lateral 节点显式拒绝（内含建模 UDTF Flatten 由继承检测覆盖）
        self._rej("SELECT * FROM LATERAL FLATTEN(input => ARRAY(1)) LIMIT 1", "FORBIDDEN_NODE")

    def test_nb01_zero_source_constant_query_rejected(self):
        # 语句必须至少引用一个批准视图（零来源构造兜底约束）
        self._rej("SELECT 1", "NO_APPROVED_REFERENCE")

    def test_nb01_window_and_cte_still_allowed(self):
        """正常窗口/聚合/CTE 不被 UDTF 检测误伤（已用模板形态）。"""
        r = validate_sql(
            f"SELECT ym, SUM(revenue) OVER (PARTITION BY ym) s, "
            f"CAST(orders AS DOUBLE) o FROM {V} WHERE comparable = 1 ORDER BY ym LIMIT 5")
        self.assertTrue(r.ok and r.referenced_views == ["commerce_dw.dws_sales_monthly"])
        r2 = validate_sql(f"WITH m AS (SELECT ym FROM {V}) SELECT ym FROM m LIMIT 5")
        self.assertTrue(r2.ok)


class TestVersionPin(unittest.TestCase):
    def test_pinned_version_mismatch_refused(self):
        """解析器版本漂移必须 fail-closed（静态调研结论不跨版本复用）。"""
        import importlib
        real = importlib.import_module("sqlglot")
        fake = types.ModuleType("sqlglot")
        fake.__version__ = "99.0.0"
        fake.parse = real.parse
        sys.modules["sqlglot"] = fake
        try:
            with self.assertRaises(SqlGuardError) as cm:
                validate_sql(f"SELECT 1 FROM {V} LIMIT 1")
            self.assertEqual(cm.exception.code, "SQLGUOT_VERSION_MISMATCH")
        finally:
            sys.modules["sqlglot"] = real


if __name__ == "__main__":
    total = 0
    failed = 0
    for name, cls in sorted(dict(globals()).items()):
        if isinstance(cls, type) and issubclass(cls, unittest.TestCase):
            res = unittest.defaultTestLoader.loadTestsFromTestCase(cls)
            run = unittest.TextTestRunner(verbosity=0).run(res)
            total += run.testsRun
            failed += len(run.failures) + len(run.errors)
    print({"total": total, "passed": total - failed, "failed": failed})
    sys.exit(1 if failed else 0)
