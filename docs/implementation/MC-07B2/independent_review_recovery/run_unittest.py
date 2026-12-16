# -*- coding: utf-8 -*-
"""复跑作者 25 单测（python -B）：先把 TestIdentityGuardIsolated.FIXTURE 重定向到本目录，
并给 Path.write_bytes/write_text/mkdir 与 shutil.rmtree 加落点护栏（越出本目录即拦），
运行后核：仓库内零新增 __pycache__、作者原 FIXTURE 路径未被创建。"""
import importlib.util
import io
import json
import os
import shutil
import sys
import time
import unittest
from pathlib import Path

REPO = Path("E:/python/code/MultiAgent")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO))
sys.dont_write_bytecode = True
PFX = "\\\\?\\"
FIXTURE = Path(PFX + str(HERE / "testfixture_identity"))  # 长路径前缀：本目录深，父 manifest 相对路径超 MAX_PATH
written, deleted, violations = [], [], []
_real = {}


def inside(p):
    return str(p).replace(PFX, "").lower().startswith(str(HERE).lower() + "\\")


def guard(name, fn):
    def wrapped(target, *a, **k):
        if not inside(target):
            violations.append(f"{name}:{target}")
            raise RuntimeError(f"blocked {name} outside reviewer dir: {target}")
        (deleted if name == "rmtree" else written).append(str(target).replace(PFX, ""))
        return fn(target, *a, **k)
    return wrapped


def install():
    _real.update(write_bytes=Path.write_bytes, write_text=Path.write_text, mkdir=Path.mkdir, rmtree=shutil.rmtree)
    Path.write_bytes, Path.write_text, Path.mkdir = guard("write_bytes", _real["write_bytes"]), guard("write_text", _real["write_text"]), guard("mkdir", _real["mkdir"])
    shutil.rmtree = guard("rmtree", _real["rmtree"])


def restore():
    Path.write_bytes, Path.write_text, Path.mkdir, shutil.rmtree = _real["write_bytes"], _real["write_text"], _real["mkdir"], _real["rmtree"]


def main():
    started = time.time()
    spec = importlib.util.spec_from_file_location(
        "test_core8_cand_equivalence", REPO / "tests/commerce_metric_expansion/test_core8_cand_equivalence.py")
    T = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(T)
    T.TestIdentityGuardIsolated.FIXTURE = FIXTURE  # 唯一重定向：原指向作者 Temp 目录（tearDown 会 rmtree）
    stream = io.StringIO()
    install()
    try:
        res = unittest.TextTestRunner(stream=stream, verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(T))
    finally:
        restore()
    fresh = [str(Path(d) / f) for sub in ("services", "tests", "etl") for d, _dn, fns in os.walk(REPO / sub)
             for f in fns if f.endswith(".pyc") and (Path(d) / f).stat().st_mtime >= started - 1]
    out = {"tests_run": res.testsRun, "failures": len(res.failures), "errors": len(res.errors), "ok": res.wasSuccessful(),
           "fixture_redirected_to": str(FIXTURE).replace(PFX, ""), "violations": violations,
           "paths_written": sorted(set(written)), "paths_deleted": sorted(set(deleted)),
           "repo_pyc_written_during_run": fresh,
           "author_original_fixture_dir_created": (REPO / "Temp/mc_author/MC-07B2/revision2/testfixture_identity").exists(),
           "python_flag": "-B / dont_write_bytecode", "ran_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    out["all_writes_and_deletes_inside_reviewer_dir"] = not violations and all(inside(p) for p in out["paths_written"] + out["paths_deleted"])
    (HERE / "unittest_run.txt").write_text(stream.getvalue(), encoding="utf-8")
    (HERE / "unittest_result.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k not in ("paths_written", "paths_deleted")}, ensure_ascii=True))
    print("writes", len(out["paths_written"]), "deletes", len(out["paths_deleted"]))
    return 0 if out["ok"] and out["tests_run"] == 25 and out["all_writes_and_deletes_inside_reviewer_dir"] and not fresh else 1


if __name__ == "__main__":
    raise SystemExit(main())
