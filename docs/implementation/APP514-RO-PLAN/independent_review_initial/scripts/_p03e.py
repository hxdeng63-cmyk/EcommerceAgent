import re
p = r".\scripts\03_runtime_connector_tests.py"
s = open(p, encoding="utf-8").read()
s2, n = re.subn(r"\)\)rec\(", "))\nrec(", s)
assert n >= 1, "no match"
open(p, "w", encoding="utf-8").write(s2)
print("inserted newlines:", n)
