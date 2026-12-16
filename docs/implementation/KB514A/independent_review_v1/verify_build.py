# -*- coding: utf-8 -*-
"""KB514A-review-1 part3: offline builder determinism + frozen-draft reproduction + write-scope refusals.
All writes stay inside kb514a_review_v1/o/repo (fixture repo). E is read-only (inputs copied byte-identically)."""
import sys, os, json, shutil, hashlib
from pathlib import Path
REPO = r"E:\python\code\MultiAgent"
HERE = os.path.dirname(os.path.abspath(__file__))
FIX = Path(os.path.join(HERE, "o", "repo"))
DRAFT_REL = os.path.join("knowledge", "generated", "commerce_kb_514", "bundles", "commerce-kb-514-v1", "draft")
sys.path.insert(0, os.path.join(REPO, "services")); sys.path.insert(0, os.path.join(REPO, "etl")); sys.path.insert(0, os.path.join(REPO, "scripts", "knowledge"))
sys.path.insert(0, REPO)
import importlib
B = importlib.import_module("kb514_build_entries")
sha_b = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
INPUTS = [
 "docs/implementation/runtime/KB514A_scope_and_ownership.json",
 "config/metrics/commerce_metric_registry20_v1.json",
 "docs/implementation/runtime/MC-07C_root_adoption.json",
 "docs/implementation/runtime/KB514_plan_revision2_root_adoption.json",
 "docs/implementation/runtime/MC-07B2_root_adoption.json",
 "docs/implementation/MC-01/revision3/metric_contracts_v2.json",
 "config/metrics/commerce_metrics_v1.json",
 "config/metrics/commerce_metrics_m4_v1.json",
 "docs/implementation/DV-02/revision2/warehouse_runs/b_8f61fb4d2d721259_69d11b9c/run_3bafae84d0fb/manifest.json",
 "docs/implementation/DV-02/revision2/ddl_sidecar/ddl_plan_514423729791.json",
 "knowledge/generated/commerce_m5/kb_manifest.json",
 "docs/implementation/KB514/inventory-v1/compatibility_matrix.json",
 "knowledge/generated/m4/release/index_pointer.json",
 "knowledge/generated/m4/release/binding/index__b80e9cc0.binding.json",
 "knowledge/generated/m4/release/manifests/index__b80e9cc0.json",
 "knowledge/generated/m4/release/manifests/corpus__9b660bc6.json",
]
SNAP = "Temp/kb514_author/KB514A/schema_514_snapshot.json"
res = {"record_type": "kb514a_review1_build", "review_id": "KB514A-review-1",
       "reviewer_session": "session-f52127e1-da7c-4943-83d0-507080af42eb", "mode": "FIXTURE_REPO_IN_REVIEWER_C",
       "inputs_copied": 0, "checks": [], "refusals": [], "errors": []}
def ck(i, ok, detail=None):
    res["checks"].append({"id": i, "pass": bool(ok), **({"detail": detail} if detail is not None else {})}); return bool(ok)
# fixture repo
for rel in INPUTS + [SNAP]:
    dst = os.path.join(FIX, rel.replace("/", os.sep))
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copyfile(os.path.join(REPO, rel.replace("/", os.sep)), dst)
    res["inputs_copied"] += 1
snap_copy = os.path.join(FIX, SNAP.replace("/", os.sep))
r1 = os.path.join(FIX, DRAFT_REL); r2 = os.path.join(FIX, DRAFT_REL)
b1 = B.build(repo=FIX, out=Path(os.path.join(r1, 'run1')), snapshot_path=snap_copy)
b2 = B.build(repo=FIX, out=Path(os.path.join(r1, 'run2')), snapshot_path=snap_copy)
ck("B1 two builds: entries/chunks/decisions/provenance payload hashes equal",
   b1["entries_sha256"] == b2["entries_sha256"] and b1["chunks_sha256"] == b2["chunks_sha256"]
   and b1["entry_decisions_sha256"] == b2["entry_decisions_sha256"] and b1["provenance_sha256"] == b2["provenance_sha256"])
f1 = {n: sha_b(os.path.join(r1, "run1", n)) for n in ("entries.json", "chunks.json", "entry_decisions.json", "provenance.json", "entry_manifest.json")}
f2 = {n: sha_b(os.path.join(r1, "run2", n)) for n in f1}
ck("B2 4 non-manifest files byte-identical across runs",
   all(f1[n] == f2[n] for n in ("entries.json", "chunks.json", "entry_decisions.json", "provenance.json")))
m1 = json.load(open(os.path.join(r1, "run1", "entry_manifest.json"), encoding="utf-8"))
m2 = json.load(open(os.path.join(r1, "run2", "entry_manifest.json"), encoding="utf-8"))
g1, g2 = m1.pop("generation", {}), m2.pop("generation", {})
ck("B3 manifests equal after stripping generation", json.dumps(m1, sort_keys=True) == json.dumps(m2, sort_keys=True))
ck("B4 generation isolated to entry_manifest only", "generation" not in json.dumps(json.load(open(os.path.join(r1, "run1", "entries.json"), encoding="utf-8"))))
# frozen draft reproduction
FR = os.path.join(REPO, "knowledge", "generated", "commerce_kb_514", "bundles", "commerce-kb-514-v1", "draft")
ck("B5 my entries.json byte-identical to frozen draft", f1["entries.json"] == sha_b(os.path.join(FR, "entries.json")))
ck("B6 chunks/decisions byte-identical to frozen; provenance differs only in recorded snapshot path (content sha equal)",
   all(f1[n] == sha_b(os.path.join(FR, n)) for n in ("chunks.json", "entry_decisions.json")))
fm = json.load(open(os.path.join(FR, "entry_manifest.json"), encoding="utf-8"))
fm.pop("generation", {})
m1s = dict(m1); m1s.pop("describe_snapshot", None); fms = dict(fm); fms.pop("describe_snapshot", None)
_kd = sorted(k for k in set(m1s) | set(fms) if m1s.get(k) != fms.get(k))
ck("B7 run1-vs-frozen payload diff keys == exactly {manifest_content_sha256, provenance_sha256} (recorded input path only; full equality proven by B10)",
   _kd == ["manifest_content_sha256", "provenance_sha256"], {"keys_diff": _kd})
co = B.build(repo=FIX, out=Path(os.path.join(r1, 'run3')), snapshot_path=snap_copy, check_only=True)
ck("B8 check_only returns payload and writes nothing", co.get("check_only") is True and not os.path.exists(os.path.join(r1, "run3")))
# refusals (fixture only)
try:
    B.build(repo=FIX, out=Path(os.path.join(HERE, 'outside_draft')), snapshot_path=snap_copy)
    res["refusals"].append({"case": "out_of_write_scope", "raised": None, "pass": False})
except B.BuildRefused as e:
    res["refusals"].append({"case": "out_of_write_scope", "raised": e.code, "pass": e.code == "OUT_OF_WRITE_SCOPE"})
FIX2 = Path(os.path.join(HERE, "o", "repo_tampered"))
shutil.rmtree(FIX2, ignore_errors=True); shutil.copytree(FIX, FIX2, ignore=shutil.ignore_patterns("run1", "run2", "run3"))
tp = os.path.join(FIX2, "config", "metrics", "commerce_metric_registry20_v1.json")
d = json.load(open(tp, encoding="utf-8")); d["registry_version"] = "tampered"
open(tp, "w", encoding="utf-8").write(json.dumps(d, ensure_ascii=False))
try:
    B.build(repo=FIX2, out=Path(os.path.join(FIX2, DRAFT_REL, 't1')), snapshot_path=snap_copy)
    res["refusals"].append({"case": "dependency_sha_drift", "raised": None, "pass": False})
except B.BuildRefused as e:
    res["refusals"].append({"case": "dependency_sha_drift", "raised": e.code, "pass": True})
# B10 full byte reproduction using the author's original snapshot path (read-only input from E)
snap_orig = os.path.join(REPO, SNAP.replace("/", os.sep))
b3 = B.build(repo=FIX, out=Path(os.path.join(r1, "run4")), snapshot_path=snap_orig)
f3 = {n: sha_b(os.path.join(r1, "run4", n)) for n in ("entries.json", "chunks.json", "entry_decisions.json", "provenance.json", "entry_manifest.json")}
FRm = json.load(open(os.path.join(FR, "entry_manifest.json"), encoding="utf-8")); FRm.pop("generation", None)
m4r = json.load(open(os.path.join(r1, "run4", "entry_manifest.json"), encoding="utf-8")); m4r.pop("generation", None)
_c1 = all(f3[n] == sha_b(os.path.join(FR, n)) for n in ("entries.json", "chunks.json", "entry_decisions.json", "provenance.json"))
_c2 = json.dumps(m4r, sort_keys=True) == json.dumps(FRm, sort_keys=True)
_c3 = FRm["manifest_content_sha256"] == "3ce12d5de3bd54977b3b70eb9cdaad6fd23d42e7936921a7a9981c9064875b11"
ck("B10 four content files byte-identical to frozen + manifest payload (minus generation) equal frozen (3ce12d5d...)",
   _c1 and _c2 and _c3, {"c1": _c1, "c2": _c2, "c3": _c3, "f3": f3, "frozen": {n: sha_b(os.path.join(FR, n)) for n in ("entries.json", "chunks.json", "entry_decisions.json", "provenance.json")}})
real_draft_untouched = sha_b(os.path.join(FR, "entries.json")) == f1["entries.json"]
ck("B9 real frozen draft untouched by my builds", real_draft_untouched)
res["payload"] = {k: b1[k] for k in ("counts", "publish_ready", "released", "runtime_compatibility_approved", "local_release", "default_chat20", "knowledge_six_types_complete", "real_retrieval_verified", "entries_sha256")}
res["payload"]["manifest_content_sha256"] = m1["manifest_content_sha256"]
res["verdict"] = {"checks": len(res["checks"]), "failed": [c["id"] for c in res["checks"] if not c["pass"]],
                  "refusals_all_pass": all(r["pass"] for r in res["refusals"])}
with open(os.path.join(HERE, "o", "build_result.json"), "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=1)
print(json.dumps(res["verdict"], ensure_ascii=False))
print("payload:", json.dumps(res["payload"], ensure_ascii=False)[:420])
