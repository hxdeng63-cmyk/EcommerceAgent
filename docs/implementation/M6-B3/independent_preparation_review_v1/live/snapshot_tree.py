"""Snapshot file inventory (relative path, size, mtime_ns) under selected repo subtrees so the reviewer can prove
that nothing was written into the author's frozen tree during this review. Usage:
    python -B snapshot_tree.py <label>      -> writes <label>.json in the reviewer live root and prints a count
    python -B snapshot_tree.py diff         -> compares before.json / after.json, writes tree_diff.json
"""
import json
import os
import sys
import time

REPO = r"E:\python\code\MultiAgent"
LIVE = os.path.join(REPO, "Temp", "mc_root", "M6_B3_preparation_review1_live")
SUBTREES = ("services", "tests", "ops", "docs\\implementation", "Temp\\kb514_author", "etl", "config", "agent", "api", "tools")
TOP_FILES = True


def snap():
    out = {}
    for sub in SUBTREES:
        base = os.path.join(REPO, sub)
        if not os.path.isdir(base):
            continue
        for dp, dn, fn in os.walk(base):
            for f in fn:
                p = os.path.join(dp, f)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                rel = os.path.relpath(p, REPO).replace("\\", "/")
                out[rel] = [st.st_size, st.st_mtime_ns]
    if TOP_FILES:
        for f in os.listdir(REPO):
            p = os.path.join(REPO, f)
            if os.path.isfile(p):
                st = os.stat(p)
                out[f] = [st.st_size, st.st_mtime_ns]
    return out


def pycache_scan():
    hits = []
    for sub in ("services", "tests", "ops", "Temp\\kb514_author", "etl"):
        base = os.path.join(REPO, sub)
        for dp, dn, fn in os.walk(base):
            if os.path.basename(dp) == "__pycache__":
                hits.append(os.path.relpath(dp, REPO).replace("\\", "/") + f" ({len(fn)} files)")
            for d in list(dn):
                if d in (".pytest_cache",):
                    hits.append(os.path.relpath(os.path.join(dp, d), REPO).replace("\\", "/"))
    return hits


def main():
    if __name__ != "__main__":
        return 0
    label = sys.argv[1] if len(sys.argv) > 1 else "before"
    if label == "diff":
        b = json.load(open(os.path.join(LIVE, "tree_before.json"), encoding="utf-8"))
        a = json.load(open(os.path.join(LIVE, "tree_after.json"), encoding="utf-8"))
        added = sorted(set(a) - set(b))
        removed = sorted(set(b) - set(a))
        changed = sorted(k for k in set(a) & set(b) if a[k] != b[k])
        res = {"before_count": len(b), "after_count": len(a), "added": added, "removed": removed, "changed_size_or_mtime": changed,
               "pycache_or_cache_dirs_after": a.get("__pycache__", [])}
        json.dump(res, open(os.path.join(LIVE, "tree_diff.json"), "w", encoding="utf-8"), indent=1)
        print(json.dumps(res, indent=1))
        return 0
    s = snap()
    s["__pycache__"] = pycache_scan()
    json.dump(s, open(os.path.join(LIVE, f"tree_{label}.json"), "w", encoding="utf-8"))
    print(f"{label}: files={len(s) - 1} cache_dirs={len(s['__pycache__'])} t={time.strftime('%H:%M:%S')}")
    for h in s["__pycache__"][:20]:
        print("  cache:", h)
    return 0


if __name__ == "__main__":
    sys.exit(main())
