# -*- coding: utf-8 -*-
"""R3 reviewer freeze verification. Read-only on E:. Hashes only."""
import hashlib, json, sys
from pathlib import Path
ROOT = Path(r"E:\python\code\MultiAgent")
MANIFEST = ROOT / "docs/implementation/runtime/MC-07E_stopped_manifest_r3.json"
SCOPE = ROOT / "docs/implementation/runtime/MC-07E_revision3_scope_and_ownership.json"
OUT_DIR = Path(sys.argv[1]); OUT_DIR.mkdir(parents=True, exist_ok=True)
def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""): h.update(ch)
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
prior = json.loads((ROOT / m["prior_failed_freeze"]).read_text(encoding="utf-8"))
res = {"manifest_sha256": sha256(MANIFEST), "scope_sha256": sha256(SCOPE), "manifest_scope_sha_match": m.get("scope_sha256") == sha256(SCOPE),
       "report_match": sha256(ROOT / m["report"]) == m.get("report_sha256"), "producer_session": m.get("producer_session"), "producer_turn": m.get("producer_actual_closed_turn"),
       "prior_freeze_sha_match": sha256(ROOT / m["prior_failed_freeze"]) == m.get("prior_failed_freeze_sha256"),
       "root_rejection_sha_match": sha256(ROOT / m["prior_root_rejection"]) == m.get("prior_root_rejection_sha256"),
       "source_before_manifest_match": sha256(ROOT / m["source_before_manifest"]) == m.get("source_before_manifest_sha256"),
       "frozen_batch": check_map(m["files"], ROOT), "immutable": check_map(m["immutable_source_witnesses"], ROOT),
       "external16": check_map(m["protected_external_source_witnesses"], ROOT),
       "scope_immutable_equals_manifest": s.get("immutable_source_witnesses") == m.get("immutable_source_witnesses"),
       "scope_subs_equals_manifest": s.get("historical_live_file_substitutions") == m.get("historical_live_file_substitutions"),
       "scope_allowed_equals_subs": sorted(s.get("allowed_existing_files", [])) == sorted(m["historical_live_file_substitutions"].keys()),
       "scope_new_files": s.get("new_files"), "scope_extra_owned": s.get("new_extra_owned_files")}
hist = []
for live, h in m["historical_live_file_substitutions"].items():
    arch = ROOT / h["archive_path"]; cur = ROOT / live
    hist.append({"live": live, "archive_matches_old": arch.is_file() and sha256(arch) == h["old_sha256"],
                 "current_sha": sha256(cur) if cur.is_file() else None, "current_matches_r3_frozen": cur.is_file() and sha256(cur) == m["files"].get(live),
                 "changed_vs_old": cur.is_file() and sha256(cur) != h["old_sha256"],
                 "old_sha_in_r2_freeze": h["old_sha256"] in prior["files"].values() or h["old_sha256"] in prior["immutable_source_witnesses"].values()})
res["historical_live"] = hist
res["changed_count"] = sum(1 for x in hist if x["changed_vs_old"]); res["unchanged_count"] = sum(1 for x in hist if not x["changed_vs_old"])
# r2's own 12 live/8 others: which r2 frozen source files are unchanged in r3 (reuse by SHA)
r2_files = prior["files"]; r3_files = m["files"]
res["r2_source_files_status"] = {k: {"r2": v[:12], "r3_current": (sha256(ROOT / k)[:12] if (ROOT / k).is_file() else None), "unchanged": (ROOT / k).is_file() and sha256(ROOT / k) == v} for k, v in r2_files.items() if k.startswith(("services/", "agent/", "api/", "tests/"))}
(OUT_DIR / "verify_freeze_r3.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({"frozen": {k: res["frozen_batch"][k] for k in ("total", "ok")}, "frozen_bad": len(res["frozen_batch"]["mismatch"]) + len(res["frozen_batch"]["missing"]),
                  "immutable": {k: res["immutable"][k] for k in ("total", "ok")}, "immutable_bad": len(res["immutable"]["mismatch"]) + len(res["immutable"]["missing"]),
                  "external16": {k: res["external16"][k] for k in ("total", "ok")}, "scope_sha_match": res["manifest_scope_sha_match"], "report_match": res["report_match"],
                  "prior_freeze_match": res["prior_freeze_sha_match"], "root_rejection_match": res["root_rejection_sha_match"], "source_before_match": res["source_before_manifest_match"],
                  "scope_imm_eq": res["scope_immutable_equals_manifest"], "scope_subs_eq": res["scope_subs_equals_manifest"], "scope_allowed_eq": res["scope_allowed_equals_subs"],
                  "archives_ok": all(x["archive_matches_old"] for x in hist), "current_frozen_ok": all(x["current_matches_r3_frozen"] for x in hist),
                  "old_sha_in_r2_freeze": all(x["old_sha_in_r2_freeze"] for x in hist), "changed": res["changed_count"], "unchanged": res["unchanged_count"],
                  "changed_list": [x["live"] for x in hist if x["changed_vs_old"]], "new_files": res["scope_new_files"], "extra_owned": res["scope_extra_owned"]}, ensure_ascii=False, indent=2))
print("R2 SOURCE STATUS:", json.dumps({k: v["unchanged"] for k, v in res["r2_source_files_status"].items()}, ensure_ascii=False))
if res["frozen_batch"]["mismatch"] or res["frozen_batch"]["missing"] or res["immutable"]["mismatch"] or res["immutable"]["missing"]:
    print("DETAIL", json.dumps({"f": res["frozen_batch"], "i_mm": res["immutable"]["mismatch"][:10], "i_miss": res["immutable"]["missing"][:10]}, ensure_ascii=False)[:3000])
