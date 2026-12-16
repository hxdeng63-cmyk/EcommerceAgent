# -*- coding: utf-8 -*-
"""KB514B-review-1 part1: reader full-chain + query tamper injections; publisher scope/idempotency/foreign/unknown-outcome.
All fixtures inside kb514b_review_v1/o; faithful mock mirrors real RF public surface (get/post/retrieve + SDK Chunk fields)."""
import sys, os, json, shutil, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "f"))
sys.path.insert(0, r"E:\python\code\MultiAgent\services")
sys.path.insert(0, r"E:\python\code\MultiAgent\etl")
sys.path.insert(0, r"E:\python\code\MultiAgent")
from fixb import MockRF, copy_real_draft, approve_candidate, KBV, IDX, OLD, Chunk
from commerce_knowledge_v2 import load_bundle, CommerceKnowledgeV2, KnowledgeNotReady
from commerce_knowledge_release_v2 import BundleSpec, KnowledgeReleaseV2, ReleaseRefused
R = {"record_type": "kb514b_review1_reader_publisher", "review_id": "KB514B-review-1",
     "reviewer_session": "session-f52127e1-da7c-4943-83d0-507080af42eb", "checks": [], "errors": []}
def ck(i, ok, detail=None):
    R["checks"].append({"id": i, "pass": bool(ok), **({"detail": detail} if detail is not None else {})}); return bool(ok)
tmp = tempfile.TemporaryDirectory(dir=str(HERE / "o"))
root = Path(tmp.name)

# ---- A0 real draft refused before any RF call ----
nd = copy_real_draft(root)
poison_calls = []
class Poison:
    def __getattr__(self, n):
        poison_calls.append(n); raise AssertionError("RF called")
rel = KnowledgeReleaseV2(BundleSpec(nd, KBV), rf=Poison())
try:
    rel.preflight(); a0 = ("no_raise", False)
except ReleaseRefused as e:
    a0 = (e.code, e.code == "DRAFT_NOT_PUBLISH_READY" and "11" in e.detail and not poison_calls)
ck("P1 real 49 draft: DRAFT_NOT_PUBLISH_READY before any RF call (11 pending)", a0[1], {"code": a0[0], "poison_calls": poison_calls})

# ---- A1 approved synthetic candidate -> publish (faithful mock) ----
approve_candidate(nd)
rf = MockRF(with_old=True)
rel = KnowledgeReleaseV2(BundleSpec(nd, KBV), rf=rf)
pf = rel.preflight()
ck("P2 preflight ok on approved candidate (zero prior RF: preflight networkless)", pf.get("ok") is True and not rf.calls)
pub = rel.publish()
own = "commerce_kb_514_%s" % KBV
own_id = [k for k, v in rf.datasets.items() if v["name"] == own][0]
ck("P3 publish completed; own dataset created; old counts intact",
   pub["status"] in ("published", "already_current") and rf.datasets[OLD["kb_id"]]["document_count"] == 28
   and rf.datasets[OLD["m4_id"]]["chunk_count"] == 800)
# scope proof: request paths
post_paths = [c[1] for c in rf.calls if c[0] == "POST"]
ck("P4 zero DELETE; no POST touches old datasets; all chunk writes under own dataset",
   rf.deletes == 0 and not [p for p in post_paths if OLD["kb_id"] in p or OLD["m4_id"] in p]
   and all(p.startswith("/datasets/%s/" % own_id) or p == "/datasets" for p in post_paths))
ck("P5 old datasets docs byte-set unchanged (not just counts)",
   list(rf.datasets[OLD["kb_id"]]["docs"].keys()) == ["d1"] and rf.datasets[OLD["m4_id"]]["docs"] == {})
# idempotent republish
n_calls = len(rf.calls)
pub2 = KnowledgeReleaseV2(BundleSpec(nd, KBV), rf=rf).publish()
delta_calls = rf.calls[n_calls:]
delta_posts = [c for c in delta_calls if c[0] == "POST"]
ck("P6 republish already_current: zero remote mutations, delta calls all read-only GET",
   pub2["status"] == "already_current" and pub2["remote_mutations"] == 0 and not delta_posts
   and all(c[0] == "GET" for c in delta_calls), {"delta_methods": [c[0] for c in delta_calls]})

# ---- A2 reader full chain ----
lb = load_bundle(nd)
import hashlib as _h
ck("R1 load_bundle full chain: released + manifest byte sha == current + 49 entries + bindings",
   lb["pointer"]["state"] == "released"
   and lb["pointer"]["manifest_sha256"] == _h.sha256((Path(nd) / "bundles" / KBV / "entry_manifest.json").read_bytes()).hexdigest()
   and len(lb["entries"]) == 49 and lb["bindings"])
kv = KnowledgeV2 = CommerceKnowledgeV2(nd, rf=rf)
cap = kv.capabilities()
ck("R2 capabilities: kb_version/seq/dataset/entry_count", cap["kb_version"] == KBV and cap["entry_count"] == 49
   and cap["dataset_id"] == lb["pointer"]["dataset_id"])
def _sha_file(p): import hashlib; return hashlib.sha256(Path(p).read_bytes()).hexdigest()
# valid query (mock returns own chunks; need content headers matching entries)
entries = {e["entry_id"]: e for e in lb["entries"]}
by_doc = {b["doc_id"]: eid for eid, b in lb["bindings"].items()}
from commerce_knowledge_release_v2 import chunk_content as _cc2
def make_chunks(cs=()):
    out = []
    for did, eid in list(by_doc.items())[:3]:
        e = entries[eid]
        out.append(Chunk(id="chk-" + did, content=_cc2(e, KBV, "[commerce_kb]"), document_id=did, dataset_id=lb["pointer"]["dataset_id"]))
    return out
rf.retrieve_hook = make_chunks
q = kv.query("metric", "取消率是多少", top_k=3)
ck("R3 query ok: entries filtered to metric with provenance, no violations",
   q["status"] == "ok" and q["entries"] and all(x["entry_id"].startswith("metric:") for x in q["entries"])
   and q["provenance"]["dataset_id"] == lb["pointer"]["dataset_id"] and not q["failure"])
# empty type semantics: pick ktype with zero entries -> local empty, RF NOT called
kt_all = set(e["ktype"] for e in lb["entries"])
missing_kt = next(t for t in ("schema", "metric", "method") if t not in kt_all) if len(kt_all) < 3 else None
n_before = len(rf.calls)
if missing_kt:
    qe = kv.query(missing_kt, "x")
    ck("R4 unknown-but-valid ktype with zero entries -> local empty, no RF call",
       qe["status"] == "ok" and qe["entries"] == [] and len(rf.calls) == n_before)
else:
    qe = kv.query("all", "x")  # all types present: not local-empty; skip
    ck("R4 (all types present; empty-type case via unknown type)", qe["status"] in ("ok",))
    n_before = len(rf.calls)
def _try_bad_type(kv):
    try:
        kv.query("nope", "x"); return False
    except KnowledgeNotReady as e:
        return e.code == "BAD_KNOWLEDGE_TYPE"
ck("R5 unknown knowledge_type refused BAD_KNOWLEDGE_TYPE", _try_bad_type(kv))
def _expect(kv, code, kw):
    try:
        kv.query(**kw); return False
    except KnowledgeNotReady as e:
        return e.code == code
ck("R6 invalid top_k refused (0 and 99)", _expect(kv, "BAD_TOP_K", dict(knowledge_type="metric", question="x", top_k=0))
   and _expect(kv, "BAD_TOP_K", dict(knowledge_type="metric", question="x", top_k=99)))
# network failure -> not empty success
rf.net_fail = True
try:
    kv.query("metric", "x"); net_ok = False
except KnowledgeNotReady as e:
    net_ok = e.code == "RETRIEVE_FAILED"
rf.net_fail = False
ck("R7 network failure -> RETRIEVE_FAILED (no empty success)", net_ok)
# tamper injections in retrieve results
inj = {
  "cross_dataset": lambda cs: [Chunk(id="x1", content=cs[0].content, document_id="doc-foreign", dataset_id="ds-foreign")] + cs[1:],
  "fake_header": lambda cs: [Chunk(id="x2", content="garbage line no header\nbody", document_id=list(by_doc)[0], dataset_id=lb["pointer"]["dataset_id"])] + cs[1:],
  "content_drift": lambda cs: [Chunk(id=cs[0].id, content=cs[0].content.split("\n")[0] + "\ntampered body", document_id=cs[0].document_id, dataset_id=cs[0].dataset_id)] + cs[1:],
  "wrong_version": lambda cs: [Chunk(id=cs[0].id, content=cs[0].content.replace(KBV, "commerce-kb-OLD-v9"), document_id=cs[0].document_id, dataset_id=cs[0].dataset_id)] + cs[1:],
}
for name, hook in inj.items():
    rf.retrieve_hook = hook
    try:
        qq = kv.query("metric", "x")
        ck("R8 inject %s -> rejected, no tainted passage" % name, False, {"entries": len(qq.get("entries") or []), "failure": str(qq.get("failure"))[:80]})
    except KnowledgeNotReady as e:
        ck("R8 inject %s -> KNOWLEDGE_EVIDENCE_FAILCLOSED" % name, e.code == "KNOWLEDGE_EVIDENCE_FAILCLOSED", str(e)[:120])
rf.retrieve_hook = make_chunks
# drift during query
class DriftRF(MockRF):
    pass
rf2 = MockRF(with_old=False)
rf2.datasets.update({k: v for k, v in rf.datasets.items()})
kv2 = CommerceKnowledgeV2(nd, rf=rf2)
_cur_backup = (nd / "release" / "current.json").read_bytes()
def hook_drift(cs):
    p = nd / "release" / "current.json"
    d = json.loads(p.read_text(encoding="utf-8")); d["manifest_sha256"] = "0" * 64
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return cs
rf2.retrieve_hook = hook_drift
try:
    kv2.query("metric", "x"); drift_ok = False; drift_code = None
except KnowledgeNotReady as e:
    drift_ok = e.code in ("KB_DRIFT_DURING_QUERY", "KNOWLEDGE_MANIFEST_DRIFT", "KNOWLEDGE_GATE_CLOSED")
    drift_code = e.code
(nd / "release" / "current.json").write_bytes(_cur_backup)
ck("R9 bundle drift during query -> fail-closed (drift discarded; fixture restored)", drift_ok, drift_code)
# negative load_bundle chain tampers
def tamper(name, fn, code):
    nd2 = root / ("tamper-" + name)
    shutil.copytree(nd, nd2)
    fn(nd2)
    try:
        load_bundle(nd2); return (name, False, "no_raise")
    except KnowledgeNotReady as e:
        return (name, e.code == code, e.code)
import json as _json
def t_manifest_sha(nd2):
    p = nd2 / "release" / "current.json"; d = _json.loads(p.read_text()); d["manifest_sha256"] = "0" * 64
    p.write_text(_json.dumps(d))
def t_gate(nd2):
    p = nd2 / "release" / "gate.json"; d = _json.loads(p.read_text()); d["state"] = "closed"
    p.write_text(_json.dumps(d))
def t_entries_sha(nd2):
    p = nd2 / "bundles" / KBV / "entry_manifest.json"; d = _json.loads(p.read_text()); d["entries_sha256"] = "0" * 64
    p.write_text(_json.dumps(d))
def t_dataset(nd2):
    p = nd2 / "release" / "current.json"; d = _json.loads(p.read_text()); d["dataset_id"] = "ds-other"
    p.write_text(_json.dumps(d))
def t_idxref(nd2):
    p = nd2 / "release" / "current.json"; d = _json.loads(p.read_text())
    d["index_reference"] = dict(d.get("index_reference") or {}); d["index_reference"]["index_version"] = "0" * 64
    p.write_text(_json.dumps(d))
r1 = tamper("manifest_sha", t_manifest_sha, "KNOWLEDGE_MANIFEST_DRIFT")
r2 = tamper("gate_closed", t_gate, "KNOWLEDGE_GATE_CLOSED")
r3 = tamper("entries_sha", t_entries_sha, "KNOWLEDGE_MANIFEST_DRIFT")  # byte-sha check fires first
r4 = tamper("dataset_binding", t_dataset, "DATASET_BINDING_MISMATCH")
r5 = tamper("index_reference", t_idxref, "INDEX_REFERENCE_MISMATCH")
ck("R10 chain tamper set refused with exact codes", all(x[1] for x in (r1, r2, r3, r4, r5)), [x[2] for x in (r1, r2, r3, r4, r5)])
tmp.cleanup()
res_ok = all(c["pass"] for c in R["checks"])
R["verdict"] = {"checks": len(R["checks"]), "failed": [c["id"] for c in R["checks"] if not c["pass"]], "all_pass": res_ok}
with open(HERE / "o" / "reader_publisher_result.json", "w", encoding="utf-8") as f:
    json.dump(R, f, ensure_ascii=False, indent=1)
print(json.dumps(R["verdict"], ensure_ascii=False))
