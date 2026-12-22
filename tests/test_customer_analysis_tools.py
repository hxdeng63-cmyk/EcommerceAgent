"""M6-B1 tests/test_customer_analysis_tools.py（新文件）— customer_cohort_retention、abc_category、abc_seller。

两层：
  * fixture（合成行/纯函数）：cohort 全历史首购、右截尾 NULL、累计复购 vs 月活、月份对齐、ABC unknown keep/exclude 守恒、拒绝码。
    合成行只验证性质，不冒充仓库真值。
  * real_sql（真实 DW，经 f92 只读工厂 + sql_guard；Doris 未就绪则 skip）：正向 + 独立手写 SQL 对账（bridge.item_amount 口径与
    粒度用非模板写法再证）+ 关键负向（零连接）。
不写任何文件；不启动子进程；不接触 8774/8772；不读私有 profile。
"""

from __future__ import annotations

import datetime as _dt
import sys
import unittest
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import analysis_surface as A  # noqa: E402

DB = "commerce_dw_cand_g514423729791"
AS_OF = "2018-12-01"
START = "2016-01-01"
COH_AS_OF = "2018-01-01"
COH_START, COH_END = "2017-01-01", "2017-04-01"

DORIS_UP = False
try:
    import commerce_metric_entry as ME

    DORIS_UP = bool(ME.readonly_factory().public_status().get("ready"))
except Exception:  # noqa: BLE001
    DORIS_UP = False


def _live_rows(sql: str):
    fac = ME.readonly_factory()
    conn = fac()
    try:
        cur = conn.cursor()
        A.guard(sql, DB)
        cur.execute(sql)
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r, strict=False)) for r in cur.fetchall()]
    finally:
        conn.close()


def _act(cm, k, n):
    return {"cohort_month": cm, "k": k, "n_active": n}


def _rep(cm, cust, k):
    return {"cohort_month": cm, "customer_unique_id": cust, "first_repeat_k": k}


# ======================================================================================
# Cohort：fixture 性质（草稿 COH-P2/P3/P4/P5 + 新增）
# ======================================================================================
class CohortRuleTests(unittest.TestCase):
    def test_first_purchase_is_full_history_not_window_truncated(self):
        """COH-P2：X 首购 2017-01、2017-03 复购；窗口 [2017-03, 2017-04) → X 不在 2017-03 cohort（cohort 由全历史首购决定）。"""
        act = [_act("2017-01-01", 0, 1), _act("2017-01-01", 2, 1), _act("2017-03-01", 0, 5)]
        rep = [_rep("2017-01-01", "X", 2)]
        B = A.build_cohorts(act, rep, "2017-03-01", "2017-04-01", 12, _dt.date(2018, 1, 1))
        self.assertEqual([r["cohort_month"] for r in B["rows"]], ["2017-03-01"])
        self.assertEqual(B["rows"][0]["cohort_size"], 5)
        self.assertEqual(B["outside"], {"2017-01-01": 1})  # 窗外 cohort 计数（不静默并入）
        self.assertEqual(B["n_customers_outside_window"], 1)
        self.assertEqual(B["total_sizes"], 6)

    def test_right_censoring_null_not_zero(self):
        """COH-P3：cohort 2017-01，as_of=2017-04-15 → k=0..2 完整；k=3 起 NULL（observable=False）。"""
        act = [_act("2017-01-01", 0, 10), _act("2017-01-01", 1, 2)]
        B = A.build_cohorts(act, [], "2017-01-01", "2017-02-01", 6, _dt.date(2017, 4, 15))
        row = B["rows"][0]
        self.assertEqual(row["observable_upto_k"], 2)
        self.assertEqual(row["cells"][0]["ratio_monthly_active"], 1.0)  # k=0 定义 1.0
        self.assertEqual(row["cells"][1]["ratio_monthly_active"], 0.2)
        self.assertEqual(row["cells"][2]["ratio_monthly_active"], 0.0)  # 完整月无活跃 = 0
        for c in row["cells"][3:]:
            self.assertIsNone(c["ratio_monthly_active"])
            self.assertIsNone(c["cumulative_repeat"])
            self.assertFalse(c["observable"])

    def test_cumulative_repeat_vs_monthly_active_distinguished(self):
        """COH-P4：A 在 k=2 复购后不再买；B 在 k=3 复购。cumulative：k>=2 为 1、k=3 为 2；monthly：k=2 为 1、k=3 为 1。"""
        act = [_act("2017-01-01", 0, 2), _act("2017-01-01", 2, 1), _act("2017-01-01", 3, 1)]
        rep = [_rep("2017-01-01", "A", 2), _rep("2017-01-01", "B", 3)]
        cells = A.build_cohorts(act, rep, "2017-01-01", "2017-02-01", 4, _dt.date(2018, 1, 1))["rows"][0]["cells"]
        m = {c["k"]: c["monthly_active"] for c in cells}
        cum = {c["k"]: c["cumulative_repeat"] for c in cells}
        self.assertEqual(m, {0: 2, 1: 0, 2: 1, 3: 1, 4: 0})
        self.assertEqual(cum, {0: 2, 1: 0, 2: 1, 3: 2, 4: 2})  # 并集（A 不重复计），非逐月求和
        self.assertTrue(all(cum[k] <= cum[k + 1] for k in range(1, 4)))  # k>=1 单调（k=0 是定义 1.0，不是复购度量）

    def test_month_zero_is_definition_not_retention(self):
        cells = A.cohort_cells("2017-05-01", 7, {0: 7}, [], 3, _dt.date(2018, 1, 1))["cells"]
        self.assertEqual((cells[0]["ratio_monthly_active"], cells[0]["ratio_cumulative_repeat"]), (1.0, 1.0))

    def test_empty_cohort_months_produce_no_rows(self):
        """COH-P5：无 k=0 行的月份不是 cohort（不出行、不造比率）。"""
        B = A.build_cohorts([_act("2017-02-01", 0, 3)], [], "2017-01-01", "2017-06-01", 3, _dt.date(2018, 1, 1))
        self.assertEqual([r["cohort_month"] for r in B["rows"]], ["2017-02-01"])
        B0 = A.build_cohorts([], [], "2017-01-01", "2017-06-01", 3, _dt.date(2018, 1, 1))
        self.assertEqual(B0["status"], "empty_population")
        self.assertEqual(B0["rows"], [])

    def test_window_empty_is_not_error(self):
        B = A.build_cohorts([_act("2017-01-01", 0, 3)], [], "2018-01-01", "2018-02-01", 3, _dt.date(2018, 6, 1))
        self.assertEqual(B["status"], "empty_population")
        self.assertEqual(B["n_customers_outside_window"], 3)

    def test_cohort_param_refusals_zero_connection(self):
        cases = [
            ((COH_END, COH_START, COH_AS_OF), "cohort_window_invalid"),
            (("2017-01-15", "2017-04-01", COH_AS_OF), "cohort_window_not_month_aligned"),
            (("2017-01-01", "2017-04-15", COH_AS_OF), "cohort_window_not_month_aligned"),
            (("2018-02-01", "2018-04-01", COH_AS_OF), "as_of_before_cohort_start"),
        ]
        for (cs, ce, ao), code in cases:
            env = A.run_tool("customer_cohort_retention", cohort_start=cs, cohort_end=ce, as_of=ao)
            self.assertEqual(env["refusal"]["code"], code, (cs, ce, ao))
            self.assertEqual(env["sql_executed"], [])
        for kw, code in (
            ({"max_relative_month": 18}, "max_relative_month_invalid"),
            ({"activity": "rolling_7d"}, "activity_invalid"),
            ({"max_relative_month": True}, "max_relative_month_invalid"),
        ):
            env = A.run_tool(
                "customer_cohort_retention", cohort_start=COH_START, cohort_end=COH_END, as_of=COH_AS_OF, **kw
            )
            self.assertEqual(env["refusal"]["code"], code, kw)
            self.assertEqual(env["sql_executed"], [])
            self.assertFalse(env["connection_opened"])

    def test_template_does_not_reuse_cohort_v3(self):
        """COH-N5：不复用 services/sql/cand/m4_stats_cohort.sql（订单群差评率）；对象仅 dwd_fact_order/dim_customer。"""
        body = "\n".join(
            ln
            for ln in (REPO / A.TEMPLATES["customer_cohort_retention"]).read_text(encoding="utf-8").splitlines()
            if not ln.strip().startswith("--")
        )
        self.assertNotIn("cohort_v3", body)
        self.assertNotIn("m4_stats_cohort", body)
        self.assertNotIn("m4_v_order_scope", body)
        self.assertNotIn("dwd_fact_review", body)
        self.assertNotIn("review_score", body)
        self.assertIn("order_delivered_customer_date <", body)
        self.assertNotIn("PERIOD_DIFF", body)  # k 用整数年月差，不依赖方言函数


# ======================================================================================
# ABC category/seller：fixture 性质
# ======================================================================================
class AbcCategorySellerRuleTests(unittest.TestCase):
    def test_category_unknown_sentinel_is_builder_UNKNOWN(self):
        self.assertEqual(A.ABC_KEY["abc_category"], ("category_key", "category_amount", "UNKNOWN"))
        self.assertEqual(A.ABC_KEY["abc_seller"][2], "(unknown)")
        rows = [
            {"key": k, "amount": Decimal(str(a))} for k, a in (("health_beauty", 70), ("UNKNOWN", 20), ("pet_shop", 10))
        ]
        keep = A.abc_tier(rows, (Decimal(80), Decimal(95)), "row_unknown_keep", "UNKNOWN")
        self.assertEqual(keep["n_unknown_keys"], 1)
        self.assertEqual(keep["n_unknown_amount"], Decimal(20))
        self.assertTrue(keep["conservation_ok"])
        exc = A.abc_tier(rows, (Decimal(80), Decimal(95)), "row_unknown_exclude", "UNKNOWN")
        self.assertEqual(exc["total"], Decimal(80))
        self.assertEqual(exc["total"] + exc["excluded_amount"], Decimal(100))
        self.assertEqual([r["key"] for r in exc["rows"]], ["health_beauty", "pet_shop"])

    def test_category_template_traces_builder_and_never_names_dim_objects(self):
        body = (REPO / A.TEMPLATES["abc_category"]).read_text(encoding="utf-8")
        self.assertIn("etl/d06_transform_dq.py", body)
        self.assertIn("SUM(i.price)", body)
        for forbidden in (
            "dim_category",
            "dim_seller",
            "bridge_order_seller",
            "dim_product",
            "payment_value",
            "freight_value",
        ):
            self.assertNotIn(forbidden, "\n".join(ln for ln in body.splitlines() if not ln.strip().startswith("--")))
        self.assertIn("bridge_order_category b ON b.order_id = d.order_id", body)
        self.assertIn("dwd_fact_order_item i", body)  # 独立 price 总额对账
        body_s = "\n".join(
            ln
            for ln in (REPO / A.TEMPLATES["abc_seller"]).read_text(encoding="utf-8").splitlines()
            if not ln.strip().startswith("--")
        )
        for forbidden in ("dim_seller", "bridge_order_seller", "dim_geo", "seller_state", "seller_city"):
            self.assertNotIn(forbidden, body_s)  # 卖家只展示 key，不扩地理/维表权限
        self.assertIn("i.seller_id", body_s)

    def test_param_refusals_for_category_and_seller(self):
        for tool in ("abc_category", "abc_seller"):
            env = A.run_tool(tool, start=AS_OF, as_of=START)
            self.assertEqual(env["refusal"]["code"], "as_of_before_start")
            self.assertEqual(env["sql_executed"], [])
            env = A.run_tool(tool, start=START, as_of="2018/12/01")
            self.assertEqual(env["refusal"]["code"], "as_of_not_date")
            self.assertEqual(env["sql_executed"], [])
            env = A.run_tool(tool, start=START, as_of=AS_OF, out_dir="../x")
            self.assertEqual(env["refusal"]["code"], "param_unknown")


# ======================================================================================
# 真实 DW（经 f92 只读工厂 + sql_guard）
# ======================================================================================
@unittest.skipUnless(
    DORIS_UP, "Doris/f92 readonly profile not ready — real_sql cases skipped (fixture cases still ran)"
)
class RealDorisCustomerToolsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.coh = A.run_tool(
            "customer_cohort_retention",
            cohort_start=COH_START,
            cohort_end=COH_END,
            as_of=COH_AS_OF,
            max_relative_month=12,
        )
        cls.coh_monthly = A.run_tool(
            "customer_cohort_retention",
            cohort_start=COH_START,
            cohort_end=COH_END,
            as_of=COH_AS_OF,
            max_relative_month=12,
            activity="monthly_active",
        )
        cls.cat = A.run_tool("abc_category", start=START, as_of=AS_OF)
        cls.cat_exc = A.run_tool("abc_category", start=START, as_of=AS_OF, unknown_key_policy="row_unknown_exclude")
        cls.sell = A.run_tool("abc_seller", start=START, as_of=AS_OF)

    def test_cohort_positive_right_censored_on_real_data(self):
        e = self.coh
        self.assertEqual(e["status"], "ok", e.get("refusal"))
        self.assertTrue(all(v["ok"] for v in e["verification"]), e["verification"])
        self.assertEqual(e["window"]["cohort_start"], COH_START)
        self.assertEqual(e["as_of_ts"], "2018-01-01 00:00:00")
        self.assertEqual(e["populations"]["n_customers_full_history"], e["conservation"]["n_customers_full_history"])
        self.assertEqual(e["conservation"]["sum_cohort_sizes"], e["populations"]["n_customers_full_history"])
        for row in e["rows"]:
            _dt.date.fromisoformat(row["cohort_month"])
            for c in row["cells"]:
                complete = A._month_add(row["cohort_month"], c["k"] + 1) <= _dt.date.fromisoformat(COH_AS_OF)
                self.assertEqual(c["observable"], complete, (row["cohort_month"], c["k"]))
                self.assertEqual(c["ratio_monthly_active"] is None, not complete)
                self.assertEqual(c["ratio_cumulative_repeat"] is None, not complete)
            self.assertEqual(row["observable_upto_k"], max(c["k"] for c in row["cells"] if c["observable"]))
            self.assertEqual(row["cells"][0]["ratio_monthly_active"], 1.0)
            self.assertEqual(row["cells"][0]["ratio_cumulative_repeat"], 1.0)
        # 右截尾：as_of 前一个月的 cohort 至少有一个 NULL 单元（k=12 的月份 2018-01 未完整）
        self.assertTrue(any(c["ratio_monthly_active"] is None for c in e["rows"][0]["cells"]))
        self.assertEqual(e["rows"][0]["cohort_month"], "2017-01-01")
        # 时间旅行守卫：as_of 之前下单、as_of 当日/之后送达的订单确实存在且被排除
        self.assertGreater(e["exclusions"]["n_delivered_on_or_after_asof"], 0)
        self.assertTrue(str(e["exclusions"]["first_delivered_on_or_after_asof"]) >= "2018-01-01 00:00:00")
        self.assertEqual(
            e["rows"][0]["cohort_size"] + e["rows"][1]["cohort_size"] + e["rows"][2]["cohort_size"],
            e["populations"]["n_customers_in_window"],
        )

    def test_cohort_monthly_vs_cumulative_both_exposed_and_distinct(self):
        self.assertEqual(self.coh["activity"], "cumulative_repeat")
        self.assertEqual(self.coh_monthly["activity"], "monthly_active")
        for rc, rm in zip(self.coh["rows"], self.coh_monthly["rows"], strict=False):
            self.assertEqual(rc["cohort_month"], rm["cohort_month"])
            self.assertEqual(rc["cohort_size"], rm["cohort_size"])
            for a, b in zip(rc["cells"], rm["cells"], strict=False):
                self.assertEqual(a["k"], b["k"])
                self.assertEqual(a["monthly_active"], b["monthly_active"])
                self.assertEqual(a["ratio"], a["ratio_cumulative_repeat"])  # ratio 跟随所选 activity
                self.assertEqual(b["ratio"], b["ratio_monthly_active"])
        cells = self.coh["rows"][0]["cells"]
        self.assertTrue(
            any(c["cumulative_repeat"] > c["monthly_active"] for c in cells if c["observable"] and c["k"] >= 2)
        )

    def test_cohort_independent_sql_reconciliation(self):
        """独立手写 SQL：as_of 下可观察 delivered 客户数 == Σ cohort_size；某 cohort 月首购客户数由非模板写法复算。"""
        e = self.coh
        w = (
            "o.order_status='delivered' AND o.order_delivered_customer_date IS NOT NULL AND o.order_delivered_customer_date < '2018-01-01 00:00:00' "
            "AND o.order_purchase_timestamp < '2018-01-01 00:00:00' AND c.customer_unique_id IS NOT NULL AND c.customer_unique_id <> ''"
        )
        r = _live_rows(
            f"SELECT COUNT(DISTINCT c.customer_unique_id) AS n FROM `{DB}`.dwd_fact_order o JOIN `{DB}`.dim_customer c ON c.customer_id=o.customer_id WHERE {w}"
        )[0]
        self.assertEqual(int(r["n"]), e["populations"]["n_customers_full_history"])
        r2 = _live_rows(
            f"SELECT COUNT(*) AS n FROM (SELECT c.customer_unique_id, MIN(o.order_purchase_timestamp) AS f1 FROM `{DB}`.dwd_fact_order o "
            f"JOIN `{DB}`.dim_customer c ON c.customer_id=o.customer_id WHERE {w} GROUP BY c.customer_unique_id) t "
            f"WHERE DATE_FORMAT(t.f1, '%Y-%m-01') = '2017-01-01'"
        )[0]
        self.assertEqual(int(r2["n"]), e["rows"][0]["cohort_size"])

    def test_abc_category_positive_with_proven_bridge_caliber(self):
        e = self.cat
        self.assertEqual(e["status"], "ok", e.get("refusal"))
        self.assertTrue(all(v["ok"] for v in e["verification"]), e["verification"])
        cal = e["item_amount_caliber"]
        self.assertTrue(cal["equivalent_to_price_caliber"])
        f = cal["facts"]
        self.assertEqual(
            Decimal(f["abc_grain"]["amount_bridge_all"]), Decimal(f["abc_items_total"]["amount_items_all"])
        )  # 全表：Σbridge == Σprice
        self.assertEqual(f["abc_grain"]["n_bridge_rows"], f["abc_grain"]["n_bridge_order_category"])  # 粒度无扇出
        self.assertEqual(
            Decimal(f["abc_items_control"]["amount_window_items"]), Decimal(e["amounts"]["total"])
        )  # 窗口：Σbridge == Σprice
        self.assertEqual(sum(Decimal(v) for v in e["tier_sums"].values()), Decimal(e["amounts"]["total"]))
        self.assertIn("etl/d06_transform_dq.py", cal["builder"]["path"])
        self.assertEqual(e["exclusions"]["n_unknown_keys"], 1)  # 'UNKNOWN'（无品类商品）参与分层（keep）
        rec = e["global_anchor_check"]["reconciliation_with_exclusions"]
        self.assertTrue(rec["m01_reconciled"] and rec["m02_reconciled"])
        self.assertFalse(e["global_anchor_check"]["compared"])  # 8 条 NULL 送达时间订单 → 不直接比较

    def test_abc_category_exclude_policy_conserves(self):
        e = self.cat_exc
        self.assertEqual(e["status"], "ok", e.get("refusal"))
        self.assertNotIn("UNKNOWN", [r["key"] for r in e["rows"]])
        self.assertGreater(Decimal(e["exclusions"]["n_unknown_amount"]), 0)
        self.assertEqual(
            Decimal(e["conservation"]["total_plus_excluded"]), Decimal(self.cat["amounts"]["total_all_keys"])
        )
        self.assertEqual(sum(Decimal(v) for v in e["tier_sums"].values()), Decimal(e["amounts"]["total"]))

    def test_abc_category_independent_sql_reconciliation(self):
        """独立手写 SQL（非模板写法）：按 category 直接从明细 GROUP BY 复算 == bridge 行；且 bridge 粒度唯一。"""
        e = self.cat
        w = (
            "o.order_status='delivered' AND o.order_delivered_customer_date IS NOT NULL AND o.order_delivered_customer_date < '2018-12-01 00:00:00' "
            "AND o.order_purchase_timestamp >= '2016-01-01 00:00:00' AND o.order_purchase_timestamp < '2018-12-01 00:00:00'"
        )
        rows = _live_rows(
            f"SELECT b.category AS k, SUM(b.item_amount) AS a FROM `{DB}`.bridge_order_category b JOIN `{DB}`.dwd_fact_order o ON o.order_id=b.order_id "
            f"WHERE {w} GROUP BY b.category"
        )
        env = {r["key"]: Decimal(r["amount"]) for r in e["rows"]}
        self.assertEqual(len(rows), len(env))
        for r in rows:
            self.assertEqual(Decimal(r["a"]), env[r["k"]], r["k"])
        g = _live_rows(
            f"SELECT COUNT(*) AS n1, COUNT(DISTINCT CONCAT(order_id,'|',category)) AS n2 FROM `{DB}`.bridge_order_category"
        )[0]
        self.assertEqual(int(g["n1"]), int(g["n2"]))

    def test_abc_seller_positive_and_independent_sql(self):
        e = self.sell
        self.assertEqual(e["status"], "ok", e.get("refusal"))
        w = (
            "o.order_status='delivered' AND o.order_delivered_customer_date IS NOT NULL AND o.order_delivered_customer_date < '2018-12-01 00:00:00' "
            "AND o.order_purchase_timestamp >= '2016-01-01 00:00:00' AND o.order_purchase_timestamp < '2018-12-01 00:00:00'"
        )
        rows = _live_rows(
            f"SELECT i.seller_id AS k, SUM(i.price) AS a FROM `{DB}`.dwd_fact_order_item i JOIN `{DB}`.dwd_fact_order o ON o.order_id=i.order_id "
            f"WHERE i.price_valid=1 AND {w} GROUP BY i.seller_id"
        )
        self.assertEqual(len(rows), e["populations"]["n_keys"])
        env = {r["key"]: Decimal(r["amount"]) for r in e["rows"]}
        self.assertEqual(sum(env.values()), Decimal(e["amounts"]["total"]))
        for r in rows:
            self.assertEqual(Decimal(r["a"]), env[str(r["k"])], r["k"])
        self.assertEqual(sum(Decimal(v) for v in e["tier_sums"].values()), Decimal(e["amounts"]["total"]))
        self.assertTrue(all(v["ok"] for v in e["verification"]))

    def test_timestamp_cutoff_boundary_midnight_and_later_same_day(self):
        """B1-ASOF-TIMESTAMP 边界（真实数据）：as_of=2018-01-01 00:00:00 半开。
        (a) 2017-12-31 全天送达 → 可观察（含 23:59:59）；(b) 2018-01-01 00:00:00 及之后（同日稍后）→ 排除；
        (c) 草稿的 DATE 级 `DATE(delivered) <= as_of` 会多纳入 (b) 的全部同日订单 —— 正是 root 指出的偷入。"""
        e = self.coh
        r = _live_rows(
            f"SELECT COUNT(DISTINCT CASE WHEN o.order_delivered_customer_date < '2018-01-01 00:00:00' THEN o.order_id END) AS n_observable, "
            f"COUNT(DISTINCT CASE WHEN o.order_delivered_customer_date >= '2018-01-01 00:00:00' AND o.order_delivered_customer_date < '2018-01-02 00:00:00' THEN o.order_id END) AS n_same_day, "
            f"COUNT(DISTINCT CASE WHEN o.order_delivered_customer_date >= '2018-01-02 00:00:00' THEN o.order_id END) AS n_later_days, "
            f"COUNT(DISTINCT CASE WHEN o.order_delivered_customer_date = '2018-01-01 00:00:00' THEN o.order_id END) AS n_exact_midnight, "
            f"COUNT(DISTINCT CASE WHEN DATE(o.order_delivered_customer_date) <= '2018-01-01' THEN o.order_id END) AS n_date_level_draft "
            f"FROM `{DB}`.dwd_fact_order o WHERE o.order_status='delivered' AND o.order_purchase_timestamp < '2018-01-01 00:00:00' "
            f"AND o.order_delivered_customer_date IS NOT NULL"
        )[0]
        n_obs, n_same, n_later, n_mid, n_draft = (
            int(r[k]) for k in ("n_observable", "n_same_day", "n_later_days", "n_exact_midnight", "n_date_level_draft")
        )
        self.assertGreater(n_obs, 0)  # (a) 截止前送达（含前一日 23:59:59）全部可观察
        self.assertGreater(n_same, 0)  # (b) as_of 当日 00:00 起送达的订单真实存在
        self.assertEqual(
            n_same + n_later, e["exclusions"]["n_delivered_on_or_after_asof"]
        )  # 模板排除 = 同日 + 之后各日（半开：00:00:00 本身排除）
        self.assertLessEqual(n_mid, n_same)  #     恰在午夜的行（真实值，可能为 0）落入排除集
        self.assertEqual(n_draft, n_obs + n_same)  # (c) 草稿 DATE<=as_of 会多纳入 n_same 条同日订单（root 指出的偷入）
        # 渲染后的模板谓词确为 TIMESTAMP 半开比较，无 DATE() 包裹、无 <=
        stmts, _, _ = A.load_template("customer_cohort_retention")
        sql = A.render(
            stmts["cohort_activity"],
            db=DB,
            literals={
                "as_of_ts": "'2018-01-01 00:00:00'",
                "max_k": "12",
                "cohort_start": "'2017-01-01'",
                "cohort_end": "'2017-04-01'",
            },
        )
        self.assertIn("o.order_delivered_customer_date < '2018-01-01 00:00:00'", sql)
        self.assertNotIn("DATE(o.order_delivered_customer_date)", sql)
        self.assertNotIn("order_delivered_customer_date <=", sql)

    def test_negative_guard_rejection_zero_connection_category(self):
        orig = A.validate_sql
        try:
            A.validate_sql = lambda sql, **kw: orig(
                sql, **{**kw, "allowed_views": frozenset({"dwd_fact_order", "dim_customer"})}
            )  # 去掉 bridge 权限
            env = A.run_tool("abc_category", start=START, as_of=AS_OF)
        finally:
            A.validate_sql = orig
        self.assertEqual(env["refusal"]["code"], "guard_rejected")
        self.assertEqual(env["sql_executed"], [])
        self.assertFalse(env["connection_opened"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
