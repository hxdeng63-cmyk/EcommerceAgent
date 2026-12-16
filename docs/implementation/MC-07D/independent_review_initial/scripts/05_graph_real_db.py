# -*- coding: utf-8 -*-
"""MC-07D step5: REAL DB readonly20 graph chain runs (new graph -> query20 -> real Doris -> report/artifacts)."""
import json, os, sqlite3, sys, time
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07d_review_v1")
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "services"))

from services.commerce_metric_expansion import engine, query20
from agent.commerce.metric_graph import MetricChainRuntime, run_metric_graph, reopen_metric_checkpoint
from agent.commerce.metric_planner import MetricPlannerRouter
from unified_metric_fact_guard import verify_metric_report
from commerce_facade import CommerceCancelled

OUT = CWD / "o"
OUT.mkdir(parents=True, exist_ok=True)

_calls = {"n": 0}
def real_factory():
    _calls["n"] += 1
    return engine.default_connection_factory()

class Sentinel:
    charged_attempts = 0
    def identity(self): return {"model": "sentinel_deterministic", "model_source": "mc07d_review"}
    def draft_with_repair(self, messages, validate):
        raise AssertionError("deterministic planning must not call the model")

router = MetricPlannerRouter(model=Sentinel())
runtime = MetricChainRuntime()

def run_graph(q, task_id, thread_id=None):
    out = OUT / task_id
    out.mkdir(parents=True, exist_ok=True)
    ckpt = out / "checkpoint.sqlite"
    conn = sqlite3.connect(str(ckpt), check_same_thread=False)
    from langgraph.checkpoint.sqlite import SqliteSaver
    saver = SqliteSaver(conn)
    events = []
    before = _calls["n"]
    try:
        res = run_metric_graph(q, task_id, planner=router, runtime=runtime, checkpointer=saver,
                               thread_id=thread_id or task_id, observer=events.append, out_dir=out,
                               fns={"metric_connection_factory": real_factory})
    finally:
        conn.close()
    return res, events, out, ckpt, _calls["n"] - before

# probe earliest data month via signed query20 (one real month-series query)
probe = query20.query_metric("M03", "2016-09-01", "2017-04-01", "month", {}, engine.default_connection_factory)
months = [(r.get("month_start"), r.get("value")) for r in probe["rows"]]
first = next((m for m, v in months if m and (v or 0) > 0), None)
print("probe months:", [(str(m)[:7], v) for m, v in months])

FROZEN_C = json.load(open(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07c_registry20_independent_review_v1\results\05_positive_results.json", encoding="utf-8"))
frozen = {x["case"]: x for x in FROZEN_C["results"]}

RUNS = [
    ("M01 2018年6月按月", "t_m01", "M01", None, {}),
    ("M07 2018年6月", "t_m07", "M07", None, {}),
    ("M05 2018年6月", "t_m05", "M05", None, {}),
    ("M10 2018-06", "t_m10", "M10", None, {}),
    ("M11 2018-06", "t_m11", "M11", None, {}),
    ("M18 2018年6月", "t_m18", "M18", None, {}),
    ("M19 2018年6月", "t_m19", "M19", None, {}),
    ("m19_complaint_theme_share measure=coverage 2018-06-01..2018-07-01", "t_m19c", "M19", None, {"measure": "coverage"}),
]
if first:
    ym = str(first)[:7]
    RUNS.append(("M10 %s" % ym, "t_m10null", "M10", None, {}))

summary = []
for q, task, code, group, expect_params in RUNS:
    rec = {"task": task, "question_chars": len(q)}
    try:
        res, events, out, ckpt, fcalls = run_graph(q, task)
        rec["status"] = res.get("status")
        dec = res.get("decision") or {}
        rec["node_sequence"] = dec.get("node_sequence")
        rec["factory_calls"] = fcalls
        rp = out / "report.json"
        rec["artifacts"] = sorted(p.name for p in out.glob("*") if p.is_file() and p.name != "checkpoint.sqlite")
        rep = json.loads(rp.read_text(encoding="utf-8"))
        s = rep["metric_surface"]
        rec["metric_code"] = s["metric_code"]; rec["grain"] = s["grain"]; rec["row_count"] = s["row_count"]
        rec["report_sha256"] = __import__("hashlib").sha256(rp.read_bytes()).hexdigest()
        rec["params_in_surface"] = s["params"]
        rec["plan_params"] = (res.get("final_state") or {}).get("plan", {}).get("params")
        plan = json.loads((out / "plan.json").read_text(encoding="utf-8")) if (out / "plan.json").is_file() else (res.get("final_state") or {}).get("plan")
        if isinstance(plan, dict) and plan.get("params") is not None:
            rec["plan_params"] = plan["params"]
        rec["plan_envelope_params_exact"] = (rec["plan_params"] == s["params"])
        # live query20 same-param comparison (signed facade)
        env = query20.query_metric(code, s["window"]["start"], s["window"]["end"], s["grain"], s["params"] or {}, engine.default_connection_factory)
        rec["rows_eq_live_query20"] = (s["rows"] == env["rows"])
        rec["params_eq_live_query20"] = (s["params"] == env["params"])
        rec["registry_sha_eq"] = (s["registry"]["sha256"] == env["registry_sha256"])
        # frozen MC-07C signed-evidence comparison
        fz = frozen.get("default_" + code)
        if fz and fz.get("row0") is not None and fz.get("grain") == s["grain"]:
            rec["row0_eq_frozen_mc07c"] = (s["rows"][0] == fz["row0"])
        ver = verify_metric_report(rp, expect_task_id=task)
        rec["facts"] = ver["facts"]; rec["facts_ok"] = ver["ok"]; rec["facts_failed"] = ver["failed"][:3]
        ro = reopen_metric_checkpoint(ckpt, task)
        rec["reopen_has_report"] = ro["has_report"]; rec["reopen_report_id_match"] = (ro.get("report_id") == s.get("report_id"))
        rec["event_nodes"] = sorted({e.get("node") for e in events})
        if code == "M19" and (s["params"] or {}).get("measure") == "theme_share":
            shares = [float(r["ratio"]) for r in s["rows"] if isinstance(r.get("ratio"), (int, float))]
            rec["m19_theme_share_sum"] = sum(shares) if shares else None
        if code == "M18":
            rec["m18_rows"] = [r.get("payment_type") for r in s["rows"]]
            rec["m18_fields_complete"] = all(("numerator_amount" in r and "denominator_amount" in r) for r in s["rows"])
            rec["m18_sum"] = sum(float(r["value"]) for r in s["rows"] if isinstance(r.get("value"), (str, int, float)))
        if code == "M10":
            r0 = s["rows"][0] if s["rows"] else {}
            rec["m10_prev_ym"] = r0.get("prev_ym"); rec["m10_comparability"] = r0.get("comparability")
            rec["m10_value_null"] = (r0.get("mom_pct") is None and r0.get("value") is None)
            rec["m10_policy"] = (s.get("m10") or {}).get("policy")
        if code == "M11":
            dens = sorted({str(r.get("denominator")) for r in s["rows"]})
            rec["m11_distinct_denominators"] = dens[:3]; rec["m11_rows"] = s["row_count"]
        if code == "M19" and (s["params"] or {}).get("measure") == "coverage":
            rec["coverage_key"] = s.get("coverage"); rec["coverage_rows_zero"] = (s["row_count"] == 0)
        summary.append(rec)
    except Exception as e:  # noqa: BLE001
        rec["error"] = "%s:%s" % (type(e).__name__, str(e)[:200])
        summary.append(rec)

with open(CWD / "results" / "05_graph_real_db.json", "w", encoding="utf-8") as f:
    json.dump({"summary": summary, "total_real_factory_calls": _calls["n"]}, f, ensure_ascii=False, indent=2, default=str)
print("total real factory calls:", _calls["n"])
for r in summary:
    print("%-9s st=%-18s nodes=%s rows=%-3s fc=%s eq_live=%s eq_frozen=%s facts=%s/%s planenv=%s" % (
        r.get("task"), r.get("status"), "".join((x[0] for x in (r.get("node_sequence") or []))), r.get("row_count"),
        r.get("factory_calls"), r.get("rows_eq_live_query20"), r.get("row0_eq_frozen_mc07c"),
        r.get("facts_ok"), r.get("facts"), r.get("plan_envelope_params_exact")))
bad = [r["task"] for r in summary if r.get("error") or r.get("status") != "complete_verified" or not r.get("rows_eq_live_query20") or (r.get("facts_ok") != r.get("facts"))]
print("PROBLEMS:", bad or "none")
