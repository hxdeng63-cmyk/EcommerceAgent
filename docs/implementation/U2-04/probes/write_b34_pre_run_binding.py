# -*- coding: utf-8 -*-
"""write_b34_pre_run_binding.py — B34 full48 独占 pre-run binding（排除性创建）。"""
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(".").resolve()
OUT = REPO / "docs/implementation/U2-04/evidence/final48_B34_pre_run_binding.json"
ARCH_DIR = "docs/implementation/U2-04/source_archive_final48_v5_20261211T144204"
ARCH_MAN = ARCH_DIR + "/manifest.json"
BINDING_JSON = "docs/implementation/runtime/U2-04_full48_B34_dispatch_binding.json"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    if OUT.exists():
        print(json.dumps({"error": "BINDING_ALREADY_EXISTS",
                           "path": str(OUT.relative_to(REPO)),
                           "existing_sha256": sha(OUT)}, ensure_ascii=False))
        return 2   # 排他创建：绝不覆盖 B28/旧试验绑定
    am = json.loads((REPO / ARCH_MAN).read_text(encoding="utf-8"))
    b = json.loads((REPO / BINDING_JSON).read_text(encoding="utf-8"))
    binding = {
        "record_type": "U2-04 B34 final full48 pre-run binding（独占创建；写后不改；post-run link 另文件回链）",
        "written_at_utc": datetime.now(timezone.utc).isoformat(),
        "executor_session": b["executor_session"],
        "expected_actual_execution_turn": b["expected_actual_execution_turn"],
        "dispatch_binding": {"path": BINDING_JSON, "sha256": sha(REPO / BINDING_JSON)},
        "d_preflight_review": {"path": b["independent_preflight_review"],
                                "sha256": sha(REPO / b["independent_preflight_review"]),
                                "turn": b["independent_preflight_turn"],
                                "verified_fingerprints": b["verified_fingerprints"]},
        "source_archive": {"path": ARCH_MAN, "sha256": sha(REPO / ARCH_MAN),
                            "entries": [{"path": e["path"], "sha256": e["sha256"],
                                          "bytes": e["bytes"]}
                                         for e in am["entries"]],
                            "entry_count": len(am["entries"])},
        "fixed_additional_dependencies": {rel: sha(REPO / rel)
                                           for rel in b["fixed_additional_dependencies"]},
        "command": b["command"],
        "command_notes": "无--cases/--resume/新时间戳目录；runner自管8774单进程单worker（fail-closed）；glm-5.4仅业务进程",
        "service_baseline": {
            "legacy_8772": {"listener_pid": 14244, "health": "ok（本回合启动前实测）",
                             "expected_pid": b["expected_legacy_8772_listener_pid"],
                             "note": "I-2恢复后的真实属主；共享服务不起停"},
            "dsh_gui_3080": {"pid": 14068, "note": "node；共享服务不起停"},
            "port_8774": "FREE（启动前确认）"},
        "producer_report": {"path": b["source_producer_report"],
                             "sha256": sha(REPO / b["source_producer_report"])},
        "restore_report": {"path": b["restore_report"],
                            "sha256": sha(REPO / b["restore_report"])},
        "namespace_policy": "results_dir=evaluation/unified/results/formal_<runner启动秒级UTC>；conversations=output/unified/eval_u107/<同名>；实际值由post-run link回链（本binding不改）",
    }
    tmp = OUT.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(binding, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.rename(tmp, OUT)   # 原子排他落位
    print(json.dumps({"binding": str(OUT.relative_to(REPO)),
                       "binding_sha256": sha(OUT),
                       "written_at_utc": binding["written_at_utc"],
                       "source_manifest_sha256": binding["source_archive"]["sha256"],
                       "entries": binding["source_archive"]["entry_count"]},
                      ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
