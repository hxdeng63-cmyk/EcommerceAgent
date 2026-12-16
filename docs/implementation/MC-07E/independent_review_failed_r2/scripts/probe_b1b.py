# -*- coding: utf-8 -*-
"""R2 probe B1b: real knowledge_explain tool + real rt.ask(knowledge) under kb514 pin with the REAL CommerceKnowledgeV2
from the Temp released fixture (rf stubbed; LLM invoke stubbed; legacy identity -> fake to avoid embedding HTTP).
Checks: tool result carries only the pinned kb_version (no legacy 'commerce-m5-kb-v1'); response evidence namespace kb514."""
import json, sys, threading
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent))
from rv_common import *  # noqa
OUT = setup_out("b1b")
import commerce_bundle_runtime as B
import unified_runtime as UR
import agent.unified.specialists as SP
import agent.unified.model as UM
import tests.test_commerce_knowledge_v2 as KB
from langchain_core.messages import AIMessage
root = OUT / "rt"; conv_root = root / "conversations"
rt = UR.UnifiedRuntime(conv_root, root / "runtime", dispatcher_capacity=2)
ns = KB._NS(OUT / "ns")
res = {"KBV": KB.KBV}
class FakeKN:
    def capabilities(self): return {"knowledge_types": ["metric", "method"], "kb_version": "FAKE-LEGACY-GUARD"}
    def query(self, *a, **k): return {"entries": [], "provenance": {"kb_version": "FAKE-LEGACY-GUARD"}}
    manifest = {"entries": []}
with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
    conv, _ = rt.resolve_conversation("t-kb")
    snap = B.pin_kb514_for_conversation(conv, conv_root)
    kn = B.knowledge_for_snapshot(snap)                      # real V2 (released verified)
    kn.rf = KB._Rf(ns.table)                                  # faithful RF stub
    res["v2_pointer_kb_version"] = kn.pointer.get("kb_version")
    seen = {"legacy_constructed": 0, "identities": []}
    orig_kn_fn = SP._knowledge
    def routed(bundle_identity=None):
        seen["identities"].append(bundle_identity)
        if bundle_identity == snap.identity:
            return B.knowledge_for_snapshot(snap)
        seen["legacy_constructed"] += 1
        return FakeKN()                                       # never touch legacy HTTP
    def fake_invoke(self, messages, *a, **k): return AIMessage(content="stub-summary")
    # (a) real tool under the turn contextvar
    tool_runs = {}
    B.TURN_SNAPSHOT.set(snap)
    try:
        with mock.patch.object(SP, "_knowledge", routed):
            tool = SP.make_knowledge_explain_tool(None)       # identity from contextvar
            tool_runs["tool"] = tool.invoke({"query": "取消率口径", "top_k": 5})
    finally:
        B.TURN_SNAPSHOT.set(None)
    tr = tool_runs["tool"]
    res["tool_result"] = {"kb_version": tr.get("kb_version"), "entry_count_total": tr.get("entry_count_total"), "n_entries": len(tr.get("entries") or []),
                          "provenance": trunc(tr.get("provenance")), "registry_keys": sorted((tr.get("registry") or {}).keys()),
                          "error": tr.get("error"), "legacy_kb_version_anywhere": "commerce-m5-kb-v1" in json.dumps(tr, ensure_ascii=False, default=str),
                          "fake_legacy_anywhere": "FAKE-LEGACY-GUARD" in json.dumps(tr, ensure_ascii=False, default=str)}
    res["tool_identities_requested"] = [str(i)[:24] for i in seen["identities"]]
    # (b) real rt.ask(knowledge) under the pin
    seen["identities"].clear()
    with mock.patch.object(SP, "_knowledge", routed), mock.patch.object(UM.UnifiedBoundedChatModel, "invoke", fake_invoke):
        o = rt.ask("取消率口径是什么", thread_id="t-kb", capability="knowledge", deadline_seconds=120)
    res["ask"] = {"bundle": o.get("bundle"), "state": o.get("state"), "action": o.get("action"), "capability_effective": o.get("capability_effective"),
                  "error": o.get("error"), "top_keys": sorted(o.keys()),
                  "evidence": trunc(o.get("evidence")), "kb_result_kb_version": trunc((o.get("kb_result") or {}).get("kb_version")) if isinstance(o.get("kb_result"), dict) else None,
                  "identities_in_turn": [str(i)[:24] for i in seen["identities"]]}
    txt = json.dumps(o, ensure_ascii=False, default=str)
    res["ask"]["legacy_kb_version_anywhere_in_response"] = "commerce-m5-kb-v1" in txt
    res["ask"]["fake_legacy_anywhere_in_response"] = "FAKE-LEGACY-GUARD" in txt
dump(OUT, "probe_b1b.json", res)
