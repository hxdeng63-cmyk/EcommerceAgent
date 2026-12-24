"""M6-B2 revision2 tests/test_ops_analysis_tools.py — logistics_compare / anomaly_scan / sales_decomp.

revision2（修复独审 B-1 / NB-4 / NB-5）：
  * fixture（synthetic，明确标注）：review_event_v1 事件资格（晚评论遮早评论、NULL 日期、日期矛盾、精确午夜、无评分、D04 排序先过滤后选）、
    robust_z_mad_v2（None 基线、有效基线 <3、常量 MAD、空目标）、注入工厂来源标志（NB-4）、模板/规则版本静态断言。
  * real_sql（真实 DW，经 f92 只读工厂 + sql_guard；未就绪则 skip）：历史 cutoff 2016-12-15 / 2018-01-01 / 2017-06-01 与全窗 2018-12-01；
    Python 镜像独立交叉核对（手写 SQL 取原始评论行 → 规则镜像 → 逐组比较）；与 r1 证据在行仍合格处对账；真实午夜见证；sales 不变。
合成行只验证性质，绝不冒充真实 DW。不写文件；不启动子进程；-B 无 pycache；不读私有 profile。
"""

from __future__ import annotations

import datetime as _dt
import json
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
F92_TEN = {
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
R1_EVIDENCE = REPO / "docs/implementation/M6-B2/implementation/evidence"  # r1 证据只读（对账用）
SALES_TEMPLATE_SHA_R1 = "3123ca4ad1ee15c4ea520f34f6bb98ed0f56b511a59c7b37a2672e8fbbd12eee"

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


def _render_all(tool: str, **params):
    P = A.validate_params(tool, params)
    D = _dt.date.fromisoformat
    as_of = D(P["as_of"])
    lit = {"as_of_ts": A._lit_ts(as_of)}
    if tool == "logistics_compare":
        lit["start_ts"] = A._lit_ts(D(P["start"]))
    elif tool == "anomaly_scan":
        t = _dt.date(int(P["target_month"][:4]), int(P["target_month"][5:7]), 1)
        lit.update(
            start_ts=A._lit_ts(D(P["start"])),
            target_start_ts=A._lit_ts(t),
            target_end_ts=A._lit_ts(A._month_add(P["target_month"] + "-01", 1)),
        )
    else:
        lit.update(
            start_a_ts=A._lit_ts(D(P["start_a"])),
            end_a_ts=A._lit_ts(D(P["end_a"])),
            start_b_ts=A._lit_ts(D(P["start_b"])),
            end_b_ts=A._lit_ts(D(P["end_b"])),
        )
    stmts, rel, sha = A.load_template(tool)
    return {n: A.render(s, db=DB, literals=lit) for n, s in stmts.items()}, rel, sha


def _rv(key, score, valid, creation, answer):
    return {
        "review_key": key,
        "review_score": score,
        "score_valid": valid,
        "review_creation_date": creation,
        "review_answer_timestamp": answer,
    }


# ======================================================================================
# review_event_v1（synthetic fixture）
# ======================================================================================
class ReviewEventPolicyTests(unittest.TestCase):
    AS_OF = _dt.datetime(2016, 12, 15, 0, 0, 0)

    def test_status_classes(self):
        D = _dt.datetime
        self.assertEqual(A.review_event_status(D(2016, 12, 1), D(2016, 12, 14, 23, 59, 59), self.AS_OF), "observed")
        self.assertEqual(A.review_event_status(None, D(2016, 12, 14), self.AS_OF), "unknown_timestamp")  # 创建时间缺失
        self.assertEqual(
            A.review_event_status(D(2016, 12, 1), None, self.AS_OF), "unknown_timestamp"
        )  # answer 缺失（问卷创建时间不是已知时间）
        self.assertEqual(A.review_event_status(D(2016, 12, 14), D(2016, 12, 13), self.AS_OF), "date_contradiction")
        self.assertEqual(
            A.review_event_status(D(2016, 12, 15, 0, 0, 0), D(2016, 12, 15, 0, 0, 0), self.AS_OF), "future_event"
        )  # 精确午夜 → 排除（严格 <）
        self.assertEqual(
            A.review_event_status(D(2016, 12, 1), D(2016, 12, 15, 0, 0, 0), self.AS_OF), "future_event"
        )  # answer 恰在午夜
        self.assertEqual(
            A.review_event_status(D(2016, 12, 15, 0, 0, 0), D(2016, 12, 15, 0, 0, 0), self.AS_OF.replace(year=2017)),
            "observed",
        )  # 午夜严格小于下一个 as_of
        self.assertEqual(
            A.review_event_status(D(2016, 12, 1), D(2016, 12, 14, 23, 59, 59), self.AS_OF.replace(second=0)), "observed"
        )

    def test_late_future_answer_does_not_shadow_earlier_eligible(self):
        """B-1 核心：晚的未来 answer 不能遮住早的合格 answer；全历史 D04 会选晚的（score 1 → 差评），资格过滤后选早的（score 5 → 非差评）。"""
        D = _dt.datetime
        rows = [
            _rv("a", 5, 1, D(2016, 12, 1), D(2016, 12, 10)),
            _rv("b", 1, 1, D(2016, 12, 10), D(2016, 12, 20)),
        ]  # b 的 answer 在 as_of 之后
        sel = A.select_representative(rows, self.AS_OF)
        self.assertEqual(sel["score"], 5)
        self.assertEqual(sel["excluded"], {"future_event": 1})
        full_history = A.select_representative(rows, D(2017, 1, 1))  # 对照：as_of 推后后 b 成为代表
        self.assertEqual(full_history["score"], 1)

    def test_d04_ordering_among_eligible_only(self):
        D = _dt.datetime
        rows = [
            _rv("k1", 4, 1, D(2016, 12, 1), D(2016, 12, 5)),
            _rv("k2", 2, 1, D(2016, 12, 1), D(2016, 12, 9)),
            _rv("k3", 1, 1, D(2016, 12, 1), D(2016, 12, 9)),
        ]  # 最新 answer 胜出；k2/k3 同 answer → review_key DESC → k3
        self.assertEqual(A.select_representative(rows, self.AS_OF)["score"], 1)
        self.assertEqual(A.select_representative(rows[:2], self.AS_OF)["score"], 2)
        self.assertEqual(A.select_representative([rows[0]], self.AS_OF)["score"], 4)
        only_future = [_rv("k9", 1, 1, D(2016, 12, 14), D(2016, 12, 20))]
        self.assertIsNone(
            A.select_representative(only_future, self.AS_OF)["score"]
        )  # 只有未来事件 → 无评分（不是 0 分）

    def test_no_valid_score_is_observed_but_unrated(self):
        D = _dt.datetime
        rows = [_rv("i1", None, 0, D(2016, 12, 1), D(2016, 12, 5))]  # 无效评分：已观察评论行，但不产生代表
        sel = A.select_representative(rows, self.AS_OF)
        self.assertIsNone(sel["score"])
        self.assertEqual(sel["excluded"], {})
        self.assertEqual(sel["n_events"], 1)

    def test_exact_midnight_last_second(self):
        D = _dt.datetime
        rows = [
            _rv("m1", 1, 1, D(2016, 12, 14), D(2016, 12, 15, 0, 0, 0)),
            _rv("m2", 5, 1, D(2016, 12, 14), D(2016, 12, 14, 23, 59, 59)),
        ]
        sel = A.select_representative(rows, self.AS_OF)
        self.assertEqual(sel["score"], 5)
        self.assertEqual(sel["excluded"], {"future_event": 1})


# ======================================================================================
# robust_z_mad_v2（synthetic fixture）+ Wilson
# ======================================================================================
class RobustRuleV2Tests(unittest.TestCase):
    def test_none_baseline_is_not_typeerror_nor_zero(self):
        base = [Decimal(10), None, Decimal(12), None, Decimal(11), Decimal(13), Decimal(12)]
        r = A.robust_rule(Decimal(20), base, "2.5")
        self.assertEqual(r["status"], "evaluated")
        self.assertEqual(r["baseline_n_valid"], 5)
        self.assertEqual(r["baseline_n_dropped_none"], 2)
        self.assertEqual(r["median"], Decimal(12))
        self.assertEqual(r["mad"], Decimal(1))
        self.assertTrue(r["anomaly"])

    def test_fewer_than_three_valid_is_unavailable(self):
        r = A.robust_rule(Decimal(20), [Decimal(1), Decimal(2), None, None, None], "2.5")
        self.assertEqual(r["status"], "baseline_unavailable")
        self.assertIsNone(r["anomaly"])
        self.assertEqual(r["baseline_n_valid"], 2)
        self.assertEqual(r["baseline_n_dropped_none"], 3)
        self.assertNotIn("threshold", r)
        self.assertEqual(A.robust_rule(Decimal(1), [], "2.5")["status"], "baseline_unavailable")
        self.assertEqual(
            A.robust_rule(Decimal(1), [None, None, None, None], "2.5")["status"], "baseline_unavailable"
        )  # 全 None → 不是 0，不 TypeError

    def test_constant_mad_and_empty_target_preserved(self):
        self.assertEqual(A.robust_rule(Decimal(5), [Decimal(7)] * 4, "2.5")["status"], "constant_or_zero_scale")
        self.assertEqual(A.robust_rule(Decimal(5), [Decimal(0)] * 4, "2.5")["status"], "constant_or_zero_scale")
        self.assertEqual(
            A.robust_rule(None, [Decimal(1), Decimal(2), Decimal(3), Decimal(4)], "2.5")["status"],
            "undefined_denominator",
        )
        self.assertEqual(
            A.robust_rule(None, [Decimal(1), None], "2.5")["status"], "baseline_unavailable"
        )  # 基线不足优先于分母未定义

    def test_rule_version_distinct(self):
        self.assertEqual(A.ANOMALY_RULE["method"], "robust_z_mad_v2")
        self.assertEqual(
            A.RULE_VERSION_BY_TOOL, {"logistics_compare": "analysis_rules_v2", "anomaly_scan": "analysis_rules_v2"}
        )
        for t in A.B1_TOOLS + ("sales_decomp",):
            self.assertEqual(A.RULE_VERSION_BY_TOOL.get(t, A.RULE_VERSION), "analysis_rules_v1")
        self.assertEqual(A.REVIEW_EVENT_POLICY["version"], "review_event_v1")


class WilsonTests(unittest.TestCase):
    def test_known_values_and_bounds(self):
        lo, hi = A.wilson_interval(0, 10)
        self.assertAlmostEqual(lo, 0.0, places=9)
        self.assertAlmostEqual(hi, 0.2775, places=3)
        lo, hi = A.wilson_interval(5, 10)
        self.assertAlmostEqual(lo, 0.2366, places=3)
        self.assertAlmostEqual(hi, 0.7634, places=3)
        lo, hi = A.wilson_interval(10, 10)
        self.assertAlmostEqual(lo, 0.7225, places=3)
        self.assertAlmostEqual(hi, 1.0, places=9)
        self.assertEqual(A.wilson_interval(0, 0), (None, None))

    def test_zero_rated_is_not_zero_rate(self):
        g = A.group_stats(0, 0)
        self.assertIsNone(g["rate"])
        self.assertEqual((g["wilson_lo"], g["wilson_hi"]), (None, None))


# ======================================================================================
# sales_decomp（unchanged rule）+ 月序列
# ======================================================================================
class SalesDecomposeTests(unittest.TestCase):
    def _r(self, c, f, q, a, o=1):
        return {"category": c, "translated_flag": f, "qty": q, "amount": a, "orders": o}

    def test_present_both_new_lost_identity(self):
        ra = [self._r("x", 1, 10, Decimal(100)), self._r("gone", 0, 3, Decimal(30))]
        rb = [self._r("x", 1, 12, Decimal(144)), self._r("new", 1, 5, Decimal(50))]
        res = A.sales_decompose(ra, rb)
        t = res["totals"]
        self.assertEqual(t["volume"], Decimal(20))
        self.assertEqual(t["price"], Decimal(24))
        self.assertEqual(t["new"], Decimal(50))
        self.assertEqual(t["lost"], Decimal(-30))
        self.assertEqual(t["volume"] + t["price"] + t["new"] + t["lost"] + t["residual"], t["delta"])
        self.assertTrue(res["conservation_ok"])
        with self.assertRaises(A.SurfaceRefused) as cm:
            A.sales_decompose([self._r("x", 1, 1, Decimal(1)), self._r("x", 0, 1, Decimal(1))], [])
        self.assertEqual(cm.exception.code, "category_flag_conflict")

    def test_sales_template_unchanged(self):
        self.assertEqual(A._sha_file(REPO / A.TEMPLATES["sales_decomp"]), SALES_TEMPLATE_SHA_R1)  # SQL 只读、字节未变


class MonthSeriesTests(unittest.TestCase):
    def test_assemble_uses_rep_and_observed_reviews(self):
        orders = [{"ym": "2018-01", "delivered_orders": 10, "m13_eligible_orders": 10, "late_orders": 2}]
        rep = [{"ym": "2018-01", "rated_orders": 8, "bad_1_2_orders": 4, "rep_score_sum": 30}]
        reviews = [{"ym": "2018-01", "review_rows_any": 9, "review_rows_valid": 8, "orders_with_review": 9}]
        M = A.assemble_months(
            orders,
            rep,
            reviews,
            [{"ym": "2018-01", "item_rows": 20, "amount": Decimal(200), "n_products": 5}],
            [],
            [],
            [],
        )
        m = M["2018-01"]
        self.assertEqual(
            (m["rated_orders"], m["bad_review_rate"], m["avg_rep_score"]), (8, Decimal("0.5"), Decimal("3.75"))
        )
        self.assertEqual((m["review_rows_any"], m["review_rows_valid"], m["orders_with_review"]), (9, 8, 9))
        M2 = A.assemble_months(orders, [], [], [], [], [], [])  # 无 rep 行 → rated 0、rate None（不是 0）
        self.assertEqual(M2["2018-01"]["rated_orders"], 0)
        self.assertIsNone(M2["2018-01"]["bad_review_rate"])


# ======================================================================================
# 参数 / 模板 / 静态 / NB-4
# ======================================================================================
class ParamTemplateProvenanceTests(unittest.TestCase):
    def test_param_refusals_zero_connection(self):
        cases = [
            (
                "logistics_compare",
                dict(start="2016-09-01", as_of="2018-12-01", interval="normal_95"),
                "interval_invalid",
            ),
            ("logistics_compare", dict(start="2018-12-01", as_of="2016-09-01"), "as_of_before_start"),
            (
                "anomaly_scan",
                dict(start="2016-09-01", as_of="2018-12-01", target_month="2018-13"),
                "target_month_invalid",
            ),
            (
                "anomaly_scan",
                dict(start="2016-09-01", as_of="2018-12-01", target_month="2019-05"),
                "target_month_not_fully_observable",
            ),
            (
                "anomaly_scan",
                dict(start="2016-09-01", as_of="2018-12-01", target_month="2018-05", k="2.2"),
                "k_invalid",
            ),
            (
                "sales_decomp",
                dict(
                    start_a="2018-02-01",
                    end_a="2018-01-01",
                    start_b="2018-01-01",
                    end_b="2018-03-01",
                    as_of="2018-12-01",
                ),
                "period_window_invalid",
            ),
        ]
        for tool, p, code in cases:
            env = A.run_tool(tool, **p)
            self.assertEqual(env["refusal"]["code"], code, (tool, p))
            self.assertEqual(env["sql_executed"], [])
            self.assertFalse(env["connection_opened"])
            self.assertEqual(env["stage"], "M6-B2")
            self.assertEqual(env["rule_version"], A.RULE_VERSION_BY_TOOL.get(tool, A.RULE_VERSION))
            self.assertEqual(env["provenance"]["connection_factory_injected"], False)
            self.assertEqual(env["data_provenance"], "readonly_factory:REAL_DW")

    def test_all_statements_guard_within_f92(self):
        n = 0
        for tool, p in (
            ("logistics_compare", dict(start="2016-09-15", as_of="2016-12-15")),
            (
                "anomaly_scan",
                dict(
                    start="2016-09-01",
                    as_of="2017-06-01",
                    target_month="2017-05",
                    metric="late_rate",
                    baseline_months=3,
                    k="3.0",
                ),
            ),
            (
                "sales_decomp",
                dict(
                    start_a="2017-11-01",
                    end_a="2018-01-01",
                    start_b="2018-01-01",
                    end_b="2018-03-01",
                    as_of="2018-12-01",
                ),
            ),
        ):
            stmts, rel, sha = _render_all(tool, **p)
            for _name, sql in stmts.items():
                g = A.guard(sql, DB)
                for v in g.referenced_views:
                    db_, obj = v.split(".")
                    self.assertEqual(db_, DB)
                    self.assertIn(obj, F92_TEN)
                n += 1
        self.assertEqual(n, 24)  # logistics 6 + anomaly 12 + sales 6

    def test_static_review_event_policy_in_templates(self):
        """资格过滤先于 D04 排序；视图评分字段不再读取；两工具评论谓词一致；无 dim 对象；非因果措辞。（只看 SQL 体，页眉说明不计）"""

        def body_of(rel):
            return "\n".join(
                ln for ln in (REPO / rel).read_text(encoding="utf-8").splitlines() if not ln.strip().startswith("--")
            )

        lg, an = body_of(A.TEMPLATES["logistics_compare"]), body_of(A.TEMPLATES["anomaly_scan"])
        for body in (lg, an):
            self.assertNotIn("rep_review_score_d04", body)
            self.assertNotIn("score_rated", body)  # 不再取视图全历史评分
            self.assertIn("r.review_creation_date IS NOT NULL", body)
            self.assertIn("r.review_answer_timestamp IS NOT NULL", body)
            self.assertIn("r.review_creation_date <= r.review_answer_timestamp", body)
            self.assertIn("r.review_creation_date < :as_of_ts", body)
            self.assertIn("r.review_answer_timestamp < :as_of_ts", body)
            for forbidden in (
                "dim_category",
                "dim_product",
                "dim_seller",
                "bridge_order_seller",
                "rep_review_score_dwd_max",
            ):
                self.assertNotIn(forbidden, body)
            self.assertNotIn("DATE(o.order_delivered_customer_date) <", body)
            self.assertNotIn("s.delivered_date <", body)
        # 资格谓词位于 ROW_NUMBER 子查询内部（先过滤后排序），即出现在外层选择条件 rn = 1 之前
        for body in (lg, an):
            self.assertLess(body.index("r.review_answer_timestamp < :as_of_ts"), body.index("rn = 1"))
            self.assertLess(body.index("ROW_NUMBER()"), body.index("rn = 1"))
        self.assertIn("NOT EXISTS", lg)  # 独立控制为反连接（非 ROW_NUMBER）
        src = (REPO / "services/analysis_surface.py").read_text(encoding="utf-8")
        self.assertIn("no causal claim", src)
        self.assertIn("NOT causal", src)
        for forbidden_key in ('"refund', '"exposure', '"cost_', '"english_name', '"category_name'):
            self.assertNotIn(forbidden_key, src, forbidden_key)

    def test_nb4_injected_factory_flagged_on_refusal_and_success(self):
        """NB-4：注入工厂 → 显式 SYNTHETIC 标志；受控拒绝与脚本化成功路径均带标志；fixture 绝不冒充真 DW。"""

        class FakeStatus:  # 受控拒绝：公开状态未就绪
            @staticmethod
            def public_status():
                return {"ready": False, "code": "FIXTURE_NOT_READY"}

        env = A.run_tool("logistics_compare", start="2016-09-15", as_of="2016-12-15", connection_factory=FakeStatus)
        self.assertEqual(env["refusal"]["code"], "factory_not_ready")
        self.assertTrue(env["provenance"]["connection_factory_injected"])
        self.assertEqual(env["data_provenance"], "injected_connection_factory:SYNTHETIC")
        self.assertIn("SYNTHETIC", env["provenance"]["provenance_source"])
        self.assertEqual(env["sql_executed"], [])

        class FakeCursor:  # 脚本化成功路径（SYNTHETIC 行）
            description = [("late_group",), ("orders_total",), ("rated_orders",), ("bad_1_2_orders",)]

            def execute(self, sql):
                if "NOT EXISTS" in sql or ("ROW_NUMBER" in sql and "late_group" in sql):
                    self.description = [("late_group",), ("orders_total",), ("rated_orders",), ("bad_1_2_orders",)]
                    self._rows = [("on_time", 10, 8, 3), ("late", 2, 2, 2)]
                elif "'observed'" in sql and "score_class" in sql:
                    self.description = [("event_status",), ("score_class",), ("n_review_rows",), ("n_orders",)]
                    self._rows = [("observed", "valid_score", 12, 10), ("future_event", "valid_score", 1, 1)]
                elif "m13_excluded_reason IS NULL" in sql:
                    self.description = [("reason",), ("is_delivered",), ("n",)]
                    self._rows = [("eligible", 1, 12)]
                elif "n_delivered_missing_ts" in sql:
                    self.description = [
                        ("n_delivered_missing_ts",),
                        ("n_delivered_on_or_after_asof",),
                        ("first_delivered_on_or_after_asof",),
                    ]
                    self._rows = [(0, 0, None)]
                else:
                    self.description = [
                        ("n_creation_eq_asof",),
                        ("n_answer_eq_asof",),
                        ("n_creation_date_granular",),
                        ("n_review_rows_known",),
                        ("max_observable_answer",),
                        ("min_future_answer",),
                    ]
                    self._rows = [(0, 0, 12, 12, None, None)]

            def fetchall(self):
                return list(self._rows)

        class FakeConn:
            def cursor(self):
                return FakeCursor()

            def close(self):
                pass

        def FakeFactoryOk():  # 可调用工厂（函数对象）
            return FakeConn()

        FakeFactoryOk.public_status = staticmethod(
            lambda: {
                "ready": True,
                "code": "OK",
                "user": "synthetic",
                "network_host": "127.0.0.1",
                "port": 9030,
                "plan_sha256": A.PLAN_SHA256_EXPECTED,
                "target": {
                    "db": DB,
                    "m19_db": DB + "_m19v1",
                    "data_version": "514423729791a8eb73e88c7bbfca4795405552728e42f1e0751e3bf9afc163f0",
                },
            }
        )
        env = A.run_tool("logistics_compare", start="2016-09-15", as_of="2016-12-15", connection_factory=FakeFactoryOk)
        self.assertEqual(env["status"], "ok", env.get("refusal"))
        self.assertTrue(env["provenance"]["connection_factory_injected"])
        self.assertEqual(env["data_provenance"], "injected_connection_factory:SYNTHETIC")
        self.assertEqual(env["populations"]["on_time"]["orders_total"], 10)  # 脚本行（SYNTHETIC），不是真 DW 读数
        self.assertTrue(all(v["ok"] for v in env["verification"]))


# ======================================================================================
# 真实 DW
# ======================================================================================
@unittest.skipUnless(
    DORIS_UP, "Doris/f92 readonly profile not ready — real_sql cases skipped (fixture cases still ran)"
)
class RealDworisOpsR2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.log_small = A.run_tool(
            "logistics_compare", start="2016-09-15", as_of="2016-12-15"
        )  # root/独审定位 cutoff（重算，不复制）
        cls.log_2018 = A.run_tool("logistics_compare", start="2016-09-15", as_of="2018-01-01")
        cls.log_full = A.run_tool(
            "logistics_compare", start="2016-09-01", as_of="2018-12-01"
        )  # 全窗对照（应与 r1 相等：无 2018-12-01 后评论）
        cls.an_hist = A.run_tool("anomaly_scan", start="2016-09-01", as_of="2017-06-01", target_month="2017-05")
        cls.an_full = A.run_tool("anomaly_scan", start="2016-09-01", as_of="2018-12-01", target_month="2017-11")
        cls.sd = A.run_tool(
            "sales_decomp",
            start_a="2017-11-01",
            end_a="2018-01-01",
            start_b="2018-01-01",
            end_b="2018-03-01",
            as_of="2018-12-01",
        )

    def test_historical_cutoff_removes_future_review_events(self):
        e = self.log_small
        self.assertEqual(e["status"], "ok", e.get("refusal"))
        self.assertEqual(e["rule_version"], "analysis_rules_v2")
        self.assertTrue(all(v["ok"] for v in e["verification"]), e["verification"])
        g = e["groups"]
        self.assertEqual(
            (g["on_time"]["orders_total"], g["late"]["orders_total"]), (262, 3)
        )  # 订单人口与 r1 相同（订单可观察性未变）
        self.assertLess(g["on_time"]["denominator"], 259)  # r1 全历史评分 rated 259 → 未来事件被排除
        self.assertEqual(
            g["on_time"]["denominator"] + g["late"]["denominator"],
            sum(
                v["n_orders"]
                for k_, v in e["exclusions"]["review_event_exclusions"].items()
                if k_ == "observed/valid_score"
            ),
        )
        self.assertGreater(
            e["exclusions"]["review_event_exclusions"].get("future_event/valid_score", {}).get("n_orders", 0), 0
        )
        self.assertEqual(e["review_boundary"]["n_creation_eq_asof"], 0)
        self.assertEqual(
            e["review_boundary"]["n_answer_eq_asof"], 0
        )  # 该 cutoff 无精确午夜事件 → 午夜边界仅 synthetic 覆盖
        self.assertLess(e["review_boundary"]["max_observable_answer"], "2016-12-15 00:00:00")
        self.assertGreaterEqual(e["review_boundary"]["min_future_answer"], "2016-12-15 00:00:00")
        self.assertTrue(e["low_n_rule"]["exploratory"])
        self.assertEqual(e["data_provenance"], "readonly_factory:REAL_DW")
        self.assertFalse(e["provenance"]["connection_factory_injected"])

    def test_real_exact_midnight_witness_at_2018_01_01(self):
        e = self.log_2018
        self.assertEqual(e["status"], "ok", e.get("refusal"))
        self.assertTrue(all(v["ok"] for v in e["verification"]))
        rb = e["review_boundary"]
        self.assertGreater(
            rb["n_creation_eq_asof"], 0
        )  # 真实精确午夜事件（创建时间恰为 2018-01-01 00:00:00）被严格 < 排除
        self.assertEqual(rb["n_answer_eq_asof"], 0)  # answer 恰在午夜：真实 DW 无实例（仅 synthetic 覆盖）
        self.assertGreater(
            rb["n_creation_date_granular"] / rb["n_review_rows_known"], 0.9
        )  # 创建时间是日期粒度（== 午夜）→ 不是评分已知时间
        self.assertEqual(rb["min_future_answer"], "2018-01-01 00:03:02")
        self.assertFalse(e["low_n_rule"]["exploratory"])
        self.assertEqual(e["exclusions"]["review_event_exclusions"]["future_event/valid_score"]["n_orders"], 622)

    def test_python_mirror_cross_check_2016_12_15(self):
        """独立交叉核对：手写 SQL 取原始评论行 → Python 规则镜像 → 逐组 rated/bad == 工具（独立于 SQL ROW_NUMBER 与反连接）。"""
        e = self.log_small
        rows = _live_rows(
            f"SELECT r.order_id, r.review_key, r.review_score, r.score_valid, r.review_creation_date, r.review_answer_timestamp, "
            f"CASE WHEN DATE(o.order_delivered_customer_date) > DATE(o.order_estimated_delivery_date) THEN 'late' ELSE 'on_time' END AS grp "
            f"FROM `{DB}`.dwd_fact_review r JOIN `{DB}`.dwd_fact_order o ON o.order_id = r.order_id "
            f"WHERE o.order_status='delivered' AND o.order_delivered_customer_date IS NOT NULL AND o.order_delivered_customer_date < '2016-12-15 00:00:00' "
            f"AND o.order_purchase_timestamp >= '2016-09-15 00:00:00' AND o.order_purchase_timestamp < '2016-12-15 00:00:00' "
            f"AND o.order_estimated_delivery_date IS NOT NULL AND o.order_delivered_customer_date >= o.order_purchase_timestamp"
        )
        by = {}
        for r in rows:
            by.setdefault((str(r["order_id"]), str(r["grp"])), []).append(r)
        as_of_ts = _dt.datetime(2016, 12, 15)
        agg = {"on_time": [0, 0, 0], "late": [0, 0, 0]}
        for (_oid, grp), rs in by.items():
            sel = A.select_representative(rs, as_of_ts)
            agg[grp][0] += 1
            if sel["score"] is not None:
                agg[grp][1] += 1
                if 1 <= sel["score"] <= 2:
                    agg[grp][2] += 1
        # 订单人口（含无评论订单）用独立 SQL 计数
        pop = _live_rows(
            f"SELECT CASE WHEN DATE(o.order_delivered_customer_date) > DATE(o.order_estimated_delivery_date) THEN 'late' ELSE 'on_time' END AS grp, COUNT(DISTINCT o.order_id) AS n "
            f"FROM `{DB}`.dwd_fact_order o WHERE o.order_status='delivered' AND o.order_delivered_customer_date IS NOT NULL AND o.order_delivered_customer_date < '2016-12-15 00:00:00' "
            f"AND o.order_purchase_timestamp >= '2016-09-15 00:00:00' AND o.order_purchase_timestamp < '2016-12-15 00:00:00' "
            f"AND o.order_estimated_delivery_date IS NOT NULL AND o.order_delivered_customer_date >= o.order_purchase_timestamp GROUP BY 1"
        )
        for r in pop:
            grp = str(r["grp"])
            g = e["groups"][grp]
            self.assertEqual(g["orders_total"], int(r["n"]))
            self.assertEqual(g["denominator"], agg[grp][1])
            self.assertEqual(g["numerator"], agg[grp][2])

    def test_full_window_reconciles_with_r1(self):
        """全窗 2018-12-01：DW 无 2018-12-01 后评论 → 新规则下所有行仍合格，结果必须与 r1 证据相等（不强凑：由独立控制保证）。"""
        r1 = json.loads((R1_EVIDENCE / "logistics_compare_full.json").read_text(encoding="utf-8-sig"))["groups"]
        for grp in ("on_time", "late"):
            g = self.log_full["groups"][grp]
            self.assertEqual(
                (g["orders_total"], g["denominator"], g["numerator"]),
                (r1[grp]["orders_total"], r1[grp]["denominator"], r1[grp]["numerator"]),
            )
            self.assertEqual(Decimal(g["rate"]), Decimal(r1[grp]["rate"]))
        self.assertEqual(
            self.log_full["exclusions"]["review_event_exclusions"].get("future_event/valid_score"), None
        )  # 无未来事件
        r1a = json.loads((R1_EVIDENCE / "anomaly_scan_2017-11.json").read_text(encoding="utf-8-sig"))
        self.assertEqual(
            Decimal(self.an_full["metrics"]["bad_review_rate"]["target"]),
            Decimal(r1a["metrics"]["bad_review_rate"]["target"]),
        )
        for m in A.ANOMALY_METRICS:
            self.assertEqual(self.an_full["metrics"][m]["anomaly"], r1a["metrics"][m]["anomaly"], m)
        self.assertEqual(sorted(self.an_full["anomalies"]), sorted(r1a["anomalies"]))

    def test_anomaly_historical_cutoff_and_unavailable_excluded(self):
        e = self.an_hist
        self.assertEqual(e["status"], "ok", e.get("refusal"))
        self.assertEqual(e["rule_version"], "analysis_rules_v2")
        self.assertTrue(all(v["ok"] for v in e["verification"]), e["verification"])
        self.assertTrue(all(ym < "2017-05" for ym in e["baseline"]["used"]))
        self.assertGreater(
            e["exclusions"]["review_event_exclusions"].get("future_event/valid_score", {}).get("n_orders", 0), 0
        )
        self.assertGreater(e["review_boundary"]["n_creation_eq_asof"], 0)  # 真实精确午夜创建事件（2017-06-01 00:00:00）
        for _m, r in e["metrics"].items():
            self.assertIn(
                r["status"], ("evaluated", "constant_or_zero_scale", "undefined_denominator", "baseline_unavailable")
            )
            self.assertGreaterEqual(
                r["baseline_n_valid"], A.ANOMALY_MIN_BASELINE
            )  # 本 DW 历史月各指标均有 >=3 有效基线
        for c in e["candidate_explanations"]["covariates"]:
            self.assertEqual(e["covariates_all"][c]["anomaly"], True)  # 不可用协变量绝不进解释
        self.assertEqual(e["data_provenance"], "readonly_factory:REAL_DW")

    def test_sales_unchanged_vs_r1(self):
        r1 = json.loads((R1_EVIDENCE / "sales_decomp_2017-11_vs_2018-01.json").read_text(encoding="utf-8-sig"))
        self.assertEqual(self.sd["rule_version"], "analysis_rules_v1")
        self.assertEqual(self.sd["amounts"], r1["amounts"])
        self.assertEqual(self.sd["decomposition"]["volume_effect_total"], r1["decomposition"]["volume_effect_total"])
        self.assertTrue(all(v["ok"] for v in self.sd["verification"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
