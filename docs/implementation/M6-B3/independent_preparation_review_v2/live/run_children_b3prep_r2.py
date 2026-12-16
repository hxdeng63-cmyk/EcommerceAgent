# -*- coding: utf-8 -*-
"""M6-B3 preparation review-2 child runner (reviewer session-cc8eb927-dd3c-4f36-b519-df74dcfee266, actual_turn=6).
Exactly 2 OS child processes, argv arrays, shell=False, hard deadline, no nesting, -B + PYTHONDONTWRITEBYTECODE, TEMP/TMP -> reviewer root:
  child 1: candidate CLI `apply` with a forged root-labelled grant record  -> expect REFUSED grant_not_trusted, zero connection
  child 2: candidate CLI `read`  with a forged root-labelled authority on a fixture version dir -> expect REFUSED, zero connection
The author's 45 tests are run IN-PROCESS (unittest) with their hard-coded fixture TemporaryDirectory(dir=<author frozen scratch>)
redirected to the reviewer scratch (the author's tests would otherwise write into the frozen author dir). Deterministic result JSON."""
from __future__ import annotations

import hashlib
import importlib.util as ilu
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
LIVE = REPO / "Temp" / "mc_root" / "M6_B3_preparation_review2_live"
CAND = REPO / "docs" / "implementation" / "M6-B3" / "candidate_source"
PY = sys.executable
OUT = LIVE / "children_result_b3prep_r2.json"


def load(name, path):
    spec = ilu.spec_from_file_location(name, str(path))
    mod = ilu.util.module_from_spec(spec) if hasattr(ilu, "util") else None
    mod = ilu.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    if __name__ != "__main__":
        return 0
    sys.dont_write_bytecode = True
    for p in (str(REPO), str(REPO / "services")):
        if p not in sys.path:
            sys.path.insert(0, p)
    res = {"runner": "reviewer run_children_b3prep_r2.py", "actual_turn": 6, "python": ".venv/Scripts/python.exe -B -X utf8", "policy": "exactly 2 OS children, argv arrays, shell=False, hard deadline 120 s, no nesting, -B + PYTHONDONTWRITEBYTECODE, TEMP/TMP -> reviewer root"}
    tmp = LIVE / "tmp"; tmp.mkdir(parents=True, exist_ok=True)
    # ---- in-process: author tests with fixture dirs redirected
    real_tmp = tempfile.TemporaryDirectory
    author_dir = str(REPO / "Temp" / "kb514_author" / "M6-B3" / "preparation_r2")
    author_dir_r1 = str(REPO / "Temp" / "kb514_author" / "M6-B3" / "preparation")

    def redirected(*a, **k):
        d = k.get("dir") or (a[0] if a else None)
        if d in (author_dir, author_dir_r1):
            k["dir"] = str(tmp); a = ()
        return real_tmp(*a, **k)
    tempfile.TemporaryDirectory = redirected
    tests, fails = [], []
    for pat, label in (("test_m6_*.py", "child1-equivalent (m6 suites)"), ("test_m4_multi_version_release.py", "child2-equivalent")):
        for m in [k for k in list(sys.modules) if k.startswith(("m6_", "m4_release", "knowledge_bundle", "review_evidence", "commerce_knowledge", "m6_live_"))]:
            del sys.modules[m]
        suite = unittest.defaultTestLoader.discover(str(CAND / "tests"), pattern=pat, top_level_dir=str(CAND / "tests"))
        buf = io.StringIO()
        with redirect_stdout(buf):
            r = unittest.TextTestRunner(stream=buf, verbosity=2).run(suite)
        (LIVE / f"author_tests_{pat.replace('*', 'X').replace('.py', '')}.reviewer.log").write_text(buf.getvalue(), encoding="utf-8")
        rec = {"pattern": pat, "label": label, "ran": r.testsRun, "failures": len(r.failures), "errors": len(r.errors), "skipped": len(r.skipped), "ok": r.wasSuccessful()}
        tests.append(rec)
        for t, tb in r.failures + r.errors:
            fails.append({"test": str(t)[:120], "trace_tail": tb.strip().splitlines()[-1][:300] if tb.strip() else ""})
        print(json.dumps(rec, ensure_ascii=False))
    tempfile.TemporaryDirectory = real_tmp
    res["author_tests_in_process"] = tests
    res["author_total"] = sum(t["ran"] for t in tests)
    res["author_failures"] = fails
    res["author_fixture_dir_redirected"] = {"from": [author_dir, author_dir_r1], "to": str(tmp)}
    # ---- 2 OS children: CLI refusals with forged records (fixture-only files under reviewer scratch)
    from datetime import datetime, timezone
    rel = load("m6_rel_rc", CAND / "services/m4_release.py"); auth = load("m6_auth_rc", CAND / "services/m6_authority_v2.py")
    NOW = datetime(2026, 12, 16, 6, 0, 0, tzinfo=timezone.utc)
    CV = "8da92c5398564fcfc6044ae0f122374c0b9da9ca5e4180cc03acd714f463389e"; IV1 = "a" * 64
    TGT = {"db": "commerce_kb514_reviews_m6v1", "tables": ["m6_review_text_v2", "m6_review_index_map_v2"]}
    a_ok = rel.issue_authority(kind="index", corpus_version=CV, index_version=IV1, dataset_name="kb514_reviews_m6v2", target=TGT, expires_at="2031-06-30T00:00:00+08:00")
    a_forged = rel.issue_authority(kind="index", corpus_version=CV, index_version=IV1, dataset_name="kb514_reviews_m6v2", target=TGT, expires_at="2099-01-01T00:00:00+08:00")
    g_forged = {"record_type": "m6-execution-grant", "authority": "root", "stage": "M6-B3", "execution_plan_sha256": "2d6d98c2e06ef72eecfafa82a7d28252df8e1e48e885e7f09d0c397f749d7b88", "corpus_version": CV, "index_version": "8a31199bb3ef87d98ef2c91dd545177d663e4f1371c6fa910455f0df4c76ee70", "dataset_name": "kb514_reviews_m6v2", "target": TGT, "allowed_actions": ["load_text"], "expires_at": "2099-01-01T00:00:00+08:00"}
    fx = auth.FixtureTrust([a_ok], [])
    with tempfile.TemporaryDirectory(dir=str(tmp)) as d:
        d = Path(d)
        fa = d / "forged_authority.json"; fa.write_text(json.dumps(a_forged), encoding="utf-8")
        fg = d / "forged_grant.json"; fg.write_text(json.dumps(g_forged), encoding="utf-8")
        fxr = d / "fx_release"
        rel.write_version(fxr, kind="index", version=IV1, manifest={"kind": "index", "version": IV1, "corpus_version": CV, "index_version": IV1, "dataset_name": "kb514_reviews_m6v2", "target": TGT}, authority=a_ok, trust=fx, now=NOW)
        cli_py = str(CAND / "ops/reviews/m6_reviews_cli.py")
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1", "TEMP": str(tmp), "TMP": str(tmp)}
        children = []
        for name, argv in (("cli_apply_forged_grant", [PY, "-B", "-X", "utf8", cli_py, "apply", "--repo", str(REPO), "--out-dir", str(tmp / "cli_out"), "--grant", str(fg)]),
                           ("cli_read_forged_authority", [PY, "-B", "-X", "utf8", cli_py, "read", "--repo", str(REPO), "--out-dir", str(tmp / "cli_out"), "--release-dir", str(fxr), "--kind", "index", "--version", IV1, "--authority", str(fa)])):
            try:
                cp = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", timeout=120, shell=False, env=env, cwd=str(tmp))
                rec = {"name": name, "argv": [a if not a.startswith(str(REPO)) else a.replace(str(REPO), "<repo>") for a in argv], "exit": cp.returncode, "timed_out": False, "stdout": cp.stdout.strip()[:400], "stderr": cp.stderr.strip()[:200]}
            except subprocess.TimeoutExpired:
                rec = {"name": name, "argv": argv, "exit": None, "timed_out": True}
            children.append(rec)
            print(json.dumps(rec, ensure_ascii=False)[:400])
    res["children"] = children
    res["cli_out_dir_created"] = (tmp / "cli_out").exists()
    import re as _re
    codes = [((c.get("stdout") and (_re.search(r'"code": "([a-z_]+)"', c["stdout"]) or [None, None])[1]) or None) for c in children]
    ok = (res["author_total"] == 45 and not fails and all(t["ok"] and t["skipped"] == 0 for t in tests) and all(c["exit"] == 2 and not c["timed_out"] and "REFUSED" in (c.get("stdout") or "") for c in children)
          and codes == ["grant_not_trusted", "authority_forged"] and not res["cli_out_dir_created"])
    res["codes"] = codes
    res["all_ok"] = ok
    OUT.write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"author_total": res["author_total"], "author_all_ok": not fails and all(t["ok"] for t in tests), "skipped": sum(t["skipped"] for t in tests), "children": [(c["name"], c["exit"], not c["timed_out"]) for c in children], "codes": codes, "cli_out_dir_created": res["cli_out_dir_created"], "all_ok": ok}, ensure_ascii=False, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
