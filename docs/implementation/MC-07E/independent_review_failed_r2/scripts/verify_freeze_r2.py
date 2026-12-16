# -*- coding: utf-8 -*-
"""R2 reviewer freeze verification. Read-only on E:. Hashes only; never prints contents."""
import hashlib, json, sys
from pathlib import Path
ROOT = Path(r"E:\python\code\MultiAgent")
MANIFEST = ROOT / "docs/implementation/runtime/MC-07E_stopped_manifest_r2.json"
SCOPE = ROOT / "docs/implementation/runtime/MC-07E_revision2_scope_and_ownership.json"
OUT_DIR = Path(sys.argv[1]); OUT_DIR.mkdir(parents=True, exist_ok=True)

def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""):
            h.update(ch)
    return h.hexdigest()

def check_map(mapping, base):
    ok, bad, missing = 0, [], []
    for rel, exp in mapping.items():
        p = Path(base) / rel if not Path(rel).is_absolute() else Path(rel)
        if not p.is_file(): missing.append(rel); continue
        a = sha256(p)
        if a == exp: ok += 1
        else: bad.append({"path": rel, "expected": exp, "actual": a})
    return {"total": len(mapping), "ok": ok, "mismatch": bad, "missing": missing}

m = json.loads(MANIFEST.read_text(encoding="utf-8")); s = json.loads(SCOPE.read_text(encoding="utf-8"))
res = {"manifest_sha256": sha256(MANIFEST), "scope_sha256": sha256(SCOPE),
       "manifest_scope_sha_match": m.get("scope_sha256") == sha256(SCOPE), "manifest_report_sha": m.get("report_sha256"),
       "report_actual_sha": sha256(ROOT / m["report"]), "report_match": sha256(ROOT / m["report"]) == m.get("report_sha256"),
       "producer_session": m.get("producer_session"), "producer_turn": m.get("producer_actual_closed_turn"),
       "scope_review_rejection_sha_match": sha256(ROOT / s["review_rejection"]) == s["review_rejection_sha256"] == m.get("prior_root_rejection_sha256"),
       "prior_failed_freeze_sha_match": sha256(ROOT / m["prior_failed_freeze"]) == m.get("prior_failed_freeze_sha256"),
       "source_before_manifest_match": sha256(ROOT / m["source_before_manifest"]) == m.get("source_before_manifest_sha256") == s.get("source_before_manifest_sha256"),
       "frozen_batch": check_map(m["files"], ROOT), "immutable": check_map(m["immutable_source_witnesses"], ROOT),
       "external16": check_map(m["protected_external_source_witnesses"], ROOT),
       "scope_immutable_equals_manifest": s.get("immutable_source_witnesses") == m.get("immutable_source_witnesses"),
       "scope_subs_equals_manifest": s.get("historical_live_file_substitutions") == m.get("historical_live_file_substitutions")}
# 12 old-byte archives + current == frozen
hist = []
for live, h in m["historical_live_file_substitutions"].items():
    arch = ROOT / h["archive_path"]
    hist.append({"live": live, "archive": h["archive_path"], "archive_sha": sha256(arch) if arch.is_file() else None,
                 "archive_matches_old": (arch.is_file() and sha256(arch) == h["old_sha256"]),
                 "current_sha": sha256(ROOT / live) if (ROOT / live).is_file() else None,
                 "current_matches_r2_frozen": sha256(ROOT / live) == m["files"].get(live) if (ROOT / live).is_file() else None,
                 "changed_vs_old": (ROOT / live).is_file() and sha256(ROOT / live) != h["old_sha256"],
                 "old_sha_still_in_old690": h["old_sha256"] in json.loads((ROOT / m["prior_failed_freeze"]).read_text(encoding="utf-8"))["immutable_source_witnesses"].values() or h["old_sha256"] in json.loads((ROOT / m["prior_failed_freeze"]).read_text(encoding="utf-8"))["files"].values()})
res["historical_live"] = hist
res["allowed_all_frozen"] = all(a in m["files"] for a in s["allowed_existing_files"])
res["allowed_set_equals_subs"] = set(s["allowed_existing_files"]) == set(m["historical_live_file_substitutions"])
res["changed_count"] = sum(1 for x in hist if x["changed_vs_old"]); res["unchanged_count"] = sum(1 for x in hist if not x["changed_vs_old"])
(OUT_DIR / "verify_freeze_r2.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({"frozen": {k: res["frozen_batch"][k] for k in ("total", "ok")}, "frozen_bad": len(res["frozen_batch"]["mismatch"]) + len(res["frozen_batch"]["missing"]),
                  "immutable": {k: res["immutable"][k] for k in ("total", "ok")}, "immutable_bad": len(res["immutable"]["mismatch"]) + len(res["immutable"]["missing"]),
                  "external16": {k: res["external16"][k] for k in ("total", "ok")},
                  "scope_sha_match": res["manifest_scope_sha_match"], "report_match": res["report_match"], "rejection_sha_match": res["scope_review_rejection_sha_match"],
                  "prior_freeze_match": res["prior_failed_freeze_sha_match"], "source_before_match": res["source_before_manifest_match"],
                  "scope_imm_eq": res["scope_immutable_equals_manifest"], "scope_subs_eq": res["scope_subs_equals_manifest"],
                  "archives_ok": all(x["archive_matches_old"] for x in hist), "current_frozen_ok": all(x["current_matches_r2_frozen"] for x in hist),
                  "old_sha_in_prior_freeze": all(x["old_sha_still_in_old690"] for x in hist), "changed": res["changed_count"], "unchanged": res["unchanged_count"],
                  "changed_list": [x["live"] for x in hist if x["changed_vs_old"]], "allowed_all_frozen": res["allowed_all_frozen"]}, ensure_ascii=False, indent=2))
if res["frozen_batch"]["mismatch"] or res["frozen_batch"]["missing"] or res["immutable"]["mismatch"] or res["immutable"]["missing"]:
    print("DETAIL", json.dumps({"f": res["frozen_batch"], "i_mm": res["immutable"]["mismatch"][:10], "i_miss": res["immutable"]["missing"][:10]}, ensure_ascii=False)[:3000])
