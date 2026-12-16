p = r".\scripts\03_runtime_connector_tests.py"
lines = open(p, encoding="utf-8").read().splitlines()
for i, l in enumerate(lines):
    if "PASSWORD" in l and "re.search" in l:
        lines[i] = '    and [x for x in src.splitlines() if x.strip().startswith("PASSWORD")] == []'
        break
else:
    raise SystemExit("marker line not found")
open(p, "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("replaced regex line")
