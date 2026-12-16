import re
p = r".\scripts\03_runtime_connector_tests.py"
s = open(p, encoding="utf-8").read()
i0 = s.index('rec("no_dotenv_or_root_fallback_static"')
i1 = s.index("\nrec(", i0)
new = ('''env_lines = [l for l in src.splitlines() if "os.environ" in l]
root_lit_lines = [l for l in src.splitlines() if (chr(34) + "root" + chr(34)) in l]
rec("no_dotenv_or_root_fallback_static",
    "load_dotenv" not in src
    and len(env_lines) >= 1 and all("LOCALAPPDATA" in l for l in env_lines)
    and len(root_lit_lines) == 1 and "PLAN_AUTHORITY" in root_lit_lines[0]
    and not re.search(r"PASSWORD\\s*=\\s*[\\\\"']", src)
    and "getpass" not in src and "input(" not in src)''')
s = s[:i0] + new + s[i1:]
if "import re" not in s.split("def valid_profile")[0]:
    s = s.replace("import hashlib, json, os, sys, unittest.mock", "import hashlib, json, os, re, sys, unittest.mock")
open(p, "w", encoding="utf-8").write(s)
print("patched final static check")
