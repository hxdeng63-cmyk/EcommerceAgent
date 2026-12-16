# -*- coding: utf-8 -*-
"""复审方诊断探针：M13 按月适配器行 vs 基表派生 oracle 逐月差异（只读 SELECT）。"""
from vcommon import FULL, C8, Raw, call

db = C8._verified_parent()["db"]
P = f"`{db}`"
ELIG = ("o.order_status='delivered' AND o.order_delivered_customer_date IS NOT NULL AND o.order_estimated_delivery_date IS NOT NULL "
        "AND o.order_purchase_timestamp IS NOT NULL AND o.order_delivered_customer_date >= o.order_purchase_timestamp")
raw = Raw()
a = {r["ym"]: r for r in call("M13", FULL, "month")["rows"]}
sql = ("SELECT DATE_FORMAT(o.order_purchase_timestamp,'%Y-%m') ym, SUM(" + ELIG + "), SUM(o.order_status='delivered'), "
       "SUM(" + ELIG + " AND DATE(o.order_delivered_customer_date) > DATE(o.order_estimated_delivery_date)), "
       "SUM(o.order_status='delivered' AND o.m13_excluded_reason='missing_delivered_date'), "
       "SUM(o.order_status='delivered' AND (" + ELIG + ")=0 AND o.m13_excluded_reason='missing_delivered_date') "
       "FROM " + P + ".`dwd_fact_order` o WHERE o.order_purchase_timestamp >= '2016-01-01 00:00:00' "
       "AND o.order_purchase_timestamp < '2019-01-01 00:00:00' GROUP BY 1 HAVING SUM(o.order_status='delivered')>0 ORDER BY 1")
o = {r[0]: r[1:] for r in raw.q(sql)[1]}
for y in sorted(a):
    av = [a[y][k] for k in ("base_orders", "delivered_total", "late_orders", "missing_delivered")]
    ov = [None if x is None else int(x) for x in o[y][:4]]
    if av != ov:
        print("DIFF", y, "adapter", av, "oracle", [str(x) for x in o[y]])
print("months", len(a), len(o))
print("reason_dist_delivered", raw.q("SELECT m13_excluded_reason, COUNT(*) FROM " + P + ".`dwd_fact_order` WHERE order_status='delivered' GROUP BY 1")[1])
raw.close()
