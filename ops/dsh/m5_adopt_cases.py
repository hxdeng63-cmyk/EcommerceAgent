"""Root adoption of independently prepared case data, not a G5 verdict."""

import json
import subprocess
from datetime import UTC, datetime

import m5_gate as g


def main():
    ledger = g.read(g.LEDGER)
    g.baseline(ledger)
    assert "M5-00" in ledger["approved_stages"]
    sid = "session-688f7fe9-c99d-494d-895f-02cc97469420"
    turn = g.closed(sid)
    assert turn == 2, "Expected formal case preparation turn must be closed"
    completion = g.read(g.RUNTIME / "M5_cases_source_audit_completion.json")
    assert completion["status"] == "done" and not completion.get("error")
    target = g.RUNTIME / "M5_case_adoption.json"
    assert not target.exists(), "Adoption is sealed; use an explicit new version for changes"
    script = g.ROOT / "evaluation/commerce/cases/oracle/validate_cases.py"
    command = [str(g.ROOT / ".venv/Scripts/python.exe"), "-X", "utf8", str(script)]
    run = subprocess.run(command, cwd=g.ROOT, capture_output=True, text=True, encoding="utf-8")
    assert run.returncode == 0, "Case validator failed; do not adopt"
    result = json.loads(run.stdout)
    assert result["pass"] is True and not result["failures"]
    evidence = {
        "record_type": "root mechanical case validation; not independent approval",
        "command": command,
        "exit_code": run.returncode,
        "result": result,
        "validator_sha256": g.sha(script),
        "at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    validation_path = g.RUNTIME / "M5_case_adoption_validation.json"
    g.write(validation_path, evidence)
    paths = sorted(
        p
        for p in (g.ROOT / "evaluation/commerce/cases").rglob("*")
        if p.is_file() and p.suffix.lower() in (".json", ".py", ".md")
    )
    paths += [g.ROOT / "Temp/m5_acceptance_freeze/freeze_report.json", validation_path]
    files = [{"path": p.relative_to(g.ROOT).as_posix(), "sha256": g.sha(p), "bytes": p.stat().st_size} for p in paths]
    adoption = {
        "record_type": "root adoption of frozen independent case inputs and expected data; not G5 approval",
        "at_utc": evidence["at_utc"],
        "source_session": sid,
        "formal_preparation_closed_turn": turn,
        "origin_job": completion["id"],
        "origin_job_completion_scope": "original source audit turn1; formal preparation is continuation turn2, no new job",
        "manifest": "evaluation/commerce/cases/manifest.json",
        "manifest_sha256": g.sha(g.ROOT / "evaluation/commerce/cases/manifest.json"),
        "development_count": 20,
        "acceptance_count": 40,
        "business_count": 24,
        "label_source": "agent_assisted",
        "human_confirmed": False,
        "blind_test": False,
        "api_binding_pending": True,
        "binding_policy": "After05, add separate transport bindings without changing frozen questions, expected values or manifest",
        "not_claimed": ["40 cases executed", "G5 pass", "human gold labels", "unseen heldout evaluation"],
        "files": files,
    }
    g.write(target, adoption)
    ledger["case_adoption"] = target.relative_to(g.ROOT).as_posix()
    ledger["case_adoption_sha256"] = g.sha(target)
    ledger["independent_cases"].update(
        status="frozen inputs/expected adopted; API bindings pending05, not G5",
        formal_preparation_closed_turn=turn,
        manifest_sha256=adoption["manifest_sha256"],
    )
    g.save(ledger)
    print(
        json.dumps(
            {
                "adopted_case_inputs": True,
                "files_bound": len(files),
                "development": 20,
                "acceptance": 40,
                "G5_claimed": False,
            }
        )
    )


if __name__ == "__main__":
    main()
