# -*- coding: utf-8 -*-
"""MC-07D step7: cancellation blocks subsequent SQL/report writes; thread isolation; observer sequence.
Uses SYNTHETIC DB factory (labeled synthetic) — no real DB needed for these control-flow proofs."""
import json, shutil, sqlite3, sys
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07d_review_v1")
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "services"))

from agent.commerce.metric_graph import MetricChainRuntime, run_metric_graph, reopen_metric_checkpoint
from agent.commerce.metric_planner import MetricPlannerRouter
from langgraph.checkpoint.sqlite import SqliteSaver

OUT = CWD / "o_ctl"
OUT.mkdir(parents=True, exist_ok=True)

class Sentinel:
    charged_attempts = 0
    def identity(self): return {"model": "sentinel_deterministic", "model_source": "mc07d_review"}
    def draft_with_repair(self, messages, validate): raise AssertionError("deterministic only")

router = MetricPlannerRouter(model=Sentinel())
runtime = MetricChainRuntime()

executed_sql = []
class SyntheticFactory:
    """SYNTHETIC DB-API factory (clearly synthetic; returns empty rows) — counts invocations."""
    def __init__(self): self.calls = 0
    def __call__(self):
        self.calls += 1
        executed_sql.append("open")
        import types
        cur = types.SimpleNamespace()
        cur.execute = lambda *a, **k: executed_sql.append("exec")
        cur.fetchall = lambda: []
        cur.description = []
        cur.close = lambda: None
        conn = types.SimpleNamespace()
        conn.cursor = lambda: cur
        conn.close = lambda: None
        return conn

def run(task, cancel=None, thread_id=None, sqlite_name=None):
    out = OUT / task
    out.mkdir(parents=True, exist_ok=True)
    ck = OUT / (sqlite_name or (task + ".sqlite"))
    conn = sqlite3.connect(str(ck), check_same_thread=False)
    saver = SqliteSaver(conn)
    events = []
    fac = SyntheticFactory()
    try:
        res = run_metric_graph("M01 2018年6月按月", task, planner=router, runtime=runtime, checkpointer=saver,
                               thread_id=thread_id or task, observer=events.append, cancel_check=cancel,
                               out_dir=out, fns={"metric_connection_factory": fac})
    finally:
        conn.close()
    return res, events, out, fac

res = []
# 1 cancel at sql checkpoint: no SQL execution, no report
state = {"n": 0}
def cancel_sql():
    state["n"] += 1
    return state["n"] >= 2
fac_holder = {}
r1, e1, o1, f1 = run("t_cancel_sql", cancel=cancel_sql)
res.append({"case": "cancel_at_sql_blocks_sql_and_report",
            "ok": r1["status"] == "cancelled" and (r1["decision"] or {}).get("cancelled_at_node") == "sql"
            and (r1["decision"] or {}).get("node_sequence") == ["planner"] and f1.calls == 0
            and not (o1 / "report.json").exists() and not executed_sql,
            "status": r1["status"], "cancelled_at": (r1["decision"] or {}).get("cancelled_at_node"),
            "factory_calls": f1.calls})
# 2 cancel at report checkpoint: sql already ran (synthetic), but report write blocked
state2 = {"n": 0}
def cancel_report():
    state2["n"] += 1
    return state2["n"] >= 5   # planner,sql,analysis,validate checkpoints -> cancel at report
r2, e2, o2, f2 = run("t_cancel_report", cancel=cancel_report)
res.append({"case": "cancel_at_report_blocks_report_write",
            "ok": r2["status"] == "cancelled" and (r2["decision"] or {}).get("cancelled_at_node") == "report"
            and not (o2 / "report.json").exists(),
            "status": r2["status"], "cancelled_at": (r2["decision"] or {}).get("cancelled_at_node"),
            "factory_calls": f2.calls, "note": "synthetic factory"})
# 3 thread isolation in shared checkpoint
shared = OUT / "shared.sqlite"
r3a, e3a, o3a, f3a = run("t_iso_a", thread_id="th_a", sqlite_name="shared.sqlite")
r3b, e3b, o3b, f3b = run("t_iso_b", thread_id="th_b", sqlite_name="shared.sqlite")
a = reopen_metric_checkpoint(OUT / "shared.sqlite", "th_a")
b = reopen_metric_checkpoint(OUT / "shared.sqlite", "th_b")
ra = json.loads((o3a / "report.json").read_text(encoding="utf-8"))["metric_surface"]
rb = json.loads((o3b / "report.json").read_text(encoding="utf-8"))["metric_surface"]
res.append({"case": "thread_isolation_shared_checkpoint",
            "ok": a["task_id"] == "t_iso_a" and b["task_id"] == "t_iso_b" and a["report_id"] != b["report_id"]
            and ra["metric_code"] == "M01" and rb["metric_code"] == "M01" and ra["report_id"] != rb["report_id"],
            "thread_a": a["task_id"], "thread_b": b["task_id"]})
# 4 checkpoint copy reopen (same new app, own copy)
copied = CWD / "f" / "cp_ctl.sqlite"
shutil.copy(str(OUT / "shared.sqlite"), str(copied))
ca = reopen_metric_checkpoint(copied, "th_a")
res.append({"case": "copied_checkpoint_reopens_same_new_app",
            "ok": ca["has_report"] and ca["task_id"] == "t_iso_a" and ca["report_id"] == a["report_id"]})
# 5 observer events sequence on a clean synthetic run
r5, e5, o5, f5 = run("t_events")
nodes = [e.get("node") for e in e5]
names = [e.get("type") for e in e5]
seen = []
for nd in nodes:
    if nd not in seen:
        seen.append(nd)
res.append({"case": "observer_event_sequence",
            "ok": (r5["status"] == "complete_verified"
                   and seen == ["planner", "sql", "analysis", "validate", "report"]
                   and "sql_ok" in names and "validate_ok" in names and "report_ok" in names),
            "node_order_unique": seen, "n_events": len(e5)})

with open(CWD / "results" / "07_cancel_checkpoint.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
for r in res:
    print("%-46s ok=%s %s" % (r["case"], r["ok"], {k: v for k, v in r.items() if k not in ("case", "ok")} or ""))
print("ALL_OK:", all(r["ok"] for r in res))
