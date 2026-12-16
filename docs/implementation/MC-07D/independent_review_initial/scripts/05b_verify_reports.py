# -*- coding: utf-8 -*-
"""MC-07D step5b: uniform verify/reopen/frozen-comparison for the 9 real reports (fixes 05 script bug)."""
import hashlib, json, os, shutil, sys
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07d_review_v1")
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "services"))
from unified_metric_fact_guard import verify_metric_report
from agent.commerce.metric_graph import reopen_metric_checkpoint

FROZEN_C = json.load(open(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07c_registry20_independent_review_v1\results\05_positive_results.json", encoding="utf-8"))
frozen = {x["case"]: x for x in FROZEN_C["results"]}
frozen_cov18 = next((r.get("m19_cov_in_summary") for r in FROZEN_C["results"] if r["case"] == "V_M19_cov_jun18"), None)
frozen_tsum18 = next((r.get("m19_scalar_theme_share_sum") for r in FROZEN_C["results"] if r["case"] == "default_M19"), None)
frozen_tsum17 = next((r.get("m19_scalar_theme_share_sum") for r in FROZEN_C["results"] if r["case"] == "M19_jun2017_theme_share"), None)

out_summary = []
tasks = sorted(p.name for p in (CWD / "o").iterdir() if p.is_dir())
for task in tasks:
    d = CWD / "o" / task
    rp = d / "report.json"
    if not rp.is_file():
        out_summary.append({"task": task, "error": "no report.json"}); continue
    rep = json.loads(rp.read_text(encoding="utf-8"))
    s = rep["metric_surface"]
    rec = {"task": task, "metric_code": s["metric_code"], "grain": s["grain"], "row_count": s["row_count"],
           "report_sha256": hashlib.sha256(rp.read_bytes()).hexdigest()}
    ver = verify_metric_report(rp, expect_task_id=task)
    rec["facts"] = ver["facts"]; rec["facts_ok"] = ver["ok"]; rec["facts_failed"] = ver["failed"][:3]
    # reopen on my own checkpoint + on a COPY of it (same new app)
    ckpt = d / "checkpoint.sqlite"
    rec["reopen_own"] = reopen_metric_checkpoint(ckpt, task)["has_report"]
    copy_path = CWD / "f" / ("cp_%s.sqlite" % task)
    shutil.copy(str(ckpt), str(copy_path))
    ro = reopen_metric_checkpoint(copy_path, task)
    rec["reopen_copied"] = ro["has_report"]; rec["reopen_copied_report_id"] = ro.get("report_id")
    rec["reopen_report_id_eq_surface"] = (ro.get("report_id") == s.get("report_id"))
    # frozen comparisons (correct shapes)
    code, grain = s["metric_code"], s["grain"]
    fz = frozen.get("default_" + code)
    if s["rows"] and fz and fz.get("row0") is not None and fz.get("grain") == grain:
        rec["row0_eq_frozen_mc07c"] = (s["rows"][0] == fz["row0"])
    if code == "M19" and (s["params"] or {}).get("measure") == "coverage":
        rec["coverage_eq_frozen_mc07c"] = (s.get("coverage") == frozen_cov18)
        rec["coverage_rows_zero"] = (s["row_count"] == 0)
    if code == "M19" and (s["params"] or {}).get("measure") == "theme_share":
        shares = [float(r["ratio"]) for r in s["rows"] if isinstance(r.get("ratio"), (int, float))]
        rec["theme_share_sum"] = sum(shares) if shares else None
        rec["theme_share_sum_eq_frozen_jun18"] = (rec["theme_share_sum"] == frozen_tsum18)
        rec["frozen_ref"] = {"jun18": frozen_tsum18, "jun17_mc07c_signed": frozen_tsum17}
    if code == "M18":
        rec["m18_rows"] = [r.get("payment_type") for r in s["rows"]]
        rec["m18_all_rows_have_amount_components"] = all(("numerator_amount" in r and "denominator_amount" in r) for r in s["rows"])
    if code == "M10":
        r0 = s["rows"][0] if s["rows"] else {}
        rec["m10"] = {k: r0.get(k) for k in ("prev_ym", "comparability", "coverage_status", "prev_coverage_status")}
        rec["m10_value_null"] = (r0.get("mom_pct") is None and r0.get("value") is None)
        rec["m10_policy"] = (s.get("m10") or {}).get("policy")
    if code == "M11":
        rec["m11_distinct_denominators"] = sorted({str(r.get("denominator")) for r in s["rows"]})[:2]
    if code == "M01" and grain == "month":
        rec["m01_month_row"] = {k: s["rows"][0].get(k) for k in ("ym", "revenue", "orders")} if s["rows"] else None
    out_summary.append(rec)

with open(CWD / "results" / "05b_verify_reports.json", "w", encoding="utf-8") as f:
    json.dump(out_summary, f, ensure_ascii=False, indent=2)
for r in out_summary:
    print("%-9s %-4s g=%-6s rows=%-3s facts=%s/%s reopen_own=%s reopen_copy=%s %s" % (
        r.get("task"), r.get("metric_code"), r.get("grain"), r.get("row_count"),
        r.get("facts_ok"), r.get("facts"), r.get("reopen_own"), r.get("reopen_copied"),
        {k: v for k, v in r.items() if k.endswith(("frozen_mc07c", "frozen_jun18"))}))
bad = [r["task"] for r in out_summary if r.get("error") or r.get("facts_ok") != r.get("facts") or not r.get("reopen_copied")]
print("PROBLEMS:", bad or "none")
