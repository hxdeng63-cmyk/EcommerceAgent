p = r".\scripts\03_connector_r2_matrix.py"
lines = open(p, encoding="utf-8").read().splitlines()
for i, l in enumerate(lines):
    if 'rec("error_masked", e.code ==' in l:
        assert l.rstrip().endswith("code=e.code)")
        lines[i] = l.rstrip()[:-1] + ', detail=str(e)[:140])'
        print("patched line", i + 1)
        break
open(p, "w", encoding="utf-8").write("\n".join(lines) + "\n")
