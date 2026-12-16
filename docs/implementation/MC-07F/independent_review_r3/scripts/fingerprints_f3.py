# -*- coding: utf-8 -*-
"""MC-07F r3 fingerprints: paths + SHA256 only."""
import hashlib, json, sys
from pathlib import Path
CF = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07f_pro_review_r3")
R = Path(r"E:\python\code\MultiAgent"); LV = R / "Temp/mc_root/MC07F_review3_live"
m = json.loads((R / "docs/implementation/runtime/MC-07F_stopped_manifest_r3.json").read_text(encoding="utf-8"))
s = json.loads((R / "docs/implementation/runtime/MC-07F_revision3_scope_and_ownership.json").read_text(encoding="utf-8"))
files = [R / "docs/implementation/runtime/MC-07F_stopped_manifest_r3.json", R / "docs/implementation/runtime/MC-07F_revision3_scope_and_ownership.json", R / "docs/implementation/MC-07F/revision3/execution_report.json",
         R / m["source_before_manifest"], R / m["prior_failed_freeze"], R / m["root_rejection"], R / "docs/implementation/runtime/MC-07F_development_state_before/manifest.json",
         R / "config/bundle/default_bundle_policy_v1.json", R / "output/unified/_runtime/default_bundle_cutover.json", CF / "reviewer_identity_turn7.json"]
for live, h in s["historical_live_file_substitutions"].items(): files += [R / live, R / h["archive_path"]]
files += [R / p for p in ("tests/_bundle_testkit.py", "services/unified_runtime.py", "tests/test_bundle_entry_isolation.py", "api/unified_ui_app.py")]
files += [R / "Temp/mc_author/MC-07F/revision3" / p for p in ("live_qualification_r3.py",)]
files += sorted(p for p in (R / "Temp/mc_author/MC-07F/revision3/live").rglob("*") if p.is_file() and p.suffix == ".json")[:40]
files += [CF / "scripts" / n for n in ("rv_f3.py", "rv_f3_nonstd.py", "verify_freeze_f3.py", "fingerprints_f3.py", "write_review_f3.py")]
files += [CF / "out" / p for p in ("verify_freeze_f3.json", "post_freeze/verify_freeze_f3.json", "diff_r2_r3_a.patch", "diff_r2_r3_b.patch", "runs/state.json", "runs/legacy_native.json", "runs/final_registry.json",
                                    "runs/cas.json", "runs/lineage.json", "runs/nonstd_runtime_dir.json", "author_batch/author_mc07f_r3.log")]
files += sorted(p for p in LV.rglob("*") if p.is_file() and "author" not in p.parts)
files += [Path(p) for p in sys.argv[1:]]
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""): h.update(ch)
    return h.hexdigest()
out = [{"path": str(p), "sha256": sha(p) if p.is_file() else None} for p in files]
(CF / "out" / "fingerprints_f3.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
print("TOTAL", len(out), "MISSING", sum(1 for o in out if not o["sha256"]), "| scratch files", sum(1 for o in out if "MC07F_review3_live" in o["path"]))
