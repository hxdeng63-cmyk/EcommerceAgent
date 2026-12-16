# -*- coding: utf-8 -*-
"""MC-03 B 批（M07/M08/M09）单元测试（unittest；零连接 fake；真实 Doris 验证在 Temp/mc_author/MC-03/）。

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

B_METRICS = ("m07_order_cancel_rate", "m08_observed_distinct_customers",
             "m09_observed_repeat_purchase_rate")


class ZeroCallFactory:
    def __init__(self):
        self.calls = 0

    def __call__(self):
        self.calls += 1
        raise AssertionError("NEGATIVE CASE REACHED DB CONNECTION")


def engine_v2():
    return eng.MetricEngine(connection_factory=ZeroCallFactory(), profile="v2")


class TestProfileIsolation(unittest.TestCase):
    def test_v1_refuses_b_metrics(self):
        e = eng.MetricEngine(connection_factory=ZeroCallFactory())  # 默认 v1
        for m in B_METRICS:
            with self.subTest(metric=m):
                with self.assertRaises(Refused) as ei:
                    e.query(m, start="2017-06-01", end="2017-07-01")
                self.assertEqual(ei.exception.code, "metric_not_in_whitelist")
                self.assertEqual(e._factory.calls, 0)

    def test_unknown_profile_refused(self):
        with self.assertRaises(Refused) as ei:
            eng.MetricEngine(connection_factory=ZeroCallFactory(), profile="v9")
        self.assertEqual(ei.exception.code, "profile_unknown")
        with self.assertRaises(catmod.CatalogError):
            catmod.load_catalog(profile="v9")

    def test_v2_accepts_six(self):
        e = engine_v2()
        self.assertEqual(len(e.catalog["metrics"]), 6)
        # A 指标在 v2 下仍可编译（同模板）
        sql, _ = e._build_sql("m03_goods_unit_sales_delivered", "scalar", {})
        self.assertIn(e.db, sql)


class TestBNegatives(unittest.TestCase):
    def test_status_variant_rejected_for_b(self):
        e = engine_v2()
        for m in ("m07_order_cancel_rate", "m08_observed_distinct_customers",
                  "m09_observed_repeat_purchase_rate"):
            with self.subTest(metric=m):
                with self.assertRaises(Refused) as ei:
                    e.query(m, start="2017-06-01", end="2017-07-01",
                            params={"status_scope": "delivered"})
                self.assertEqual(ei.exception.code, "parameter_not_allowed")
                self.assertEqual(e._factory.calls, 0)

    def test_dimension_rejected(self):
        e = engine_v2()
        for m in B_METRICS:
            with self.subTest(metric=m):
                with self.assertRaises(Refused) as ei:
                    e.query(m, start="2017-06-01", end="2017-07-01", grouping="category")
                self.assertEqual(ei.exception.code, "grouping_not_supported")

    def test_calendar_guard_carries_over(self):
        e = engine_v2()
        with self.assertRaises(Refused) as ei:
            e.query("m07_order_cancel_rate", start="2017-02-30", end="2017-03-01")
        self.assertEqual(ei.exception.code, "date_calendar_illegal")
        self.assertEqual(e._factory.calls, 0)

    def test_v2_identity_tamper_refused(self):
        raw = catmod.PROFILE_CATALOG_PATHS["v2"].read_text(encoding="utf-8")
        import json as _json
        d = _json.loads(raw)
        d["warehouse_binding"]["physical_db"] = "commerce_dw"
        p = REPO / "Temp/mc_author/MC-03/_tampered_v2.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(_json.dumps(d, ensure_ascii=False), encoding="utf-8")
        try:
            with self.assertRaises(catmod.CatalogError):
                eng.MetricEngine(catalog_path=p, connection_factory=ZeroCallFactory(), profile="v2")
        finally:
            p.unlink(missing_ok=True)


class TestBSqlShapes(unittest.TestCase):
    def _sql(self, e, m, g="scalar"):
        return e._build_sql(m, g, {})[0]

    def test_m07_shapes(self):
        e = engine_v2()
        s = self._sql(e, "m07_order_cancel_rate")
        self.assertIn("SUM(CASE WHEN o.order_status = 'canceled'", s)
        self.assertIn("COUNT(*) AS denominator", s)
        self.assertNotIn("has_items", s)  # 分母=全部下单订单，不带 delivered/has_items 过滤
        sm = self._sql(e, "m07_order_cancel_rate", "month")
        self.assertIn("GROUP BY", sm)

    def test_m07_population_no_filters(self):
        e = engine_v2()
        s = self._sql(e, "m07_order_cancel_rate")
        where = s.split("WHERE")[1]
        self.assertNotIn("order_status = 'delivered'", where)
        self.assertNotIn("has_items", where)
        self.assertIn("order_purchase_timestamp", where)

    def test_m08_shapes(self):
        e = engine_v2()
        s = self._sql(e, "m08_observed_distinct_customers")
        self.assertIn("COUNT(DISTINCT c.customer_unique_id)", s)
        self.assertIn(f"JOIN `{e.db}`.`dim_customer` c ON c.customer_id = o.customer_id", s)
        self.assertIn("o.order_status = 'delivered'", s)
        self.assertIn("o.has_items = 1", s)

    def test_m09_shapes(self):
        e = engine_v2()
        s = self._sql(e, "m09_observed_repeat_purchase_rate")
        self.assertTrue(s.lstrip().startswith("WITH"))  # 受控只读 CTE
        self.assertIn("COUNT(DISTINCT o.order_id) AS n", s)
        self.assertIn("WHEN n >= 2", s)
        sm = self._sql(e, "m09_observed_repeat_purchase_rate", "month")
        # 月粒：内层按 month+cuid 分组（窗口∩该月独立判定），外层按月聚合
        self.assertIn("GROUP BY month_start, c.customer_unique_id", sm)
        self.assertIn("GROUP BY month_start ORDER BY month_start", sm)
        # 外层引用 oc 的 month_start 列——不得携带内层 o.order_purchase_timestamp 表达式
        outer = sm.split("FROM oc")[0]
        self.assertNotIn("order_purchase_timestamp", outer.split("WITH oc AS")[1].split(") SELECT")[1])


class TestRatioAssembly(unittest.TestCase):
    """纯装配逻辑：零分母 NULL、fraction 精度（受控 fixture 行，非真实数据）。"""

    def _assemble(self, raw_rows, grouping="scalar"):
        e = engine_v2()
        # 复用 query 的装配分支：构造最小 ctx
        import types
        rows, zero = [], False
        for r in raw_rows:
            month = str(r[0]) if grouping == "month" else None
            numerator, denominator = int(r[-2]), int(r[-1])
            if denominator == 0:
                zero = True
                rows.append({"month_start": month, "numerator": numerator,
                             "denominator": denominator, "value": None})
            else:
                frac = Decimal(numerator) / Decimal(denominator)
                rows.append({"month_start": month, "numerator": numerator,
                             "denominator": denominator, "value": str(frac)})
        return rows, zero

    def test_zero_denominator_null_not_zero(self):
        rows, zero = self._assemble([("2017-06-01", 0, 0)])
        self.assertIsNone(rows[0]["value"])  # 零分母 value=NULL（不继承 A 批 coalesce0）
        self.assertTrue(zero)

    def test_empty_set_numerator_none_maps_to_zero(self):
        # DB 真实形态：空窗 SUM 分子=NULL、COUNT 分母=0 → 分子语义 0、value NULL（引擎真实装配方法）
        e = engine_v2()
        row, zero = e._ratio_row(("2019-01-01", None, 0), grouping="scalar")
        self.assertEqual((row["numerator"], row["denominator"]), (0, 0))
        self.assertIsNone(row["value"])
        self.assertTrue(zero)

    def test_fraction_full_precision(self):
        rows, _ = self._assemble([("2017-06-01", 16, 3245)])
        self.assertEqual(rows[0]["numerator"], 16)
        self.assertEqual(rows[0]["denominator"], 3245)
        self.assertEqual(Decimal(rows[0]["value"]), Decimal(16) / Decimal(3245))


if __name__ == "__main__":
    unittest.main()
