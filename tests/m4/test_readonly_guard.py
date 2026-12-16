# -*- coding: utf-8 -*-
"""M4-02 离线回归：sql_guard M4 白名单 + 渲染器参数校验（无 DB）。
运行：.venv python -m unittest tests.m4.test_readonly_guard"""
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services"))

from sql_guard import validate_sql, SqlGuardError  # noqa: E402
from m4_doris_client import M4_VIEWS, render_template, ClientRefused  # noqa: E402


class TestM4GuardWhitelist(unittest.TestCase):
    def test_01_template_files_parse_under_m4_whitelist(self):
        """全部统计/取证模板（渲染后）必须过 M4 白名单守卫。"""
        for name, params in (
            ("m4_stats_global_all.sql", None),
            ("m4_stats_delivered_valid.sql", None),
            ("m4_stats_m13_split.sql", None),
            ("m4_m15_global.sql", None),
            ("m4_m13_global.sql", None),
            ("m4_stats_by_month.sql", None),
            ("m4_stats_cohort.sql", {}),
            ("m4_stats_cohort.sql", {"CATEGORY_LIST": ["watches_gifts", "health_beauty"]}),
            ("m4_stats_cohort.sql", {"PURCHASE_YM": "2018-06"}),
            ("m4_stats_cohort.sql", {"STATE_LIST": ["SP"]}),
            ("m4_stats_cohort.sql", {"WINDOW_START": "2018-06-01", "WINDOW_END": "2018-09-01"}),
            ("m4_review_evidence_by_order.sql",
             {"ORDER_KEYS": ["73fc7af87114b39712e6da79b0a377eb"]}),
        ):
            sql = render_template(name, params)
            r = validate_sql(sql, allowed_views=M4_VIEWS, app_db="commerce_dw")
            self.assertTrue(r.ok, name)
            refs = {x.split(".")[-1] for x in r.referenced_views}
            self.assertTrue(refs and refs.issubset(M4_VIEWS), f"{name}: {refs}")

    def test_02_base_table_referenced_rejected(self):
        with self.assertRaises(SqlGuardError):
            validate_sql("SELECT COUNT(*) FROM commerce_dw.dwd_fact_order",
                         allowed_views=M4_VIEWS, app_db="commerce_dw")

    def test_03_d7_view_referenced_rejected_under_m4_whitelist(self):
        with self.assertRaises(SqlGuardError):
            validate_sql("SELECT COUNT(*) FROM commerce_dw.dws_sales_monthly",
                         allowed_views=M4_VIEWS, app_db="commerce_dw")

    def test_04_candidate_db_rejected(self):
        with self.assertRaises(SqlGuardError):
            validate_sql(
                "SELECT COUNT(*) FROM commerce_dw_cand_x.m4_v_order_scope",
                allowed_views=M4_VIEWS, app_db="commerce_dw")

    def test_05_ddl_dml_rejected(self):
        for sql in ("CREATE TABLE commerce_dw.t (x int)",
                    "INSERT INTO commerce_dw.m4_review_index_map VALUES ('x')",
                    "DROP VIEW commerce_dw.m4_v_order_scope"):
            with self.assertRaises(SqlGuardError):
                validate_sql(sql, allowed_views=M4_VIEWS, app_db="commerce_dw")

    def test_06_multi_statement_rejected(self):
        with self.assertRaises(SqlGuardError):
            validate_sql("SELECT 1; SELECT 2", allowed_views=M4_VIEWS, app_db="commerce_dw")

    def test_07_renderer_param_validation(self):
        with self.assertRaises(ClientRefused):
            render_template("m4_stats_cohort.sql", {"CATEGORY_LIST": ["BadCat; DROP"]})
        with self.assertRaises(ClientRefused):
            render_template("m4_stats_cohort.sql", {"PURCHASE_YM": "2018-13"})
        with self.assertRaises(ClientRefused):
            render_template("m4_stats_cohort.sql", {"STATE_LIST": ["sp"]})
        with self.assertRaises(ClientRefused):
            render_template("m4_stats_cohort.sql", {"UNKNOWN_SLOT": "x"})
        with self.assertRaises(ClientRefused):
            render_template("m4_review_evidence_by_order.sql", {"ORDER_KEYS": ["short"]})
        # 未填充槽位拒绝
        tpl = (REPO / "services/sql/m4_stats_cohort.sql").read_text(encoding="utf-8")
        self.assertIn("{CATEGORY_EXISTS_CLAUSE}", tpl)

    def test_08_multicategory_single_exists_no_join_fanout(self):
        sql = render_template("m4_stats_cohort.sql",
                              {"CATEGORY_LIST": ["watches_gifts", "health_beauty"]})
        self.assertIn("EXISTS (SELECT 1 FROM commerce_dw.m4_v_category_member", sql)
        self.assertNotIn("JOIN commerce_dw.bridge_order_category", sql)
        self.assertNotIn("JOIN m4_v_category_member", sql)

    def test_09_representative_score_not_max(self):
        """M16 计分沿 D04 代表评分列；模板不得使用 MAX(score)/MAX(rep_review…。"""
        for name in ("m4_stats_global_all.sql", "m4_stats_delivered_valid.sql",
                     "m4_stats_cohort.sql", "m4_stats_m13_split.sql", "m4_stats_by_month.sql"):
            t = (REPO / "services/sql" / name).read_text(encoding="utf-8")
            self.assertNotIn("MAX(", t, name)
            self.assertIn("rep_review_score_d04", t, name)
        scope = (REPO / "services/sql/m4_order_scope.sql").read_text(encoding="utf-8")
        self.assertIn("ROW_NUMBER() OVER", scope)
        self.assertIn("score_valid = 1", scope)
        self.assertIn("review_answer_timestamp DESC, review_key DESC", scope)


if __name__ == "__main__":
    unittest.main()
