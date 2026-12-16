# -*- coding: utf-8 -*-
"""M6-B3 revision3 COMBINED runner (ONE child process for the whole phase — IC12).

Runs, in this single process and in mixed import order:
  * all candidate test suites via unittest (5 files) — including the combined import-order test;
  * in-process CLI probes: m6_execute_cli.main([...]) with fixture argv/temp paths (no CLI subprocesses).
Logs exact argv / start / end / exit / deadline for each unit to the scratch dir. -B, no caches, no nested subprocesses.
"""
from __future__ import annotations

import argparse
import io
import json
import sys
import time
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
CAND = REPO / "docs/implementation/M6-B3/candidate_source"
TESTS = CAND / "tests"
LOG = Path(__file__).resolve().parent / "combined_run.jsonl"


def log_unit(unit, argv, started, ended, exit_code, extra=None):
    rec = {"unit": unit, "argv": argv, "started_at": started, "ended_at": ended, "exit_code": exit_code, "deadline_s": 600, **(extra or {})}
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser(); ap.add_argument("--scratch", required=True); ap.add_argument("--deadline", type=int, default=600)
    a = ap.parse_args()
    sys.path.insert(0, str(TESTS))                                 # the runner's own process only (never the live app)
    t0 = time.time(); deadline = t0 + a.deadline
    suites = ["test_m6_authority_v2", "test_m6_review_metadata_v2", "test_m4_multi_version_release", "test_m6_review_execution_v2", "test_m6_review_provisioning_v2"]
    results = {}
    # mixed import order: load test modules explicitly in a non-alphabetical order (the import-order test checks sys.path remains clean)
    for name in ["test_m4_multi_version_release", "test_m6_review_provisioning_v2", "test_m6_authority_v2", "test_m6_review_execution_v2", "test_m6_review_metadata_v2"]:
        __import__(name)
    loader = unittest.TestLoader()
    all_tests = unittest.TestSuite()
    for name in suites:
        all_tests.addTests(loader.loadTestsFromName(name))
    stream = io.StringIO()
    started = datetime.now(timezone.utc).isoformat()
    res = unittest.TextTestRunner(stream=stream, verbosity=2).run(all_tests)
    ended = datetime.now(timezone.utc).isoformat()
    Path(a.scratch, "combined_unittest.log").write_text(stream.getvalue(), encoding="utf-8")
    results["unittest"] = {"ran": res.testsRun, "failures": len(res.failures), "errors": len(res.errors), "skipped": len(res.skipped), "ok": res.wasSuccessful()}
    log_unit("unittest(5 suites, mixed import order)", ["-m", "unittest", *suites], started, ended, 0 if res.wasSuccessful() else 1, results["unittest"])
    # ---- in-process CLI probes (production CLI main(); no subprocess) ----
    import importlib.util as ilu
    spec = ilu.spec_from_file_location("m6_execute_cli_runner", str(CAND / "ops/reviews/m6_execute_cli.py")); cli = ilu.module_from_spec(spec); sys.modules[spec.name] = cli; spec.loader.exec_module(cli)
    scratch = Path(a.scratch).resolve()
    probes = {
        "cli_repo_redirection": ["plan", "--repo", str(REPO / "docs"), "--plan", str(scratch / "nope.json"), "--out-dir", str(scratch / "cli_out")],
        "cli_plan_without_file": ["plan", "--plan", str(scratch / "nope.json"), "--out-dir", str(scratch / "cli_out")],
        "cli_load_no_grant": ["load", "--plan", str(scratch / "nope.json"), "--out-dir", str(scratch / "cli_out")],
        "cli_index_no_grant": ["index", "--plan", str(scratch / "nope.json"), "--out-dir", str(scratch / "cli_out")],
        "cli_release_no_grant": ["release", "--out-dir", str(scratch / "cli_out")],
        "cli_provision_no_grant": ["provision", "--out-dir", str(scratch / "cli_out")],
        "cli_publish_no_grant": ["publish", "--out-dir", str(scratch / "cli_out")],
        "cli_live_path": ["plan", "--plan", str(scratch / "nope.json"), "--out-dir", str(REPO / "knowledge/generated/m4/release/x")],
    }
    cli_results = {}
    for name, argv in probes.items():
        buf = io.StringIO(); s = datetime.now(timezone.utc).isoformat()
        with redirect_stdout(buf):
            try:
                code = cli.main(argv)
            except SystemExit as e:                                   # PATH_FORBIDDEN raises SystemExit(<json string>) from the path guard
                if isinstance(e.code, str):
                    try:
                        parsed_exit = json.loads(e.code)
                        out_lines = buf.getvalue().strip().splitlines()
                        buf.write("\n" + json.dumps(parsed_exit))     # normalize: make the guard's JSON visible to the parser below
                    except ValueError:
                        pass
                code = int(e.code) if isinstance(e.code, int) else 2
        e = datetime.now(timezone.utc).isoformat()
        out = buf.getvalue().strip().splitlines()[-1] if buf.getvalue().strip() else ""
        try:
            parsed = json.loads(out)
        except ValueError:
            parsed = {"raw": out[:160]}
        cli_results[name] = {"exit": code, "code": parsed.get("code"), "connections_opened": parsed.get("connections_opened")}
        log_unit(name, ["m6_execute_cli.py", *argv], s, e, code, {"code": parsed.get("code")})
    expected = {"cli_repo_redirection": "repo_redirection_refused", "cli_plan_without_file": "plan_missing", "cli_load_no_grant": "registry_not_anchored", "cli_index_no_grant": "registry_not_anchored",
                "cli_release_no_grant": "registry_not_anchored", "cli_provision_no_grant": "registry_not_anchored", "cli_publish_no_grant": "registry_not_anchored", "cli_live_path": "PATH_FORBIDDEN"}
    probes_ok = all(cli_results[k]["exit"] == 2 and cli_results[k]["code"] == v for k, v in expected.items())
    summary = {"phase": "execution_implementation", "revision": 3, "actual_turn": 7, "child_processes": 1, "unittest": results["unittest"], "cli_probes": cli_results, "cli_probes_expected": expected, "cli_probes_ok": probes_ok,
               "elapsed_s": round(time.time() - t0, 3), "deadline_hit": time.time() > deadline}
    Path(a.scratch, "combined_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if results["unittest"]["ok"] and probes_ok else 1


if __name__ == "__main__":
    sys.exit(main())
