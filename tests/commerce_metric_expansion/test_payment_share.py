# -*- coding: utf-8 -*-
"""MC-05 M18 专属测试（unittest；零连接 fake 走真实 query/装配路径；真实验证在 Temp/mc_author/MC-05/）。

运行：.venv\\Scripts\\python.exe -m unittest discover -s tests\\commerce_metric_expansion -t . -q
"""
from __future__ import annotations

import sys
import unittest
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from services.commerce_metric_expansion import catalog as catmod  # noqa: E402
from services.commerce_metric_expansion import engine as eng  # noqa: E402
from services.commerce_metric_expansion.engine import Refused  # noqa: E402

M18 = "m18_payment_type_value_share"


class ZeroCallFactory:
    def __init__(self):
        self.calls = 0

    def __call__(self):
        self.calls += 1
        raise AssertionError("NEGATIVE CASE REACHED DB CONNECTION")


class FakeCursor:
    def __init__(self, rows, cols):
        self._rows = rows
        self.description = [(c,) + (None,) * 9 for c in cols]

    def execute(self, sql, bind=None):
        self.executed_sql, self.executed_bind = sql, bind

    def fetchall(self):
        return self._rows


class FakeConn:
    def __init__(self, rows, cols):
        self._rows, self._cols = rows, cols

    def cursor(self):
        return FakeCursor(self._rows, self._cols)

    def close(self):
        pass


def engine_v4_with(rows, cols):
    class F:
        def __init__(s):
            s.calls = 0

        def __call__(s):
            s.calls += 1
            return FakeConn(rows, cols)

    f = F()
    return eng.MetricEngine(connection_factory=f, profile="v4"), f


class TestProfileIsolationM18(unittest.TestCase):
    def test_v1_v2_v3_refuse_m18(self):
        for profile in ("v1", "v2", "v3"):
            e = eng.MetricEngine(connection_factory=ZeroCallFactory(), profile=profile)
            with self.subTest(profile=profile):
                with self.assertRaises(Refused) as ei:
                    e.query(M18, start="2017-06-01", end="2017-07-01")
                self.assertEqual(ei.exception.code, "metric_not_in_whitelist")
                self.assertEqual(e._factory.calls, 0)

    def test_v4_eleven_metrics(self):
        e, _ = engine_v4_with([], [])
        self.assertEqual(len(e.catalog["metrics"]), 11)


class TestM18Negatives(unittest.TestCase):
    def test_unknown_and_cross_params(self):
        e, f = engine_v4_with([], [])
        cases = [
            ({"status_scope": "all"}, "status_scope_illegal"),
            ({"payment_type": "credit_card"}, "parameter_not_allowed"),  # 展示筛选本批不提供
            ({"text_caliber": "body_text"}, "parameter_not_allowed"),
            ({"freight_caliber": "order_freight"}, "parameter_not_allowed"),
        ]
        for params, code in cases:
            with self.subTest(params=params):
                with self.assertRaises(Refused) as ei:
                    e.query(M18, start="2017-06-01", end="2017-07-01", params=params)
                self.assertEqual(ei.exception.code, code)
        self.assertEqual(f.calls, 0)

    def test_dimension_rejected(self):
        e, f = engine_v4_with([], [])
        for dim in ("category", "seller", "customer_state", "payment_type_dim"):
            with self.subTest(dim=dim):
                with self.assertRaises(Refused) as ei:
                    e.query(M18, start="2017-06-01", end="2017-07-01", grouping=dim)
                self.assertEqual(ei.exception.code, "grouping_not_supported")
        self.assertEqual(f.calls, 0)

    def test_identity_tamper(self):
        import json as _json
        raw = catmod.PROFILE_CATALOG_PATHS["v4"].read_text(encoding="utf-8")
        d = _json.loads(raw)
        d["warehouse_binding"]["physical_db"] = "commerce_dw"
        p = REPO / "Temp/mc_author/MC-05/_tampered_v4.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(_json.dumps(d, ensure_ascii=False), encoding="utf-8")
        try:
            with self.assertRaises(catmod.CatalogError):
                eng.MetricEngine(catalog_path=p, connection_factory=ZeroCallFactory(), profile="v4")
        finally:
            p.unlink(missing_ok=True)


class TestM18SqlShapes(unittest.TestCase):
    def _sql(self, grouping="scalar", params=None):
        e, _ = engine_v4_with([], [])
        return e._build_sql(M18, grouping, params or {})[0]

    def test_scalar_shape(self):
        s = self._sql()
        self.assertIn("WITH pay AS", s)
        self.assertIn("tot AS (SELECT SUM(payment_value) AS denominator_amount FROM pay)", s)
        self.assertIn("GROUP BY pay.payment_type", s)
        self.assertNotIn("dwd_fact_order_item", s)  # 不接明细桥
        self.assertNotIn("bridge_order_category", s)
        self.assertNotIn("dim_customer", s)

    def test_all_status_variant(self):
        sa = self._sql(params={"status_scope": "all_status"})
        self.assertNotIn("order_status = 'delivered'", sa)
        self.assertIn("p.payment_value_valid = 1", sa)

    def test_month_denominator_not_partitioned_by_type(self):
        import re
        sm = self._sql(grouping="month")
        # tot 按月求和（分母=该月全方式总额）——不含 payment_type 分组
        m = re.search(r"tot AS \(.*?GROUP BY month_start\)", sm, re.S)
        self.assertIsNotNone(m, "tot 子句应按月 GROUP BY")
        self.assertNotIn("payment_type", m.group(0))
        self.assertIn("JOIN tot ON tot.month_start = pay.month_start", sm)

    def test_no_display_filter_surface(self):
        # 本批不提供 payment_type 展示筛选——SQL 不含按类型过滤谓词（只有分组）
        s = self._sql()
        self.assertNotIn("payment_type =", s)
        self.assertNotIn("payment_type IN", s)


class TestM18Assembly(unittest.TestCase):
    """走真实 query 装配路径（受控 fixture 行）。"""

    def test_scalar_multirow_preserved(self):
        rows = [("boleto", Decimal("2769932.58"), Decimal("15422461.77")),
                ("credit_card", Decimal("12101094.88"), Decimal("15422461.77")),
                ("debit_card", Decimal("208421.12"), Decimal("15422461.77")),
                ("voucher", Decimal("343013.19"), Decimal("15422461.77"))]
        e, f = engine_v4_with(rows, ["payment_type", "numerator_amount", "denominator_amount"])
        out = e.query(M18, start="2016-01-01", end="2019-01-01")
        self.assertEqual(len(out["rows"]), 4)  # scalar 全行保留（无 [:1] 截断）
        total = sum(Decimal(r["numerator_amount"]) for r in out["rows"])
        self.assertEqual(total, Decimal("15422461.77"))  # Σ分子==分母（精确）
        share_sum = sum(Decimal(r["value"]) for r in out["rows"])
        self.assertLessEqual(abs(share_sum - 1), Decimal("1e-24"))
        self.assertEqual(f.calls, 1)

    def test_empty_window_no_rows(self):
        e, f = engine_v4_with([], ["payment_type", "numerator_amount", "denominator_amount"])
        out = e.query(M18, start="2019-01-01", end="2019-02-01")
        self.assertEqual(out["rows"], [])  # 不返回 100%/伪 0 占比
        self.assertTrue(out["provenance"]["empty_window_no_rows"])
        self.assertFalse(out["provenance"]["empty_set_coalesced_per_contract"])

    def test_zero_denominator_null(self):
        rows = [("not_defined", Decimal("0.00"), Decimal("0"))]
        e, _ = engine_v4_with(rows, ["payment_type", "numerator_amount", "denominator_amount"])
        out = e.query(M18, start="2016-01-01", end="2019-01-01")
        row = out["rows"][0]
        self.assertIsNone(row["value"])
        self.assertTrue(out["provenance"]["zero_denominator_null"])

    def test_month_rows(self):
        rows = [("2017-06-01", "credit_card", Decimal("100.00"), Decimal("160.00")),
                ("2017-06-01", "boleto", Decimal("60.00"), Decimal("160.00"))]
        e, _ = engine_v4_with(rows, ["month_start", "payment_type",
                                      "numerator_amount", "denominator_amount"])
        out = e.query(M18, start="2017-06-01", end="2017-07-01", grouping="month")
        self.assertEqual(len(out["rows"]), 2)
        self.assertEqual(Decimal(out["rows"][0]["value"]) + Decimal(out["rows"][1]["value"]),
                         Decimal(1))  # 每月和=1（该月内精确可除）


if __name__ == "__main__":
    unittest.main()
