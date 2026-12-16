p = r".\scripts\08_build_review.py"
raw = open(p, "rb").read().decode("utf-8-sig")
lines = raw.splitlines()
i0 = next(i for i, l in enumerate(lines) if l.startswith("r01, r02, r03"))
i1 = next(i for i in range(i0, len(lines)) if lines[i].lstrip().startswith("R(") and lines[i].rstrip().endswith(")),"))
Q = chr(34)
block = [
    "r01 = R(" + Q + "01_frozen_docs.json" + Q + ")",
    "r02 = R(" + Q + "02_journal_chain.json" + Q + ")",
    "r03 = R(" + Q + "03_root_docs_chain.json" + Q + ")",
    "r04 = R(" + Q + "04_live_newuser_verify.json" + Q + ")",
    "r05b = R(" + Q + "05b_workload_columns.json" + Q + ")",
    "r06 = R(" + Q + "06_author_tests.json" + Q + ")",
    "r06b = R(" + Q + "06_final_integrity.json" + Q + ")",
]
lines[i0:i1 + 1] = block
open(p, "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")
import ast
ast.parse(open(p, encoding="utf-8").read())
print("rewritten as separate assignments; parses OK")
