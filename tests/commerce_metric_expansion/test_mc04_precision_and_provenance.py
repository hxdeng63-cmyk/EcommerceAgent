# -*- coding: utf-8 -*-
"""MC-04 revision2 修复测试：M12 精确支撑/provenance 如实/历史 SQL 原文比较/Path 身份。

运行：.venv\\Scripts\\python.exe -m unittest discover -s tests\\commerce_metric_expansion -t . -q
全部走实际 query/装配路径（受控 fixture 行经真实 engine 方法/连接工厂），不复制实现算法。
"""
from __future__ import annotations

import json
import sys
import unittest
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from services.commerce_metric_expansion import catalog as catmod  # noqa: E402
from services.commerce_metric_expansion import engine as eng  # noqa: E402
from services.commerce_metric_expansion.engine import Refused  # noqa: E402

M12 = "m12_avg_delivery_duration"


class FakeCursor:
    def __init__(self, rows, cols):
        self._rows = rows
        self.description = [(c, None, None, None, None, None, None, None, None, None)
                            for c in cols]

    def execute(self, sql, bind=None):
        self.executed_sql, self.executed_bind = sql, bind

    def fetchall(self):
        return self._rows


class FakeConn:
    def __init__(self, rows, cols):
        self._rows, self._cols = rows, cols
        self.cursor_obj = None

    def cursor(self):
        self.cursor_obj = FakeCursor(self._rows, self._cols)
        return self.cursor_obj

    def close(self):
        pass


class CountingFactory:
    def __init__(self, rows, cols):
        self.rows, self.cols = rows, cols
        self.calls = 0

    def __call__(self):
        self.calls += 1
        return FakeConn(self.rows, self.cols)


def engine_v3_with(rows, cols):
    f = CountingFactory(rows, cols)
    e = eng.MetricEngine(connection_factory=f, profile="v3")
    return e, f


class TestPrecisionSupport(unittest.TestCase):
    """ROOT-MC04-1：整数总秒支撑 + 应用层 Decimal 精确 total_days（走真实装配）。"""

    TS_FULL = [(12.558217098051976, 96470, 104672839978)]
    TS_COLS = ["value", "n", "total_days_source_seconds"]

    def test_exact_seconds_and_decimal_total_days(self):
        e, f = engine_v3_with(self.TS_FULL, self.TS_COLS)
        out = e.query(M12, start="2016-01-01", end="2019-01-01",
                      params={"duration_caliber": "ts_precise"})
        row = out["rows"][0]
        self.assertEqual(row["total_days_source_seconds"] if "total_days_source_seconds" in row
                         else row.get("total_seconds"), 104672839978)
        self.assertTrue(row["total_days"].startswith("1211491.2034490740"))
        # 精确可复算：total_days*86400 == 总秒（Decimal 精确往返）
        self.assertEqual(Decimal(row["total_days"]) * 86400, Decimal(104672839978))

    def test_month_weighted_exact_vs_scalar_tight(self):
        # 两月受控 fixture（整数秒）：加权重聚合精确一致（Decimal 无舍入——非放宽容差）
        m1 = eng.MetricEngine._avg_row(("2017-06-01", 10.0, 2, 1728000), "month",
                                        caliber="ts_precise")
        m2 = eng.MetricEngine._avg_row(("2017-07-01", 20.0, 1, 3456000), "month",
                                        caliber="ts_precise")
        weighted = (Decimal(m1["total_seconds"] + m2["total_seconds"])) / (m1["n"] + m2["n"]) / 86400
        self.assertEqual(weighted, Decimal(5184000) / 3 / 86400)  # 精确无舍入

    def test_natural_day_integer_support(self):
        e, f = engine_v3_with([(12.496848761272934, 96470, 1204846)], 
                              ["value", "n", "total_days_natural"])
        out = e.query(M12, start="2016-01-01", end="2019-01-01",
                      params={"duration_caliber": "natural_day"})
        row = out["rows"][0]
        self.assertEqual(row["total_days_natural"], 1204846)
        self.assertEqual(row["total_days"], "1204846")

    def test_sql_keeps_integer_support_no_db_division(self):
        e = eng.MetricEngine(connection_factory=CountingFactory([], []), profile="v3")
        sql, _ = e._build_sql(M12, "scalar", {"duration_caliber": "ts_precise"})
        self.assertIn("AS total_days_source_seconds", sql)
        self.assertNotIn("/ 86400.0 AS total_days_source_seconds", sql)
        self.assertNotIn("AS total_days\n", sql)
        sn, _ = e._build_sql(M12, "scalar", {"duration_caliber": "natural_day"})
        self.assertIn("AS total_days_natural", sn)


class TestProvenanceTruthfulness(unittest.TestCase):
    """ROOT-MC04-2：NULL 保留不标 coalesced；A 批真补零仍 true；ratio 零分母独立标记。"""

    def test_m12_empty_window_null_retained_not_coalesced(self):
        e, f = engine_v3_with([(None, 0, None)], ["value", "n", "total_days_source_seconds"])
        out = e.query(M12, start="2019-01-01", end="2019-02-01")
        row, prov = out["rows"][0], out["provenance"]
        self.assertIsNone(row["value"])
        self.assertEqual(row["n"], 0)
        self.assertEqual(row["total_days"], "0")
        self.assertFalse(prov["empty_set_coalesced_per_contract"])  # NULL 保留——非 coalesce
        self.assertTrue(prov["avg_null_retained"])

    def test_a_batch_sum_coalesce_still_true(self):
        # M06 空窗（受控行：SUM→None）——A 批真补零语义保持
        e, f = engine_v3_with([(None,)], ["value"])
        out = e.query("m06_freight_amount_delivered", start="2019-01-01", end="2019-02-01")
        self.assertEqual(out["rows"][0]["value"], "0")
        self.assertTrue(out["provenance"]["empty_set_coalesced_per_contract"])

    def test_ratio_zero_denominator_flags(self):
        for metric in ("m07_order_cancel_rate", "m09_observed_repeat_purchase_rate",
                       "m14_ontime_delivery_rate", "m17_review_record_bad_rate",
                       "m20_review_comment_coverage"):
            with self.subTest(metric=metric):
                e, f = engine_v3_with([(None, 0)], ["numerator", "denominator"])
                out = e.query(metric, start="2019-01-01", end="2019-02-01")
                row, prov = out["rows"][0], out["provenance"]
                self.assertIsNone(row["value"])
                self.assertEqual((row["numerator"], row["denominator"]), (0, 0))
                self.assertTrue(prov["zero_denominator_null"])
                self.assertFalse(prov["empty_set_coalesced_per_contract"])  # ratio 不标 coalesced


class TestHistoricalSqlInvariance(unittest.TestCase):
    """对历史签收原文 SQL（MC-04 末轮 attempt 的 provenance.sql）逐条比较（非仅可编译）。

    A/B/M14/M17/M20 必须逐字节不变；M12 ts SQL 预期变化（本修复目标）。
    """

    def test_non_m12_sql_identical_to_signed_history(self):
        att4 = sorted((REPO / "Temp/mc_author/MC-04").glob("attempt_*"))[-1]
        compared, m12_seen = 0, 0
        for f in sorted(att4.glob("call_*.json")):
            rec = json.loads(f.read_text(encoding="utf-8"))
            if "exit" not in rec or rec["exit"] != 0 or not rec["stdout"]:
                continue
            d = json.loads(rec["stdout"])
            mid = d["metric_id"]
            profile = d["provenance"].get("profile", "v1")
            if mid == M12:
                m12_seen += 1
                continue
            e = eng.MetricEngine(connection_factory=CountingFactory([], []),
                                  profile=profile)
            sql_now = e._build_sql(mid, d["granularity"], d["params"])[0]
            self.assertEqual(sql_now, d["provenance"]["sql"],
                             f"SQL drifted for {mid}/{d['granularity']}/{d['params']}")
            compared += 1
        self.assertGreaterEqual(compared, 10, "历史比较样本不足")
        self.assertGreaterEqual(m12_seen, 1, "历史 M12 样本应在场（其 SQL 预期已变更）")


class TestPathIdentity(unittest.TestCase):
    """路径身份修正：str 传入不再 AttributeError，归一 Path 后受控拒绝。"""

    def test_str_catalog_path_controlled_refusal(self):
        bogus = str(REPO / "config/metrics/nonexistent_catalog.json")
        with self.assertRaises(catmod.CatalogError) as cm:
            eng.MetricEngine(catalog_path=bogus,
                             connection_factory=CountingFactory([], []), profile="v3")
        self.assertIn("catalog_missing", str(cm.exception))

    def test_engine_repo_anchor_is_path(self):
        self.assertIsInstance(catmod.REPO, Path)


if __name__ == "__main__":
    unittest.main()
