p = r".\scripts\06_author_tests.py"
s = open(p, encoding="utf-8").read()
old = "assert hashlib.sha256(dst.read_bytes()).hexdigest() == hashlib.sha256(src).hexdigest()  # same bytes"
new = old + '''
# CLI test also reads the frozen docs plan/statements under REPO — shadow same-byte copies
for rel in ("docs/implementation/APP514-RO-PLAN/revision2/plan.json",
            "docs/implementation/APP514-RO-PLAN/revision2/planned_statements.sql"):
    s2 = (REPO / rel).read_bytes()
    d2 = rt / rel
    d2.parent.mkdir(parents=True, exist_ok=True)
    d2.write_bytes(s2)'''
assert old in s
s = s.replace(old, new)
open(p, "w", encoding="utf-8").write(s)
print("shadow docs plan added")
