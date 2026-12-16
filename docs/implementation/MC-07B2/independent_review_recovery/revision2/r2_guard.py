# -*- coding: utf-8 -*-
"""MC-07B2 复审 r2：B1 修复定点核（公开 API）。负向/对照=零网络 factory；真实 SELECT 仅 6 次：
M01 六月、M11 六月、M11 2017-04、M11 pc_gamer 过滤、已签 D07 SELECT 体字面执行(六月/2017-04)。结果只落 revision2。"""
import json
import sys
from pathlib import Path

REPO = Path("E:/python/code/MultiAgent")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO))
from services.commerce_metric_expansion import core8_cand_adapter as C8  # noqa: E402


class Reached(Exception):
    pass


class Factory:
    def __init__(self):
        self.calls = 0

    def __call__(self):
        self.calls += 1
        raise Reached


def call(metric, win, group, category=None):
    f = Factory()
    try:
        C8.query_core8(metric, win[0], win[1], group, category, f)
        code = "NO-REFUSAL"
    except C8.Core8Refused as ex:
        code = ex.code
    except Reached:
        code = "REACHED-FACTORY"
    except Exception as ex:  # noqa: BLE001
        code = f"UNCAUGHT:{type(ex).__name__}"
    return code, f.calls


C, R = [], {}
chk = lambda n, ok, d="": C.append({"name": n, "ok": bool(ok), "detail": str(d)[:400]})  # noqa: E731
FORMS = ["20180601", "2018-W23", "2018-W23-1", "2018-W01-1"]
LEGAL = [("M01", "scalar"), ("M10", "month"), ("M11", "month")]  # 均为该指标合法 group：日期拒绝不被 group 错误掩盖
neg = []
for fm in FORMS:
    for m, g in LEGAL:
        for side in ("start", "end"):
            win = (fm, "2018-07-01") if side == "start" else ("2018-06-01", fm)
            code, calls = call(m, win, g)
            neg.append({"form": fm, "metric": m, "group": g, "side": side, "code": code, "factory_calls": calls,
                        "ok": code == "window_invalid" and calls == 0})
chk("NEG_4forms_x_M01_M10month_M11month_x_start_end_window_invalid_factory0", len(neg) == 24 and all(x["ok"] for x in neg),
    [x for x in neg if not x["ok"]])
R["neg"] = neg
CASES = [  # 类型/真实日历/月对齐/优先级（格式先于月对齐）保持；group 合法
    ("M01", "scalar", (Path("x"), "2018-07-01"), "window_invalid"), ("M01", "scalar", (None, "2018-07-01"), "window_invalid"),
    ("M01", "scalar", (20180601, "2018-07-01"), "window_invalid"), ("M01", "scalar", (b"2018-06-01", "2018-07-01"), "window_invalid"),
    ("M01", "scalar", (" 2018-06-01", "2018-07-01"), "window_invalid"), ("M01", "scalar", ("2018-06-01\n", "2018-07-01"), "window_invalid"),
    ("M01", "scalar", ("2018-06-01T00:00:00", "2018-07-01"), "window_invalid"), ("M01", "scalar", ("２０１８-０６-０１", "2018-07-01"), "window_invalid"),
    ("M01", "scalar", ("2018/06/01", "2018-07-01"), "window_invalid"), ("M01", "scalar", ("2018061", "2018-07-01"), "window_invalid"),
    ("M01", "scalar", ("2018-02-30", "2018-07-01"), "window_invalid"), ("M01", "scalar", ("2018-6-1", "2018-07-01"), "window_invalid"),
    ("M01", "scalar", ("2018-07-01", "2018-06-01"), "calendar_invalid"), ("M01", "scalar", ("2018-06-01", "2018-06-01"), "calendar_invalid"),
    ("M10", "month", ("2018-06-15", "2018-07-01"), "window_not_month_aligned"), ("M10", "month", ("2018-06-01", "2018-07-15"), "window_not_month_aligned"),
    ("M11", "month", ("2018-06-15", "2018-07-01"), "window_not_month_aligned"),
    ("M10", "month", ("2018-W23-1", "2018-07-15"), "window_invalid"), ("M11", "month", ("2018-W01-1", "2018-02-01"), "window_invalid"),
    ("M13", "scalar", ("2018-W23", "2018-07-01"), "window_invalid"), ("M15", "scalar", ("2018-W23", "2018-07-01"), "window_invalid"),
    ("M16", "scalar", ("2018-W23", "2018-07-01"), "window_invalid")]
ex = []
for m, g, win, exp in CASES:
    code, calls = call(m, win, g)
    ex.append({"metric": m, "group": g, "window": [str(win[0])[:20], str(win[1])[:20]], "expect": exp, "code": code, "factory_calls": calls,
               "ok": code == exp and calls == 0})
chk("types_real_calendar_start_lt_end_alignment_precedence_preserved", all(x["ok"] for x in ex), [x for x in ex if not x["ok"]])
R["extra"] = ex
info = [{"metric": m, "group": "scalar", "code": call(m, ("2018-W23", "2018-07-01"), "scalar")[0]} for m in ("M10", "M11")]  # 设计次序：group 先于 window
R["info_group_precedes_window"] = info
POS = [("M01", "scalar", ("2018-06-01", "2018-07-01")), ("M01", "month", ("2018-06-01", "2018-07-01")), ("M10", "month", ("2018-06-01", "2018-07-01")),
       ("M11", "month", ("2018-06-01", "2018-07-01")), ("M13", "scalar", ("2016-01-01", "2019-01-01")), ("M01", "scalar", ("2016-02-29", "2016-03-01")),
       ("M01", "scalar", ("2018-12-31", "2019-01-01"))]
pos = [{"metric": m, "group": g, "window": list(w), "code": c, "factory_calls": n} for m, g, w in POS for c, n in [call(m, w, g)]]
chk("canonical_dates_reach_same_factory_exactly_once", all(p["code"] == "REACHED-FACTORY" and p["factory_calls"] == 1 for p in pos), pos)
R["pos"] = pos
# ---- 真实查询（6 次 SELECT）----
m01 = C8.query_core8("M01", "2018-06-01", "2018-07-01", "month")
row = m01["rows"][0] if m01["rows"] else {}
chk("real_M01_june2018_canonical_856077.86_6099", len(m01["rows"]) == 1 and row.get("ym") == "2018-06" and row.get("value") == 856077.86
    and row.get("revenue") == 856077.86 and row.get("orders") == 6099, {k: row.get(k) for k in ("ym", "value", "revenue", "orders")})
R["real_m01_june"] = {k: row.get(k) for k in ("ym", "value", "revenue", "orders")} | {"sql_sha256": m01["provenance"]["sql_sha256"]}
par = C8._verified_parent()
P = f"`{par['db']}`"
d = (REPO / C8.M11_D07_REF).read_text(encoding="utf-8")
D07 = " ".join(l.strip() for l in d.splitlines() if l.strip() and not l.strip().startswith("--"))
D07 = D07[D07.index("SELECT ym, category"):].rstrip(";").replace("{TARGET_DB}", P)
conn = C8._real_connect(par["db"])
cur = conn.cursor()


def oracle(s, e):  # 已签 D07 视图 SELECT 体 + 窗谓词（仅替换 {TARGET_DB}）
    body = D07.replace("WHERE o.order_status = 'delivered'",
                       f"WHERE o.order_status = 'delivered' AND o.order_purchase_timestamp >= '{s}' AND o.order_purchase_timestamp < '{e}'")
    assert body.startswith("SELECT")
    cur.execute(body)
    return {r[1]: r for r in cur.fetchall()}  # (ym, category, flag, amount, month_total, share)


R["n1"] = {}
for tag, win in (("june_2018", ("2018-06-01", "2018-07-01")), ("apr_2017", ("2017-04-01", "2017-05-01"))):
    rows = C8.query_core8("M11", win[0], win[1], "month")["rows"]
    orc = oracle(*win)
    bad = [r["category"] for r in rows if r["category"] not in orc or not (
        orc[r["category"]][2] == r["translated_flag"] and float(orc[r["category"]][3]) == r["amount"]
        and float(orc[r["category"]][4]) == r["month_total"] and float(orc[r["category"]][5]) == r["share"])]
    n, ra, ro = len(rows), 1 - sum(r["share"] for r in rows), 1 - sum(float(o[5]) for o in orc.values())
    bound = n * 10 ** -10  # DECIMAL scale-10 量化：每行上界 1e-10 → n 行上界 n×1e-10
    R["n1"][tag] = {"rows": n, "oracle_rows": len(orc), "share_decimals_observed": max(len(repr(r["share"]).split(".")[1]) for r in rows),
                    "residual_adapter": ra, "residual_oracle": ro, "bound_n_x_1e-10": bound,
                    "flag0_categories": sorted(r["category"] for r in rows if r["translated_flag"] == 0),
                    "unknown_flag": next((r["translated_flag"] for r in rows if r["category"] == "UNKNOWN"), None),
                    "month_total": sorted({r["month_total"] for r in rows}), "d07_body_sha256": C8._sha_text(oracle.__name__ and D07)}
    chk(f"n1_{tag}_share_rows_exactly_eq_signed_d07_select_body", not bad and n == len(orc), bad)
    chk(f"n1_{tag}_residuals_within_n_x_1e-10_quantization_bound", abs(ra) <= bound and abs(ro) <= bound and ra == ro, [ra, ro, bound])
j, a = R["n1"]["june_2018"], R["n1"]["apr_2017"]
chk("n1_june_65_rows_no_untranslated_pt_unknown_kept", j["rows"] == 65 and not j["flag0_categories"] and j["unknown_flag"] == -1
    and j["month_total"] == [856077.86], j)
chk("n1_apr2017_pc_gamer_kept_flag0", a["rows"] == 58 and a["flag0_categories"] == ["pc_gamer"] and a["unknown_flag"] == -1, a)
pg = C8.query_core8("M11", "2017-04-01", "2017-05-01", "month", "pc_gamer")["rows"]
chk("n1_apr2017_pc_gamer_filter_keeps_denominator", len(pg) == 1 and pg[0]["translated_flag"] == 0 and pg[0]["amount"] == 259.98
    and pg[0]["month_total"] == 340669.68 and pg[0]["month_total"] in a["month_total"], pg)
conn.close()
R["real_queries_issued"] = 6
R["author_slip_file_absent_now"] = not (REPO / "Temp/mc_author/_unittest_r3_pre.txt").exists()
out = {"reviewer_session": __import__("os").environ.get("DSH_SESSION_ID"), "checks": C, "results": R,
       "summary": {"checks": len(C), "failed": [c["name"] for c in C if not c["ok"]]}}
(HERE / "r2_guard_result.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
print(json.dumps({"summary": out["summary"], "n1": {k: {x: v for x, v in R["n1"][k].items() if x != "d07_body_sha256"} for k in R["n1"]},
                  "failed": [c for c in C if not c["ok"]], "slip_absent": R["author_slip_file_absent_now"]}, ensure_ascii=True))
sys.exit(0 if not out["summary"]["failed"] else 1)
