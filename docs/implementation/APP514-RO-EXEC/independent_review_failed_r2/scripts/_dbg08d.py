p = r".\scripts\08_build_review.py"
raw = open(p, "rb").read()
text = raw.decode("utf-8-sig")
lines = text.splitlines()
for i in range(15, 23):
    print(i + 1, repr(lines[i])[:160])
import ast
try:
    t = ast.parse(text)
    for node in t.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "r01":
            print("AST elems:", len(node.value.elts))
            for e in elts if False else node.value.elts:
                print("   ", ast.dump(e)[:70])
except SyntaxError as ex:
    print("SYNTAX:", ex)
