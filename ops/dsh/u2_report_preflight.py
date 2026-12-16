"""Read-only author-delivery checks before dispatching an independent review."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def path_for(raw):
    p = Path(raw)
    return p if p.is_absolute() else ROOT / p


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main(stage):
    ledger = read(ROOT / "docs/implementation/runtime/u2_status.json")
    report_path = ROOT / f"docs/implementation/{stage}/execution_report.json"
    report = read(report_path)
    errors = []

    def require(ok, message):
        if not ok:
            errors.append(message)

    require(report.get("stage") == stage, "Report stage mismatch")
    require(report.get("ready_for_review") is True, "Report is not ready")
    require(report.get("executor_session") == ledger["stages"][stage]["executor_session"],
            "Report author mismatch")
    denominator = report.get("denominator") or {}
    coverage = denominator.get("coverage_split") or {}
    if "covered_by_final_json_turns" in coverage:
        covered = coverage["covered_by_final_json_turns"]
        persisted = denominator.get("persisted_totals", {}).get("persisted_turn_count")
        require(covered + coverage.get("persisted_only_turns", 0) == persisted,
                "Covered and persisted-only turn counts do not sum to persisted total")
        subset = denominator.get("run_record_subset") or {}
        for key in ("final_probe_json_turn_records", "root_json_covered_turns"):
            if key in subset:
                require(subset[key] == covered,
                        "Final-probe JSON subset count disagrees with coverage_split")
    for item in report.get("changed_files", []):
        raw = item if isinstance(item, str) else item["path"]
        p = path_for(raw)
        require(p.is_file(), "Missing changed file: " + raw)
        if p.is_file() and isinstance(item, dict) and not item.get("self"):
            require(item.get("sha256") == digest(p), "Changed file SHA mismatch: " + raw)

    tree = report.get("evidence_tree") or {}
    raw_count = 0
    for key in ("root", "persistent_root"):
        if tree.get(key):
            require(path_for(tree[key]).is_dir(), "Missing evidence root: " + tree[key])
    for raw in tree.get("retained_attempt_trees", []):
        require(path_for(raw).is_dir(), "Missing retained attempt directory: " + raw)
    if tree.get("manifest"):
        manifest_path = path_for(tree["manifest"])
        require(manifest_path.is_file(), "Missing evidence manifest: " + tree["manifest"])
        if manifest_path.is_file():
            manifest = read(manifest_path)
            files = manifest["files"]
            rows = files.items() if isinstance(files, dict) else (
                (item["path"], item) for item in files)
            for raw, item in rows:
                raw_count += 1
                p = path_for(raw)
                require(p.is_file(), "Missing raw evidence: " + raw)
                if p.is_file():
                    expected = item["sha256"] if isinstance(item, dict) else item
                    require(expected == digest(p), "Raw evidence SHA mismatch: " + raw)
                    if isinstance(item, dict) and "bytes" in item:
                        require(item["bytes"] == p.stat().st_size,
                                "Raw evidence size mismatch: " + raw)
            require(raw_count == manifest.get("file_count"), "Manifest file count mismatch")
            require(raw_count == tree.get("file_count"), "Report evidence file count mismatch")
    require(bool(tree.get("manifest")), "Missing evidence_tree.manifest")
    result = {"stage": stage, "preflight": "fail" if errors else "pass",
              "execution_report_sha256": digest(report_path),
              "raw_files_checked": raw_count, "errors": errors,
              "note": "Read-only delivery check; not independent approval"}
    print(json.dumps(result, ensure_ascii=False))
    return int(bool(errors))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage")
    raise SystemExit(main(parser.parse_args().stage))
