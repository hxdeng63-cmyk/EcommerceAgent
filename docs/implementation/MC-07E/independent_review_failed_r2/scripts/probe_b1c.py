# -*- coding: utf-8 -*-
"""R2 probe B1c: REAL rt.ask(capability=knowledge) under kb514 pin with the REAL CommerceKnowledgeV2 (Temp released; rf stub; LLM stub).
Captures the actual turn outcome. Legacy session: CommerceKnowledge.query stubbed (no embedding HTTP) for contrast."""
import json, sys
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent))
from rv_common import *  # noqa
OUT = setup_out("b1c")
import commerce_bundle_runtime as B
import unified_runtime as UR
import agent.unified.specialists as SP
import agent.unified.model as UM
import tests.test_commerce_knowledge_v2 as KB
from langchain_core.messages import AIMessage
root = OUT / "rt"; conv_root = root / "conversations"
rt = UR.UnifiedRuntime(conv_root, root / "runtime", dispatcher_capacity=2)
ns = KB._NS(OUT / "ns")
res = {}
def fake_invoke(self, messages, *a, **k): return AIMessage(content="stub-summary")
with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
    # kb514 session
    conv, _ = rt.resolve_conversation("t-kb")
    snap = B.pin_kb514_for_conversation(conv, conv_root)
    kn = B.knowledge_for_snapshot(snap); kn.rf = KB._Rf(ns.table)
    tool_exc = []
    orig_kn = SP._knowledge
    class RegKN:   # stands in for the legacy object that registry_summary() constructs via _knowledge(); no HTTP
        manifest = {"entries": [{"ktype": "metric"}, {"ktype": "schema"}]}
        def capabilities(self): return {"kb_version": "commerce-m5-kb-v1", "entry_count": 99, "knowledge_types": ["metric"]}
        def query(self, *a, **k): return {"entries": [], "provenance": {"kb_version": "commerce-m5-kb-v1"}}
    none_calls = {"n": 0}
    def routed(bundle_identity=None):
        if bundle_identity == snap.identity: return B.knowledge_for_snapshot(snap)
        none_calls["n"] += 1
        return RegKN()
    with mock.patch.object(SP, "_knowledge", routed), mock.patch.object(UM.UnifiedBoundedChatModel, "invoke", fake_invoke):
        o = rt.ask("取消率口径是什么", thread_id="t-kb", capability="knowledge", deadline_seconds=120)
    res["kb514_knowledge_turn"] = {"bundle": o.get("bundle"), "state": o.get("state"), "action": o.get("action"), "error": trunc(o.get("error")),
                                   "error_code": o.get("error_code"), "detail_masked": o.get("detail_masked"), "top_keys": sorted(o.keys()),
                                   "capability_effective": o.get("capability_effective"), "kb_error": o.get("kb_error"), "kb_result": trunc(o.get("kb_result")),
                                   "legacy_registry_calls_in_kb514_turn": none_calls["n"]}
    # supervisor mode not executed here (would risk research/LLM HTTP); it uses the same make_knowledge_explain_tool (static).
    # direct tool invocation exception
    B.TURN_SNAPSHOT.set(snap)
    try:
        with mock.patch.object(SP, "_knowledge", routed):
            t = SP.make_knowledge_explain_tool(None)
            try:
                r = t.invoke({"query": "取消率口径", "top_k": 5}); res["direct_tool"] = {"ok": True, "kb_version": r.get("kb_version")}
            except Exception as e:  # noqa: BLE001
                res["direct_tool"] = {"ok": False, "exc": f"{type(e).__name__}: {e}"}
    finally:
        B.TURN_SNAPSHOT.set(None)
# legacy contrast: stub legacy query (no HTTP), manifest present
from commerce_knowledge import CommerceKnowledge
with mock.patch.object(CommerceKnowledge, "query", lambda self, *a, **k: {"entries": [], "provenance": {"kb_version": "commerce-m5-kb-v1"}}), \
     mock.patch.object(UM.UnifiedBoundedChatModel, "invoke", fake_invoke):
    o_l = rt.ask("取消率口径是什么", thread_id="t-leg", capability="knowledge", deadline_seconds=120)
res["legacy_knowledge_turn"] = {"bundle": o_l.get("bundle"), "state": o_l.get("state"), "action": o_l.get("action"), "error": trunc(o_l.get("error")),
                                "capability_effective": o_l.get("capability_effective"), "evidence_ns": [e.get("namespace") for e in (o_l.get("evidence") or []) if isinstance(e, dict)],
                                "kb_result_kb_version": (o_l.get("kb_result") or {}).get("kb_version") if isinstance(o_l.get("kb_result"), dict) else None}
dump(OUT, "probe_b1c.json", res)
