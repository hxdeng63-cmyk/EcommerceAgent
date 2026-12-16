# -*- coding: utf-8 -*-
"""build_source_archive_v3.py — turn29 后源归档v3（严格：沿v2已核18路径，全字节更新）。"""
import hashlib
import json
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(".").resolve()
TS = time.strftime("%Y%m%dT%H%M%S")
ARCH = REPO / f"docs/implementation/U2-04/source_archive_final48_v3_{TS}"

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
        "record_type": "U2-04 source archive v3（turn29局部修复后；沿v2已核18路径全字节更新；严格有效条目；不可覆盖纪律）",
        "created_at_utc": now_utc,
        "dir_name_note": "目录名仅标签；真实获取时间以created_at_utc为准",
        "prior_bindings_unchanged": ["source_archive_final48_v2_20261211T093353（18条，root核验）",
                                      "pre-run 590dd0e2…/post-link（fixedrun绑定，不改）"],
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
    print(json.dumps({"archive": str(ARCH.relative_to(REPO)).replace("\\", "/"),
                       "file_count": len(entries), "created_at_utc": now_utc,
                       "runtime_new_sha": entries[0]["sha256"]},
                      ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
