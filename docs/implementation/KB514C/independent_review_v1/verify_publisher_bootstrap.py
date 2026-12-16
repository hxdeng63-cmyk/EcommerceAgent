# -*- coding: utf-8 -*-
"""KB514C-review-1 part2: publisher dataset bootstrap/state fixes + frozen protocol non-degradation."""
import sys, os, json, shutil, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "f"))
sys.path.insert(0, r"E:\python\code\MultiAgent\services"); sys.path.insert(0, r"E:\python\code\MultiAgent\etl"); sys.path.insert(0, r"E:\python\code\MultiAgent")
sys.path.insert(0, r"E:\python\code\MultiAgent\scripts\knowledge")
from fixc import MockRF, make_approval, KBV, IDX, DW, Chunk
def copy_live_candidate(root: Path) -> Path:
    src = Path(r"E:\python\code\MultiAgent\knowledge\generated\commerce_kb_514\bundles\commerce-kb-514-v1\candidate")
    nd = Path(root) / "commerce_kb_514"
    shutil.copytree(src, nd / "bundles" / KBV / "candidate")
    return nd
from commerce_knowledge_release_v2 import BundleSpec, KnowledgeReleaseV2, ReleaseRefused
from commerce_knowledge_v2 import load_bundle, verify_pin_strong, KnowledgeNotReady
import importlib
cli = importlib.import_module("kb514_publish")
R = {"record_type": "kb514c_publisher_bootstrap", "review_id": "KB514C-review-1",
     "reviewer_session": "session-f52127e1-da7c-4943-83d0-507080af42eb", "checks": [], "errors": []}
def ck(i, ok, detail=None):
    R["checks"].append({"id": i, "pass": bool(ok), **({"detail": detail} if detail is not None else {})}); return bool(ok)
tmp = tempfile.TemporaryDirectory(dir=str(HERE / "o")); root = Path(tmp.name)
OWN = "commerce_kb_514_%s" % KBV
# ---- A1 bootstrap: dataset_id null / released=false / publish_ready=true + approval -> publish creates dataset ----
nd = copy_live_candidate(root / "b1"); make_approval(nd)
rf = MockRF(with_old=True)          # 全新 own dataset：无预建 ID
rel = KnowledgeReleaseV2(BundleSpec(Path(nd), KBV), rf=rf)
pf = rel.preflight()
ck("A1 preflight accepts candidate with dataset_id=null/released=false (offline-verified + approval)",
   pf.get("ok") is True and pf.get("pending_regen") == 0)
pub = rel.publish()
own_entries = [(k, v) for k, v in rf.datasets.items() if v["name"] == OWN]
ck("A2 ensure_dataset CREATED the unique dataset (bootstrap, no prebuilt id), 53 docs, zero deletes",
   len(own_entries) == 1 and own_entries[0][1]["document_count"] == 53 and rf.deletes == 0,
   {"own": [(k, v["name"], v["document_count"]) for k, v in rf.datasets.items()], "pub": pub.get("status")})
real_id = own_entries[0][0]
cur = json.loads((Path(nd) / "release" / "current.json").read_text(encoding="utf-8"))
man = json.loads((Path(nd) / "bundles" / KBV / "entry_manifest.json").read_text(encoding="utf-8"))
ck("A3 promoted manifest + current bind the REAL returned dataset_id and released=true",
   cur["dataset_id"] == real_id and man["dataset_id"] == real_id
   and cur["state"] == "released" and cur["gate"] == "open"
   and man["released"] is True and man["publish_ready"] is True)
lb = load_bundle(Path(nd))
ck("A4 reader accepts promoted namespace (released, 53 entries)", lb["pointer"]["state"] == "released" and len(lb["entries"]) == 53)
# strong pin on real published namespace
SV = cli.strong_verify(Path(nd))
GOOD = {"namespace": "kb514", "dw": dict(DW),
        "kb": {"kb_version": KBV, "release_seq": lb["pointer"]["release_seq"], "manifest_sha256": lb["pointer"]["manifest_sha256"]},
        "index": {"index_version": IDX["index_version"], "corpus_version": IDX["corpus_version"], "dataset_id": IDX["dataset_id"]}}
t = SV(json.loads(json.dumps(GOOD)))
ck("A5 strong pin tuple verify passes on the real published namespace (frozen protocol intact)", isinstance(t, dict) and t["kb"]["manifest_sha256"] == GOOD["kb"]["manifest_sha256"])
# ---- A2 explicit WRONG candidate dataset_id -> refused BEFORE doc/chunk writes ----
nd2 = copy_live_candidate(root / "b2")
cand = json.loads((Path(nd2) / "bundles" / KBV / "candidate" / "entry_manifest.json").read_text(encoding="utf-8"))
cand["dataset_id"] = "ds-wrong-explicit"; cand["dataset_name"] = OWN
(Path(nd2) / "bundles" / KBV / "candidate" / "entry_manifest.json").write_bytes(json.dumps(cand, ensure_ascii=False, indent=1).encode() + b"\n")
make_approval(nd2)  # approval binds the (wrong-ID) approved manifest; mismatch must still be caught at publish
rf2 = MockRF(with_old=True)
try:
    KnowledgeReleaseV2(BundleSpec(Path(nd2), KBV), rf=rf2).publish(); w = ("accepted", False, None)
except ReleaseRefused as e:
    doc_chunk_posts = [c for c in rf2.calls if c[0] == "POST" and ("/documents" in c[1] or "/chunks" in c[1])]
    w = (e.code, e.code == "CANDIDATE_DATASET_ID_MISMATCH" and not doc_chunk_posts, {"code": e.code, "doc_chunk_posts": len(doc_chunk_posts)})
ck("A6 explicit wrong candidate dataset_id refused BEFORE any doc/chunk write", w[1], w[2])
# ---- A3 candidate self-claims released=true -> refused (approval chain) ----
nd3 = copy_live_candidate(root / "b3"); make_approval(nd3)
cand3 = json.loads((Path(nd3) / "bundles" / KBV / "candidate" / "entry_manifest.json").read_text(encoding="utf-8"))
cand3["released"] = True
(Path(nd3) / "bundles" / KBV / "candidate" / "entry_manifest.json").write_bytes(json.dumps(cand3, ensure_ascii=False, indent=1).encode() + b"\n")
rf3 = MockRF(with_old=False)
try:
    KnowledgeReleaseV2(BundleSpec(Path(nd3), KBV), rf=rf3).publish(); r3 = ("accepted", False)
except ReleaseRefused as e:
    r3 = (e.code, e.code == "CANDIDATE_ALREADY_RELEASED")
ck("A7 candidate self-claims released=true -> CANDIDATE_ALREADY_RELEASED (self-claim is not approval)", r3[1], r3[0])
# ---- A4 no approval -> APPROVAL_MISSING zero RF ----
nd4 = copy_live_candidate(root / "b4")  # no make_approval
poison_calls = []
class Poison:
    def __getattr__(self, n): poison_calls.append(n); raise AssertionError("RF called")
try:
    KnowledgeReleaseV2(BundleSpec(Path(nd4), KBV), rf=Poison()).publish(); r4 = ("accepted", False)
except ReleaseRefused as e:
    r4 = (e.code == "APPROVAL_MISSING" and not poison_calls, e.code)
ck("A8 no approval -> APPROVAL_MISSING zero RF", r4[0], r4[1])
# ---- A5 same-name dataset reuse, no duplicate ----
rf5 = MockRF(with_old=False)
rf5.post("/datasets", json={"name": OWN, "parse_type": 1, "parser_id": "naive", "permission": "me"})
n0 = len(rf5.datasets)
KnowledgeReleaseV2(BundleSpec(Path(nd), KBV), rf=rf5).publish()
ck("A9 same-name existing dataset reused (no duplicate created)", len(rf5.datasets) == n0
   and [k for k, v in rf5.datasets.items() if v["name"] == OWN] == [real_id])
# ---- A6 frozen protocol non-degradation: authority tamper on repo copy refused; rollback CAS quick ----
REPO = Path(r"E:\python\code\MultiAgent")
import copy as _copy
rp = root / "repo"; rp.mkdir()
MC07C = REPO / "docs/implementation/runtime/MC-07C_root_adoption.json"
(rp / "docs/implementation/runtime").mkdir(parents=True)
shutil.copyfile(MC07C, rp / "docs/implementation/runtime/MC-07C_root_adoption.json")
t = (rp / "docs/implementation/runtime/MC-07C_root_adoption.json").read_text(encoding="utf-8").replace('"MC-07C"', '"MC-07C-x"')
(rp / "docs/implementation/runtime/MC-07C_root_adoption.json").write_text(t, encoding="utf-8")
try:
    load_bundle(Path(nd), repo=rp); a10 = ("accepted", False)
except KnowledgeNotReady as e:
    a10 = (e.code, e.code.startswith("AUTHORITY"))
ck("A10 authority byte-drift still refused on r3 publisher-era code (protocol not degraded)", a10[1], a10[0])
try:
    KnowledgeReleaseV2(BundleSpec(Path(nd), KBV), rf=rf).rollback(to_release_seq=1, expected_current_seq=99); a11 = ("no_raise", False)
except ReleaseRefused as e:
    a11 = (e.code, e.code in ("ROLLBACK_CAS_FAILED", "ROLLBACK_TARGET_INVALID"))
ck("A11 rollback CAS guard intact", a11[1], a11[0])
tmp.cleanup()
res_ok = all(c["pass"] for c in R["checks"])
R["verdict"] = {"checks": len(R["checks"]), "failed": [c["id"] for c in R["checks"] if not c["pass"]], "all_pass": res_ok}
with open(HERE / "o" / "publisher_result.json", "w", encoding="utf-8") as f:
    json.dump(R, f, ensure_ascii=False, indent=1)
print(json.dumps(R["verdict"], ensure_ascii=False))
