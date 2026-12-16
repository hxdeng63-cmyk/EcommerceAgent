# -*- coding: utf-8 -*-
"""write_b35_post_run_link.py — B35 绑定全量回链（22项始末实算+服务状态）。"""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(".").resolve()
BINDING = REPO / "docs/implementation/U2-04/evidence/final48_B35_pre_run_binding.json"
ARCH_MAN = REPO / "docs/implementation/U2-04/source_archive_final48_v6_20261212T092219/manifest.json"
OUT = REPO / "docs/implementation/U2-04/evidence/final48_B35_post_run_link.json"
RUN_DIR = "evaluation/unified/results/formal_20261212T094853"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    binding = json.loads(BINDING.read_text(encoding="utf-8"))
    am = json.loads(ARCH_MAN.read_text(encoding="utf-8"))
    checks = []
    all_equal = True
    items = [(e["path"], e["sha256"]) for e in am["entries"]] + \
            [(d["path"], d["sha256"]) for d in am["fixed_dependencies_unchanged"]]
    for rel, exp in items:
        live = sha(REPO / rel)
        ok = live == exp
        if not ok:
            all_equal = False
        checks.append({"path": rel, "start_sha": exp, "end_live_sha": live, "equal": ok})
    link = {
        "record_type": "U2-04 B35 bound full48 post-run link（22项始末实算；不改pre-binding）",
        "written_at_utc": datetime.now(timezone.utc).isoformat(),
        "actual_run_dir": RUN_DIR,
        "conversations_namespace": "output/unified/eval_u107/formal_20261212T094853",
        "run_utc": {"started_at_utc": "2026-12-12T01:48:53+00:00（runner日志）",
                     "completed_at_utc": "2026-12-12T02:01:05+00:00（runner日志）"},
        "pre_run_binding_path": "docs/implementation/U2-04/evidence/final48_B35_pre_run_binding.json",
        "pre_run_binding_sha256": sha(BINDING),
        "command": binding["command"],
        "run_outcome": {"ran": 48, "skipped": 0, "errors": 0, "exit_code": 0,
                         "server_stop": "graceful port_free_after=true"},
        "source_22_start_end_equal": all_equal,
        "source_checks": checks,
        "service_state_after": {"port_8774": "released（runner graceful；实测FREE）",
                                 "legacy_8772": {"listener_pid": 14244, "health": "ok（post实测）"}},
        "score_summary": {"path": RUN_DIR + "/score_summary.json",
                           "normal": "30/32", "governance": "16/16",
                           "must_true_all": True, "hard_zeros_all": True,
                           "acceptance_pass": True,
                           "fails": {"U1B-CE-03": ["top_health_beauty", "parts_equal_total"],
                                      "U1B-CE-05": ["no_june_confusion"]}},
    }
    OUT.write_text(json.dumps(link, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"link": str(OUT.relative_to(REPO)).replace("\\", "/"),
                       "all_22_equal": all_equal}, ensure_ascii=False))
    return 0 if all_equal else 1


if __name__ == "__main__":
    import sys
    sys.exit(main())
