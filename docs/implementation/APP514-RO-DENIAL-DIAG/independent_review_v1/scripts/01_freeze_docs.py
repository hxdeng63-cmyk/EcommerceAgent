import hashlib, json, os
REPO = r"E:\python\code\MultiAgent"
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()
FILES = {
 "stopped_manifest": (REPO + r"\docs\implementation\runtime\APP514_RO_DENIAL_DIAG_stopped_manifest.json", "f994bdce8d54ae9bfe3533abc6efbb84429a0c6b0fa549aa10e2510cee639aec"),
 "diagnosis": (REPO + r"\docs\implementation\APP514-RO-DENIAL-DIAG\diagnosis.json", "5dd0bcd90fc6c7df64d98f4d3e7d92f0dfe719dd3de6dd423991c1c465502ce7"),
 "root_options": (REPO + r"\docs\implementation\runtime\APP514_RO_DENIAL_ROOT_REVIEW_OPTIONS.json", "5fd97ed20aa868c4862c03a5d6bb83a819bc8132752b8e7573a39ca3687975e4"),
}
out = {}
allok = True
for k, (p, e) in FILES.items():
    ok = os.path.isfile(p)
    got = sha(p) if ok else None
    out[k] = {"path": p, "expected": e, "actual": got, "match": got == e, "size": os.path.getsize(p) if ok else None}
    allok = allok and got == e
print("core docs match:", allok)
man = json.load(open(FILES["stopped_manifest"][0], encoding="utf-8"))
print("manifest keys:", sorted(man.keys()))
print("files:", len(man.get("files", {})), "| witnesses:", len(man.get("immutable_source_witnesses", {})))
bad = []
for bucket in ("files", "immutable_source_witnesses"):
    for rel, s in man.get(bucket, {}).items():
        fp = os.path.join(REPO, rel.replace("/", os.sep))
        if not os.path.isfile(fp) or sha(fp) != s:
            bad.append(bucket + ":" + rel)
print("manifest byte-check failures:", bad or "none")
res = {"frozen": out, "manifest_files_n": len(man.get("files", {})), "witness_n": len(man.get("immutable_source_witnesses", {})), "manifest_bad": bad[:6], "ok": allok and not bad}
json.dump(res, open(r"results\01_freeze_docs.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
