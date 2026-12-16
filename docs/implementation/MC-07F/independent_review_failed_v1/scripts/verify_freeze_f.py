# -*- coding: utf-8 -*-
"""MC-07F reviewer freeze verification. Read-only on E:. Hashes only; never opens SQLite (bytes hashed only)."""
import hashlib, json, sys
from pathlib import Path
ROOT = Path(r"E:\python\code\MultiAgent")
MANIFEST = ROOT / "docs/implementation/runtime/MC-07F_stopped_manifest.json"
SCOPE = ROOT / "docs/implementation/runtime/MC-07F_scope_and_ownership.json"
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
res = {"manifest_sha256": sha256(MANIFEST), "scope_sha256": sha256(SCOPE)}
for k, v in m.items():
    if not isinstance(v, (dict, list)): res[f"manifest.{k}"] = v
res["manifest_keys"] = {k: (len(v) if isinstance(v, (dict, list)) else v) for k, v in m.items()}
files = m.get("files") or m.get("frozen_files") or {}
imm = m.get("immutable_source_witnesses") or m.get("immutable") or {}
ext = m.get("protected_external_source_witnesses") or m.get("verified_external_original_witnesses") or {}
subs = m.get("historical_live_file_substitutions") or s["historical_live_file_substitutions"]
res["files"] = check_map(files, ROOT); res["immutable"] = check_map(imm, ROOT); res["external16"] = check_map(ext, ROOT)
res["scope_immutable_equals_manifest"] = (s.get("immutable_source_witnesses") == imm) if imm else None
res["scope_subs_equals_manifest"] = (subs == s["historical_live_file_substitutions"])
res["scope_imm_eq"] = s.get("immutable_source_witnesses") == imm
sb = s["source_before_manifest"]
res["source_before_manifest_match"] = sha256(ROOT / sb) == s["source_before_manifest_sha256"] == (m.get("source_before_manifest_sha256") or s["source_before_manifest_sha256"])
sbm = json.loads((ROOT / sb).read_text(encoding="utf-8"))
sb_entries = sbm["files"] if isinstance(sbm, dict) and "files" in sbm else sbm
res["source_before_entries"] = len(sb_entries)
hist = []
for live, h in subs.items():
    arch = ROOT / h["archive_path"]; cur = ROOT / live
    hist.append({"live": live, "archive_matches_old": arch.is_file() and sha256(arch) == h["old_sha256"], "current_matches_frozen": cur.is_file() and sha256(cur) == files.get(live),
                 "changed_vs_old": cur.is_file() and sha256(cur) != h["old_sha256"]})
res["historical_live"] = hist
res["changed_list"] = [x["live"] for x in hist if x["changed_vs_old"]]; res["unchanged_list"] = [x["live"] for x in hist if not x["changed_vs_old"]]
res["new_files"] = [{"path": n, "exists": (ROOT / n).is_file(), "sha256": sha256(ROOT / n) if (ROOT / n).is_file() else None, "in_frozen": n in files} for n in s["new_files"]]
res["allowed_all_frozen"] = all(a in files for a in s["allowed_existing_files"])
led = s.get("historical_root_ledger_substitution")
if led:
    res["ledger"] = {"path": led["path"], "current_matches_new": sha256(ROOT / led["path"]) == led["new_sha256"], "archive_matches_old": sha256(ROOT / led["old_bytes_archive"]) == led["old_sha256"],
                     "immutable_records_new": imm.get(led["path"]) == led["new_sha256"], "predecessor_adoption_match": sha256(ROOT / s["predecessor_adoption"]) == s["predecessor_adoption_sha256"],
                     "root_conditions_match": sha256(ROOT / s["root_conditions"]) == s["root_conditions_sha256"]}
(OUT_DIR / "verify_freeze_f.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({k: res[k] for k in res if k not in ("files", "immutable", "external16", "historical_live", "new_files")}, ensure_ascii=False, indent=1))
print("FILES", res["files"]["total"], res["files"]["ok"], "bad", len(res["files"]["mismatch"]) + len(res["files"]["missing"]))
print("IMMUTABLE", res["immutable"]["total"], res["immutable"]["ok"], "bad", len(res["immutable"]["mismatch"]) + len(res["immutable"]["missing"]))
print("EXTERNAL", res["external16"]["total"], res["external16"]["ok"])
print("ARCHIVES_OK", all(x["archive_matches_old"] for x in hist), "CURRENT_FROZEN_OK", all(x["current_matches_frozen"] for x in hist))
print("CHANGED", res["changed_list"]); print("UNCHANGED", res["unchanged_list"]); print("NEW", res["new_files"])
if res["files"]["mismatch"] or res["files"]["missing"] or res["immutable"]["mismatch"] or res["immutable"]["missing"]:
    print("DETAIL", json.dumps({"f": res["files"], "i_mm": res["immutable"]["mismatch"][:10], "i_miss": res["immutable"]["missing"][:10]}, ensure_ascii=False)[:3000])
