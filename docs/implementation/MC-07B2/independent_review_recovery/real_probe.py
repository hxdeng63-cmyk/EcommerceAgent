# -*- coding: utf-8 -*-
"""MC-07B2/revision2 真实只读探针：core8 适配器 vs 514 候选（SELECT/SHOW only；python -B）。

运行：.venv\\Scripts\\python.exe -B Temp/mc_author/MC-07B2/revision2/real_probe.py
退出码：0 全部断言通过；1 存在失败断言；3 Doris 不可达（阻断，证据仍落盘）。
基准来源（复用已签 SHA，不硬编码为返回值）：
  DV-02/revision2/dq10_ext_result.json key_metrics + dwd_rep；冻结旧证据 equivalence_probe.json（M13/M15/M16 模板原行）；
  M10 oracle=候选内 DV-02 构建 dws_sales_monthly_v1（policy-v2 已回填）；M11 oracle=已签 d07_category_monthly.sql 视图 SELECT 体。
"""
import datetime as _dt
import json
import os
import sys
from decimal import Decimal
from pathlib import Path

REPO = Path('E:/python/code/MultiAgent')
sys.path.insert(0, str(REPO))
from services.commerce_metric_expansion import core8_cand_adapter as C8  # noqa: E402

OUT = Path(__file__).with_name("real_probe.json")
FULL, JUNE = ("2016-01-01", "2019-01-01"), ("2018-06-01", "2018-07-01")
ANCHOR = {"m01": "13221498.11", "m02": 96478, "m04": 137.041586, "m13": [96470, 96478, 8, 0, 0, 6534],
          "m15": [98673, 4.086386346822333], "m16": [99441, 98673, 768, 14494], "dws_rows": 23}
res = {"generated_at": _dt.datetime.now().astimezone().isoformat(timespec="seconds"),
       "producer_session": os.environ.get("DSH_SESSION_ID"), "python_flag": "-B",
       "checks": [], "positives": {}, "negatives": []}


def check(name, ok, detail=""):
    res["checks"].append({"name": name, "ok": bool(ok), "detail": detail})


def mini(out):
    p = out["provenance"]
    return {"rows": out["rows"], "sql_sha256": p["sql_sha256"], "sql": p["sql"],
            "guard": p["guard"]["referenced_views"], "window": p["window"]}


# ---- 1) 负向：连接前 factory=0（零网络）----
class Factory0:
    calls = 0

    def __call__(self):
        self.calls += 1
        raise AssertionError("guard must refuse BEFORE connection")


def neg(name, code, **kw):
    f = Factory0()
    try:
        C8.query_core8(**kw, connect_fn=f)
        res["negatives"].append({"name": name, "ok": False, "got": "no-refusal"})
    except C8.Core8Refused as e:
        res["negatives"].append({"name": name, "ok": e.code == code and f.calls == 0, "code": e.code})


neg("metric_invalid", "metric_invalid", metric="M99", start="2018-06-01", end="2018-07-01")
neg("M15_month_rejected", "group_not_supported_for_metric", metric="M15", group="month", start="2018-06-01", end="2018-07-01")
neg("M16_month_rejected", "group_not_supported_for_metric", metric="M16", group="month", start="2018-06-01", end="2018-07-01")
neg("M10_scalar_rejected", "group_not_supported_for_metric", metric="M10", group="scalar", start="2018-06-01", end="2018-07-01")
neg("M10_window_not_aligned", "window_not_month_aligned", metric="M10", group="month", start="2018-06-15", end="2018-07-01")
neg("M11_window_not_aligned", "window_not_month_aligned", metric="M11", group="month", start="2018-06-01", end="2018-07-15")
neg("window_invalid", "window_invalid", metric="M01", start="2018-6-1", end="2018-07-01")
neg("calendar_invalid", "calendar_invalid", metric="M01", start="2018-07-01", end="2018-06-01")
neg("category_quote", "category_invalid", metric="M11", group="month", start="2018-06-01", end="2018-07-01", category="x'y")
neg("category_inject", "category_invalid", metric="M11", group="month", start="2018-06-01", end="2018-07-01", category="a; DROP")
neg("category_wrong_metric", "category_not_supported_for_metric", metric="M01", start="2018-06-01", end="2018-07-01", category="x")
check("negatives_all_refused_factory0", all(n["ok"] for n in res["negatives"]), f"{len(res['negatives'])} cases")

# ---- 2) 连接（只读 root SELECT；不可达→阻断证据落盘）----
par = C8._verified_parent()
res.update(parent_db=par["db"], parent_dv=par["data_version"], parent_manifest_sha256=par["manifest_sha256"])
try:
    C8._real_connect(par["db"]).close()
except Exception as e:  # noqa: BLE001
    res["status"] = "blocked"
    res["blocker"] = {"type": type(e).__name__, "errno": getattr(e, "errno", None), "msg": str(e)[:120],
                      "observed": "no listener 127.0.0.1:9030; no doris/java process; docker daemon not running; start forbidden"}
    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"status": "blocked", "blocker": res["blocker"], "negatives_ok": len(res["negatives"])}))
    sys.exit(3)
res["status"] = "ok"


def run(metric, win, group=None, category=None):
    return C8.query_core8(metric, win[0], win[1], group or ("month" if metric in C8.MONTH_ONLY else "scalar"), category)


def raw(sql):  # 探针自有只读 oracle 查询（非白名单对象仅作比对，不入适配器）
    conn = C8._real_connect(par["db"])
    try:
        cur = conn.cursor()
        cur.execute(sql)
        cols = [d[0] for d in cur.description]
        return cols, [list(r) for r in cur.fetchall()]
    finally:
        conn.close()


P = f"`{par['db']}`"
# ---- 3) 正向 + 基准比对 ----
m01, m02, m04 = run("M01", FULL), run("M02", FULL), run("M04", FULL)
_, r = raw(f"SELECT SUM(i.price) FROM {P}.`dwd_fact_order_item` i JOIN {P}.`dwd_fact_order` o ON o.order_id=i.order_id WHERE o.order_status='delivered' AND i.price_valid=1")
res["positives"]["M01"] = {**mini(m01), "raw_type": type(r[0][0]).__name__, "raw_decimal_str": str(r[0][0])}
check("M01_full_decimal_exact", str(r[0][0]) == ANCHOR["m01"] and abs(m01["rows"][0]["value"] - float(ANCHOR["m01"])) < 1e-6,
      f"raw={r[0][0]} adapter={m01['rows'][0]['value']}")
res["positives"]["M02"] = mini(m02)
check("M02_full_96478", m02["rows"][0]["value"] == ANCHOR["m02"], str(m02["rows"][0]["value"]))
res["positives"]["M04"] = mini(m04)
check("M04_full_aov", abs(m04["rows"][0]["value"] - ANCHOR["m04"]) < 1e-6, str(m04["rows"][0]["value"]))
m01m, m01j = run("M01", FULL, "month"), run("M01", JUNE, "month")
res["positives"]["M01_month_full"] = mini(m01m)
res["positives"]["M01_june"] = mini(m01j)
check("M01_month_rows_23", len(m01m["rows"]) == ANCHOR["dws_rows"], str(len(m01m["rows"])))
june_rev = m01j["rows"][0]["value"] if m01j["rows"] else None
check("M01_june_equals_full_series_row", any(x["ym"] == "2018-06" and x["value"] == june_rev for x in m01m["rows"]), str(june_rev))

m10f, m10j = run("M10", FULL), run("M10", JUNE)
res["positives"]["M10_full"] = mini(m10f)
res["positives"]["M10_june"] = mini(m10j)
by = {x["ym"]: x for x in m10f["rows"]}
check("M10_series_equals_M01_month", all(by[y["ym"]]["amount"] == y["value"] and by[y["ym"]]["orders"] == y["orders"] for y in m01m["rows"]))
_, orc = raw(f"SELECT ym, revenue, orders, coverage_status, comparable, mom_pct FROM {P}.dws_sales_monthly_v1 ORDER BY ym")
res["m10_oracle_dws_sales_monthly_v1"] = orc
diff = []
for ym, rev, ords, cst, comp, mom in orc:
    a = by.get(ym)
    if a is None:
        diff.append({"ym": ym, "why": "missing_in_adapter"})
        continue
    same = (abs(float(rev) - a["amount"]) < 0.005 and int(ords) == a["orders"] and cst == a["coverage_status"]
            and bool(comp) == a["comparable"] and ((mom is None and a["mom_pct"] is None) or (mom is not None and a["mom_pct"] is not None and abs(float(mom) - a["mom_pct"]) < 1e-9)))
    if not same:
        diff.append({"ym": ym, "oracle": [str(rev), ords, cst, bool(comp), str(mom)], "adapter": [a["amount"], a["orders"], a["coverage_status"], a["comparable"], a["mom_pct"]]})
res["m10_oracle_diff"] = diff
check("M10_equals_dws_sales_monthly_v1_oracle", not diff and len(orc) == len(m10f["rows"]), f"{len(diff)} diffs / oracle {len(orc)} rows")
check("M10_non_comparable_mom_null", all((x["mom_pct"] is None) == (not x["comparable"]) for x in m10f["rows"]))
check("M10_tail_month_flagged", any(x["coverage_status"] == "tail_coverage_unverified" for x in m10f["rows"]), str([(x["ym"], x["coverage_status"]) for x in m10f["rows"][-2:]]))
jr = m10j["rows"][0] if m10j["rows"] else {}
check("M10_june_only_has_may_base", len(m10j["rows"]) == 1 and jr.get("prev_ym") == "2018-05" and jr.get("prev_amount") == by.get("2018-05", {}).get("amount") and jr.get("comparability") == by.get("2018-06", {}).get("comparability") and jr.get("mom_pct") == by.get("2018-06", {}).get("mom_pct"), json.dumps({k: jr.get(k) for k in ("ym", "prev_ym", "prev_amount", "coverage_status", "comparability", "mom_pct")}))

m11f, m11j = run("M11", FULL), run("M11", JUNE)
res["positives"]["M11_full"] = {**mini(m11f), "rows_n": len(m11f["rows"])}
res["positives"]["M11_june"] = mini(m11j)
check("M11_full_sum_equals_M01", abs(sum(x["amount"] for x in m11f["rows"]) - float(ANCHOR["m01"])) < 0.005, str(sum(x["amount"] for x in m11f["rows"])))
jr = m11j["rows"]
check("M11_june_month_total_equals_M01_june", {x["month_total"] for x in jr} == {june_rev}, f"{ {x['month_total'] for x in jr} } vs {june_rev}")
check("M11_june_unknown_and_untranslated_kept", any(x["category"] == "UNKNOWN" and x["translated_flag"] == -1 for x in jr) and any(x["translated_flag"] == 0 for x in jr))
check("M11_june_share_sums_to_1", abs(sum(x["share"] for x in jr) - 1.0) < 1e-9, str(sum(x["share"] for x in jr)))
top = max(jr, key=lambda x: x["amount"])["category"]
m11c = run("M11", JUNE, category=top)
res["positives"]["M11_june_category_filter"] = {**mini(m11c), "category": top}
check("M11_category_filter_keeps_denominator", {x["month_total"] for x in m11c["rows"]} == {x["month_total"] for x in jr} and {x["category"] for x in m11c["rows"]} == {top} and m11c["rows"][0]["share"] == next(x["share"] for x in jr if x["category"] == top))
d07 = (REPO / "services/sql/d07_category_monthly.sql").read_text(encoding="utf-8")
body = " ".join(l.strip() for l in d07.splitlines() if l.strip() and not l.strip().startswith("--") and not l.strip().startswith("CREATE VIEW"))
body = "SELECT" + body.split(") AS SELECT", 1)[1].replace("{TARGET_DB}", par["db"]).rstrip(";")
_, o11 = raw(f"SELECT * FROM ({body}) t WHERE ym = '2018-06' ORDER BY category")
a11 = sorted((x["category"], float(x["amount"]), float(x["share"])) for x in jr)
check("M11_june_equals_d07_view_sql_oracle", sorted((str(c), float(a), float(s)) for c, a, s in [(r[1], r[3], r[5]) for r in o11]) == a11, f"{len(o11)} oracle rows vs {len(jr)} adapter rows")

m13, m13j, m13m = run("M13", FULL), run("M13", JUNE), run("M13", JUNE, "month")
res["positives"]["M13_full"], res["positives"]["M13_june"], res["positives"]["M13_june_month"] = mini(m13), mini(m13j), mini(m13m)
r13 = m13["rows"][0]
check("M13_full_anchor_96470_8_6534", [r13["base_orders"], r13["delivered_total"], r13["missing_delivered"], r13["missing_estimated"], r13["time_anomaly"], r13["late_orders"]] == ANCHOR["m13"] and r13["exclusion_identity_ok"])
_, t13 = raw(" ".join(l for l in (REPO / "services/sql/cand/m4_m13_global.sql").read_text(encoding="utf-8").splitlines() if not l.strip().startswith("--")).replace("{CAND_DB}", par["db"]).rstrip(";"))
check("M13_equals_raw_cand_template_full", [C8._num(v) for v in t13[0]] == [r13[k] for k in ("base_orders", "delivered_total", "missing_delivered", "missing_estimated", "time_anomaly", "late_orders")])

m15, m16, m15j, m16j = run("M15", FULL), run("M16", FULL), run("M15", JUNE), run("M16", JUNE)
res["positives"]["M15_full"], res["positives"]["M16_full"] = mini(m15), mini(m16)
res["positives"]["M15_june"], res["positives"]["M16_june"] = mini(m15j), mini(m16j)
r15, r16 = m15["rows"][0], m16["rows"][0]
check("M15_full_anchor", [r15["orders_with_representative"], r15["avg_rep_score_raw"]] == ANCHOR["m15"])
check("M16_full_anchor_d04_rep_not_max", [r16["eligible_orders"], r16["rated_orders"], r16["unrated_orders"], r16["bad_1_2_orders"]] == ANCHOR["m16"])
check("M15_M16_june_rated_cohort_identical", m15j["rows"][0]["orders_with_representative"] == m16j["rows"][0]["rated_orders"] and m15j["rows"][0]["avg_rep_score_raw"] == m16j["rows"][0]["avg_rep_score_raw"])

res["summary"] = {"checks": len(res["checks"]), "failed": [c["name"] for c in res["checks"] if not c["ok"]],
                  "negatives": len(res["negatives"]), "negatives_failed": [n["name"] for n in res["negatives"] if not n["ok"]]}
OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
print(json.dumps(res["summary"], ensure_ascii=False))
sys.exit(0 if not res["summary"]["failed"] and not res["summary"]["negatives_failed"] else 1)
