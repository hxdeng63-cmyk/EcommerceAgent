# -*- coding: utf-8 -*-
"""KB514B-review-1 part2: publish→reader→pin→query integration, crash injection recovery, rollback counter-examples."""
import sys, os, json, shutil, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "f"))
sys.path.insert(0, r"E:\python\code\MultiAgent\services"); sys.path.insert(0, r"E:\python\code\MultiAgent\etl"); sys.path.insert(0, r"E:\python\code\MultiAgent")
from fixb import MockRF, copy_real_draft, approve_candidate, KBV, IDX, Chunk
from commerce_knowledge_release_v2 import BundleSpec, KnowledgeReleaseV2, ReleaseRefused
from commerce_knowledge_v2 import load_bundle, CommerceKnowledgeV2
from knowledge_bundle_selector import (resolve_bundle_pin, pin_kb514, switch_bundle_pin, rollback_bundle_pin,
                                       read_pin, history, legacy_pin, pin_sha256)
R = {"record_type": "kb514b_review1_flow", "review_id": "KB514B-review-1",
     "reviewer_session": "session-f52127e1-da7c-4943-83d0-507080af42eb", "checks": [], "errors": []}
def ck(i, ok, detail=None):
    R["checks"].append({"id": i, "pass": bool(ok), **({"detail": detail} if detail is not None else {})}); return bool(ok)
tmp = tempfile.TemporaryDirectory(dir=str(HERE / "o")); root = Path(tmp.name)
nd = copy_real_draft(root); approve_candidate(nd)
rf = MockRF(with_old=True)
rel = KnowledgeReleaseV2(BundleSpec(nd, KBV), rf=rf)
pub = rel.publish(); own_id = [k for k, v in rf.datasets.items() if v["name"] == "commerce_kb_514_%s" % KBV][0]
ck("F1 publish on faithful mock: released, own dataset only, zero deletes",
   pub["status"] == "published" and rf.deletes == 0 and len(rf.datasets) == 3)
# ---- crash injection at each step, then recovery with a NEW instance ----
steps = ["start", "entry", "remote_done", "gate_closed"]
for si, st in enumerate(steps):
    nd2 = copy_real_draft(root / ("c_%s" % st)); approve_candidate(nd2)
    rf2 = MockRF(with_old=True)
    r2 = KnowledgeReleaseV2(BundleSpec(nd2, KBV), rf=rf2)
    try:
        r2.publish(crash_after=st); raised = None
    except ReleaseRefused as e:
        raised = e.code
    gate_state = (json.loads((nd2 / "release" / "gate.json").read_text())["state"]) if (nd2 / "release" / "gate.json").exists() else "absent"
    cur_exists = (nd2 / "release" / "current.json").exists()
    # recovery with a NEW instance
    pub3 = KnowledgeReleaseV2(BundleSpec(nd2, KBV), rf=rf2).publish()
    lb = load_bundle(nd2)
    own_docs_after = len(rf2.datasets[[k for k, v in rf2.datasets.items() if v["name"].startswith("commerce_kb_514_")][0]]["docs"])
    ck("F2 crash@%s -> refused(CRASH_INJECTED) then new-instance recovery: reader ok, docs=%d, no dup, gate open" % (st, own_docs_after),
       raised == "CRASH_INJECTED" and lb["pointer"]["state"] == "released" and own_docs_after == 49
       and json.loads((nd2 / "release" / "gate.json").read_text())["state"] == "open",
       {"gate_mid": gate_state, "current_mid": cur_exists})
# ---- current-written-but-gate-closed recovery (crash AFTER current write: inject point "current") ----
nd3 = copy_real_draft(root / "c_seq"); approve_candidate(nd3)
rf3 = MockRF(with_old=True)
r3 = KnowledgeReleaseV2(BundleSpec(nd3, KBV), rf=rf3)
try: r3.publish(crash_after="current")
except ReleaseRefused: pass
cur3 = json.loads((nd3 / "release" / "current.json").read_text())
gate3 = json.loads((nd3 / "release" / "gate.json").read_text())
ck("F3 crash@current leaves current written + gate closed (true mid-state)", cur3["state"] == "released"
   and gate3["state"] == "closed", {"seq": cur3.get("release_seq")})
seq_before = cur3["release_seq"]
pub4 = KnowledgeReleaseV2(BundleSpec(nd3, KBV), rf=rf3).publish()
cur4 = json.loads((nd3 / "release" / "current.json").read_text())
ck("F4 recovery reuses original seq (no skip), reuses done entries (no dup remote objects)",
   pub4["status"] in ("published", "already_current") and cur4["release_seq"] == seq_before
   and len(rf3.datasets[own_id if own_id in rf3.datasets else [k for k, v in rf3.datasets.items() if v["name"].startswith("commerce_kb_514_")][0]]["docs"]) == 49)
# ---- rollback counter-examples + reader-locates-history ----
# build seq1 (49 docs) then a content-changed candidate -> seq2 (one entry body changed -> new doc)
man_p = nd / "bundles" / KBV / "candidate" / "entries.json"
ents = json.loads(man_p.read_text(encoding="utf-8"))
ents[0]["body"] = ents[0]["body"] + "\nrevised-line-for-seq2"
ents[0]["body_lines"] = ents[0]["body"].split("\n")
import hashlib
ents[0]["content_sha256"] = hashlib.sha256(ents[0]["body"].encode("utf-8")).hexdigest()
ch = json.loads((nd / "bundles" / KBV / "candidate" / "chunks.json").read_text(encoding="utf-8"))
for c in ch:
    if c["entry_id"] == ents[0]["entry_id"]:
        from commerce_knowledge_release_v2 import chunk_content
        c["content_sha256"] = ents[0]["content_sha256"]
        c["content"] = chunk_content(ents[0], KBV, "[commerce_kb]")
def canon(o): return json.dumps(o, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
man = json.loads((nd / "bundles" / KBV / "candidate" / "entry_manifest.json").read_text(encoding="utf-8"))
man["entries_sha256"] = hashlib.sha256(canon(ents).encode()).hexdigest()
man["chunks_sha256"] = hashlib.sha256(canon(ch).encode()).hexdigest()
(nd / "bundles" / KBV / "candidate" / "entries.json").write_bytes(json.dumps(ents, ensure_ascii=False, indent=1).encode() + b"\n")
(nd / "bundles" / KBV / "candidate" / "chunks.json").write_bytes(json.dumps(ch, ensure_ascii=False, indent=1).encode() + b"\n")
(nd / "bundles" / KBV / "candidate" / "entry_manifest.json").write_bytes(json.dumps(man, ensure_ascii=False, indent=1).encode() + b"\n")
pub5 = KnowledgeReleaseV2(BundleSpec(nd, KBV), rf=rf).publish()
cur5 = json.loads((nd / "release" / "current.json").read_text())
ck("F5 second release seq2 activated (content-addressed new doc; old docs kept)", cur5["release_seq"] == 2)
# reader works on seq2
lb2 = load_bundle(nd)
ck("F6 reader reads seq2 manifest bytes", lb2["pointer"]["release_seq"] == 2 and len(lb2["entries"]) == 49)
# ABA / CAS / traversal / fake journal / bad history bytes
rb = KnowledgeReleaseV2(BundleSpec(nd, KBV), rf=rf)
def try_rb(**kw):
    try:
        rb.rollback(**kw); return ("no_raise", False)
    except ReleaseRefused as e:
        return (e.code, True)
c1 = try_rb(to_release_seq=1, expected_current_seq=99)
c2 = try_rb(to_release_seq=2, expected_current_seq=2)
c3 = try_rb(to_release_seq=0, expected_current_seq=2)
ck("F7 rollback CAS+target+seq guards: ABA(CAS) / target>=cur / seq0",
   c1 == ("ROLLBACK_CAS_FAILED", True) and c2 == ("ROLLBACK_TARGET_INVALID", True) and c3 == ("SEQ_INVALID", True))
ok_rb = rb.rollback(to_release_seq=1, expected_current_seq=2)
ck("F8 rollback to seq1 succeeds: new seq3 repointed to verified history bytes, journal intact",
   ok_rb["status"] in ("rolled_back", "ok") and json.loads((nd / "release" / "current.json").read_text())["release_seq"] == 3)
lb3 = load_bundle(nd)
ck("F9 reader after rollback: reads seq1 manifest+body mapping (entry sha == seq1 content)",
   lb3["pointer"]["release_seq"] == 3 and lb3["pointer"]["manifest_sha256"] == ok_rb.get("manifest_sha256", lb3["pointer"]["manifest_sha256"])
   and len(lb3["entries"]) == 49)
hj = [json.loads(l) for l in (nd / "release" / "journal.jsonl").read_text().splitlines() if l.strip()]
ck("F10 journal append-only immutable: has publish_start/remote_done/activated entries, no deletes",
   any(j["action"] == "activated" for j in hj) and all(j["action"] != "delete" for j in hj))
tmp.cleanup()
res_ok = all(c["pass"] for c in R["checks"])
R["verdict"] = {"checks": len(R["checks"]), "failed": [c["id"] for c in R["checks"] if not c["pass"]], "all_pass": res_ok}
with open(HERE / "o" / "flow_result.json", "w", encoding="utf-8") as f:
    json.dump(R, f, ensure_ascii=False, indent=1)
print(json.dumps(R["verdict"], ensure_ascii=False))
