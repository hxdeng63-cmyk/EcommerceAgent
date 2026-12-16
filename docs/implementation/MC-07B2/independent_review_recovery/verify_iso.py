# -*- coding: utf-8 -*-
"""复审方事实探针：非规范 ISO 日期串（Python 3.12 date.fromisoformat 接受的 基本格式/星期日期）经公开 API 的真实行为。
只记录事实（是否拒绝/异常类型/返回值/SQL 字面量），裁决写在 review。真实 SELECT，只读。"""
from vcommon import C8, call, chk

CASES = [  # name, metric, window
    ("basic_format_M01", "M01", ("20180601", "20180701")),
    ("week_date_M01", "M01", ("2018-W23", "2018-07-01")),
    ("week_date_M13", "M13", ("2018-W23", "2018-07-01")),
    ("week_monday_is_1st_M01", "M01", ("2018-W01-1", "2018-02-01")),
    ("week_monday_is_1st_M10", "M10", ("2018-W01-1", "2018-02-01")),
    ("week_monday_is_1st_M11", "M11", ("2018-W01-1", "2018-02-01")),
    ("week_date_M10_day4", "M10", ("2018-W23-1", "2018-07-01")),
    ("week_date_M11_day4", "M11", ("2018-W23-1", "2018-07-01")),
    ("week_date_M15", "M15", ("2018-W23", "2018-07-01")),
]
KEEP = ("value", "revenue", "orders", "numerator", "denominator", "base_orders", "delivered_total", "late_orders",
        "eligible_orders", "rated_orders", "orders_with_representative", "ym")


def run(checks, R):
    out, ref = {}, {}
    for name, m, win in CASES:
        rec = {"metric": m, "window": list(win)}
        try:
            res = call(m, win)
            p = res["provenance"]
            rec.update(refused=False, rows_n=len(res["rows"]), provenance_window=p["window"],
                       window_literal_in_sql=f">= '{win[0]}'" in p["sql"] and f"< '{win[1]}'" in p["sql"],
                       sql_sha256=p["sql_sha256"])
            if res["rows"]:
                rec["row0"] = {k: res["rows"][0][k] for k in KEEP if k in res["rows"][0]}
                if m == "M10":
                    rec["row0"].update({k: res["rows"][0][k] for k in ("prev_ym", "mom_pct", "comparability")})
        except C8.Core8Refused as ex:
            rec.update(refused=True, code=ex.code)
        except Exception as ex:  # noqa: BLE001
            rec.update(refused=False, uncaught_exception=type(ex).__name__, msg=str(ex)[:100])
        out[name] = rec
    june = call("M01", ("2018-06-01", "2018-07-01"))["rows"][0]
    R["iso_noncanonical_probe"] = out
    R["iso_reference_canonical_june_M01"] = {k: june[k] for k in ("revenue", "orders", "value")}
    # 事实断言（不预设应当如何）：基本格式/星期日期是否被守卫拒绝
    R["iso_all_refused_by_guard"] = all(v.get("refused") for v in out.values())
    R["iso_uncaught_non_guard_exception"] = sorted({v["uncaught_exception"] for v in out.values() if "uncaught_exception" in v})
    R["iso_silent_null_or_mismatch"] = sorted(k for k, v in out.items() if not v.get("refused") and "uncaught_exception" not in v
                                              and (v["rows_n"] == 0 or (v.get("row0", {}).get("value") != june["value"] and v["metric"] in ("M01", "M13", "M15")
                                                                         and v["window"][0] in ("2018-W23", "20180601", "2018-W01-1") and v["window"][1] == "2018-07-01")))
    # 负向合同断言：非规范 ISO 日期串（文档合同为 YYYY-MM-DD）应在拼 SQL 前被 window_invalid 拒绝；
    # 失败即缺陷证据（静默 NULL / 非守卫异常），裁决见 review。
    chk(checks, "NEG_window_format_guard_must_refuse_noncanonical_iso_forms_before_sql", R["iso_all_refused_by_guard"],
        {"uncaught": R["iso_uncaught_non_guard_exception"], "silent": R["iso_silent_null_or_mismatch"]})
    return out
