# -*- coding: utf-8 -*-
"""write_pre_run_binding.py — U2-04 最终full48 前不可变pre-run binding（程序生成）。"""
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(".").resolve()
ARCH_MAN = "docs/implementation/U2-04/source_archive_final48_v2_20261211T093353/manifest.json"
OUT = "docs/implementation/U2-04/evidence/final48_pre_run_binding.json"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    am = json.loads((REPO / ARCH_MAN).read_text(encoding="utf-8"))
    binding = {
        "record_type": "U2-04 final full48 pre-run binding（不可变：写后不改；run完成后仅以post_run_link.json回链，不编辑本文件）",
        "written_at_utc": datetime.now(timezone.utc).isoformat(),
        "executor_session": "session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf",
        "source_manifest_path": ARCH_MAN,
        "source_manifest_sha256": sha(REPO / ARCH_MAN),
        "source_entries": [{"path": e["path"], "sha256": e["sha256"], "bytes": e["bytes"]}
                            for e in am["entries"]],
        "source_entry_count": len(am["entries"]),
        "command": ".venv/Scripts/python.exe -X utf8 evaluation/unified/run_u1_07_acceptance.py --phase formal --model glm-5.4",
        "command_notes": "无--cases/无resume/新时间戳目录；runner自管8774单进程单worker（fail-closed）；模型glm-5.4仅业务进程",
        "namespace_policy": "results_dir=evaluation/unified/results/formal_<runner启动秒级UTC>；conversations=output/unified/eval_u107/<同名>/——实际值于启动后由post_run_link.json回链（本binding不改）",
        "freeze": {"freeze_manifest_sha256": sha(REPO / "evaluation/unified/cases/freeze_manifest.json"),
                    "adoption_json_sha256": sha(REPO / "docs/implementation/runtime/U1_case_freeze_adoption.json")},
        "launcher_sha256": sha(REPO / "ops/unified/start_unified.ps1"),
        "root_refs": {"pre_B28_snapshot_manifest_sha256": "e001e25fbbed5b8a59e0f36b4fa1e0537f7694fb10aacf2a81f2c2bb873ad656",
                       "prior_prefinal_report_sha256": "9878d0ede9ee0cb081dbbf21c344a2b34983a88adcee4d9584d07fbcdceb38e7"},
    }
    (REPO / OUT).write_text(json.dumps(binding, ensure_ascii=False, indent=1) + "\n",
                             encoding="utf-8")
    print(json.dumps({"binding": OUT, "binding_sha256": sha(REPO / OUT),
                       "source_manifest_sha256": binding["source_manifest_sha256"],
                       "entries": binding["source_entry_count"],
                       "written_at_utc": binding["written_at_utc"]}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
