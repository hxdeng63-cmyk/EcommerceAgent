"""Sequential U2 coordination. The root ledger is not an independent approval."""

from __future__ import annotations

import argparse
import json
import re
from datetime import UTC, datetime
from pathlib import Path

import u1_gate as u1

ROOT = u1.ROOT
RUNTIME = ROOT / "docs/implementation/runtime"
LEDGER = RUNTIME / "u2_status.json"


def read(path):
    return u1.read(path)


def sha(path):
    return u1.sha(path)


def write(path, value):
    u1.write(path, value)


def save(ledger):
    ledger["updated_at_utc"] = datetime.now(UTC).isoformat()
    write(LEDGER, ledger)


def baseline(ledger):
    u1.baseline(read(u1.LEDGER))
    manifest = ROOT / ledger["baseline_manifest"]
    assert sha(manifest) == ledger["baseline_manifest_sha256"]
    for row in read(manifest)["files"]:
        assert sha(ROOT / row["archive_path"]) == row["sha256"], row["archive_path"]
        if row["path"].startswith(("docs/implementation/U1-07/", "docs/implementation/reviews/", "evaluation/")):
            assert sha(ROOT / row["path"]) == row["sha256"], row["path"]
    return {"baseline": "pass", "protected_original_files": 645, "u2_archived_files": 9}


def authorize(ledger, stage, names):
    baseline(ledger)
    assert ledger["current_stage"] == stage
    previous = list(ledger["stages"])[: list(ledger["stages"]).index(stage)]
    assert previous == ledger["approved_stages"], "Previous stage not approved"
    old = read(u1.LEDGER)
    protected = {x["path"] for x in read(ROOT / old["baseline_manifest"])["files"]}
    for raw in names:
        name = u1.name_for(raw)
        assert name not in protected and not name.startswith("evaluation/unified/cases/")
        assert name in old["current_source_bindings"], "Only approved new-U1 files require evolution"
        assert not u1.pending_evolution(old, name), "Pending evolution already exists"
        digest = sha(ROOT / name)
        assert digest == old["current_source_bindings"][name]
        archive = RUNTIME / "u2_source_revisions" / stage / name
        assert not archive.exists()
        archive.parent.mkdir(parents=True, exist_ok=True)
        archive.write_bytes((ROOT / name).read_bytes())
        item = {
            "path": name,
            "old_sha256": digest,
            "archive_path": u1.name_for(archive),
            "u2_stage": stage,
            "authorization": "2026-12-10 user authorized sequential U2 improvements",
        }
        ledger["source_evolution_authorizations"].append(item)
        # U1 remains a closed historical batch. This permits exact new-U1 source
        # revisions under the explicit U2 authorization without reopening its reviews.
        old["source_evolution_authorizations"].append(
            {
                **item,
                "target_stage": old["current_stage"],
                "external_batch": "U2",
                "reason": "Post-U1 user-authorized U2 evolution; must be adopted by independent U2 review",
            }
        )
    write(u1.LEDGER, old)
    save(ledger)
    return {"authorized_stage": stage, "paths": names}


def prepare(ledger, stage):
    baseline(ledger)
    assert ledger["current_stage"] == stage
    e = ledger["stages"][stage]
    report = ROOT / f"docs/implementation/{stage}/execution_report.json"
    data = read(report)
    assert data["ready_for_review"] is True
    author_turn = u1.closed(e["executor_session"])
    assert author_turn >= e["minimum_executor_turn"]
    assert data["executor_session"] == e["executor_session"]
    assert data["actual_execution_turn"] == author_turn
    review_turn = u1.closed(ledger["reviewer_session"]) + 1
    review_id = f"{stage}-review-{len(e.get('review_attempts', [])) + 1}"
    e.update(
        status="reviewing",
        executor_turn=author_turn,
        execution_report_sha256=sha(report),
        expected_review_id=review_id,
        review_session=ledger["reviewer_session"],
        minimum_review_turn=review_turn,
    )
    task = RUNTIME / "u2_requests" / f"{review_id}_task.txt"
    binding = {
        "stage": stage,
        "review_id": review_id,
        "reviewer_session": e["review_session"],
        "actual_review_turn": review_turn,
        "executor_session": e["executor_session"],
        "closed_executor_turn": author_turn,
        "execution_report": str(report),
        "execution_report_sha256": sha(report),
        "previous_attempts": e.get("review_attempts", []),
        "source_evolution": [a for a in ledger["source_evolution_authorizations"] if a["u2_stage"] == stage],
    }
    task.write_text(
        "你是同一原生DSH-flash独立审查者C，不是作者。你不是唯一Agent，不撤回他人修改。\n"
        "只写本阶段reviews的当前/唯一版本JSON和MD，以及Temp/u2_review/<stage>/<review_id>/。"
        "不改生产、作者报告、冻结用例、旧审批或root台账。不能仅凭作者自报批准。\n"
        "实际绑定：\n" + json.dumps(binding, ensure_ascii=False, indent=2) + "\n"
        "读作者报告、任务书与实证，独立核查真实归属/字节/接线/请求、原始分母和旧负面发现。"
        "适用门槛由root专项补充，不扩大未来阶段。必要独立复现应针对当前修复。\n"
        "输出review_id、stage、verdict(pass/fail)、reviewer_session、reviewer_tier=flash、"
        "actual_review_turn、executor_session、execution_closed_turn、execution_report_sha256、"
        "blocking_findings、non_blocking_findings、verified_facts、limitations、"
        "independent_commands_and_results、fingerprints。fingerprints只放实算路径->完整64hex，"
        "覆盖报告全部changed_files、全部本轮原始证据与授权演进路径（包括未改的授权路径）。\n"
        f"本轮唯一版本docs/implementation/reviews/{review_id}.json/.md；"
        f"完整同字节当前版本docs/implementation/reviews/{stage}_review.json/.md。"
        "不要SHA绑定COMMANDER/HANDOFF/u1_status/u2_status/ROOT_NEXT或动态协调台账。\n"
        f"结束前运行 python -X utf8 ops/dsh/u2_gate.py check-record {stage}，exit0后停写结束实际回合；"
        "检查器是只读机械记录核查，不自审批、不要求你活跃回合已CLOSED；root结束后finish。\n",
        encoding="utf-8",
    )
    req = {
        "name": "dsh_session_prompt",
        "arguments": {"session": e["review_session"], "task": "", "wait_seconds": 120, "handoff": False},
        "task_file": str(task),
        "timeout_ms": 150000,
        "output_fields": ["sessionId", "delivered", "done", "waitedSeconds"],
    }
    request = task.with_name(f"{review_id}_request.json")
    write(request, req)
    ledger["phase"] = "reviewing"
    save(ledger)
    return {"request": u1.name_for(request), "review_id": review_id, "review_turn": review_turn}


def check(ledger, stage):
    e = ledger["stages"][stage]
    path = ROOT / f"docs/implementation/reviews/{stage}_review.json"
    q = read(path)
    assert q["review_id"] == e["expected_review_id"]
    assert q["reviewer_session"] == e["review_session"] not in ledger["author_sessions"]
    assert q["reviewer_tier"] == e.get("reviewer_tier", ledger["reviewer_tier"])
    assert q["actual_review_turn"] == e["minimum_review_turn"]
    assert q["executor_session"] == e["executor_session"]
    assert q["execution_closed_turn"] == e["executor_turn"]
    report = ROOT / f"docs/implementation/{stage}/execution_report.json"
    assert q["execution_report_sha256"] == e["execution_report_sha256"] == sha(report)
    archive = path.with_name(q["review_id"] + ".json")
    assert path.read_bytes() == archive.read_bytes()
    assert path.with_suffix(".md").read_bytes() == archive.with_suffix(".md").read_bytes()
    assert q["verdict"] in ("pass", "fail")
    assert isinstance(q["blocking_findings"], list)
    fp = {}
    for raw, digest in q["fingerprints"].items():
        name = u1.name_for(raw)
        assert re.fullmatch(r"[0-9a-f]{64}", digest or ""), raw
        assert Path(name).name not in {
            "HANDOFF.md",
            "COMMANDER.md",
            "u1_status.json",
            "u2_status.json",
            "U1_ROOT_NEXT.json",
        }
        assert sha(u1.path_for(name)) == digest, name
        fp[name] = digest
    report_data = read(report)
    for row in report_data["changed_files"]:
        name = u1.name_for(row if isinstance(row, str) else row["path"])
        assert fp.get(name) == sha(u1.path_for(name)), "Missing changed fingerprint: " + name
    tree = report_data.get("evidence_tree") or {}
    if tree.get("manifest"):
        manifest = read(u1.path_for(tree["manifest"]))
        files = manifest["files"]
        rows = files.items() if isinstance(files, dict) else ((item["path"], item) for item in files)
        count = 0
        for raw, item in rows:
            name = u1.name_for(raw)
            digest = item["sha256"] if isinstance(item, dict) else item
            assert sha(u1.path_for(name)) == digest, "Raw tree bytes differ: " + name
            assert fp.get(name) == digest, "Missing raw evidence fingerprint: " + name
            count += 1
        assert count == manifest["file_count"]
    for dirname in tree.get("retained_attempt_trees", []):
        directory = u1.path_for(dirname)
        assert directory.is_dir(), "Missing retained attempt tree: " + dirname
        for path in directory.rglob("*"):
            if path.is_file():
                name = u1.name_for(path)
                assert fp.get(name) == sha(path), "Missing retained attempt fingerprint: " + name
    for a in ledger["source_evolution_authorizations"]:
        if a["u2_stage"] == stage:
            assert fp.get(a["path"]) == sha(ROOT / a["path"])
    return q, fp


def finish(ledger, stage):
    baseline(ledger)
    e = ledger["stages"][stage]
    assert u1.closed(e["executor_session"]) == e["executor_turn"]
    assert u1.closed(e["review_session"]) == e["minimum_review_turn"]
    q, fp = check(ledger, stage)
    assert not any(x["review_id"] == q["review_id"] for x in e.get("review_attempts", []))
    event = {
        "review_id": q["review_id"],
        "verdict": q["verdict"],
        "actual_review_turn": q["actual_review_turn"],
        "review_json_sha256": sha(ROOT / f"docs/implementation/reviews/{stage}_review.json"),
        "execution_report_sha256": e["execution_report_sha256"],
    }
    e.setdefault("review_attempts", []).append(event)
    if q["verdict"] != "pass" or q["blocking_findings"]:
        e["status"] = ledger["phase"] = "repairing"
        save(ledger)
        return event
    assert list(ledger["stages"])[: list(ledger["stages"]).index(stage)] == ledger["approved_stages"]
    old = read(u1.LEDGER)
    for a in ledger["source_evolution_authorizations"]:
        if a["u2_stage"] != stage or a.get("adopted_in_review"):
            continue
        a.update(new_sha256=fp[a["path"]], adopted_in_review=q["review_id"])
        for ua in old["source_evolution_authorizations"]:
            if ua.get("external_batch") == "U2" and ua.get("u2_stage") == stage and ua["path"] == a["path"]:
                ua.update(new_sha256=fp[a["path"]], adopted_in_review=q["review_id"])
    old["current_source_bindings"].update(fp)
    write(u1.LEDGER, old)
    ledger["source_bindings"].update(fp)
    ledger["approved_stages"].append(stage)
    e.update(status="pass", review_id=q["review_id"], review_json_sha256=event["review_json_sha256"])
    keys = list(ledger["stages"])
    i = keys.index(stage)
    ledger["phase"] = "stage_passed"
    if i + 1 < len(keys):
        ledger["current_stage"] = keys[i + 1]
    else:
        ledger.update(complete=True, phase="complete")
    save(ledger)
    return event


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["baseline", "authorize", "prepare-review", "check-record", "finish-review"])
    p.add_argument("stage", nargs="?")
    p.add_argument("paths", nargs="*")
    args = p.parse_args()
    ledger = read(LEDGER)
    if args.command == "baseline":
        result = baseline(ledger)
    elif args.command == "authorize":
        result = authorize(ledger, args.stage, args.paths)
    elif args.command == "prepare-review":
        result = prepare(ledger, args.stage)
    elif args.command == "check-record":
        q, fp = check(ledger, args.stage)
        result = {
            "record_check": "pass",
            "review_id": q["review_id"],
            "fingerprints": len(fp),
            "approval_written": False,
        }
    else:
        result = finish(ledger, args.stage)
    print(json.dumps(result, ensure_ascii=False))
