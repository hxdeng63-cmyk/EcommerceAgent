p = r".\scripts\03_runtime_connector_tests.py"
lines = open(p, encoding="utf-8").read().splitlines(keepends=True)
out = [l for l in lines if "if False else abs(hash(case))" not in l]
assert len(out) == len(lines) - 1
open(p, "w", encoding="utf-8").write("".join(out))
print("patched: removed dead line")
