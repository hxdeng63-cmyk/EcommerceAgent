# -*- coding: utf-8 -*-
"""MC-07D step2: extract scope/report context + author evidence manifest reference audit."""
import hashlib, json, os, re

REPO = r"E:\python\code\MultiAgent"
HEX64 = re.compile(r"^[0-9a-f]{64}$")

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

sc = json.load(open(REPO + r"\docs\implementation\runtime\MC-07D_scope_and_ownership.json", encoding="utf-8"))
rep = json.load(open(REPO + r"\docs\implementation\MC-07D\execution_report.json", encoding="utf-8"))
out = {"scope_keys": sorted(sc.keys()), "report_keys": sorted(rep.keys()),
       "new_files": sc.get("new_files"), "existing_source_modifications": sc.get("existing_source_modifications"),
       "allowed_output_dirs": sc.get("allowed_output_dirs"),
       "technical_adjustment": sc.get("technical_adjustment_from_mc07c", sc.get("technical_adjustment")),
       "authority": sc.get("authority"), "producer_expected_actual_turn": sc.get("producer_expected_actual_turn"),
       "reviewer_expected_tier": sc.get("reviewer_preferred_tier"),
       "witness_count": len(sc.get("immutable_source_witnesses", {})),
       "not_done_by_design": rep.get("not_done_by_design"),
       "signing_scope": rep.get("signing_scope"),
       "default_entry_state": rep.get("default_entry_state"),
       "new_files_sha_check": {}, "evidence_manifest_audit": {}}

for rel, sha in (rep.get("new_files_sha256") or {}).items():
    fp = os.path.join(REPO, rel.replace("/", os.sep))
    actual = sha256_file(fp) if os.path.isfile(fp) else None
    out["new_files_sha_check"][rel] = {"declared": sha, "actual": actual, "match": actual == sha}

# author evidence manifest references audit (like MC-07C)
em_rel = rep.get("evidence_manifest")
out["evidence_manifest_rel"] = em_rel
if em_rel:
    em_path = os.path.join(REPO, em_rel.replace("/", os.sep))
    out["evidence_manifest_audit"]["sha256"] = sha256_file(em_path)
    em = json.load(open(em_path, encoding="utf-8"))
    out["evidence_manifest_audit"]["keys"] = sorted(em.keys())
    invalid = []
    def check_entry(e, bucket):
        p, s = e.get("path"), e.get("sha256")
        rec = {"bucket": bucket, "path": p, "sha256": s, "sha_is_64hex": bool(isinstance(s, str) and HEX64.match(s))}
        fp = os.path.join(REPO, p.replace("/", os.sep)) if isinstance(p, str) else None
        rec["exists"] = bool(fp and os.path.isfile(fp))
        rec["match"] = bool(rec["sha_is_64hex"] and rec["exists"] and sha256_file(fp) == s.lower())
        if not (rec["sha_is_64hex"] and rec["match"]):
            invalid.append(rec)
    for bucket in ("reused_references", "own_artifacts", "new_files"):
        for e in em.get(bucket, []) or []:
            check_entry(e, bucket)
    out["evidence_manifest_audit"]["invalid"] = invalid
    out["evidence_manifest_audit"]["invalid_count"] = len(invalid)

# key anchors presence in scope witnesses
wits = sc.get("immutable_source_witnesses", {})
anchors = ["services/commerce_metric_expansion/registry20.py", "services/commerce_metric_expansion/query20.py",
           "config/metrics/commerce_metric_registry20_v1.json", "tests/commerce_metric_expansion/test_registry20.py",
           "tests/commerce_metric_expansion/test_query20.py", "services/commerce_metric_expansion/engine.py",
           "services/commerce_metric_expansion/m19_query.py", "agent/commerce/graph.py", "api/unified_router.py"]
out["anchor_witnessed"] = {a: {"in_scope_witnesses": a in wits, "sha": wits.get(a)} for a in anchors}
out["mc07c_adoption_refs"] = {k: sc.get(k) for k in sc.keys() if "adoption" in k.lower() or "mc07c" in k.lower()}

# old KB pointer / 645 managed entry checks: report fields
for k in rep.keys():
    if any(t in k.lower() for t in ("kb", "managed", "645", "compat", "runtime")):
        out["report_%s" % k] = rep.get(k)

with open(r".\results\02_context.json", "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)

print("new_files:", json.dumps(out["new_files"], ensure_ascii=False))
print("existing_source_modifications:", out["existing_source_modifications"])
print("allowed_output_dirs:", out["allowed_output_dirs"])
print("witnesses in scope:", out["witness_count"])
print("new_files_sha all match:", all(v["match"] for v in out["new_files_sha_check"].values()))
print("em invalid refs:", out["evidence_manifest_audit"].get("invalid_count"), out["evidence_manifest_audit"].get("invalid", [])[:3])
print("anchors witnessed:", {a.split('/')[-1]: v["in_scope_witnesses"] for a, v in out["anchor_witnessed"].items()})
print("signing_scope:", json.dumps(out["signing_scope"], ensure_ascii=False)[:300])
print("default_entry_state:", json.dumps(out["default_entry_state"], ensure_ascii=False)[:300])
