import hashlib, json, os
from pathlib import Path
CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\app514_roexec_review_v1")
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()
# remove transient run logs
for p in (CWD / "results").glob("run*_*.txt"):
    os.remove(p); print("removed", p.name)
rp = CWD / "review.json"
r = json.load(open(rp, encoding="utf-8"))
removed = [k for k in r["fingerprints"] if not os.path.isfile(k)]
for k in removed:
    del r["fingerprints"][k]
# add missing script fingerprints (03/05/06b scripts etc.)
for sub in ("scripts", "results"):
    for p in sorted((CWD / sub).glob("*")):
        if p.is_file():
            r["fingerprints"][str(p)] = sha(p)
r["fingerprints"] = dict(sorted(r["fingerprints"].items()))
with open(rp, "w", encoding="utf-8", newline="\n") as f:
    json.dump(r, f, ensure_ascii=False, indent=2)
man = {"purpose": "external binding manifest for APP514-RO-EXEC-review-1 review.json (no self-reference inside review.json)",
       "review_id": "APP514-RO-EXEC-review-1", "stage": "APP514-RO-EXEC",
       "review_json": {"path": str(rp), "sha256": sha(rp)}}
with open(CWD / "review_fingerprints.json", "w", encoding="utf-8", newline="\n") as f:
    json.dump(man, f, ensure_ascii=False, indent=2)
print("removed stale fp:", removed)
print("fingerprints now:", len(r["fingerprints"]))
print("review.json sha256:", man["review_json"]["sha256"])
bad = [p for p, s in r["fingerprints"].items() if not os.path.isfile(p) or sha(p) != s]
print("all fingerprints verify:", not bad, bad[:3])
