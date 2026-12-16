# -*- coding: utf-8 -*-
"""Step 9: run author's new 24 tests in-process, FIXTURE patched into reviewer cwd (no frozen-dir writes)."""
import json, os, sys, unittest
from pathlib import Path

REPO = r"E:\python\code\MultiAgent"
sys.path.insert(0, REPO)
sys.path.insert(0, REPO + r"\services")
sys.path.insert(0, REPO + r"\tests")

CWD = Path(__file__).resolve().parents[1]
from tests.commerce_metric_expansion import test_registry20 as TR
from tests.commerce_metric_expansion import test_query20 as TQ

# patch author fixture dir into reviewer cwd BEFORE any test writes
my_fixture = CWD / "fx"
my_fixture.parent.mkdir(parents=True, exist_ok=True)
orig_fixture = TR.FIXTURE
TR.FIXTURE = my_fixture
assert Path(TR.FIXTURE) == my_fixture

loader = unittest.TestLoader()
suite = unittest.TestSuite([loader.loadTestsFromModule(TR), loader.loadTestsFromModule(TQ)])
print("tests collected:", suite.countTestEntities() if hasattr(suite, "countTestEntities") else None)

class Res(unittest.TextTestResult):
    pass
runner = unittest.TextTestRunner(verbosity=1, stream=sys.stdout)
result = runner.run(suite)

tests_detail = []
for case, err in (result.failures + result.errors + result.skipped):
    tests_detail.append({"test": str(case), "status": "fail/error/skip"})

out = {
    "fixture_patched_to": str(my_fixture),
    "fixture_original": str(orig_fixture),
    "run": result.testsRun,
    "failures": len(result.failures),
    "errors": len(result.errors),
    "skipped": len(result.skipped),
    "failed_tests": [str(t[0]) for t in (result.failures + result.errors)],
}
with open(CWD / "results" / "09_author_tests.json", "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print(json.dumps(out, ensure_ascii=False, indent=1))
