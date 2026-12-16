# -*- coding: utf-8 -*-
"""APP514 step6b: run live affected test modules (connector 12 + planner 8) with redirects into reviewer cwd."""
import hashlib, json, sys, unittest
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\app514_roexec_review_v1")
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "services")); sys.path.insert(0, str(REPO / "ops" / "doris"))
import tests.test_commerce_runtime_readonly as TR
import tests.test_readonly_514_plan as TP

rt = CWD / "f" / "rt"
(rt / "Temp" / "app514_ro_author" / "plan" / "revision2").mkdir(parents=True, exist_ok=True)
(rt / "docs" / "implementation" / "APP514-RO-PLAN" / "revision2").mkdir(parents=True, exist_ok=True)
TR.FIXTURE = rt / "rtfix"
TP.REPO = rt
for rel in ("ops/doris/prepare_readonly_514.py",
            "docs/implementation/APP514-RO-PLAN/revision2/plan.json",
            "docs/implementation/APP514-RO-PLAN/revision2/planned_statements.sql"):
    d2 = rt / rel; d2.parent.mkdir(parents=True, exist_ok=True); d2.write_bytes((REPO / rel).read_bytes())

suite = unittest.TestSuite([unittest.TestLoader().loadTestsFromModule(TR),
                            unittest.TestLoader().loadTestsFromModule(TP)])
result = unittest.TextTestRunner(verbosity=0, stream=sys.stdout).run(suite)
out = {"fixture_root": str(rt), "run": result.testsRun, "failures": len(result.failures),
       "errors": len(result.errors), "skipped": len(result.skipped),
       "failed_tests": [str(t[0]) for t in (result.failures + result.errors)],
       "note": "live sources under EXEC freeze; connector/planner/test bytes = APP514-RO-PLAN r2 (witness-equal)"}
with open(CWD / "results" / "06_author_tests.json", "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print(json.dumps(out, ensure_ascii=False, indent=1))
