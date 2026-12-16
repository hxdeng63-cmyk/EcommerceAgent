# -*- coding: utf-8 -*-
"""MC-07B2 复审公共件：常量、适配器导入、复审方自有只读 oracle 执行器、断言记录。"""
import hashlib
import json
import re
import sys
from pathlib import Path

REPO = Path("E:/python/code/MultiAgent")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO))
from services.commerce_metric_expansion import core8_cand_adapter as C8  # noqa: E402

FULL, JUNE, MAYJUN = ("2016-01-01", "2019-01-01"), ("2018-06-01", "2018-07-01"), ("2018-05-01", "2018-07-01")
PART10, EMPTY = ("2017-03-01", "2017-06-01"), ("2015-01-01", "2015-02-01")
MID = ("2018-06-15", "2018-07-15")  # 合法非整月窗（仅右开过滤型指标）
H1, H2, H12 = ("2018-06-01", "2018-07-01"), ("2018-07-01", "2018-08-01"), ("2018-06-01", "2018-08-01")
# 已签锚（DV-02/revision2/dq10_ext_result.json，冻结清单内 SHA=4c9ca041…；仅作比对基准，不作返回值）
ANCHOR = {"m01": "13221498.11", "m02": 96478, "m04": 137.041586, "m13": [96470, 96478, 8, 0, 0, 6534],
          "m15": [98673, 4.086386346822333], "m16": [99441, 98673, 768, 14494], "bad_max": 14437, "rep_lower": 113}
PROV_KEYS = ("parent_db", "parent_data_version", "parent_manifest", "parent_manifest_sha256", "binding",
             "binding_sha256", "metric", "grain", "unit", "window", "window_contract", "time_attribution",
             "filters", "sql_role", "sql", "sql_sha256", "guard", "null_conventions", "readonly")
M13_KEYS = ("base_orders", "delivered_total", "missing_delivered", "missing_estimated", "time_anomaly", "late_orders")
QUAL = re.compile(r"`([a-z0-9_]+)`\.`?([a-z0-9_]+)`?")  # `db`.`t` 与模板形态 `db`.t


class ReachedConnection(Exception):
    """守卫未拒绝而走到连接工厂——负向用例失败标记。"""


class Factory0:
    def __init__(self):
        self.calls = 0

    def __call__(self):
        self.calls += 1
        raise ReachedConnection("guard must refuse BEFORE connection")


class FakeCur:
    def __init__(self):
        self.executed = []

    def execute(self, sql, params=None):
        self.executed.append(sql)

    description = ()

    def fetchall(self):
        return []


class FakeConn:
    def __init__(self):
        self.cur, self.opens = FakeCur(), 0

    def cursor(self):
        self.opens += 1
        return self.cur

    def close(self):
        pass


class Raw:
    """复审方自有只读 oracle 执行器（仅 SELECT；凭据不落盘不打印）。"""

    def __init__(self):
        self.conn = C8._real_connect(C8._verified_parent()["db"])

    def q(self, sql):
        if not sql.lstrip().upper().startswith(("SELECT", "WITH")):  # WITH…SELECT 亦为只读
            raise RuntimeError("reviewer oracle must be SELECT")
        cur = self.conn.cursor()
        cur.execute(sql)
        cols = [d[0] for d in cur.description]
        return cols, [list(r) for r in cur.fetchall()]

    def close(self):
        self.conn.close()


def sha_text(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def sha_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def chk(checks, name, ok, detail=""):
    checks.append({"name": name, "ok": bool(ok), "detail": str(detail)[:400]})
    return bool(ok)


def call(metric, win, group=None, category=None, connect_fn=None):
    g = group or ("month" if metric in C8.MONTH_ONLY else "scalar")
    return C8.query_core8(metric, win[0], win[1], g, category, connect_fn)


def load(rel):
    return json.loads((REPO / rel).read_text(encoding="utf-8"))
