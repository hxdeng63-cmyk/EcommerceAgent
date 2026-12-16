# -*- coding: utf-8 -*-
"""R2 reviewer test runner (unittest modules; REPO on sys.path; log to r2). Model HTTP blocked (zero external model HTTP)."""
import io, sys, unittest, time, json
from pathlib import Path
REPO = Path(r"E:\python\code\MultiAgent")
for p in (str(REPO), str(REPO / "services"), str(REPO / "api")):
    if p not in sys.path:
        sys.path.insert(0, p)
sys.path.insert(0, str(Path(__file__).resolve().parent))
from rv_common import block_model_http  # noqa
log_path = Path(sys.argv[1]); mods = sys.argv[2:]
p1, p2, blocked = block_model_http(); p1.start(); p2.start()
suite = unittest.defaultTestLoader.loadTestsFromNames(mods)
buf = io.StringIO(); t0 = time.time()
res = unittest.TextTestRunner(stream=buf, verbosity=2).run(suite)
dt = time.time() - t0; text = buf.getvalue(); log_path.parent.mkdir(parents=True, exist_ok=True)
log_path.write_text(text + f"\nMODEL_HTTP_BLOCKED_CALLS={blocked['n']}\n", encoding="utf-8")
summary = {"modules": mods, "ran": res.testsRun, "failures": len(res.failures), "errors": len(res.errors), "skipped": len(res.skipped),
           "passed": res.testsRun - len(res.failures) - len(res.errors) - len(res.skipped), "ok": res.wasSuccessful(), "seconds": round(dt, 1),
           "log": str(log_path), "model_http_blocked_calls": blocked["n"],
           "failure_ids": [t.id() for t, _ in res.failures], "error_ids": [t.id() for t, _ in res.errors], "skipped_ids": [(t.id(), r) for t, r in res.skipped]}
print("SUMMARY " + json.dumps(summary, ensure_ascii=False))
for t, tb in res.failures + res.errors:
    print("----", t.id()); print(tb[-1200:])
p1.stop(); p2.stop()
sys.exit(0 if res.wasSuccessful() else 1)
