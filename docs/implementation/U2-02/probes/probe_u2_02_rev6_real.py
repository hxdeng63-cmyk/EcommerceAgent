# -*- coding: utf-8 -*-
"""U2-02 rev6 最小真实回归：CE03单月×1 + MT01两轮（真实glm-5.4+Doris，自有8774）。

逐条公开FactRef核对其period与来源行/报告a/b执行序对应（非仅state成功）：
- CE03单月：m11 BRL行全部period=2018-06、65行Decimal和==856077.86（a=b参数序双块取首块）
- MT01 T1 [05,06]：m01逐行ym（05=977544.69/06=856077.86）；品类top按期序（119364.98@05/106745.72@06）
- MT01 T2 [06,07]：m01（856077.86/867953.46）；品类top（106745.72@06/103524.22@07）
"""
from __future__ import annotations

import json
import sys
import time
from decimal import Decimal
from pathlib import Path

import httpx

REPO = Path(__file__).resolve().parents[4]
BASE = "http://127.0.0.1:8774"
M01 = {"2018-05": "977544.69", "2018-06": "856077.86", "2018-07": "867953.46"}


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


def rows_of(resp):
    g = resp.get("guard") or {}
    return g.get("core_numbers") or [], g


def verify_ce03_single(t):
    rows, g = rows_of(t)
    checks = []
    checks.append({"check": "published_rows", "ok": g.get("status") == "published"
                   and g.get("numbers_rows", 0) >= 3,
                   "evidence": {"status": g.get("status"), "rows": g.get("numbers_rows")}})
    m11 = [r for r in rows if r.get("metric_id") == "m11_category_sales_contribution"
           and r.get("unit") == "BRL"]
    checks.append({"check": "m11_all_period_june_and_verified",
                   "ok": len(m11) == 65 and all(r.get("period") == "2018-06"
                                                 and r.get("verification_ok") for r in m11),
                   "rows": len(m11),
                   "periods": sorted({r.get("period") for r in m11})})
    s = sum(Decimal(r["value"]) for r in m11)
    checks.append({"check": "m11_full_conservation", "ok": s == Decimal("856077.86"),
                   "sum": str(s)})
    proj = t.get("category_projection") or {}
    checks.append({"check": "projection_bound_months",
                   "ok": proj.get("months_bound") == ["2018-06"]
                   and proj.get("scope_expanded") is False,
                   "evidence": {k: proj.get(k) for k in ("months_bound", "months_seen",
                                                          "requested_period")}})
    return checks


def verify_mt01_turn(t, months):
    rows, g = rows_of(t)
    checks = []
    checks.append({"check": "published", "ok": g.get("status") == "published",
                   "evidence": {"status": g.get("status"), "rows": g.get("numbers_rows")}})
    checks.append({"check": "all_verified", "ok": all(r.get("verification_ok") for r in rows),
                   "rows": len(rows)})
    periods = sorted({r.get("period") for r in rows})
    checks.append({"check": "periods_match_months", "ok": periods == months,
                   "evidence": {"periods": periods, "expected": months}})
    m01 = {r.get("period"): r.get("value") for r in rows
           if r.get("metric_id") == "m01_monthly_goods_revenue_delivered_brl"}
    checks.append({"check": "m01_per_row_ym", "ok": all(m01.get(m) == M01[m] for m in months),
                   "evidence": {"pairs": m01}})
    hb = {(r.get("period"), r.get("value")) for r in rows
          if r.get("category") == "health_beauty" and r.get("unit") == "BRL"}
    expect = {("2018-05", "94534.38"), ("2018-06", "106745.72")} if months[0] == "2018-05" \
        else {("2018-06", "106745.72"), ("2018-07", "103524.22")}
    checks.append({"check": "category_rows_bound_by_report_param_order",
                   "ok": expect <= hb, "evidence": {"hb_sample": sorted(hb)[:4],
                                                     "expected": sorted(expect)}})
    proj = t.get("category_projection") or {}
    checks.append({"check": "scope_not_expanded", "ok": proj.get("scope_expanded") is False,
                   "evidence": {"months_bound": proj.get("months_bound"),
                                 "requested": proj.get("requested_period")}})
    return checks


def main() -> int:
    run_dir = Path(sys.argv[1])
    run_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%S", time.gmtime())
    rec = {"case_style": "U2-02 rev6 minimal real regression (CE03 single + MT01 pair)",
            "thread_ids": [f"u2rev6_ce03_{stamp}", f"u2rev6_mt01_{stamp}"]}
    with httpx.Client(trust_env=False) as client:
        ce = ask(client, "2018年6月各品类销售贡献和当月总额。", rec["thread_ids"][0])
        mt = [ask(client, "比较2018年5月与6月商品金额和环比", rec["thread_ids"][1]),
              ask(client, "换成6月和7月呢", rec["thread_ids"][1])]
    rec["turns"] = [ce] + mt
    rec["conversation_ids"] = [(t["response"] or {}).get("conversation_id") for t in rec["turns"]]
    rec["checks_ce03"] = verify_ce03_single(ce["response"])
    rec["checks_mt01_t1"] = verify_mt01_turn(mt[0]["response"], ["2018-05", "2018-06"])
    rec["checks_mt01_t2"] = verify_mt01_turn(mt[1]["response"], ["2018-06", "2018-07"])
    allc = rec["checks_ce03"] + rec["checks_mt01_t1"] + rec["checks_mt01_t2"]
    rec["passed"] = all(c["ok"] for c in allc)
    rec["failed"] = [c["check"] for c in allc if not c["ok"]]
    (run_dir / "rev6_minimal_real.json").write_text(
        json.dumps(rec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"rev6 minimal real: passed={rec['passed']} failed={rec['failed']}")
    return 0 if rec["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
