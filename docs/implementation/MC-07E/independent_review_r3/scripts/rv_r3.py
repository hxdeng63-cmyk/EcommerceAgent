# -*- coding: utf-8 -*-
"""Reviewer r3 driver. Usage: python -B rv_r3.py <case> <out.json>
Cold cases: legacy | kb514 | concurrent | mixed | supervisor | unexpected   (each in its own process)
Combined (in-process): combined
Zero real outbound: both model transports stubbed+counted; httpx.Client.send guarded (any attempt = unexpected)."""
import json, os, sys, threading, time
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock
REPO = Path(r"E:\python\code\MultiAgent")
R3 = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_r3")
for p in (str(REPO), str(REPO / "services"), str(REPO / "api")):
    if p not in sys.path: sys.path.insert(0, p)
OUT = R3 / "out" / "runs"; OUT.mkdir(parents=True, exist_ok=True)
TMP = R3 / "out" / "t"; TMP.mkdir(parents=True, exist_ok=True)     # short TMP (MAX_PATH-safe)
os.environ["TEMP"] = str(TMP); os.environ["TMP"] = str(TMP); os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
import tempfile; tempfile.tempdir = str(TMP)

import agent.unified.model as M
import commerce_knowledge as CK
import services.commerce_knowledge as SCK          # dual module instance (bundle_runtime imports the package path)
import services.commerce_knowledge_v2 as K2
import commerce_knowledge_release as CKR
import services.commerce_knowledge_release as SCKR
import httpx
LOCK = threading.Lock()
C = {"bounded_post_chat": 0, "charged_call_once": 0, "legacy_query": 0, "v2_query": 0, "rf_retrieve": 0, "rf_chunks": 0, "httpx_send": 0, "unexpected": []}
ALLOW = {"bpc": False, "once": False}
ROUTE = {"enabled": False, "query": "解释 M01 口径"}
_ORIG = {"bpc": M.bounded_post_chat, "once": M.BoundedChargedCommerceModel._call_once, "lq": CK.CommerceKnowledge.query, "lq2": SCK.CommerceKnowledge.query,
         "v2q": K2.CommerceKnowledgeV2.query, "mc": CKR.make_client, "mc2": SCKR.make_client, "send": httpx.Client.send}
RF_TABLE = {"by_dataset": {}}

def reset(allow_bpc=False, allow_once=False):
    with LOCK:
        for k in ("bounded_post_chat", "charged_call_once", "legacy_query", "v2_query", "rf_retrieve", "rf_chunks", "httpx_send"): C[k] = 0
        C["unexpected"] = []; ALLOW["bpc"] = allow_bpc; ALLOW["once"] = allow_once

def _bpc(base_url, model, messages, api_key, *a, **k):
    with LOCK:
        C["bounded_post_chat"] += 1; n = C["bounded_post_chat"]
        if not ALLOW["bpc"]: C["unexpected"].append("bounded_post_chat")
    rec = {"url_path": "/chat/completions", "host": "local-stub", "request_summary": {"model": model, "messages_count": len(messages), "messages_total_chars": 0,
            "headers_whitelist": {"Authorization": "stub"}, "tools_bound": 0, "transport": "LOCAL STUB (zero HTTP)"},
            "attempts": [{"attempt": 1, "http_status": 200, "latency_ms": 0, "finish_reason": "stop", "usage": {"prompt_tokens": 1, "completion_tokens": 1}, "model_returned": "local-stub"}],
            "request_count": 1, "ok": True, "content": "【reviewer 本地有界 stub 汇总】基于 knowledge_explain 结构化结果；无网络。",
            "usage": {"prompt_tokens": 1, "completion_tokens": 1}, "model_returned": "local-stub"}
    if ROUTE["enabled"] and n == 1:   # routing stub: real protocol = parent model emits task(business_knowledge_agent)
        rec["content"] = ""
        rec["tool_calls_raw"] = [{"id": "call_rv_route", "type": "function", "function": {"name": "task", "arguments": json.dumps({"subagent_type": "business_knowledge_agent", "description": ROUTE["query"], "query": ROUTE["query"]}, ensure_ascii=False)}}]
    return rec

def _once(self, messages, *, temperature, max_tokens):
    with LOCK:
        C["charged_call_once"] += 1
        if not ALLOW["once"]: C["unexpected"].append("charged_call_once")
    return {"ok": True, "content": json.dumps({"plan": {"contract": "commerce_m5/query_plan@1", "chain": "unsupported", "intent": "unsupported"}}),
            "usage": {"prompt_tokens": 1, "completion_tokens": 1}, "model": "local-stub", "status_code": 200}

def _lq(self, *a, **k):
    with LOCK: C["legacy_query"] += 1
    return _ORIG["lq"](self, *a, **k)
def _lq2(self, *a, **k):
    with LOCK: C["legacy_query"] += 1
    return _ORIG["lq2"](self, *a, **k)
def _v2q(self, *a, **k):
    with LOCK: C["v2_query"] += 1
    return _ORIG["v2q"](self, *a, **k)
def _send(self, *a, **k):
    with LOCK: C["httpx_send"] += 1; C["unexpected"].append("httpx.Client.send")
    raise RuntimeError("OUTBOUND_HTTP_BLOCKED_BY_REVIEWER")

class RfStub:
    def __init__(self, table): self.table = table
    def retrieve(self, *, dataset_ids, question, document_ids, top_k, page, page_size, similarity_threshold, vector_similarity_weight):
        out = []
        for ds in dataset_ids:
            tbl = (self.table.get("by_dataset") or {}).get(ds) or {}
            out += [c for c in tbl.values() if getattr(c, "document_id", None) in document_ids]
        with LOCK: C["rf_retrieve"] += 1; C["rf_chunks"] += len(out[:top_k])
        return out[:top_k]

def legacy_rf_table():
    k = CK.CommerceKnowledge(); entries = {e["entry_id"]: e for e in k.manifest["entries"]}; table = {}
    for eid, b in k._bindings().items():
        table[b["doc_id"]] = NS(id=b["chunk_id"], document_id=b["doc_id"], content=CKR.format_chunk_content(entries[eid]), similarity=0.9)
    return {k.pointer["dataset_id"]: table}, len(k.manifest["entries"]), _hist(k.manifest["entries"]), k.pointer.get("kb_version")

def _hist(entries):
    h = {}
    for e in entries: h[str(e.get("ktype") or "unknown")] = h.get(str(e.get("ktype") or "unknown"), 0) + 1
    return h

def install():
    M.bounded_post_chat = _bpc; M.BoundedChargedCommerceModel._call_once = _once
    CK.CommerceKnowledge.query = _lq; SCK.CommerceKnowledge.query = _lq2; K2.CommerceKnowledgeV2.query = _v2q
    CKR.make_client = lambda: RfStub(RF_TABLE); SCKR.make_client = lambda: RfStub(RF_TABLE); httpx.Client.send = _send
def uninstall():
    M.bounded_post_chat = _ORIG["bpc"]; M.BoundedChargedCommerceModel._call_once = _ORIG["once"]; CK.CommerceKnowledge.query = _ORIG["lq"]; SCK.CommerceKnowledge.query = _ORIG["lq2"]
    K2.CommerceKnowledgeV2.query = _ORIG["v2q"]; CKR.make_client = _ORIG["mc"]; SCKR.make_client = _ORIG["mc2"]; httpx.Client.send = _ORIG["send"]
def counts():
    with LOCK: return json.loads(json.dumps(C))

import commerce_bundle_runtime as B
import unified_runtime as UR
import agent.unified.specialists as SP
import tests.test_commerce_knowledge_v2 as KB

def capture_tool(seen):
    _mk = SP.make_knowledge_explain_tool
    def cap(deadline=None, bundle_identity=None):
        t = _mk(deadline, bundle_identity); f = t.func
        def w(*a, **k):
            r = f(*a, **k)
            seen.append({"identity": bundle_identity, "kb_version": (r or {}).get("kb_version"), "degraded": (r or {}).get("degraded"), "error": (r or {}).get("error"),
                         "entries": len((r or {}).get("entries") or []), "entry_count_total": (r or {}).get("entry_count_total"), "hist": (r or {}).get("manifest_entry_histogram_by_ktype"),
                         "dataset_id": (r or {}).get("dataset_id"), "evidence_kinds": sorted({(e.get("ktype") or "") for e in ((r or {}).get("entries") or [])})})
            return r
        t.func = w; return t
    return mock.patch.object(SP, "make_knowledge_explain_tool", cap)

def turn_summary(o):
    ans = o.get("answer")
    return {"action": o.get("action"), "error": o.get("error"), "bundle": (o.get("bundle") or {}).get("namespace"), "capability_effective": o.get("capability_effective"),
            "answer_is_receipt": isinstance(ans, str) and '"error_code"' in ans, "answer_preview": (ans or "")[:120] if isinstance(ans, str) else ans,
            "evidence_kb": [(e.get("kb_version"), e.get("namespace")) for e in (o.get("evidence") or []) if isinstance(e, dict) and e.get("kind") == "kb"]}

def case_legacy():
    tbl, n, hist, kbv = legacy_rf_table(); RF_TABLE["by_dataset"].update(tbl)
    install(); reset(allow_bpc=True)
    root = Path(tempfile.mkdtemp(prefix="rv_leg_", dir=str(TMP)))
    rt = UR.UnifiedRuntime(root / "c", root / "r", dispatcher_capacity=2); seen = []
    with capture_tool(seen):
        o = rt.ask("解释 M01 口径", thread_id="t", capability="knowledge", deadline_seconds=60)
    c = counts(); uninstall()
    return {"expect": {"kb_version": kbv, "entry_count_total": n, "hist": hist}, "turn": turn_summary(o), "tool_results": len(seen), "tool": seen[:2], "counts": c,
            "pass": o.get("action") == "knowledge" and o.get("error") is None and len(seen) == 1 and not (seen[0]["degraded"] or seen[0]["error"]) and seen[0]["kb_version"] == kbv
                  and seen[0]["entry_count_total"] == n and seen[0]["hist"] == hist and seen[0]["entries"] > 0 and c["legacy_query"] >= 1 and c["rf_retrieve"] >= 1
                  and c["bounded_post_chat"] == 1 and c["unexpected"] == [] and not turn_summary(o)["answer_is_receipt"]}

def case_kb514():
    tbl, n, hist, kbv = legacy_rf_table(); RF_TABLE["by_dataset"].update(tbl)
    install(); reset(allow_bpc=True)
    root = Path(tempfile.mkdtemp(prefix="rv_kb_", dir=str(TMP)))
    rt = UR.UnifiedRuntime(root / "c", root / "r", dispatcher_capacity=2); seen = []
    ns = KB._NS(root)
    with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
        o0 = rt.ask("解释 M01 口径", thread_id="t", capability="knowledge", deadline_seconds=60)       # establish conv (legacy turn)
        conv = o0["conversation_id"]; snap = B.pin_kb514_for_conversation(conv, root / "c"); kn = B.knowledge_for_snapshot(snap)
        st_entries = (kn.state or {}).get("entries") if isinstance(kn.state, dict) else None
        exp_hist = _hist(st_entries) if isinstance(st_entries, list) else None
        RF_TABLE["by_dataset"][ns.man["dataset_id"]] = ns.table
        reset(allow_bpc=True); seen.clear()
        with capture_tool(seen):
            o = rt.ask("解释 M01 口径", thread_id="t", capability="knowledge", deadline_seconds=60)
        c = counts()
    uninstall()
    return {"expect": {"kb_version": snap.pin["kb"]["kb_version"], "state_entries": len(st_entries) if isinstance(st_entries, list) else None, "state_hist": exp_hist, "v2_has_manifest": hasattr(kn, "manifest")},
            "turn": turn_summary(o), "tool_results": len(seen), "tool": seen[:2], "counts": c,
            "pass": o.get("action") == "knowledge" and o.get("error") is None and len(seen) == 1 and not (seen[0]["degraded"] or seen[0]["error"])
                  and seen[0]["kb_version"] == snap.pin["kb"]["kb_version"] and seen[0]["hist"] == exp_hist and seen[0]["entry_count_total"] == (len(st_entries) if isinstance(st_entries, list) else -1)
                  and seen[0]["entries"] > 0 and c["v2_query"] >= 1 and c["rf_retrieve"] >= 1 and c["bounded_post_chat"] == 1 and c["unexpected"] == []
                  and not turn_summary(o)["answer_is_receipt"] and [e[0] for e in turn_summary(o)["evidence_kb"]] == [snap.pin["kb"]["kb_version"]]}

def case_concurrent():
    tbl, n, hist, kbv = legacy_rf_table(); RF_TABLE["by_dataset"].update(tbl)
    install(); reset(allow_bpc=True)
    root = Path(tempfile.mkdtemp(prefix="rv_conc_", dir=str(TMP)))
    rt = UR.UnifiedRuntime(root / "c", root / "r", dispatcher_capacity=2); seen = []; outs = {}
    ns = KB._NS(root)
    with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd), capture_tool(seen):
        o0 = rt.ask("解释 M01 口径", thread_id="t-kb", capability="knowledge", deadline_seconds=60)
        snap = B.pin_kb514_for_conversation(o0["conversation_id"], root / "c"); B.knowledge_for_snapshot(snap)
        RF_TABLE["by_dataset"][ns.man["dataset_id"]] = ns.table
        reset(allow_bpc=True); seen.clear()
        def run(tid): outs[tid] = rt.ask("解释 M01 口径", thread_id=tid, capability="knowledge", deadline_seconds=60)
        ts = [threading.Thread(target=run, args=("t-kb",)), threading.Thread(target=run, args=("t-leg",))]; [t.start() for t in ts]; [t.join() for t in ts]
        c = counts()
    uninstall()
    ok = all(outs[t].get("action") == "knowledge" and outs[t].get("error") is None for t in outs) and len(seen) == 2 and not any(s["degraded"] or s["error"] for s in seen) \
         and sorted(s["kb_version"] for s in seen) == sorted([snap.pin["kb"]["kb_version"], kbv]) and len({s["identity"] for s in seen}) == 2 and c["unexpected"] == []
    return {"kb_turn": turn_summary(outs["t-kb"]), "leg_turn": turn_summary(outs["t-leg"]), "tools": seen, "counts": c, "pass": ok}

def _shared(root_name, tid):
    tbl, n, hist, kbv = legacy_rf_table(); RF_TABLE["by_dataset"].update(tbl)
    install(); reset(allow_bpc=True, allow_once=True)
    root = Path(tempfile.mkdtemp(prefix=root_name, dir=str(TMP)))
    rt = UR.UnifiedRuntime(root / "c", root / "r", dispatcher_capacity=2); seen = []; ns = KB._NS(root)
    with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd), capture_tool(seen):
        o0 = rt.ask("解释 M01 口径", thread_id=tid, capability="knowledge", deadline_seconds=60)
        snap = B.pin_kb514_for_conversation(o0["conversation_id"], root / "c"); B.knowledge_for_snapshot(snap)
        RF_TABLE["by_dataset"][ns.man["dataset_id"]] = ns.table
    reset(allow_bpc=True, allow_once=True); seen.clear()
    return root, rt, seen, ns, snap, kbv

def case_single_shot():
    root, rt, seen, ns, snap, kbv = _shared("rv_ss_", "t-ss")
    with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd), capture_tool(seen):
        o = rt.ask("解释 M01 口径", thread_id="t-ss", capability="knowledge", deadline_seconds=60); c = counts()
    uninstall()
    return {"turn": turn_summary(o), "tools": seen, "counts": c, "pass": o.get("action") == "knowledge" and o.get("error") is None and len(seen) == 1 and seen[0]["kb_version"] == snap.pin["kb"]["kb_version"] and not (seen[0]["degraded"] or seen[0]["error"]) and c["unexpected"] == []}

def case_mixed():
    root, rt, seen, ns, snap, kbv = _shared("rv_mx_", "t-mx")
    ROUTE.update({"enabled": True, "query": "解释 M01 口径"})
    try:
        with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd), capture_tool(seen):
            o = rt.ask("2018年6月经营概况，并解释 M01 口径", thread_id="t-mx", deadline_seconds=120); c = counts()
    finally: ROUTE["enabled"] = False
    uninstall()
    vers = sorted({s["kb_version"] for s in seen})
    return {"turn": turn_summary(o), "routed": (o.get("context") or {}).get("rule") if isinstance(o.get("context"), dict) else None, "tools": seen, "tool_versions": vers, "counts": c,
            "pass": (o.get("bundle") or {}).get("namespace") == "kb514" and len(seen) >= 1 and vers == [snap.pin["kb"]["kb_version"]] and not any(s["degraded"] or s["error"] for s in seen) and c["unexpected"] == []}

def case_supervisor():
    root, rt, seen, ns, snap, kbv = _shared("rv_sv_", "t-sv")
    ROUTE.update({"enabled": True, "query": "解释 M01 口径"})
    try:
        with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd), capture_tool(seen):
            o = rt.ask("解释 M01 口径", thread_id="t-sv", mode="supervisor", deadline_seconds=120); c = counts()
    finally: ROUTE["enabled"] = False
    uninstall()
    vers = sorted({s["kb_version"] for s in seen})
    return {"turn": turn_summary(o), "routed": (o.get("context") or {}).get("rule") if isinstance(o.get("context"), dict) else None, "tools": seen, "tool_versions": vers, "counts": c,
            "pass": (o.get("bundle") or {}).get("namespace") == "kb514" and len(seen) >= 1 and vers == [snap.pin["kb"]["kb_version"]] and not any(s["degraded"] or s["error"] for s in seen) and c["unexpected"] == []}

def case_unexpected():
    tbl, n, hist, kbv = legacy_rf_table(); RF_TABLE["by_dataset"].update(tbl)
    install(); reset(allow_bpc=False)
    root = Path(tempfile.mkdtemp(prefix="rv_neg_", dir=str(TMP)))
    rt = UR.UnifiedRuntime(root / "c", root / "r", dispatcher_capacity=2); seen = []
    with capture_tool(seen):
        o = rt.ask("解释 M01 口径", thread_id="t", capability="knowledge", deadline_seconds=60)
    c = counts(); uninstall()
    return {"turn": turn_summary(o), "tools": seen, "counts": c, "pass": c["unexpected"] == ["bounded_post_chat"] and c["bounded_post_chat"] == 1 and seen and seen[0]["kb_version"] == kbv and not seen[0]["degraded"]}

def case_combined():
    """Warm in-process: legacy → kb514 → identity mismatch → not-ready → RF error → empty → switch in-flight → restart → requested → cache namespaces."""
    res = {}
    tbl, n, hist, kbv = legacy_rf_table(); RF_TABLE["by_dataset"].update(tbl)
    install(); reset(allow_bpc=True)
    root = Path(tempfile.mkdtemp(prefix="rv_comb_", dir=str(TMP)))
    rt = UR.UnifiedRuntime(root / "c", root / "r", dispatcher_capacity=2); seen = []
    ns = KB._NS(root)
    try:
        with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd), capture_tool(seen):
            o_leg = rt.ask("解释 M01 口径", thread_id="t-leg", capability="knowledge", deadline_seconds=60)
            conv_l = o_leg["conversation_id"]; snap_l = B.resolve_turn_snapshot(conv_l, root / "c")
            kn_l = B.knowledge_for_snapshot(snap_l)
            o_kb0 = rt.ask("解释 M01 口径", thread_id="t-kb", capability="knowledge", deadline_seconds=60)
            conv_k = o_kb0["conversation_id"]; snap_k = B.pin_kb514_for_conversation(conv_k, root / "c"); kn_k = B.knowledge_for_snapshot(snap_k)
            RF_TABLE["by_dataset"][ns.man["dataset_id"]] = ns.table
            reset(allow_bpc=True); seen.clear()
            o_kb = rt.ask("解释 M01 口径", thread_id="t-kb", capability="knowledge", deadline_seconds=60)
            # requested=legacy must not change the pinned tuple
            o_kb2 = rt.ask("解释 M01 口径", thread_id="t-kb", capability="knowledge", deadline_seconds=60, requested="legacy")
            snap_k2 = B.resolve_turn_snapshot(conv_k, root / "c")
            res["requested_does_not_change_pin"] = {"ignored": o_kb2["bundle"]["requested_ignored"], "same_identity": snap_k2.identity == snap_k.identity, "same_pin_sha": o_kb2["bundle"]["pin_sha256"] == snap_k.pin_sha256,
                                                    "full_tuple_equal": snap_k2.pin == snap_k.pin, "ns": snap_k2.namespace}
            # cache isolation: legacy and kb514 objects are distinct and keyed per namespace
            res["cache_namespaces"] = {"legacy_obj_type": type(kn_l).__name__, "kb_obj_type": type(kn_k).__name__, "distinct": kn_l is not kn_k,
                                       "legacy_identity_ns": snap_l.identity.split(":")[0], "kb_identity_ns": snap_k.identity.split(":")[0],
                                       "cache_keys_ns": sorted({k.split(":")[0] for k in B._kn_cache["by_identity"].keys()})}
            # identity guard: (a) cache MISS with a foreign identity under the current turn must refuse; (b) cache HIT returns that identity's own object (observed)
            foreign_ident = "kb514:" + "00" * 32                                           # never loaded, not the current turn's identity
            B._kn_cache["by_identity"].pop(foreign_ident, None)
            B.TURN_SNAPSHOT.set(snap_k)
            try:
                try: SP._knowledge(foreign_ident); miss = {"refused": False}
                except Exception as e:  # noqa: BLE001
                    miss = {"refused": True, "code": getattr(e, "code", type(e).__name__)}
                try:
                    o_hit = SP._knowledge(snap_l.identity); hit = {"refused": False, "returned_type": type(o_hit).__name__, "returned_identity_ns": B.knowledge_identity(o_hit).split(":")[0]}
                except Exception as e:  # noqa: BLE001
                    hit = {"refused": True, "code": getattr(e, "code", type(e).__name__)}
            finally: B.TURN_SNAPSHOT.set(None)
            res["identity_guard"] = {"miss_foreign_identity": miss, "hit_foreign_identity": hit,
                                     "pass": miss.get("refused") is True and (hit.get("refused") or hit.get("returned_identity_ns") == "legacy")}
            res.pop("identity_mismatch", None)
            # not-ready namespace: pinned conv re-verify fails before any tool/model
            reset(allow_bpc=True); seen.clear()
        with mock.patch.object(B, "KB514_NAMESPACE_DIR", root / "empty_ns"), capture_tool(seen):
            o_nr = rt.ask("解释 M01 口径", thread_id="t-kb", capability="knowledge", deadline_seconds=60)
        res["not_ready"] = {"error": o_nr.get("error"), "error_code": o_nr.get("error_code"), "tool_calls": len(seen), "bpc": counts()["bounded_post_chat"], "queries": counts()["legacy_query"] + counts()["v2_query"]}
        res["not_ready"]["pass"] = o_nr.get("error") == "BUNDLE_NOT_READY" and len(seen) == 0 and res["not_ready"]["bpc"] == 0 and res["not_ready"]["queries"] == 0
        # RF transport error → honest degraded, no fake entries
        with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd), capture_tool(seen):
            reset(allow_bpc=True); seen.clear()
            good = RF_TABLE["by_dataset"].pop(ns.man["dataset_id"])
            def boom(): raise RuntimeError("RF_DOWN")
            with mock.patch.object(CKR, "make_client", boom), mock.patch.object(SCKR, "make_client", boom):
                B._kn_cache["by_identity"].pop(snap_k.identity, None)
                o_rf = rt.ask("解释 M01 口径", thread_id="t-kb", capability="knowledge", deadline_seconds=60)
            RF_TABLE["by_dataset"][ns.man["dataset_id"]] = good
            res["rf_error"] = {"turn": turn_summary(o_rf), "tools": seen[:1], "bpc": counts()["bounded_post_chat"],
                               "pass": bool(seen) and (seen[0]["degraded"] is True or seen[0]["error"]) and seen[0]["entries"] == 0 and (o_rf.get("error") is not None or turn_summary(o_rf)["answer_is_receipt"])}
            # empty result → honest empty (no fake entries), turn may still succeed with 0 entries
            reset(allow_bpc=True); seen.clear()
            class EmptyStub:
                def retrieve(self, **k): return []
            with mock.patch.object(CKR, "make_client", lambda: EmptyStub()), mock.patch.object(SCKR, "make_client", lambda: EmptyStub()):
                B._kn_cache["by_identity"].pop(snap_k.identity, None)
                o_empty = rt.ask("解释 M02 口径", thread_id="t-kb", capability="knowledge", deadline_seconds=60)
            res["empty_result"] = {"turn": turn_summary(o_empty), "tools": seen[:1], "pass": bool(seen) and seen[0]["entries"] == 0 and not turn_summary(o_empty)["answer_is_receipt"]}
            # switch in-flight + restart
            reset(allow_bpc=True); seen.clear()
            B._kn_cache["by_identity"].pop(snap_k.identity, None)
            out_if = {}
            real_ask = rt.ask
            def run_if(): out_if.update(real_ask("解释 M01 口径", thread_id="t-kb", capability="knowledge", deadline_seconds=60))
            th = threading.Thread(target=run_if); th.start()
            for _ in range(100):
                if seen: break
                time.sleep(0.02)
            try: sw = B.switch_conversation_bundle(conv_k, root / "c", "legacy", expected_pin_sha256=snap_k.pin_sha256, reason="rv_midflight")
            except Exception as e:  # noqa: BLE001
                sw = None; res["switch_error"] = str(e)[:120]
            th.join()
            res["in_flight_switch"] = {"turn": turn_summary(out_if), "tool_versions": [s["kb_version"] for s in seen], "next_ns": B.resolve_turn_snapshot(conv_k, root / "c").namespace,
                                       "pass": (out_if.get("bundle") or {}).get("namespace") == "kb514" and all(s["kb_version"] == snap_k.pin["kb"]["kb_version"] for s in seen) and B.resolve_turn_snapshot(conv_k, root / "c").namespace == "legacy"}
            rt2 = UR.UnifiedRuntime(root / "c", root / "r", dispatcher_capacity=2)
            conv_r, created = rt2.resolve_conversation("t-kb"); s_r = B.resolve_turn_snapshot(conv_r, root / "c")
            res["restart"] = {"same_conv": conv_r == conv_k, "created": created, "identity_restored": s_r.identity == B.resolve_turn_snapshot(conv_k, root / "c").identity}
        res["legacy_turn"] = turn_summary(o_leg); res["kb_turn"] = turn_summary(o_kb)
        res["pass"] = (o_leg.get("action") == "knowledge" and o_leg.get("error") is None and o_kb.get("action") == "knowledge" and o_kb.get("error") is None
                       and res["requested_does_not_change_pin"]["full_tuple_equal"] and res["cache_namespaces"]["distinct"] and res["identity_guard"]["pass"]
                       and res["not_ready"]["pass"] and res["rf_error"]["pass"] and res["empty_result"]["pass"] and res["in_flight_switch"]["pass"] and res["restart"]["identity_restored"])
        res["final_counts"] = counts()
    finally:
        uninstall()
    return res

CASES = {"legacy": case_legacy, "kb514": case_kb514, "concurrent": case_concurrent, "single_shot": case_single_shot, "mixed": case_mixed, "supervisor": case_supervisor,
         "unexpected": case_unexpected, "combined": case_combined}
if __name__ == "__main__":
    name, out = sys.argv[1], Path(sys.argv[2]); out.parent.mkdir(parents=True, exist_ok=True)
    r = CASES[name]()
    out.write_text(json.dumps(r, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print("CASE", name, "PASS" if r.get("pass") else "FAIL")
    sys.exit(0 if r.get("pass") else 1)
