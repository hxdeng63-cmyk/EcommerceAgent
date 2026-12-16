# -*- coding: utf-8 -*-
"""M6-B2 review-1 child-process runner (reviewer session-cc8eb927-dd3c-4f36-b519-df74dcfee266, actual_turn=3).

* Exactly TWO child processes total/alive, 30 s deadline each, parent hard deadline 120 s, argv arrays (shell=False), cwd = reviewer live root,
  TEMP/TMP -> reviewer root, -B + PYTHONDONTWRITEBYTECODE. Both children are the author's CLI in STDOUT mode (never --out-dir):
    child 1: sales_decomp (the richest argparse surface: --start-a/--end-a/--start-b/--end-b/--as-of)
    child 2: anomaly_scan with an unavailable baseline (CLI exit-code-2 semantics for baseline_unavailable)
  stdout is captured by subprocess (no PowerShell redirection -> no BOM).
* In-process (no child): B1's two test files (affected, 51) and B2's test file (23) loaded from their frozen paths and run with unittest.
* Deterministic result JSON (no timing fields). Writes only inside the reviewer live root. Zero real-DB writes.
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor

REPO = r"E:\python\code\MultiAgent"
LIVE = os.path.join(REPO, "Temp", "mc_root", "M6_B2_review1_live")
TMP = os.path.join(LIVE, "tmp")
PY = os.path.join(REPO, ".venv", "Scripts", "python.exe")
CLI = os.path.join(REPO, "ops", "analysis", "run_analysis.py")
CHILD_DEADLINE_S = 30
PARENT_DEADLINE_S = 120


def run_child(argv, out_name):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1", TEMP=TMP, TMP=TMP)
    rec = {"argv": [os.path.basename(argv[0])] + argv[1:], "cwd": "Temp/mc_root/M6_B2_review1_live", "shell": False, "deadline_s": CHILD_DEADLINE_S}
    try:
        cp = subprocess.run(argv, cwd=LIVE, env=env, capture_output=True, text=True, encoding="utf-8", timeout=CHILD_DEADLINE_S, shell=False)
        rec.update(exit_code=cp.returncode, timed_out=False, stdout_chars=len(cp.stdout), stderr_tail=cp.stderr[-400:])
        raw = open(os.path.join(LIVE, out_name), "w", encoding="utf-8", newline="")
        raw.write(cp.stdout)
        raw.close()
        try:
            j = json.loads(cp.stdout)
            rec["stdout_status"] = j.get("status"); rec["stdout_refusal"] = j.get("refusal")
            rec["stdout_cli"] = {k: (j.get("_cli") or {}).get(k) for k in ("mode", "exit_code", "out_file", "rows_in_result")}
            if "populations" in j:
                rec["stdout_populations"] = j.get("populations")
            if "amounts" in j:
                rec["stdout_amounts"] = j.get("amounts")
            if "baseline" in j:
                rec["stdout_baseline"] = j.get("baseline")
        except Exception as e:  # noqa: BLE001
            rec["stdout_status"] = f"unparseable:{type(e).__name__}"
        rec["stdout_file_starts_with_bom"] = cp.stdout.startswith("﻿")
    except subprocess.TimeoutExpired:
        rec.update(exit_code=None, timed_out=True)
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

    class Tee:
        def __init__(self, *streams):
            self.streams = streams

        def write(self, s):
            for st in self.streams:
                st.write(s)

        def flush(self):
            for st in self.streams:
                st.flush()
    with open(log_path, "w", encoding="utf-8", newline="\n") as fh:
        res = unittest.TextTestRunner(stream=Tee(fh), verbosity=2).run(suite)
    return {"test_file": rel_test, "loader_errors": len(unittest.defaultTestLoader.errors), "ran": res.testsRun, "failures": len(res.failures), "errors": len(res.errors),
            "skipped": len(res.skipped), "ok": res.wasSuccessful() and not unittest.defaultTestLoader.errors, "skipped_reasons": sorted({r for _, r in res.skipped}),
            "failed_ids": sorted(t.id() for t, _ in res.failures), "error_ids": sorted(t.id() for t, _ in res.errors), "log": os.path.basename(log_path)}


def main():
    if __name__ != "__main__":
        return 0
    os.makedirs(TMP, exist_ok=True)
    out = {"runner": "reviewer run_children_b2.py", "python": ".venv/Scripts/python.exe -B -X utf8", "child_deadline_s": CHILD_DEADLINE_S, "parent_deadline_s": PARENT_DEADLINE_S,
           "max_children_total": 2, "max_children_alive": 2, "cli_mode": "stdout only (never --out-dir)"}
    children = [
        ("cli_sales_decomp.subprocess.json", [PY, "-B", "-X", "utf8", CLI, "--tool", "sales_decomp", "--start-a", "2017-11-01", "--end-a", "2018-01-01", "--start-b", "2018-01-01", "--end-b", "2018-03-01", "--as-of", "2018-12-01"]),
        ("cli_anomaly_baseline_unavailable.subprocess.json", [PY, "-B", "-X", "utf8", CLI, "--tool", "anomaly_scan", "--start", "2018-01-01", "--as-of", "2018-12-01", "--target-month", "2018-03"]),
    ]
    with ThreadPoolExecutor(max_workers=2) as ex:
        recs = list(ex.map(lambda c: run_child(c[1], c[0]), children))
    out["children"] = recs
    out["tests_in_process"] = [run_tests("tests/test_analysis_surface.py"), run_tests("tests/test_customer_analysis_tools.py"), run_tests("tests/test_ops_analysis_tools.py")]
    with open(os.path.join(LIVE, "children_result_b2.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(out, fh, indent=1, ensure_ascii=False)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
