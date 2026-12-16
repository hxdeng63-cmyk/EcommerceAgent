# -*- coding: utf-8 -*-
"""MC-07B2 测试：core8 适配器守卫（连接前 factory=0）/sqlite 合成语义（M04/M10/M11 关键反例）。

合成 fixture 声明：sqlite 内存库（受控合成非金标）——仅验证数学形状与政策语义；
真实等价由 Temp/mc_author/MC-07B2/revision3/real_probe_r3.py 独立实测（unittest 不触真实库）。
零 live 写/零网络：所有 query_core8 调用注入 connect_fn；身份守卫 fixture 仅写
Temp/mc_author/MC-07B2/revision3/testfixture_identity（本批自有 Temp）。
revision3：审查 B1 回归——窗仅接受规范 ASCII YYYY-MM-DD，其余 ISO 形式（YYYYMMDD/星期日期等）
在拼 SQL 前以 window_invalid 拒绝（factory0）。
运行：.venv\\Scripts\\python.exe -B -m unittest tests.commerce_metric_expansion.test_core8_cand_equivalence -q
"""
from __future__ import annotations

import contextlib
import importlib
import io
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


class Reached(Exception):
    pass


class ReachFactory:
    """正常对照：记录守卫放行后到达连接工厂的次数。"""

    def __init__(self):
        self.calls = 0

    def __call__(self):
        self.calls += 1
        raise Reached()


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

    def test_category_format_whitelist(self):
        # 格式白名单：空白/分号/大小写漂移一律拒绝（仅 UNKNOWN 或 [a-z0-9_]）
        for bad in ("cat egory", "cat;DROP TABLE x", "Cat_A", "cat--"):
            self.refuse("category_invalid", metric="M11", start="2017-06-01", end="2017-07-01",
                        group="month", category=bad)

    def test_m10_m11_window_must_be_month_aligned(self):
        self.refuse("window_not_month_aligned", metric="M10", group="month",
                    start="2017-06-15", end="2017-07-01")
        self.refuse("window_not_month_aligned", metric="M10", group="month",
                    start="2017-06-01", end="2017-07-15")
        self.refuse("window_not_month_aligned", metric="M11", group="month",
                    start="2017-06-15", end="2017-07-01")

    # ---- revision3（审查 B1 回归）：非规范 ISO 形式须在拼 SQL 前以 window_invalid 拒绝 ----
    NONCANON = ["20180601", "2018-W23", "2018-W23-1", "2018-W01-1",  # 审查复现 4 式
                "2018-06-01T00:00:00", " 2018-06-01", "2018-06-01 ", "+2018-06-01",
                "2018/06/01", "2018152", None, 20180601, b"2018-06-01"]

    def test_window_noncanonical_iso_refused_factory0(self):
        for bad in self.NONCANON:
            self.refuse("window_invalid", metric="M01", start=bad, end="2018-07-01")
            self.refuse("window_invalid", metric="M01", start="2018-06-01", end=bad)
        # 真实日历校验保留：格式规范但不存在的日期仍 window_invalid；start>=end 仍 calendar_invalid
        self.refuse("window_invalid", metric="M01", start="2018-02-30", end="2018-07-01")
        self.refuse("calendar_invalid", metric="M01", start="2018-07-01", end="2018-07-01")

    def test_window_noncanonical_refused_for_m10_m11_month_before_alignment(self):
        # 合法 group=month（不被更早的 group 拒绝掩盖）：星期日期=月初须 window_invalid，
        # 而非偶然的 window_not_month_aligned 或 _prev_ym 的普通 ValueError
        for metric in ("M10", "M11"):
            self.refuse("window_invalid", metric=metric, group="month",
                        start="2018-W01-1", end="2018-02-01")
            self.refuse("window_invalid", metric=metric, group="month",
                        start="2018-06-01", end="2018-W23-1")
            self.refuse("window_invalid", metric=metric, group="month",
                        start="20180601", end="20180701")

    def test_canonical_dates_pass_guard_and_reach_factory(self):
        # 正常对照：规范日期通过守卫到达连接工厂（恰 1 次）——确认未误拒
        for kw in (dict(metric="M01", start="2018-06-01", end="2018-07-01"),
                   dict(metric="M01", group="month", start="2018-06-01", end="2018-07-01"),
                   dict(metric="M10", group="month", start="2018-06-01", end="2018-07-01"),
                   dict(metric="M11", group="month", start="2018-06-01", end="2018-07-01",
                        category="pc_gamer"),
                   dict(metric="M13", start="2018-06-01", end="2018-07-01"),
                   dict(metric="M01", start="2016-01-01", end="2019-12-31")):
            rf = ReachFactory()
            with self.assertRaises(Reached):
                C8.query_core8(**kw, connect_fn=rf)
            self.assertEqual(rf.calls, 1)

    def test_cli_noncanonical_date_exit2_refused(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = C8.main(["--metric", "M10", "--start", "2018-W01-1", "--end", "2018-02-01"])
        self.assertEqual(rc, 2)
        out = json.loads(buf.getvalue())
        self.assertEqual((out["refused"], out["code"]), (True, "window_invalid"))


class TestIdentityGuardIsolated(unittest.TestCase):
    """身份守卫（隔离 fixture 根——零 live 写）：镜像绑定+父 manifest 后篡改 manifest 副本。"""

    FIXTURE = REPO / "Temp/mc_author/MC-07B2/revision3/testfixture_identity"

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

    def test_manifest_content_tamper_refused_preconnection(self):
        # 副本保持合法 JSON 但 db/DV 与绑定不符 → 内容校验拒绝（需同时伪造 sha 不可行，故直接改绑定副本 sha）
        b = json.loads((Path(C8.REPO) / C8.BINDING_REL).read_text(encoding="utf-8"))
        mp = Path(C8.REPO) / b["parent"]["manifest"]
        m = json.loads(mp.read_text(encoding="utf-8"))
        m["data_version"] = "0" * 64
        mp.write_text(json.dumps(m), encoding="utf-8")
        import hashlib
        bp = Path(C8.REPO) / C8.BINDING_REL
        b["parent"]["manifest_sha256"] = hashlib.sha256(mp.read_bytes()).hexdigest()
        # 绑定文件 sha 由常量钉死：改绑定即 binding_sha_mismatch（第一道）；此处验证第一道
        bp.write_text(json.dumps(b), encoding="utf-8")
        with self.assertRaises(C8.Core8Refused) as ei:
            C8.query_core8("M01", "2017-06-01", "2017-07-01", connect_fn=self.cf)
        self.assertEqual(ei.exception.code, "binding_sha_mismatch")
        self.assertEqual(self.cf.calls, 0)


class _Cur:
    def __init__(self, cur):
        self._cur = cur
        self.executed: list[str] = []

    def execute(self, sql, params=None):
        s = sql.replace("`", "")
        par = json.loads((REPO / C8.BINDING_REL).read_text(encoding="utf-8"))["parent"]
        # Doris→sqlite 仅语法翻译（语义不变）：DAY() 取日
        s = s.replace("MAX(DAY(o.order_purchase_timestamp))",
                      "MAX(CAST(SUBSTR(o.order_purchase_timestamp, 9, 2) AS INTEGER))")
        s = s.replace(f"{par['db']}.dwd_fact_order_item", "items")  # 先长名后短名
        s = s.replace(f"{par['db']}.dwd_fact_order", "orders")
        s = s.replace(f"{par['db']}.bridge_order_category", "bridge")
        s = s.replace(f"{par['db']}.m4_v_order_scope", "scope")
        s = s.replace(" AS CHAR)", " AS TEXT)")
        self.executed.append(s)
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
        # 列名=cand/m4_order_scope.sql 视图真实列（purchase_ts/purchase_ym）
        c.execute("CREATE TABLE scope (is_delivered INT, purchase_ts TEXT, purchase_ym TEXT, "
                   "m13_eligible INT, m13_excluded_reason TEXT, late_group TEXT, delivered_date TEXT, "
                   "score_rated INT, rep_review_score_d04 REAL)")
        c.executemany("INSERT INTO scope VALUES (?,?,?,?,?,?,?,?,?)", scope_rows)
    db.commit()
    return db, c


ORDERS = [("O1", "delivered", "2017-05-10 10:00:00"),
           ("O2", "delivered", "2017-06-05 10:00:00"),
           ("O3", "delivered", "2017-07-01 00:00:00"),  # 右开边界外
           ("O4", "canceled", "2017-06-20 10:00:00"),
           ("O5", "delivered", "2017-06-25 10:00:00")]
ITEMS = [("O1", 100.0, 1), ("O1", 50.0, 0),  # 无效明细不计
         ("O2", 200.0, 1), ("O3", 999.0, 1), ("O4", 500.0, 1), ("O5", 30.0, 1)]


def _month_orders(prefix: str, ym: str, n: int, last_day: int, days: int, price: float):
    """n 单：前 n-1 单落 1..days 日，最后一单落 last_day（控制 delivered_max_day）。"""
    orders = [(f"{prefix}{i}", "delivered", f"{ym}-{(i % days) + 1:02d} 10:00:00") for i in range(n - 1)]
    orders.append((f"{prefix}last", "delivered", f"{ym}-{last_day:02d} 10:00:00"))
    return orders, [(o[0], price, 1) for o in orders]


class TestSyntheticSemantics(unittest.TestCase):
    def test_m04_scalar_aggregate_then_divide(self):
        db, c = make_db(ORDERS, ITEMS)
        out = C8.query_core8("M04", "2017-05-01", "2017-07-01", "scalar",
                              connect_fn=lambda: _Conn(c))
        row = out["rows"][0]
        self.assertEqual(row["revenue"], 100.0 + 200.0 + 30.0)  # price_valid=1 ∩ delivered ∩ 窗内
        self.assertEqual(row["orders"], 3)
        self.assertAlmostEqual(row["aov"], 330.0 / 3)
        self.assertEqual((row["numerator"], row["denominator"]), (330.0, 3))

    def test_m04_month_right_open_boundary(self):
        db, c = make_db(ORDERS, ITEMS)
        out = C8.query_core8("M04", "2017-05-01", "2017-07-01", "month",
                              connect_fn=lambda: _Conn(c))
        by = {r["ym"]: r for r in out["rows"]}
        self.assertEqual(set(by), {"2017-05", "2017-06"})  # 07-01 右开排除
        self.assertEqual(by["2017-05"]["revenue"], 100.0)

    def test_m01_m02_same_caliber_rows(self):
        db, c = make_db(ORDERS, ITEMS)
        conn = lambda: _Conn(c)  # noqa: E731
        m01 = C8.query_core8("M01", "2017-05-01", "2017-07-01", "month", connect_fn=conn)
        m02 = C8.query_core8("M02", "2017-05-01", "2017-07-01", "scalar", connect_fn=conn)
        self.assertEqual([r["value"] for r in m01["rows"]], [100.0, 230.0])
        self.assertEqual(m02["rows"][0]["value"], 3)
        # 自洽：sql_sha256 可由 sql 复算
        import hashlib
        self.assertEqual(m01["provenance"]["sql_sha256"],
                         hashlib.sha256(m01["provenance"]["sql"].encode("utf-8")).hexdigest())
        self.assertEqual(m01["provenance"]["guard"]["referenced_views"],
                         sorted([f"{C8._verified_parent()['db']}.dwd_fact_order",
                                 f"{C8._verified_parent()['db']}.dwd_fact_order_item"]))

    def test_m10_policy(self):
        # 5 月 40 单（末日 31→full_in_sample）/6 月 30 单（末日 30→full_in_sample，金额翻倍）
        # /7 月 2 单（<30→sparse→NULL）
        o5, i5 = _month_orders("A", "2017-05", 40, 31, 28, 10.0)
        o6, i6 = _month_orders("P", "2017-06", 30, 30, 27, 20.0)
        o7 = [("Q1", "delivered", "2017-07-01 10:00:00"), ("Q2", "delivered", "2017-07-02 10:00:00")]
        db, c = make_db(o5 + o6 + o7, i5 + i6 + [(o[0], 10.0, 1) for o in o7])
        out = C8.query_core8("M10", "2017-05-01", "2017-08-01", "month",
                              connect_fn=lambda: _Conn(c))
        by = {r["ym"]: r for r in out["rows"]}
        self.assertEqual(set(by), {"2017-05", "2017-06", "2017-07"})
        self.assertEqual(by["2017-05"]["coverage_status"], "full_in_sample")
        self.assertEqual(by["2017-06"]["coverage_status"], "full_in_sample")
        self.assertTrue(by["2017-06"]["comparable"])
        self.assertAlmostEqual(by["2017-06"]["mom_pct"], (600.0 - 400.0) / 400.0)
        self.assertEqual(by["2017-06"]["prev_ym"], "2017-05")
        self.assertEqual(by["2017-06"]["prev_amount"], 400.0)
        self.assertFalse(by["2017-07"]["comparable"])
        self.assertEqual(by["2017-07"]["comparability"], "cur_sparse_below_threshold")
        self.assertIsNone(by["2017-07"]["mom_pct"])  # 两侧≥30 不满足→NULL
        self.assertEqual(by["2017-07"]["orders"], 2)
        self.assertEqual(by["2017-07"]["amount"], 20.0)  # 金额原样保留
        # 首月：基期 2017-04 无行→missing_prev_month→NULL（非截窗 LAG 伪 NULL）
        self.assertEqual(by["2017-05"]["comparability"], "missing_prev_month")
        self.assertIsNone(by["2017-05"]["mom_pct"])
        self.assertEqual(out["provenance"]["policy"], C8.M10_POLICY)

    def test_m10_june_only_gets_may_base_period(self):
        # 仅查六月：输出仅 2017-06，但基期五月合法取得（序列窗自 2017-05-01 起）
        o5, i5 = _month_orders("A", "2017-05", 40, 31, 28, 10.0)
        o6, i6 = _month_orders("P", "2017-06", 30, 30, 27, 20.0)
        db, c = make_db(o5 + o6, i5 + i6)
        out = C8.query_core8("M10", "2017-06-01", "2017-07-01", "month",
                              connect_fn=lambda: _Conn(c))
        self.assertEqual([r["ym"] for r in out["rows"]], ["2017-06"])
        r = out["rows"][0]
        self.assertEqual(r["prev_ym"], "2017-05")
        self.assertEqual(r["prev_amount"], 400.0)
        self.assertTrue(r["comparable"])
        self.assertAlmostEqual(r["mom_pct"], 0.5)
        self.assertEqual(out["provenance"]["series_window"]["start"], "2017-05-01")
        self.assertEqual(out["provenance"]["base_period_ym"], "2017-05")

    def test_m10_tail_month_not_comparable(self):
        # 6 月 40 单但最大下单日 29 < 30 天→tail_coverage_unverified→不可比（原 policy 尾月规则）
        o5, i5 = _month_orders("A", "2017-05", 40, 31, 28, 10.0)
        o6 = [(f"P{i}", "delivered", f"2017-06-{(i % 28) + 1:02d} 10:00:00") for i in range(40)]
        db, c = make_db(o5 + o6, i5 + [(o[0], 20.0, 1) for o in o6])
        out = C8.query_core8("M10", "2017-05-01", "2017-07-01", "month",
                              connect_fn=lambda: _Conn(c))
        by = {r["ym"]: r for r in out["rows"]}
        self.assertEqual(by["2017-06"]["coverage_status"], "tail_coverage_unverified")
        self.assertFalse(by["2017-06"]["full_in_sample"])
        self.assertEqual(by["2017-06"]["comparability"], "cur_tail_coverage_unverified")
        self.assertIsNone(by["2017-06"]["mom_pct"])
        self.assertEqual(by["2017-06"]["amount"], 800.0)
        # 五月→六月不可比时，七月基期六月 tail → prev_tail_coverage_unverified
        self.assertEqual(by["2017-05"]["comparability"], "missing_prev_month")

    def test_m10_prev_tail_blocks_next_month(self):
        o5 = [(f"A{i}", "delivered", f"2017-05-{(i % 28) + 1:02d} 10:00:00") for i in range(40)]
        o6, i6 = _month_orders("P", "2017-06", 30, 30, 27, 20.0)
        db, c = make_db(o5 + o6, [(o[0], 10.0, 1) for o in o5] + i6)
        out = C8.query_core8("M10", "2017-06-01", "2017-07-01", "month",
                              connect_fn=lambda: _Conn(c))
        self.assertEqual(out["rows"][0]["comparability"], "prev_tail_coverage_unverified")
        self.assertIsNone(out["rows"][0]["mom_pct"])

    def test_m10_gap_not_comparable(self):
        # 5 月与 7 月（6 月缺行）→ 7 月非可比 NULL
        o5, i5 = _month_orders("A", "2017-05", 40, 31, 28, 10.0)
        o7, i7 = _month_orders("Q", "2017-07", 40, 31, 28, 10.0)
        db, c = make_db(o5 + o7, i5 + i7)
        out = C8.query_core8("M10", "2017-05-01", "2017-08-01", "month",
                              connect_fn=lambda: _Conn(c))
        by = {r["ym"]: r for r in out["rows"]}
        self.assertFalse(by["2017-07"]["comparable"])  # 非日历相邻
        self.assertEqual(by["2017-07"]["comparability"], "missing_prev_month")
        self.assertIsNone(by["2017-07"]["mom_pct"])
        self.assertEqual(by["2017-07"]["amount"], 400.0)  # 金额原样保留

    def test_m11_denominator_not_shrunk_and_unknown_kept(self):
        bridge = [("O1", "cat_a", 1, 100.0), ("O1", "UNKNOWN", -1, 60.0),
                  ("O2", "cat_a", 1, 200.0), ("O2", "moveis_comodidade", 0, 40.0)]
        # O1/O2 同月（六月）：分母=同月全体 400；O1 为多品类订单（cat_a+UNKNOWN 两桥行）
        same_month = [(o[0], o[1], "2017-06-05 10:00:00") for o in ORDERS[:2]]
        db, c = make_db(same_month + [("OX", "delivered", "2017-06-01 10:00:00")], ITEMS[:2], bridge)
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
        self.assertEqual((cat_a["numerator"], cat_a["denominator"]), (300.0, 400.0))
        self.assertEqual({r["translated_flag"] for r in rows if r["category"] == "UNKNOWN"}, {-1})
        # category 过滤：只筛行不缩分母
        out2 = C8.query_core8("M11", "2017-05-01", "2017-07-01", "month",
                               category="cat_a", connect_fn=lambda: _Conn(c))
        self.assertEqual({r["category"] for r in out2["rows"]}, {"cat_a"})
        self.assertEqual({r["month_total"] for r in out2["rows"]}, {400.0})  # 分母不变
        # 多品类订单（O1 同时 cat_a+UNKNOWN）：(order_id,category) 桥粒度——金额按桥行不重复分配
        self.assertAlmostEqual(sum(r["amount"] for r in rows), 400.0)
        # 不存在的类目：空集（非报错）
        out3 = C8.query_core8("M11", "2017-05-01", "2017-07-01", "month",
                               category="no_such_cat", connect_fn=lambda: _Conn(c))
        self.assertEqual(out3["rows"], [])

    def test_m13_scalar_shape(self):
        scope = [(1, "2017-06-01 10:00:00", "2017-06", 1, None, "late", "2017-06-10", 1, 2.0),
                 (1, "2017-06-02 10:00:00", "2017-06", 1, None, "on_time", "2017-06-08", 1, 5.0),
                 (1, "2017-06-03 10:00:00", "2017-06", 0, "missing_delivered_date", None, None, 0, None),
                 (0, "2017-06-04 10:00:00", "2017-06", 0, None, None, None, 1, 4.0)]  # 非 delivered 不入分母
        db, c = make_db([], [], scope_rows=scope)
        out = C8.query_core8("M13", "2017-06-01", "2017-07-01", "scalar",
                              connect_fn=lambda: _Conn(c))
        row = out["rows"][0]
        self.assertEqual(row["base_orders"], 2)
        self.assertEqual(row["delivered_total"], 3)
        self.assertEqual(row["missing_delivered"], 1)
        self.assertTrue(row["exclusion_identity_ok"])  # 模板自洽：base+排除=delivered_total
        self.assertAlmostEqual(row["late_rate"], 0.5)
        self.assertEqual(out["provenance"]["template"], "services/sql/cand/m4_m13_global.sql")
        self.assertIn("o.purchase_ts >=", out["provenance"]["sql"])  # 窗列=视图真实列
        self.assertEqual(out["provenance"]["guard"]["referenced_views"],
                         [f"{C8._verified_parent()['db']}.m4_v_order_scope"])

    def test_m13_month_from_template_purchase_ym(self):
        scope = [(1, "2017-05-02 10:00:00", "2017-05", 1, None, "late", "2017-05-10", 1, 3.0),
                 (1, "2017-06-02 10:00:00", "2017-06", 1, None, "on_time", "2017-06-08", 1, 5.0),
                 (1, "2017-06-03 10:00:00", "2017-06", 1, None, "late", "2017-06-20", 1, 1.0)]
        db, c = make_db([], [], scope_rows=scope)
        out = C8.query_core8("M13", "2017-05-01", "2017-07-01", "month",
                              connect_fn=lambda: _Conn(c))
        by = {r["ym"]: r for r in out["rows"]}
        self.assertEqual(set(by), {"2017-05", "2017-06"})
        self.assertEqual(by["2017-06"]["late_rate"], 0.5)
        self.assertEqual(by["2017-05"]["base_orders"], 1)
        # 窗右开：07-01 行不入
        self.assertNotIn("2017-07", by)

    def test_m15_m16_scalar_shape(self):
        scope = [(1, "2017-06-01 10:00:00", "2017-06", 1, None, "late", "2017-06-10", 1, 2.0),
                 (1, "2017-06-02 10:00:00", "2017-06", 1, None, "on_time", "2017-06-08", 1, 5.0),
                 (0, "2017-06-03 10:00:00", "2017-06", 0, None, None, None, 0, None),
                 (0, "2017-06-04 10:00:00", "2017-06", 0, None, None, None, 1, 1.0)]
        db, c = make_db([], [], scope_rows=scope)
        m15 = C8.query_core8("M15", "2017-06-01", "2017-07-01", "scalar",
                              connect_fn=lambda: _Conn(c))
        self.assertEqual(m15["rows"][0]["orders_with_representative"], 3)  # score_rated=1（不限状态）
        self.assertAlmostEqual(m15["rows"][0]["avg_rep_score_raw"], (2.0 + 5.0 + 1.0) / 3)
        m16 = C8.query_core8("M16", "2017-06-01", "2017-07-01", "scalar",
                              connect_fn=lambda: _Conn(c))
        r = m16["rows"][0]
        self.assertEqual((r["eligible_orders"], r["rated_orders"], r["unrated_orders"]), (4, 3, 1))
        self.assertEqual(r["bad_1_2_orders"], 2)  # D04 代表评分 1..2（非 dwd max）
        self.assertAlmostEqual(r["bad_review_rate"], 0.5)
        self.assertEqual(m16["provenance"]["template"], "services/sql/cand/m4_stats_global_all.sql")


class TestGuardWiring(unittest.TestCase):
    def test_sql_guard_blocks_non_whitelist_before_execute(self):
        # 篡改对象白名单为空 → 已批 sql_guard 在 execute 前拒绝（受控 patch，不触 live）
        db, c = make_db(ORDERS, ITEMS)
        conn = _Conn(c)
        with unittest.mock.patch.object(C8, "CORE8_OBJECTS", frozenset()):
            with self.assertRaises(C8.SqlGuardError) as ei:
                C8.query_core8("M01", "2017-05-01", "2017-07-01", "scalar", connect_fn=lambda: conn)
        self.assertEqual(ei.exception.code, "NON_WHITELIST_OBJECT")

    def test_decimal_not_truncated(self):
        from decimal import Decimal
        self.assertEqual(C8._num(Decimal("13221498.11")), 13221498.11)
        self.assertEqual(C8._num(Decimal("96478")), 96478.0)
        self.assertEqual(C8._num("2017-06"), "2017-06")
        self.assertIsNone(C8._num(None))


if __name__ == "__main__":
    unittest.main()
