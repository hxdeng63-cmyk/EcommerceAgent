# -*- coding: utf-8 -*-
"""build_source_archive_v5.py — turn31 后源归档v5（严格：每条path/archive_path实际
is_file；写后独立实算全部行；杜绝v4目录改名致声明路径不可解析的问题）。"""
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(".").resolve()
TS = time.strftime("%Y%m%dT%H%M%S")
ARCH = REPO / f"docs/implementation/U2-04/source_archive_final48_v5_{TS}"

PATHS = [
    "services/unified_runtime.py",
    "services/unified_response.py",
    "agent/unified/specialists.py",
    "agent/unified/context.py",
    "agent/unified/conversation.py",
    "services/unified_source_registry.py",
    "services/unified_fact_guard.py",
    "docs/implementation/U2-03/source_registry.json",
    "evaluation/unified/cases/freeze_manifest.json",
    "evaluation/unified/cases/cases.json",
    "docs/implementation/runtime/U1_case_freeze_adoption.json",
    "evaluation/unified/run_u1_07_acceptance.py",
    "evaluation/unified/score_u1_07.py",
    "evaluation/unified/u1_07_harness.py",
    "evaluation/unified/u1_07_lib.py",
    "agent/unified/contract.py",
    "ops/unified/start_unified.ps1",
    "ops/unified/stop_unified.ps1",
]


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main() -> int:
    missing = [p for p in PATHS if not (REPO / p).is_file()]
    if missing:
        print(json.dumps({"error": "MISSING_REQUIRED_SOURCE_PATHS", "missing": missing},
                          ensure_ascii=False))
        return 2
    ARCH.mkdir(parents=True, exist_ok=True)
    entries = []
    for rel in PATHS:
        dst = ARCH / rel.replace("/", "__")
        shutil.copyfile(REPO / rel, dst)
        s = sha(dst)
        if sha(REPO / rel) != s:
            print(json.dumps({"error": "LIVE_ARCHIVE_MISMATCH", "path": rel},
                              ensure_ascii=False))
            return 3
        entries.append({"path": rel,
                         "archive_path": str(dst.relative_to(REPO)).replace("\\", "/"),
                         "sha256": s, "bytes": dst.stat().st_size,
                         "live_equals_archive": True})
    now_utc = datetime.now(timezone.utc).isoformat()
    manifest = {
        "record_type": "U2-04 source archive v5（turn31四缺口修复后真实18源路径；目录名即最终标签不做改名；严格有效条目；不可覆盖）",
        "created_at_utc": now_utc,
        "dir_name_note": "目录名=最终标签（不再改名——v4教训：改名致archive_path声明不可解析）",
        "v4_defect_reference": "source_archive_final48_v4_20261211T142752 18条archive_path指向不存在目录（改名事故）——原字节保留不改，本v5为当前有效归档",
        "excluded": ["生成报告", "动态台账", ".env/凭据", "输出数据库"],
        "entries": entries,
        "file_count": len(entries),
        "valid_entry_count": len(entries),
        "baseline_binding": {"command": "python -X utf8 ops/dsh/u2_gate.py baseline",
                              "expected_stdout": {"baseline": "pass",
                                                   "protected_original_files": 645,
                                                   "u2_archived_files": 9}},
        "model_process_params": {"model": "glm-5.4（仅业务进程）",
                                  "binding": "runner自有8774单进程单worker"},
    }
    mp = ARCH / "manifest.json"
    mp.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    # 写后独立实算全部行
    recheck = []
    all_ok = True
    for e in entries:
        ok = (Path(REPO / e["archive_path"]).is_file()
               and sha(REPO / e["archive_path"]) == e["sha256"]
               and sha(REPO / e["path"]) == e["sha256"]
               and Path(REPO / e["archive_path"]).stat().st_size == e["bytes"])
        all_ok = all_ok and ok
        recheck.append({"path": e["path"], "independent_verify_ok": ok})
    print(json.dumps({"archive": str(ARCH.relative_to(REPO)).replace("\\", "/"),
                       "file_count": len(entries), "created_at_utc": now_utc,
                       "runtime_sha": entries[0]["sha256"],
                       "manifest_written": True,
                       "independent_recheck_all_ok": all_ok},
                      ensure_ascii=False, indent=1))
    return 0 if all_ok else 4


if __name__ == "__main__":
    import shutil
    sys.exit(main())
