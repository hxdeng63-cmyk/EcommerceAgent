"""Read-only review-record validation. Does not approve or update any stage."""

from __future__ import annotations

import argparse
import json
import re

import u1_gate as gate


def validate(stage: str, real_tree: str | None = None):
    ledger = gate.read(gate.LEDGER)
    entry = ledger["stages"][stage]
    current = gate.ROOT / f"docs/implementation/reviews/{stage}_review.json"
    record = gate.read(current)
    review_id = entry["expected_review_id"]
    assert record["review_id"] == review_id, "Wrong review_id"
    assert record["reviewer_session"] == entry["review_session"], "Wrong reviewer session"
    assert record["actual_review_turn"] == entry["minimum_review_turn"], "Wrong actual review turn"
    report_path = gate.ROOT / f"docs/implementation/{stage}/execution_report.json"
    expected_report_hash = entry["execution_report_sha256"]
    assert record["execution_report_sha256"] == expected_report_hash == gate.sha(report_path)
    archived = gate.ROOT / f"docs/implementation/reviews/{review_id}.json"
    assert current.read_bytes() == archived.read_bytes(), "Current JSON must equal complete archived review bytes"
    assert current.with_suffix(".md").read_bytes() == archived.with_suffix(".md").read_bytes(), (
        "Current/archived MD differ"
    )
    assert record["verdict"] in ("pass", "fail")
    assert isinstance(record["blocking_findings"], list)
    assert isinstance(record["fingerprints"], dict)
    fp = {}
    for name, digest in record["fingerprints"].items():
        assert isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest), (
            f"fingerprints accepts only path:64hex; move notes outside map: {name}"
        )
        name = gate.name_for(name)
        assert name.rsplit("/", 1)[-1] not in {
            "HANDOFF.md",
            "u1_status.json",
            "U1_checklist.md",
            "U1_planning_artifacts.json",
        }
        assert gate.sha(gate.path_for(name)) == digest, f"Current byte mismatch: {name}"
        fp[name] = digest
    report = gate.read(report_path)
    if "changed_files" in report:
        changed = report["changed_files"]
    else:
        changed = list(report.get("evolved_files", [])) + list(report.get("acceptance_files", []))
    for row in changed:
        name = gate.name_for(row if isinstance(row, str) else row["path"])
        assert fp.get(name) == gate.sha(gate.path_for(name)), f"Changed file lacks fingerprint: {name}"
    tree_count = 0
    if real_tree:
        source = gate.path_for(real_tree)
        tree = gate.read(source)["evidence_tree"]
        root = gate.path_for(tree["root"])
        for row in tree["files"]:
            path = root / row["path"]
            name = gate.name_for(path)
            assert gate.sha(path) == row["sha256"], f"Tree manifest bytes differ: {name}"
            assert fp.get(name) == row["sha256"], f"Real evidence file lacks fingerprint: {name}"
            tree_count += 1
        assert tree_count == tree["file_count"]
    return {
        "read_only_record_check": "pass",
        "stage": stage,
        "review_id": review_id,
        "fingerprints": len(fp),
        "changed_files": len(changed),
        "real_tree_files": tree_count,
        "stage_approval_written": False,
        "reviewer_closed_checked_by_root_later": True,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage")
    parser.add_argument("--real-tree")
    args = parser.parse_args()
    print(json.dumps(validate(args.stage, args.real_tree), ensure_ascii=False))
