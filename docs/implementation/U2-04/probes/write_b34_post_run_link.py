# -*- coding: utf-8 -*-
"""write_b34_post_run_link.py — B34 完成后回链（22项始末实算+服务状态）。"""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(".").resolve()
BINDING = REPO / "docs/implementation/U2-04/evidence/final48_B34_pre_run_binding.json"
ARCH_MAN = REPO / "docs/implementation/U2-04/source_archive_final48_v5_20261211T144204/manifest.json"
OUT = REPO / "docs/implementation/U2-04/evidence/final48_B34_post_run_link.json"
RUN_DIR = "evaluation/unified/results/formal_20261212T085919"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    binding = json.loads(BINDING.read_text(encoding="utf-8"))
    am = json.loads(ARCH_MAN.read_text(encoding="utf-8"))
    checks = []
    all_equal = True
    items = [(e["path"], e["sha256"]) for e in am["entries"]] + \
            [(rel, exp) for rel, exp in binding["fixed_additional_dependencies"].items()]
    for rel, exp in items:
        live = sha(REPO / rel)
        ok = live == exp
        if not ok:
            all_equal = False
        checks.append({"path": rel, "start_sha": exp, "end_live_sha": live, "equal": ok})
    link = {
        "record_type": "U2-04 B34 final full48 post-run link（22项始末实算+服务状态；不改pre-binding）",
        "written_at_utc": datetime.now(timezone.utc).isoformat(),
        "actual_run_dir": RUN_DIR,
        "conversations_namespace": "output/unified/eval_u107/formal_20261212T085919",
        "run_utc": {"started_at_utc": "2026-12-12T00:59:19+00:00（runner日志）",
                     "completed_at_utc": "2026-12-12T01:12:10+00:00（runner日志）"},
        "pre_run_binding_path": "docs/implementation/U2-04/evidence/final48_B34_pre_run_binding.json",
        "pre_run_binding_sha256": sha(BINDING),
        "command": binding["command"],
        "run_outcome": {"ran": 48, "skipped": 0, "errors": 0, "exit_code": 0,
                         "server_stop": "graceful port_free_after=true pid_alive_after=false（runner自停）"},
        "source_22_start_end_equal": all_equal,
        "source_checks": checks,
        "service_state_after": {"port_8774": "released（runner graceful；实测FREE）",
                                 "legacy_8772": {"listener_pid": 14244, "health": "ok（post实测）",
                                                  "note": "I-2恢复的真实属主保持运行"}},
        "score_summary": {"path": RUN_DIR + "/score_summary.json",
                           "normal": "29/32", "governance": "16/16",
                           "must_true_all": True, "hard_zeros_all": True,
                           "acceptance_pass": False,
                           "fails": {"U1B-RT-10": ["ibge_citation"],
                                      "U1B-CE-03": ["top_health_beauty", "parts_equal_total"],
                                      "U1B-CE-04": ["not_2018_regime"]}},
    }
    OUT.write_text(json.dumps(link, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    l = None
    import socket
    print(json.dumps({"link": str(OUT.relative_to(REPO)).replace("\\", "/"),
                       "all_22_equal": all_equal}, ensure_ascii=False))
    return 0 if all_equal else 1


if __name__ == "__main__":
    import sys
    sys.exit(main())
