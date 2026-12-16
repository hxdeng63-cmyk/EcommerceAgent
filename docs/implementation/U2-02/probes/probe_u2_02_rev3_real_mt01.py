# -*- coding: utf-8 -*-
"""U2-02 rev3 真实 MT01 两轮配对回归（原题 T1+T2 经统一API；真实glm-5.4+Doris）。

T1 比较2018年5月与6月商品金额和环比 → 新入口ctx显式[05,06]→plan compare_2018_05_06
   →report 05/06→published（scope不扩）→overview 05/06行各贴自身ym；品类块目录序绑定
T2 换成6月和7月呢 → rule5继承覆盖→[06,07]→compare_2018_06_07→report 06/07→published
每轮核guard/实际公开数字元数据（period标签+verification_ok+真实值），非仅state成功。
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import httpx

REPO = Path(__file__).resolve().parents[4]
BASE = "http://127.0.0.1:8774"


def ask(client, query, thread_id):
    t0 = time.monotonic()
    r = client.post(f"{BASE}/api/unified/ask",
                    json={"query": query, "thread_id": thread_id,
                          "capability": "auto", "mode": "conversation"},
                    timeout=200.0)
    return {"http_status": r.status_code, "latency_s": round(time.monotonic() - t0, 2),
            "query": query, "thread_id": thread_id,
            "at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "response": r.json()}


def verify_turn(t, expect_plan_key, expect_months):
    resp = t["response"]
    checks = []
    plan_p = Path(resp.get("result_ref") or "").parent / "plan.json"
    plan_key = None
    if plan_p.is_file():
        plan = json.loads(plan_p.read_text(encoding="utf-8"))
        plan_key = (plan.get("params") or {}).get("d07_question_key")
    checks.append({"check": "plan_key", "ok": plan_key == expect_plan_key,
                   "evidence": {"key": plan_key, "expected": expect_plan_key}})
    rep = json.loads(Path(resp["result_ref"]).read_text(encoding="utf-8"))
    months = sorted({row[i] for e in rep["stats"]["monthly"]["executions"]
                     if "ym" in (e.get("columns") or [])
                     for i in [e["columns"].index("ym")]
                     for row in (e.get("rows") or [])
                     if isinstance(row[i], str) and len(row[i]) == 7})
    checks.append({"check": "report_months", "ok": months == expect_months,
                   "evidence": {"months": months, "expected": expect_months}})
    g = resp.get("guard") or {}
    checks.append({"check": "guard_published_rows", "ok": g.get("status") == "published"
                   and g.get("numbers_rows", 0) >= 6,
                   "evidence": {"status": g.get("status"),
                                 "rows": g.get("numbers_rows")}})
    rows = g.get("core_numbers") or []
    checks.append({"check": "rows_all_verified", "ok": bool(rows) and
                   all(r.get("verification_ok") for r in rows), "rows": len(rows)})
    proj = resp.get("category_projection") or {}
    checks.append({"check": "scope_not_expanded", "ok": proj.get("scope_expanded") is False,
                   "evidence": {"months_seen": proj.get("months_seen"),
                                 "requested": proj.get("requested_period")}})
    # 概览行自身ym期标签 + 真实值（按月期望表）
    M01_EXPECT = {"2018-05": "977544.69", "2018-06": "856077.86",
                  "2018-07": "867953.46"}
    m01 = {r.get("period"): r.get("value") for r in rows
           if r.get("metric_id") == "m01_monthly_goods_revenue_delivered_brl"}
    checks.append({"check": "m01_per_row_ym",
                   "ok": all(m01.get(m) == M01_EXPECT[m] for m in expect_months),
                   "evidence": {"m01_pairs": sorted(m01.items()),
                                 "expected": {m: M01_EXPECT[m] for m in expect_months}}})
    # 品类第一行与其期一致（05块top=watches_gifts 119364.98@05；06/07块health_beauty）
    cat_rows = [r for r in rows if r.get("metric_id") == "m11_category_sales_contribution"
                and r.get("unit") == "BRL"]
    per_period_top = {}
    for r in cat_rows:
        per_period_top.setdefault(r.get("period"), []).append(r.get("value"))
    top_ok = True
    if expect_months == ["2018-05", "2018-06"]:
        top_ok = ("119364.98" in (per_period_top.get("2018-05") or [])[:1]
                  and "106745.72" in (per_period_top.get("2018-06") or [])[:1])
    elif expect_months == ["2018-06", "2018-07"]:
        top_ok = ("106745.72" in (per_period_top.get("2018-06") or [])[:1]
                  and "103524.22" in (per_period_top.get("2018-07") or [])[:1])
    checks.append({"check": "category_top_by_period_order", "ok": top_ok,
                   "evidence": {"tops": {k: v[:2] for k, v in per_period_top.items()}}})
    return checks


def main() -> int:
    run_dir = Path(sys.argv[1])
    run_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%S", time.gmtime())
    rec = {"case_style": "U1B-MT-01 rev3 real pair regression",
            "thread_id": f"u2mt01_r3_{stamp}"}
    with httpx.Client(trust_env=False) as client:
        rec["turns"] = [ask(client, "比较2018年5月与6月商品金额和环比", rec["thread_id"]),
                         ask(client, "换成6月和7月呢", rec["thread_id"])]
    c1 = verify_turn(rec["turns"][0], "compare_2018_05_06", ["2018-05", "2018-06"])
    c2 = verify_turn(rec["turns"][1], "compare_2018_06_07", ["2018-06", "2018-07"])
    rec["checks_t1"] = c1
    rec["checks_t2"] = c2
    rec["passed"] = all(c["ok"] for c in c1 + c2)
    rec["failed"] = [c["check"] for c in c1 + c2 if not c["ok"]]
    (run_dir / "mt01_pair_regression.json").write_text(
        json.dumps(rec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"MT01 pair: passed={rec['passed']} failed={rec['failed']}")
    return 0 if rec["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
