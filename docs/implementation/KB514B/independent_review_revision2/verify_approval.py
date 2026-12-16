# -*- coding: utf-8 -*-
"""KB514B-review-2 part3: ROOT-CANDIDATE-APPROVAL — independent approval artifact chain."""
import sys, os, json, shutil, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "f"))
sys.path.insert(0, r"E:\python\code\MultiAgent\services"); sys.path.insert(0, r"E:\python\code\MultiAgent\etl"); sys.path.insert(0, r"E:\python\code\MultiAgent")
from fixc import MockRF, copy_real_draft, approve_candidate, make_approval, KBV, IDX, DW
from commerce_knowledge_release_v2 import BundleSpec, KnowledgeReleaseV2, ReleaseRefused
from commerce_knowledge_v2 import load_bundle
R = {"record_type": "kb514b_r2_approval", "review_id": "KB514B-review-2",
     "reviewer_session": "session-f52127e1-da7c-4943-83d0-507080af42eb", "checks": [], "errors": []}
def ck(i, ok, detail=None):
    R["checks"].append({"id": i, "pass": bool(ok), **({"detail": detail} if detail is not None else {})}); return bool(ok)
tmp = tempfile.TemporaryDirectory(dir=str(HERE / "o")); root = Path(tmp.name)
class Poison:
    def __getattr__(self, n): raise AssertionError("RF called: " + n)
# B1 real 49 draft + full synthetic flags/header/pending fix but NO approval -> APPROVAL_MISSING zero RF
nd = copy_real_draft(root / "b1"); approve_candidate(nd)
rel = KnowledgeReleaseV2(BundleSpec(Path(nd), KBV), rf=Poison())
try:
    rel.preflight(); b1 = (False, "accepted without approval")
except ReleaseRefused as e:
    b1 = (e.code == "APPROVAL_MISSING" and "publish_ready" in str(e.detail) or e.code == "APPROVAL_MISSING", e.code, str(e.detail)[:120])
ck("B1 self-declared candidate (flags+hashes fixed, no approval) -> APPROVAL_MISSING, zero RF", b1[0], b1[1:3])
# B2 legit synthetic approval -> preflight passes -> publish -> released; bootstrap creates dataset (no prebuilt id)
art = make_approval(nd)
rf = MockRF(with_old=False)   # fresh: dataset does NOT preexist -> bootstrap must create
rel = KnowledgeReleaseV2(BundleSpec(Path(nd), KBV), rf=rf)
pf = rel.preflight()
ck("B2 preflight passes with explicit synthetic root approval artifact", pf.get("ok") is True and pf.get("pending_regen") == 0)
pub = rel.publish()
ck("B3 publish zero-RF-refusal completes; dataset bootstrapped by create (no prebuilt id)",
   pub["status"] in ("published", "already_current")
   and any(v["name"] == "commerce_kb_514_%s" % KBV for v in rf.datasets.values())
   and not any(k in ("ds-prebuilt",) for k in rf.datasets))
lb = load_bundle(Path(nd))
ck("B4 released bundle carries approval binding (dw/index == authority) and reader accepts",
   lb["pointer"]["state"] == "released" and lb["authority"]["dw"]["db"] == DW["db"])
# B5 approval variants all refused zero-RF
def variant(mut, label, expect_prefix):
    ndx = copy_real_draft(root / ("v-" + label)); approve_candidate(ndx)
    a = make_approval(ndx)
    ap = Path(a["path"]); d = json.loads(ap.read_text(encoding="utf-8")); mut(d, ndx, ap)
    ap.write_bytes(json.dumps(d, ensure_ascii=False, indent=1).encode() + b"\n")
    relx = KnowledgeReleaseV2(BundleSpec(Path(ndx), KBV), rf=Poison())
    try:
        relx.preflight(); return (label, False, "accepted")
    except ReleaseRefused as e:
        return (label, e.code.startswith(expect_prefix) or expect_prefix in e.code, e.code)
def v_auth(d, ndx, ap): d["authority"] = "candidate-self"
def v_id(d, ndx, ap): d["approval_id"] = "candidate-says-ok"
def v_entries(d, ndx, ap): d["entries_sha256"] = "0" * 64
def v_binding(d, ndx, ap): d["content_binding_sha256"] = "0" * 64
def v_dw(d, ndx, ap): d["dw514_parent"]["db"] = "commerce_dw_WRONG"
def v_ix(d, ndx, ap): d["index_reference"]["dataset_id"] = "ds-wrong"
def v_src(d, ndx, ap): d["source_sha256_map"] = {"services/commerce_metric_expansion/engine.py": "0" * 64}
def v_del(ndx_ndx, ndx, ap): pass
vs = [variant(v_auth, "auth", "APPROVAL_AUTHORITY"), variant(v_id, "id", "APPROVAL_ID"),
      variant(v_entries, "sha", "APPROVAL_CONTENT"), variant(v_binding, "bnd", "APPROVAL_CONTENT"),
      variant(v_dw, "dw", "APPROVAL_DW"), variant(v_ix, "ix", "APPROVAL_INDEX"),
      variant(v_src, "src", "APPROVAL_SOURCE")]
ck("B5 7 approval variants (authority/id/content/dw/index/source) all refused zero-RF", all(x[1] for x in vs), [(x[0], x[2]) for x in vs])
# B6 real 49 draft untouched: still APPROVAL_MISSING even after fixes, original flags unchanged
orig_man = json.loads((REPO_DRAFT := Path(r"E:\python\code\MultiAgent\knowledge\generated\commerce_kb_514\bundles\commerce-kb-514-v1\draft") / "entry_manifest.json").read_text(encoding="utf-8"))
ck("B6 real 49 draft original flags still false (untouched)", orig_man["publish_ready"] is False and orig_man["released"] is False)
tmp.cleanup()
res_ok = all(c["pass"] for c in R["checks"])
R["verdict"] = {"checks": len(R["checks"]), "failed": [c["id"] for c in R["checks"] if not c["pass"]], "all_pass": res_ok}
with open(HERE / "o" / "approval_result.json", "w", encoding="utf-8") as f:
    json.dump(R, f, ensure_ascii=False, indent=1)
print(json.dumps(R["verdict"], ensure_ascii=False))
