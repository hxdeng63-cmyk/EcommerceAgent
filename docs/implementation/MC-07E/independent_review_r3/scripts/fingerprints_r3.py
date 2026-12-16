# -*- coding: utf-8 -*-
"""R3 fingerprints: paths + SHA256 only (no contents, no private files)."""
import hashlib, json, sys
from pathlib import Path
C3 = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_r3")
R = Path(r"E:\python\code\MultiAgent")
m = json.loads((R / "docs/implementation/runtime/MC-07E_stopped_manifest_r3.json").read_text(encoding="utf-8"))
files = [R / "docs/implementation/runtime/MC-07E_stopped_manifest_r3.json", R / "docs/implementation/runtime/MC-07E_revision3_scope_and_ownership.json",
         R / "docs/implementation/MC-07E/revision3/execution_report.json", R / m["source_before_manifest"], R / m["prior_failed_freeze"], R / m["prior_root_rejection"],
         R / "knowledge/generated/commerce_kb_514/release/current.json", C3 / "reviewer_identity_turn4.json"]
for live, h in m["historical_live_file_substitutions"].items():
    files += [R / live, R / h["archive_path"]]
files += [R / p for p in ("services/unified_commerce_adapter.py", "services/commerce_metric_entry.py", "services/commerce_bundle_runtime.py", "services/unified_fact_guard.py",
                          "services/unified_metric_fact_guard.py", "services/unified_metric_projection.py", "agent/unified/conversation.py", "api/unified_router.py",
                          "services/commerce_knowledge_v2.py", "services/commerce_knowledge.py", "services/commerce_knowledge_release.py", "tests/test_metric_fact_guard.py",
                          "tests/test_commerce_knowledge_v2.py")]
files += [C3 / "scripts" / n for n in ("rv_r3.py", "verify_freeze_r3.py", "fingerprints_r3.py", "write_review_r3.py")]
files += [C3 / "scripts" / "author_copy" / n for n in ("r3_testkit.py", "test_bundle_entry_isolation.py", "test_metric_entry_assembly.py")]
files += [C3 / "out" / p for p in ("verify_freeze_r3.json", "post_freeze/verify_freeze_r3.json", "source_diff_r2_r3.patch", "author/author_r3_copies.log",
                                    "author/cold_concurrent.json", "author/cold_kb514_real_turn.json", "author/cold_legacy_real_turn.json", "author/cold_tool_mixed.json",
                                    "author/cold_tool_single_shot.json", "author/cold_tool_supervisor.json", "author/cold_unexpected_transport.json",
                                    "runs/legacy.json", "runs/kb514.json", "runs/concurrent.json", "runs/single_shot.json", "runs/mixed.json", "runs/supervisor.json",
                                    "runs/unexpected.json", "runs/combined.json", "runs/numeric_entry.json")]
files += [Path(p) for p in sys.argv[1:]]
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""): h.update(ch)
    return h.hexdigest()
out = [{"path": str(p), "sha256": sha(p) if p.is_file() else None} for p in files]
(C3 / "out" / "fingerprints_r3.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
for o in out: print(f"{o['sha256']}  {o['path']}" if o["sha256"] else f"MISSING  {o['path']}")
print("TOTAL", len(out), "MISSING", sum(1 for o in out if not o["sha256"]))
