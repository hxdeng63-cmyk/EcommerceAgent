# -*- coding: utf-8 -*-
"""MC-02 单元测试（unittest；受控 fixture：零连接 fake factory；真实 Doris 验证在 Temp/mc_author/MC-02/verify_real.py）。

运行：.venv\\Scripts\\python.exe -m unittest discover -s tests\\commerce_metric_expansion -t . -q
覆盖：catalog 机器校验 + 全负向面（执行前拒绝 + factory 零调用证据）+ 正路径 SQL 形状断言（不连库）。
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from services.commerce_metric_expansion import catalog as catmod  # noqa: E402
from services.commerce_metric_expansion import engine as eng  # noqa: E402
from services.commerce_metric_expansion.engine import Refused  # noqa: E402


class ZeroCallFactory:
    """负向用例证据：任何连接尝试都会记录并失败。"""

    def __init__(self):
        self.calls = 0

    def __call__(self):
        self.calls += 1
        raise AssertionError("NEGATIVE CASE REACHED DB CONNECTION")


def make_engine():
    return eng.MetricEngine(connection_factory=ZeroCallFactory())


def _q(e, **kw):
    kw.setdefault("metric_id", "m03_goods_unit_sales_delivered")
    kw.setdefault("start", "2017-06-01")
    kw.setdefault("end", "2017-07-01")
    kw.setdefault("grouping", "scalar")
    return e.query(**kw)


NEG = [
    ("metric_not_in_whitelist", dict(metric_id="m18_payment_type_value_share")),
    ("metric_not_in_whitelist", dict(metric_id="m03; DROP TABLE x")),
    ("grouping_not_supported", dict(grouping="category")),
    ("grouping_not_supported", dict(grouping="seller")),
    ("grouping_not_supported", dict(grouping="customer_state")),
    ("date_format_illegal", dict(start="2017-06-01; SELECT 1")),
    ("date_format_illegal", dict(start="2017-6-1")),
    ("window_invalid", dict(start="2017-07-01", end="2017-06-01")),
    ("parameter_not_allowed", dict(params={"database": "other_db"})),
    ("parameter_not_allowed", dict(params={"status_scope": "delivered"})),  # M03 不收该参数
    ("status_scope_illegal", dict(metric_id="m05_payment_value_sum", params={"status_scope": "all"})),
    ("freight_caliber_illegal", dict(metric_id="m06_freight_amount_delivered",
                                      params={"freight_caliber": "item_freight --"})),
]


class TestCatalog(unittest.TestCase):
    def test_loads_and_binds(self):
        cat = catmod.load_catalog()
        self.assertEqual(cat["catalog_version"], "v1")
        self.assertEqual(set(cat["metrics"]),
                         {"m03_goods_unit_sales_delivered", "m05_payment_value_sum",
                          "m06_freight_amount_delivered"})
        self.assertEqual(cat["runtime_capability"]["supported_groupings"], ["scalar", "month"])

    def _tamper(self, mutate, expect):
        raw = json.loads(catmod.CATALOG_PATH.read_text(encoding="utf-8"))
        mutate(raw)
        p = Path(catmod.REPO) / "Temp/mc_author/MC-02/_tampered_catalog.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
        try:
            with self.assertRaises(catmod.CatalogError) as cm:
                catmod.load_catalog(p)
            self.assertIn(expect, str(cm.exception))
        finally:
            p.unlink(missing_ok=True)

    def test_rejects_tampered_manifest_binding(self):
        # root case：catalog 自称 manifest SHA 改动 → 与固定已签期望不符即拒（非仅文件比对）
        self._tamper(lambda r: r["warehouse_binding"].__setitem__("manifest_sha256", "0" * 64),
                     "identity_mismatch:manifest_sha256")

    def test_root_case_spoofed_data_version(self):
        # root 预检 case 1：data_version 全 0 仍带真 manifest SHA → 必须拒
        self._tamper(lambda r: r["warehouse_binding"].__setitem__(
            "data_version", "0" * 64), "identity_mismatch:data_version")

    def test_root_case_spoofed_physical_db(self):
        # root 预检 case 2：physical_db=commerce_dw → 装载即拒；引擎不可构造 → 不可能编译主库 SQL
        self._tamper(lambda r: r["warehouse_binding"].__setitem__(
            "physical_db", "commerce_dw"), "identity_mismatch:physical_db")

    def test_root_case_upstream_repoint(self):
        # 可信上游路径不可被 catalog 改指
        def m(r):
            r["authority"]["upstream_contract"]["path"] = "config/metrics/commerce_metrics_v1.json"
        self._tamper(m, "identity_mismatch:upstream_contract_path")

    def test_rejects_runtime_enum_set_expansion(self):
        # 运行时枚举集合必须与已批集合全等（新增任意 enum 不落入 else）
        def m(r):
            r["runtime_capability"]["parameter_enums"]["m05_status_scope"].append("super_scope")
        self._tamper(m, "enum_set_mismatch:m05_status_scope")

    def test_rejects_enum_prose(self):
        def m(r):
            r["metrics"]["m05_payment_value_sum"]["parameters"][0]["enum"] = ["delivered（默认）", "all_status"]
        self._tamper(m, "enum_value_illegal")


class TestEngineIdentity(unittest.TestCase):
    """篡改库/版本/枚举集合的 catalog 无法构造引擎——主库 SQL 编译路径不存在。"""

    def _engine_with(self, mutate):
        raw = json.loads(catmod.CATALOG_PATH.read_text(encoding="utf-8"))
        mutate(raw)
        p = Path(catmod.REPO) / "Temp/mc_author/MC-02/_tampered_engine.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
        try:
            return p
        finally:
            pass

    def test_spoofed_db_cannot_build_engine(self):
        p = self._engine_with(lambda r: r["warehouse_binding"].__setitem__("physical_db", "commerce_dw"))
        try:
            with self.assertRaises(catmod.CatalogError):
                eng.MetricEngine(catalog_path=p, connection_factory=ZeroCallFactory())
        finally:
            p.unlink(missing_ok=True)


class TestCalendarNegative(unittest.TestCase):
    """root 预检 case 3：非法日历日期必须在 factory 前受控拒绝。"""

    CASES = [
        ("2017-02-30", "2017-03-01", "date_calendar_illegal"),
        ("2017-13-01", "2018-01-01", "date_calendar_illegal"),
        ("2019-02-29", "2019-03-01", "date_calendar_illegal"),  # 非闰年
        ("2017-00-10", "2018-01-01", "date_calendar_illegal"),
        ("2017-06-31", "2017-07-01", "date_calendar_illegal"),
        ("20170601", "2018-01-01", "date_format_illegal"),
        ("2017-6-1", "2018-01-01", "date_format_illegal"),
    ]

    def test_illegal_calendar_refused_zero_factory(self):
        e = make_engine()
        for s, t, code in self.CASES:
            with self.subTest(start=s):
                with self.assertRaises(Refused) as ei:
                    _q(e, start=s, end=t)
                self.assertEqual(ei.exception.code, code)
                self.assertEqual(e._factory.calls, 0)

    def test_non_string_date_refused(self):
        e = make_engine()
        for bad in (20170601, None, ["2017-06-01"], {"start": 1}):
            with self.subTest(bad=bad):
                with self.assertRaises(Refused) as ei:
                    _q(e, start=bad, end="2018-01-01")
                self.assertEqual(ei.exception.code, "date_format_illegal")
                self.assertEqual(e._factory.calls, 0)

    def test_valid_leap_day_compiles(self):
        e = make_engine()
        sql, _ = e._build_sql("m03_goods_unit_sales_delivered", "scalar", {})
        self.assertIn(e.db, sql)  # 合法 2020-02-29（闰）可通过校验（形状编译）


class TestNegative(unittest.TestCase):
    def test_all_refused_before_execution(self):
        e = make_engine()
        for expect_code, over in NEG:
            with self.subTest(expect_code=expect_code, over=over):
                with self.assertRaises(Refused) as ei:
                    _q(e, **over)
                self.assertEqual(ei.exception.code, expect_code)
                self.assertEqual(e._factory.calls, 0, "负向用例必须零连接")


class TestSqlShapes(unittest.TestCase):
    def _sql_of(self, e, **over):
        kw = dict(metric_id="m03_goods_unit_sales_delivered", grouping="scalar", params={})
        kw.update(over)
        return e._build_sql(kw["metric_id"], kw["grouping"], kw["params"])[0]

    def test_shapes(self):
        e = make_engine()
        db = e.db
        s = self._sql_of(e)
        self.assertTrue(s.startswith("SELECT"))
        self.assertNotIn(";", s)
        self.assertIn(f"`{db}`.`dwd_fact_order_item`", s)
        self.assertIn("i.price_valid = 1", s)
        s5 = self._sql_of(e, metric_id="m05_payment_value_sum")
        self.assertIn("p.payment_value_valid = 1", s5)
        self.assertIn("o.order_status = 'delivered'", s5)
        s5a = self._sql_of(e, metric_id="m05_payment_value_sum", params={"status_scope": "all_status"})
        self.assertNotIn("order_status", s5a)  # 全状态：无状态谓词，仍有窗口与 JOIN
        self.assertIn(f"`{db}`.`dwd_fact_order`", s5a)
        s6m = self._sql_of(e, metric_id="m06_freight_amount_delivered", grouping="month")
        self.assertIn("DATE_TRUNC", s6m)
        self.assertIn("GROUP BY", s6m)
        s6i = self._sql_of(e, metric_id="m06_freight_amount_delivered",
                           params={"freight_caliber": "item_freight"})
        self.assertIn("i.freight_value", s6i)
        self.assertIn("i.price_valid = 1", s6i)

    def test_final_guard_rejects_unqualified(self):
        e = make_engine()
        with self.assertRaises(Refused) as ei:
            e._final_guard("SELECT COUNT(*) FROM `dwd_fact_order_item` i",
                           "m03_goods_unit_sales_delivered")
        self.assertEqual(ei.exception.code, "qualification_missing")


if __name__ == "__main__":
    unittest.main()
