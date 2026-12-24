"""M6-B1 tests/test_analysis_surface.py（新文件）— 分析面、rfm_segment、abc_product、abc_seller。

两层：
  * fixture（合成行/纯函数）：验证合同性质（精确三分位、ABC 跨阈值整行归属、守恒、拒绝码、渲染后守卫接受/拒绝）。
    合成行只验证性质，不冒充仓库真值。
  * real_sql（真实 DW，经 f92 只读工厂 + sql_guard；Doris 未就绪则 skip）：正向运行 + 独立手写 SQL 对账（与模板不同写法）
    + 关键负向（参数/守卫/路径 → 拒绝且零连接）。
不写任何文件；不启动子进程；不接触 8774/8772；不读私有 profile。
"""

from __future__ import annotations

import re
import sys
import unittest
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services"), str(REPO / "ops/analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import analysis_surface as A  # noqa: E402

DB = "commerce_dw_cand_g514423729791"
AS_OF = "2018-12-01"  # 快照后（最大送达之后）：可观察全历史
START = "2016-01-01"

DORIS_UP = False
try:
    import commerce_metric_entry as ME

    DORIS_UP = bool(ME.readonly_factory().public_status().get("ready"))
except Exception:  # noqa: BLE001
    DORIS_UP = False


def _live_rows(sql: str):
    """独立手写 SQL 对账：同一守卫（A.guard）+ 同一只读工厂；与模板不同写法。"""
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


def _render_all(tool: str, **params):
    """按 run_tool 同样的白名单/字面量渲染，返回 {stmt: sql}（不连库）。"""
    import datetime as _dt

    P = A.validate_params(tool, params)
    as_of = _dt.date.fromisoformat(P["as_of"])
    lit = {"as_of_date": A._lit_date(as_of), "as_of_ts": A._lit_ts(as_of)}
    if tool == "rfm_segment":
        st = _dt.date.fromisoformat(P["start"])
        eff = max(st, as_of - _dt.timedelta(days=P["lookback_days"])) if P["lookback_days"] else st
        lit.update(start_ts=A._lit_ts(st), eff_start_ts=A._lit_ts(eff))
    elif tool == "customer_cohort_retention":
        lit.update(
            cohort_start=A._lit_date(_dt.date.fromisoformat(P["cohort_start"])),
            cohort_end=A._lit_date(_dt.date.fromisoformat(P["cohort_end"])),
            max_k=A._lit_int(P["max_relative_month"]),
        )
    else:
        lit.update(
            start_ts=A._lit_ts(_dt.date.fromisoformat(P["start"])), unknown_sentinel=A._lit_str(A.ABC_KEY[tool][2])
        )
    stmts, rel, sha = A.load_template(tool)
    return {n: A.render(s, db=DB, literals=lit) for n, s in stmts.items()}, rel, sha


# ======================================================================================
# 参数/模板/守卫（零连接）
# ======================================================================================
class ParamGuardTests(unittest.TestCase):
    def test_unknown_param_is_refused_before_any_connection(self):
        for bad in ({"sql": "SELECT 1"}, {"db": "commerce_dw"}, {"path": "C:/x"}, {"threshold": "0.5"}, {"limit": 10}):
            env = A.run_tool("rfm_segment", start=START, as_of=AS_OF, **bad)
            self.assertEqual(env["status"], "refused", bad)
            self.assertEqual(env["refusal"]["code"], "param_unknown")
            self.assertEqual(env["sql_executed"], [])
            self.assertFalse(env["connection_opened"])

    def test_window_and_enum_refusals(self):
        cases = [
            ({"start": AS_OF, "as_of": START}, "as_of_before_start"),
            ({"start": START, "as_of": "2018-13-01"}, "as_of_not_date"),
            ({"start": START, "as_of": "20181201"}, "as_of_not_date"),  # 非 ASCII 规范形式
            ({"start": START, "as_of": AS_OF, "lookback_days": 45}, "lookback_days_invalid"),
            ({"start": START, "as_of": AS_OF, "lookback_days": True}, "lookback_days_invalid"),
            ({"start": START, "as_of": AS_OF, "tiers": "quartiles_4"}, "tiers_invalid"),
        ]
        for params, code in cases:
            env = A.run_tool("rfm_segment", **params)
            self.assertEqual(env["refusal"]["code"], code, params)
            self.assertEqual(env["sql_executed"], [])
        env = A.run_tool("abc_product", start=START, as_of=AS_OF, thresholds="cum70_90")
        self.assertEqual(env["refusal"]["code"], "thresholds_invalid")
        env = A.run_tool("abc_seller", start=START, as_of=AS_OF, unknown_key_policy="drop_silently")
        self.assertEqual(env["refusal"]["code"], "unknown_key_policy_invalid")
        self.assertEqual(A.run_tool("rfm_seg", start=START, as_of=AS_OF)["refusal"]["code"], "tool_invalid")

    def test_all_templates_render_and_pass_guard_with_b1_objects_only(self):
        """21 条渲染语句全部通过既有守卫；引用对象 ⊆ B1 四对象（均在父库）。"""
        n = 0
        for tool, params in (
            ("rfm_segment", dict(start=START, as_of=AS_OF, lookback_days=365)),
            ("customer_cohort_retention", dict(cohort_start="2017-01-01", cohort_end="2017-04-01", as_of="2018-01-01")),
            ("abc_product", dict(start=START, as_of=AS_OF)),
            ("abc_category", dict(start=START, as_of=AS_OF)),
            ("abc_seller", dict(start=START, as_of=AS_OF)),
        ):
            stmts, rel, sha = _render_all(tool, **params)
            self.assertEqual(sha, A._sha_file(REPO / rel))
            for name, sql in stmts.items():
                g = A.guard(sql, DB)
                self.assertTrue(g.ok, (tool, name))
                for v in g.referenced_views:
                    db_, obj = v.split(".")
                    self.assertEqual(db_, DB)
                    self.assertIn(obj, A.B1_OBJECTS)
                self.assertNotIn(";", sql)
                self.assertIsNone(re.search(r":[a-z_]+", sql))
                n += 1
        self.assertEqual(n, 25)  # rfm 6 + cohort 4 + product 4 + category 7 + seller 4（含 *_missing_ts 对账语句）
        self.assertTrue(
            A.B1_OBJECTS
            <= {
                "dwd_fact_order",
                "dwd_fact_order_item",
                "dim_customer",
                "bridge_order_category",
                "dwd_fact_payment",
                "dwd_fact_review",
                "m4_v_order_scope",
                "m4_v_review_evidence",
                "m4_v_review_evidence_v2",
                "dwd_rt_rc2_0b5eedc0ffee",
            }
        )

    def test_guard_rejects_foreign_object_placeholder_and_writes(self):
        """守卫负向：非白名单对象 / 占位符 / 写语句 → guard_rejected（既有 sql_guard 真实拒绝）。"""
        for sql in (
            f"SELECT COUNT(*) FROM `{DB}`.`dim_product`",
            "SELECT COUNT(*) FROM `commerce_dw`.`dwd_fact_order`",
            f"SELECT COUNT(*) FROM `{DB}`.`dwd_fact_order` WHERE order_id = :x",
            f"DELETE FROM `{DB}`.`dwd_fact_order`",
            f"SELECT COUNT(*) FROM `{DB}`.`dwd_fact_order`; SELECT 1",
        ):
            with self.assertRaises(A.SurfaceRefused) as cm:
                A.guard(sql, DB)
            self.assertEqual(cm.exception.code, "guard_rejected", sql)
        # 占位符残留/花括号残留：渲染器自身拒绝
        with self.assertRaises(A.SurfaceRefused):
            A.render("SELECT :missing FROM {CAND_DB}.dwd_fact_order", db=DB, literals={})
        with self.assertRaises(A.SurfaceRefused):
            A.render("SELECT 1 FROM {CAND_DB}.dwd_fact_order; DROP TABLE x", db=DB, literals={})

    def test_no_payment_or_freight_or_date_level_cutoff_in_templates(self):
        """X-N1 / B1-ASOF-TIMESTAMP（B1 口径断言）。M6-B2 R5：本断言是 B1 专属（B1 五工具不观察 payment/review），
        限定到 B1 五模板；B2 工具（logistics/anomaly/sales）按其合同使用 payment/review/视图，由 tests/test_ops_analysis_tools.py 覆盖。"""
        for rel in (A.TEMPLATES[t] for t in A.B1_TOOLS):
            txt = (REPO / rel).read_text(encoding="utf-8")
            body = "\n".join(ln for ln in txt.splitlines() if not ln.strip().startswith("--"))
            self.assertNotIn("payment_value", body)
            self.assertNotIn("freight_value", body)
            self.assertNotIn("payment_amount_sum", body)
            self.assertNotIn("delivered_date", body)  # DATE 级列（m4_v_order_scope）不出现
            self.assertNotIn("m4_v_order_scope", body)
            self.assertIn("order_delivered_customer_date <", body)
        for rel in (
            "services/sql/analysis_rfm.sql",
            "services/sql/analysis_abc_product.sql",
            "services/sql/analysis_abc_seller.sql",
        ):
            body = "\n".join(
                ln for ln in (REPO / rel).read_text(encoding="utf-8").splitlines() if not ln.strip().startswith("--")
            )
            self.assertIn("i.price_valid = 1", body)

    def test_dependency_witnesses_match_root_scope(self):
        w = A._dependency_witnesses()
        self.assertTrue(all(v["match"] for v in w.values()))
        self.assertEqual(set(w), set(A.DEPENDENCY_WITNESSES))

    def test_connection_factory_must_be_callable(self):
        env = A.run_tool("abc_product", start=START, as_of=AS_OF, connection_factory="not-callable")
        self.assertEqual(env["refusal"]["code"], "connection_factory_required")
        self.assertEqual(env["sql_executed"], [])

    def test_cli_out_dir_restricted_to_authorized_output_dirs(self):
        """CLI 不收自由路径：--out-dir 只允许 root 授权的两个输出目录（相对、无 ..）；文件名由工具+参数摘要派生。"""
        import run_analysis as CLI

        ok = CLI._out_path(
            "docs/implementation/M6-B1/implementation/evidence", "abc_product", {"start": START, "as_of": AS_OF}
        )
        rel = ok.relative_to(REPO).as_posix()
        self.assertTrue(rel.startswith("docs/implementation/M6-B1/implementation/evidence/abc_product_"), rel)
        self.assertTrue(ok.name.endswith(".json") and len(ok.stem.split("_")[-1]) == 10)
        ok2 = CLI._out_path("Temp/kb514_author/M6-B1/implementation", "rfm_segment", {"start": START, "as_of": AS_OF})
        self.assertTrue(
            ok2.relative_to(REPO).as_posix().startswith("Temp/kb514_author/M6-B1/implementation/rfm_segment_")
        )
        self.assertEqual(CLI._out_path(None, "abc_seller", {}), None)  # 默认不写文件
        for bad in (
            "../x",
            "E:/abs",
            "services",
            "docs/implementation/M6-B1/contract-draft",
            "Temp/other_author",
            "ops/analysis",
        ):
            with self.assertRaises(A.SurfaceRefused) as cm:
                CLI._out_path(bad, "abc_product", {"start": START, "as_of": AS_OF})
            self.assertEqual(cm.exception.code, "out_dir_invalid", bad)
        self.assertEqual(
            CLI.ALLOWED_OUT_DIRS, ("docs/implementation/M6-B1/implementation", "Temp/kb514_author/M6-B1/implementation")
        )


# ======================================================================================
# 纯函数：精确三分位（fixture，验证性质）
# ======================================================================================
class TercileRuleTests(unittest.TestCase):
    def test_direction_lower_r_better_higher_f_m_better(self):
        r = [10, 20, 30, 40, 50, 60]
        t, deg = A.tercile_assign(r, "lower")
        self.assertEqual(t, [1, 1, 2, 2, 3, 3])
        self.assertFalse(deg)  # 低 R → 档 1
        t, _ = A.tercile_assign(r, "higher")
        self.assertEqual(t, [3, 3, 2, 2, 1, 1])  # 高 F/M → 档 1

    def test_same_value_same_tier_even_across_cut(self):
        vals = [1, 1, 1, 9]
        t, deg = A.tercile_assign(vals, "lower")
        self.assertEqual(t, [1, 1, 1, 3])  # 同值 1 整体档 1（b=0*3<4）；9：b=3，3*3<8? 否 → 3
        self.assertFalse(deg)
        self.assertEqual(len(set(t[:3])), 1)

    def test_degenerate_all_same_value(self):
        t, deg = A.tercile_assign([7] * 5, "higher")
        self.assertEqual(t, [2] * 5)
        self.assertTrue(deg)

    def test_tiny_population_deterministic(self):
        self.assertEqual(A.tercile_assign([], "lower"), ([], False))
        self.assertEqual(A.tercile_assign([5], "lower"), ([2], True))  # n=1 退化
        self.assertEqual(A.tercile_assign([5, 9], "lower"), ([1, 2], False))  # n=2 两值
        self.assertEqual(A.tercile_assign([5, 9], "higher"), ([2, 1], False))
        self.assertEqual(A.tercile_assign([5, 6, 7], "lower"), ([1, 2, 3], False))  # n=3 三值
        self.assertEqual(
            A.tercile_assign([5, 5, 7], "lower"), ([1, 1, 3], False)
        )  # n=3: b(5)=0→1; b(7)=2, 2*3<6 否 → 3（无中间档，同值同档）

    def test_exact_cut_examples(self):
        # n=9 三值各 3：b(v)=0,3,6 → 0<3→1；3<6→2；6≥6→3
        t, _ = A.tercile_assign([1] * 3 + [2] * 3 + [3] * 3, "lower")
        self.assertEqual(t, [1] * 3 + [2] * 3 + [3] * 3)
        # n=10: b*3<n ⇔ b<3.33 → b∈{0..3} 档 1；b*3<20 ⇔ b<6.67 → b∈{4,5,6} 档 2；b≥7 档 3
        t, _ = A.tercile_assign(list(range(10)), "lower")
        self.assertEqual(t, [1, 1, 1, 1, 2, 2, 2, 3, 3, 3])

    def test_collapse_flag_on_skewed_dimension(self):
        vals = [1] * 97 + [2, 3, 4]  # 97% 同值：全员档 1（高优）——塌缩而非退化
        t, deg = A.tercile_assign(vals, "higher")
        self.assertEqual(set(t), {1})
        self.assertFalse(deg)
        rng = A.tier_ranges([10, 20, 30], [1, 2, 3])
        self.assertEqual(rng, {"1": [10, 10], "2": [20, 20], "3": [30, 30]})


# ======================================================================================
# 纯函数：ABC 分层（fixture）
# ======================================================================================
class AbcTierTests(unittest.TestCase):
    def _rows(self, pairs):
        return [{"key": k, "amount": Decimal(str(a))} for k, a in pairs]

    def test_boundary_row_belongs_by_cum_before(self):
        """草稿 ABC-P3 端点例：[50,30,20] total 100 → cum_before 0/50/80 → 整行归属 A,A,B（第三行 cum_before=0.80 仍属 B 的前一累计规则：
        第三行由其 cum_before=80 决定为 B；跨 80% 的行是第二行（cum_after=80），下一档首行 = 第三行）。"""
        res = A.abc_tier(
            self._rows([("a", 50), ("b", 30), ("c", 20)]), (Decimal(80), Decimal(95)), "row_unknown_keep", "(unknown)"
        )
        self.assertEqual([r["tier"] for r in res["rows"]], ["A", "A", "B"])
        self.assertEqual([r["cum_before"] for r in res["rows"]], [Decimal(0), Decimal(50), Decimal(80)])
        self.assertEqual(res["tier_sums"], {"A": Decimal(80), "B": Decimal(20), "C": Decimal(0)})
        self.assertEqual(len(res["boundary_rows"]), 2)  # 跨 80% 的行 b；跨 95% 的行 c
        b, c = res["boundary_rows"]
        self.assertEqual(
            (b["key"], b["boundary"], b["tier"], b["cum_share_after"], b["next_tier_first_key"], b["next_tier"]),
            ("b", "A", "A", Decimal("0.8"), "c", "B"),
        )
        self.assertEqual(
            (c["key"], c["boundary"], c["tier"], c["cum_share_before"], c["next_tier_first_key"]),
            ("c", "B", "B", Decimal("0.8"), None),
        )
        self.assertTrue(res["conservation_ok"])

    def test_stable_tie_order_key_asc(self):
        res = A.abc_tier(
            self._rows([("z", 40), ("a", 40), ("m", 20)]), (Decimal(80), Decimal(95)), "row_unknown_keep", "(unknown)"
        )
        self.assertEqual([r["key"] for r in res["rows"]], ["a", "z", "m"])
        self.assertEqual([r["tier"] for r in res["rows"]], ["A", "A", "B"])
        self.assertEqual(res["tier_sums"]["A"], Decimal(80))

    def test_zero_amount_falls_to_c_and_conserves(self):
        res = A.abc_tier(
            self._rows([("a", 60), ("b", 40), ("z0", 0)]), (Decimal(80), Decimal(95)), "row_unknown_keep", "(unknown)"
        )
        self.assertEqual(res["rows"][-1]["tier"], "C")
        self.assertEqual(res["tier_counts"]["C"], 1)
        self.assertTrue(res["conservation_ok"])

    def test_unknown_key_keep_and_exclude_both_conserve(self):
        rows = self._rows([("a", 70), ("(unknown)", 20), ("b", 10)])
        keep = A.abc_tier(rows, (Decimal(80), Decimal(95)), "row_unknown_keep", "(unknown)")
        self.assertEqual(keep["n_unknown_keys"], 1)
        self.assertEqual(keep["total"], Decimal(100))
        self.assertTrue(keep["conservation_ok"])
        exc = A.abc_tier(rows, (Decimal(80), Decimal(95)), "row_unknown_exclude", "(unknown)")
        self.assertEqual(exc["total"], Decimal(80))
        self.assertEqual(exc["n_unknown_amount"], Decimal(20))
        self.assertEqual(exc["total"] + exc["excluded_amount"], Decimal(100))
        self.assertTrue(exc["conservation_ok"])
        self.assertNotIn("(unknown)", [r["key"] for r in exc["rows"]])

    def test_all_zero_is_empty_population_not_ratio(self):
        res = A.abc_tier(self._rows([("a", 0), ("b", 0)]), (Decimal(80), Decimal(95)), "row_unknown_keep", "(unknown)")
        self.assertEqual(res["status"], "empty_population")
        self.assertEqual(res["rows"], [])
        self.assertIsNone(res["tier_shares"]["A"])

    def test_negative_amount_refused(self):
        with self.assertRaises(A.SurfaceRefused) as cm:
            A.abc_tier(self._rows([("a", 5), ("b", -1)]), (Decimal(80), Decimal(95)), "row_unknown_keep", "(unknown)")
        self.assertEqual(cm.exception.code, "negative_amount")

    def test_real_boundary_values_from_prior_run_reproduce(self):
        """草稿 ABC-P3 端点例：[50,30,20] → A,A,B；Σ tier_sums == total（未舍入）；跨 80% 行 cum_after=0.80，下一档首行 p3。"""
        res = A.abc_tier(
            self._rows([("p1", 50), ("p2", 30), ("p3", 20)]), (Decimal(80), Decimal(95)), "row_unknown_keep", "x"
        )
        self.assertEqual(res["tier_sums"]["A"] + res["tier_sums"]["B"] + res["tier_sums"]["C"], Decimal(100))
        b = res["boundary_rows"][0]
        self.assertEqual((b["key"], b["cum_share_after"], b["next_tier_first_key"]), ("p2", Decimal("0.8"), "p3"))


# ======================================================================================
# 真实 DW（经 f92 只读工厂 + sql_guard）
# ======================================================================================
@unittest.skipUnless(
    DORIS_UP, "Doris/f92 readonly profile not ready — real_sql cases skipped (fixture cases still ran)"
)
class RealDorisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rfm = A.run_tool("rfm_segment", start=START, as_of=AS_OF)
        cls.rfm_lb = A.run_tool("rfm_segment", start=START, as_of=AS_OF, lookback_days=365)
        cls.prod = A.run_tool("abc_product", start=START, as_of=AS_OF)
        cls.sell = A.run_tool("abc_seller", start=START, as_of=AS_OF)

    def test_rfm_positive_conserves_and_reconciles_anchors(self):
        e = self.rfm
        self.assertEqual(e["status"], "ok", e.get("refusal"))
        self.assertTrue(all(v["ok"] for v in e["verification"]), e["verification"])
        self.assertEqual(e["as_of_ts"], "2018-12-01 00:00:00")
        self.assertEqual(e["window"]["effective_start"], START)
        ga = e["global_anchor_check"]
        self.assertFalse(ga["compared"])  # 8 条 delivered 但送达时间 NULL → 谓词不与 M01 完全一致
        rec = ga["reconciliation_with_exclusions"]
        self.assertTrue(rec["applicable"] and rec["m01_reconciled"] and rec["m02_reconciled"])
        self.assertEqual(Decimal(rec["window_plus_exclusion_amount"]), Decimal(ga["anchors"]["m01_delivered_revenue"]))
        self.assertEqual(rec["window_plus_exclusion_orders"], ga["anchors"]["m02_delivered_orders"])
        self.assertEqual(e["exclusions"]["n_delivered_missing_ts"], rec["excluded_null_delivery_ts_orders"])
        self.assertEqual(
            e["provenance"]["parent_data_version"], "514423729791a8eb73e88c7bbfca4795405552728e42f1e0751e3bf9afc163f0"
        )
        self.assertEqual(e["provenance"]["plan_sha256"], A.PLAN_SHA256_EXPECTED)
        self.assertEqual(
            e["provenance"]["factory_public_status"]["target"]["data_version"], e["provenance"]["parent_data_version"]
        )

    def test_rfm_independent_sql_reconciliation(self):
        """独立手写 SQL（非模板写法）：窗内 delivered 可观察订单数/金额（不接 dim）与映射客户数 == envelope。"""
        e = self.rfm
        w = (
            "o.order_status='delivered' AND o.order_delivered_customer_date IS NOT NULL "
            "AND o.order_delivered_customer_date < '2018-12-01 00:00:00' "
            "AND o.order_purchase_timestamp >= '2016-01-01 00:00:00' AND o.order_purchase_timestamp < '2018-12-01 00:00:00'"
        )
        r1 = _live_rows(
            f"SELECT COUNT(DISTINCT o.order_id) AS n_orders, COALESCE(SUM(i.price),0) AS amt FROM `{DB}`.dwd_fact_order o "
            f"JOIN `{DB}`.dwd_fact_order_item i ON i.order_id=o.order_id AND i.price_valid=1 WHERE {w}"
        )[0]
        r2 = _live_rows(
            f"SELECT COUNT(DISTINCT c.customer_unique_id) AS n_cust FROM `{DB}`.dwd_fact_order o "
            f"JOIN `{DB}`.dim_customer c ON c.customer_id=o.customer_id WHERE {w} "
            f"AND c.customer_unique_id IS NOT NULL AND c.customer_unique_id <> ''"
        )[0]
        self.assertEqual(int(r1["n_orders"]), e["populations"]["n_orders_with_items_window"])
        self.assertEqual(Decimal(r1["amt"]), Decimal(e["amounts"]["amount_window"]))
        self.assertEqual(int(r2["n_cust"]), e["populations"]["population_count"])
        self.assertEqual(e["exclusions"]["n_delivered_on_or_after_asof"], 0)  # 全历史 as_of：无 as_of 当日/之后送达

    def test_rfm_rows_are_consistent_with_tiers(self):
        e = self.rfm
        rows = e["rows"]
        self.assertEqual(len(rows), e["populations"]["population_count"])
        by_r = {}
        for r in rows:
            by_r.setdefault(r["R_days"], set()).add(r["R_tier"])
        self.assertTrue(all(len(v) == 1 for v in by_r.values()))  # 同值同档
        self.assertTrue(all(Decimal(r["M_amount"]) >= 0 and r["F_orders"] >= 1 and r["R_days"] >= 0 for r in rows))
        self.assertIn("F", e["collapsed_dims"])  # 97% 客户 F=1 → 塌缩（如实标注）
        self.assertEqual(e["degenerate_dims"], [])

    def test_rfm_lookback_explicit_intersection(self):
        """B1-LOOKBACK-WINDOW：effective_start = max(start, as_of-365) = 2017-12-01；被交集排除的订单/金额显式计数且守恒。"""
        e = self.rfm_lb
        self.assertEqual(e["window"]["lookback_bound_start"], "2017-12-01")
        self.assertEqual(e["window"]["effective_start"], "2017-12-01")
        self.assertTrue(e["window"]["lookback_bound_applied"])
        self.assertLess(e["populations"]["population_count"], self.rfm["populations"]["population_count"])
        self.assertGreater(e["exclusions"]["n_orders_outside_effective_window"], 0)
        self.assertEqual(
            Decimal(e["exclusions"]["amount_outside_effective_window"])
            + Decimal(e["amounts"]["amount_sum_population"]),
            Decimal(self.rfm_lb["amounts"]["amount_window"]),
        )
        self.assertEqual(e["amounts"]["amount_window"], self.rfm["amounts"]["amount_window"])
        self.assertTrue(all(v["ok"] for v in e["verification"]))
        self.assertTrue(all(r["R_days"] <= 365 for r in e["rows"]))  # 窗口内 R <= (as_of - eff_start)

    def test_abc_product_and_seller_positive(self):
        for e, key in ((self.prod, "product_key"), (self.sell, "seller_key")):
            self.assertEqual(e["status"], "ok", e.get("refusal"))
            self.assertTrue(all(v["ok"] for v in e["verification"]))
            self.assertEqual(e["key_name"], key)
            ts = sum(Decimal(v) for v in e["tier_sums"].values())
            self.assertEqual(ts, Decimal(e["amounts"]["total"]))
            self.assertEqual(Decimal(e["amounts"]["total"]), Decimal(e["amounts"]["amount_window_control"]))
            rec = e["global_anchor_check"]["reconciliation_with_exclusions"]
            self.assertTrue(rec["m01_reconciled"] and rec["m02_reconciled"])
            self.assertTrue(all(Decimal(r["cum_before"]) <= Decimal(r["cum_after"]) for r in e["rows"]))
            self.assertTrue(all(r["tier"] in "ABC" for r in e["rows"]))
            self.assertTrue(
                all(
                    Decimal(b["cum_share_before"]) < 1 and Decimal(b["cum_share_after"]) <= 1
                    for b in e["boundary_rows"]
                )
            )
            self.assertTrue(
                all(b["next_tier_first_key"] is None or b["next_tier"] >= b["tier"] for b in e["boundary_rows"])
            )

    def test_cross_tool_amount_consistency(self):
        """X-P1：RFM ΣM == ABC product Σ == ABC seller Σ == 控制窗金额（同口径 price_valid=1）。"""
        a = Decimal(self.rfm["amounts"]["amount_sum_population"])
        self.assertEqual(a, Decimal(self.prod["amounts"]["total"]))
        self.assertEqual(a, Decimal(self.sell["amounts"]["total"]))

    def test_negative_as_of_before_start_zero_connection(self):
        env = A.run_tool("rfm_segment", start="2018-12-01", as_of="2018-01-01")
        self.assertEqual(env["refusal"]["code"], "as_of_before_start")
        self.assertEqual(env["sql_executed"], [])
        self.assertFalse(env["connection_opened"])

    def test_empty_population_is_status_not_error(self):
        """RFM-P8：窗内无 delivered 订单 → status=empty_population（非错误），rows=[]，不造分档。"""
        e = A.run_tool("rfm_segment", start="2018-11-01", as_of="2018-12-01")
        self.assertEqual(e["status"], "empty_population", e.get("refusal"))
        self.assertEqual(e["rows"], [])
        self.assertEqual(e["populations"]["population_count"], 0)
        self.assertEqual(e["tier_counts"], {"R": {}, "F": {}, "M": {}})
        self.assertTrue(all(v["ok"] for v in e["verification"]))
        self.assertFalse(
            e["global_anchor_check"]["reconciliation_with_exclusions"]["applicable"]
        )  # start > floor：锚不适用

    def test_negative_dv_drift_refuses_before_connection(self):
        """X-N2：父 DV 与 profile 公开 DV 不一致 → dv_drift（零 SQL、零连接）。"""
        orig = A._verified_parent
        drifted = dict(orig())
        drifted["parent_data_version"] = "f" * 64
        try:
            A._verified_parent = lambda: drifted
            env = A.run_tool("abc_product", start=START, as_of=AS_OF)
        finally:
            A._verified_parent = orig
        self.assertEqual(env["refusal"]["code"], "dv_drift")
        self.assertEqual(env["sql_executed"], [])
        self.assertFalse(env["connection_opened"])

    def test_negative_guard_rejection_zero_connection(self):
        """守卫拒绝 → 零执行零连接：临时把 A.validate_sql 换成'非 B1 对象白名单'的包装（仅测试进程内），证明拒绝路径不触碰真库。"""
        orig = A.validate_sql
        try:
            A.validate_sql = lambda sql, **kw: orig(sql, **{**kw, "allowed_views": frozenset({"dim_product"})})
            env = A.run_tool("abc_seller", start=START, as_of=AS_OF)
        finally:
            A.validate_sql = orig
        self.assertEqual(env["status"], "refused")
        self.assertEqual(env["refusal"]["code"], "guard_rejected")
        self.assertEqual(env["sql_executed"], [])
        self.assertFalse(env["connection_opened"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
