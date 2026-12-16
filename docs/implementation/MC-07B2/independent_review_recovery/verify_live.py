# -*- coding: utf-8 -*-
"""复审方真实正向：8 指标经公开 API query_core8 逐项真实 SELECT（默认连接）+ provenance 元数据逐键核 + 空窗/半开窗。
只存必要聚合（行摘要/SQL+SHA/守卫引用），不存评论原文或凭据。"""
import json

from vcommon import (ANCHOR, EMPTY, FULL, H1, H2, H12, JUNE, MAYJUN, PART10, PROV_KEYS, QUAL, C8, REPO,
                     Raw, call, chk, sha_file, sha_text)

SPECS = {  # name -> (metric, window, group, category)
    "M01_scalar_full": ("M01", FULL, "scalar", None), "M02_scalar_full": ("M02", FULL, "scalar", None),
    "M04_scalar_full": ("M04", FULL, "scalar", None), "M01_month_full": ("M01", FULL, "month", None),
    "M02_month_full": ("M02", FULL, "month", None), "M04_month_full": ("M04", FULL, "month", None),
    "M10_month_full": ("M10", FULL, "month", None), "M10_month_june": ("M10", JUNE, "month", None),
    "M10_month_part": ("M10", PART10, "month", None), "M11_month_full": ("M11", FULL, "month", None),
    "M11_month_june": ("M11", JUNE, "month", None), "M13_scalar_full": ("M13", FULL, "scalar", None),
    "M13_scalar_june": ("M13", JUNE, "scalar", None), "M13_month_mayjun": ("M13", MAYJUN, "month", None),
    "M13_month_full": ("M13", FULL, "month", None), "M15_scalar_full": ("M15", FULL, "scalar", None),
    "M15_scalar_june": ("M15", JUNE, "scalar", None), "M16_scalar_full": ("M16", FULL, "scalar", None),
    "M16_scalar_june": ("M16", JUNE, "scalar", None)}
for _m in ("M01", "M02", "M04"):  # 六月单查 + 合法非整月窗（右开过滤型指标不要求月对齐）
    SPECS[f"{_m}_month_june"] = (_m, JUNE, "month", None)
    SPECS[f"{_m}_scalar_midmonth"] = (_m, ("2018-06-15", "2018-07-15"), "scalar", None)
for _m in ("M01", "M02", "M04", "M13", "M15", "M16"):  # 半开窗可加性 H1+H2==H12；空窗
    SPECS[f"{_m}_scalar_h1"] = (_m, H1, "scalar", None)
    SPECS[f"{_m}_scalar_h2"] = (_m, H2, "scalar", None)
    SPECS[f"{_m}_scalar_h12"] = (_m, H12, "scalar", None)
    SPECS[f"{_m}_scalar_empty"] = (_m, EMPTY, "scalar", None)
SPECS["M10_month_empty"] = ("M10", EMPTY, "month", None)
SPECS["M11_month_empty"] = ("M11", EMPTY, "month", None)
MID = ("2018-06-15", "2018-07-15")


def meta_problems(out, win, group, category, par):
    p, m, pr = out["provenance"], out["metric"], []
    miss = [k for k in PROV_KEYS if k not in p]
    if miss:
        pr.append("missing_prov:" + ",".join(miss))
    if p.get("sql_sha256") != sha_text(p.get("sql", "")):
        pr.append("sql_sha256_not_recomputable")
    if p.get("unit") != C8.UNIT[m]:
        pr.append("unit")
    if p.get("grain") != group or out.get("group") != group:
        pr.append("grain")
    if p.get("window") != {"start": win[0], "end": win[1], "right_open": True}:
        pr.append("window")
    refs = set(p.get("guard", {}).get("referenced_views", []))
    if not refs or not refs <= {f"{par['db']}.{o}" for o in C8.CORE8_OBJECTS}:
        pr.append("guard_refs")
    quals = set(QUAL.findall(p.get("sql", "")))
    if not quals or any(d != par["db"] or t not in C8.CORE8_OBJECTS for d, t in quals) or ";" in p["sql"]:
        pr.append("sql_objects_or_multi_statement")
    ident = (p.get("parent_db"), p.get("parent_data_version"), p.get("parent_manifest"), p.get("parent_manifest_sha256"))
    if ident != (par["db"], par["data_version"], par["manifest"], par["manifest_sha256"]):
        pr.append("parent_identity")
    if p.get("binding") != C8.BINDING_REL or p.get("binding_sha256") != C8.BINDING_SHA_EXPECTED:
        pr.append("binding")
    if p.get("filters") != {"category": category}:
        pr.append("filters")
    if p.get("window_contract") != ("month_aligned_whole_months" if m in C8.MONTH_ONLY else "right_open_filter"):
        pr.append("window_contract")
    if p.get("time_attribution") != "order_purchase_timestamp" or p.get("readonly") is not True:
        pr.append("time_attribution/readonly")
    nc = p.get("null_conventions", {})
    if nc.get("m10_not_comparable_mom_null") is not (m == "M10") or nc.get("m11_zero_month_total_share_null") is not (m == "M11") \
            or nc.get("zero_or_missing_denominator") != "NULL":
        pr.append("null_conventions")
    ref = {"M10": C8.M10_POLICY_REF, "M11": C8.M11_D07_REF}.get(m) or C8.M4_TEMPLATES.get(m)
    key = {"M10": "policy_reference", "M11": "d07_reference"}.get(m, "template") if ref else None
    if ref and (p.get(key) != ref or p.get(key + "_sha256") != sha_file(REPO / ref)):
        pr.append(key + "(+sha)")
    if m == "M10":
        base = C8._prev_ym(win[0][:7]) + "-01"
        if p.get("series_window") != {"start": base, "end": win[1], "right_open": True} or p.get("base_period_ym") != base[:7] \
                or p.get("policy") != C8.M10_POLICY or p.get("min_orders_both_sides") != 30 or p.get("sql_role") != "m01_month_series_plus_base_period":
            pr.append("m10_policy_meta")
    if m == "M11" and "same-month all-category" not in str(p.get("denominator")):
        pr.append("m11_denominator_meta")
    if m in C8.M4_TEMPLATES and (p.get("window_column") != "o.purchase_ts" or p.get("month_key_column") != "o.purchase_ym"):
        pr.append("template_window_meta")
    rows = out["rows"]
    if any(not {"value", "numerator", "denominator"} <= set(r) for r in rows):
        pr.append("row_value/numerator/denominator")
    if group == "scalar" and (len(rows) != 1 or rows[0].get("result_index") != 0):
        pr.append("scalar_must_be_single_row")
    if group == "month" and any(not isinstance(r.get("ym"), str) or len(r["ym"]) != 7 for r in rows):
        pr.append("ym_key")
    try:
        json.dumps(out)
    except (TypeError, ValueError):
        pr.append("json_serializable")
    return pr


def compact(out):
    m, g, rows, p = out["metric"], out["group"], out["rows"], out["provenance"]
    if m == "M10":
        keys = ("ym", "amount", "orders", "delivered_max_day", "days_in_month", "coverage_status", "prev_coverage_status",
                "prev_ym", "prev_amount", "prev_orders", "comparability", "comparable", "mom_pct", "numerator", "denominator")
        body = [[r[k] for k in keys] for r in rows]
    elif m == "M11":
        body = {"months": sorted({r["ym"] for r in rows})}
    elif g == "month" and m in ("M01", "M02", "M04"):
        body = [[r["ym"], r["revenue"], r["orders"]] for r in rows]
    elif g == "month":
        body = [[r["ym"], r["base_orders"], r["late_orders"], r["late_rate"]] for r in rows]
    else:
        body = rows[0] if rows else None
    return {"metric": m, "group": g, "window": out["window"], "unit": p["unit"], "sql_sha256": p["sql_sha256"],
            "sql": p["sql"], "guard_refs": p["guard"]["referenced_views"], "rows_n": len(rows), "row": body}


def run():
    checks, R, calls, stored = [], {}, {}, {}
    par = C8._verified_parent()
    raw = Raw()
    R["live_identity"] = {"database()": raw.q("SELECT DATABASE()")[1][0][0],
                          "parent_db": par["db"], "dv12_in_db_name": par["data_version"][:12] in par["db"],
                          "manifest_sha256_recomputed": sha_file(REPO / par["manifest"]),
                          "manifest_sha_eq_binding": sha_file(REPO / par["manifest"]) == par["manifest_sha256"],
                          "binding_sha_recomputed": sha_file(REPO / C8.BINDING_REL)}
    chk(checks, "live_database_is_parent_db", R["live_identity"]["database()"] == par["db"] and R["live_identity"]["manifest_sha_eq_binding"])
    for name, (m, win, g, cat) in SPECS.items():
        out = call(m, win, g, cat)
        calls[name] = out
        pr = meta_problems(out, win, g, cat, par)
        chk(checks, f"meta:{name}", not pr, pr)
        stored[name] = compact(out)
    r01, r02, r04 = (calls[f"{k}_scalar_full"]["rows"][0] for k in ("M01", "M02", "M04"))
    R["scalar_full_rows"] = {k: calls[f"{k}_scalar_full"]["rows"][0] for k in ("M01", "M02", "M04", "M13", "M15", "M16")}
    chk(checks, "M01_full_decimal_not_truncated", repr(r01["value"]) == ANCHOR["m01"] and r01["value"] == 13221498.11, repr(r01["value"]))
    chk(checks, "M02_full_96478", r02["value"] == ANCHOR["m02"], r02["value"])
    chk(checks, "M04_full_aov_aggregate_then_divide", abs(r04["value"] - ANCHOR["m04"]) < 1e-6
        and (r04["numerator"], r04["denominator"]) == (r01["value"], r02["value"]), repr(r04["value"]))
    for k in ("M01", "M02", "M04"):
        fm = {x["ym"]: x for x in calls[f"{k}_month_full"]["rows"]}
        j = calls[f"{k}_month_june"]["rows"]
        chk(checks, f"{k}_june_single_row_equals_own_full_series", len(j) == 1 and j[0]["ym"] == "2018-06"
            and all(j[0][f] == fm["2018-06"][f] for f in ("revenue", "orders", "value", "numerator", "denominator")),
            {f: (j[0][f], fm["2018-06"][f]) for f in ("revenue", "orders", "value")} if j else None)
    emp = {k: calls[f"{k}_scalar_empty"]["rows"][0] for k in ("M01", "M02", "M04", "M13", "M15", "M16")}
    R["empty_window"] = {k: {f: v.get(f) for f in ("value", "numerator", "denominator", "revenue", "orders", "base_orders", "eligible_orders")} for k, v in emp.items()}
    chk(checks, "empty_window_null_conventions", emp["M01"]["value"] is None and emp["M01"]["orders"] == 0 and emp["M02"]["value"] == 0
        and emp["M04"]["value"] is None and emp["M13"]["value"] is None and emp["M15"]["value"] is None and emp["M16"]["value"] is None
        and calls["M10_month_empty"]["rows"] == [] and calls["M11_month_empty"]["rows"] == [], R["empty_window"])
    ADD = {"M01": ("numerator",), "M02": ("numerator",), "M04": ("numerator", "denominator"),  # 比率型 value 不可加，只核可加字段
           "M13": ("numerator", "denominator"), "M15": ("denominator",), "M16": ("numerator", "denominator")}
    R["half_open"] = {}
    for k, fields in ADD.items():
        a, b, ab = (calls[f"{k}_scalar_{x}"]["rows"][0] for x in ("h1", "h2", "h12"))
        trip = {f: (a[f], b[f], ab[f]) for f in fields}
        R["half_open"][k] = trip
        same = all((abs(a[f] + b[f] - ab[f]) < 1e-6) if isinstance(ab[f], float) else (a[f] + b[f] == ab[f]) for f in fields)
        chk(checks, f"{k}_half_open_additive_h1+h2==h12", same, trip)
    R["calls"] = stored
    R["n_real_calls"] = len(calls)
    return checks, R, calls, raw
