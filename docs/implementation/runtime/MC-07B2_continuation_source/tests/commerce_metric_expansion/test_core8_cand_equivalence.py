# -*- coding: utf-8 -*-
"""MC-07B2 测试：core8 适配器守卫（连接前 factory=0）/sqlite 合成语义（M04/M10/M11 关键反例）。

合成 fixture 声明：sqlite 内存库（受控合成非金标）——仅验证数学形状与政策语义；
真实等价由 Temp/mc_author/MC-07B2/real_probe.py 独立实测（unittest 不触真实库）。
运行：.venv\\Scripts\\python.exe -m unittest tests.commerce_metric_expansion.test_core8_cand_equivalence -q
"""
from __future__ import annotations

import importlib
import json
import sqlite3
import sys
import unittest
import unittest.mock
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

C8 = importlib.import_module("services.commerce_metric_expansion.core8_cand_adapter")


class CountingFactory:
    def __init__(self):
        self.calls = 0

    def __call__(self):
        self.calls += 1
        raise AssertionError("guard must refuse BEFORE connection")


class TestParamGuards(unittest.TestCase):
    def setUp(self):
        self.cf = CountingFactory()

    def refuse(self, code, **kw):
        with self.assertRaises(C8.Core8Refused) as ei:
            C8.query_core8(**kw, connect_fn=self.cf)
        self.assertEqual(ei.exception.code, code)
        self.assertEqual(self.cf.calls, 0)

    def test_metric_invalid(self):
        self.refuse("metric_invalid", metric="M99", start="2017-06-01", end="2017-07-01")

    def test_m15_month_not_supported(self):
        self.refuse("group_not_supported_for_metric", metric="M15", group="month",
                     start="2017-06-01", end="2017-07-01")

    def test_m16_month_not_supported(self):
        self.refuse("group_not_supported_for_metric", metric="M16", group="month",
                     start="2017-06-01", end="2017-07-01")

    def test_m10_scalar_not_supported(self):
        self.refuse("group_not_supported_for_metric", metric="M10", group="scalar",
                     start="2017-06-01", end="2017-07-01")

    def test_window_bad_and_path(self):
        self.refuse("window_invalid", metric="M01", start=Path("x"), end="2017-07-01")
        self.refuse("window_invalid", metric="M01", start="2017-6-1", end="2017-07-01")

    def test_calendar_reversed(self):
        self.refuse("calendar_invalid", metric="M01", start="2017-07-01", end="2017-06-01")

    def test_category_quote_and_wrong_metric(self):
        self.refuse("category_invalid", metric="M11", start="2017-06-01", end="2017-07-01",
                     group="month", category="cat'egory")
        self.refuse("category_not_supported_for_metric", metric="M01",
                     start="2017-06-01", end="2017-07-01", category="x")


class TestIdentityGuardIsolated(unittest.TestCase):
    """身份守卫（隔离 fixture 根——零 live 写）：镜像绑定+父 manifest 后篡改 manifest 副本。"""

    FIXTURE = REPO / "Temp/mc_author/MC-07B2/revision_testfixture"

    def setUp(self):
        self.cf = CountingFactory()
        b = json.loads((REPO / C8.BINDING_REL).read_text(encoding="utf-8"))
        root = self.FIXTURE / self.id().rsplit(".", 1)[-1]
        for src, rel in [(REPO / C8.BINDING_REL, C8.BINDING_REL),
                          (REPO / b["parent"]["manifest"], b["parent"]["manifest"])]:
            dst = root / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(src.read_bytes())
        self._patch = unittest.mock.patch.object(C8, "REPO", root)
        self._patch.start()

    def tearDown(self):
        self._patch.stop()
        import shutil
        shutil.rmtree(self.FIXTURE, ignore_errors=True)

    def test_manifest_tamper_refused_preconnection(self):
        b = json.loads((Path(C8.REPO) / C8.BINDING_REL).read_text(encoding="utf-8"))
        mp = Path(C8.REPO) / b["parent"]["manifest"]
        mp.write_bytes(mp.read_bytes() + b"\n")  # 篡改 fixture 副本
        with self.assertRaises(C8.Core8Refused) as ei:
            C8.query_core8("M01", "2017-06-01", "2017-07-01", connect_fn=self.cf)
        self.assertEqual(ei.exception.code, "parent_manifest_sha_mismatch")
        self.assertEqual(self.cf.calls, 0)


class _Cur:
    def __init__(self, cur):
        self._cur = cur

    def execute(self, sql, params=None):
        s = sql.replace("`", "")
        par = json.loads((REPO / C8.BINDING_REL).read_text(encoding="utf-8"))["parent"]
        s = s.replace(f"{par['db']}.dwd_fact_order_item", "items")  # 先长名后短名
        s = s.replace(f"{par['db']}.dwd_fact_order", "orders")
        s = s.replace(f"{par['db']}.bridge_order_category", "bridge")
        s = s.replace(f"{par['db']}.m4_v_order_scope", "scope")
        s = s.replace(" AS CHAR)", " AS TEXT)")
        self._cur.execute(s)

    @property
    def description(self):
        return self._cur.description

    def fetchall(self):
        return self._cur.fetchall()


class _Conn:
    def __init__(self, cur):
        self._cur = cur

    def cursor(self):
        return _Cur(self._cur)

    def close(self):
        pass


def make_db(order_rows, item_rows, bridge_rows=None, scope_rows=None):
    db = sqlite3.connect(":memory:")
    c = db.cursor()
    c.execute("CREATE TABLE orders (order_id TEXT, order_status TEXT, "
               "order_purchase_timestamp TEXT)")
    c.executemany("INSERT INTO orders VALUES (?,?,?)", order_rows)
    c.execute("CREATE TABLE items (order_id TEXT, price REAL, price_valid INT)")
    c.executemany("INSERT INTO items VALUES (?,?,?)", item_rows)
    if bridge_rows is not None:
        c.execute("CREATE TABLE bridge (order_id TEXT, category TEXT, "
                   "translated_flag INT, item_amount REAL)")
        c.executemany("INSERT INTO bridge VALUES (?,?,?,?)", bridge_rows)
    if scope_rows is not None:
        c.execute("CREATE TABLE scope (is_delivered INT, purchase_ts TEXT, m13_eligible INT, "
                   "m13_excluded_reason TEXT, late_group TEXT, delivered_date TEXT, "
                   "score_rated INT, rep_review_score_d04 REAL)")
        c.executemany("INSERT INTO scope VALUES (?,?,?,?,?,?,?,?)", scope_rows)
    db.commit()
    return db, c


ORDERS = [("O1", "delivered", "2017-05-10 10:00:00"),
           ("O2", "delivered", "2017-06-05 10:00:00"),
           ("O3", "delivered", "2017-07-01 00:00:00"),  # 右开边界外
           ("O4", "canceled", "2017-06-20 10:00:00"),
           ("O5", "delivered", "2017-06-25 10:00:00")]
ITEMS = [("O1", 100.0, 1), ("O1", 50.0, 0),  # 无效明细不计
          ("O2", 200.0, 1), ("O3", 999.0, 1), ("O4", 500.0, 1), ("O5", 30.0, 1)]


class TestSyntheticSemantics(unittest.TestCase):
    def test_m04_scalar_aggregate_then_divide(self):
        db, c = make_db(ORDERS, ITEMS)
        out = C8.query_core8("M04", "2017-05-01", "2017-07-01", "scalar",
                              connect_fn=lambda: _Conn(c))
        row = out["rows"][0]
        self.assertEqual(row["revenue"], 100.0 + 200.0 + 30.0)  # price_valid=1 ∩ delivered ∩ 窗内
        self.assertEqual(row["orders"], 3)
        self.assertAlmostEqual(row["aov"], 330.0 / 3)

    def test_m04_month_right_open_boundary(self):
        db, c = make_db(ORDERS, ITEMS)
        out = C8.query_core8("M04", "2017-05-01", "2017-07-01", "month",
                              connect_fn=lambda: _Conn(c))
        by = {r["ym"]: r for r in out["rows"]}
        self.assertEqual(set(by), {"2017-05", "2017-06"})  # 07-01 右开排除
        self.assertEqual(by["2017-05"]["revenue"], 100.0)

    def test_m10_policy(self):
        # 5 月 40 单（可比）/6 月 30 单（可比）/7 月 2 单（不足 30→NULL）
        orders = [(f"O{i}", "delivered", f"2017-05-{(i % 28) + 1:02d} 10:00:00") for i in range(40)]
        orders += [(f"P{i}", "delivered", f"2017-06-{(i % 28) + 1:02d} 10:00:00") for i in range(30)]
        orders += [("Q1", "delivered", "2017-07-01 10:00:00"), ("Q2", "delivered", "2017-07-02 10:00:00")]
        items = [(o[0], 10.0, 1) for o in orders]
        # 6 月金额翻倍：改 P* 的价格
        items = [(o[0], (20.0 if o[0].startswith("P") else 10.0), 1) for o in orders]
        db, c = make_db(orders, items)
        out = C8.query_core8("M10", "2017-05-01", "2017-08-01", "month",
                              connect_fn=lambda: _Conn(c))
        by = {r["ym"]: r for r in out["rows"]}
        self.assertTrue(by["2017-06"]["comparable"])
        self.assertAlmostEqual(by["2017-06"]["mom_pct"], (600.0 - 400.0) / 400.0)
        self.assertFalse(by["2017-07"]["comparable"])
        self.assertIsNone(by["2017-07"]["mom_pct"])  # 两侧≥30 不满足→NULL
        self.assertEqual(by["2017-07"]["orders"], 2)

    def test_m10_gap_not_comparable(self):
        # 5 月与 7 月（6 月缺行）→ 7 月非可比 NULL
        orders = [(f"O{i}", "delivered", f"2017-05-{(i % 28) + 1:02d} 10:00:00") for i in range(40)]
        orders += [(f"Q{i}", "delivered", f"2017-07-{(i % 28) + 1:02d} 10:00:00") for i in range(40)]
        items = [(o[0], 10.0, 1) for o in orders]
        db, c = make_db(orders, items)
        out = C8.query_core8("M10", "2017-05-01", "2017-08-01", "month",
                              connect_fn=lambda: _Conn(c))
        by = {r["ym"]: r for r in out["rows"]}
        self.assertFalse(by["2017-07"]["comparable"])  # 非日历相邻
        self.assertIsNone(by["2017-07"]["mom_pct"])
        self.assertEqual(by["2017-07"]["amount"], 400.0)  # 金额原样保留

    def test_m11_denominator_not_shrunk_and_unknown_kept(self):
        bridge = [("O1", "cat_a", 1, 100.0), ("O1", "UNKNOWN", -1, 60.0),
                   ("O2", "cat_a", 1, 200.0), ("O2", "moveis_comodidade", 0, 40.0)]
        db, c = make_db(ORDERS[:2] + [("OX", "delivered", "2017-06-01 10:00:00")], ITEMS[:2], bridge)
        out = C8.query_core8("M11", "2017-05-01", "2017-07-01", "month",
                              connect_fn=lambda: _Conn(c))
        rows = out["rows"]
        cats = {r["category"] for r in rows}
        self.assertIn("UNKNOWN", cats)  # UNKNOWN 保留
        self.assertIn("moveis_comodidade", cats)  # 未译 PT 保留
        mt = {r["month_total"] for r in rows}
        self.assertEqual(mt, {400.0})  # 分母=同月全体（O1+O2 桥内全部）
        cat_a = next(r for r in rows if r["category"] == "cat_a")
        self.assertAlmostEqual(cat_a["share"], 300.0 / 400.0)
        # category 过滤：只筛行不缩分母
        out2 = C8.query_core8("M11", "2017-05-01", "2017-07-01", "month",
                               category="cat_a", connect_fn=lambda: _Conn(c))
        self.assertEqual({r["category"] for r in out2["rows"]}, {"cat_a"})
        self.assertEqual({r["month_total"] for r in out2["rows"]}, {400.0})  # 分母不变

    def test_m13_scalar_shape(self):
        scope = [(1, "2017-06-01 10:00:00", 1, None, "late", "2017-06-10", 1, 2.0),
                  (1, "2017-06-02 10:00:00", 1, None, "on_time", "2017-06-08", 1, 5.0),
                  (1, "2017-06-03 10:00:00", 0, "missing_delivered_date", None, None, 0, None)]
        db, c = make_db([], [], scope_rows=scope)
        out = C8.query_core8("M13", "2017-06-01", "2017-07-01", "scalar",
                              connect_fn=lambda: _Conn(c))
        row = out["rows"][0]
        self.assertEqual(row["base_orders"], 2)
        self.assertEqual(row["delivered_total"], 3)
        self.assertEqual(row["missing_delivered"], 1)
        self.assertAlmostEqual(row["late_rate"], 0.5)


if __name__ == "__main__":
    unittest.main()
