# -*- coding: utf-8 -*-
"""APP514 step6: final integrity — exec r2 manifest(20+35), partial manifest entries, r1 review artifacts."""
import hashlib, json, os

REPO = r"E:\python\code\MultiAgent"
def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

res = {}
man2 = json.load(open(REPO + r"\docs\implementation\runtime\APP514_RO_EXEC_stopped_manifest_r2.json", encoding="utf-8"))
bad = []
for bucket in ("files", "immutable_source_witnesses"):
    for rel, s in man2.get(bucket, {}).items():
        fp = os.path.join(REPO, rel.replace("/", os.sep))
        if not os.path.isfile(fp) or sha256_file(fp) != s:
            bad.append(bucket + ":" + rel)
res["exec_r2_unchanged"] = not bad
res["exec_r2_bad"] = bad[:6]
res["exec_r2_checked"] = len(man2.get("files", {})) + len(man2.get("immutable_source_witnesses", {}))

pm = json.load(open(REPO + r"\docs\implementation\runtime\APP514_RO_EXEC_partial_stopped_manifest.json", encoding="utf-8"))
badp = []
for bucket in ("files", "immutable_source_witnesses"):
    for rel, s in pm.get(bucket, {}).items():
        fp = os.path.join(REPO, rel.replace("/", os.sep))
        if not os.path.isfile(fp) or sha256_file(fp) != s:
            badp.append(bucket + ":" + rel)
res["partial_manifest_entries_unchanged"] = not badp
res["partial_checked"] = len(pm.get("files", {})) + len(pm.get("immutable_source_witnesses", {}))

R1 = r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\app514_roplan_review_v1"
res["r1_review_intact"] = sha256_file(os.path.join(R1, "review.json")) == "f34f943f04667ec22fc80595a754b27e5cfbc381cc57c855c7a0a43efb7c77b9"
res["overall"] = (not bad) and (not badp) and res["r1_review_intact"]
with open(r".\results\06_final_integrity.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
print("exec r2 unchanged:", res["exec_r2_unchanged"], "| checked:", res["exec_r2_checked"])
print("partial manifest entries unchanged:", res["partial_manifest_entries_unchanged"], "| checked:", res["partial_checked"])
print("r1 review intact:", res["r1_review_intact"])
print("OVERALL:", res["overall"])
