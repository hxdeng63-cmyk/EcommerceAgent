# -*- coding: utf-8 -*-
"""Probe 3: REAL rt.ask(capability="knowledge") under kb514 pin. Only the LLM invoke and the retrieval
object are stubbed (zero external HTTP); routing/snapshot/guard are real product code."""
import json, sys, tempfile
from pathlib import Path
from unittest import mock

REPO = Path(r"E:\python\code\MultiAgent")
for p in (str(REPO), str(REPO / "services"), str(REPO / "api")):
    if p not in sys.path:
        sys.path.insert(0, p)
OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
tempfile.tempdir = str(OUT / "tmp"); Path(tempfile.tempdir).mkdir(exist_ok=True)

import commerce_bundle_runtime as B
import unified_runtime as UR
import agent.unified.specialists as SP
import agent.unified.model as UM
import tests.test_commerce_knowledge_v2 as KB
from langchain_core.messages import AIMessage

res = {}
root = OUT / "rt3"
rt = UR.UnifiedRuntime(root / "conversations", root / "runtime", dispatcher_capacity=2)
ns = KB._NS(OUT / "ns")

class FakeKN:
    def __init__(self, ident): self.ident = ident
    def capabilities(self): return {"knowledge_types": ["metric", "method"], "kb_version": f"fake:{self.ident}"}
    def query(self, *a, **k): return {"entries": [], "provenance": {"kb_version": f"fake:{self.ident}"}}

rec = {"knowledge_identity_requested": [], "llm_invoke_calls": 0}
orig_kn = SP._knowledge
def rec_kn(bundle_identity=None):
    rec["knowledge_identity_requested"].append(bundle_identity)
    return FakeKN(bundle_identity)
def fake_invoke(self, messages, *a, **k):
    rec["llm_invoke_calls"] += 1
    return AIMessage(content="stub-summary")

with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd), \
     mock.patch.object(SP, "_knowledge", rec_kn), \
     mock.patch.object(UM.UnifiedBoundedChatModel, "invoke", fake_invoke):
    o1 = rt.ask("取消率口径", thread_id="t-kb-kn", capability="knowledge", deadline_seconds=120)
    conv = o1["conversation_id"]
    snap = B.pin_kb514_for_conversation(conv, root / "conversations")
    B.knowledge_for_snapshot(snap)
    rec["knowledge_identity_requested"].clear()
    o2 = rt.ask("取消率口径", thread_id="t-kb-kn", capability="knowledge", deadline_seconds=120)
    # switch back to legacy for contrast
    B.switch_conversation_bundle(conv, root / "conversations", "legacy", expected_pin_sha256=snap.pin_sha256, reason="probe")
    rec["knowledge_identity_requested"].clear()
    o3 = rt.ask("取消率口径", thread_id="t-kb-kn", capability="knowledge", deadline_seconds=120)

res["turn1_unpinned"] = {"bundle_ns": o1["bundle"]["namespace"], "knowledge_identity_requested": None, "state": o1.get("state"), "action": o1.get("action")}
res["turn2_kb514_pinned"] = {"bundle_in_response": o2["bundle"], "knowledge_identity_requested_inside_turn": list(rec["knowledge_identity_requested"]) if False else None,
                             "state": o2.get("state"), "action": o2.get("action"), "capability_effective": o2.get("capability_effective"),
                             "evidence": o2.get("evidence")}
# re-run capture for turn2 identities (cleared above before o3) -> do explicit second capture
rec["knowledge_identity_requested"].clear()
with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd), \
     mock.patch.object(SP, "_knowledge", rec_kn), \
     mock.patch.object(UM.UnifiedBoundedChatModel, "invoke", fake_invoke):
    B.switch_conversation_bundle(conv, root / "conversations", "kb514", expected_pin_sha256=B.resolve_turn_snapshot(conv, root / "conversations").pin_sha256, reason="probe2")
    o4 = rt.ask("取消率口径", thread_id="t-kb-kn", capability="knowledge", deadline_seconds=120)
res["turn4_kb514_pinned"] = {"bundle_in_response": o4["bundle"], "knowledge_identity_requested_inside_turn": list(rec["knowledge_identity_requested"]),
                             "evidence_namespace": [e.get("namespace") for e in (o4.get("evidence") or []) if isinstance(e, dict)],
                             "evidence_kb_version": [e.get("kb_version") for e in (o4.get("evidence") or []) if isinstance(e, dict)],
                             "pinned_identity": snap.identity, "llm_invoke_calls_total": rec["llm_invoke_calls"]}
res["VERDICT_kb514_turn_requested_legacy_or_none"] = any(i in (None, "legacy", "legacy:") for i in rec["knowledge_identity_requested"])
res["VERDICT_kb514_turn_requested_pinned_identity"] = any(i == snap.identity for i in rec["knowledge_identity_requested"])
(OUT / "probe3.json").write_text(json.dumps(res, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
print(json.dumps(res, ensure_ascii=False, indent=2, default=str))
