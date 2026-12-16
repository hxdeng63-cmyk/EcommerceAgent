# -*- coding: utf-8 -*-
"""MC-07D step5c: real graph run M11 with category param (filter rows only; denominator unchanged)."""
import hashlib, json, sqlite3, sys
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07d_review_v1")
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "services"))
from services.commerce_metric_expansion import engine
from agent.commerce.metric_graph import MetricChainRuntime, run_metric_graph
from agent.commerce.metric_planner import MetricPlannerRouter
from unified_metric_fact_guard import verify_metric_report

_calls = {"n": 0}
def factory():
    _calls["n"] += 1
    return engine.default_connection_factory()

class Sentinel:
    charged_attempts = 0
    def identity(self): return {"model": "sentinel_deterministic", "model_source": "mc07d_review"}
    def draft_with_repair(self, messages, validate): raise AssertionError("deterministic only")

out = CWD / "o" / "t_m11cat"
out.mkdir(parents=True, exist_ok=True)
conn = sqlite3.connect(str(out / "checkpoint.sqlite"), check_same_thread=False)
from langgraph.checkpoint.sqlite import SqliteSaver
saver = SqliteSaver(conn)
events = []
res = run_metric_graph("M11 2018-06 category=UNKNOWN 按月", "t_m11cat", planner=MetricPlannerRouter(model=Sentinel()),
                       runtime=MetricChainRuntime(), checkpointer=saver, thread_id="t_m11cat",
                       observer=events.append, out_dir=out, fns={"metric_connection_factory": factory})
conn.close()
rep = json.loads((out / "report.json").read_text(encoding="utf-8"))
s = rep["metric_surface"]
plan = json.loads((out / "plan.json").read_text(encoding="utf-8")) if (out / "plan.json").is_file() else {}
rec = {
    "status": res.get("status"), "node_sequence": (res.get("decision") or {}).get("node_sequence"),
    "factory_calls": _calls["n"], "plan_params": plan.get("params"), "surface_params": s["params"],
    "plan_eq_surface_params": plan.get("params") == s["params"],
    "row_count": s["row_count"],
    "categories_first3": sorted({r.get("category") for r in s["rows"]})[:3],
    "distinct_denominators": sorted({str(r.get("denominator")) for r in s["rows"]}),
    "month_totals": sorted({str(r.get("month_total")) for r in s["rows"]}),
    "report_sha256": hashlib.sha256((out / "report.json").read_bytes()).hexdigest(),
}
ver = verify_metric_report(out / "report.json", expect_task_id="t_m11cat")
rec["facts"] = ver["facts"]; rec["facts_ok"] = ver["ok"]
with open(CWD / "results" / "05c_m11_category.json", "w", encoding="utf-8") as f:
    json.dump(rec, f, ensure_ascii=False, indent=2)
print(json.dumps(rec, ensure_ascii=False, indent=1)[:900])
