"""Release the M4-04 root hold only against closed independent review evidence."""

import json
from datetime import UTC, datetime
from pathlib import Path

import m4_gate as gate


def main():
    ledger = gate.read(gate.LEDGER)
    entry = ledger["stages"]["M4-04"]
    qpath = gate.ROOT / "docs/implementation/reviews/M4-04_review.json"
    q = gate.read(qpath)
    assert entry.get("root_gate_hold") is True
    assert q["review_id"] == entry["expected_review_id"] == "M4-04-review-3"
    assert q["verdict"] == "pass" and not q.get("blocking_findings")
    assert gate.closed(entry["executor_session"]) == 6
    assert gate.closed(entry["review_session"]) == 3
    assert entry["executor_session"] != entry["review_session"]
    assert q["reviewer"]["session_id"] == entry["review_session"]
    gate.assert_upstream_baseline()
    gate.assert_security_released(ledger)
    for name, expected in q["fingerprints"].items():
        path = Path(name)
        path = path if path.is_absolute() else gate.ROOT / path
        assert gate.sha(path) == expected, "Reviewed artifact drift: " + name
    report = gate.ROOT / "docs/implementation/M4-04/execution_report.json"
    assert gate.read(report)["report_version"] == 5
    assert q["fingerprints"][report.relative_to(gate.ROOT).as_posix()] == gate.sha(report)
    proofpath = gate.RUNTIME / "M4_unknown_post_probe_after_fix_root.json"
    proof = gate.read(proofpath)
    source = gate.ROOT / "scripts/indexing/m4_build_index.py"
    probe = gate.ROOT / "ops/dsh/m4_unknown_post_probe.py"
    assert proof["all_ok"] is True and len(proof["cases"]) == 3
    assert all(c["ok"] is True and c["post_attempts"] == 1 for c in proof["cases"])
    assert proof["source_sha256"] == gate.sha(source)
    assert proof["probe_sha256"] == gate.sha(probe)
    assert q["fingerprints"][source.relative_to(gate.ROOT).as_posix()] == gate.sha(source)
    holdpath = gate.RUNTIME / "M4-04_root_gate_hold.json"
    releasepath = gate.RUNTIME / "M4-04_root_gate_release.json"
    assert not releasepath.exists(), "Preserve existing release; inspect before changing"
    record = {
        "record_type": "root-scoped hold release; independent review remains separately authoritative",
        "at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "stage": "M4-04",
        "finding_id": "ROOT-M4-04-POST-UNKNOWN",
        "hold_path": holdpath.relative_to(gate.ROOT).as_posix(),
        "hold_sha256": gate.sha(holdpath),
        "historical_hold_bytes_preserved": True,
        "independent_review_id": q["review_id"],
        "independent_review_json_sha256": gate.sha(qpath),
        "execution_report_sha256": gate.sha(report),
        "root_fault_probe_path": proofpath.relative_to(gate.ROOT).as_posix(),
        "root_fault_probe_sha256": gate.sha(proofpath),
        "production_source_sha256": gate.sha(source),
        "closure_basis": "Root actual production-helper fault injection: all three outcomes use one POST; lost response reads back the committed chunk, no-commit unknown fails closed. Independent review of the same current source is pass with zero blocking findings; all review fingerprints verified.",
        "scope": "Release M4-04 hold only; M4-05/06 and full G4 acceptance remain gated.",
        "executor_closed_turn": 6,
        "reviewer_closed_turn": 3,
    }
    gate.write(releasepath, record)
    entry.update(root_gate_hold=False, root_gate_release=releasepath.relative_to(gate.ROOT).as_posix())
    gate.save(ledger)
    print(json.dumps({"released": True, "review_id": q["review_id"], "release_sha256": gate.sha(releasepath)}))


if __name__ == "__main__":
    main()
