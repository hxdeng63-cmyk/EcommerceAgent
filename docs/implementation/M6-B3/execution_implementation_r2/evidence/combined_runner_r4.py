# -*- coding: utf-8 -*-
"""M6-B3 r4 combined verification runner — ONE child process (serial; hard deadline 600 s).

What it does (all IN-PROCESS, nothing nested):
  1. runs every r4 unittest suite by file path (no sys.path insertion) — EXCEPT `RealDwCorpusTests` (copy_only corpus test): it would open the real f92 DW SELECT
     connection and write under the old author's preparation tree; r4 forbids real DB connections and writes outside the author's scope. The frozen accepted
     corpus evidence (42687 / 22 batches / legacy-800 reconciliation) is reused, not rebuilt.
  2. redirects any TemporaryDirectory that targets a dir outside the author's allowed output dirs to the r4 scratch (counted + reported).
  3. exercises the production CLIs in-process with the REAL root anchor (registries=null): plan generation (r4 execution_plan.json + receipt + planned_statements.sql),
     execute-CLI plan check and the registry_not_anchored refusals (zero adapters).
  4. writes evidence/combined_summary.json + evidence/process_log.json (argv/PID/start/end/exit/deadline).
"""
from __future__ import annotations

import hashlib
import importlib.util as _ilu
import io
import json
import os
import sys
import tempfile
import threading
import time
import traceback
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path

REPO = Path("E:/python/code/MultiAgent")
CAND = REPO / "docs/implementation/M6-B3/candidate_source_r4"
OUT = REPO / "docs/implementation/M6-B3/execution_implementation_r2"
EVID = OUT / "evidence"
SCRATCH = REPO / "Temp/kb514_author/M6-B3/execution_implementation_r2/scratch"
ALLOWED_TMP = (REPO / "docs/implementation/M6-B3/execution_implementation_r2", REPO / "Temp/kb514_author/M6-B3/execution_implementation_r2")
DEADLINE_S = 600
FROZEN_CORPUS = REPO / "docs/implementation/M6-B3/preparation/corpus"
SUITES = ["test_m4_multi_version_release.py", "test_m6_authority_v2.py", "test_m6_review_metadata_v2.py", "test_m6_review_corpus_v2.py",
          "test_m6_review_execution_v2.py", "test_m6_review_provisioning_v2.py", "test_m6_review_operator_v2.py"]
EXCLUDED_CLASSES = {"RealDwCorpusTests": "real f92 DW SELECT connection + temp dir under the old author's preparation tree (forbidden in r4; frozen corpus evidence reused)"}

T0 = time.time(); START_ISO = datetime.now(timezone.utc).isoformat(); PID = os.getpid()
ACTUAL_TURN = int(os.environ.get("M6_R4_ACTUAL_TURN", "3"))                                           # actual3 = verification closure (report revision 5)
ROUND_NOTE = os.environ.get("M6_R4_ROUND_NOTE", "")                                                   # fix rationale / diff reason for THIS launch (recorded in the ledger)
log = {"record_type": "m6_b3_r4_process_log", "producer_session": "session-97d04c99-5270-4a8a-b1b7-a1de45995953", "actual_turn": ACTUAL_TURN, "pid": PID,
       "argv": [sys.executable, "-B"] + list(sys.argv), "start_utc": START_ISO, "deadline_s": DEADLINE_S, "deadline_at_utc": None,
       "env": {"PYTHONDONTWRITEBYTECODE": os.environ.get("PYTHONDONTWRITEBYTECODE"), "dont_write_bytecode": sys.dont_write_bytecode},
       "nested_subprocesses": 0, "tempdir_redirects": [], "excluded_test_classes": EXCLUDED_CLASSES, "phases": [], "round_note": ROUND_NOTE}
log["deadline_at_utc"] = datetime.fromtimestamp(time.time() + DEADLINE_S, tz=timezone.utc).isoformat()


def _finish(exit_code: int, extra: dict) -> None:
    log["end_utc"] = datetime.now(timezone.utc).isoformat(); log["elapsed_s"] = round(time.time() - T0, 3); log["exit_code"] = exit_code
    log["deadline_hit"] = bool(extra.get("deadline_hit"))
    EVID.mkdir(parents=True, exist_ok=True)
    (EVID / "process_log.json").write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")
    rounds_p = EVID / "process_rounds_r4.json"                                                      # append-only round ledger (every launch, every failed round)
    rounds = json.loads(rounds_p.read_text(encoding="utf-8")) if rounds_p.is_file() else {"record_type": "m6_b3_r4_process_rounds", "rounds": []}
    rnd = next((r["round"] for r in rounds["rounds"] if r.get("pid") == PID and r.get("start_utc") == START_ISO), None)
    if rnd is None:
        rnd = len(rounds["rounds"]) + 1
        rounds["rounds"].append({"round": rnd, "actual_turn": ACTUAL_TURN, "pid": PID, "argv": log["argv"], "start_utc": START_ISO, "end_utc": log["end_utc"], "elapsed_s": log["elapsed_s"],
                                 "exit_code": exit_code, "deadline_s": DEADLINE_S, "deadline_at_utc": log["deadline_at_utc"], "deadline_hit": log["deadline_hit"],
                                 "unittest": {k: v for k, v in (summary.get("unittest") or {}).items() if k in ("ran", "failures", "errors", "skipped", "ok")} if 'summary' in globals() else None,
                                 "cli_probes_ok": summary.get("cli_probes_ok") if 'summary' in globals() else None, "ok": summary.get("ok") if 'summary' in globals() else None,
                                 "plan_digest_check_receipt": summary.get("plan_digest_check_receipt") if 'summary' in globals() else None,
                                 "plan_consistent": summary.get("plan_consistent") if 'summary' in globals() else None, "note": ROUND_NOTE or extra.get("note", "")})
        rounds_p.write_text(json.dumps(rounds, ensure_ascii=False, indent=1), encoding="utf-8")
    hist = EVID / "history"; hist.mkdir(exist_ok=True)                                                 # per-round evidence kept (never overwritten by a later round)
    for name in ("combined_summary.json", "process_log.json", "unittest_output.txt"):
        src = EVID / name
        if src.is_file() and not (hist / f"round{rnd}_{name}").exists():
            (hist / f"round{rnd}_{name}").write_bytes(src.read_bytes())


def _watchdog():
    time.sleep(DEADLINE_S + 1)
    if not log.get("end_utc"):
        _finish(3, {"deadline_hit": True})
        os._exit(3)


threading.Thread(target=_watchdog, daemon=True).start()

# ---- temp-dir guard: never write outside the author's allowed output dirs
_orig_td = tempfile.TemporaryDirectory
_redirects = []


def _guarded_td(*a, **k):
    d = k.get("dir")
    if d is not None and not any(Path(d).resolve(strict=False).is_relative_to(p.resolve(strict=False)) for p in ALLOWED_TMP):
        _redirects.append(str(d)); k["dir"] = SCRATCH
    elif d is None:
        k["dir"] = SCRATCH
    return _orig_td(*a, **k)


def _guarded_mkdtemp(suffix=None, prefix=None, dir=None, *extra):        # tempfile.TemporaryDirectory passes (suffix, prefix, dir) positionally
    if dir is not None and not any(Path(dir).resolve(strict=False).is_relative_to(p.resolve(strict=False)) for p in ALLOWED_TMP):
        _redirects.append(str(dir))
    return _orig_mkdtemp(suffix, prefix, SCRATCH, *extra)


_orig_mkdtemp = tempfile.mkdtemp
tempfile.TemporaryDirectory = _guarded_td
tempfile.mkdtemp = _guarded_mkdtemp
SCRATCH.mkdir(parents=True, exist_ok=True)


def _load(name, path):
    spec = _ilu.spec_from_file_location(name, str(path)); mod = _ilu.module_from_spec(spec); sys.modules[name] = mod; spec.loader.exec_module(mod); return mod


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


summary = {"record_type": "m6_b3_r4_combined_summary", "stage": "M6-B3", "phase": "execution_implementation", "revision": 5, "candidate_revision": 4,
           "producer_session": "session-97d04c99-5270-4a8a-b1b7-a1de45995953", "actual_turn": ACTUAL_TURN, "child_processes": 1, "pid": PID, "round_note": ROUND_NOTE,
           "real_db_connections": 0, "real_rf_calls": 0, "real_profile_writes": 0, "icacls_calls": 0, "nested_subprocesses": 0,
           "execution_approved": False, "actual_execution_authorized": False, "metadata_execution_approved": False, "ragflow_execution_approved": False}
sys_path_before = list(sys.path)
try:
    # ---------------------------------------------------------------- 1. unittest suites (in-process; by file path)
    loader = unittest.TestLoader()
    suite = unittest.TestSuite(); per_suite = {}
    for i, f in enumerate(SUITES):
        mod = _load(f"m6_r4_suite_{i}_{f[:-3]}", CAND / "tests" / f)
        ms = loader.loadTestsFromModule(mod)
        kept, dropped = [], []
        def _walk(s):
            for t in s:
                if isinstance(t, unittest.TestSuite): _walk(t)
                else:
                    (dropped if type(t).__qualname__.split(".")[0] in EXCLUDED_CLASSES or t.__class__.__name__ in EXCLUDED_CLASSES else kept).append(t)
        _walk(ms)
        per_suite[f] = {"kept": len(kept), "excluded": len(dropped)}
        suite.addTests(kept)
    stream = io.StringIO()
    t_t0 = time.time()
    res = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    log["phases"].append({"phase": "unittest", "start_offset_s": round(t_t0 - T0, 3), "end_offset_s": round(time.time() - T0, 3)})
    (EVID).mkdir(parents=True, exist_ok=True)
    (EVID / "unittest_output.txt").write_text(stream.getvalue(), encoding="utf-8")
    summary["unittest"] = {"ran": res.testsRun, "failures": len(res.failures), "errors": len(res.errors), "skipped": len(res.skipped), "ok": res.wasSuccessful(),
                           "failed_ids": [t.id() for t, _ in res.failures] + [t.id() for t, _ in res.errors], "per_suite": per_suite}
    summary["unittest_failure_details"] = [{"id": t.id(), "trace": tb[-1500:]} for t, tb in res.failures + res.errors][:40]
    # ---------------------------------------------------------------- 2. production CLI probes in-process (REAL anchor: registries null)
    RC = _load("m6_r4_reviews_cli", CAND / "ops/reviews/m6_reviews_cli.py")
    EC = _load("m6_r4_execute_cli", CAND / "ops/reviews/m6_execute_cli.py")
    probes = {}

    def run_cli(fn, argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = fn(argv)
        lines = [l for l in buf.getvalue().splitlines() if l.strip()]
        try: obj = json.loads(lines[-1]) if lines else {}
        except ValueError: obj = {"raw": lines[-1][:200] if lines else ""}
        return {"exit": code, "status": obj.get("status"), "code": obj.get("code"), "connections_opened": obj.get("connections_opened")}
    t_c0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    probes["reviews_cli_plan"] = run_cli(RC.main, ["plan", "--corpus-dir", str(FROZEN_CORPUS), "--out-dir", str(OUT)])
    plan_p = OUT / "execution_plan.json"
    if plan_p.is_file():
        probes["execute_cli_plan"] = run_cli(EC.main, ["plan", "--plan", str(plan_p), "--out-dir", str(OUT)])
        probes["execute_cli_plan"]["plan_file_sha256"] = _sha(plan_p)
        if (OUT / "plan_receipt.json").is_file():                         # execute-CLI subplan-digest check receipt (distinct from the plan-file-sha receipt written by the plan builder)
            (OUT / "plan_receipt.json").replace(OUT / "plan_digest_check_receipt.json")
        permit = {"record_type": "m6-execution-grant", "authority": "root", "stage": "M6-B3", "execution_plan_sha256": _sha(plan_p), "corpus_version": json.loads(plan_p.read_bytes())["corpus_version"],
                  "index_version": json.loads(plan_p.read_bytes())["index_version"], "dataset_name": json.loads(plan_p.read_bytes())["dataset_name"], "target": {"db": "commerce_kb514_reviews_m6v1", "tables": ["m6_review_text_v2", "m6_review_index_map_v2"]},
                  "allowed_actions": ["initialize", "probe", "load_text", "create_dataset", "upload", "parse", "load_index_map"], "expires_at": "2030-01-01T00:00:00+08:00"}
        pp = OUT / "evidence/synthetic_permit_unanchored.json"; pp.write_text(json.dumps(permit, indent=1), encoding="utf-8")
        common = ["--repo", str(REPO), "--plan", str(plan_p), "--corpus-dir", str(FROZEN_CORPUS), "--grant", str(pp), "--out-dir", str(OUT / "evidence/cli_probe_out")]
        for cmd, extra in (("provision", []), ("load", ["--stage", "full"]), ("index", ["--stage", "probe"]), ("release", ["--release-dir", str(OUT / "evidence/cli_probe_out/rel"), "--authority", str(pp)])):
            probes[f"execute_cli_{cmd}_registry_null"] = run_cli(EC.main, [cmd] + common + extra)
        probes["execute_cli_repo_redirection"] = run_cli(EC.main, ["plan", "--repo", str(CAND), "--plan", str(plan_p), "--out-dir", str(OUT)])
        probes["execute_cli_legacy_out_dir"] = run_cli(EC.main, ["plan", "--plan", str(plan_p), "--out-dir", str(REPO / "docs/implementation/M6-B3/execution_implementation/x")])
    else:
        probes["execute_cli_plan"] = {"exit": None, "code": "plan_not_generated"}
    summary["cli_probes"] = probes
    summary["cli_probes_expected"] = {"reviews_cli_plan": ("plan_only", None), "execute_cli_plan": ("plan_ok", None), "execute_cli_provision_registry_null": ("REFUSED", "registry_not_anchored"),
                                      "execute_cli_load_registry_null": ("REFUSED", "registry_not_anchored"), "execute_cli_index_registry_null": ("REFUSED", "registry_not_anchored"),
                                      "execute_cli_release_registry_null": ("REFUSED", "registry_not_anchored"), "execute_cli_repo_redirection": ("REFUSED", "repo_redirection_refused"),
                                      "execute_cli_legacy_out_dir": ("REFUSED", "PATH_FORBIDDEN")}
    summary["cli_probes_ok"] = all(probes.get(k, {}).get("exit") == 2 and probes[k].get("code") == v[1] if v[0] == "REFUSED" else probes.get(k, {}).get("status") == v[0]
                                   for k, v in summary["cli_probes_expected"].items())                           # path-guard refusals print {cli: REFUSED, code} without "status"
    log["phases"].append({"phase": "cli_probes", "start_offset_s": round(t_c0 - T0, 3), "end_offset_s": round(time.time() - T0, 3)})
    # ---------------------------------------------------------------- 3. scope witnesses: 31 files, 11 copy_only identical, no stray files
    brief = json.loads((REPO / "Temp/mc_root/M6_B3_execution_implementation_r4_replacement_briefing.json").read_bytes())
    r4_files = sorted(p.relative_to(REPO).as_posix() for p in CAND.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    expected = sorted(brief["new_files"])
    co = [d for d, s in brief["copy_instructions"].items() if s["copy_only"]]
    co_ok = [d for d in co if (REPO / d).is_file() and _sha(REPO / d) == brief["copy_instructions"][d]["source_sha256"]]
    summary["scope"] = {"r4_files": len(r4_files), "expected_files": len(expected), "exact_paths": r4_files == expected, "stray": sorted(set(r4_files) - set(expected)), "missing": sorted(set(expected) - set(r4_files)),
                        "copy_only": len(co), "copy_only_identical": len(co_ok), "pycache_dirs": sum(1 for p in CAND.rglob("__pycache__") if p.is_dir()),
                        "sys_path_unchanged": sys.path == sys_path_before, "candidate_in_sys_path": any("candidate_source" in q for q in sys.path),
                        "source_sha256": {p: _sha(REPO / p) for p in r4_files}}
    # ---------------------------------------------------------------- 4. plan binding vs the FINAL tree (actual3 condition 4): every candidate/live witness == current bytes; digest-check receipt == current plan
    plan_obj = json.loads(plan_p.read_bytes()) if plan_p.is_file() else None
    cand_w = (plan_obj or {}).get("candidate_source_witnesses") or {}
    live_w = (plan_obj or {}).get("live_source_witnesses") or {}
    cand_bad = sorted(set(r4_files) ^ set(cand_w)) + sorted(k for k in cand_w if k in r4_files and _sha(REPO / k) != cand_w[k])
    live_bad = sorted(k for k, v in live_w.items() if not (REPO / k).is_file() or _sha(REPO / k) != v)
    rec_p = OUT / "plan_digest_check_receipt.json"; rec_ok = False
    if rec_p.is_file():
        rec = json.loads(rec_p.read_bytes())
        rec_ok = bool(plan_obj) and rec.get("plan_file_sha256") == _sha(plan_p) and rec.get("subplan_digests") == plan_obj.get("subplan_digests")
    summary["plan_digest_check_receipt"] = bool(probes.get("execute_cli_plan", {}).get("status") == "plan_ok" and rec_ok)
    summary["plan_consistent"] = {"candidate_witnesses": len(cand_w), "candidate_mismatch": cand_bad, "live_witnesses": len(live_w), "live_mismatch": live_bad,
                                  "plan_file_sha256": _sha(plan_p) if plan_p.is_file() else None, "ok": bool(plan_obj and not cand_bad and not live_bad)}
    summary["ok"] = bool(res.wasSuccessful() and summary["cli_probes_ok"] and summary["scope"]["exact_paths"] and len(co_ok) == len(co) and summary["scope"]["sys_path_unchanged"]
                         and summary["plan_digest_check_receipt"] and summary["plan_consistent"]["ok"])
except Exception:  # noqa: BLE001
    summary["ok"] = False; summary["runner_exception"] = traceback.format_exc()[-3000:]
summary["tempdir_redirects"] = _redirects; summary["tempdir_redirect_count"] = len(_redirects)
summary["elapsed_s"] = round(time.time() - T0, 3); summary["deadline_hit"] = False
EVID.mkdir(parents=True, exist_ok=True)
(EVID / "combined_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
log["phases"].append({"phase": "summary", "end_offset_s": round(time.time() - T0, 3)})
print(json.dumps({k: v for k, v in summary.items() if k not in ("scope", "unittest_failure_details")}, ensure_ascii=False, default=str))
print(json.dumps({"scope": {k: v for k, v in summary.get("scope", {}).items() if k != "source_sha256"}, "failure_details": summary.get("unittest_failure_details", [])[:12]}, ensure_ascii=False, default=str))
code = 0 if summary.get("ok") else 1
_finish(code, {"deadline_hit": False})
sys.exit(code)
