# -*- coding: utf-8 -*-
"""MC-07D step9: run author's 2 new test modules in-process; FIXTURE patched into reviewer cwd f/."""
import json, sys, unittest
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07d_review_v1")
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "services"))

import tests.test_metric_chain_integration as TC
import tests.test_metric_fact_guard as TG

my_fix = CWD / "f"
TC.FIXTURE = my_fix
TG.FIXTURE = my_fix
assert Path(TC.FIXTURE) == my_fix and Path(TG.FIXTURE) == my_fix

loader = unittest.TestLoader()
suite = unittest.TestSuite([loader.loadTestsFromModule(TC), loader.loadTestsFromModule(TG)])
runner = unittest.TextTestRunner(verbosity=0, stream=sys.stdout)
result = runner.run(suite)
out = {"fixture": str(my_fix), "run": result.testsRun, "failures": len(result.failures),
       "errors": len(result.errors), "skipped": len(result.skipped),
       "failed_tests": [str(t[0]) for t in (result.failures + result.errors)]}
with open(CWD / "results" / "09_author_tests.json", "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print(json.dumps(out, ensure_ascii=False, indent=1))
