# -*- coding: utf-8 -*-
"""MC-07B2 复审 r2：只跑 TestParamGuards（4 新增 + 9 受 _validate 影响的既有守卫测试；零网络）。
静态扫描已确认新增代码零网络/零写；仍安装落点护栏并把 FIXTURE 重定向到 revision2（防御）。不运行其余 16 个未变测试。"""
import importlib.util
import io
import json
import shutil
import sys
import time
import unittest
from pathlib import Path

REPO = Path("E:/python/code/MultiAgent")
HERE = Path(__file__).resolve().parent
PFX = "\\\\?\\"
NEW4 = ["test_window_noncanonical_iso_refused_factory0", "test_window_noncanonical_refused_for_m10_m11_month_before_alignment",
        "test_canonical_dates_pass_guard_and_reach_factory", "test_cli_noncanonical_date_exit2_refused"]
AUTHOR_FIX = REPO / "Temp/mc_author/MC-07B2/revision3/testfixture_identity"
sys.path.insert(0, str(REPO))
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("t_core8_r3", REPO / "tests/commerce_metric_expansion/test_core8_cand_equivalence.py")
T = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T)
T.TestIdentityGuardIsolated.FIXTURE = Path(PFX + str(HERE / "testfixture_identity"))  # 本类不运行；仅防御性重定向
touched, violations = [], []
_real = dict(wb=Path.write_bytes, wt=Path.write_text, mk=Path.mkdir, rm=shutil.rmtree)


def inside(p):
    return str(p).replace(PFX, "").lower().startswith(str(HERE).lower() + "\\")


def guard(name, fn):
    def w(target, *a, **k):
        if not inside(target):
            violations.append(f"{name}:{target}")
            raise RuntimeError(f"blocked {name} outside revision2: {target}")
        touched.append(f"{name}:{target}")
        return fn(target, *a, **k)
    return w


started, fix_before = time.time(), AUTHOR_FIX.exists()
names = unittest.defaultTestLoader.getTestCaseNames(T.TestParamGuards)
stream = io.StringIO()
Path.write_bytes, Path.write_text, Path.mkdir = guard("write_bytes", _real["wb"]), guard("write_text", _real["wt"]), guard("mkdir", _real["mk"])
shutil.rmtree = guard("rmtree", _real["rm"])
try:
    res = unittest.TextTestRunner(stream=stream, verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(T.TestParamGuards))
finally:
    Path.write_bytes, Path.write_text, Path.mkdir, shutil.rmtree = _real["wb"], _real["wt"], _real["mk"], _real["rm"]
bad = {t.id().rsplit(".", 1)[-1] for t, _ in res.failures + res.errors}
pyc = [str(Path(d) / f) for sub in ("services", "tests") for d, _dn, fns in __import__("os").walk(REPO / sub)
       for f in fns if f.endswith(".pyc") and (Path(d) / f).stat().st_mtime >= started - 1]
out = {"class": "TestParamGuards", "tests_run": res.testsRun, "failures": len(res.failures), "errors": len(res.errors), "ok": res.wasSuccessful(),
       "failed_or_errored": sorted(bad), "new4_present": all(n in names for n in NEW4), "new4_passed": all(n in names and n not in bad for n in NEW4),
       "test_names": names, "preexisting_guard_tests": len(names) - len(NEW4),
       "fixture_redirected_to": str(HERE / "testfixture_identity"), "writes_or_deletes": touched, "violations": violations,
       "repo_pyc_written_during_run": pyc, "author_fixture_dir_exists_before": fix_before, "author_fixture_dir_exists_after": AUTHOR_FIX.exists(),
       "not_rerun": "TestIdentityGuardIsolated(2)/TestSyntheticSemantics(12)/TestGuardWiring(2)：AST 与第一轮逐字相同，沿用第一轮 25/25"}
out["all_confined"] = not violations and not touched and not pyc
(HERE / "r2_tests_run.txt").write_text(stream.getvalue(), encoding="utf-8")
(HERE / "r2_tests_result.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({k: v for k, v in out.items() if k not in ("test_names", "not_rerun")}, ensure_ascii=True))
sys.exit(0 if out["ok"] and out["new4_present"] and out["new4_passed"] and out["all_confined"] else 1)
