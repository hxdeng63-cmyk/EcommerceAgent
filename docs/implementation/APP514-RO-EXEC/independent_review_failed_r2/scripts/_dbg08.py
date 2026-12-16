import ast
src = open(r".\scripts\08_build_review.py", encoding="utf-8").read()
t = ast.parse(src)
for node in t.body:
    if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "r01":
        elts = node.value.elts
        print("tuple elems:", len(elts))
        for e in elts:
            print("  ", ast.dump(e)[:80])
