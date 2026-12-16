# -*- coding: utf-8 -*-
"""Reviewer freeze/immutability verification. Read-only on E:. Writes only to reviewer C dir.
Hashes only; never prints file contents."""
import hashlib, json, os, sys
from pathlib import Path

ROOT = Path(r"E:\python\code\MultiAgent")
MANIFEST = ROOT / "docs/implementation/runtime/MC-07E_stopped_manifest.json"
SCOPE = ROOT / "docs/implementation/runtime/MC-07E_scope_and_ownership.json"
OUT_DIR = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "out"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_map(mapping, label):
    ok, bad, missing = 0, [], []
    for rel, expected in mapping.items():
        p = ROOT / rel
        if not p.is_file():
            missing.append(rel)
            continue
        actual = sha256(p)
        if actual == expected:
            ok += 1
        else:
            bad.append({"path": rel, "expected": expected, "actual": actual})
    return {"label": label, "total": len(mapping), "ok": ok, "mismatch": bad, "missing": missing}


def main():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    scope = json.loads(SCOPE.read_text(encoding="utf-8"))
    result = {
        "manifest_sha256": sha256(MANIFEST),
        "scope_sha256": sha256(SCOPE),
        "manifest_self_report_scope_sha": manifest.get("scope_or_grant_sha256"),
        "manifest_self_report_report_sha": manifest.get("report_sha256"),
        "producer_session": manifest.get("producer_session"),
        "producer_actual_closed_turn": manifest.get("producer_actual_closed_turn"),
    }
    files_map = manifest["files"]
    imm_map = manifest["immutable_source_witnesses"]
    result["frozen_batch"] = check_map(files_map, "files")
    result["immutable_witnesses"] = check_map(imm_map, "immutable_source_witnesses")
    # scope-grant internal consistency
    result["scope_immutable_equals_manifest_immutable"] = (scope.get("immutable_source_witnesses") == imm_map)
    result["scope_source_before_sha"] = scope.get("source_before_manifest_sha256")
    sb = ROOT / scope["source_before_manifest"]
    result["scope_source_before_actual_sha"] = sha256(sb) if sb.is_file() else None
    result["scope_source_before_match"] = (result["scope_source_before_actual_sha"] == scope.get("source_before_manifest_sha256"))
    # historical witnesses: archive (old bytes) must match recorded sha; current file must equal frozen sha in files map
    hist = []
    for h in scope["historical_source_witnesses"]:
        arch = ROOT / h["archive_path"]
        cur = ROOT / h["path"]
        arch_sha = sha256(arch) if arch.is_file() else None
        cur_sha = sha256(cur) if cur.is_file() else None
        hist.append({
            "path": h["path"],
            "archive_path": h["archive_path"],
            "recorded_old_sha": h["sha256"],
            "archive_actual_sha": arch_sha,
            "archive_matches_old": arch_sha == h["sha256"],
            "current_sha": cur_sha,
            "frozen_sha": files_map.get(h["path"]),
            "current_matches_frozen": cur_sha == files_map.get(h["path"]),
            "evolved": cur_sha != h["sha256"],
            "ledger": h["authority_ledger"],
            "ledger_sha_recorded": h["authority_ledger_sha256"],
            "ledger_sha_actual": sha256(ROOT / h["authority_ledger"]) if (ROOT / h["authority_ledger"]).is_file() else None,
        })
    result["historical_source_witnesses"] = hist
    # new files must not have existed before (no archive expected)
    new_files = scope["new_files"]
    result["new_files"] = [{"path": n, "exists": (ROOT / n).is_file(), "sha256": sha256(ROOT / n) if (ROOT / n).is_file() else None,
                            "in_frozen_batch": n in files_map} for n in new_files]
    # allowed existing files must all be in frozen batch
    result["allowed_existing_all_frozen"] = all(a in files_map for a in scope["allowed_existing_files"])
    # frozen batch outside scope? list any frozen file not in allowed+new+scope+report+evidence+Temp author dir
    scoped = set(scope["allowed_existing_files"]) | set(new_files)
    extras = [f for f in files_map if f not in scoped]
    result["frozen_batch_non_source_entries_count"] = len(extras)
    (OUT_DIR / "verify_freeze.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "frozen_batch": {k: result["frozen_batch"][k] for k in ("total", "ok")},
        "frozen_mismatch": len(result["frozen_batch"]["mismatch"]),
        "frozen_missing": len(result["frozen_batch"]["missing"]),
        "immutable_total": result["immutable_witnesses"]["total"],
        "immutable_ok": result["immutable_witnesses"]["ok"],
        "immutable_mismatch": len(result["immutable_witnesses"]["mismatch"]),
        "immutable_missing": len(result["immutable_witnesses"]["missing"]),
        "scope_imm_eq": result["scope_immutable_equals_manifest_immutable"],
        "source_before_match": result["scope_source_before_match"],
        "hist_archive_ok": all(h["archive_matches_old"] for h in hist),
        "hist_current_frozen_ok": all(h["current_matches_frozen"] for h in hist),
        "hist_evolved": [h["path"] for h in hist if h["evolved"]],
        "allowed_all_frozen": result["allowed_existing_all_frozen"],
    }, ensure_ascii=False, indent=2))
    if result["frozen_batch"]["mismatch"] or result["frozen_batch"]["missing"]:
        print("FROZEN MISMATCH/MISSING:", json.dumps({"mm": result["frozen_batch"]["mismatch"], "miss": result["frozen_batch"]["missing"]}, indent=2))
    if result["immutable_witnesses"]["mismatch"] or result["immutable_witnesses"]["missing"]:
        print("IMMUTABLE MISMATCH/MISSING:", json.dumps({"mm": result["immutable_witnesses"]["mismatch"][:20], "miss": result["immutable_witnesses"]["missing"][:20]}, indent=2))


if __name__ == "__main__":
    main()
