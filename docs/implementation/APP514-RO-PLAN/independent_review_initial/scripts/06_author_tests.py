# -*- coding: utf-8 -*-
"""APP514 step6: run author's 15 tests; runtime FIXTURE + planner-module REPO redirected to reviewer cwd."""
import json, sys, unittest
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\app514_roplan_review_v1")
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "services")); sys.path.insert(0, str(REPO / "ops" / "doris"))

import tests.test_commerce_runtime_readonly as TR
import tests.test_readonly_514_plan as TP

my_f = CWD / "f"
my_f.mkdir(parents=True, exist_ok=True)
TR.FIXTURE = my_f / "rt"   # subdir so TR tearDown rmtree cannot wipe the TP shadow tree
TP.REPO = my_f          # CLI test's TemporaryDirectory base -> reviewer cwd
assert Path(TR.FIXTURE) == my_f / "rt"
# shadow tree: module-source read test needs ops/doris/prepare_readonly_514.py under (redirected) REPO
import hashlib as _h
src = (REPO / "ops" / "doris" / "prepare_readonly_514.py").read_bytes()
dst = my_f / "ops" / "doris" / "prepare_readonly_514.py"
dst.parent.mkdir(parents=True, exist_ok=True)
(my_f / "Temp" / "app514_ro_author" / "plan").mkdir(parents=True, exist_ok=True)
dst.write_bytes(src)
assert _h.sha256(dst.read_bytes()).hexdigest() == _h.sha256(src).hexdigest()  # same bytes

suite = unittest.TestSuite([unittest.TestLoader().loadTestsFromModule(TR),
                            unittest.TestLoader().loadTestsFromModule(TP)])
result = unittest.TextTestRunner(verbosity=0, stream=sys.stdout).run(suite)
out = {"fixture": str(my_f), "run": result.testsRun, "failures": len(result.failures),
       "errors": len(result.errors), "skipped": len(result.skipped),
       "failed_tests": [str(t[0]) for t in (result.failures + result.errors)]}
with open(CWD / "results" / "06_author_tests.json", "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print(json.dumps(out, ensure_ascii=False, indent=1))
