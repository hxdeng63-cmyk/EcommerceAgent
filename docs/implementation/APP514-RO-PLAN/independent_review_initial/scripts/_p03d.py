p = r".\scripts\03_runtime_connector_tests.py"
s = open(p, encoding="utf-8").read()
marker = ""))rec("no_ddl_grant_capability_static""
assert marker in s, "marker not found"
s = s.replace(marker, "")) + "\n" + "rec(" + ""no_ddl_grant_capability_static""[0:0]) if False else s
# simpler: insert newline between '))' and 'rec('
import re
s2 = re.sub(r"\)\)rec\(", "))\nrec(", s)
assert s2 != s
open(p, "w", encoding="utf-8").write(s2)
print("fixed via regex")
