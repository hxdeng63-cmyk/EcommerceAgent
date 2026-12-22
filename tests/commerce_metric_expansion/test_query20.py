"""MC-07C query20 测试：合成连接替身（零 DB）——路由/信封/多行与 Decimal 守恒/默认 group/负向 factory0/
后端拒绝映射/异常不吞/CLI。替身只模拟 DB-API 游标，后端逻辑为已签真实代码。
运行：.venv\\Scripts\\python.exe -B -m unittest tests.commerce_metric_expansion.test_query20 -v
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import unittest
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from services.commerce_metric_expansion import query20 as Q  # noqa: E402
from services.commerce_metric_expansion import registry20 as R20  # noqa: E402

S, E_ = "2018-06-01", "2018-07-01"
THEMES = ["anuncio_descricao", "atraso_entrega"]  # 合成子集（替身不校验主题，后端才校验）


class FakeCursor:
    def __init__(self, responder, params_sink):
        self._resp, self._sink, self.description, self.executed = responder, params_sink, [], []

    def execute(self, sql, params=None):
        self.executed.append(sql)
        if params is not None:
            self._sink.append(dict(params))
        cols, rows = self._resp(sql)
        self.description = [(c,) for c in cols]
        self._rows = rows

    def fetchall(self):
        return list(self._rows)


class FakeConn:
    def __init__(self, responder, params_sink):
        self._resp, self._sink = responder, params_sink
        self.cursors = []

    def cursor(self):
        c = FakeCursor(self._resp, self._sink)
        self.cursors.append(c)
        return c

    def close(self):
        pass


class Factory:
    """逐调用计数；每次返回新连接（模拟真实工厂）。"""

    def __init__(self, responder):
        self.calls, self.responder, self.params_sink, self.conns = 0, responder, [], []

    def __call__(self):
        self.calls += 1
        c = FakeConn(self.responder, self.params_sink)
        self.conns.append(c)
        return c


def responder(sql):
    """按已签后端生成的真实 SQL 形状返回合成行（列序来自各后端 SQL 定义）。"""
    if sql.lstrip().startswith("SELECT COUNT(*) FROM"):  # M19 lineage 守卫 → 0
        return ["cnt"], [[0]]
    if "delivered_max_day" in sql:  # M10 序列（先于通用 M01 规则：同含 SUM(i.price) AS revenue）
        return ["ym", "revenue", "orders", "delivered_max_day"], [
            ["2018-05", Decimal("977544.69"), 7284, 31],
            ["2018-06", Decimal("856077.86"), 6099, 30],
        ]
    if "SUM(i.price) AS revenue" in sql:  # core8 M01/M02/M04（month 粒度多一列 ym，列序 revenue, ym, orders）
        if " AS ym" in sql:
            return ["revenue", "ym", "orders"], [[Decimal("856077.86"), "2018-06", 6099]]
        return ["revenue", "orders"], [[Decimal("856077.86"), 6099]]
    if "WITH base AS" in sql and "month_total" in sql:  # M11
        return ["ym", "category", "translated_flag", "amount", "month_total", "share"], [
            ["2018-06", "UNKNOWN", -1, Decimal("2387.13"), Decimal("856077.86"), Decimal("0.0027884496")]
        ]
    if "m13_eligible" in sql:  # M13（模板）
        return [
            "base_orders",
            "delivered_total",
            "missing_delivered",
            "missing_estimated",
            "time_anomaly",
            "late_orders",
        ], [[6096, 6099, 3, 0, 0, 71]]
    if "rep_review_score_d04" in sql and "score_rated = 1" in sql and "COUNT(*)" in sql:  # M15
        return ["orders_with_representative", "avg_rep_score_raw"], [[6141, 4.2774792379091355]]
    if "bad_1_2_orders" in sql:  # M16
        return ["eligible_orders", "rated_orders", "unrated_orders", "bad_1_2_orders", "avg_rep_score_raw"], [
            [6167, 6141, 26, 662, 4.2774792379091355]
        ]
    if "payment_type" in sql and ("num" in sql or "tot" in sql):  # M18 share
        if "month_start" in sql or "DATE_FORMAT" in sql:
            return ["month_start", "payment_type", "num", "den"], [
                ["2018-06-01", "boleto", Decimal("100.5"), Decimal("669.0")],
                ["2018-06-01", "credit_card", Decimal("568.5"), Decimal("669.0")],
            ]
        return ["payment_type", "num", "den"], [
            ["boleto", Decimal("100.5"), Decimal("669.0")],
            ["credit_card", Decimal("568.5"), Decimal("669.0")],
        ]
    if "AS coverage" in sql:  # M19 coverage
        return ["labelled", "eligible", "coverage"], [[139, 1334, 0.10404191616766467]]
    if "AS ratio" in sql:  # M19 theme_share
        if "month_key" in sql:
            return ["month_key", "theme", "cnt", "numerator", "denominator", "ratio"], [
                ["2018-06", t, 3, 3, 139, 0.0215827338] for t in THEMES
            ]
        return ["theme", "cnt", "numerator", "denominator", "ratio"], [[t, 3, 3, 139, 0.0215827338] for t in THEMES]
    if "AS avg_d" in sql or "AVG(" in sql:  # M12 avg（engine 列序 value,n,support）
        return ["month_start", "value", "n", "support"], [[None, 9.239216293167347, 6099, 479666574]]
    if (
        "late_flag" in sql or "review_score" in sql or "review_comment" in sql or "customer_unique_id" in sql
    ):  # ratio M07/M09/M14/M17/M20
        return (
            ["month_start", "num", "den"],
            [[None, 12, 4113]] if "customer_unique_id" not in sql else ["month_start", "num", "den"],
            [[None, 25, 4094]],
        )
    return ["month_start", "value"], [[None, Decimal("1012090.68")]]  # SUM/COUNT 标量（M03/M05/M06/M08）


class TestQuery20Dispatch(unittest.TestCase):
    def test_core8_scalar_default_group_envelope_and_passthrough(self):
        f = Factory(responder)
        env = Q.query_metric("M01", S, E_, None, None, f)
        self.assertEqual(
            (env["metric_code"], env["metric_id"], env["backend"], env["grain"]),
            ("M01", "m01_monthly_goods_revenue_delivered_brl", "core8_cand_adapter", "scalar"),
        )
        self.assertEqual(f.calls, 1)  # 逐调用透传且仅一次
        self.assertEqual(env["rows"], env["raw_backend_result"]["rows"])
        self.assertEqual(env["rows"][0]["value"], 856077.86)
        self.assertEqual(env["provenance"]["dispatch"]["function"], "core8_cand_adapter.query_core8")
        self.assertNotIn("connect_fn", env["provenance"]["dispatch"]["kwargs_without_factory"])
        for k in (
            "metric_code",
            "metric_id",
            "backend",
            "grain",
            "window",
            "params",
            "rows",
            "summary",
            "provenance",
            "raw_backend_result",
        ):
            self.assertIn(k, env)
        json.dumps(env, ensure_ascii=False)  # 可序列化

    def test_engine_decimal_str_preserved_and_params_echo(self):
        f = Factory(responder)
        env = Q.query_metric("M05", S, E_, None, {"status_scope": "all_status"}, f)
        self.assertEqual(env["backend"], "engine_v4")
        self.assertEqual(env["params"], {"status_scope": "all_status"})
        self.assertEqual(env["rows"][0]["value"], "1012090.68")  # Decimal→str 精度守恒（后端原样）
        self.assertEqual(env["unit"], "BRL")
        self.assertEqual(f.calls, 1)
        self.assertEqual(len(f.params_sink), 1)  # engine 以绑定参数执行一次

    def test_grouping_none_uses_registry_default_and_explicit_illegal_rejected(self):
        f = Factory(responder)
        self.assertEqual(Q.query_metric("M10", S, E_, None, None, f)["grain"], "month")
        self.assertEqual(Q.query_metric("M15", S, E_, None, None, f)["grain"], "scalar")
        self.assertEqual(Q.query_metric("M01", S, E_, "month", None, f)["grain"], "month")  # 显式合法
        for code, g in (("M10", "scalar"), ("M11", "scalar"), ("M15", "month"), ("M16", "month"), ("M01", "week")):
            f0 = Factory(responder)
            with self.assertRaises(Q.Query20Refused) as ei:
                Q.query_metric(code, S, E_, g, None, f0)
            self.assertEqual((ei.exception.code, f0.calls), ("group_not_supported_for_metric", 0))

    def test_m18_scalar_keeps_all_payment_type_rows(self):
        f = Factory(responder)
        env = Q.query_metric("M18", S, E_, None, None, f)
        self.assertTrue(env["multi_row"])
        self.assertEqual([r["payment_type"] for r in env["rows"]], ["boleto", "credit_card"])
        self.assertEqual(env["rows"], env["raw_backend_result"]["rows"])  # 不切第一行
        self.assertEqual(env["rows"][0]["value"], str(Decimal("100.5") / Decimal("669.0")))

    def test_m19_theme_share_multirow_and_coverage_scalar_not_flattened(self):
        f = Factory(responder)
        env = Q.query_metric("M19", S, E_, None, None, f)
        self.assertEqual(env["params"], {"measure": "theme_share", "theme": None, "source": "rules_v2"})
        self.assertEqual([r["theme"] for r in env["rows"]], THEMES)
        self.assertEqual(f.calls, 1)
        executed = f.conns[0].cursors[0].executed  # M19 _run 复用同一游标：lineage×2 + main 共 3 条
        self.assertEqual(len(executed), 3)
        self.assertTrue(all(s.startswith("SELECT COUNT(*) FROM") for s in executed[:2]))
        f2 = Factory(responder)
        cov = Q.query_metric("M19", S, E_, "scalar", {"measure": "coverage"}, f2)
        self.assertEqual(cov["rows"], [])  # 后端 scalar coverage 不在 rows
        self.assertEqual(
            cov["summary"]["backend_coverage"]["coverage"], 0.10404191616766467
        )  # 原样另报，不伪造统一 value
        self.assertIsNone(cov["summary"]["backend_summary"])
        self.assertTrue(cov["raw_backend_result"]["provenance"]["multi_label_sum_may_exceed_one"])

    def test_m11_category_whitelist_param_and_default(self):
        f = Factory(responder)
        env = Q.query_metric("M11", S, E_, None, {"category": "UNKNOWN"}, f)
        self.assertEqual(env["params"], {"category": "UNKNOWN"})
        self.assertEqual(env["grain"], "month")
        self.assertIn("base.category = 'UNKNOWN'", env["raw_backend_result"]["provenance"]["sql"])

    def test_metric_id_alias_resolves(self):
        f = Factory(responder)
        env = Q.query_metric("m19_complaint_theme_share", S, E_, None, {"measure": "coverage"}, f)
        self.assertEqual(env["metric_code"], "M19")


DEFAULT = object()


class TestQuery20Refusals(unittest.TestCase):
    def refuse(self, code, factory=DEFAULT, **kw):
        f = Factory(responder)
        with self.assertRaises(Q.Query20Refused) as ei:
            Q.query_metric(**kw, connection_factory=(f if factory is DEFAULT else factory))
        self.assertEqual(ei.exception.code, code)
        self.assertEqual(f.calls, 0)

    def test_structural_negatives_factory0(self):
        self.refuse("registry:metric_code_invalid", metric_code="M99", start=S, end=E_)
        self.refuse("parameter_not_allowed", metric_code="M01", start=S, end=E_, params={"sql": "x"})
        self.refuse("params_invalid", metric_code="M01", start=S, end=E_, params=[("a", 1)])
        self.refuse("window_invalid", metric_code="M01", start="2018-W23", end=E_)
        self.refuse("window_invalid", metric_code="M01", start="2018-02-30", end=E_)
        self.refuse("calendar_invalid", metric_code="M01", start=E_, end=E_)
        self.refuse("connection_factory_required", factory=None, metric_code="M01", start=S, end=E_)
        self.refuse("status_scope_illegal", metric_code="M05", start=S, end=E_, params={"status_scope": "bogus"})
        self.refuse("measure_illegal", metric_code="M19", start=S, end=E_, params={"measure": "x"})
        self.refuse("category_invalid", metric_code="M11", start=S, end=E_, params={"category": "a; DROP"})
        self.refuse("category_invalid", metric_code="M11", start=S, end=E_, params={"category": "Cat_A"})

    def test_m19_unavailable_sources_not_relaxed(self):
        self.refuse("source_unavailable", metric_code="M19", start=S, end=E_, params={"source": "human_gold"})
        self.refuse("source_unavailable", metric_code="M19", start=S, end=E_, params={"source": "rules_v1"})
        self.refuse("source_illegal", metric_code="M19", start=S, end=E_, params={"source": "rules_v3"})
        self.refuse("theme_illegal", metric_code="M19", start=S, end=E_, params={"theme": "nope"})

    def test_backend_refused_mapped_with_backend_prefix_and_factory0(self):
        reg = R20.load_registry20()
        for code, params, expect in (
            ("M05", {"status_scope": "bogus"}, "engine_v4:status_scope_illegal"),
            ("M12", {"duration_caliber": "x"}, "engine_v4:duration_caliber_illegal"),
            ("M19", {"measure": "theme_share", "theme": "nope"}, "m19_query:theme_invalid"),
            ("M19", {"measure": "theme_share", "source": "human_gold"}, "m19_query:source_unavailable"),
        ):
            f = Factory(responder)
            entry = R20.get_entry(reg, code)
            with self.assertRaises(Exception) as ei:
                Q._dispatch(entry, entry["default_group"], S, E_, params, f)
            mapped = Q._map_backend_refused(ei.exception)
            self.assertIsNotNone(mapped, code)
            self.assertEqual((mapped.code, f.calls), (expect, 0))  # 后端自身也在连接前拒绝

    def test_unrelated_exception_not_swallowed_into_empty_success(self):
        def boom():
            raise RuntimeError("db down")

        with self.assertRaises(RuntimeError):
            Q.query_metric("M01", S, E_, None, None, boom)

    def test_cli_default_factory_is_function_and_connects_only_in_backend(self):
        sentinel = lambda: (_ for _ in ()).throw(AssertionError("must not be called here"))  # noqa: E731
        with unittest.mock.patch("services.commerce_metric_expansion.engine.default_connection_factory", sentinel):
            self.assertIs(Q._default_factory(), sentinel)  # 返回函数本身，不调用（CLI 层不连库）
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = Q.main(["--metric-code", "M01", "--start", S, "--end", E_, "--group", "week"])
        self.assertEqual(rc, 2)  # 拒绝发生在任何连接之前

    def test_cli_list_and_refused_without_db(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = Q.main(["--list"])
        self.assertEqual(rc, 0)
        self.assertEqual(len(json.loads(buf.getvalue())["metrics"]), 20)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = Q.main(["--metric-code", "M10", "--start", S, "--end", E_, "--group", "scalar"])
        self.assertEqual(rc, 2)
        out = json.loads(buf.getvalue())
        self.assertEqual((out["refused"], out["code"]), (True, "group_not_supported_for_metric"))
        with self.assertRaises(Q.Query20Refused):
            Q._parse_params(["bad"])


if __name__ == "__main__":
    unittest.main()
