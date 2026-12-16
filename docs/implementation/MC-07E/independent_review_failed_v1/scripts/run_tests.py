# -*- coding: utf-8 -*-
"""Reviewer test runner: runs given unittest modules with REPO on sys.path, cwd-independent,
writes a log to reviewer C dir. Read-only on E: (python -B; TEMP redirected by caller)."""
import io, sys, unittest, os, time
from pathlib import Path
REPO = Path(r"E:\python\code\MultiAgent")
for p in (str(REPO), str(REPO / "services"), str(REPO / "api")):
    if p not in sys.path:
        sys.path.insert(0, p)
log_path = Path(sys.argv[1])
mods = sys.argv[2:]
suite = unittest.defaultTestLoader.loadTestsFromNames(mods)
buf = io.StringIO()
t0 = time.time()
res = unittest.TextTestRunner(stream=buf, verbosity=2).run(suite)
dt = time.time() - t0
text = buf.getvalue()
log_path.write_text(text, encoding="utf-8")
summary = {"modules": mods, "ran": res.testsRun, "failures": len(res.failures), "errors": len(res.errors), "skipped": len(res.skipped),
           "passed": res.testsRun - len(res.failures) - len(res.errors) - len(res.skipped), "ok": res.wasSuccessful(), "seconds": round(dt, 1),
           "log": str(log_path),
           "failure_ids": [t.id() for t, _ in res.failures], "error_ids": [t.id() for t, _ in res.errors],
           "skipped_ids": [(t.id(), r) for t, r in res.skipped]}
print("SUMMARY " + __import__("json").dumps(summary, ensure_ascii=False))
for t, tb in res.failures + res.errors:
    print("----", t.id()); print(tb[-1500:])
sys.exit(0 if res.wasSuccessful() else 1)
