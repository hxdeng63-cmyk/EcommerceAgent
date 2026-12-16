# -*- coding: utf-8 -*-
"""APP514-r2 step6: author's 20 tests; FIXTURE/tempdir-base redirected into reviewer cwd (no E: writes)."""
import hashlib, json, sys, unittest
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\app514_roplan_review_r2")
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "services")); sys.path.insert(0, str(REPO / "ops" / "doris"))

import tests.test_commerce_runtime_readonly as TR
import tests.test_readonly_514_plan as TP

rt = CWD / "f" / "rt"
(rt / "Temp" / "app514_ro_author" / "plan" / "revision2").mkdir(parents=True, exist_ok=True)
TR.FIXTURE = rt / "rtfix"   # subdir: TR tearDown rmtree must not wipe TP shadow tree
TP.REPO = rt
# shadow same-byte source for the module-source read test
src = (REPO / "ops" / "doris" / "prepare_readonly_514.py").read_bytes()
dst = rt / "ops" / "doris" / "prepare_readonly_514.py"
dst.parent.mkdir(parents=True, exist_ok=True)
dst.write_bytes(src)
assert hashlib.sha256(dst.read_bytes()).hexdigest() == hashlib.sha256(src).hexdigest()
for rel in ("docs/implementation/APP514-RO-PLAN/revision2/plan.json",
            "docs/implementation/APP514-RO-PLAN/revision2/planned_statements.sql"):
    s2 = (REPO / rel).read_bytes()
    d2 = rt / rel
    d2.parent.mkdir(parents=True, exist_ok=True)
    d2.write_bytes(s2)

suite = unittest.TestSuite([unittest.TestLoader().loadTestsFromModule(TR),
                            unittest.TestLoader().loadTestsFromModule(TP)])
result = unittest.TextTestRunner(verbosity=0, stream=sys.stdout).run(suite)
out = {"fixture_root": str(rt), "run": result.testsRun, "failures": len(result.failures),
       "errors": len(result.errors), "skipped": len(result.skipped),
       "failed_tests": [str(t[0]) for t in (result.failures + result.errors)]}
with open(CWD / "results" / "06_author_tests.json", "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print(json.dumps(out, ensure_ascii=False, indent=1))
