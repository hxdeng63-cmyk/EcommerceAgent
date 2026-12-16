p = r".\scripts\08_build_review.py"
raw = open(p, "rb").read()
print("bytes:", len(raw), "| BOM:", raw[:3] == b"\xef\xbb\xbf")
text = raw.decode("utf-8-sig")
lines = text.splitlines()
print("line17:", lines[16][:80])
print("line18:", lines[17][:80])
print("line19:", lines[18][:80])
print("line20:", lines[19][:80])
print("line21:", lines[20][:80])
import ast
t = ast.parse(text)
for node in t.body:
    if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "r01":
        print("AST elems:", len(node.value.elts))
