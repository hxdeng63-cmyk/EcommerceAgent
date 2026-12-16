# -*- coding: utf-8 -*-
"""MC-04 C 批（M12/M14/M17/M20）单元测试（unittest；零连接 fake；真实验证在 Temp/mc_author/MC-04/）。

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

C_METRICS = ("m12_avg_delivery_duration", "m14_ontime_delivery_rate",
             "m17_review_record_bad_rate", "m20_review_comment_coverage")


class ZeroCallFactory:
    def __init__(self):
        self.calls = 0

    def __call__(self):
        self.calls += 1
        raise AssertionError("NEGATIVE CASE REACHED DB CONNECTION")


def engine_v3():
    return eng.MetricEngine(connection_factory=ZeroCallFactory(), profile="v3")


class TestProfileIsolationC(unittest.TestCase):
    def test_v1_v2_refuse_c_metrics(self):
        for profile in ("v1", "v2"):
            e = eng.MetricEngine(connection_factory=ZeroCallFactory(), profile=profile)
            for m in C_METRICS:
                with self.subTest(profile=profile, metric=m):
                    with self.assertRaises(Refused) as ei:
                        e.query(m, start="2017-06-01", end="2017-07-01")
                    self.assertEqual(ei.exception.code, "metric_not_in_whitelist")
                    self.assertEqual(e._factory.calls, 0)

    def test_v3_accepts_ten(self):
        e = engine_v3()
        self.assertEqual(len(e.catalog["metrics"]), 10)
        for m in C_METRICS:
            sql, _ = e._build_sql(m, "scalar", {})
            self.assertIn(e.db, sql)


class TestCParamValidation(unittest.TestCase):
    def test_m12_unknown_caliber_rejected(self):
        e = engine_v3()
        with self.assertRaises(Refused) as ei:
            e.query("m12_avg_delivery_duration", start="2017-06-01", end="2017-07-01",
                    params={"duration_caliber": "hours"})
        self.assertEqual(ei.exception.code, "duration_caliber_illegal")
        self.assertEqual(e._factory.calls, 0)

    def test_m20_unknown_caliber_rejected(self):
        e = engine_v3()
        with self.assertRaises(Refused) as ei:
            e.query("m20_review_comment_coverage", start="2017-06-01", end="2017-07-01",
                    params={"text_caliber": "title_only"})
        self.assertEqual(ei.exception.code, "text_caliber_illegal")

    def test_wrong_param_cross_metric_rejected(self):
        e = engine_v3()
        for m, p in (("m12_avg_delivery_duration", {"text_caliber": "any_text"}),
                     ("m14_ontime_delivery_rate", {"status_scope": "delivered"}),
                     ("m17_review_record_bad_rate", {"duration_caliber": "ts_precise"}),
                     ("m20_review_comment_coverage", {"status_scope": "all_status"})):
            with self.subTest(metric=m):
                with self.assertRaises(Refused) as ei:
                    e.query(m, start="2017-06-01", end="2017-07-01", params=p)
                self.assertEqual(ei.exception.code, "parameter_not_allowed")

    def test_dimension_rejected(self):
        e = engine_v3()
        for m in C_METRICS:
            with self.subTest(metric=m):
                with self.assertRaises(Refused) as ei:
                    e.query(m, start="2017-06-01", end="2017-07-01", grouping="customer_state")
                self.assertEqual(ei.exception.code, "grouping_not_supported")


class TestCSqlShapes(unittest.TestCase):
    def _sql(self, e, m, g="scalar", params=None):
        return e._build_sql(m, g, params or {})[0]

    def test_m12_population_and_calibers(self):
        e = engine_v3()
        s = self._sql(e, "m12_avg_delivery_duration", params={"duration_caliber": "ts_precise"})
        self.assertIn("o.order_status = 'delivered'", s)
        self.assertIn("o.order_delivered_customer_date IS NOT NULL", s)
        self.assertIn("o.order_delivered_customer_date >= o.order_purchase_timestamp", s)
        self.assertIn("TIMESTAMPDIFF(SECOND, o.order_purchase_timestamp, o.order_delivered_customer_date)",
                      s)
        self.assertIn("AVG(", s)
        self.assertIn("COUNT(*) AS n", s)
        self.assertIn("AS total_days", s)
        self.assertNotIn("delivery_duration_days", s)  # 全状态预计算列不入正式主值
        sn = self._sql(e, "m12_avg_delivery_duration",
                       params={"duration_caliber": "natural_day"})
        self.assertIn("DATEDIFF(o.order_delivered_customer_date, o.order_purchase_timestamp)", sn)
        self.assertIn("o.order_purchase_timestamp >= %(start)s", s)  # 窗口=购买日

    def test_m14_same_denominator_as_m13(self):
        e = engine_v3()
        s = self._sql(e, "m14_ontime_delivery_rate")
        self.assertIn("SUM(CASE WHEN o.late_flag = 0 THEN 1 ELSE 0 END)", s)
        self.assertIn("o.m13_excluded_reason IS NULL", s)
        self.assertIn("o.order_status = 'delivered'", s)
        self.assertNotIn("late_flag = 1", s.split("AS numerator")[0])

    def test_m17_review_grain_attribution(self):
        e = engine_v3()
        s = self._sql(e, "m17_review_record_bad_rate")
        self.assertIn("r.review_score <= 2", s)
        self.assertIn("r.score_valid = 1", s)
        self.assertIn("r.review_creation_date >= %(start)s", s)  # 提交日窗口
        self.assertNotIn("order_purchase_timestamp", s)
        self.assertNotIn("JOIN", s)  # 无 join——避免扇出
        self.assertNotIn("review_id", s)  # review_id 不入 SQL（禁用作键）

    def test_m20_calibers(self):
        e = engine_v3()
        s = self._sql(e, "m20_review_comment_coverage", params={"text_caliber": "body_text"})
        self.assertIn("r.review_comment_message IS NOT NULL AND TRIM(r.review_comment_message) <> ''",
                      s)
        self.assertNotIn("review_comment_title", s)
        sa = self._sql(e, "m20_review_comment_coverage", params={"text_caliber": "any_text"})
        self.assertIn("review_comment_title IS NOT NULL", sa)
        self.assertIn("r.review_creation_date >= %(start)s", sa)

    def test_month_shapes(self):
        e = engine_v3()
        for m in C_METRICS:
            with self.subTest(metric=m):
                s = self._sql(e, m, "month",
                              params={"duration_caliber": "ts_precise"}
                              if m.startswith("m12") else {})
                self.assertIn("GROUP BY", s)


class TestAvgRowAssembly(unittest.TestCase):
    """M12 装配（受控 fixture 行驱动引擎真实方法；非复制算法）。"""

    def test_empty_set_avg_null(self):
        e = engine_v3()
        row = e._avg_row(("2019-01-01", None, 0, None), grouping="scalar")
        self.assertIsNone(row["value"])  # AVG 空集 NULL——不 coalesce
        self.assertEqual(row["n"], 0)
        self.assertEqual(row["total_days"], "0")

    def test_value_n_total_roundtrip(self):
        e = engine_v3()
        row = e._avg_row(("2017-06-01", 12.558217098051976, 96470, 1211108.0), grouping="month")
        self.assertEqual(row["n"], 96470)
        self.assertEqual(row["value"], "12.558217098051976")

    def test_weighted_reaggregation_not_simple_average(self):
        # 跨月聚合必须 Σ(total)/Σ(n)——用两月 fixture 验证与简单平均的差异被暴露
        e = engine_v3()
        r1 = e._avg_row(("2017-06-01", 10.0, 2, 20.0), grouping="month")
        r2 = e._avg_row(("2017-07-01", 20.0, 1, 20.0), grouping="month")
        weighted = (Decimal(r1["total_days"]) + Decimal(r2["total_days"])) / (r1["n"] + r2["n"])
        simple = (Decimal(r1["value"]) + Decimal(r2["value"])) / 2
        self.assertEqual(weighted, Decimal(40) / 3)
        self.assertNotEqual(weighted, simple)  # 13.33… ≠ 15.0——加权与简单平均不同


class TestCIdentity(unittest.TestCase):
    def test_v3_tamper_refused(self):
        import json as _json
        raw = catmod.PROFILE_CATALOG_PATHS["v3"].read_text(encoding="utf-8")
        d = _json.loads(raw)
        d["warehouse_binding"]["data_version"] = "0" * 64
        p = REPO / "Temp/mc_author/MC-04/_tampered_v3.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(_json.dumps(d, ensure_ascii=False), encoding="utf-8")
        try:
            with self.assertRaises(catmod.CatalogError):
                eng.MetricEngine(catalog_path=p, connection_factory=ZeroCallFactory(), profile="v3")
        finally:
            p.unlink(missing_ok=True)

    def test_c_metric_set_tamper(self):
        import json as _json
        raw = catmod.PROFILE_CATALOG_PATHS["v3"].read_text(encoding="utf-8")
        d = _json.loads(raw)
        d["metrics"]["m99_fake"] = dict(d["metrics"]["m14_ontime_delivery_rate"])
        p = REPO / "Temp/mc_author/MC-04/_tampered_v3b.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(_json.dumps(d, ensure_ascii=False), encoding="utf-8")
        try:
            with self.assertRaises(catmod.CatalogError):
                catmod.load_catalog(p, profile="v3")
        finally:
            p.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
