# -*- coding: utf-8 -*-
"""MC-07F r2 fingerprints: paths + SHA256 only."""
import hashlib, json, sys
from pathlib import Path
CF = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07f_pro_review_r2")
R = Path(r"E:\python\code\MultiAgent"); LV = R / "Temp/mc_root/MC07F_review2_live"
m = json.loads((R / "docs/implementation/runtime/MC-07F_stopped_manifest_r2.json").read_text(encoding="utf-8"))
s = json.loads((R / "docs/implementation/runtime/MC-07F_revision2_scope_and_ownership.json").read_text(encoding="utf-8"))
files = [R / "docs/implementation/runtime/MC-07F_stopped_manifest_r2.json", R / "docs/implementation/runtime/MC-07F_revision2_scope_and_ownership.json", R / "docs/implementation/MC-07F/revision2/execution_report.json",
         R / m["source_before_manifest"], R / m["prior_failed_freeze"], R / m["root_rejection"], R / "docs/implementation/runtime/MC07F_R2_REVIEW_PROBE_PROCESS_INCIDENT.json",
         R / "docs/implementation/runtime/MC-07F_development_state_before/manifest.json", R / "config/bundle/default_bundle_policy_v1.json", R / "output/unified/_runtime/default_bundle_cutover.json",
         CF / "reviewer_identity_turn6.json"]
for live, h in s["historical_live_file_substitutions"].items(): files += [R / live, R / h["archive_path"]]
files += [R / p for p in ("tests/_bundle_testkit.py", "api/unified_ui_app.py", "docs/implementation/runtime/u3_status.json")]
files += [R / "Temp/mc_author/MC-07F/revision2" / p for p in ("live/live_r2_result.json", "live_qualification_r2.py")]
files += [CF / "scripts" / n for n in ("rv_f2.py", "rv_f2_cas.py", "rv_f2_fb4_api.py", "rv_f2_state.py", "verify_freeze_f2.py", "fingerprints_f2.py", "write_review_f2.py")]
files += [CF / "out" / p for p in ("verify_freeze_f2.json", "post_freeze/verify_freeze_f2.json", "diff_r1_r2_a.patch", "diff_r1_r2_b.patch", "runs/fb1.json", "runs/fb2.json", "runs/fb3.json", "runs/fb4.json",
                                    "runs/fb4_api.json", "runs/fb5.json", "runs/fb5_controlled.json", "runs/state2.json", "author_batch/author_mc07f_r2.log", "author_batch/author_mc07f_r2_cutover6_inrepo.log")]
files += sorted(p for p in LV.rglob("*") if p.is_file())
files += [Path(p) for p in sys.argv[1:]]
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""): h.update(ch)
    return h.hexdigest()
out = [{"path": str(p), "sha256": sha(p) if p.is_file() else None} for p in files]
(CF / "out" / "fingerprints_f2.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
print("TOTAL", len(out), "MISSING", sum(1 for o in out if not o["sha256"]), "| scratch files", sum(1 for o in out if "MC07F_review2_live" in o["path"]))
