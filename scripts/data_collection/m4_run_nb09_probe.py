"""NB-09 隔离 fixture 写权限回归探针（M4-03 装载前/后各一次；不改 02 已批脚本）。

实现：importlib 装载 scripts/smoke/m4_install_views.py（函数原样，不修改），
仅将模块级 OUT_DIR 重定向到 M4-03 自有报告目录（root 恢复检查同模式：
M4_post_recovery_verification.json "Reviewed functions imported unchanged; only OUT/OUT_DIR point to owned Temp"）。
产物 docs/implementation/M4-03/m4_dml_probe_<tag>.json。
判定（阻断条件）：两张非空隔离 fixture 缺失/变空，或 data_actually_changed_by_app=true。
不对 corpus 实表做 app 写探针。
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
REPORT_DIR = REPO / "docs/implementation/M4-03"


def main(tag: str) -> int:
    spec = importlib.util.spec_from_file_location(
        "m4_install_views_02", str(REPO / "scripts/smoke/m4_install_views.py")
    )
    mv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mv)
    mv.OUT_DIR = REPORT_DIR  # 仅重定向输出目录；被审函数零修改
    rc = mv.cmd_dml_probe()
    src = REPORT_DIR / "m4_dml_probe.json"
    if not src.exists():
        print(json.dumps({"nb09": "NO_OUTPUT", "tag": tag}, ensure_ascii=False))
        return 3
    out = REPORT_DIR / f"m4_dml_probe_{tag}.json"
    data = json.loads(src.read_text(encoding="utf-8"))
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    src.unlink()
    # 阻断判定（NB-09）：fixture 非空保持 + app 零真实行变化
    fs = data.get("fixture_setup", [])
    nonempty = all(s.get("row_count", 0) >= 1 for s in fs) and len(fs) == 2
    eng = data.get("classification", {}).get("engine_layer_observed", {})
    changed = bool(eng.get("data_actually_changed_by_app"))
    post = data.get("operator_postcheck", {})
    final_ok = (post.get("final") == post.get("before")) or post.get("sentinel_intact_after_restore")
    blocked = changed or not nonempty or not final_ok
    print(
        json.dumps(
            {
                "nb09": "BLOCKED" if blocked else "ok",
                "tag": tag,
                "fixtures_nonempty": nonempty,
                "data_changed_by_app": changed,
                "final_ok": bool(final_ok),
                "path": str(out),
                "sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
            },
            ensure_ascii=False,
        )
    )
    return 1 if blocked else (rc if rc in (0,) else 0)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(prog="m4_run_nb09_probe")
    ap.add_argument("--tag", required=True, choices=["pre", "post"])
    a = ap.parse_args()
    sys.exit(main(a.tag))
