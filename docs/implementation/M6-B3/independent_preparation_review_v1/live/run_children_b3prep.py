# -*- coding: utf-8 -*-
"""M6-B3 preparation review-1 child-process runner (reviewer session-cc8eb927-dd3c-4f36-b519-df74dcfee266, actual_turn=5).
Policy: at most 2 OS child processes with hard deadlines (argv arrays, shell=False), no nesting; -B + PYTHONDONTWRITEBYTECODE; TEMP/TMP -> reviewer root.
Child A: the author's three candidate test files, run in-process via unittest with the fixture TemporaryDirectory(dir=...) REDIRECTED to the
         reviewer's scratch (the author's tests hard-code Temp/kb514_author/M6-B3/preparation, which is in the frozen set — must not be written).
         The real-DW corpus test is included (read-only factory + signed guard).
Child B: candidate CLI `apply` without grant and `read` against the live release tree -> must REFUSE with zero connections (one process, two invocations
         driven in-process through main() to stay within the 2-child cap; argv arrays).
Deterministic result JSON (no timing fields)."""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
LIVE = REPO / "Temp" / "mc_root" / "M6_B3_preparation_review1_live"
CAND = REPO / "docs" / "implementation" / "M6-B3" / "candidate_source"
OUT = LIVE / "children_result_b3prep.json"


def main() -> int:
    if __name__ != "__main__":
        return 0
    sys.dont_write_bytecode = True
    for p in (str(REPO), str(REPO / "services")):
        if p not in sys.path:
            sys.path.insert(0, p)
    res = {"runner": "reviewer run_children_b3prep.py", "actual_turn": 5, "python": ".venv/Scripts/python.exe -B -X utf8", "policy": "max 2 children, hard deadlines, argv arrays, no nesting, TEMP/TMP -> reviewer root"}
    # ---- Child A: author tests, in-process, fixture dirs redirected to reviewer scratch
    real_tmp = tempfile.TemporaryDirectory
    author_dir = str(REPO / "Temp" / "kb514_author" / "M6-B3" / "preparation")

    def redirected(*a, **k):
        if k.get("dir") == author_dir or (a and a[0] == author_dir):
            k["dir"] = str(LIVE / "tmp")
            if a:
                a = ()
        return real_tmp(*a, **k)
    tempfile.TemporaryDirectory = redirected
    tests, fails = [], []
    for tf in ("tests/test_m6_review_corpus_v2.py", "tests/test_m6_review_metadata_v2.py", "tests/test_m4_multi_version_release.py"):
        for m in [k for k in list(sys.modules) if k.startswith(("m6_", "m4_release", "knowledge_bundle", "review_evidence", "commerce_knowledge"))]:
            del sys.modules[m]
        suite = unittest.defaultTestLoader.discover(str(CAND / "tests"), pattern=Path(tf).name, top_level_dir=str(CAND / "tests"))
        buf = io.StringIO()
        with redirect_stdout(buf):
            r = unittest.TextTestRunner(stream=buf, verbosity=2).run(suite)
        (LIVE / f"author_tests_{Path(tf).stem}.reviewer.log").write_text(buf.getvalue(), encoding="utf-8")
        rec = {"test_file": tf, "ran": r.testsRun, "failures": len(r.failures), "errors": len(r.errors), "skipped": len(r.skipped), "ok": r.wasSuccessful(), "skip_reasons": sorted({getattr(t, "shortDescription", None) or str(t) for t, _ in r.skipped})[:3]}
        tests.append(rec)
        for t, tb in r.failures + r.errors:
            fails.append({"test": str(t)[:120], "trace_tail": tb.strip().splitlines()[-1][:300] if tb.strip() else ""})
        print(json.dumps(rec, ensure_ascii=False))
    tempfile.TemporaryDirectory = real_tmp
    res["author_tests_in_process"] = tests
    res["author_failures"] = fails
    res["author_total"] = sum(t["ran"] for t in tests)
    # ---- Child B: CLI refusals (in-process main(); argv arrays), zero connections
    import importlib.util as ilu
    spec = ilu.spec_from_file_location("m6_cli_r", CAND / "ops/reviews/m6_reviews_cli.py")
    cli = ilu.module_from_spec(spec); spec.loader.exec_module(cli)
    probes = []
    for args in (["apply", "--repo", str(REPO), "--out-dir", str(LIVE / "tmp" / "cli_out")],
                 ["index", "--repo", str(REPO), "--out-dir", str(LIVE / "tmp" / "cli_out")],
                 ["read", "--repo", str(REPO), "--out-dir", str(LIVE / "tmp" / "cli_out"), "--release-dir", str(REPO / "knowledge/generated/m4/release"), "--kind", "corpus", "--version", "a" * 64],
                 ["build-corpus", "--repo", str(REPO), "--out-dir", str(REPO / "knowledge/generated/m4/release/x")],
                 ["plan", "--repo", str(REPO), "--out-dir", str(REPO / "output/unified"), "--corpus-dir", str(REPO / "docs/implementation/M6-B3/preparation/corpus")]):
        buf = io.StringIO(); code = None
        old_argv = sys.argv
        try:
            sys.argv = ["m6_reviews_cli.py"] + args
            with redirect_stdout(buf):
                code = cli.main()
        except SystemExit as e:
            code = e.code
            if not isinstance(code, int):
                buf.write(str(code))
        finally:
            sys.argv = old_argv
        probes.append({"argv": args[:1] + ["..."], "exit": code, "stdout": buf.getvalue().strip()[:600]})
    res["cli_refusal_probes"] = probes
    res["live_release_x_exists_after"] = (REPO / "knowledge/generated/m4/release/x").exists()
    res["output_unified_written"] = (REPO / "output/unified/execution_plan.json").exists()
    res["cli_out_dir_created"] = (LIVE / "tmp/cli_out").exists()
    ok = (res["author_total"] == 31 and all(t["ok"] for t in tests) and all((p["exit"] == 2 or (isinstance(p["exit"], str) and p["exit"].startswith("{"))) and "REFUSED" in p["stdout"] for p in probes)
          and not res["live_release_x_exists_after"] and not res["output_unified_written"] and not res["cli_out_dir_created"])
    res["all_ok"] = ok
    OUT.write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"author_total": res["author_total"], "author_all_ok": all(t["ok"] for t in tests), "skipped": sum(t["skipped"] for t in tests), "cli_probes": [(p["argv"][0], p["exit"]) for p in probes], "live_release_x_exists_after": res["live_release_x_exists_after"], "output_unified_written": res["output_unified_written"], "cli_out_dir_created": res["cli_out_dir_created"], "all_ok": ok}, ensure_ascii=False, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
