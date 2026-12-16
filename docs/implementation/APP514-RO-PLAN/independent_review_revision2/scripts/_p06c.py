p = r".\scripts\06_author_tests.py"
s = open(p, encoding="utf-8").read()
old = "TR.FIXTURE = rt"
new = "TR.FIXTURE = rt / " + chr(34) + "rtfix" + chr(34) + "   # subdir: TR tearDown rmtree must not wipe TP shadow tree"
assert old in s
s = s.replace(old, new)
open(p, "w", encoding="utf-8").write(s)
print("TR fixture subdir set")
