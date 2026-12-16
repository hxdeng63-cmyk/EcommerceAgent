# -*- coding: utf-8 -*-
"""Probe 2: (a) proper simulated turn (valid turn_id) -> _knowledge_factory identity inside _run_bounded;
(b) legacy-pinned metric ask: full response DW labelling (b1bc vs 514); (c) kb514-pinned metric ask details.
Read-only on E:. Zero external model/RF HTTP."""
import hashlib, json, os, sys, tempfile, threading
from pathlib import Path
from unittest import mock

REPO = Path(r"E:\python\code\MultiAgent")
for p in (str(REPO), str(REPO / "services"), str(REPO / "api")):
    if p not in sys.path:
        sys.path.insert(0, p)
OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
tempfile.tempdir = str(OUT / "tmp"); Path(tempfile.tempdir).mkdir(exist_ok=True)

import commerce_bundle_runtime as B
from agent.unified import budget as UB
import unified_runtime as UR
import agent.unified.specialists as SP
import tests.test_commerce_knowledge_v2 as KB

res = {}
root = OUT / "rt2"
rt = UR.UnifiedRuntime(root / "conversations", root / "runtime", dispatcher_capacity=2)
ns = KB._NS(OUT / "ns")

def trunc(o, n=300):
    if isinstance(o, dict): return {k: trunc(v, n) for k, v in o.items()}
    if isinstance(o, list): return [trunc(v, n) for v in o[:12]]
    if isinstance(o, str) and len(o) > n: return o[:n] + "…"
    return o

# ---- (a) simulated turn with valid ids
with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
    snap = B.pin_kb514_for_conversation("conv_" + "cd" * 16, root / "conversations")
    B.knowledge_for_snapshot(snap)
    captured = {}
    orig_kss = SP.knowledge_single_shot_subagent
    def rec_kss(*, budget, deadline=None, model_name=None, bundle_identity=None):
        captured["called"] = True
        captured["bundle_identity_passed_to_knowledge_runnable"] = bundle_identity
        return orig_kss(budget=budget, deadline=deadline, model_name=model_name, bundle_identity=bundle_identity)
    tid = "turn_" + hashlib.sha256(b"sim").hexdigest()[:32]
    def caller_thread_body():
        B.TURN_SNAPSHOT.set(snap)
        try:
            dl = UB.TurnDeadline(tid, deadline_seconds=60)
            UB.begin_turn_budget(tid, deadline=dl)
            try:
                with mock.patch.object(SP, "knowledge_single_shot_subagent", rec_kss):
                    r = rt._run_bounded(lambda: {"runnable_ok": bool(rt._knowledge_factory(UB.get_budget(tid) if hasattr(UB, "get_budget") else None, dl))}, dl)
                captured["run_bounded_result"] = r
            finally:
                UB.end_turn_budget(tid)
        except Exception as e:  # noqa: BLE001
            captured["error"] = f"{type(e).__name__}: {e}"
        finally:
            B.TURN_SNAPSHOT.set(None)
    th = threading.Thread(target=caller_thread_body); th.start(); th.join()
res["sim_turn"] = {"pinned_identity": snap.identity, **captured,
                   "fell_back_to_legacy": captured.get("called") and captured.get("bundle_identity_passed_to_knowledge_runnable") in (None, "legacy", "legacy:")}

# ---- (b) legacy-pinned (default) metric ask: response DW labelling
o = rt.ask("M02 2018-06", thread_id="t-leg-m02", capability="commerce", deadline_seconds=120)
txt = json.dumps(o, ensure_ascii=False, default=str)
res["legacy_metric_ask"] = {
    "state": o.get("state"), "action": o.get("action"), "error": o.get("error"), "bundle": o.get("bundle"),
    "task_id": o.get("task_id"), "result_ref": o.get("result_ref"), "report_sha256": o.get("report_sha256"),
    "guard_status": (o.get("guard") or {}).get("status"),
    "guard_keys": sorted((o.get("guard") or {}).keys()),
    "metric_projection": o.get("metric_projection"),
    "evidence": trunc(o.get("evidence")),
    "context": trunc(o.get("context")),
    "occurrences_b1bc_in_response": txt.count("b1bc516f5a49"),
    "occurrences_514_in_response": txt.count("514423729791"),
    "occurrences_commerce_dw_cand_gb1bc": txt.count("commerce_dw_cand_gb1bc516f5a49_r01"),
    "occurrences_commerce_dw_cand_g514": txt.count("commerce_dw_cand_g514423729791"),
    "top_keys": sorted(o.keys()),
}
cn = (o.get("guard") or {}).get("core_numbers")
rows = cn if isinstance(cn, list) else ((cn or {}).get("rows") or [])
res["legacy_metric_ask"]["core_numbers_rows_n"] = len(rows)
res["legacy_metric_ask"]["core_numbers_first_row"] = trunc(rows[0]) if rows else None
rep = Path(o["result_ref"]) if o.get("result_ref") else None
if rep and rep.is_file():
    r = json.loads(rep.read_text(encoding="utf-8"))
    ms = r.get("metric_surface") or {}
    res["legacy_metric_ask"]["report_metric_surface_keys"] = sorted(ms.keys())
    res["legacy_metric_ask"]["report_parent"] = trunc(ms.get("parent"))
    res["legacy_metric_ask"]["report_provenance"] = trunc(ms.get("provenance"))
    res["legacy_metric_ask"]["report_data_version_fields"] = {k: trunc(v, 120) for k, v in r.items() if "version" in k or "dw" in k.lower()}
    res["legacy_metric_ask"]["report_top_keys"] = sorted(r.keys())

# ---- (c) kb514-pinned metric ask: full details
with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
    o2a = rt.ask("M02 2018-06", thread_id="t-kb-m02", capability="commerce", deadline_seconds=120)
    conv = o2a["conversation_id"]
    B.pin_kb514_for_conversation(conv, root / "conversations")
    o2 = rt.ask("M02 2018-06", thread_id="t-kb-m02", capability="commerce", deadline_seconds=120)
txt2 = json.dumps(o2, ensure_ascii=False, default=str)
res["kb514_metric_ask"] = {
    "turn1_unpinned_state": o2a.get("state"), "turn1_bundle": o2a.get("bundle"),
    "state": o2.get("state"), "action": o2.get("action"), "error": o2.get("error"), "bundle": o2.get("bundle"),
    "task_id": o2.get("task_id"), "result_ref": o2.get("result_ref"), "report_sha256": o2.get("report_sha256"),
    "guard": trunc(o2.get("guard")), "metric_projection": o2.get("metric_projection"), "evidence": trunc(o2.get("evidence")),
    "cutoff": o2.get("cutoff"), "error_code": o2.get("error_code"), "detail_masked": o2.get("detail_masked"),
    "full_response_truncated": trunc(o2),
    "occurrences_b1bc": txt2.count("b1bc516f5a49"), "occurrences_514": txt2.count("514423729791"),
}
(OUT / "probe2.json").write_text(json.dumps(res, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
print(json.dumps(res, ensure_ascii=False, indent=2, default=str))
