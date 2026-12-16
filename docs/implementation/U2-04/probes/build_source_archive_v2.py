# -*- coding: utf-8 -*-
"""build_source_archive_v2.py — U2-04 最终48前源归档v2（严格：全部路径必须真实存在）。

- 仅真实存在且需锁定的生产/辅助/冻结输入/启动/runner/scorer/harness路径；
  报告/动态台账/.env/凭据/输出数据库不当源码成员（历史报告留revisions与root快照）。
- 任一路径不存在→报错停（不present:false占位后声明完整）。
- 逐条断言 live字节==archive字节==声明SHA；file_count=实际归档数=有效条目数。
- 生成时间真实UTC；目录名仅标签。在turn27源码（歧义fail-closed）定稿后运行。
"""
import hashlib
import json
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(".").resolve()
TS = time.strftime("%Y%m%dT%H%M%S")
ARCH = REPO / f"docs/implementation/U2-04/source_archive_final48_v2_{TS}"

PATHS = [
    # 生产6授权路径+辅助/上下文
    "services/unified_runtime.py",
    "services/unified_response.py",
    "agent/unified/specialists.py",
    "agent/unified/context.py",
    "agent/unified/conversation.py",
    "services/unified_source_registry.py",
    "services/unified_fact_guard.py",
    "docs/implementation/U2-03/source_registry.json",
    # 冻结输入（真实路径）
    "evaluation/unified/cases/freeze_manifest.json",
    "evaluation/unified/cases/cases.json",
    "docs/implementation/runtime/U1_case_freeze_adoption.json",
    # 验收机制
    "evaluation/unified/run_u1_07_acceptance.py",
    "evaluation/unified/score_u1_07.py",
    "evaluation/unified/u1_07_harness.py",
    "evaluation/unified/u1_07_lib.py",
    "agent/unified/contract.py",
    # 启动器（root已核 start=36e1fa5b…与原C16批准绑定一致）
    "ops/unified/start_unified.ps1",
    "ops/unified/stop_unified.ps1",
]


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main() -> int:
    # 预检：任一缺失即停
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
        live_ok = sha(REPO / rel) == s
        if not live_ok:
            print(json.dumps({"error": "LIVE_ARCHIVE_MISMATCH", "path": rel},
                              ensure_ascii=False))
            return 3
        entries.append({"path": rel,
                         "archive_path": str(dst.relative_to(REPO)).replace("\\", "/"),
                         "sha256": s, "bytes": dst.stat().st_size,
                         "live_equals_archive": True})
    now_utc = datetime.now(timezone.utc).isoformat()
    manifest = {
        "record_type": "U2-04 source archive v2 before final full48（严格有效条目；逐条live==archive==declared；不可覆盖纪律：root CLOSED后封存）",
        "created_at_utc": now_utc,
        "dir_name_note": "目录名仅为标签；真实获取时间以created_at_utc为准",
        "excluded": ["生成报告(pre_final48_report等，留revisions与root快照)", "动态台账", ".env/凭据", "输出数据库"],
        "entries": entries,
        "file_count": len(entries),
        "valid_entry_count": len(entries),
        "baseline_binding": {"command": "python -X utf8 ops/dsh/u2_gate.py baseline",
                              "expected_stdout": {"baseline": "pass",
                                                   "protected_original_files": 645,
                                                   "u2_archived_files": 9}},
        "model_process_params": {"source": "evaluation runner自有8774单进程单worker（实际启动记录server_start.json）",
                                  "model": "glm-5.4（仅业务进程）"},
        "launcher_binding_note": "start_unified.ps1=36e1fa5b63874c9d…（root已核与原C16批准绑定一致）；stop_unified.ps1同批绑定",
    }
    mp = ARCH / "manifest.json"
    mp.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"archive": str(ARCH.relative_to(REPO)).replace("\\", "/"),
                       "file_count": len(entries),
                       "created_at_utc": now_utc,
                       "runtime_new_sha": entries[0]["sha256"]},
                      ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
