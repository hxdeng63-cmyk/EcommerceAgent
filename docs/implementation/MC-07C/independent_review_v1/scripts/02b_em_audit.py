# -*- coding: utf-8 -*-
"""Step 2b: audit author evidence_manifest references (64hex validity, path existence)."""
import json, os, hashlib, re

REPO = r"E:\python\code\MultiAgent"
HEX64 = re.compile(r"^[0-9a-f]{64}$")

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

em = json.load(open(REPO + r"\docs\implementation\MC-07C\evidence_manifest.json", encoding="utf-8"))
res = {"reused_references": [], "own_artifacts": [], "new_files": [], "invalid_count": 0}

def check_entry(e, bucket):
    p, s = e.get("path"), e.get("sha256")
    rec = {"path": p, "declared_sha256": s}
    rec["sha_is_64hex"] = bool(isinstance(s, str) and HEX64.match(s))
    fp = os.path.join(REPO, p.replace("/", os.sep)) if isinstance(p, str) else None
    rec["exists"] = bool(fp and os.path.isfile(fp))
    if rec["exists"] and rec["sha_is_64hex"]:
        rec["actual_sha256"] = sha256_file(fp)
        rec["match"] = rec["actual_sha256"] == s.lower()
    else:
        rec["actual_sha256"], rec["match"] = None, False
    res[bucket].append(rec)
    if not (rec["sha_is_64hex"] and rec["match"]):
        res["invalid_count"] += 1

for e in em.get("reused_references", []):
    check_entry(e, "reused_references")
for e in em.get("own_artifacts", []):
    check_entry(e, "own_artifacts")
for e in em.get("new_files", []):
    check_entry(e, "new_files")

with open(r".\results\02b_em_audit.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)

print("invalid refs:", res["invalid_count"])
for bucket in ("reused_references", "own_artifacts", "new_files"):
    for r in res[bucket]:
        if not (r["sha_is_64hex"] and r["match"]):
            print("  [%s] %s sha=%s exists=%s" % (bucket, r["path"], r["declared_sha256"], r["exists"]))
