import hashlib, json, os
REPO = r"E:\python\code\MultiAgent"
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()
FILES = {
 "stopped_manifest": (REPO + r"\docs\implementation\runtime\APP514_RO_FIXTURE_EXEC_stopped_manifest.json", "7b7819e496d84912f3c4c64044a8ae0b91e04b62779bacbb2bd9ca60afc4a1aa"),
 "grant": (REPO + r"\docs\implementation\runtime\APP514_RO_FIXTURE_EXEC_grant.json", "d6c95970989b145e4e4a39a267b18bbf765daf7fc51d2a634b1c05978a95ea26"),
 "report": (REPO + r"\docs\implementation\APP514-RO-FIXTURE-EXEC\execution_report.json", "f7263b7394c2f7d888501df8728c27c0de39ed7b4cf5eba0d9e261ee33733333"),
}
out = {}
allok = True
for k, (p, e) in FILES.items():
    ok = os.path.isfile(p)
    got = sha(p) if ok else None
    out[k] = {"path": p, "expected": e, "actual": got, "match": got == e, "size": os.path.getsize(p) if ok else None}
    allok = allok and got == e
print("frozen docs match:", allok)
man = json.load(open(FILES["stopped_manifest"][0], encoding="utf-8"))
print("manifest keys:", sorted(man.keys()))
bad = []
for bucket in ("files", "immutable_source_witnesses"):
    for rel, s in man.get(bucket, {}).items():
        fp = os.path.join(REPO, rel.replace("/", os.sep))
        if not os.path.isfile(fp) or sha(fp) != s:
            bad.append(bucket + ":" + rel)
print("manifest files:", len(man.get("files", {})), "| witnesses:", len(man.get("immutable_source_witnesses", {})), "| byte failures:", bad or "none")
print("manifest file list:")
for rel in sorted(man.get("files", {}).keys()): print("  ", rel)
json.dump({"frozen": out, "manifest_bad": bad, "ok": allok and not bad}, open(r"results\01_freeze_docs.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
