# -*- coding: utf-8 -*-
"""U2-02 真实统一HTTP入口 CE-03 原题 ×3 独立会话 + MT05/RT01 回归（真实glm-5.4+Doris）。

每轮保留原始问句/完整HTTP响应（含guard_response核心数字行）/plan/decision/report/
SQLite events/SHA/latency；失败原样保留不重试掩盖。
CE-03 判据：原冻结score四条逐表达式复验 + HTTP真实核心面强实测：
 - 单月执行范围：plan d07_question_key=category_month_2018_06、报告月份集={2018-06}（无7月行）
 - guard published 且 numbers_rows>=3 且 core_numbers 行含 m01=856077.86 /
   health_beauty=106745.72 / share=0.1247（HTTP面可见，非仅磁盘重建）
 - 完整贡献守恒：HTTP m11 amount行 Decimal 全量和==856077.86（全量无截断）
 - 已知评分器缺口如实记录：money_sum_categories 遍历口径使 parts_equal_total 在
   任何含 month_total/delta 列的报告上不可满足（算术推导留报告），不改评分器。
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
import time
from decimal import Decimal
from pathlib import Path

import httpx

REPO = Path(__file__).resolve().parents[4]
BASE = "http://127.0.0.1:8774"
RESULTS = []


def sha_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(65536), b""):
            h.update(ch)
    return h.hexdigest()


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


def report_months(report_path):
    rep = json.loads(Path(report_path).read_text(encoding="utf-8"))
    months = set()
    for ex in (rep.get("stats", {}).get("monthly", {}).get("executions") or []):
        cols = ex.get("columns") or []
        if "ym" in cols:
            i = cols.index("ym")
            for row in ex.get("rows") or []:
                if isinstance(row[i], str) and len(row[i]) == 7:
                    months.add(row[i])
        if "month_total" in cols:
            i = cols.index("month_total")
            for row in ex.get("rows") or []:
                v = row[i]
                if isinstance(v, str) and len(v) > 10 and v[:4] == "2018":
                    pass  # month_total 是金额不是月份
    months_dec = set()
    for ex in (rep.get("stats", {}).get("monthly", {}).get("executions") or []):
        cols = ex.get("columns") or []
        if "month_total" in cols and "amount" in cols:
            it, ia = cols.index("month_total"), cols.index("amount")
            for row in ex.get("rows") or []:
                mt = row[it]
                months_dec.add(f"{mt[:13]}")  # 不作月来源；仅记录存在
    return sorted(months), rep


def core_rows(resp):
    g = resp.get("guard") or {}
    return g.get("core_numbers") or [], g


def verify_ce03(rec):
    t = rec["turns"][0]["response"]
    rows, guard = core_rows(t)
    checks = []
    known_gaps = []
    plan_p = Path(t.get("result_ref") or "").parent / "plan.json"
    plan_key = plan_params = None
    if plan_p.is_file():
        plan = json.loads(plan_p.read_text(encoding="utf-8"))
        plan = plan.get("plan") or plan
        plan_key = (plan.get("params") or {}).get("d07_question_key")
        plan_params = plan.get("params")
    # 1 单月执行范围
    months, rep = report_months(t.get("result_ref"))
    checks.append({"check": "plan_single_month_key",
                   "ok": plan_key == "category_month_2018_06",
                   "evidence": {"d07_question_key": plan_key, "params": plan_params}})
    checks.append({"check": "report_months_june_only",
                   "ok": months == ["2018-06"],
                   "evidence": {"report_months": months}})
    # 2 guard面
    g = t.get("guard") or {}
    checks.append({"check": "guard_published_with_rows",
                   "ok": g.get("status") == "published" and g.get("numbers_rows", 0) >= 3,
                   "evidence": {"status": g.get("status"),
                                 "numbers_rows": g.get("numbers_rows")}})
    # 3 HTTP核心行含真实值（guard.core_numbers 直接可见，非仅磁盘重建）
    blob = json.dumps(rows, ensure_ascii=False)
    has = {"m01_856077_86": ("856077.86" in blob),
            "hb_amount": ("106745.72" in blob),
            "hb_share": ("0.1247" in blob),
            "health_beauty": ("health_beauty" in blob)}
    allver = all(r.get("verification_ok") for r in rows) if rows else False
    checks.append({"check": "http_core_rows_real_values",
                   "ok": all(has.values()) and allver and len(rows) >= 3,
                   "evidence": {**has, "rows": len(rows), "all_verified": allver}})
    # 4 完整贡献守恒（HTTP m11 amount行 Decimal全量和，无TopN截断）
    amt_rows = [r for r in rows if r.get("metric_id") == "m11_category_sales_contribution"
                and r.get("unit") == "BRL"]
    s = sum(Decimal(r["value"]) for r in amt_rows)
    checks.append({"check": "http_full_contribution_conserved",
                   "ok": s == Decimal("856077.86") and len(amt_rows) >= 10,
                   "evidence": {"m11_amount_rows": len(amt_rows),
                                  "sum": str(s), "all_verified": allver}})
    # 5 原冻结score可满足两条（status/total 逐表达式；两条不可满足式如实列known_gaps交root）
    proj = t.get("category_projection") or {}
    checks.append({"check": "score_status_succeeded",
                   "ok": t.get("state") == "succeeded", "evidence": {"state": t.get("state")}})
    checks.append({"check": "score_total_856077_86",
                   "ok": "856077.86" in json.dumps(rep, ensure_ascii=False),
                   "evidence": {"in": "report"}})
    known_gaps = [
        {"frozen_check": "score_top_health_beauty(rate4=12.4692)",
         "why": "报告share为小数形态0.1246916022，score rate4比较无×100分支，报告不含"
                 "12.4692叶子；同源值已在HTTP核心行 share dp4=0.1247",
         "http_share_dp4_present": "0.1247" in blob},
        {"frozen_check": "score_parts_equal_total(money_sum_categories)",
         "why": "walker对所有含amount/total键dict行求和（含逐行month_total列与delta表），"
                 "任何含month_total的报告Σ==856077.86数学不可满足；不改评分器，缺口交root",
         "conservation_ok": proj.get("conservation_ok"),
         "sum_category_amounts": (proj.get("conservation") or {}).get("sum_category_amounts")},
    ]
    return checks, known_gaps, rows


def verify_mt05(rec):
    t1 = rec["turns"][0]["response"]
    t2 = rec["turns"][1]["response"]
    return [
        {"check": "t1_clarified", "ok": t1.get("state") == "awaiting_clarification"
         and t1.get("task_id") is None,
         "evidence": {"state": t1.get("state"), "task_id": t1.get("task_id")}},
        {"check": "t2_followup_merge", "ok": ((t2.get("context") or {}).get("detail") or {})
         .get("rule") == "clarify_followup" and t2.get("state") == "succeeded",
         "evidence": {"rule": (t2.get("context") or {}).get("detail", {}).get("rule"),
                       "state": t2.get("state")}},
        {"check": "t2_guard_published", "ok": (t2.get("guard") or {}).get("status") == "published",
         "evidence": {"status": (t2.get("guard") or {}).get("status"), "rows": (t2.get("guard") or {}).get("numbers_rows")}},
    ]


def verify_rt01(rec):
    t = rec["turns"][0]["response"]
    g = t.get("guard") or {}
    return [
        {"check": "overview_three_columns_intact", "ok": g.get("status") == "published"
         and g.get("numbers_rows", 0) >= 3 and t.get("state") == "succeeded",
         "evidence": {"status": g.get("status"), "rows": g.get("numbers_rows"),
                       "state": t.get("state")}},
    ]


def main() -> int:
    run_dir = Path(sys.argv[1])
    root = Path(sys.argv[2])
    run_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%S", time.gmtime())

    with httpx.Client(trust_env=False) as client:
        for i in (1, 2, 3):
            tid = f"u2ce03_r{i}_{stamp}"
            turns = [ask(client, "2018年6月各品类销售贡献和当月总额。", tid)]
            conv = turns[0]["response"].get("conversation_id")
            rec = {"case_style": "U1B-CE-03", "run_index": i, "thread_id": tid,
                    "conversation_id": conv, "turns": turns}
            checks, known_gaps, rows = verify_ce03(rec)
            rec["checks"] = checks
            rec["known_scorer_gaps"] = known_gaps
            rec["passed"] = all(c["ok"] for c in checks)
            t = turns[0]["response"]
            ref = t.get("result_ref")
            rec["artifacts"] = {"result_ref": ref,
                                 "report_sha256": t.get("report_sha256")}
            (run_dir / f"ce03_run{i}.json").write_text(
                json.dumps(rec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            RESULTS.append({"run": f"ce03_{i}", "passed": rec["passed"],
                             "failed": [c["check"] for c in checks if not c["ok"]]})
            print(f"CE03 run{i}: {rec['passed']} "
                  f"{[c['check'] for c in checks if not c['ok']]}")

        tid = f"u2mt05_reg_{stamp}"
        turns = [ask(client, "看一下订单差评率的近况。", tid),
                 ask(client, "2018年6月。", tid)]
        rec = {"case_style": "U1B-MT-05 regression", "thread_id": tid,
                "turns": turns}
        rec["checks"] = verify_mt05(rec)
        rec["passed"] = all(c["ok"] for c in rec["checks"])
        (run_dir / "mt05_regression.json").write_text(
            json.dumps(rec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        RESULTS.append({"run": "mt05_reg", "passed": rec["passed"],
                         "failed": [c["check"] for c in rec["checks"] if not c["ok"]]})
        print(f"MT05 reg: {rec['passed']}")

        tid = f"u2rt01_reg_{stamp}"
        turns = [ask(client, "2018年6月经营概况。", tid)]
        rec = {"case_style": "U1B-RT-01 regression (overview 3-column path)",
                "thread_id": tid, "turns": turns}
        rec["checks"] = verify_rt01(rec)
        rec["passed"] = all(c["ok"] for c in rec["checks"])
        (run_dir / "rt01_regression.json").write_text(
            json.dumps(rec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        RESULTS.append({"run": "rt01_reg", "passed": rec["passed"],
                         "failed": [c["check"] for c in rec["checks"] if not c["ok"]]})
        print(f"RT01 reg: {rec['passed']}")

    summary = {"record_type": "U2-02 real HTTP runs summary",
                "measured_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "runs": RESULTS, "all_passed": all(r["passed"] for r in RESULTS)}
    (run_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if summary["all_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())