# -*- coding: utf-8 -*-
"""build_source_archive.py — U2-04 完整48前独立源归档（字节副本+逐件SHA/bytes manifest）。

排除：.env/凭据/动态台账（u1_status/u2_status/COMMANDER/HANDOFF/ROOT_NEXT）/输出数据库。
绑定：当前645基线、冻结case/scorer/runner/harness/contract版本、生产模型进程参数。
"""
import hashlib
import json
import os
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(".").resolve()
TS = time.strftime("%Y%m%dT%H%M%S")
ARCH = REPO / f"docs/implementation/U2-04/source_archive_final48_{TS}"
ARCH.mkdir(parents=True, exist_ok=True)

PATHS = [
    # 生产三路径+response+helpers
    "services/unified_runtime.py",
    "services/unified_response.py",
    "agent/unified/specialists.py",
    "services/unified_source_registry.py",
    "services/unified_fact_guard.py",
    "agent/unified/context.py",
    "agent/unified/conversation.py",
    "docs/implementation/U2-03/source_registry.json",
    # 冻结/验收机制版本
    "evaluation/unified/run_u1_07_acceptance.py",
    "evaluation/unified/score_u1_07.py",
    "evaluation/unified/u1_07_harness.py",
    "evaluation/unified/u1_07_lib.py",
    "evaluation/unified/cases/cases.json",
    "evaluation/unified/cases/manifest.json",
    "agent/unified/contract.py",
    # 启动器
    "ops/unified/start_unified.ps1",
    "ops/unified/stop_unified.ps1",
    # 既有阶段产物引用（registry等）
    "docs/implementation/U2-04/pre_final48_report.json",
]

manifest = {
    "record_type": "U2-04 independent source archive before final full48（字节副本；不可覆盖纪律：root CLOSED后封存，禁止改写）",
    "paths": [], "excluded": [".env/凭据/动态台账(u1_status.json/u2_status.json/COMMANDER.md/HANDOFF/U1_ROOT_NEXT.json)/输出数据库(unified_turns.sqlite等)——按root指令排除"],
    "baseline_binding": None, "model_process_params": None, "frozen_bindings": {},
}
# 占位时间在主流程填（真实UTC）
now_utc = datetime.now(timezone.utc).isoformat()
manifest["created_at_utc"] = now_utc

n = 0
for rel in PATHS:
    src = REPO / rel
    if not src.is_file():
        manifest["paths"].append({"path": rel, "present": False})
        continue
    dst = ARCH / rel.replace("/", "_")
    shutil.copyfile(src, dst)
    b = dst.read_bytes()
    manifest["paths"].append({"path": rel, "archive_path": str(dst.relative_to(REPO)).replace(os.sep, "/"),
                               "sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b)})
    n += 1

# 生产模型进程参数（最近一次自有8774绑定的真实参数——来自runner server_start.json或start脚本默认）
server_start = REPO / "evaluation/unified/results/formal_20261211T091455/server_start.json"
if server_start.is_file():
    manifest["model_process_params"] = {"source": "evaluation/unified/results/formal_20261211T091455/server_start.json",
                                         "note": "full48 runner自有8774单进程单worker绑定（实际启动记录）"}
manifest["baseline_binding"] = {
    "command": "python -X utf8 ops/dsh/u2_gate.py baseline",
    "expected_stdout": {"baseline": "pass", "protected_original_files": 645, "u2_archived_files": 9},
    "note": "归档时点基线（本turn已单独留证exit0）"
}
manifest["file_count"] = n
mp = ARCH / "manifest.json"
mp.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
manifest["manifest_path"] = str(mp.relative_to(REPO)).replace(os.sep, "/")
manifest["manifest_sha256"] = hashlib.sha256(mp.read_bytes()).hexdigest()
# 重写 manifest（含自身路径/SHA引用——manifest自身SHA自指排除：只登记路径，声明不自环）
print(json.dumps({"archive": str(ARCH.relative_to(REPO)).replace(os.sep, "/"),
                   "files_archived": n, "manifest_sha256": manifest["manifest_sha256"]},
                  ensure_ascii=False, indent=1))
