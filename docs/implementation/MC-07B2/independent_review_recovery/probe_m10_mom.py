# -*- coding: utf-8 -*-
"""复审方诊断探针：M10 mom_pct 三方数值精度对照（参考策略 SQL 字面执行 / 适配器 / 已签 dws），只读 SELECT。"""
from vcommon import FULL, C8, REPO, Raw, call

db = C8._verified_parent()["db"]
P = f"`{db}`"
ref = (REPO / C8.M10_POLICY_REF).read_text(encoding="utf-8")
body = " ".join(ln.strip() for ln in ref.splitlines() if ln.strip() and not ln.strip().startswith("--"))
body = body.replace("`olist_order_items`", f"{P}.`dwd_fact_order_item`").replace("`olist_orders`", f"{P}.`dwd_fact_order`")
raw = Raw()
cols, refrows = raw.q(body)
print("ref_cols", cols)
dws = {r[0]: r[1:] for r in raw.q(f"SELECT ym, revenue, orders, coverage_status, comparable, mom_pct FROM {P}.`dws_sales_monthly_v1` ORDER BY ym")[1]}
ad = {r["ym"]: r for r in call("M10", FULL)["rows"]}
mx_ref = mx_dws = 0.0
for r in refrows:
    ym = r[0]
    a, d = ad[ym]["mom_pct"], dws[ym][4]
    dr = abs(float(r[6]) - a) if r[6] is not None else None
    dd = abs(float(d) - a) if d is not None else None
    if dr is not None:
        mx_ref = max(mx_ref, dr)
    if dd is not None:
        mx_dws = max(mx_dws, dd)
    if r[6] is not None and ym in ("2017-02", "2017-03", "2018-06", "2018-08"):
        print(ym, "ref", str(r[6]), "adapter", repr(a), "dws", str(d), "diff_ref", dr, "diff_dws", dd)
print("ref_decimals_max", max(len(str(r[6]).split(".")[1]) for r in refrows if r[6] is not None),
      "dws_decimals_max", max(len(str(v[4]).split(".")[1]) for v in dws.values() if v[4] is not None))
print("max_abs_diff_adapter_vs_reference_sql", mx_ref, "max_abs_diff_adapter_vs_dws", mx_dws)
print("exact_decimals_adapter_eq_dws", all((ad[y]["mom_pct"] is None and dws[y][4] is None) or (ad[y]["mom_pct"] is not None and dws[y][4] is not None and round(ad[y]["mom_pct"], 10) == float(dws[y][4])) for y in ad))
raw.close()
