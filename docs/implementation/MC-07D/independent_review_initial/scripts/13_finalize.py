import hashlib, json, os
from pathlib import Path
CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07d_review_v1")
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()
rp = CWD / "review.json"
r = json.load(open(rp, encoding="utf-8"))
fp = r["fingerprints"]
last = str(CWD / "scripts" / "13_finalize.py")
for cand in ("scripts/12_fix_fingerprint.py", "scripts/13_finalize.py"):
    p = str(CWD / cand.replace("/", os.sep))
    if os.path.isfile(p):
        fp[p] = sha(p)
r["fingerprints"] = dict(sorted(fp.items()))
with open(rp, "w", encoding="utf-8") as f:
    json.dump(r, f, ensure_ascii=False, indent=2)
man = {"purpose": "external binding manifest for MC-07D-review-1 review.json (no self-reference inside review.json)",
       "review_id": "MC-07D-review-1", "stage": "MC-07D",
       "review_json": {"path": str(rp), "sha256": sha(rp)}}
with open(CWD / "review_fingerprints.json", "w", encoding="utf-8") as f:
    json.dump(man, f, ensure_ascii=False, indent=2)
print("fingerprints:", len(fp))
print("review.json sha256:", man["review_json"]["sha256"])
bad = [p for p, s in fp.items() if not os.path.isfile(p) or sha(p) != s]
print("all verify:", not bad, bad[:3])
