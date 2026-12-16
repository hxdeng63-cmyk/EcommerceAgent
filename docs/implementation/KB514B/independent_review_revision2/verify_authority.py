# -*- coding: utf-8 -*-
"""KB514B-review-2 part2: ROOT-LIVE-SOURCE — reader independent authority vs fixed trusted bytes.
Repo copy lives under reviewer o/ (bytes copied read-only from E; tampering only on the copy)."""
import sys, os, json, shutil, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "f"))
sys.path.insert(0, r"E:\python\code\MultiAgent\services"); sys.path.insert(0, r"E:\python\code\MultiAgent\etl"); sys.path.insert(0, r"E:\python\code\MultiAgent")
from fixc import MockRF, copy_real_draft, approve_candidate, make_approval, KBV, IDX, DW
from commerce_knowledge_release_v2 import BundleSpec, KnowledgeReleaseV2
from commerce_knowledge_v2 import load_bundle, load_authority, CommerceKnowledgeV2, KnowledgeNotReady
R = {"record_type": "kb514b_r2_authority", "review_id": "KB514B-review-2",
     "reviewer_session": "session-f52127e1-da7c-4943-83d0-507080af42eb", "checks": [], "errors": []}
def ck(i, ok, detail=None):
    R["checks"].append({"id": i, "pass": bool(ok), **({"detail": detail} if detail is not None else {})}); return bool(ok)
tmp = tempfile.TemporaryDirectory(dir=str(HERE / "o")); root = Path(tmp.name)
# build a repo copy with the files load_authority touches
REPO = Path(r"E:\python\code\MultiAgent")
rp = root / "repo"; rp.mkdir(parents=True)
MC07C = "docs/implementation/runtime/MC-07C_root_adoption.json"
import json as _json
adopt = _json.loads((REPO / MC07C).read_text(encoding="utf-8"))
need = [MC07C, "config/metrics/commerce_metric_registry20_v1.json"] + list((adopt.get("source_sha256_map") or {}).keys())
pm = _json.loads((REPO / "config/metrics/commerce_metric_registry20_v1.json").read_text(encoding="utf-8"))["root_adopted"]["parent_514"]["manifest_path"]
need += [pm, "docs/implementation/DV-02/revision2/ddl_sidecar/ddl_plan_514423729791.json",
         "knowledge/generated/m4/release/index_pointer.json",
         "knowledge/generated/m4/release/manifests/index__b80e9cc0.json",
         "knowledge/generated/m4/release/binding/index__b80e9cc0.binding.json"]
for rel in need:
    dst = rp / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    if (REPO / rel).is_file(): shutil.copyfile(REPO / rel, dst)
# published namespace bound to this repo copy
nd = copy_real_draft(root / "ns"); approve_candidate(nd); make_approval(nd)
rf = MockRF(with_old=False)
KnowledgeReleaseV2(BundleSpec(Path(nd), KBV), rf=rf).publish()
lb_ok = load_bundle(Path(nd), repo=rp)
ck("A1 baseline: load_bundle with repo-copy authority passes (all trusted bytes match)", lb_ok["pointer"]["state"] == "released")
ck("A2 load_authority returns dw+index identical to signed constants",
   lb_ok["authority"]["dw"]["db"] == DW["db"] and lb_ok["authority"]["dw"]["parent_manifest_sha256"] == DW["parent_manifest_sha256"]
   and lb_ok["authority"]["index"]["index_version"] == IDX["index_version"] and lb_ok["authority"]["index"]["dataset_id"] == IDX["dataset_id"])
def _lp(p): return "\\\\?\\" + str(p)
def fresh_repo(tag):
    dst = root / ("repo-" + tag); shutil.copytree(_lp(rp), _lp(dst)); return dst
def drift_and_expect(mutate, expect_prefix, label):
    rc = fresh_repo(label.replace(" ", "_"))
    mutate(rc)
    try:
        load_bundle(Path(nd), repo=rc); return (label, False, "accepted")
    except KnowledgeNotReady as e:
        shutil.rmtree(rc, ignore_errors=True); return (label, e.code.startswith(expect_prefix), e.code)
# authority byte drifts (on repo copy only)
def m_adoption(r):
    p = r / MC07C; t = p.read_text(encoding="utf-8"); p.write_text(t.replace('"MC-07C"', '"MC-07C-tampered"'), encoding="utf-8")
def m_registry(r):
    p = r / "config/metrics/commerce_metric_registry20_v1.json"; t = p.read_text(encoding="utf-8")
    p.write_text(t.replace('"v20"', '"v20-tampered"'), encoding="utf-8")
def m_parent(r):
    p = r / pm; t = p.read_text(encoding="utf-8"); p.write_text(t.replace('"round"', '"roundX"'), encoding="utf-8")
def m_pointer(r):
    p = r / "knowledge/generated/m4/release/index_pointer.json"; d = _json.loads(p.read_text()); d["index_version"] = "f" * 64
    p.write_text(_json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
def m_binding(r):
    p = r / "knowledge/generated/m4/release/binding/index__b80e9cc0.binding.json"; d = _json.loads(p.read_text())
    d["ragflow_dataset_id"] = "ffffffffffffffffffffffffffffffff"; p.write_text(_json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
tests = [("adopt", m_adoption, "AUTHORITY_ADOPTION"), ("reg", m_registry, "AUTHORITY_SOURCE"),
         ("par", m_parent, "AUTHORITY_PARENT"), ("ptr", m_pointer, "AUTHORITY_INDEX"),
         ("bnd", m_binding, "AUTHORITY_BINDING")]
for label, fn, pref in tests:
    r = drift_and_expect(fn, pref, label)
    ck("A3 %s drift -> %s* refused" % (label, pref), r[1], r[2])
# ---- bundle-side wrong authority values with self-consistent files (isolated ns copy, REAL repo) ----
nd2 = copy_real_draft(root / "ns2"); approve_candidate(nd2); make_approval(nd2)
rf2 = MockRF(with_old=False)
KnowledgeReleaseV2(BundleSpec(Path(nd2), KBV), rf=rf2).publish()
def ns_mutate(fn, expect, label):
    ndx = root / ("nsx-" + label.replace(" ", "_"))
    shutil.copytree(nd2, ndx)
    fn(ndx)
    rc = fresh_repo("ns-" + label)
    try:
        load_bundle(ndx, repo=rc); return (label, False, "accepted")
    except KnowledgeNotReady as e:
        shutil.rmtree(rc, ignore_errors=True); return (label, e.code.startswith(expect), e.code)
def s_manifest_dw(ndx):
    p = ndx / "bundles" / KBV / "entry_manifest.json"; d = _json.loads(p.read_text())
    d["dw514_parent"] = {"db": "commerce_dw_WRONG", "data_version": DW["data_version"]}
    p.write_bytes(_json.dumps(d, ensure_ascii=False, indent=1).encode()); 
    c = ndx / "release" / "current.json"; cc = _json.loads(c.read_text())
    cc["manifest_sha256"] = __import__("hashlib").sha256(p.read_bytes()).hexdigest()  # 自洽重算两处自称 sha
    c.write_text(_json.dumps(cc, ensure_ascii=False, indent=1), encoding="utf-8")
def s_current_dw(ndx):
    c = ndx / "release" / "current.json"; cc = _json.loads(c.read_text())
    cc["dw514_parent"] = {"db": "commerce_dw_WRONG", "data_version": DW["data_version"]}
    c.write_text(_json.dumps(cc, ensure_ascii=False, indent=1), encoding="utf-8")
def s_current_idx(ndx):
    c = ndx / "release" / "current.json"; cc = _json.loads(c.read_text())
    cc["index_reference"] = {"index_version": "f" * 64, "corpus_version": IDX["corpus_version"], "dataset_id": "ds-wrong"}
    c.write_text(_json.dumps(cc, ensure_ascii=False, indent=1), encoding="utf-8")
def s_dataset_confusion(ndx):
    import hashlib as _h
    p = ndx / "bundles" / KBV / "entry_manifest.json"; d = _json.loads(p.read_text())
    d["dataset_id"] = IDX["dataset_id"]  # KB dataset == 评论 index dataset（混淆）
    p.write_bytes(_json.dumps(d, ensure_ascii=False, indent=1).encode())
    c = ndx / "release" / "current.json"; cc = _json.loads(c.read_text())
    cc["dataset_id"] = IDX["dataset_id"]
    cc["manifest_sha256"] = _h.sha256(p.read_bytes()).hexdigest()  # 两文件自称sha自洽，authority仍应拒
    c.write_text(_json.dumps(cc, ensure_ascii=False, indent=1), encoding="utf-8")
r1 = ns_mutate(s_manifest_dw, "AUTHORITY_DW", "dw1")
r2 = ns_mutate(s_current_dw, "AUTHORITY_DW", "dw2")
r3 = ns_mutate(s_current_idx, "AUTHORITY_INDEX", "ix")
r4 = ns_mutate(s_dataset_confusion, "DATASET_CONFUSION", "ds")
ck("A4 bundle-side wrong dw (self-consistent) refused vs independent authority", r1[1], r1[2])
ck("A5 current.dw514_parent independently refused", r2[1], r2[2])
ck("A6 current.index_reference wrong vs authority refused", r3[1], r3[2])
ck("A7 KB-dataset==index-dataset confusion refused", r4[1], r4[2])
# stale index/source refused BEFORE retrieve
stage = "construct"
try:
    rpx = fresh_repo("stale")
    kv = CommerceKnowledgeV2(Path(nd2), rf=MockRF(with_old=False), repo=rpx)
    m_pointer(rpx)
    stage = "query"
    kv.query("metric", "x"); a8 = (False, "query proceeded with stale authority")
except KnowledgeNotReady as e:
    a8 = (stage in ("construct", "query") and e.code.startswith("AUTHORITY"), "%s:%s" % (stage, e.code))
ck("A8 stale index/source authority refused BEFORE retrieve (construction or query)", a8[0], a8[1])
tmp.cleanup()
res_ok = all(c["pass"] for c in R["checks"])
R["verdict"] = {"checks": len(R["checks"]), "failed": [c["id"] for c in R["checks"] if not c["pass"]], "all_pass": res_ok}
with open(HERE / "o" / "authority_result.json", "w", encoding="utf-8") as f:
    json.dump(R, f, ensure_ascii=False, indent=1)
print(json.dumps(R["verdict"], ensure_ascii=False))
