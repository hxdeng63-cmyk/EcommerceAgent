# -*- coding: utf-8 -*-
"""M6-B2 tests/test_ops_analysis_tools.py（新文件）— logistics_compare / anomaly_scan / sales_decomp。

两层：
  * fixture（合成行/纯函数，明确标注 synthetic）：Wilson 区间、robust_z_mad_v1、顺序分解守恒、月序列组装/基线资格、参数拒绝码、
    模板渲染后守卫接受、静态负向（不用 MAX 口径、不编造英文品名、不扩 dim 对象）。
    合成行只验证性质，不冒充真实 DW。
  * real_sql（真实 DW，经 f92 只读工厂 + sql_guard；Doris 未就绪则 skip）：三工具正向 + 独立手写 SQL 对账 + 关键负向（零连接）。
不写任何文件；不启动子进程；不接触 8774/8772；不读私有 profile。
"""
from __future__ import annotations

import datetime as _dt
import sys
import unittest
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services"), str(REPO / "ops/analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import analysis_surface as A  # noqa: E402
from sql_guard import SqlGuardError  # noqa: E402

DB = "commerce_dw_cand_g514423729791"
AS_OF = "2018-12-01"
START = "2016-09-01"        # 购买下界 2016-09-15 之前的整月起
F92_TEN = {"dwd_fact_order", "dwd_fact_order_item", "dim_customer", "bridge_order_category", "dwd_fact_payment", "dwd_fact_review",
           "m4_v_order_scope", "m4_v_review_evidence", "m4_v_review_evidence_v2", "dwd_rt_rc2_0b5eedc0ffee"}

DORIS_UP = False
try:
    import commerce_metric_entry as ME
    DORIS_UP = bool(ME.readonly_factory().public_status().get("ready"))
except Exception:  # noqa: BLE001
    DORIS_UP = False


def _live_rows(sql: str):
    """独立手写 SQL 对账：同一守卫 + 同一只读工厂；与模板不同写法。"""
    fac = ME.readonly_factory()
    conn = fac()
    try:
        cur = conn.cursor()
        A.guard(sql, DB)
        cur.execute(sql)
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]
    finally:
        conn.close()


def _render_all(tool: str, **params):
    """按 run_tool 同样的白名单/字面量渲染（不连库）。"""
    P = A.validate_params(tool, params)
    D = _dt.date.fromisoformat
    as_of = D(P["as_of"])
    lit = {"as_of_ts": A._lit_ts(as_of)}
    if tool == "logistics_compare":
        lit["start_ts"] = A._lit_ts(D(P["start"]))
    elif tool == "anomaly_scan":
        t = _dt.date(int(P["target_month"][:4]), int(P["target_month"][5:7]), 1)
        lit.update(start_ts=A._lit_ts(D(P["start"])), target_start_ts=A._lit_ts(t), target_end_ts=A._lit_ts(A._month_add(P["target_month"] + "-01", 1)))
    else:
        lit.update(start_a_ts=A._lit_ts(D(P["start_a"])), end_a_ts=A._lit_ts(D(P["end_a"])), start_b_ts=A._lit_ts(D(P["start_b"])), end_b_ts=A._lit_ts(D(P["end_b"])))
    stmts, rel, sha = A.load_template(tool)
    return {n: A.render(s, db=DB, literals=lit) for n, s in stmts.items()}, rel, sha


# ======================================================================================
# 纯函数（synthetic fixture）
# ======================================================================================
class WilsonTests(unittest.TestCase):
    def test_known_values_and_bounds(self):
        lo, hi = A.wilson_interval(0, 10)
        self.assertAlmostEqual(lo, 0.0, places=9); self.assertAlmostEqual(hi, 0.2775, places=3)
        lo, hi = A.wilson_interval(5, 10)
        self.assertAlmostEqual(lo, 0.2366, places=3); self.assertAlmostEqual(hi, 0.7634, places=3)
        lo, hi = A.wilson_interval(10, 10)
        self.assertAlmostEqual(lo, 0.7225, places=3); self.assertAlmostEqual(hi, 1.0, places=9)
        self.assertEqual(A.wilson_interval(0, 0), (None, None))

    def test_containment_and_shrinking_width(self):
        for k, n in ((1, 4), (3, 30), (29, 100), (0, 7), (7, 7)):
            lo, hi = A.wilson_interval(k, n)
            self.assertLessEqual(lo, k / n + 1e-9); self.assertGreaterEqual(hi, k / n - 1e-9)   # Wilson 在 k=0/n 处有 ~1e-17 浮点边沿
            self.assertGreaterEqual(lo, 0.0); self.assertLessEqual(hi, 1.0)
        w_small = A.wilson_interval(1, 4)[1] - A.wilson_interval(1, 4)[0]
        w_large = A.wilson_interval(25, 100)[1] - A.wilson_interval(25, 100)[0]
        self.assertLess(w_large, w_small)

    def test_group_stats_rate_exact_decimal(self):
        g = A.group_stats(3983, 6381)
        self.assertEqual(g["rate"], Decimal(3983) / Decimal(6381)); self.assertEqual(g["denominator"], 6381)
        self.assertIsNone(A.group_stats(0, 0)["rate"])


class RobustRuleTests(unittest.TestCase):
    def test_threshold_and_flags(self):
        base = [Decimal(x) for x in (10, 12, 11, 13, 12)]
        r = A.robust_rule(Decimal(20), base, "2.5")
        self.assertEqual(r["median"], Decimal(12)); self.assertEqual(r["mad"], Decimal(1))
        self.assertEqual(r["threshold"], Decimal("2.5") * Decimal("1.4826")); self.assertTrue(r["anomaly"])
        self.assertFalse(A.robust_rule(Decimal(13), base, "2.5")["anomaly"])
        self.assertEqual(A.robust_rule(Decimal(20), base, "10")["status"], "evaluated"); self.assertFalse(A.robust_rule(Decimal(20), base, "10")["anomaly"])

    def test_even_median_zero_scale_empty_and_undefined(self):
        self.assertEqual(A.robust_rule(Decimal(1), [Decimal(1), Decimal(2), Decimal(3), Decimal(4)], "2.5")["median"], Decimal("2.5"))
        r = A.robust_rule(Decimal(5), [Decimal(0)] * 6, "2.5")                 # 零/常量基线
        self.assertEqual(r["status"], "constant_or_zero_scale"); self.assertIsNone(r["anomaly"])
        r = A.robust_rule(Decimal(5), [Decimal(7)] * 6, "2.5")                 # 常量基线（非零）
        self.assertEqual(r["status"], "constant_or_zero_scale"); self.assertIsNone(r["anomaly"])
        self.assertEqual(A.robust_rule(Decimal(1), [], "2.5")["status"], "baseline_unavailable")
        self.assertEqual(A.robust_rule(None, [Decimal(1), Decimal(2)], "2.5")["status"], "undefined_denominator")

    def test_decimal_exactness_no_float(self):
        r = A.robust_rule(Decimal("1.0000000000000000000001"), [Decimal(1), Decimal(1), Decimal("3")], "3.0")
        self.assertEqual(r["mad"], Decimal(0))                                 # median(|x-1|) = median(0,0,2) = 0 → 不可判定
        self.assertIsNone(r["anomaly"])


class SalesDecomposeTests(unittest.TestCase):
    def _r(self, c, f, q, a, o=1):
        return {"category": c, "translated_flag": f, "qty": q, "amount": a, "orders": o}

    def test_present_both_exact_identity(self):
        ra = [self._r("x", 1, 10, Decimal(100))]; rb = [self._r("x", 1, 12, Decimal(144))]
        res = A.sales_decompose(ra, rb)
        row = res["rows"][0]
        self.assertEqual(row["delta"], Decimal(44)); self.assertEqual(row["volume_effect"], Decimal(20)); self.assertEqual(row["price_effect"], Decimal(24))
        self.assertEqual(row["residual"], 0); self.assertTrue(res["conservation_ok"])
        self.assertEqual(res["totals"]["volume"] + res["totals"]["price"] + res["totals"]["residual"], res["totals"]["delta"])

    def test_new_lost_unknown_zero(self):
        ra = [self._r("x", 1, 10, Decimal(100)), self._r("gone", 0, 3, Decimal(30)), self._r("UNKNOWN", -1, 2, Decimal(20)), self._r("free", 1, 4, Decimal(0))]
        rb = [self._r("x", 1, 12, Decimal(144)), self._r("new", 1, 5, Decimal(50)), self._r("UNKNOWN", -1, 2, Decimal(20)), self._r("free", 1, 6, Decimal(0))]
        res = A.sales_decompose(ra, rb)
        by = {r["category_key"]: r for r in res["rows"]}
        self.assertEqual(by["new"]["new_category_effect"], Decimal(50)); self.assertEqual(by["new"]["residual"], 0); self.assertIn("new_category", by["new"]["classes"])
        self.assertEqual(by["gone"]["lost_category_effect"], Decimal(-30)); self.assertIn("lost_category", by["gone"]["classes"])
        self.assertIn("unknown_category", by["UNKNOWN"]["classes"]); self.assertEqual(by["UNKNOWN"]["translated_flag"], -1)
        self.assertIn("zero_amount_period", by["free"]["classes"]); self.assertEqual(by["free"]["price_effect"], 0)
        t = res["totals"]
        self.assertEqual(t["volume"] + t["price"] + t["new"] + t["lost"] + t["residual"], t["delta"])
        self.assertEqual(t["delta"], Decimal(144 + 50 + 20 + 0) - Decimal(100 + 30 + 20 + 0))
        self.assertTrue(res["conservation_ok"])

    def test_unrounded_decimal_division_residual_is_tiny(self):
        ra = [self._r("x", 1, 3, Decimal(100))]; rb = [self._r("x", 1, 4, Decimal(140))]        # Pa = 100/3 非有限小数
        res = A.sales_decompose(ra, rb); row = res["rows"][0]
        self.assertLess(abs(row["residual"]), Decimal("1e-9")); self.assertTrue(res["conservation_ok"])
        self.assertEqual(row["volume_effect"] + row["price_effect"] + row["residual"], row["delta"])

    def test_flag_conflict_refuses(self):
        with self.assertRaises(A.SurfaceRefused) as cm:
            A.sales_decompose([self._r("x", 1, 1, Decimal(1)), self._r("x", 0, 1, Decimal(1))], [])
        self.assertEqual(cm.exception.code, "category_flag_conflict")

    def test_key_is_never_labeled_english(self):
        res = A.sales_decompose([self._r("moveis_escritorio", 0, 1, Decimal(1))], [self._r("moveis_escritorio", 0, 2, Decimal(2))])
        row = res["rows"][0]
        self.assertEqual(set(row) >= {"category_key", "translated_flag"}, True)
        self.assertNotIn("category_name", row); self.assertNotIn("english_name", row); self.assertNotIn("name_en", row)
        self.assertEqual(row["translated_flag"], 0); self.assertEqual(A.TRANSLATED_FLAG_SEMANTICS["0"].startswith("portuguese_original"), True)


class MonthSeriesTests(unittest.TestCase):
    def test_assemble_and_eligibility(self):
        orders = [{"ym": "2018-01", "delivered_orders": 10, "m13_eligible_orders": 10, "late_orders": 2, "rated_orders": 8, "bad_1_2_orders": 4, "rep_score_sum": 30},
                  {"ym": "2018-02", "delivered_orders": 0, "m13_eligible_orders": 0, "late_orders": 0, "rated_orders": 0, "bad_1_2_orders": 0, "rep_score_sum": None}]
        items = [{"ym": "2018-01", "item_rows": 20, "amount": Decimal(200), "n_products": 5}]
        pay = [{"ym": "2018-01", "payment_rows": 11, "payment_value_sum": Decimal(210), "orders_with_payment": 10}]
        rev = [{"ym": "2018-01", "review_rows_valid": 9, "orders_with_review": 8}]
        states = [{"ym": "2018-01", "state": "SP", "orders": 6}, {"ym": "2018-01", "state": "(unknown)", "orders": 4}]
        cats = [{"ym": "2018-01", "category": "a", "amount": Decimal(150)}, {"ym": "2018-01", "category": "b", "amount": Decimal(50)}]
        M = A.assemble_months(orders, items, pay, rev, states, cats)
        m = M["2018-01"]
        self.assertEqual(m["avg_item_price"], Decimal(10)); self.assertEqual(m["late_rate"], Decimal("0.2")); self.assertEqual(m["bad_review_rate"], Decimal("0.5"))
        self.assertEqual(m["top_state_share"], Decimal("0.6")); self.assertEqual(m["n_states"], 2); self.assertEqual(m["top_category_share"], Decimal("0.75"))
        self.assertIsNone(M["2018-02"]["avg_item_price"]); self.assertIsNone(M["2018-02"]["late_rate"])        # 零分母 → None（不造比率）
        el = A.eligible_months({"2017-12": {}, "2018-01": {}, "2018-02": {}, "2018-03": {}}, _dt.date(2017, 12, 1), _dt.date(2018, 3, 1))
        self.assertEqual(el, ["2017-12", "2018-01", "2018-02"])                                                  # 2018-03 不完整（下月初 > as_of）


class ParamAndTemplateTests(unittest.TestCase):
    def test_param_refusals_zero_connection(self):
        cases = [("logistics_compare", dict(start=START, as_of=AS_OF, interval="normal_95"), "interval_invalid"),
                 ("logistics_compare", dict(start=START, as_of=AS_OF, low_n=20), "low_n_invalid"),
                 ("logistics_compare", dict(start=AS_OF, as_of=START), "as_of_before_start"),
                 ("anomaly_scan", dict(start=START, as_of=AS_OF, target_month="2018-13"), "target_month_invalid"),
                 ("anomaly_scan", dict(start=START, as_of=AS_OF, target_month="2018-5"), "target_month_invalid"),
                 ("anomaly_scan", dict(start=START, as_of=AS_OF, target_month="2018-05", metric="refund_rate"), "metric_invalid"),
                 ("anomaly_scan", dict(start=START, as_of=AS_OF, target_month="2018-05", baseline_months=5), "baseline_months_invalid"),
                 ("anomaly_scan", dict(start=START, as_of=AS_OF, target_month="2018-05", k="2.2"), "k_invalid"),
                 ("anomaly_scan", dict(start=START, as_of=AS_OF, target_month="2019-05"), "target_month_not_fully_observable"),   # 未来月 → 拒（无未来泄露）
                 ("sales_decomp", dict(start_a="2018-02-01", end_a="2018-01-01", start_b="2018-01-01", end_b="2018-03-01", as_of=AS_OF), "period_window_invalid"),
                 ("sales_decomp", dict(start_a="2018-01-01", end_a="2018-02-01", start_b="2018-01-15", end_b="2018-03-01", as_of=AS_OF), "period_window_invalid"),  # 重叠
                 ("sales_decomp", dict(start_a="2018-01-01", end_a="2018-02-01", start_b="2018-03-01", end_b="2018-04-01", as_of="2018-03-01"), "as_of_before_period_end")]
        for tool, p, code in cases:
            env = A.run_tool(tool, **p)
            self.assertEqual(env["refusal"]["code"], code, (tool, p)); self.assertEqual(env["sql_executed"], []); self.assertFalse(env["connection_opened"])
            self.assertEqual(env["stage"], "M6-B2")
        for tool in A.B2_TOOLS:
            env = A.run_tool(tool, start=START, as_of=AS_OF, sql="SELECT 1", path="C:/x", db="commerce_dw")
            self.assertEqual(env["refusal"]["code"], "param_unknown", tool)

    def test_all_b2_statements_render_and_pass_guard_within_f92(self):
        n = 0
        for tool, p in (("logistics_compare", dict(start=START, as_of=AS_OF)),
                        ("anomaly_scan", dict(start=START, as_of=AS_OF, target_month="2018-05", metric="late_rate", baseline_months=3, k="3.0")),
                        ("sales_decomp", dict(start_a="2017-11-01", end_a="2018-01-01", start_b="2018-01-01", end_b="2018-03-01", as_of=AS_OF))):
            stmts, rel, sha = _render_all(tool, **p)
            self.assertEqual(sha, A._sha_file(REPO / rel))
            for name, sql in stmts.items():
                g = A.guard(sql, DB)
                for v in g.referenced_views:
                    db_, obj = v.split("."); self.assertEqual(db_, DB); self.assertIn(obj, F92_TEN); self.assertIn(obj, A.ALLOWED_OBJECTS)
                self.assertNotIn(";", sql); self.assertIsNone(__import__("re").search(r":[a-z_]+", sql)); n += 1
        self.assertEqual(n, 19)                                                   # logistics 4 + anomaly 9 + sales 6
        self.assertTrue(A.ALLOWED_OBJECTS <= F92_TEN); self.assertTrue(A.B1_OBJECTS <= A.ALLOWED_OBJECTS)
        self.assertEqual(A.B1_TOOLS, ("rfm_segment", "customer_cohort_retention", "abc_product", "abc_category", "abc_seller"))

    def test_static_negatives(self):
        """不用 MAX 口径；不扩 dim 对象；translated_flag 单列；不产出英文品名列；非因果措辞；不发明成本/退款/敞口字段。"""
        lg = (REPO / A.TEMPLATES["logistics_compare"]).read_text(encoding="utf-8")
        self.assertIn("rep_review_score_d04", lg); self.assertNotIn("o.rep_review_score", lg); self.assertNotIn("rep_review_score_dwd_max", lg)
        for t in A.B2_TOOLS:
            body = "\n".join(ln for ln in (REPO / A.TEMPLATES[t]).read_text(encoding="utf-8").splitlines() if not ln.strip().startswith("--"))
            for forbidden in ("dim_category", "dim_product", "dim_seller", "bridge_order_seller", "dim_geo", "customer_zip",
                              "product_category_name_english", "AS category_name", "AS english"):
                self.assertNotIn(forbidden, body, (t, forbidden))
            self.assertIn("order_delivered_customer_date <", body)
            # 截止必须是 TIMESTAMP 半开：DATE 级比较不得用作截止（DATE() 仅用于已签 late 自然日比较，不是截止）
            self.assertNotIn("DATE(o.order_delivered_customer_date) <", body); self.assertNotIn("DATE(o.order_delivered_customer_date) <=", body)
            self.assertNotIn("s.delivered_date <", body); self.assertNotIn("s.delivered_date <=", body)
        lg_body = "\n".join(ln for ln in (REPO / A.TEMPLATES["logistics_compare"]).read_text(encoding="utf-8").splitlines() if not ln.strip().startswith("--"))
        self.assertIn("DATE(o.order_delivered_customer_date) AS ddate", lg_body); self.assertIn("DATE(o.order_estimated_delivery_date) AS edate", lg_body)
        self.assertEqual(lg_body.count("d.ddate > d.edate"), 2)                                                  # 自然日 late 规则（与视图同），仅用于分组不作截止
        sd = (REPO / A.TEMPLATES["sales_decomp"]).read_text(encoding="utf-8")
        self.assertEqual(sd.count("GROUP BY b.category, b.translated_flag"), 2); self.assertIn("b.translated_flag AS translated_flag", sd)
        src = (REPO / "services/analysis_surface.py").read_text(encoding="utf-8")
        self.assertIn("no causal claim", src); self.assertIn("NOT causal", src); self.assertIn("never presented as an English name", src)
        for forbidden_key in ('"refund', '"exposure', '"cost_', '"english_name', '"category_name'):   # 不发明成本/退款/敞口/英文品名字段
            self.assertNotIn(forbidden_key, src, forbidden_key)

    def test_cli_out_dir_unchanged_and_refusal_via_stdout(self):
        import run_analysis as CLI
        self.assertEqual(CLI.ALLOWED_OUT_DIRS, ("docs/implementation/M6-B1/implementation", "Temp/kb514_author/M6-B1/implementation"))   # 写域未扩大
        self.assertEqual(CLI.main(["--tool", "logistics_compare", "--start", AS_OF, "--as-of", START, "--quiet"]), 2)   # 拒绝路径走 stdout，退出 2

    def test_b1_tools_untouched(self):
        self.assertEqual(len(A.B1_TOOLS), 5); self.assertTrue(set(A.B1_TOOLS) < set(A.TOOLS))
        for t in A.B1_TOOLS:
            self.assertIn(t, A.SPECS); self.assertIn(t, A.TEMPLATES)


# ======================================================================================
# 真实 DW
# ======================================================================================
@unittest.skipUnless(DORIS_UP, "Doris/f92 readonly profile not ready — real_sql cases skipped (fixture cases still ran)")
class RealDorisOpsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.log = A.run_tool("logistics_compare", start=START, as_of=AS_OF)
        cls.log_small = A.run_tool("logistics_compare", start="2016-09-15", as_of="2016-12-15")   # 真实小样本：late 仅 3 单（rated 3<30）
        cls.an = A.run_tool("anomaly_scan", start=START, as_of=AS_OF, target_month="2017-11")
        cls.an_unav = A.run_tool("anomaly_scan", start="2018-01-01", as_of=AS_OF, target_month="2018-03")
        cls.sd = A.run_tool("sales_decomp", start_a="2017-11-01", end_a="2018-01-01", start_b="2018-01-01", end_b="2018-03-01", as_of=AS_OF)

    def test_logistics_positive_and_independent_sql(self):
        e = self.log
        self.assertEqual(e["status"], "ok", e.get("refusal")); self.assertTrue(all(v["ok"] for v in e["verification"]), e["verification"])
        g = e["groups"]
        self.assertEqual({k: v["orders_total"] for k, v in g.items()}, {"on_time": 89936, "late": 6534})          # 真实 DW 读数（可追溯 evidence）
        self.assertEqual(g["on_time"]["denominator"] + g["on_time"]["unrated_orders"], g["on_time"]["orders_total"])
        self.assertGreater(g["late"]["rate"], g["on_time"]["rate"])                                            # 观察关联：late 组差评率更高（非因果）
        self.assertFalse(e["low_n_rule"]["exploratory"]); self.assertEqual(e["low_n_rule"]["min_rated"], 30)
        for k, v in g.items():
            self.assertLessEqual(v["wilson_lo"], float(v["rate"])); self.assertGreaterEqual(v["wilson_hi"], float(v["rate"]))
        self.assertIsNotNone(e["bad_rate_difference_pp"])
        w = ("o.order_status='delivered' AND o.order_delivered_customer_date IS NOT NULL AND o.order_delivered_customer_date < '2018-12-01 00:00:00' "
             "AND o.order_purchase_timestamp >= '2016-09-01 00:00:00' AND o.order_purchase_timestamp < '2018-12-01 00:00:00' "
             "AND o.order_estimated_delivery_date IS NOT NULL AND o.order_delivered_customer_date >= o.order_purchase_timestamp")
        r = _live_rows(f"SELECT CASE WHEN DATE(o.order_delivered_customer_date) > DATE(o.order_estimated_delivery_date) THEN 'late' ELSE 'on_time' END AS g, "
                       f"COUNT(DISTINCT o.order_id) AS n FROM `{DB}`.dwd_fact_order o WHERE {w} GROUP BY CASE WHEN DATE(o.order_delivered_customer_date) > DATE(o.order_estimated_delivery_date) THEN 'late' ELSE 'on_time' END")
        for row in r:
            self.assertEqual(int(row["n"]), g[str(row["g"])]["orders_total"], row["g"])

    def test_logistics_small_sample_exploratory(self):
        e = self.log_small
        self.assertEqual(e["status"], "ok", e.get("refusal"))
        self.assertTrue(e["low_n_rule"]["exploratory"])                                                   # late 组 rated<30 → 仅探索性
        self.assertEqual(e["low_n_rule"]["groups_below_min"], ["late"])
        self.assertLess(e["groups"]["late"]["denominator"], 30); self.assertGreaterEqual(e["groups"]["on_time"]["denominator"], 30)
        wl = e["groups"]["late"]["wilson_hi"] - e["groups"]["late"]["wilson_lo"]; wo = e["groups"]["on_time"]["wilson_hi"] - e["groups"]["on_time"]["wilson_lo"]
        self.assertGreater(wl, wo)                                                                        # 小样本区间更宽
        self.assertIn("observational association", e["causality"])

    def test_anomaly_positive_baseline_and_independent_sql(self):
        e = self.an
        self.assertEqual(e["status"], "ok", e.get("refusal")); self.assertTrue(all(v["ok"] for v in e["verification"]))
        b = e["baseline"]["used"]
        self.assertEqual(len(b), 6); self.assertTrue(all(ym < "2017-11" for ym in b)); self.assertEqual(b[-1], "2017-10")
        self.assertEqual(e["baseline"]["unavailable"], False)
        self.assertEqual(set(e["metrics"]), set(A.ANOMALY_METRICS))
        for m, r in e["metrics"].items():
            self.assertIn(r["anomaly"], (True, False, None), m); self.assertIn("threshold", r)
        self.assertTrue(set(e["candidate_explanations"]["covariates"]) <= set(A.COVARIATES))
        self.assertFalse(e["low_sample"]["flag"])
        # 独立 SQL：目标月订单数/基线月订单数（非模板写法）== 序列
        rows = _live_rows(f"SELECT DATE_FORMAT(o.order_purchase_timestamp,'%Y-%m') AS ym, COUNT(DISTINCT o.order_id) AS n FROM `{DB}`.dwd_fact_order o "
                          f"WHERE o.order_status='delivered' AND o.order_delivered_customer_date IS NOT NULL AND o.order_delivered_customer_date < '2018-12-01 00:00:00' "
                          f"AND o.order_purchase_timestamp >= '2016-09-01 00:00:00' AND o.order_purchase_timestamp < '2018-12-01 00:00:00' GROUP BY DATE_FORMAT(o.order_purchase_timestamp,'%Y-%m')")
        by = {str(r["ym"]): int(r["n"]) for r in rows}
        self.assertEqual(by["2017-11"], e["metrics"]["delivered_orders"]["target"])
        self.assertEqual([by[m] for m in b], [Decimal(e["source_facts"]["series"][m]["delivered_orders"]) for m in b])
        self.assertTrue(e["metrics"]["delivered_orders"]["anomaly"] is True or e["metrics"]["delivered_orders"]["anomaly"] is False)

    def test_anomaly_baseline_unavailable_is_explicit(self):
        e = self.an_unav
        self.assertEqual(e["status"], "baseline_unavailable")
        self.assertTrue(e["baseline"]["unavailable"]); self.assertEqual(e["anomalies"], [])
        self.assertEqual(e["candidate_explanations"]["covariates"], [])
        self.assertTrue(all(r["status"] == "baseline_unavailable" for r in e["metrics"].values()))

    def test_sales_positive_conservation_and_independent_sql(self):
        e = self.sd
        self.assertEqual(e["status"], "ok", e.get("refusal")); self.assertTrue(all(v["ok"] for v in e["verification"]), e["verification"])
        d = e["decomposition"]
        total = Decimal(d["volume_effect_total"]) + Decimal(d["price_effect_total"]) + Decimal(d["new_category_effect_total"]) + Decimal(d["lost_category_effect_total"]) + Decimal(d["residual_total"])
        self.assertLess(abs(total - Decimal(e["amounts"]["delta"])), Decimal("1e-9"))
        self.assertLess(abs(Decimal(d["residual_total"])), Decimal("1e-6"))
        for r in e["rows"]:
            self.assertIn(r["translated_flag"], (-1, 0, 1))
            s = Decimal(r["volume_effect"]) + Decimal(r["price_effect"]) + Decimal(r["new_category_effect"]) + Decimal(r["lost_category_effect"]) + Decimal(r["residual"])
            self.assertEqual(s, Decimal(r["delta"]))
            self.assertNotIn("english_name", r); self.assertNotIn("category_name", r)
        self.assertIn("new_category", e["category_classes"]); self.assertIn("lost_category", e["category_classes"])
        unk = [r for r in e["rows"] if r["category_key"] == "UNKNOWN"]
        self.assertTrue(unk and all(r["translated_flag"] == -1 for r in unk))
        self.assertTrue(all(0 <= int(v) for v in e["translated_flag_counts"].values()))
        self.assertEqual(e["translated_flag_counts"].keys() <= {"-1", "0", "1"}, True)
        # 独立 SQL：两期总额（非模板写法）
        for tag, s_, t_ in (("a", "2017-11-01", "2018-01-01"), ("b", "2018-01-01", "2018-03-01")):
            r = _live_rows(f"SELECT COALESCE(SUM(i.price),0) AS amt, COUNT(i.order_item_id) AS q FROM `{DB}`.dwd_fact_order o JOIN `{DB}`.dwd_fact_order_item i ON i.order_id=o.order_id AND i.price_valid=1 "
                           f"WHERE o.order_status='delivered' AND o.order_delivered_customer_date IS NOT NULL AND o.order_delivered_customer_date < '2018-12-01 00:00:00' "
                           f"AND o.order_purchase_timestamp >= '{s_} 00:00:00' AND o.order_purchase_timestamp < '{t_} 00:00:00'")[0]
            self.assertEqual(Decimal(r["amt"]), Decimal(e["amounts"][f"amount_{tag}"])); self.assertEqual(int(r["q"]), e["populations"][f"item_rows_{tag}"])

    def test_negative_guard_rejection_zero_connection(self):
        orig = A.validate_sql
        try:
            A.validate_sql = lambda sql, **kw: orig(sql, **{**kw, "allowed_views": frozenset(A.B1_OBJECTS)})   # 去掉视图/支付/评价权限
            e1 = A.run_tool("logistics_compare", start=START, as_of=AS_OF)
            e2 = A.run_tool("anomaly_scan", start=START, as_of=AS_OF, target_month="2018-05")
        finally:
            A.validate_sql = orig
        for e in (e1, e2):
            self.assertEqual(e["refusal"]["code"], "guard_rejected"); self.assertEqual(e["sql_executed"], []); self.assertFalse(e["connection_opened"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
