# -*- coding: utf-8 -*-
"""M6-B1 review-1 child-process runner (reviewer session-cc8eb927-dd3c-4f36-b519-df74dcfee266, actual_turn=1).

* Exactly TWO child processes in total, never more than two alive, each with a 30 s deadline, parent hard deadline 120 s,
  argv arrays (shell=False), cwd = reviewer live root, TEMP/TMP redirected into the reviewer root, -B + PYTHONDONTWRITEBYTECODE.
  Child 1: the author's CLI as a REAL subprocess for rfm_segment in stdout mode (no --out-dir => zero file writes).
  Child 2: the author's CLI as a REAL subprocess for customer_cohort_retention in stdout mode.
* In-process (no child): the author's two unittest files are loaded from their frozen paths and run with unittest
  (pytest is not installed in the venv; -B prevents __pycache__ writes). Logs go to the reviewer root only.
* Writes only into the reviewer live root. Zero real-database writes (CLI path = signed readonly factory + sql_guard).
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

REPO = r"E:\python\code\MultiAgent"
LIVE = os.path.join(REPO, "Temp", "mc_root", "M6_B2_review2_live")
TMP = os.path.join(LIVE, "tmp")
PY = os.path.join(REPO, ".venv", "Scripts", "python.exe")
CLI = os.path.join(REPO, "ops", "analysis", "run_analysis.py")
CHILD_DEADLINE_S = 30
PARENT_DEADLINE_S = 120


def run_child(argv, out_name):
    t0 = time.time()
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1", TEMP=TMP, TMP=TMP)
    rec = {"argv": [os.path.basename(argv[0])] + argv[1:], "cwd": LIVE, "shell": False, "deadline_s": CHILD_DEADLINE_S}
    try:
        cp = subprocess.run(argv, cwd=LIVE, env=env, capture_output=True, text=True, encoding="utf-8", timeout=CHILD_DEADLINE_S, shell=False)
        rec.update(exit_code=cp.returncode, timed_out=False, stdout_bytes=len(cp.stdout), stderr_tail=cp.stderr[-600:])
        with open(os.path.join(LIVE, out_name), "w", encoding="utf-8") as fh:
            fh.write(cp.stdout)
        try:
            rec["stdout_json_status"] = json.loads(cp.stdout).get("status")
            rec["stdout_json_refusal"] = json.loads(cp.stdout).get("refusal")
        except Exception as e:  # noqa: BLE001
            rec["stdout_json_status"] = f"unparseable:{type(e).__name__}"
    except subprocess.TimeoutExpired as e:
        rec.update(exit_code=None, timed_out=True, stdout_bytes=len(e.stdout or ""), stderr_tail=(e.stderr or "")[-600:] if isinstance(e.stderr, str) else "")
    rec["elapsed_s"] = round(time.time() - t0, 2)
    return rec


def run_tests(rel_test):
    path = os.path.join(REPO, *rel_test.split("/"))
    name = os.path.basename(rel_test)[:-3]
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    suite = unittest.defaultTestLoader.loadTestsFromModule(mod)
    log_path = os.path.join(LIVE, name + ".reviewer.log")
    rec = {"test_file": rel_test, "loader_errors": len(unittest.defaultTestLoader.errors), "log": os.path.basename(log_path)}

    class Tee:
        def __init__(self, *streams):
            self.streams = streams

        def write(self, s):
            for st in self.streams:
                st.write(s)

        def flush(self):
            for st in self.streams:
                st.flush()
    with open(log_path, "w", encoding="utf-8") as fh:
        res = unittest.TextTestRunner(stream=Tee(fh, sys.stdout), verbosity=2).run(suite)
    rec.update(ran=res.testsRun, failures=len(res.failures), errors=len(res.errors), skipped=len(res.skipped), ok=res.wasSuccessful() and not unittest.defaultTestLoader.errors,
               skipped_reasons=sorted({reason for _, reason in res.skipped}), failed_ids=[t.id() for t, _ in res.failures], error_ids=[t.id() for t, _ in res.errors])
    return rec


def main():
    if __name__ != "__main__":
        return 0
    os.makedirs(TMP, exist_ok=True)
    out = {"runner": "reviewer run_children_r2.py", "actual_turn": 4, "python": ".venv/Scripts/python.exe -B -X utf8", "child_deadline_s": CHILD_DEADLINE_S, "parent_deadline_s": PARENT_DEADLINE_S, "max_children_total": 2, "max_children_alive": 2}
    children = [
        ("cli_logistics_2016-12-15.subprocess.json", [PY, "-B", "-X", "utf8", CLI, "--tool", "logistics_compare", "--start", "2016-09-15", "--as-of", "2016-12-15"]),
        ("cli_anomaly_2017-06-01.subprocess.json", [PY, "-B", "-X", "utf8", CLI, "--tool", "anomaly_scan", "--start", "2016-09-01", "--as-of", "2017-06-01", "--target-month", "2017-05"]),
    ]
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=2) as ex:
        futs = [ex.submit(run_child, argv, nm) for nm, argv in children]
        recs = []
        for f in futs:
            remaining = max(1.0, PARENT_DEADLINE_S - (time.time() - t0))
            recs.append(f.result(timeout=remaining))
    out["children"] = recs
    out["children_elapsed_s"] = round(time.time() - t0, 2)
    out["tests_in_process"] = [run_tests("tests/test_analysis_surface.py"), run_tests("tests/test_customer_analysis_tools.py"), run_tests("tests/test_ops_analysis_tools.py")]
    out["elapsed_s"] = round(time.time() - t0, 2)
    json.dump(out, open(os.path.join(LIVE, "children_result_r2.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("\n== children_result.json ==")
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
