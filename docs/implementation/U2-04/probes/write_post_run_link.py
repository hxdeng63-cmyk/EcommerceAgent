# -*- coding: utf-8 -*-
"""write_post_run_link.py — 最终full48 完成后回链（actual run_dir + prebinding SHA + 源始末18条一致）。"""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(".").resolve()
ARCH_MAN = REPO / "docs/implementation/U2-04/source_archive_final48_v2_20261211T093353/manifest.json"
BINDING = REPO / "docs/implementation/U2-04/evidence/final48_pre_run_binding.json"
OUT = REPO / "docs/implementation/U2-04/evidence/final48_post_run_link.json"
RUN_DIR = "evaluation/unified/results/formal_20261211T093956"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    binding = json.loads(BINDING.read_text(encoding="utf-8"))
    am = json.loads(ARCH_MAN.read_text(encoding="utf-8"))
    checks = []
    all_equal = True
    for e in am["entries"]:
        live = sha(REPO / e["path"])
        ok = (live == e["sha256"] == sha(REPO / e["archive_path"]))
        if not ok:
            all_equal = False
        checks.append({"path": e["path"], "start_sha": e["sha256"],
                        "end_live_sha": live, "equal": ok})
    link = {
        "record_type": "U2-04 final full48 post-run link（actual run_dir + prebinding 关联 + 源始末18条一致结果；不改pre-binding/不编辑旧run_manifest）",
        "written_at_utc": datetime.now(timezone.utc).isoformat(),
        "actual_run_dir": RUN_DIR,
        "conversations_namespace": "output/unified/eval_u107/formal_20261211T093956",
        "pre_run_binding_path": "docs/implementation/U2-04/evidence/final48_pre_run_binding.json",
        "pre_run_binding_sha256": sha(BINDING),
        "pre_run_binding_written_at_utc": binding["written_at_utc"],
        "command": binding["command"],
        "run_outcome": {"ran": 48, "skipped": 0, "errors": 0, "exit_code": 0,
                         "server_stopped": "graceful port_free_after=true pid_alive_after=false"},
        "source_start_end_18_entries_equal": all_equal,
        "source_checks": checks,
    }
    OUT.write_text(json.dumps(link, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"link": str(OUT.relative_to(REPO)),
                       "all_equal": all_equal,
                       "prebinding_sha": link["pre_run_binding_sha256"][:16]},
                      ensure_ascii=False, indent=1))
    return 0 if all_equal else 1


if __name__ == "__main__":
    import sys
    sys.exit(main())
