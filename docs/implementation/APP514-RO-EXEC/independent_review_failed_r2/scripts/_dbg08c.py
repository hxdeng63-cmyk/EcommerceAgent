text = open(r".\scripts\08_build_review.py", encoding="utf-8-sig").read()
import re
hits = [(i + 1, l) for i, l in enumerate(text.splitlines()) if "r01, r02" in l or "01_frozen_docs" in l]
for i, l in hits:
    print(i, l[:140])
print("total lines:", len(text.splitlines()))
# find any suspicious construct that would yield a 1-tuple: search 'R(' count on lines 17-20
lines = text.splitlines()
for ln in range(16, 21):
    print("R( count on line", ln + 1, "=", lines[ln].count("R("))
