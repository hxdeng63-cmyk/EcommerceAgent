# -*- coding: utf-8 -*-
"""复审方独立 oracle（自有 SQL，仅 SELECT；不同于作者 probe 与适配器 SQL 形态）：
ODS 层 M01/M02、基表月序列、M10 参考策略 SQL 字面执行+Python 复刻+已签 dws 表、M11 桥表基表、
M13 基表派生合格/超时、M15 评分两路（dwd 列 / review 表 ROW_NUMBER）、M16 含旧 max 口径对照、live 类目白名单。"""
import calendar
from decimal import Decimal

from vcommon import ANCHOR, FULL, H12, H1, H2, JUNE, MID, C8, REPO, call, chk

ELIG = ("o.order_status='delivered' AND o.order_delivered_customer_date IS NOT NULL "
        "AND o.order_estimated_delivery_date IS NOT NULL AND o.order_purchase_timestamp IS NOT NULL "
        "AND o.order_delivered_customer_date >= o.order_purchase_timestamp")


def m10_python(series):
    """按 m10_sales_mom_pct_comparable.sql 的 CASE 判定序在 Python 复刻（独立于适配器实现）。"""
    out = {}
    for ym in sorted(series):
        rev, n, dmax = series[ym]
        days = calendar.monthrange(int(ym[:4]), int(ym[5:7]))[1]
        cov = "sparse" if n < 30 else ("tail_coverage_unverified" if dmax is None or dmax < days else "full_in_sample")
        out[ym] = (cov, days)
    res = {}
    for ym, (cov, days) in out.items():
        y, m = int(ym[:4]), int(ym[5:7])
        pym = f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"
        prev, pcov = series.get(pym), out.get(pym, (None,))[0]
        rev, n = series[ym][0], series[ym][1]
        if pym not in series:
            why = "missing_prev_month"
        elif series[pym][0] is None or series[pym][0] == 0:
            why = "prev_zero_or_null"
        elif n < 30:
            why = "cur_sparse_below_threshold"
        elif series[pym][1] < 30:
            why = "prev_sparse_below_threshold"
        elif cov != "full_in_sample":
            why = "cur_" + cov
        elif pcov != "full_in_sample":
            why = "prev_" + pcov
        else:
            why = "comparable"
        mom = (rev - series[pym][0]) / series[pym][0] if why == "comparable" else None
        res[ym] = (rev, n, cov, pcov, why, mom)
    return res


def cmp_m10(checks, tag, rows, oracle, tol=1e-9):
    bad = []
    for r in rows:
        o = oracle.get(r["ym"])
        if o is None:
            bad.append([r["ym"], "missing_in_oracle"])
            continue
        rev, n, cov, pcov, why, mom = o
        if not (float(rev) == r["amount"] and int(n) == r["orders"] and cov == r["coverage_status"]
                and str(pcov) == str(r["prev_coverage_status"]) and why == r["comparability"]
                and ((mom is None) == (r["mom_pct"] is None)) and (mom is None or abs(float(mom) - r["mom_pct"]) < tol)):
            bad.append([r["ym"], [str(rev), n, cov, pcov, why, str(mom)], [r["amount"], r["orders"], r["coverage_status"], r["prev_coverage_status"], r["comparability"], r["mom_pct"]]])
    extra = sorted(set(oracle) - {r["ym"] for r in rows})
    chk(checks, tag, not bad and not extra, {"diffs": bad[:5], "oracle_months_not_in_adapter": extra})


def run(raw, calls, checks, R):
    db = C8._verified_parent()["db"]
    P = f"`{db}`"

    def W(win, a="o"):
        return f"{a}.order_purchase_timestamp >= '{win[0]} 00:00:00' AND {a}.order_purchase_timestamp < '{win[1]} 00:00:00'"

    # ---- ODS 层（不同于适配器的 DWD 层）----
    def ods(win=None):
        w = f" AND {W(win)}" if win else ""
        return raw.q(f"SELECT CAST(SUM(CAST(oi.price AS DECIMAL(18,2))) AS CHAR), COUNT(DISTINCT o.order_id) FROM {P}.`ods_order_items` oi "
                     f"JOIN {P}.`ods_orders` o ON o.order_id=oi.order_id WHERE o.order_status='delivered' AND oi.price > 0{w}")[1][0]
    r01, r02, r04 = (calls[f"{k}_scalar_full"]["rows"][0] for k in ("M01", "M02", "M04"))
    o_rev, o_ord = ods()
    R["ods_full"] = [str(o_rev), int(o_ord)]
    chk(checks, "M01_eq_ods_layer_oracle_and_signed_anchor", str(o_rev) == ANCHOR["m01"] and r01["value"] == float(o_rev), [str(o_rev), repr(r01["value"])])
    chk(checks, "M02_eq_ods_layer_oracle_and_signed_anchor", int(o_ord) == ANCHOR["m02"] == r02["value"], int(o_ord))
    chk(checks, "M04_eq_rev_over_orders", abs(r04["value"] - float(o_rev) / int(o_ord)) < 1e-9, repr(r04["value"]))
    jm = calls["M01_month_june"]["rows"][0]
    j_rev, j_ord = ods(JUNE)
    chk(checks, "M01_M02_june_eq_ods_layer", float(j_rev) == jm["revenue"] and int(j_ord) == jm["orders"] == calls["M02_month_june"]["rows"][0]["value"], [str(j_rev), j_ord])
    m_rev, m_ord = ods(MID)
    mm = {k: calls[f"{k}_scalar_midmonth"]["rows"][0] for k in ("M01", "M02")}
    chk(checks, "M01_M02_midmonth_window_eq_ods_layer", float(m_rev) == mm["M01"]["value"] and int(m_ord) == mm["M02"]["value"], [str(m_rev), m_ord])
    h_rev = [ods(w)[0] for w in (H1, H2, H12)]
    chk(checks, "M01_half_open_additivity_eq_ods_layer", Decimal(h_rev[0]) + Decimal(h_rev[1]) == Decimal(h_rev[2])
        and float(h_rev[2]) == calls["M01_scalar_h12"]["rows"][0]["value"], [str(x) for x in h_rev])
    bday = raw.q(f"SELECT COUNT(*) FROM {P}.`dwd_fact_order` o WHERE o.order_status='delivered' AND {W(('2018-07-01', '2018-07-02'))}")[1][0][0]
    chk(checks, "half_open_boundary_is_material_orders_exist_on_0701", int(bday) > 0, bday)

    # ---- 月序列 + M10 ----
    ser = {r[0]: (r[1], int(r[2]), int(r[3])) for r in raw.q(
        f"SELECT DATE_FORMAT(o.order_purchase_timestamp,'%Y-%m') ym, SUM(i.price), COUNT(DISTINCT o.order_id), MAX(DAY(o.order_purchase_timestamp)) "
        f"FROM {P}.`dwd_fact_order_item` i JOIN {P}.`dwd_fact_order` o ON o.order_id=i.order_id "
        f"WHERE o.order_status='delivered' AND i.price>0 GROUP BY 1 ORDER BY 1")[1]}
    rows_m01 = calls["M01_month_full"]["rows"]
    chk(checks, "M01_month_23_rows_eq_base_table_series", len(rows_m01) == len(ser) == 23
        and all(float(ser[r["ym"]][0]) == r["revenue"] and ser[r["ym"]][1] == r["orders"] for r in rows_m01), len(ser))
    pyo = m10_python(ser)
    full10 = calls["M10_month_full"]["rows"]
    cmp_m10(checks, "M10_full_eq_python_policy_reimplementation", full10, pyo)
    ref = (REPO / C8.M10_POLICY_REF).read_text(encoding="utf-8")
    body = " ".join(ln.strip() for ln in ref.splitlines() if ln.strip() and not ln.strip().startswith("--"))
    body = body.replace("`olist_order_items`", f"{P}.`dwd_fact_order_item`").replace("`olist_orders`", f"{P}.`dwd_fact_order`")
    try:
        refrows = raw.q(body)[1]
        # 参考 SQL 输出 7 列 (ym, revenue_this, revenue_prev, cur_cov, prev_cov, comparability, mom_pct)——无 orders 列，orders 另对基表序列
        literal = {r[0]: (Decimal(str(r[1])), r[3], r[4], r[5], r[6]) for r in refrows}
        # 参考 SQL 的 mom_pct 为 DECIMAL 除法（Doris scale=6，实测截断）；适配器按精确金额全精度计算 → 容差=scale6 截断上界(1e-6)
        dr = [abs(float(literal[r["ym"]][4]) - r["mom_pct"]) for r in full10 if r["ym"] in literal and literal[r["ym"]][4] is not None]
        bad = [r["ym"] for r in full10 if r["ym"] not in literal or not (
            float(literal[r["ym"]][0]) == r["amount"] and int(ser[r["ym"]][1]) == r["orders"] and literal[r["ym"]][1] == r["coverage_status"]
            and literal[r["ym"]][2] == r["prev_coverage_status"] and literal[r["ym"]][3] == r["comparability"]
            and (literal[r["ym"]][4] is None) == (r["mom_pct"] is None)
            and (literal[r["ym"]][4] is None or abs(float(literal[r["ym"]][4]) - r["mom_pct"]) < 1e-6 + 1e-9))]
        chk(checks, "M10_full_eq_reference_policy_sql_executed_literally_on_doris", not bad and len(refrows) == len(full10), {"diffs": bad, "oracle_rows": len(refrows)})
        R["m10_reference_sql_rows"], R["m10_reference_sql_sha256"] = len(refrows), C8._sha_text(body)
        R["m10_mom_precision"] = {"reference_sql_mom_decimals": max(len(str(r[6]).split(".")[1]) for r in refrows if r[6] is not None),
                                 "adapter_vs_reference_sql_max_abs_diff": max(dr) if dr else None,
                                 "note": "参考 SQL 的 mom_pct 为 Doris DECIMAL 除法 scale=6（实测截断，如 2017-03 真值 0.5335737→0.533573）；适配器用精确月金额全精度计算（更精），与已签 dws_sales_monthly_v1 decimal(38,10) 逐月 10 位相等"}
    except Exception as ex:  # noqa: BLE001
        chk(checks, "M10_full_eq_reference_policy_sql_executed_literally_on_doris", False, f"{type(ex).__name__}: {str(ex)[:120]}")
    dws = {r[0]: r[1:] for r in raw.q(f"SELECT ym, revenue, orders, coverage_status, comparable, mom_pct, policy_version FROM {P}.`dws_sales_monthly_v1` ORDER BY ym")[1]}
    bad = [r["ym"] for r in full10 if r["ym"] not in dws or not (
        float(dws[r["ym"]][0]) == r["amount"] and int(dws[r["ym"]][1]) == r["orders"] and dws[r["ym"]][2] == r["coverage_status"]
        and bool(dws[r["ym"]][3]) == r["comparable"] and (dws[r["ym"]][4] is None) == (r["mom_pct"] is None)
        and (dws[r["ym"]][4] is None or abs(float(dws[r["ym"]][4]) - r["mom_pct"]) < 1e-9))]
    chk(checks, "M10_full_eq_signed_dws_sales_monthly_v1", not bad and set(dws) == {r["ym"] for r in full10}, bad)
    R["m10_states_observed"] = sorted({r["coverage_status"] for r in full10})
    R["m10_policy_versions_in_dws"] = sorted({str(v[5]) for v in dws.values()})
    chk(checks, "M10_three_states_observed_live", set(R["m10_states_observed"]) == {"sparse", "tail_coverage_unverified", "full_in_sample"}, R["m10_states_observed"])
    inv = all((not r["comparable"]) or (r["orders"] >= 30 and r["prev_orders"] >= 30 and r["coverage_status"] == r["prev_coverage_status"] == "full_in_sample"
                                         and r["mom_pct"] == (r["amount"] - r["prev_amount"]) / r["prev_amount"]
                                         and r["numerator"] == r["amount"] - r["prev_amount"] and r["denominator"] == r["prev_amount"]) for r in full10)
    inv2 = all(r["comparable"] or (r["mom_pct"] is None and r["value"] is None and r["numerator"] is None and r["denominator"] is None) for r in full10)
    chk(checks, "M10_comparability_invariants_both_sides_ge30_full_and_null", inv and inv2)
    by = {r["ym"]: r for r in full10}
    jr = calls["M10_month_june"]["rows"]
    chk(checks, "M10_june_only_has_may_base_period", len(jr) == 1 and jr[0]["ym"] == "2018-06" and jr[0]["prev_ym"] == "2018-05"
        and jr[0]["prev_amount"] == float(ser["2018-05"][0]) and all(jr[0][k] == by["2018-06"][k] for k in ("mom_pct", "comparability", "amount", "orders"))
        and calls["M10_month_june"]["provenance"]["series_window"]["start"] == "2018-05-01")
    pr = calls["M10_month_part"]["rows"]
    chk(checks, "M10_part_window_base_period_generic", [r["ym"] for r in pr] == ["2017-03", "2017-04", "2017-05"]
        and all(r["comparable"] and r["prev_ym"] == C8._prev_ym(r["ym"]) and r["mom_pct"] == by[r["ym"]]["mom_pct"] for r in pr)
        and calls["M10_month_part"]["provenance"]["series_window"]["start"] == "2017-02-01")
    R["m10_june"] = {k: jr[0][k] for k in ("ym", "amount", "prev_ym", "prev_amount", "coverage_status", "comparability", "mom_pct")}
    return ser
