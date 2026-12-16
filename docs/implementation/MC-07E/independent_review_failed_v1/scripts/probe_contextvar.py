# -*- coding: utf-8 -*-
"""Probe: does TURN_SNAPSHOT survive UnifiedRuntime._run_bounded's threading.Thread boundary?
Read-only on E:. Real product modules; Temp redirected to reviewer C dir. Zero external model/RF HTTP
(metric chain is deterministic; knowledge LLM invoke is never called)."""
import json, os, sys, tempfile, threading
from pathlib import Path
from unittest import mock

REPO = Path(r"E:\python\code\MultiAgent")
for p in (str(REPO), str(REPO / "services"), str(REPO / "api")):
    if p not in sys.path:
        sys.path.insert(0, p)
OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
tempfile.tempdir = str(OUT / "tmp"); Path(tempfile.tempdir).mkdir(exist_ok=True)

import commerce_bundle_runtime as B
res = {}

# ---- 1) raw threading semantics
B.TURN_SNAPSHOT.set("MARKER_MAIN")
seen = {}
t = threading.Thread(target=lambda: seen.__setitem__("raw_thread", B.TURN_SNAPSHOT.get("<default>")))
t.start(); t.join()
B.TURN_SNAPSHOT.set(None)
res["raw_threading_thread_sees_marker"] = seen["raw_thread"]
res["contextvar_propagates_into_threading_Thread"] = (seen["raw_thread"] == "MARKER_MAIN")

# ---- 2) real UnifiedRuntime._run_bounded boundary
import unified_runtime as UR
from agent.unified import budget as UB
root = OUT / "rt"
rt = UR.UnifiedRuntime(root / "conversations", root / "runtime", dispatcher_capacity=2)
B.TURN_SNAPSHOT.set("MARKER_RUN_BOUNDED")
seen2 = {}
dl = UB.TurnDeadline("turn_probe", deadline_seconds=60)
rt._run_bounded(lambda: seen2.__setitem__("inside", B.TURN_SNAPSHOT.get("<default>")) or {"ok": True}, dl)
B.TURN_SNAPSHOT.set(None)
res["run_bounded_inside_thread_sees"] = seen2.get("inside")
res["run_bounded_propagates"] = (seen2.get("inside") == "MARKER_RUN_BOUNDED")

# ---- 3) simulated turn exactly as ask() does: set snapshot in caller thread, then _knowledge_factory inside _run_bounded
import tests.test_commerce_knowledge_v2 as KB
ns = KB._NS(OUT / "ns")
import agent.unified.specialists as SP
with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
    snap = B.pin_kb514_for_conversation("conv_" + "ab" * 16, root / "conversations")
    B.knowledge_for_snapshot(snap)  # pre-load kb514 identity (released verified)
    captured = {}
    orig_kss = SP.knowledge_single_shot_subagent
    def rec_kss(*, budget, deadline=None, model_name=None, bundle_identity=None):
        captured["bundle_identity_passed_to_knowledge_runnable"] = bundle_identity
        return orig_kss(budget=budget, deadline=deadline, model_name=model_name, bundle_identity=bundle_identity)
    def caller_thread_body():  # mirrors ask(): set in the (anyio worker) thread, then run bounded
        B.TURN_SNAPSHOT.set(snap)
        try:
            b = UB.begin_turn_budget("turn_sim", deadline=UB.TurnDeadline("turn_sim", deadline_seconds=60))
            try:
                with mock.patch.object(SP, "knowledge_single_shot_subagent", rec_kss):
                    rt._knowledge_factory(b, UB.TurnDeadline("turn_sim", deadline_seconds=60))
            finally:
                UB.end_turn_budget("turn_sim")
        finally:
            B.TURN_SNAPSHOT.set(None)
    th = threading.Thread(target=caller_thread_body); th.start(); th.join()
    res["simulated_turn_pinned_identity"] = snap.identity
    res["simulated_turn_knowledge_runnable_identity"] = captured.get("bundle_identity_passed_to_knowledge_runnable")
    res["simulated_turn_fell_back_to_legacy"] = (captured.get("bundle_identity_passed_to_knowledge_runnable") in (None, "legacy", "legacy:"))

# ---- 4) real end-to-end deterministic metric ask under kb514 pin (zero LLM): what does the guard see in the turn thread?
import commerce_runtime_readonly as _R
try:
    st = _R.public_status(os.path.join(os.environ["LOCALAPPDATA"], "CommerceAgent", "doris514-readonly.json"), repo=REPO,
                          expected_plan_sha256=B.PLAN_SHA256)
    res["doris_ready"] = bool(st.get("ready"))
except Exception as e:  # noqa: BLE001
    res["doris_ready"] = False; res["doris_status_error"] = type(e).__name__
if res["doris_ready"]:
    guard_seen = {}
    orig_wg = rt._with_guard
    def rec_wg(out, conv, *a, **k):
        s = B.TURN_SNAPSHOT.get(None)
        guard_seen.setdefault("snap_in_guard_thread", []).append(s.identity if s is not None else None)
        return orig_wg(out, conv, *a, **k)
    lp = B.legacy_pin_from_disk()
    res["legacy_pin_dw"] = lp.get("dw"); res["legacy_pin_kb"] = lp.get("kb"); res["legacy_pin_index"] = lp.get("index")
    with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd), mock.patch.object(rt, "_with_guard", rec_wg):
        o = rt.ask("M02 2018-06", thread_id="t-kb-e2e", capability="commerce", deadline_seconds=120)
        conv = o["conversation_id"]
        snap2 = B.pin_kb514_for_conversation(conv, root / "conversations")
        guard_seen.clear()
        o2 = rt.ask("M02 2018-06", thread_id="t-kb-e2e", capability="commerce", deadline_seconds=120)
    res["e2e_pinned_ask"] = {"bundle_in_response": o2.get("bundle"), "state": o2.get("state"), "action": o2.get("action"),
                             "error": o2.get("error"), "metric_projection": o2.get("metric_projection"),
                             "guard_status": (o2.get("guard") or {}).get("status")}
    res["e2e_snapshot_seen_inside_guard_thread"] = guard_seen.get("snap_in_guard_thread")
    res["e2e_kb514_pin_dw"] = snap2.pin.get("dw")
    rep = Path(o2["result_ref"]) if o2.get("result_ref") else None
    if rep and rep.is_file():
        r = json.loads(rep.read_text(encoding="utf-8"))
        ms = r.get("metric_surface") or {}
        res["e2e_metric_surface_parent"] = ms.get("parent"); res["e2e_metric_surface_dw_fields"] = {k: v for k, v in ms.items() if "dw" in k.lower() or "data_version" in k.lower() or "snapshot" in k.lower()}
        res["e2e_report_top_keys"] = sorted(r.keys())
(OUT / "probe_contextvar.json").write_text(json.dumps(res, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
print(json.dumps(res, ensure_ascii=False, indent=2, default=str))
