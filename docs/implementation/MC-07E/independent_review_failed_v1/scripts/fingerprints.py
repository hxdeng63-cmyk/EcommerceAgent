# -*- coding: utf-8 -*-
"""Compute SHA256 fingerprints for review (paths + hashes only; no file contents; no private files)."""
import hashlib, json, sys
from pathlib import Path
C = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1")
R = Path(r"E:\python\code\MultiAgent")
files = [
    R / "docs/implementation/runtime/MC-07E_stopped_manifest.json",
    R / "docs/implementation/runtime/MC-07E_scope_and_ownership.json",
    R / "docs/implementation/MC-07E/execution_report.json",
    R / "docs/implementation/runtime/PRO_FALLBACK_PARALLEL_DISPATCH_DECISION.json",
    R / "docs/implementation/runtime/MC07E_pro_identity_startup_race_record.json",
    R / "docs/implementation/runtime/MC-07E_source_before/manifest.json",
    R / "docs/implementation/runtime/u3_status.json",
    R / "services/unified_commerce_adapter.py", R / "services/unified_runtime.py", R / "services/unified_fact_guard.py",
    R / "agent/unified/conversation.py", R / "agent/unified/specialists.py", R / "api/unified_router.py",
    R / "services/commerce_metric_entry.py", R / "services/commerce_bundle_runtime.py",
    R / "tests/test_metric_entry_assembly.py", R / "tests/test_bundle_entry_isolation.py",
    R / "services/unified_metric_fact_guard.py", R / "services/unified_metric_projection.py", R / "services/unified_tasks.py",
    C / "reviewer_identity_turn2.json", C / "reviewer_identity.json",
    C / "scripts/verify_freeze.py", C / "scripts/probe_contextvar.py", C / "scripts/probe2.py", C / "scripts/probe3.py",
    C / "scripts/probe4.py", C / "scripts/probe5.py", C / "scripts/rv_attacks.py", C / "scripts/run_tests.py",
    C / "scripts/dump_tasks.py", C / "scripts/inspect_surfaces.py", C / "scripts/fingerprints.py",
    C / "out/verify_freeze.json", C / "out/verify_external16.json",
    C / "out/probe_cv/probe_contextvar.json", C / "out/probe_cv/probe_contextvar.stdout.log",
    C / "out/probe2/probe2.json", C / "out/probe2v/probe2.json", C / "out/probe2v/probe2.stdout.log",
    C / "out/probe3/probe3.json", C / "out/probe3/probe3.stdout.log", C / "out/probe3/probe3b.stdout.log",
    C / "out/probe4/probe4.json", C / "out/probe4/probe4.stdout.log", C / "out/probe4/probe5_accuracy.json",
    C / "out/author_new17/author_new17.log", C / "out/author_legacy/author_legacy.log", C / "out/author_legacy/bootstrap_rerun.log",
    C / "out/attacks/attacks.log", C / "out/attacks/attacks.stdout.log",
]
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""):
            h.update(ch)
    return h.hexdigest()
out = []
for p in files:
    out.append({"path": str(p), "sha256": sha(p) if p.is_file() else None, "exists": p.is_file()})
dest = C / "out" / "fingerprints.json"
dest.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
for o in out:
    print(f"{o['sha256']}  {o['path']}" if o["exists"] else f"MISSING  {o['path']}")
print("TOTAL", len(out), "MISSING", sum(1 for o in out if not o["exists"]))
