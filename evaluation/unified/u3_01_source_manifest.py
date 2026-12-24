"""U3-01 源码清单+SHA（真实运行前后各固化一次；运行期源码不得变化）。
用法：python evaluation/unified/u3_01_source_manifest.py <out.json>
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
EXTRA = [
    "tests/test_u3_01_default_entry.py",
    "evaluation/unified/u3_01_real_e2e.py",
    "evaluation/unified/u3_01_resolver_compat.py",
    "evaluation/unified/u3_01_source_manifest.py",
]
FROZEN_REFS = [
    "agent/unified/contract.py",
    "agent/unified/tool_policy.py",
    "agent/unified/budget.py",
    "agent/unified/supervisor.py",
    "services/unified_response.py",
    "services/unified_tasks.py",
    "services/unified_dispatcher.py",
    "services/unified_commerce_adapter.py",
    "services/unified_fact_guard.py",
    "services/unified_report_projection.py",
    "services/commerce_worker.py",
    "api/unified_app.py",
    "api/unified_ui_app.py",
    "api/unified_ui_router.py",
    "api/unified_events.py",
    "ops/unified/start_unified.ps1",
    "ops/unified/stop_unified.ps1",
    "evaluation/unified/cases/cases.json",
    "evaluation/unified/run_u1_07_acceptance.py",
    "evaluation/unified/score_u1_07.py",
]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    files = []
    for pat in (
        "agent/unified/*.py",
        "services/unified_*.py",
        "api/unified*.py",
        "static/unified/*",
        "ops/unified/*.ps1",
    ):
        files += [p.relative_to(REPO).as_posix() for p in REPO.glob(pat) if p.is_file()]
    files += EXTRA + FROZEN_REFS
    snap = REPO / "docs/implementation/runtime/U3-01_pre_dispatch_snapshot"
    pm = json.loads((snap / "manifest.json").read_text(encoding="utf-8"))
    pre = {f["path"]: f["sha256"] for f in pm["files"]}
    rows = []
    for rel in sorted(set(files)):
        p = REPO / rel
        if not p.is_file():
            rows.append({"path": rel, "missing": True})
            continue
        s = sha(p)
        rows.append(
            {
                "path": rel,
                "sha256": s,
                "bytes": p.stat().st_size,
                "pre_dispatch_sha256": pre.get(rel),
                "changed_vs_pre_dispatch": (s != pre[rel]) if rel in pre else None,
                "authorized_for_evolution": rel
                in (
                    "agent/unified/conversation.py",
                    "agent/unified/context.py",
                    "services/unified_runtime.py",
                    "api/unified_router.py",
                    "static/unified/index.html",
                    "static/unified/app.js",
                    "agent/unified/specialists.py",
                ),
            }
        )
    out = {
        "kind": "u3_01_source_manifest",
        "taken_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "files": rows,
        "changed_authorized": [
            r["path"] for r in rows if r.get("changed_vs_pre_dispatch") and r["authorized_for_evolution"]
        ],
        "changed_frozen": [
            r["path"] for r in rows if r.get("changed_vs_pre_dispatch") and not r["authorized_for_evolution"]
        ],
    }
    Path(sys.argv[1]).parent.mkdir(parents=True, exist_ok=True)
    Path(sys.argv[1]).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("changed_authorized", "changed_frozen")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
