# -*- coding: utf-8 -*-
"""R2 probe B1: does the owner snapshot truly reach every real turn path?
(1) raw threading + real _run_bounded; (2) simulated turn -> _knowledge_factory identity;
(3) REAL rt.ask(knowledge) under kb514 pin (LLM invoke + retrieval object stubbed, zero HTTP): identity requested inside the turn + guard evidence namespace;
(4) REAL rt.ask(commerce metric) under kb514 pin: snapshot seen inside the guard thread + owner DW;
(5) two sessions concurrent (kb514 vs legacy) knowledge turns do not cross identities;
(6) restart recovery of alias+pin; (7) in-flight task keeps owner snapshot across a mid-flight bundle switch."""
import json, sys, threading, time
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent))
from rv_common import *  # noqa

OUT = setup_out("b1")
res = {}
import commerce_bundle_runtime as B
import unified_runtime as UR
from agent.unified import budget as UB
import agent.unified.specialists as SP
import agent.unified.model as UM
import tests.test_commerce_knowledge_v2 as KB
from langchain_core.messages import AIMessage

# (1) raw + real boundary
B.TURN_SNAPSHOT.set("MARK_MAIN"); seen = {}
t = threading.Thread(target=lambda: seen.__setitem__("v", B.TURN_SNAPSHOT.get("<default>"))); t.start(); t.join(); B.TURN_SNAPSHOT.set(None)
res["raw_threading_propagates"] = seen["v"] == "MARK_MAIN"
root = OUT / "rt"; conv_root = root / "conversations"
rt = UR.UnifiedRuntime(conv_root, root / "runtime", dispatcher_capacity=2)
B.TURN_SNAPSHOT.set("MARK_RB"); seen2 = {}
rt._run_bounded(lambda: seen2.__setitem__("v", B.TURN_SNAPSHOT.get("<default>")) or {}, UB.TurnDeadline("turn_" + "0" * 32, deadline_seconds=30))
B.TURN_SNAPSHOT.set(None)
res["run_bounded_propagates"] = seen2.get("v") == "MARK_RB"

ns = KB._NS(OUT / "ns")
class FakeKN:
    def __init__(self, ident): self.ident = ident
    def capabilities(self): return {"knowledge_types": ["metric", "method"], "kb_version": f"fake:{self.ident}"}
    def query(self, *a, **k): return {"entries": [], "provenance": {"kb_version": f"fake:{self.ident}"}}
rec = {"knowledge_calls": [], "llm_calls": 0}
orig_kn = SP._knowledge
def rec_kn(bundle_identity=None):
    snap = B.TURN_SNAPSHOT.get(None)
    rec["knowledge_calls"].append({"requested": bundle_identity, "ctx_identity": snap.identity if snap is not None else None})
    return FakeKN(bundle_identity)
def fake_invoke(self, messages, *a, **k):
    rec["llm_calls"] += 1; return AIMessage(content="stub")

with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
    # (2) simulated turn exactly as ask() does
    snap = B.pin_kb514_for_conversation("conv_" + "ef" * 16, conv_root); B.knowledge_for_snapshot(snap)
    cap = {}
    orig_kss = SP.knowledge_single_shot_subagent
    def rec_kss(*, budget, deadline=None, model_name=None, bundle_identity=None):
        cap["ident"] = bundle_identity; return orig_kss(budget=budget, deadline=deadline, model_name=model_name, bundle_identity=bundle_identity)
    tid = "turn_" + "1" * 32
    def body():
        B.TURN_SNAPSHOT.set(snap)
        try:
            dl = UB.TurnDeadline(tid, deadline_seconds=60); UB.begin_turn_budget(tid, deadline=dl)
            try:
                with mock.patch.object(SP, "knowledge_single_shot_subagent", rec_kss):
                    rt._run_bounded(lambda: rt._knowledge_factory(None, dl), dl)
            finally: UB.end_turn_budget(tid)
        finally: B.TURN_SNAPSHOT.set(None)
    th = threading.Thread(target=body); th.start(); th.join()
    res["simulated_turn"] = {"pinned_identity": snap.identity, "knowledge_runnable_identity": cap.get("ident"), "matches_pin": cap.get("ident") == snap.identity}

    # (3) REAL rt.ask(knowledge) under kb514 pin
    with mock.patch.object(SP, "_knowledge", rec_kn), mock.patch.object(UM.UnifiedBoundedChatModel, "invoke", fake_invoke):
        o1 = rt.ask("取消率口径", thread_id="t-kb-kn", capability="knowledge", deadline_seconds=120)
        conv = o1["conversation_id"]; rec["knowledge_calls"].clear()
        B.pin_kb514_for_conversation(conv, conv_root)
        o2 = rt.ask("取消率口径", thread_id="t-kb-kn", capability="knowledge", deadline_seconds=120)
        res["real_knowledge_turn_kb514"] = {"bundle": o2.get("bundle"), "state": o2.get("state"), "action": o2.get("action"),
            "knowledge_calls": list(rec["knowledge_calls"]), "evidence_namespaces": [e.get("namespace") for e in (o2.get("evidence") or []) if isinstance(e, dict)],
            "evidence_kb_version": [e.get("kb_version") for e in (o2.get("evidence") or []) if isinstance(e, dict)],
            "all_requested_pinned": all(c["requested"] == snap.identity for c in rec["knowledge_calls"]) and bool(rec["knowledge_calls"]),
            "all_ctx_pinned": all(c["ctx_identity"] == snap.identity for c in rec["knowledge_calls"])}
        # (4) REAL commerce metric under kb514 pin: guard thread snapshot + owner DW
        guard_seen = []
        orig_wg = rt._with_guard
        def rec_wg(out, conv_id, *a, **k):
            s = B.TURN_SNAPSHOT.get(None); guard_seen.append(s.identity if s is not None else None); return orig_wg(out, conv_id, *a, **k)
        with mock.patch.object(rt, "_with_guard", rec_wg):
            o3 = rt.ask("M02 2018-06", thread_id="t-kb-kn", capability="commerce", deadline_seconds=150)
        rep3 = json.loads(Path(o3["result_ref"]).read_text(encoding="utf-8")) if o3.get("result_ref") else None
        res["real_commerce_turn_kb514"] = {"bundle": o3.get("bundle"), "state": o3.get("state"), "guard_thread_identities": guard_seen,
            "report_parent_dv": ((rep3 or {}).get("metric_surface") or {}).get("parent", {}).get("data_version"), "owner_pin_dv": snap.pin["dw"]["data_version"],
            "report_dv_eq_owner_dv": ((rep3 or {}).get("metric_surface") or {}).get("parent", {}).get("data_version") == snap.pin["dw"]["data_version"],
            "rows": len(rows_of(o3)), "status": (o3.get("guard") or {}).get("status")}
        dump(OUT, "probe_b1_partial.json", res)

    # (5) two sessions concurrent: kb514-pinned conv vs legacy conv, knowledge capability
        rec["knowledge_calls"].clear()
        out_a, out_b = {}, {}
        def run_a(): out_a.update(rt.ask("取消率口径", thread_id="t-kb-kn", capability="knowledge", deadline_seconds=120))
        def run_b(): out_b.update(rt.ask("取消率口径", thread_id="t-leg-kn", capability="knowledge", deadline_seconds=120))
        ta, tb = threading.Thread(target=run_a), threading.Thread(target=run_b); ta.start(); tb.start(); ta.join(); tb.join()
        ids_requested = sorted({str(c["requested"]) for c in rec["knowledge_calls"]})
        res["two_sessions_concurrent"] = {"a_bundle": out_a.get("bundle", {}).get("namespace"), "b_bundle": out_b.get("bundle", {}).get("namespace"),
            "a_evidence_ns": [e.get("namespace") for e in (out_a.get("evidence") or []) if isinstance(e, dict)],
            "b_evidence_ns": [e.get("namespace") for e in (out_b.get("evidence") or []) if isinstance(e, dict)],
            "identities_requested": ids_requested, "kb514_identity_present": snap.identity in ids_requested,
            "legacy_or_none_present": any(i in ("None", "legacy", "legacy:") for i in ids_requested),
            "b_bundle_is_legacy": out_b.get("bundle", {}).get("namespace") == "legacy", "a_bundle_is_kb514": out_a.get("bundle", {}).get("namespace") == "kb514"}

    # (6) restart recovery
    rt2 = UR.UnifiedRuntime(conv_root, root / "runtime", dispatcher_capacity=2)
    conv_r, created = rt2.resolve_conversation("t-kb-kn")
    s_r = B.resolve_turn_snapshot(conv_r, conv_root)
    res["restart_recovery"] = {"same_conv": conv_r == conv, "created_flag": created, "ns": s_r.namespace, "identity_equal": s_r.identity == snap.identity, "persisted": s_r.persisted}

    # (7) in-flight owner snapshot survives mid-flight switch (commerce metric; slowed real factory)
    conv_if, _ = rt.resolve_conversation("t-inflight")
    snap_if = B.pin_kb514_for_conversation(conv_if, conv_root); B.knowledge_for_snapshot(snap_if)
    import commerce_runtime_readonly as RO
    import commerce_metric_entry as ME
    real_rof = ME.readonly_factory
    def slow_rof(*a, **k):
        time.sleep(4.0); return real_rof(*a, **k)
    out_if = {}
    def run_if():
        with mock.patch.object(ME, "readonly_factory", slow_rof):
            out_if.update(rt.ask("M01 2018-06", thread_id="t-inflight", capability="commerce", deadline_seconds=150))
    th = threading.Thread(target=run_if); th.start()
    for _ in range(200):
        if task_rows(conv_root, conv_if): break
        time.sleep(0.05)
    time.sleep(0.8)
    sw = B.switch_conversation_bundle(conv_if, conv_root, "legacy", expected_pin_sha256=snap_if.pin_sha256, reason="probe_midflight")
    th.join()
    rep_if = json.loads(Path(out_if["result_ref"]).read_text(encoding="utf-8")) if out_if.get("result_ref") else None
    after = B.resolve_turn_snapshot(conv_if, conv_root)
    res["in_flight_switch"] = {"switched_to": sw.namespace, "turn_bundle": out_if.get("bundle", {}).get("namespace"), "state": out_if.get("state"),
        "report_parent_dv": ((rep_if or {}).get("metric_surface") or {}).get("parent", {}).get("data_version"),
        "owner_dv": snap_if.pin["dw"]["data_version"], "inflight_kept_owner_dv": ((rep_if or {}).get("metric_surface") or {}).get("parent", {}).get("data_version") == snap_if.pin["dw"]["data_version"],
        "next_turn_ns": after.namespace, "rows": len(rows_of(out_if))}

dump(OUT, "probe_b1.json", res)
