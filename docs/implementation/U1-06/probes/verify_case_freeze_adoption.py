# -*- coding: utf-8 -*-
"""U1-06 任务单第 10 行回填核验：case freeze adoption 与 freeze_manifest 的
SHA 及文件/逐例比对（只读；正式 48 例/判据零改动）。"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    adoption_p = REPO / "docs/implementation/runtime/U1_case_freeze_adoption.json"
    manifest_p = REPO / "evaluation/unified/cases/freeze_manifest.json"
    adoption = json.loads(adoption_p.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_p.read_text(encoding="utf-8-sig"))

    files_ok, files_detail = True, []
    for item in manifest["files"]:
        cur = sha(REPO / item["path"])
        ok = cur == item["sha256"]
        files_ok = files_ok and ok
        files_detail.append({"path": item["path"], "match": ok,
                              "manifest_sha256": item["sha256"],
                              "current_sha256": cur})

    cases = json.loads((REPO / manifest["cases_path"]).read_text(encoding="utf-8"))
    rows = cases["cases"] if isinstance(cases, dict) else cases
    case_ok, case_detail = True, []
    for case in rows:
        cid = case.get("case_id") or case.get("id")
        raw = json.dumps(case, sort_keys=True, ensure_ascii=False,
                          separators=(",", ":")).encode("utf-8")
        cur = hashlib.sha256(raw).hexdigest()
        ok = cur == manifest["case_fingerprints"][cid]
        case_ok = case_ok and ok
        if not ok:
            case_detail.append({"case_id": cid, "match": False})

    out = {
        "record_type": "U1-06 per task-file line-10 backfill verification (read-only)",
        "verified_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
        "adoption_file": "docs/implementation/runtime/U1_case_freeze_adoption.json",
        "adoption_sha256": sha(adoption_p),
        "adoption_internal_manifest_sha256": adoption.get("manifest_sha256"),
        "manifest_file": "evaluation/unified/cases/freeze_manifest.json",
        "manifest_sha256": sha(manifest_p),
        "adoption_internal_matches_current_manifest": (
            adoption.get("manifest_sha256") == sha(manifest_p)),
        "manifest_files_total": len(manifest["files"]),
        "manifest_files_matched": sum(1 for f in files_detail if f["match"]),
        "manifest_files_ok": files_ok,
        "manifest_files_detail": files_detail,
        "cases_total": len(rows),
        "cases_fingerprint_matched": len(rows) - len(case_detail),
        "cases_fingerprints_ok": case_ok and len(rows) == 48,
        "cases_mismatch_detail": case_detail,
        "denominators": manifest.get("denominators"),
        "thresholds": manifest.get("thresholds"),
        "business_results": "not_run（本阶段不运行 48 例正式判据；零改动）",
    }
    ev = REPO / "docs/implementation/U1-06/probes/evidence"
    ev.mkdir(parents=True, exist_ok=True)
    outp = ev / "case_freeze_adopted_verification.json"
    outp.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: out[k] for k in (
        "adoption_sha256", "manifest_sha256",
        "adoption_internal_matches_current_manifest", "manifest_files_total",
        "manifest_files_matched", "manifest_files_ok", "cases_total",
        "cases_fingerprint_matched", "cases_fingerprints_ok", "denominators",
        "thresholds")}, ensure_ascii=False, indent=1))
    print("evidence:", outp)
    return 0 if (files_ok and case_ok and len(rows) == 48
                  and adoption.get("manifest_sha256") == sha(manifest_p)) else 1


if __name__ == "__main__":
    import time
    sys.exit(main())
