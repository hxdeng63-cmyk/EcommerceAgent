# -*- coding: utf-8 -*-
"""build_source_archive_v7.py — turn36 后源归档v7（22条=18源+4依赖全量entries；独立实算）。"""
import hashlib
import json
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(".").resolve()
TS = time.strftime("%Y%m%dT%H%M%S")
ARCH = REPO / f"docs/implementation/U2-04/source_archive_final48_v7_{TS}"

SOURCES = [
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
DEPS = [
    "agent/unified/model.py",
    "agent/unified/budget.py",
    "agent/unified/tool_policy.py",
    "agent/unified/supervisor.py",
]


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main() -> int:
    all_paths = SOURCES + DEPS
    missing = [p for p in all_paths if not (REPO / p).is_file()]
    if missing:
        print(json.dumps({"error": "MISSING", "missing": missing}, ensure_ascii=False))
        return 2
    ARCH.mkdir(parents=True, exist_ok=True)
    entries = []
    for i, rel in enumerate(all_paths):
        dst = ARCH / rel.replace("/", "__")
        shutil.copyfile(REPO / rel, dst)
        s = sha(dst)
        if sha(REPO / rel) != s:
            print(json.dumps({"error": "LIVE_ARCHIVE_MISMATCH", "path": rel},
                              ensure_ascii=False))
            return 3
        entries.append({"path": rel, "archive_path": str(dst.relative_to(REPO)).replace("\\", "/"),
                         "sha256": s, "bytes": dst.stat().st_size,
                         "live_equals_archive": True,
                         "kind": "source" if i < len(SOURCES) else "fixed_dependency"})
    now = datetime.now(timezone.utc).isoformat()
    man = {"record_type": "U2-04 source archive v7（turn36发布面定点修复后；22条=18源+4活动依赖；目录名=最终标签；不可覆盖）",
            "created_at_utc": now,
            "entries": entries,
            "file_count": len(entries), "valid_entry_count": len(entries),
            "excluded": ["生成报告", "动态台账", ".env/凭据", "输出数据库"]}
    mp = ARCH / "manifest.json"
    mp.write_text(json.dumps(man, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    recheck_ok = all(Path(REPO / e["archive_path"]).is_file()
                      and sha(REPO / e["archive_path"]) == e["sha256"]
                      and sha(REPO / e["path"]) == e["sha256"] for e in entries)
    print(json.dumps({"archive": str(ARCH.relative_to(REPO)).replace("\\", "/"),
                       "entries": len(entries), "created_at_utc": now,
                       "runtime_sha": entries[0]["sha256"],
                       "independent_recheck_all_ok": recheck_ok},
                      ensure_ascii=False, indent=1))
    return 0 if recheck_ok else 4


if __name__ == "__main__":
    sys.exit(main())
