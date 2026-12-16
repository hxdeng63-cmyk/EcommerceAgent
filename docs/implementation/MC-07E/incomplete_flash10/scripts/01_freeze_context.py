import hashlib, json, os
REPO = r"E:\python\code\MultiAgent"
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()
FILES = {
 "stopped_manifest": (REPO + r"\docs\implementation\runtime\MC-07E_stopped_manifest.json", "aca92b46a4450e54ecb6da5b35b2680d00b46f863571aa722ff7653ba1355787"),
 "scope": (REPO + r"\docs\implementation\runtime\MC-07E_scope_and_ownership.json", "0901857156481519f65e4aa0adb96d0eadea09ea96732a1e65d218526ab714d3"),
 "report": (REPO + r"\docs\implementation\MC-07E\execution_report.json", "908f5872631a60151d078a977a72fef9cbd14efb70f6ee1302e3e70b24eb121b"),
}
out = {}
allok = True
for k, (p, e) in FILES.items():
    ok = os.path.isfile(p)
    got = sha(p) if ok else None
    out[k] = {"path": p, "expected": e, "actual": got, "match": got == e, "size": os.path.getsize(p) if ok else None}
    allok = allok and got == e
print("frozen 3 match:", allok)
man = json.load(open(FILES["stopped_manifest"][0], encoding="utf-8"))
bad = []
for bucket in ("files", "immutable_source_witnesses"):
    for rel, s in man.get(bucket, {}).items():
        fp = os.path.join(REPO, rel.replace("/", os.sep))
        if not os.path.isfile(fp) or sha(fp) != s:
            bad.append(bucket + ":" + rel)
print("manifest files:", len(man.get("files", {})), "| witnesses:", len(man.get("immutable_source_witnesses", {})), "| failures:", bad or "none")
json.dump({"frozen": out, "manifest_files_n": len(man.get("files", {})), "witness_n": len(man.get("immutable_source_witnesses", {})), "manifest_bad": bad[:8], "ok": allok and not bad},
          open(r"results\01_freeze_context.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("stage:", man.get("stage"), "| producer:", man.get("producer_session"), "turn", man.get("producer_actual_closed_turn"))
