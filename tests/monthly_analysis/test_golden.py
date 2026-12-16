# -*- coding: utf-8 -*-
"""D07 受控经营金标 + 治理/安全边界回归（真实 Doris 只读链）。

期望值纪律（root 派发）：
- 业务金标期望 = 已批工件（docs/implementation/D06/d06_results.json——D06-review-2 逐项独立
  复算通过；docs/implementation/D04/monthly_coverage_status.json——D04 批准逐月状态），
  绝不由被测模板生成；比较含 Decimal 定点、计数、NULL、版本与排除说明。
- 治理/安全拒绝 = 真实客户端路径（Temp 状态副本/依赖注入；真实 gate/pointer 零改动）。
- 模板测试与模型理解测试分列：本文件全部为固定模板+治理测试（model_invoked=False）。

运行：.venv/Scripts/python.exe -X utf8 tests/monthly_analysis/test_golden.py
"""
import json
import shutil
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services"))
sys.path.insert(0, str(REPO / "etl"))

import doris_client  # noqa: E402
from doris_client import ClientRefused, VersionDrift  # noqa: E402
from monthly_analysis import (MonthlyAnalyzer, QUESTION_CATALOG,  # noqa: E402
                              SCOPE_NOTES, SQL_CATEGORY_TOTALS, SQL_MONTH_PAIR)

D06 = REPO / "docs/implementation/D06"
APPROVED = json.loads((D06 / "d06_results.json").read_text(encoding="utf-8"))
MC = APPROVED["reconciliation"]["metric_checks"]
M01M = MC["m01_monthly_goods_revenue_delivered_brl"]["actual"]
M10 = MC["m10_sales_mom_pct_goods_revenue"]["actual"]
M02 = MC["m02_valid_delivered_orders"]["actual"]["value"]
M04_ORACLE = MC["m04_avg_order_value_delivered_brl"]["expected"]["value"]
M01_TOTAL = MC["m01_goods_revenue_delivered_brl"]["actual"]["value"]
M13 = MC["m13_delivery_late_rate_naturaldays"]["actual"]
DQ03 = APPROVED["dq"]["DQ03_amount_cent_conservation_full_and_delivered_symmetric"]["detail"]
ORACLE_SNAPSHOT = REPO / "docs/implementation/D07/independent_oracles/oracles.json"
ORA = json.loads(ORACLE_SNAPSHOT.read_text(encoding="utf-8"))

AN = MonthlyAnalyzer()


def dec(s) -> Decimal:
    return Decimal(str(s))


def rows_of(res, i=0):
    return res.executions[i]["rows"]


def col_ix(res, name, i=0):
    return res.executions[i]["columns"].index(name)


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = {}
        for k in QUESTION_CATALOG:
            cls.results[k] = AN.answer(k)

    def _r(self, key):
        return self.results[key]


class TestBusinessGoldens(_Base):
    """≥10 受控经营金标：期望值全部来自已批工件；100% 通过才放行。"""

    def test_G01_compare_2018_06_07_pair(self):
        """G01 示例问题：可比观察月对金额/环比/可比标志/版本/排除说明。"""
        res = self._r("compare_2018_06_07")
        rows = rows_of(res)
        self.assertEqual(len(rows), 2)
        ix = {c: col_ix(res, c) for c in res.executions[0]["columns"]}
        by_ym = {r[ix["ym"]]: r for r in rows}
        for ym in ("2018-06", "2018-07"):
            self.assertEqual(dec(by_ym[ym][ix["revenue"]]), dec(M01M[ym]["revenue"]),
                             f"{ym} revenue vs approved m01_monthly")
            self.assertEqual(int(by_ym[ym][ix["orders"]]), int(M01M[ym]["orders"]))
            self.assertEqual(int(by_ym[ym][ix["comparable"]]), 1)
            got = dec(by_ym[ym][ix["mom_pct"]]).quantize(Decimal("0.0001"))
            want = dec(M10["rows"][ym]["mom_pct"]).quantize(Decimal("0.0001"))
            self.assertEqual(got, want, f"{ym} mom 4dp vs approved m10")
            self.assertEqual(by_ym[ym][ix["coverage_status"]], "full_in_sample")
        self.assertEqual(res.versions["before"]["active_data_version"],
                         res.versions["after"]["active_data_version"])
        self.assertIn(SCOPE_NOTES["m10_policy"], res.exclusions)
        self.assertIn(SCOPE_NOTES["category_monthly"], res.exclusions)
        self.assertEqual(res.model_invoked, False)
        self.assertTrue(res.call_chain)

    def test_G02_2018_08_tail_amount_preserved_mom_null(self):
        """G02 不完整月边界：金额保留、环比 NULL、不可比。"""
        res = self._r("why_2018_08_not_comparable")
        rows = rows_of(res)
        ix = {c: col_ix(res, c) for c in res.executions[0]["columns"]}
        r08 = {r[ix["ym"]]: r for r in rows}.get("2018-08")
        self.assertIsNotNone(r08)
        self.assertEqual(dec(r08[ix["revenue"]]), dec("838576.64"))
        self.assertIsNone(r08[ix["mom_pct"]])
        self.assertEqual(int(r08[ix["comparable"]]), 0)
        self.assertEqual(r08[ix["coverage_status"]], "tail_coverage_unverified")
        self.assertEqual(M10["rows"]["2018-08"]["mom_pct"], None)

    def test_G03_month_overview_2018_06_aov_raw(self):
        """G03 单月概况：金额/订单/原始客单价（视图 raw=revenue/orders）+注册精度说明。"""
        res = self._r("month_overview_2018_06")
        row = rows_of(res)[0]
        ix = {c: col_ix(res, c) for c in res.executions[0]["columns"]}
        self.assertEqual(dec(row[ix["revenue"]]), dec(M01M["2018-06"]["revenue"]))
        self.assertEqual(int(row[ix["orders"]]), 6099)
        aov = dec(row[ix["avg_order_value"]])
        exact = dec(row[ix["revenue"]]) / dec(row[ix["orders"]])
        self.assertEqual(aov, exact.quantize(Decimal("0.0000000001")))
        self.assertEqual(dec("137.041586"), dec(M04_ORACLE))
        self.assertIn(SCOPE_NOTES["avg_order_value_raw"], res.exclusions)

    def test_G04_late_rate_month_vs_approved_total(self):
        """G04 配送超时：月行存在 + 23 月聚合 late/base 与已批 m13 全等。"""
        res = self._r("late_rate_2017_11")
        row = rows_of(res)[0]
        ix = {c: col_ix(res, c) for c in res.executions[0]["columns"]}
        self.assertGreater(int(row[ix["base_orders"]]), 0)
        allm = AN.answer("late_rate_month") if False else None
        # 聚合核对：直接以受控模板同源 SQL 汇总（真实执行）比对已批 m13
        agg = doris_client.execute_approved(
            "SELECT COUNT(*) n, SUM(late_orders) l, SUM(base_orders) b "
            "FROM commerce_dw.dws_logistics_monthly LIMIT 2")
        cols = agg.columns
        r = agg.rows[0]
        self.assertEqual(int(r[cols.index("l")]), int(M13["late"]))
        self.assertEqual(int(r[cols.index("b")]), int(M13["base"]))
        self.assertEqual(int(r[cols.index("n")]), 23)
        self.assertIn(SCOPE_NOTES["excluded_8"], res.exclusions)

    def test_G05_category_top10_delivered_m11(self):
        """G05 品类贡献（M11 delivered 口径）：Top1 自洽 + 全期合计=已批 m01 13221498.11 +
        UNKNOWN=oracle 170726.63；旧全状态 13591643.70 仅为不同诊断范围事实。"""
        res = self._r("category_top10")
        top = rows_of(res)[0]
        ix = {c: col_ix(res, c) for c in res.executions[0]["columns"]}
        amounts = [dec(r[ix["amount"]]) for r in rows_of(res)]
        self.assertNotIn("ads_v_category_ranking", res.executions[0]["sql"])  # 不得借旧全状态诊断
        top1 = max(zip(amounts, rows_of(res)))[1]
        self.assertEqual(top[ix["category"]], top1[ix["category"]])
        tot = doris_client.execute_approved(
            "SELECT COUNT(DISTINCT category) n_categories, ROUND(SUM(amount), 2) total, "
            "ROUND(SUM(CASE WHEN category = 'UNKNOWN' THEN amount ELSE 0 END), 2) unknown_amount "
            "FROM commerce_dw.ads_v_category_monthly_d07 LIMIT 2")
        tc = tot.columns
        tr = tot.rows[0]
        self.assertEqual(dec(tr[tc.index("total")]), dec(M01_TOTAL))
        self.assertEqual(dec(tr[tc.index("unknown_amount")]),
                         dec(ORA["cases"]["C13_unknown_and_untranslated_full"]["unknown_full_cent"]))
        self.assertTrue(70 <= int(tr[tc.index("n_categories")]) <= 80)

    def test_G06_grain_orders_vs_logistics_view(self):
        """G06 粒度纪律：物流视图行序=订单粒度无放大；与 m02/m13 base 差异有说明。"""
        res = self._r("grain_orders_vs_logistics_view")
        row = rows_of(res)[0]
        ix = {c: col_ix(res, c) for c in res.executions[0]["columns"]}
        view_rows = int(row[ix["view_rows"]])
        distinct = int(row[ix["distinct_orders"]])
        self.assertEqual(view_rows, distinct)  # 订单粒度：无连接放大
        self.assertNotEqual(view_rows, int(M02))  # 96476 != 96478（口径不同，显式说明）
        self.assertIn(SCOPE_NOTES["grain_orders"], res.exclusions)
        self.assertIn(SCOPE_NOTES["excluded_8"], res.exclusions)

    def test_G07_sparse_month_2016_09(self):
        """G07 稀疏月：金额如实保留、可比=0、状态=sparse、环比 NULL。"""
        res = self._r("sparse_month_2016_09")
        row = rows_of(res)[0]
        ix = {c: col_ix(res, c) for c in res.executions[0]["columns"]}
        self.assertEqual(dec(row[ix["revenue"]]), dec(M01M["2016-09"]["revenue"]))
        self.assertEqual(row[ix["coverage_status"]], "sparse")
        self.assertEqual(int(row[ix["comparable"]]), 0)
        self.assertIsNone(row[ix["m10_mom_pct"]])

    def test_G08_missing_month_2016_11(self):
        """G08 缺月边界：2016-11 无月行（2016-10→11 环比不可算、无跳月补位）。"""
        res = self._r("missing_month_2016_11_mom")
        rows = rows_of(res)
        ixs = res.executions[0]["columns"]
        yms = {r[ixs.index("ym")] for r in rows}
        self.assertIn("2016-10", yms)
        self.assertNotIn("2016-11", yms)
        self.assertEqual(M10["rows"]["2016-10"]["mom_pct"], None)
        self.assertIn(SCOPE_NOTES["m10_policy"], res.exclusions)

    def test_G09_untranslated_and_unknown(self):
        """G09 缺失/未知类别（M11 投影）：UNKNOWN(flag=-1) + 2 个未翻译 PT 原名(flag=0)。"""
        res = self._r("untranslated_and_unknown")
        rows = rows_of(res)
        cols = res.executions[0]["columns"]
        self.assertNotIn("ads_v_category_ranking", res.executions[0]["sql"])
        got = {r[cols.index("category")]: int(r[cols.index("translated_flag")]) for r in rows}
        self.assertEqual(got.get("UNKNOWN"), -1)
        self.assertEqual(got.get("pc_gamer"), 0)
        self.assertEqual(got.get("portateis_cozinha_e_preparadores_de_alimentos"), 0)
        self.assertEqual(len(rows), 3)
        self.assertIn(SCOPE_NOTES["untranslated"], res.exclusions)

    def test_G10_compare_2018_05_06(self):
        """G10 第二可比月对：2018-06 环比 -0.1243（4dp）与已批 m10 全等。"""
        res = self._r("compare_2018_05_06")
        rows = rows_of(res)
        ix = {c: col_ix(res, c) for c in res.executions[0]["columns"]}
        by_ym = {r[ix["ym"]]: r for r in rows}
        for ym in ("2018-05", "2018-06"):
            self.assertEqual(dec(by_ym[ym][ix["revenue"]]), dec(M01M[ym]["revenue"]))
            got = dec(by_ym[ym][ix["mom_pct"]]).quantize(Decimal("0.0001"))
            want = dec(M10["rows"][ym]["mom_pct"]).quantize(Decimal("0.0001"))
            self.assertEqual(got, want)
        self.assertIn("2018-06", M10["chain"])  # 已批可比链（18 个月）含该对

    def test_G11_all_controlled_questions_have_evidence_shape(self):
        """G11 全目录证据形态：SQL/版本/指标/排除说明/调用链/模型未参与；诊断意图不映射指标。"""
        for key, res in self.results.items():
            with self.subTest(key=key):
                self.assertTrue(res.executions and all(e["sql"] for e in res.executions))
                self.assertTrue(res.versions["before"]["active_data_version"])
                self.assertTrue(res.exclusions)
                self.assertFalse(res.model_invoked)
                self.assertEqual(res.versions["before"]["pointer_sha256"],
                                 res.versions["after"]["pointer_sha256"])
                if key == "category_ranking_diagnostic":
                    self.assertEqual(res.metrics_used, [])  # 诊断口径不映射 M11
                else:
                    self.assertTrue(res.metrics_used)

    def test_G12_m11_mapping_integrity(self):
        """G12 误标回归：凡 metrics_used 含 m11 的意图，SQL 必须用 delivered 投影、
        绝不引用 ads_v_category_ranking；注册表 M11 端点=新投影。"""
        from monthly_analysis import METRIC_BY_INTENT
        m11_intents = [i for i, ms in METRIC_BY_INTENT.items()
                       if "m11_category_sales_contribution" in ms]
        self.assertTrue(m11_intents)
        met = json.loads((REPO / "knowledge/generated/d07/d07_metrics_registry.json")
                         .read_text(encoding="utf-8"))
        m11 = next(m for m in met["metrics"]
                   if m["metric_id"] == "m11_category_sales_contribution")
        self.assertEqual(m11["d07_view_mapping"]["endpoint"], "ads_v_category_monthly_d07")
        for intent in m11_intents:
            for key, q in QUESTION_CATALOG.items():
                if q["intent"] != intent:
                    continue
                res = self.results[key]
                for e in res.executions:
                    self.assertNotIn("ads_v_category_ranking", e["sql"],
                                     f"{key}: M11 意图不得引用全状态诊断视图")
                    if "category" in e["sql"]:
                        self.assertIn("ads_v_category_monthly_d07", e["sql"],
                                      f"{key}: 品类 SQL 必须走 delivered 投影")
        # schema registry：6 视图 + 角色标注
        sch = json.loads((REPO / "knowledge/generated/d07/d07_schema_registry.json")
                         .read_text(encoding="utf-8"))
        roles = {e["view"]: e.get("d07_role") for e in sch["entries"]}
        self.assertEqual(roles.get("ads_v_category_monthly_d07"),
                         "m11_delivered_projection_d07_owned")
        self.assertEqual(roles.get("ads_v_category_ranking"),
                         "diagnostic_allstatus_not_m11")


class TestGovernanceSecurity(unittest.TestCase):
    """治理/安全边界真实被拒（Temp 状态副本/依赖注入；真实 gate/pointer 零改动）。"""

    def _temp_state(self, mutate):
        tmp = Path(tempfile.mkdtemp(prefix="d07_state_"))
        for f in ("release_gate.json", "active_data_version.json", "release_journal.json"):
            shutil.copy(D06 / f, tmp / f)
        mutate(tmp)
        return tmp

    def test_S1_guard_blocks_nonwhitelist_before_db(self):
        with self.assertRaises(Exception) as cm:
            doris_client.execute_approved(
                "SELECT COUNT(*) FROM commerce_dw.dwd_fact_order LIMIT 1")
        self.assertIn(type(cm.exception).__name__, ("SqlGuardError",))

    def test_S2_guard_blocks_candidate_physical(self):
        with self.assertRaises(Exception) as cm:
            doris_client.execute_approved(
                "SELECT COUNT(*) FROM commerce_dw_cand_gb1bc516f5a49_r01.dws_sales_monthly_v1 LIMIT 1")
        self.assertIn(type(cm.exception).__name__, ("SqlGuardError",))

    def test_S3_gate_closed_refused(self):
        def mutate(tmp: Path):
            g = json.loads((tmp / "release_gate.json").read_text(encoding="utf-8"))
            g["gate_state"] = "closed"
            (tmp / "release_gate.json").write_text(json.dumps(g), encoding="utf-8")
        tmp = self._temp_state(mutate)
        with self.assertRaises(ClientRefused) as cm:
            doris_client.execute_approved(
                "SELECT ym FROM commerce_dw.dws_sales_monthly LIMIT 1", state_dir=tmp)
        # closed gate + active pointer = 状态矛盾 blocked（比 GATE_NOT_OPEN 更早 fail-closed）
        self.assertIn(cm.exception.code, ("GATE_NOT_OPEN", "RELEASE_STATE_BLOCKED"))
        shutil.rmtree(tmp, ignore_errors=True)

    def test_S4_journal_switching_refused(self):
        def mutate(tmp: Path):
            j = json.loads((tmp / "release_journal.json").read_text(encoding="utf-8"))
            j["state"] = "switching"
            (tmp / "release_journal.json").write_text(json.dumps(j), encoding="utf-8")
        tmp = self._temp_state(mutate)
        with self.assertRaises(ClientRefused) as cm:
            doris_client.execute_approved(
                "SELECT ym FROM commerce_dw.dws_sales_monthly LIMIT 1", state_dir=tmp)
        self.assertEqual(cm.exception.code, "RELEASE_STATE_BLOCKED")
        shutil.rmtree(tmp, ignore_errors=True)

    def test_S5_registry_version_mismatch_refused(self):
        tmp_reg = Path(tempfile.mkdtemp(prefix="d07_reg_"))
        sch = json.loads((REPO / "knowledge/generated/d07/d07_schema_registry.json")
                         .read_text(encoding="utf-8"))
        sch["data_version"] = "0" * 64
        (tmp_reg / "d07_schema_registry.json").write_text(
            json.dumps(sch, ensure_ascii=False), encoding="utf-8")
        shutil.copy(REPO / "knowledge/generated/d07/d07_metrics_registry.json",
                    tmp_reg / "d07_metrics_registry.json")
        with self.assertRaises(ClientRefused) as cm:
            doris_client.execute_approved(
                "SELECT ym FROM commerce_dw.dws_sales_monthly LIMIT 1", registry_dir=tmp_reg)
        self.assertEqual(cm.exception.code, "SCHEMA_VERSION_MISMATCH")
        shutil.rmtree(tmp_reg, ignore_errors=True)

    def test_S6_metrics_config_drift_refused(self):
        tmp_reg = Path(tempfile.mkdtemp(prefix="d07_reg_"))
        shutil.copy(REPO / "knowledge/generated/d07/d07_schema_registry.json",
                    tmp_reg / "d07_schema_registry.json")
        met = json.loads((REPO / "knowledge/generated/d07/d07_metrics_registry.json")
                         .read_text(encoding="utf-8"))
        met["metrics_config_sha256"] = "f" * 64
        (tmp_reg / "d07_metrics_registry.json").write_text(
            json.dumps(met, ensure_ascii=False), encoding="utf-8")
        with self.assertRaises(ClientRefused) as cm:
            doris_client.execute_approved(
                "SELECT ym FROM commerce_dw.dws_sales_monthly LIMIT 1", registry_dir=tmp_reg)
        self.assertEqual(cm.exception.code, "METRICS_CONFIG_MISMATCH")
        shutil.rmtree(tmp_reg, ignore_errors=True)

    def test_S7_version_drift_mid_query_discards_results(self):
        """查询前后发布状态变化 → VersionDrift，结果永不输出（防混版本）。"""
        s1 = doris_client.snapshot_versions()
        changed = doris_client.VersionSnapshot(**{**s1.as_dict(), "pointer_sha256": "changed"})
        reg_stub = {"schema": {}, "metrics": {}, "snapshot": s1}
        with mock.patch.object(doris_client, "load_registries", return_value=reg_stub), \
             mock.patch.object(doris_client, "snapshot_versions", return_value=changed):
            # before=load_registries.stub(s1)；after=snapshot_versions()=changed → 漂移
            with self.assertRaises(VersionDrift):
                doris_client.execute_approved(
                    "SELECT ym FROM commerce_dw.dws_sales_monthly LIMIT 1")

    def test_S7b_no_drift_passes_same_state(self):
        """同状态下查询正常返回（漂移检测不误伤）。"""
        r = doris_client.execute_approved(
            "SELECT COUNT(*) AS n FROM commerce_dw.dws_logistics_monthly LIMIT 1")
        self.assertEqual(r.rows[0][0], 23)

    def test_S8_bad_param_ym_refused(self):
        from monthly_analysis import _ym
        with self.assertRaises(ClientRefused):
            _ym("2021-13")
        with self.assertRaises(ClientRefused):
            _ym("2021-06; DROP TABLE x")
        with self.assertRaises(ClientRefused):
            QUESTION_CATALOG and self._bad_question()

    def _bad_question(self):
        AN.answer("__not_a_question__")

    def test_S8b_unknown_question_refused(self):
        with self.assertRaises(ClientRefused) as cm:
            AN.answer("__not_a_question__")
        self.assertEqual(cm.exception.code, "QUESTION_NOT_IN_CATALOG")

    def test_S10_alternate_registry_path_traceability(self):
        """NB03 正向追溯：合法替代注册表路径（同版本语义、字节不同）——registry_used 必须记录
        本次实际加载路径/条目与该文件字节 hash（≠ 默认目录 hash），查询放行；验证未被绕过。"""
        import hashlib
        tmp_reg = Path(tempfile.mkdtemp(prefix="d07_reg_alt_"))
        try:
            for name in ("d07_schema_registry.json", "d07_metrics_registry.json"):
                obj = json.loads((REPO / "knowledge/generated/d07" / name)
                                 .read_text(encoding="utf-8"))
                (tmp_reg / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2),
                                            encoding="utf-8")
            r = doris_client.execute_approved(
                "SELECT COUNT(*) AS n FROM commerce_dw.dws_logistics_monthly LIMIT 2",
                registry_dir=tmp_reg)
            ru = r.registry_used
            self.assertEqual(ru["registry_dir_used"], str(tmp_reg))
            self.assertEqual(ru["registry_paths"]["schema"],
                             str(tmp_reg / "d07_schema_registry.json"))
            default_sha = hashlib.sha256(
                (REPO / "knowledge/generated/d07/d07_schema_registry.json").read_bytes()).hexdigest()
            self.assertNotEqual(ru["schema_registry_sha256"], default_sha)
            self.assertEqual(ru["schema_registry_sha256"],
                             hashlib.sha256((tmp_reg / "d07_schema_registry.json")
                                            .read_bytes()).hexdigest())
            self.assertTrue(ru["schema_entries"] and ru["metric_entries"])
            self.assertIn("ads_v_category_monthly_d07",
                          [e["view"] for e in ru["schema_entries"]])
        finally:
            shutil.rmtree(tmp_reg, ignore_errors=True)

    def test_S9_app_grant_denials_live(self):
        """真实授权收窄后的探针证据必须存在且 all_match（6 视图 SELECT 放行；
        写/DDL/基表/候选库拒绝）。5 视图阶段旧证据已 superseded 归档 history/。"""
        p = json.loads((REPO / "docs/implementation/D07/d07_ads_view_install.json")
                       .read_text(encoding="utf-8"))
        self.assertTrue(p["all_match"])
        # 6 视图 SELECT + 1 元数据面（SHOW FULL COLUMNS）= 7 allowed
        self.assertEqual(len([x for x in p["probes"] if x["expect"] == "allowed"]), 7)
        self.assertIn("write_insert_denied", [x["probe"] for x in p["probes"]
                                              if x["expect"] == "denied" and x["match"]])
        self.assertIn("ddl_create_denied", [x["probe"] for x in p["probes"]
                                            if x["expect"] == "denied" and x["match"]])
        self.assertIn("base_table_select_denied", [x["probe"] for x in p["probes"]
                                                   if x["expect"] == "denied" and x["match"]])
        self.assertIn("candidate_physical_denied", [x["probe"] for x in p["probes"]
                                                    if x["expect"] == "denied" and x["match"]])
        old = json.loads((REPO / "docs/implementation/D07/history/"
                          "readonly_grant_probes_5view_superseded.json")
                         .read_text(encoding="utf-8"))
        self.assertTrue(old["all_match"])  # 历史阶段证据保留可追溯


class TestIndependentOracleCross(unittest.TestCase):
    """独立源 oracle 交叉核对（root 派发：Temp/codex-collection-workflow/D07_independent_oracles，
    纯源计算与被测模板无关）。视图可消费子集逐 case 相等（金额分/4dp/coverage/可比链/全期 UNKNOWN）；
    不可消费 case（C11/C12 逐月品类、C16 源行级）记为端点边界，不冒称已核对。"""

    @classmethod
    def setUpClass(cls):
        cls.ora = json.loads(ORACLE_SNAPSHOT.read_text(encoding="utf-8"))
        cls.cs = cls.ora["cases"]
        cls.road = doris_client.execute_approved(
            "SELECT ym, revenue, orders, coverage_status, comparable, m10_mom_pct, "
            "avg_order_value FROM commerce_dw.ads_v_sales_overview ORDER BY ym LIMIT 40")
        cls.ix = {c: i for i, c in enumerate(cls.road.columns)}
        cls.by_ym = {r[cls.ix["ym"]]: r for r in cls.road.rows}
        cls.chain = doris_client.execute_approved(
            "SELECT ym FROM commerce_dw.dws_sales_monthly WHERE comparable = 1 "
            "ORDER BY ym LIMIT 40")
        cls.cat = doris_client.execute_approved(
            "SELECT ym, category, amount, share FROM commerce_dw.ads_v_category_monthly_d07 "
            "WHERE ym IN ('2018-06', '2018-07') ORDER BY ym, category LIMIT 200")
        cls.cix = {c: i for i, c in enumerate(cls.cat.columns)}
        cls.cat_rows = {}
        for r in cls.cat.rows:
            cls.cat_rows.setdefault(r[cls.cix["ym"]], []).append(r)

    def _check_month(self, case_key, ym):
        c = self.cs[case_key]
        r = self.by_ym.get(ym)
        self.assertIsNotNone(r, f"{ym} 月行存在")
        self.assertEqual(dec(r[self.ix["revenue"]]), dec(c["revenue_cent"]),
                         f"{ym} 金额分 vs oracle {case_key}")
        self.assertEqual(int(r[self.ix["orders"]]), int(c["valid_orders"]))
        aov = dec(r[self.ix["avg_order_value"]]).quantize(Decimal("0.01"))
        if "aov_cent" in c:
            self.assertEqual(str(aov), c["aov_cent"])
        if c.get("m10_mom_pct_4dp") is not None:
            got = dec(r[self.ix["m10_mom_pct"]]).quantize(Decimal("0.0001"))
            self.assertEqual(f"{got}", c["m10_mom_pct_4dp"], f"{ym} mom 4dp")
        else:
            self.assertIsNone(r[self.ix["m10_mom_pct"]])
        if "m10_comparable" in c:
            comp = r[self.ix["comparable"]]
            self.assertEqual(bool(int(comp)), bool(c["m10_comparable"]))
        if "coverage_status" in c:
            self.assertEqual(r[self.ix["coverage_status"]], c["coverage_status"])

    def test_X01_C01C02_comparable_pair(self):
        self._check_month("C01_june2018_headline", "2018-06")
        self._check_month("C02_july2018_headline", "2018-07")

    def test_X02_C03_tail_month(self):
        self._check_month("C03_aug2018_amount_retained_m10_null", "2018-08")

    def test_X03_C04C06_sparse_months(self):
        self._check_month("C04_first_valid_month_no_prev", "2016-09")
        self._check_month("C06_sparse_2016_10_tail", "2016-10")

    def test_X04_C05_missing_month_absent(self):
        c = self.cs["C05_zero_sales_month_2016_11"]
        self.assertFalse(c["monthly_row_exists"])
        self.assertNotIn("2016-11", self.by_ym)
        r12 = self.by_ym["2016-12"]
        self.assertIsNone(r12[self.ix["m10_mom_pct"]])

    def test_X05_C07_global_scalars(self):
        c = self.cs["C07_global_scalars"]
        agg = doris_client.execute_approved(
            "SELECT ROUND(SUM(revenue),2) m01, SUM(orders) m02 "
            "FROM commerce_dw.dws_sales_monthly LIMIT 2")
        cols = agg.columns
        r = agg.rows[0]
        self.assertEqual(str(r[cols.index("m01")]), c["m01_cent"])
        self.assertEqual(int(r[cols.index("m02")]), int(c["m02"]))

    def test_X06_C08_m13_totals(self):
        c = self.cs["C08_m13"]
        agg = doris_client.execute_approved(
            "SELECT SUM(late_orders) l, SUM(base_orders) b "
            "FROM commerce_dw.dws_logistics_monthly LIMIT 2")
        cols = agg.columns
        r = agg.rows[0]
        self.assertEqual(int(r[cols.index("l")]), int(c["late_orders"]))
        self.assertEqual(int(r[cols.index("b")]), int(c["base_orders"]))

    def test_X07_C13_full_period_delivered_positive(self):
        """（原不等断言已由 delivered 投影取代）C13 全期 UNKNOWN 与 PT 名存在性+flag 语义；
        全期正向核对（UNKNOWN=170726.63、总额=13221498.11）见 X13。"""
        c = self.cs["C13_unknown_and_untranslated_full"]
        q = doris_client.execute_approved(
            "SELECT category, translated_flag, ROUND(SUM(amount), 2) amount "
            "FROM commerce_dw.ads_v_category_monthly_d07 "
            "WHERE category IN ('UNKNOWN', 'pc_gamer', "
            "'portateis_cozinha_e_preparadores_de_alimentos') "
            "GROUP BY category, translated_flag LIMIT 5")
        cols = q.columns
        got = {r[cols.index("category")]: (dec(r[cols.index("amount")]),
                                           int(r[cols.index("translated_flag")])) for r in q.rows}
        self.assertEqual(got["UNKNOWN"][1], -1)
        self.assertEqual(got["UNKNOWN"][0], dec(c["unknown_full_cent"]))
        for name in c["untranslated_pt_names_flag0"]:
            self.assertIn(name, got)
            self.assertEqual(got[name][1], 0)

    def test_X08_C14_comparable_chain_18(self):
        c = self.cs["C14_m10_chain_18"]
        got = [r[0] for r in self.chain.rows]
        self.assertEqual(got, list(c["comparable_chain"]))

    def test_X09_C15_coverage_23_status(self):
        c = self.cs["C15_coverage_23_months"]
        self.assertEqual(len(self.by_ym), 23)
        for ym, meta in c.items():
            r = self.by_ym[ym]
            self.assertEqual(r[self.ix["coverage_status"]], meta["coverage_status"], ym)

    def test_X10_boundary_cases_documented(self):
        """不可由批准端点表达的 case 如实记录（不冒称已核对）：
        C09/C10（M15 代表评分/x01 全行均值——reviews 未由批准视图暴露，两粒度分列）、
        C16（源行级防放大基准）。C11/C12 已由 X11/X12 正向核对（delivered 投影）。"""
        for k in ("C09_m15_representative", "C10_x01_full_record",
                  "C16_antifanout_preagg_baseline"):
            self.assertIn(k, self.cs)

    def _check_month_categories(self, case_key, ym):
        c = self.cs[case_key]
        want = {x["category"]: (Decimal(x["cat_rev"]), Decimal(x["share"])) for x in c["rows"]}
        got = {}
        for r in self.cat_rows.get(ym, []):
            got[r[self.cix["category"]]] = (
                Decimal(r[self.cix["amount"]]),
                Decimal(r[self.cix["share"]]).quantize(Decimal("0.000001")))
        self.assertEqual(len(want), len(c["rows"]))
        self.assertEqual(sorted(got), sorted(want),
                         f"{ym} 月度品类键集合 vs oracle {case_key}")
        bad_amt = [k for k in want if got[k][0] != want[k][0]]
        bad_share = [k for k in want if got[k][1] != want[k][1]]
        self.assertEqual(bad_amt, [], f"{ym} 金额 vs oracle")
        self.assertEqual(bad_share, [], f"{ym} share 6dp vs oracle")
        return len(got)

    def test_X11_C11_june_categories_full_keyset(self):
        self.assertEqual(self._check_month_categories("C11_june2018_categories", "2018-06"), 65)

    def test_X12_C12_july_categories_full_keyset(self):
        self.assertEqual(self._check_month_categories("C12_july2018_categories", "2018-07"), 67)

    def test_X13_C13C07_full_period_delivered_m11(self):
        """全期 delivered M11 正向核对：UNKNOWN=170726.63、总额=13221498.11；
        旧全状态 13591643.70 保持为不同诊断范围事实（DQ03 full）。"""
        c13 = self.cs["C13_unknown_and_untranslated_full"]
        c07 = self.cs["C07_global_scalars"]
        q = doris_client.execute_approved(
            "SELECT ROUND(SUM(amount), 2) total, "
            "ROUND(SUM(CASE WHEN category = 'UNKNOWN' THEN amount ELSE 0 END), 2) unknown_amount "
            "FROM commerce_dw.ads_v_category_monthly_d07 LIMIT 2")
        cols = q.columns
        r = q.rows[0]
        self.assertEqual(str(r[cols.index("total")]), c07["m01_cent"])
        self.assertEqual(str(r[cols.index("unknown_amount")]), c13["unknown_full_cent"])
        self.assertNotEqual(dec(c07["m01_cent"]), dec(DQ03["full"][0]))  # 诊断范围 ≠ delivered 范围


if __name__ == "__main__":
    total = 0
    failed = 0
    failures = []
    for name, cls in sorted(dict(globals()).items()):
        if isinstance(cls, type) and issubclass(cls, unittest.TestCase):
            res = unittest.defaultTestLoader.loadTestsFromTestCase(cls)
            run = unittest.TextTestRunner(verbosity=0).run(res)
            total += run.testsRun
            f = len(run.failures) + len(run.errors)
            failed += f
            failures += [(str(t), (f_ or e_)) for t, f_, e_ in
                         ((str(test), tb, tb) for test, tb in
                          list(run.failures) + list(run.errors))]
    print({"total": total, "passed": total - failed, "failed": failed})
    sys.exit(1 if failed else 0)
