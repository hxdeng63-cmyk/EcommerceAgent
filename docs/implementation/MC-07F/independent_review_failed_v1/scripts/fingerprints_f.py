# -*- coding: utf-8 -*-
"""MC-07F fingerprints: paths + SHA256 only."""
import hashlib, json, sys
from pathlib import Path
CF = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07f_pro_review_v1")
R = Path(r"E:\python\code\MultiAgent")
m = json.loads((R / "docs/implementation/runtime/MC-07F_stopped_manifest.json").read_text(encoding="utf-8"))
s = json.loads((R / "docs/implementation/runtime/MC-07F_scope_and_ownership.json").read_text(encoding="utf-8"))
files = [R / "docs/implementation/runtime/MC-07F_stopped_manifest.json", R / "docs/implementation/runtime/MC-07F_scope_and_ownership.json", R / "docs/implementation/MC-07F/implementation/execution_report.json",
         R / "docs/implementation/runtime/MC07F_ROOT_PRE_REVIEW_CONCERNS.json", R / "docs/implementation/runtime/MC07F_ROOT_METADATA_INVENTORY_CORRECTION.json", R / s["source_before_manifest"],
         R / m["development_state_before_manifest"], R / "config/bundle/default_bundle_policy_v1.json", R / "output/unified/_runtime/default_bundle_cutover.json",
         CF / "reviewer_identity_turn5.json"]
for live, h in s["historical_live_file_substitutions"].items(): files += [R / live, R / h["archive_path"]]
files += [R / n for n in s["new_files"]]
files += [R / p for p in ("services/unified_commerce_adapter.py", "agent/unified/context.py", "services/commerce_knowledge_v2.py", "tests/_bundle_testkit.py", "api/unified_ui_app.py",
                          "docs/implementation/runtime/u3_status.json", s["historical_root_ledger_substitution"]["old_bytes_archive"])]
files += [CF / "scripts" / n for n in ("rv_f.py", "rv_f_grant2.py", "rv_f_state.py", "verify_freeze_f.py", "fingerprints_f.py", "write_review_f.py")]
files += [CF / "out" / p for p in ("verify_freeze_f.json", "post_freeze/verify_freeze_f.json", "diff_bundle_metric_selector.patch", "diff_runtime_router_specialists.patch",
                                    "runs/per_turn_verify.json", "runs/alias_parse.json", "runs/alias_e2e.json", "runs/grant.json", "runs/grant2.json", "runs/marker.json", "runs/cas.json",
                                    "runs/warm_cache.json", "runs/state.json", "author_batch/author_mc07f.log")]
files += [Path(p) for p in sys.argv[1:]]
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""): h.update(ch)
    return h.hexdigest()
out = [{"path": str(p), "sha256": sha(p) if p.is_file() else None} for p in files]
(CF / "out" / "fingerprints_f.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
for o in out: print(f"{o['sha256']}  {o['path']}" if o["sha256"] else f"MISSING  {o['path']}")
print("TOTAL", len(out), "MISSING", sum(1 for o in out if not o["sha256"]))
