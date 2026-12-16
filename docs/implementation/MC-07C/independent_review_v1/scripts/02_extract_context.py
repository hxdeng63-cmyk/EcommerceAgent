# -*- coding: utf-8 -*-
"""Step 2: extract author context (5 sources, signed backend results, evidence manifest)."""
import hashlib, json, os

REPO = r"E:\python\code\MultiAgent"

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

rep = json.load(open(REPO + r"\docs\implementation\MC-07C\execution_report.json", encoding="utf-8"))
out = {}

# 1. declared new-file SHAs vs actual bytes
out["new_files_sha_check"] = {}
for rel, sha in (rep.get("new_files_sha256") or {}).items():
    fp = os.path.join(REPO, rel.replace("/", os.sep))
    actual = sha256_file(fp) if os.path.isfile(fp) else None
    out["new_files_sha_check"][rel] = {"declared": sha, "actual": actual, "match": actual == sha}

# 2. author real measurements / probe result (witness-verified file)
nrm = rep.get("new_real_measurements") or {}
out["new_real_measurements_meta"] = nrm
probe_rel = (nrm.get("probe") or {}).get("result")
out["probe_result_rel"] = probe_rel
if probe_rel:
    fp = os.path.join(REPO, probe_rel.replace("/", os.sep))
    out["probe_sha_match"] = sha256_file(fp) == (nrm.get("probe") or {}).get("result_sha256")
    out["probe_result"] = json.load(open(fp, encoding="utf-8"))

# 3. tests detail
out["tests"] = rep.get("tests")

# 4. design detail
out["design"] = rep.get("design")
out["signing_scope"] = rep.get("signing_scope")
out["default_entry_state"] = rep.get("default_entry_state")
out["verified_backend_signatures"] = rep.get("verified_backend_signatures_before_assembly")
out["reuse_basis"] = rep.get("reuse_basis")

# 5. evidence manifest (author) - find bad MC07A ref
em_path = REPO + r"\docs\implementation\MC-07C\evidence_manifest.json"
em = json.load(open(em_path, encoding="utf-8"))
out["evidence_manifest_present"] = True
out["evidence_manifest_sha"] = sha256_file(em_path)
bad_refs, null_sha_refs, total_refs = [], [], 0
def walk(obj, path):
    global total_refs
    if isinstance(obj, dict):
        p = obj.get("path")
        s = obj.get("sha256")
        if isinstance(p, str) and ("sha" in obj.keys()):
            total_refs += 1
            if "MC07A" in p or "MC-07A" in p:
                bad_refs.append({"path": p, "sha256": s})
            if not (isinstance(s, str) and len(s) == 64 and all(c in "0123456789abcdef" for c in s.lower())):
                null_sha_refs.append({"path": p, "sha256": s})
        for k, v in obj.items():
            walk(v, path + "/" + str(k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            walk(v, path + "/%d" % i)
walk(em, "")
out["em_total_path_refs"] = total_refs
out["em_mc07a_refs"] = bad_refs
out["em_invalid_sha_refs"] = null_sha_refs
out["em_post_check"] = json.load(open(REPO + r"\docs\implementation\MC-07C\evidence_manifest_post_check.json", encoding="utf-8"))

with open(r".\results\02_context.json", "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)

print("new_files_sha_match:", all(v["match"] for v in out["new_files_sha_check"].values()), len(out["new_files_sha_check"]))
print("probe_sha_match:", out.get("probe_sha_match"))
print("em_refs:", total_refs, "| mc07a_bad:", len(bad_refs), "| invalid/null_sha:", len(null_sha_refs))
for b in bad_refs: print("  MC07A-ref:", json.dumps(b, ensure_ascii=False))
print("tests keys:", sorted((rep.get("tests") or {}).keys()))
