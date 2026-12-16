# -*- coding: utf-8 -*-
"""复审方独立 oracle（二）：M11 桥表基表/类目过滤/多品类、M13 基表派生、M15 两路评分、M16 含旧 max 对照、
live 类目白名单（公开 API 零网络哨兵）、非规范 ISO 日期串真实探针。仅 SELECT。"""
from decimal import Decimal

from vcommon import ANCHOR, FULL, JUNE, MAYJUN, MID, C8, REPO, call, chk

ELIG = ("o.order_status='delivered' AND o.order_delivered_customer_date IS NOT NULL "
        "AND o.order_estimated_delivery_date IS NOT NULL AND o.order_purchase_timestamp IS NOT NULL "
        "AND o.order_delivered_customer_date >= o.order_purchase_timestamp")


class Sentinel(Exception):
    pass


def run(raw, calls, checks, R, ser):
    db = C8._verified_parent()["db"]
    P = f"`{db}`"

    def W(win, a="o"):
        return f"{a}.order_purchase_timestamp >= '{win[0]} 00:00:00' AND {a}.order_purchase_timestamp < '{win[1]} 00:00:00'"

    def m11(win):
        rows = raw.q(f"SELECT DATE_FORMAT(o.order_purchase_timestamp,'%Y-%m') ym, b.category, MAX(b.translated_flag), SUM(b.item_amount) "
                     f"FROM {P}.`bridge_order_category` b JOIN {P}.`dwd_fact_order` o ON o.order_id=b.order_id "
                     f"WHERE o.order_status='delivered' AND {W(win)} GROUP BY 1,2 ORDER BY 1,2")[1]
        tot = {}
        for ym, _c, _f, amt in rows:
            tot[ym] = tot.get(ym, Decimal(0)) + amt
        return {(ym, c): (int(f), amt, amt / tot[ym]) for ym, c, f, amt in rows}, tot

    oj, tot_j = m11(JUNE)
    jr = calls["M11_month_june"]["rows"]
    # Doris DECIMAL 除法 scale=10（与已签 d07 视图同表达式同操作数类型）→ 容差取 5e-10，并记录最大偏差
    sd = [abs(float(oj[(JUNE[0][:7], r["category"])][2]) - r["share"]) for r in jr if (JUNE[0][:7], r["category"]) in oj]
    R["m11_share_scale"] = {"max_abs_diff_vs_decimal_oracle": max(sd), "share_decimals_observed": max(len(repr(r["share"]).split(".")[1]) for r in jr)}
    bad = [r["category"] for r in jr if (JUNE[0][:7], r["category"]) not in oj or not (
        oj[(JUNE[0][:7], r["category"])][0] == r["translated_flag"] and float(oj[(JUNE[0][:7], r["category"])][1]) == r["amount"]
        and abs(float(oj[(JUNE[0][:7], r["category"])][2]) - r["share"]) < 5e-10 and float(tot_j[JUNE[0][:7]]) == r["month_total"])]
    chk(checks, "M11_june_eq_base_table_bridge_oracle", not bad and len(jr) == len(oj), {"diffs": bad[:5], "n": len(jr)})
    chk(checks, "M11_june_month_total_eq_M01_june_and_shares_sum_1_within_engine_rounding", float(tot_j[JUNE[0][:7]]) == calls["M01_month_june"]["rows"][0]["revenue"]
        and abs(sum(r["share"] for r in jr) - 1.0) < 1e-8, {"sum_share": sum(r["share"] for r in jr), "residual": 1.0 - sum(r["share"] for r in jr)})
    d07 = (REPO / C8.M11_D07_REF).read_text(encoding="utf-8")
    dbody = " ".join(ln.strip() for ln in d07.splitlines() if ln.strip() and not ln.strip().startswith("--"))
    dbody = dbody[dbody.index("SELECT ym, category"):].rstrip(";").replace("{TARGET_DB}", P)
    dbody = dbody.replace("WHERE o.order_status = 'delivered'", f"WHERE o.order_status = 'delivered' AND {W(JUNE)}")
    try:
        d07rows = {(r[0], r[1]): r for r in raw.q(dbody)[1]}
        dbad = [r["category"] for r in jr if ("2018-06", r["category"]) not in d07rows or not (
            d07rows[("2018-06", r["category"])][2] == r["translated_flag"] and float(d07rows[("2018-06", r["category"])][3]) == r["amount"]
            and float(d07rows[("2018-06", r["category"])][4]) == r["month_total"] and float(d07rows[("2018-06", r["category"])][5]) == r["share"])]
        chk(checks, "M11_june_eq_signed_d07_view_sql_executed_literally_on_doris_exact", not dbad and len(d07rows) == len(jr),
           {"diffs": dbad[:5], "oracle_rows": len(d07rows), "d07_body_sha256": C8._sha_text(dbody)})
    except Exception as ex:  # noqa: BLE001
        chk(checks, "M11_june_eq_signed_d07_view_sql_executed_literally_on_doris_exact", False, f"{type(ex).__name__}: {str(ex)[:160]}")
    flags = {r["category"]: r["translated_flag"] for r in jr}
    frows = calls["M11_month_full"]["rows"]
    fflags = {}
    for r in frows:
        fflags.setdefault(r["category"], set()).add(r["translated_flag"])
    pt_cats = sorted(c for c, fs in fflags.items() if fs == {0})
    R["m11_flag0"] = {"june_window": sorted(c for c, f in flags.items() if f == 0), "full_window": pt_cats,
                      "full_window_months": sorted({r["ym"] for r in frows if r["translated_flag"] == 0})}
    chk(checks, "M11_unknown_and_untranslated_pt_kept", flags.get("UNKNOWN") == -1 and fflags.get("UNKNOWN") == {-1}
        and len(pt_cats) > 0 and all(len(fs) == 1 for fs in fflags.values()), R["m11_flag0"])
    top = max(jr, key=lambda r: r["amount"])["category"]
    month_rev = {r["ym"]: r["revenue"] for r in calls["M01_month_full"]["rows"]}

    def filt(win, cat, unfiltered):  # 类目过滤只筛行：行类目唯一、分母=同月全类 M01、share 与未过滤行逐月相同
        o = call("M11", win, category=cat)
        rs = o["rows"]
        ok = bool(rs) and {r["category"] for r in rs} == {cat} and all(r["month_total"] == month_rev[r["ym"]] for r in rs) \
            and all(next(x["share"] for x in unfiltered if x["ym"] == r["ym"] and x["category"] == cat) == r["share"] for r in rs) \
            and o["provenance"]["filters"] == {"category": cat}
        return o, ok
    flt = {"top_june": filt(JUNE, top, jr), "unknown_june": filt(JUNE, "UNKNOWN", jr)}
    if pt_cats:
        flt["pt_full"] = filt(FULL, pt_cats[0], frows)
    chk(checks, "M11_category_filter_rows_only_denominator_not_shrunk", all(ok for _o, ok in flt.values()),
        {k: (len(o["rows"]), ok) for k, (o, ok) in flt.items()})
    chk(checks, "M11_nonexistent_category_empty_rows", call("M11", JUNE, category="no_such_cat_zz")["rows"] == [])
    of, tot_f = m11(FULL)
    chk(checks, "M11_full_total_eq_M01_decimal_exact_and_month_totals_eq_series",
        sum(a for _f, a, _s in of.values()) == Decimal(ANCHOR["m01"]) and {ym: float(v) for ym, v in tot_f.items()} == {ym: float(v[0]) for ym, v in ser.items()},
        str(sum(a for _f, a, _s in of.values())))
    chk(checks, "M11_full_rows_eq_base_table_oracle", len(frows) == len(of)
        and all(float(of[(r["ym"], r["category"])][1]) == r["amount"] and abs(float(of[(r["ym"], r["category"])][2]) - r["share"]) < 5e-10
                and of[(r["ym"], r["category"])][0] == r["translated_flag"] for r in frows), [len(frows), len(of)])
    try:
        call("M11", MID)
        mm_refused = "no-refusal"
    except C8.Core8Refused as ex:
        mm_refused = ex.code
    chk(checks, "M11_midmonth_window_refused_by_public_api", mm_refused == "window_not_month_aligned", mm_refused)
    R["m11_june"] = {"rows_n": len(jr), "month_total": float(tot_j["2018-06"]), "top": top, "top_row": flt["top_june"][0]["rows"][0],
                     "unknown_row": flt["unknown_june"][0]["rows"][0],
                     "pt_row": (flt["pt_full"][0]["rows"][0] if "pt_full" in flt else None), "sum_share": sum(r["share"] for r in jr),
                     "full_rows_n": len(frows)}

    multi = raw.q(f"SELECT COUNT(*), SUM(t.ba), SUM(p.bp) FROM (SELECT b.order_id, SUM(b.item_amount) ba FROM {P}.`bridge_order_category` b "
                  f"JOIN {P}.`dwd_fact_order` o ON o.order_id=b.order_id WHERE o.order_status='delivered' AND {W(JUNE)} GROUP BY b.order_id "
                  f"HAVING COUNT(DISTINCT b.category) > 1) t JOIN (SELECT i.order_id, SUM(i.price) bp FROM {P}.`dwd_fact_order_item` i "
                  f"JOIN {P}.`dwd_fact_order` o ON o.order_id=i.order_id WHERE o.order_status='delivered' AND i.price_valid=1 AND {W(JUNE)} "
                  f"GROUP BY i.order_id) p ON p.order_id=t.order_id")[1][0]
    chk(checks, "M11_multi_category_orders_no_full_amount_duplication", multi[1] == multi[2] and int(multi[0]) > 0, [str(x) for x in multi])

    cats = [r[0] for r in raw.q(f"SELECT DISTINCT category FROM {P}.`bridge_order_category` ORDER BY 1")[1]]

    def reach():
        raise Sentinel
    viol = []
    for c in cats:
        try:
            call("M11", JUNE, category=c, connect_fn=reach)
            viol.append([c, "no-sentinel"])
        except Sentinel:
            pass
        except C8.Core8Refused as ex:
            viol.append([c, ex.code])
        except Exception as ex:  # noqa: BLE001
            viol.append([c, type(ex).__name__])
    R["live_categories"] = {"n": len(cats), "regex_violations": [c for c in cats if not C8.CATEGORY_RE.fullmatch(c)], "public_api_rejected": viol}
    chk(checks, "live_category_whitelist_all_pass_public_api", not viol, viol)

    def m13(win, month=False):
        sel = "SELECT " + ("DATE_FORMAT(o.order_purchase_timestamp,'%Y-%m') ym, " if month else "") + (
            f"SUM({ELIG}), SUM(o.order_status='delivered'), SUM({ELIG} AND DATE(o.order_delivered_customer_date) > DATE(o.order_estimated_delivery_date)), "
            # 排除数带"非合格"前置（对应模板 m13_eligible=0）：避免合格单 reason IS NULL 时三值逻辑得 NULL
            f"SUM(o.order_status='delivered' AND ({ELIG})=0 AND o.m13_excluded_reason='missing_delivered_date'), "
            f"SUM(o.order_status='delivered' AND ({ELIG})=0 AND o.m13_excluded_reason='missing_estimated_date'), "
            f"SUM(o.order_status='delivered' AND ({ELIG})=0 AND o.m13_excluded_reason='time_anomaly') "
            f"FROM {P}.`dwd_fact_order` o WHERE {W(win)}" + (" GROUP BY 1 HAVING SUM(o.order_status='delivered') > 0 ORDER BY 1" if month else ""))
        # 模板三值逻辑：组内全为 TRUE AND NULL 时 SUM→NULL（如仅 1 张合格订单的月份）——保留 NULL 与适配器同值比较
        return [(r[0],) + tuple(None if x is None else int(x) for x in r[1:]) if month else tuple(int(x) for x in r) for r in raw.q(sel)[1]]
    k13 = ("base_orders", "delivered_total", "late_orders", "missing_delivered", "missing_estimated", "time_anomaly")
    o13f, o13j = m13(FULL)[0], m13(JUNE)[0]
    a13f, a13j = calls["M13_scalar_full"]["rows"][0], calls["M13_scalar_june"]["rows"][0]
    chk(checks, "M13_full_eq_base_table_oracle_and_signed_anchor", o13f == (96470, 96478, 6534, 8, 0, 0)
        and [a13f[k] for k in k13] == list(o13f) and a13f["late_rate"] == 6534 / 96470 and a13f["exclusion_identity_ok"] is True
        and o13f[0] + sum(o13f[3:]) == o13f[1], [list(o13f), [a13f[k] for k in k13]])
    chk(checks, "M13_june_eq_base_table_oracle", [a13j[k] for k in k13] == list(o13j) and a13j["late_rate"] == o13j[2] / o13j[0], [list(o13j), [a13j[k] for k in k13]])
    o13m = {r[0]: r[1:] for r in m13(MAYJUN, True)}
    a13m = {r["ym"]: r for r in calls["M13_month_mayjun"]["rows"]}
    chk(checks, "M13_month_eq_base_table_oracle", set(o13m) == set(a13m) == {"2018-05", "2018-06"}
        and all([a13m[y][k] for k in k13] == list(v) for y, v in o13m.items()), {y: list(v) for y, v in o13m.items()})
    o13M = {r[0]: r[1:] for r in m13(FULL, True)}
    a13M = {r["ym"]: r for r in calls["M13_month_full"]["rows"]}
    chk(checks, "M13_month_full_eq_base_table_oracle", set(o13M) == set(a13M) and all([a13M[y][k] for k in k13] == list(v) for y, v in o13M.items()), [len(o13M), len(a13M)])
    R["m13_month_null_exclusion_count_months"] = sorted(y for y, r in a13M.items() if any(r[k] is None for k in k13[3:]))
    chk(checks, "FACT_m13_exclusion_identity_ok_all_month_rows", all(r["exclusion_identity_ok"] is True for r in a13M.values()), len(a13M))

    def m15(win):
        a = raw.q(f"SELECT COUNT(*), AVG(o.rep_review_score) FROM {P}.`dwd_fact_order` o WHERE o.rep_review_score IS NOT NULL AND {W(win)}")[1][0]
        b = raw.q(f"SELECT COUNT(*), AVG(t.review_score) FROM (SELECT r.order_id, r.review_score, ROW_NUMBER() OVER (PARTITION BY r.order_id "
                  f"ORDER BY CASE WHEN r.review_answer_timestamp IS NULL THEN 1 ELSE 0 END ASC, r.review_answer_timestamp DESC, r.review_key DESC) rn "
                  f"FROM {P}.`dwd_fact_review` r WHERE r.score_valid = 1) t JOIN {P}.`dwd_fact_order` o ON o.order_id=t.order_id WHERE t.rn=1 AND {W(win)}")[1][0]
        return (int(a[0]), float(a[1])), (int(b[0]), float(b[1]))
    for tag, win in (("full", FULL), ("june", JUNE)):
        row = calls[f"M15_scalar_{tag}"]["rows"][0]
        (an, av), (bn, bv) = m15(win)
        chk(checks, f"M15_{tag}_eq_two_independent_score_oracles", row["orders_with_representative"] == an == bn
            and abs(row["value"] - av) < 1e-12 and abs(row["value"] - bv) < 1e-12, [an, bn, repr(av), repr(bv), repr(row["value"])])
    chk(checks, "M15_full_anchor_exact", [calls["M15_scalar_full"]["rows"][0]["orders_with_representative"], calls["M15_scalar_full"]["rows"][0]["value"]] == ANCHOR["m15"])

    def m16(win):
        r = raw.q(f"SELECT COUNT(*), SUM(o.rep_review_score IS NOT NULL), SUM(o.rep_review_score IS NULL), SUM(o.rep_review_score BETWEEN 1 AND 2), "
                  f"SUM(o.rep_review_score_max BETWEEN 1 AND 2), SUM(o.rep_review_score < o.rep_review_score_max) FROM {P}.`dwd_fact_order` o WHERE {W(win)}")[1][0]
        return [int(x) for x in r]
    for tag, win in (("full", FULL), ("june", JUNE)):
        row = calls[f"M16_scalar_{tag}"]["rows"][0]
        o = m16(win)
        chk(checks, f"M16_{tag}_eq_base_table_oracle", [row["eligible_orders"], row["rated_orders"], row["unrated_orders"], row["bad_1_2_orders"]] == o[:4]
            and row["value"] == o[3] / o[0] and row["numerator"] == o[3] and row["denominator"] == o[0], o)
    o = m16(FULL)
    chk(checks, "M16_full_anchor_exact_and_not_old_max_caliber", o == [99441, 98673, 768, 14494, ANCHOR["bad_max"], ANCHOR["rep_lower"]], o)
    chk(checks, "M15_M16_june_rated_cohort_identical", calls["M15_scalar_june"]["rows"][0]["orders_with_representative"] == calls["M16_scalar_june"]["rows"][0]["rated_orders"]
        and calls["M15_scalar_june"]["rows"][0]["value"] == calls["M16_scalar_june"]["rows"][0]["avg_rep_score_raw"])
    return cats
