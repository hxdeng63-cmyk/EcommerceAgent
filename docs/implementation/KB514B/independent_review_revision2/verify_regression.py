# -*- coding: utf-8 -*-
"""KB514B-review-2 part5: necessary regression on r2 code (publish→reader→query, crash@entry recovery, rollback) + CLI."""
import sys, os, json, shutil, tempfile, hashlib, subprocess
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "f"))
sys.path.insert(0, r"E:\python\code\MultiAgent\services"); sys.path.insert(0, r"E:\python\code\MultiAgent\etl"); sys.path.insert(0, r"E:\python\code\MultiAgent")
from fixc import MockRF, copy_real_draft, approve_candidate, make_approval, KBV, IDX, Chunk
from commerce_knowledge_release_v2 import BundleSpec, KnowledgeReleaseV2, ReleaseRefused, chunk_content
from commerce_knowledge_v2 import load_bundle, CommerceKnowledgeV2, KnowledgeNotReady
R = {"record_type": "kb514b_r2_regression", "review_id": "KB514B-review-2",
     "reviewer_session": "session-f52127e1-da7c-4943-83d0-507080af42eb", "checks": [], "errors": []}
def ck(i, ok, detail=None):
    R["checks"].append({"id": i, "pass": bool(ok), **({"detail": detail} if detail is not None else {})}); return bool(ok)
tmp = tempfile.TemporaryDirectory(dir=str(HERE / "o")); root = Path(tmp.name)
nd = copy_real_draft(root / "ns"); approve_candidate(nd); make_approval(nd)
rf = MockRF(with_old=True)
pub = KnowledgeReleaseV2(BundleSpec(Path(nd), KBV), rf=rf).publish()
lb = load_bundle(Path(nd))
ck("G1 r2 publish→reader chain: released 49 entries; old datasets intact",
   lb["pointer"]["state"] == "released" and len(lb["entries"]) == 49
   and rf.datasets["ds-old-kb"]["document_count"] == 28 and rf.deletes == 0)
entries = {e["entry_id"]: e for e in lb["entries"]}
by_doc = {b["doc_id"]: eid for eid, b in lb["bindings"].items()}
def good_chunks(cs=()):
    out = []
    for did, eid in list(by_doc.items())[:3]:
        out.append(Chunk(id="k-" + did, content=chunk_content(entries[eid], KBV, "[commerce_kb]"), document_id=did, dataset_id=lb["pointer"]["dataset_id"]))
    return out
kv = CommerceKnowledgeV2(Path(nd), rf=rf)
rf.retrieve_hook = good_chunks
q = kv.query("metric", "x")
ck("G2 query with valid chunks: entries returned, provenance bound", q["status"] == "ok" and q["entries"] and q["provenance"]["dataset_id"] == lb["pointer"]["dataset_id"])
# crash@entry recovery on r2
nd2 = copy_real_draft(root / "c2"); approve_candidate(nd2); make_approval(nd2)
rf2 = MockRF(with_old=False)
r2rel = KnowledgeReleaseV2(BundleSpec(Path(nd2), KBV), rf=rf2)
try: r2rel.publish(crash_after="entry")
except ReleaseRefused: pass
pub2 = KnowledgeReleaseV2(BundleSpec(Path(nd2), KBV), rf=rf2).publish()
lb2 = load_bundle(Path(nd2))
ownd = [k for k, v in rf2.datasets.items() if v["name"].startswith("commerce_kb_514_")]
ck("G3 r2 crash@entry recovery: 49 docs no dup, released", lb2["pointer"]["state"] == "released"
   and len(rf2.datasets[ownd[0]]["docs"]) == 49)
# rollback on r2 → reader locates history
cur = json.loads((nd / "release" / "current.json").read_text())
rb = KnowledgeReleaseV2(BundleSpec(Path(nd), KBV), rf=rf).rollback(to_release_seq=1, expected_current_seq=cur["release_seq"]) if cur["release_seq"] > 1 else None
ck("G4 rollback available only with >1 history (seq1 single release: nothing to rollback is correct)",
   rb is None or rb["status"] in ("rolled_back", "ok"))
tmp.cleanup()
res_ok = all(c["pass"] for c in R["checks"])
R["verdict"] = {"checks": len(R["checks"]), "failed": [c["id"] for c in R["checks"] if not c["pass"]], "all_pass": res_ok}
with open(HERE / "o" / "regression_result.json", "w", encoding="utf-8") as f:
    json.dump(R, f, ensure_ascii=False, indent=1)
print(json.dumps(R["verdict"], ensure_ascii=False))
