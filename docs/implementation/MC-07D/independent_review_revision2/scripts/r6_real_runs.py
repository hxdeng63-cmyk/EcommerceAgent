# -*- coding: utf-8 -*-
"""MC-07D-r2 step r6: 3 real graph runs (M10 / M19 theme_share / M19 coverage) through the FIXED chain.
Fresh real SQL this round; descriptive blocks must be conserved; report/projection/guard must pass."""
import hashlib, json, sqlite3, sys
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07d_review_v1")
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "services"))
from services.commerce_metric_expansion import engine
from agent.commerce.metric_graph import MetricChainRuntime, run_metric_graph, reopen_metric_checkpoint
from agent.commerce.metric_planner import MetricPlannerRouter
from unified_metric_fact_guard import verify_metric_report
from unified_metric_projection import project_metric_facts

OUT = CWD / "revision2" / "o"
OUT.mkdir(parents=True, exist_ok=True)
_calls = {"n": 0}
def factory():
    _calls["n"] += 1
    return engine.default_connection_factory()

class Sentinel:
    charged_attempts = 0
    def identity(self): return {"model": "sentinel_deterministic", "model_source": "mc07d_r2_review"}
    def draft_with_repair(self, messages, validate): raise AssertionError("deterministic only")

router = MetricPlannerRouter(model=Sentinel())
runtime = MetricChainRuntime()

RUNS = [("M10 2018-06", "r2_t_m10"),
        ("M19 2018年6月", "r2_t_m19"),
        ("m19_complaint_theme_share measure=coverage 2018-06-01..2018-07-01", "r2_t_m19c")]
summary = []
for q, task in RUNS:
    out = OUT / task
    out.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(out / "checkpoint.sqlite"), check_same_thread=False)
    from langgraph.checkpoint.sqlite import SqliteSaver
    saver = SqliteSaver(conn)
    events = []
    before = _calls["n"]
    try:
        res = run_metric_graph(q, task, planner=router, runtime=runtime, checkpointer=saver, thread_id=task,
                               observer=events.append, out_dir=out, fns={"metric_connection_factory": factory})
    finally:
        conn.close()
    rep = json.loads((out / "report.json").read_text(encoding="utf-8"))
    s = rep["metric_surface"]
    rec = {"task": task, "status": res.get("status"),
           "node_sequence": (res.get("decision") or {}).get("node_sequence"),
           "factory_calls": _calls["n"] - before, "metric_code": s["metric_code"],
           "grain": s["grain"], "row_count": s["row_count"],
           "report_sha256": hashlib.sha256((out / "report.json").read_bytes()).hexdigest(),
           "m19_block": s.get("m19"), "m10_block": s.get("m10"),
           "coverage": s.get("coverage"),
           "md_has_labels": ("比值非百分数" in (out / "report.md").read_text(encoding="utf-8")),
           "reopen": reopen_metric_checkpoint(out / "checkpoint.sqlite", task)["has_report"]}
    ver = verify_metric_report(out / "report.json", expect_task_id=task)
    rec["facts"] = ver["facts"]; rec["facts_ok"] = ver["ok"]
    proj = project_metric_facts(out / "report.json", expect_task_id=task)
    rec["projected"] = proj["n"]
    if task == "r2_t_m19":
        shares = [float(r["ratio"]) for r in s["rows"] if isinstance(r.get("ratio"), (int, float))]
        rec["theme_share_sum"] = sum(shares) if shares else None
    if task == "r2_t_m19c":
        rec["coverage_eq_signed"] = (s.get("coverage") or {}).get("coverage") == 0.10404191616766467
    if task == "r2_t_m10":
        r0 = s["rows"][0] if s["rows"] else {}
        rec["m10_base"] = {k: r0.get(k) for k in ("prev_ym", "comparability")}
    summary.append(rec)

with open(CWD / "revision2" / "results" / "r6_real_runs.json", "w", encoding="utf-8") as f:
    json.dump({"runs": summary, "total_real_calls": _calls["n"]}, f, ensure_ascii=False, indent=2, default=str)
print("total real factory calls:", _calls["n"])
for r in summary:
    print("%-10s st=%-18s nodes=%s rows=%-3s facts=%s/%s md=%s reopen=%s proj=%s" % (
        r["task"], r["status"], "".join(x[0] for x in (r["node_sequence"] or [])), r["row_count"],
        r["facts_ok"], r["facts"], r["md_has_labels"], r["reopen"], r["projected"]))
bad = [r["task"] for r in summary if r["status"] != "complete_verified" or r["facts_ok"] != r["facts"] or not r["reopen"]]
print("PROBLEMS:", bad or "none")
