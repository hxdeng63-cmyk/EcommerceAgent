p = r".\scripts\08_build_review.py"
s = open(p, encoding="utf-8-sig").read()
old = "ok: r06[" + chr(34) + "overall" + chr(34) + "]"
new = "ok: r06b[" + chr(34) + "overall" + chr(34) + "]"
assert old in s
s = s.replace(old, new)
open(p, "w", encoding="utf-8", newline="\n").write(s)
print("fixed to r06b")
