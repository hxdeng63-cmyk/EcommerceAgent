# -*- coding: utf-8 -*-
"""MC-07D-r2 step r5: run author's updated integration tests in-process, FIXTURE patched to reviewer cwd."""
import json, sys, unittest
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07d_review_v1")
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "services"))
import tests.test_metric_chain_integration as TC

my_fix = CWD / "revision2" / "f"
my_fix.mkdir(parents=True, exist_ok=True)
TC.FIXTURE = my_fix
assert Path(TC.FIXTURE) == my_fix

suite = unittest.TestLoader().loadTestsFromModule(TC)
runner = unittest.TextTestRunner(verbosity=0, stream=sys.stdout)
result = runner.run(suite)
out = {"fixture": str(my_fix), "run": result.testsRun, "failures": len(result.failures),
       "errors": len(result.errors), "skipped": len(result.skipped),
       "failed_tests": [str(t[0]) for t in (result.failures + result.errors)],
       "new_desc_tests_present": sorted(n for n in TC.__dict__ if n.startswith("test_") and any(k in n for k in ("m19_block", "m10_block", "m11_block", "normal_reports", "does_not_mutate", "raw_provenance_tamper")))}
with open(CWD / "revision2" / "results" / "r5_author_tests.json", "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print(json.dumps(out, ensure_ascii=False, indent=1))
