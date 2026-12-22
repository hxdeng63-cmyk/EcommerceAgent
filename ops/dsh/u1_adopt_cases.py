"""Root byte-preserving case adoption; this does not approve a stage or grade cases."""

from __future__ import annotations

import collections
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import u1_gate as gate

ROOT = gate.ROOT
SOURCE = ROOT / "Temp/u1_support"
TARGET = ROOT / "evaluation/unified/cases"
VALIDATOR = ROOT / "evaluation/unified/validation/validate_cases.py"
MAP = {
    "agent/unified/contract.py": "oracle/spec_snapshots/agent/unified/contract.py",
    "agent/unified/contract_legacy_compat.py": "oracle/spec_snapshots/agent/unified/contract_legacy_compat.py",
}
GROUPS = {
    "routing": 12,
    "multi_turn": 12,
    "cross_capability_evidence": 8,
    "fault_lifecycle": 8,
    "compatibility_isolation": 8,
}
HARD = ["U1B-RT-01", "U1B-RT-04", "U1B-RT-07", "U1B-MT-09", "U1B-CE-01"]


def copy_same(source: Path, target: Path):
    data = source.read_bytes()
    if target.exists():
        assert target.read_bytes() == data, f"Refuse overwriting different adoption bytes: {target}"
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    assert gate.sha(source) == gate.sha(target)


def main():
    ledger = gate.read(gate.LEDGER)
    assert not ledger.get("case_adoption"), "Cases already adopted; do not freeze again"
    gate.baseline(ledger)
    session = ledger["support_session"]
    turn = gate.closed(session)
    assert turn >= ledger["minimum_support_turn"], "Support author is still writing"
    report_path = SOURCE / "support_report.json"
    report = gate.read(report_path)
    assert report.get("ready_for_root_adoption") is True
    assert report["author"]["dsh_session"] == session
    assert report["author"]["actual_turn"] == turn, "Report must use its own session's actual turn"
    technical = ledger["technical_pre_review"]
    assert technical["technical_verdict"] == "pass"
    assert gate.closed(technical["reviewer_session"]) >= technical["closed_turn"]
    assert gate.sha(ROOT / technical["review_json"]) == technical["review_json_sha256"]
    # Every declared byte is checked, including the preserved original author's provenance.
    for name, row in report["deliverables"].items():
        assert gate.sha(ROOT / name) == row["sha256"], f"Stale support report: {name}"
    cases_doc = gate.read(SOURCE / "cases.json")
    cases = cases_doc["cases"]
    assert len(cases) == 48 and len({c["case_id"] for c in cases}) == 48
    assert dict(collections.Counter(c["group"] for c in cases)) == GROUPS
    assert dict(collections.Counter(c["class"] for c in cases)) == {"normal": 32, "governance": 16}
    draft = gate.read(SOURCE / "manifest_draft.json")
    actual_case_hashes = {}
    import hashlib

    for case in cases:
        raw = json.dumps(case, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        actual_case_hashes[case["case_id"]] = hashlib.sha256(raw).hexdigest()
    assert actual_case_hashes == draft["cases_sha256"]
    assert set(HARD) == set(draft["denominator"]["hard_no_tolerance_case_ids"])
    assert set(HARD) == set(report["invariants_unchanged"]["hard_no_tolerance"])
    assert not (TARGET / "freeze_manifest.json").exists()
    names = [
        "cases.json",
        "case_schema.json",
        "case_design.md",
        "manifest_draft.json",
        "oracle/oracle_bindings.json",
        "oracle/source_hashes.json",
        "oracle/semantic_status_mapping.json",
        *MAP.values(),
    ]
    source_hashes = gate.read(SOURCE / "oracle/source_hashes.json")["files"]
    for original, snapshot in MAP.items():
        assert gate.sha(SOURCE / snapshot) == source_hashes[original] == gate.sha(ROOT / original)
    for name in names:
        copy_same(SOURCE / name, TARGET / name)
    map_path = TARGET / "source_resolution_map.json"
    gate.write(map_path, {"source_resolution_map": MAP})
    names.append("source_resolution_map.json")
    copy_same(SOURCE / "dev/validator.py", VALIDATOR)
    before = {name: gate.sha(TARGET / name) for name in names}
    result_path = gate.RUNTIME / "U1_case_adoption_validation.json"
    # Deny accidental reads of the mutable B directory in this validator process.
    wrapper = gate.RUNTIME / "u1_requests/U1_case_validation_read_guard.py"
    gate.write(
        wrapper.with_suffix(".metadata.json"),
        {
            "purpose": "Validation-process-only read guard; no production monkeypatch",
            "denied_input_root": gate.name_for(SOURCE),
        },
    )
    wrapper.write_text(
        "import pathlib,runpy,sys\n"
        "blocked=pathlib.Path(sys.argv[1]).resolve()\n"
        "script=sys.argv[2];sys.argv=sys.argv[2:]\n"
        "def audit(event,args):\n"
        " if event=='open' and isinstance(args[0],(str,bytes)):\n"
        "  p=pathlib.Path(args[0]).resolve()\n"
        "  if p==blocked or blocked in p.parents: raise RuntimeError('Mutable support input read: '+str(p))\n"
        "sys.addaudithook(audit)\n"
        "runpy.run_path(script,run_name='__main__')\n",
        encoding="utf-8",
    )
    command = [
        sys.executable,
        "-X",
        "utf8",
        str(wrapper),
        str(SOURCE),
        str(VALIDATOR),
        "--case-root",
        str(TARGET),
        "--source-map",
        str(map_path),
        "--result-out",
        str(result_path),
    ]
    run = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    gate.write(
        gate.RUNTIME / "U1_case_adoption_validation_command.json",
        {
            "command": command,
            "exit_code": run.returncode,
            "stdout": run.stdout,
            "stderr": run.stderr,
            "formal_inputs_unchanged": before == {name: gate.sha(TARGET / name) for name in names},
        },
    )
    assert run.returncode == 0, run.stderr or run.stdout
    assert before == {name: gate.sha(TARGET / name) for name in names}, "Validator changed frozen input bytes"
    result = gate.read(result_path)
    assert result["summary"]["cases"] == 48 and result["summary"]["error_count"] == 0
    manifest_path = TARGET / "freeze_manifest.json"
    manifest = {
        "record_type": "Root adoption of independent support cases; not stage approval or business results",
        "version": "u1-freeze-1",
        "frozen_at_utc": datetime.now(UTC).isoformat(),
        "support_session": session,
        "support_closed_turn": turn,
        "support_report": gate.name_for(report_path),
        "support_report_sha256": gate.sha(report_path),
        "original_and_recovery_authorship": {k: report[k] for k in ("author", "recovery_author") if k in report},
        "files": [{"path": gate.name_for(TARGET / n), "sha256": before[n]} for n in names]
        + [{"path": gate.name_for(VALIDATOR), "sha256": gate.sha(VALIDATOR)}],
        "cases_path": gate.name_for(TARGET / "cases.json"),
        "case_fingerprints": actual_case_hashes,
        "denominators": {"normal": 32, "governance": 16},
        "thresholds": {"normal_min_pass": 30, "governance_min_pass": 16},
        "group_counts": GROUPS,
        "must_true_pass_ids": HARD,
        "capability_real_success_required": cases_doc["capability_real_success_required"],
        "source_resolution_map": MAP,
        "validation_input_manifest": gate.name_for(TARGET / "manifest_draft.json"),
        "validation_input_manifest_note": "Byte-preserved author manifest used by the validator; this root freeze manifest independently binds every adopted file and the same 48 canonical case hashes",
        "current_runtime_source_sha_at_freeze": {p: gate.sha(ROOT / p) for p in MAP},
        "self_reference": False,
        "business_cases_executed_by_adoption": 0,
        "semantic_compatibility": "Runtime must retain frozen ABI/rules even when approved new U1 source evolves",
    }
    gate.write(manifest_path, manifest)
    adoption_path = gate.RUNTIME / "U1_case_freeze_adoption.json"
    gate.write(
        adoption_path,
        {
            "record_type": "Root byte-preserving adoption; independent stage review still required",
            "manifest": gate.name_for(manifest_path),
            "manifest_sha256": gate.sha(manifest_path),
            "support_session": session,
            "support_closed_turn": turn,
            "support_report": gate.name_for(report_path),
            "support_report_sha256": gate.sha(report_path),
            "technical_pre_review": technical["review_json"],
            "technical_pre_review_sha256": technical["review_json_sha256"],
            "validation": gate.name_for(result_path),
            "validation_sha256": gate.sha(result_path),
            "command_record": gate.name_for(gate.RUNTIME / "U1_case_adoption_validation_command.json"),
            "immutable_inputs_unchanged": True,
            "business_results": "not_run",
        },
    )
    ledger["case_adoption"] = gate.name_for(adoption_path)
    ledger["case_adoption_sha256"] = gate.sha(adoption_path)
    ledger["support_status"] = "candidate_adopted_after_actual_closed_turn"
    ledger["phase"] = "awaiting_execution_report_binding"
    ledger["stages"]["U1-00"]["status"] = "executing"
    gate.save(ledger)
    gate.frozen_cases(ledger)
    print(
        json.dumps(
            {
                "case_adoption": ledger["case_adoption"],
                "manifest_sha256": gate.sha(manifest_path),
                "cases": 48,
                "business_results": "not_run",
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
