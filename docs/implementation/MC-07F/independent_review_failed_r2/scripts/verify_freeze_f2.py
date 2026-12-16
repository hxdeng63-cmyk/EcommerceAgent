# -*- coding: utf-8 -*-
"""MC-07F r2 reviewer freeze verification. Read-only on E:. Hashes only."""
import hashlib, json, sys
from pathlib import Path
ROOT = Path(r"E:\python\code\MultiAgent")
MANIFEST = ROOT / "docs/implementation/runtime/MC-07F_stopped_manifest_r2.json"
SCOPE = ROOT / "docs/implementation/runtime/MC-07F_revision2_scope_and_ownership.json"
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
res = {"manifest_sha256": sha256(MANIFEST), "scope_sha256": sha256(SCOPE), "scope_keys": sorted(s.keys())}
res["manifest_scope_match"] = m.get("scope_sha256") == sha256(SCOPE); res["report_match"] = sha256(ROOT / m["report"]) == m.get("report_sha256")
res["prior_freeze_match"] = sha256(ROOT / m["prior_failed_freeze"]) == m.get("prior_failed_freeze_sha256"); res["root_rejection_match"] = sha256(ROOT / m["root_rejection"]) == m.get("root_rejection_sha256")
res["source_before_match"] = sha256(ROOT / m["source_before_manifest"]) == m.get("source_before_manifest_sha256")
res["files"] = check_map(m["files"], ROOT); res["immutable"] = check_map(m["immutable_source_witnesses"], ROOT); res["external16"] = check_map(m["protected_external_source_witnesses"], ROOT)
subs = m["historical_live_file_substitutions"]
res["scope_subs_eq"] = s.get("historical_live_file_substitutions") == subs; res["scope_imm_eq"] = s.get("immutable_source_witnesses") == m["immutable_source_witnesses"]
res["allowed_all_frozen"] = all(a in m["files"] for a in s.get("allowed_existing_files", []))
sbm = json.loads((ROOT / m["source_before_manifest"]).read_text(encoding="utf-8")); sb_entries = sbm["files"] if isinstance(sbm, dict) and "files" in sbm else sbm
res["source_before_entries"] = len(sb_entries)
hist = []
for live, h in subs.items():
    arch = ROOT / h["archive_path"]; cur = ROOT / live
    hist.append({"live": live, "archive_ok": arch.is_file() and sha256(arch) == h["old_sha256"], "current_frozen_ok": cur.is_file() and sha256(cur) == m["files"].get(live),
                 "changed": cur.is_file() and sha256(cur) != h["old_sha256"], "old_sha_in_r1_freeze": h["old_sha256"] in prior["files"].values() or h["old_sha256"] in prior["immutable_source_witnesses"].values()})
res["historical_live"] = hist
res["changed_list"] = [x["live"] for x in hist if x["changed"]]; res["unchanged_list"] = [x["live"] for x in hist if not x["changed"]]
for k in ("new_files", "new_extra_owned_files", "root_conditions", "candidate_execution_grant", "live_scratch", "historical_root_ledger_substitution"):
    if k in s: res[f"scope.{k}"] = s[k]
(OUT_DIR / "verify_freeze_f2.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({k: v for k, v in res.items() if k not in ("files", "immutable", "external16", "historical_live", "scope_keys")}, ensure_ascii=False, indent=1)[:3500])
print("FILES", res["files"]["total"], res["files"]["ok"], "bad", len(res["files"]["mismatch"]) + len(res["files"]["missing"]))
print("IMMUTABLE", res["immutable"]["total"], res["immutable"]["ok"], "bad", len(res["immutable"]["mismatch"]) + len(res["immutable"]["missing"]))
print("EXTERNAL", res["external16"]["total"], res["external16"]["ok"])
print("ARCHIVES_OK", all(x["archive_ok"] for x in hist), "CURRENT_FROZEN_OK", all(x["current_frozen_ok"] for x in hist), "OLD_SHA_IN_R1", all(x["old_sha_in_r1_freeze"] for x in hist))
print("scope keys:", res["scope_keys"])
if res["files"]["mismatch"] or res["files"]["missing"] or res["immutable"]["mismatch"] or res["immutable"]["missing"]:
    print("DETAIL", json.dumps({"f": res["files"], "i_mm": res["immutable"]["mismatch"][:10], "i_miss": res["immutable"]["missing"][:10]}, ensure_ascii=False)[:3000])
