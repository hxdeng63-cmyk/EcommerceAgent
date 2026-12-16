# -*- coding: utf-8 -*-
"""窄窗独立控制 SELECT（同口径：delivered SP + purchase_ts 半开窗 + late/on_time 拆分 D04）。

只读；用于与 facade 窄窗运行 report.json 交叉核对（B4 独立核数）。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, r"E:\python\code\MultiAgent\services")
from m4_doris_client import execute_m4  # noqa: E402

sql = (
    "SELECT SUM(CASE WHEN o.late_group='late' AND o.score_rated=1 AND o.rep_review_score_d04 BETWEEN 1 AND 2 THEN 1 ELSE 0 END) AS late_bad, "
    "SUM(CASE WHEN o.late_group='late' AND o.score_rated=1 THEN 1 ELSE 0 END) AS late_rated, "
    "SUM(CASE WHEN o.late_group='on_time' AND o.score_rated=1 AND o.rep_review_score_d04 BETWEEN 1 AND 2 THEN 1 ELSE 0 END) AS on_time_bad, "
    "SUM(CASE WHEN o.late_group='on_time' AND o.score_rated=1 THEN 1 ELSE 0 END) AS on_time_rated "
    "FROM commerce_dw.m4_v_order_scope o "
    "WHERE o.is_delivered=1 AND o.customer_state='SP' "
    "AND o.purchase_ts >= '2018-07-01 00:00:00' AND o.purchase_ts < '2018-08-01 00:00:00' LIMIT 2")
res = execute_m4(sql, row_cap=5, timeout_s=120)
row = dict(zip(res["columns"], res["rows"][0]))
l1 = json.loads(Path(r"C:\Users\Administrator\AppData\Local\Temp\m5_02_runs\official3_20261205T045037Z\L5_window_sp\report.json").read_text(encoding="utf-8"))
late = l1["stats"]["late"]["bad_review_rate_m16_d04"]
on = l1["stats"]["on_time"]["bad_review_rate_m16_d04"]
match = (int(row["late_bad"]) == late["numerator"] and int(row["late_rated"]) == late["denominator"]
          and int(row["on_time_bad"]) == on["numerator"] and int(row["on_time_rated"]) == on["denominator"])
out = {"control_sql": sql, "control_row": row, "facade_late": {"n": late["numerator"], "d": late["denominator"]},
        "facade_on_time": {"n": on["numerator"], "d": on["denominator"]}, "numbers_match": match}
print(json.dumps(out, ensure_ascii=False))
