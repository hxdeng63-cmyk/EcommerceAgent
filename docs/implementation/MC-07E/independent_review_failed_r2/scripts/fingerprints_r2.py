# -*- coding: utf-8 -*-
"""R2 fingerprints: paths + SHA256 only (no contents, no private files)."""
import hashlib, json, sys
from pathlib import Path
C2 = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_r2")
R = Path(r"E:\python\code\MultiAgent")
m = json.loads((R / "docs/implementation/runtime/MC-07E_stopped_manifest_r2.json").read_text(encoding="utf-8"))
files = [R / "docs/implementation/runtime/MC-07E_stopped_manifest_r2.json", R / "docs/implementation/runtime/MC-07E_revision2_scope_and_ownership.json",
         R / "docs/implementation/MC-07E/revision2/execution_report.json", R / "docs/implementation/runtime/MC-07E_revision2_source/manifest.json",
         R / m["prior_failed_freeze"], R / m["prior_root_rejection"],
         R / "knowledge/generated/commerce_kb_514/release/current.json", R / "knowledge/generated/commerce_kb_514/release/gate.json",
         C2 / "reviewer_identity_turn3.json"]
for live, h in m["historical_live_file_substitutions"].items():
    files += [R / live, R / h["archive_path"]]
files += [R / "services/unified_metric_projection.py", R / "services/unified_tasks.py", R / "services/commerce_knowledge_v2.py", R / "services/commerce_knowledge.py",
          R / "agent/commerce/metric_planner.py", R / "agent/commerce/planner.py"]
files += [C2 / "scripts" / n for n in ("rv_common.py", "verify_freeze_r2.py", "probe_b1.py", "probe_b1b.py", "probe_b1c.py", "probe_b2.py", "probe_n.py", "run_tests_r2.py",
                                        "dump_tasks.py", "fingerprints_r2.py", "write_review_r2.py")]
files += [C2 / "out" / p for p in ("verify_freeze_r2.json", "post_freeze/verify_freeze_r2.json", "b1/probe_b1.json", "b1/probe_b1.stdout.log", "b1b/probe_b1b.stdout.log",
                                    "b1c/probe_b1c.json", "b1c/v2api.json", "b2/probe_b2.json", "n/probe_n.json", "n4/probe_n4.json", "toolrepro/toolrepro.json", "legacykn/legacykn.json",
                                    "author_tests/author_r2_new.log", "author_tests/author_r2_legacy.log", "author_tests/author_r2_kb.log")]
extra = [Path(p) for p in sys.argv[1:]]   # e.g. review.md
files += extra
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""): h.update(ch)
    return h.hexdigest()
out = [{"path": str(p), "sha256": sha(p) if p.is_file() else None} for p in files]
(C2 / "out" / "fingerprints_r2.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
for o in out: print(f"{o['sha256']}  {o['path']}" if o["sha256"] else f"MISSING  {o['path']}")
print("TOTAL", len(out), "MISSING", sum(1 for o in out if not o["sha256"]))
