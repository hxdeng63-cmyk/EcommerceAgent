"""Root coordination for U1. This ledger is not independent approval."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import m5_gate

ROOT = Path(__file__).resolve().parents[2]
RUNTIME = ROOT / "docs/implementation/runtime"
LEDGER = RUNTIME / "u1_status.json"
PACK = ROOT / "技术文档/DSH执行任务/U1"


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def path_for(name):
    path = Path(name)
    return path if path.is_absolute() else ROOT / path


def name_for(path):
    path = Path(path)
    path = path if path.is_absolute() else ROOT / path
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def closed(session):
    # The helper only reads the public turnBoundary cell, never private messages.
    return m5_gate.closed(session)


def frozen_cases(ledger):
    if not ledger.get("case_adoption"):
        return
    ap = ROOT / ledger["case_adoption"]
    assert sha(ap) == ledger["case_adoption_sha256"], "Case adoption changed"
    adopted = read(ap)
    mp = ROOT / adopted["manifest"]
    assert sha(mp) == adopted["manifest_sha256"], "Case manifest changed"
    manifest = read(mp)
    for item in manifest["files"]:
        assert sha(ROOT / item["path"]) == item["sha256"], "Frozen case/oracle changed: " + item["path"]
    cases = read(ROOT / manifest["cases_path"])
    rows = cases["cases"] if isinstance(cases, dict) else cases
    assert len(rows) == 48
    ids = set()
    for case in rows:
        cid = case.get("case_id") or case.get("id")
        assert cid and cid not in ids
        ids.add(cid)
        raw = json.dumps(case, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        assert hashlib.sha256(raw).hexdigest() == manifest["case_fingerprints"][cid], cid
    assert manifest["denominators"] == {"normal": 32, "governance": 16}
    assert manifest["thresholds"] == {"normal_min_pass": 30, "governance_min_pass": 16}


def pending_evolution(ledger, name):
    for item in reversed(ledger.get("source_evolution_authorizations", [])):
        if item["path"] == name and not item.get("adopted_in_review"):
            return item
    return None


def baseline(ledger):
    mp = ROOT / ledger["baseline_manifest"]
    assert sha(mp) == ledger["baseline_manifest_sha256"], "Protected manifest changed"
    for item in read(mp)["files"]:
        assert sha(path_for(item["path"])) == item["sha256"], "Old protected artifact changed: " + item["path"]
        assert sha(ROOT / item["archive_path"]) == item["sha256"], "Protected archive changed"
    m5_gate.baseline(m5_gate.read(m5_gate.LEDGER))
    frozen_cases(ledger)
    for name, digest in ledger.get("current_source_bindings", {}).items():
        if sha(path_for(name)) == digest:
            continue
        auth = pending_evolution(ledger, name)
        assert auth and auth["old_sha256"] == digest, "Unreleased U1 source change: " + name
        assert sha(ROOT / auth["archive_path"]) == digest, "U1 old source archive changed"
        assert auth["target_stage"] == ledger["current_stage"], "Source revision belongs to another stage"


def save(ledger):
    ledger["updated_at"] = datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")
    write(LEDGER, ledger)
    labels = {
        "pending": "待执行",
        "dispatching": "派发中",
        "executing": "执行中",
        "awaiting_case_adoption": "等待正式案例采用",
        "reviewing": "独立审批中",
        "repairing": "定点修复中",
        "pass": "通过",
    }
    lines = [
        "# U1 统一主Agent与多轮编排实施清单",
        "",
        "用户已授权八阶段连续执行；原生DSH-pro实施，不同会话DSH-flash独立审批；flash确实不可用时另派独立pro。",
        "",
        "|阶段|内容|状态|独立审批|",
        "|---|---|---|---|",
    ]
    for sid, entry in ledger["stages"].items():
        rid = entry.get("review_id")
        link = f"[{rid}](reviews/{sid}_review.md)" if rid else "—"
        lines.append(f"|{sid}|{entry['title']}|{labels.get(entry['status'], entry['status'])}|{link}|")
    lines += [
        "",
        f"当前独立通过{len(ledger['approved_stages'])}/8；当前阶段{ledger['current_stage']}。",
        "",
        "方案审批不等于实施审批；U1完成不自动代表原V1全项目完成。",
    ]
    (ROOT / "docs/implementation/U1_checklist.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def prepare_review(ledger, stage):
    baseline(ledger)
    e = ledger["stages"][stage]
    turn = closed(e["executor_session"])
    assert turn >= e["minimum_executor_turn"], "Executor did not finish required turn"
    if stage == "U1-00":
        assert ledger.get("case_adoption"), "Formal cases must be adopted before review"
    rp = ROOT / f"docs/implementation/{stage}/execution_report.json"
    report = read(rp)
    assert report.get("ready_for_review") is True or report.get("status") == "ready_for_review"
    assert isinstance(report.get("changed_files"), list), "Report must list actual changed files"
    attempt = len(e.get("review_attempts", [])) + 1
    review_id = f"{stage}-review-{attempt}"
    extra = {
        "stage": stage,
        "expected_review_id": review_id,
        "executor_session": e["executor_session"],
        "closed_executor_turn": turn,
        "reviewer_session": e.get("review_session"),
        "expected_actual_review_turn": closed(e["review_session"]) + 1 if e.get("review_session") else None,
        "execution_report": str(rp),
        "execution_report_sha256": sha(rp),
        "stage_gate": e["gate"],
        "case_adoption": ledger.get("case_adoption"),
        "case_adoption_sha256": ledger.get("case_adoption_sha256"),
        "prior_attempts": e.get("review_attempts", []),
        "root_followups": ledger.get("followups", []),
        "technical_pre_review": ledger.get("technical_pre_review") if stage == "U1-00" else None,
        "case_freeze_precheck": ledger.get("case_freeze_precheck") if stage == "U1-00" else None,
        "runtime_design_notes": ledger.get("future_runtime_design_notes", []),
    }
    task = (PACK / "U1_common_review.txt").read_text(encoding="utf-8")
    task += "\n本轮实际绑定（必须依据当前文件核验，不可只信作者总结）：\n"
    task += json.dumps(extra, ensure_ascii=False, indent=2)
    task += (
        "\n必须同时保存本轮独立版本 docs/implementation/reviews/"
        + review_id
        + ".json/.md，并写当前指针 "
        + f"docs/implementation/reviews/{stage}_review.json/.md。"
        "\n不要绑定HANDOFF、U1_checklist、u1_status或其他root动态台账的指纹。"
        "\n凡实际修改的本批源文件都须覆盖当前SHA；包括报告changed_files，不得省略核心模块。"
        "\n审批结束实际回合。控制报告长度，只保留可核证据与真实发现。\n"
        "写JSON/Markdown优先使用文件write工具或小Python脚本，避免PowerShell here-string解析失败；"
        "时间取实测值，完整SHA必须由实际文件计算，不能从前缀补全。\n"
        "JSON尽量控制在8KB、Markdown在1.5KB；原始证据单独保存并引用完整SHA。"
        "同一审查会话已经独立核验且字节未变的证据可按SHA复用，"
        "不要为报告重复完整历史或无理由重跑所有旧检查。审批只针对本阶段门槛，"
        "未来阶段承接项保留其阶段，不虚构提前完成。\n"
    )
    tp = RUNTIME / "u1_requests" / f"{review_id}_task.txt"
    tp.write_text(task, encoding="utf-8")
    request = {
        "name": "dsh_spawn_worker",
        "arguments": {"tier": "flash", "cwd": str(ROOT), "task": ""},
        "task_file": str(tp),
        "timeout_ms": 180000,
        "output_fields": ["id", "sessionId", "tier", "model", "provider", "status", "error"],
        "receipt_file": str(RUNTIME / f"{review_id}_dispatch.json"),
    }
    if e.get("review_session"):
        prior_review_turn = closed(e["review_session"])
        request = {
            "name": "dsh_session_prompt",
            "arguments": {"session": e["review_session"], "task": "", "wait_seconds": 120, "handoff": False},
            "task_file": str(tp),
            "timeout_ms": 150000,
            "output_fields": ["sessionId", "delivered", "done", "waitedSeconds"],
        }
        e["minimum_review_turn"] = prior_review_turn + 1
    req = RUNTIME / "u1_requests" / f"{review_id}_request.json"
    write(req, request)
    e.update(
        executor_turn=turn,
        expected_review_id=review_id,
        execution_report_sha256=sha(rp),
        review_task=name_for(tp),
        status="reviewing",
    )
    ledger["phase"] = "reviewing"
    save(ledger)
    return {"request": str(req), "review_id": review_id, "report_sha256": sha(rp)}


def bind_reviewer(ledger, stage, receipt_name):
    e = ledger["stages"][stage]
    receipt = read(path_for(receipt_name))
    assert receipt["tier"] in ("flash", "pro")
    forbidden_authors = set(ledger.get("author_sessions", []))
    forbidden_authors.update((e["executor_session"], ledger.get("support_session")))
    assert receipt["sessionId"] not in forbidden_authors
    if receipt["tier"] == "pro":
        assert e.get("flash_unavailable_evidence"), "Fallback requires actual flash unavailability"
    e.update(
        review_session=receipt["sessionId"],
        review_origin_receipt=name_for(receipt_name),
        review_tier=receipt["tier"],
        minimum_review_turn=1,
    )
    save(ledger)
    return {"review_session": e["review_session"], "tier": e["review_tier"]}


def finish_review(ledger, stage):
    baseline(ledger)
    e = ledger["stages"][stage]
    assert closed(e["executor_session"]) >= e["executor_turn"]
    reviewer_turn = closed(e["review_session"])
    assert reviewer_turn >= e["minimum_review_turn"]
    qp = ROOT / f"docs/implementation/reviews/{stage}_review.json"
    q = read(qp)
    assert q["review_id"] == e["expected_review_id"]
    assert q["reviewer_session"] == e["review_session"]
    assert q.get("actual_review_turn") == reviewer_turn
    assert q["execution_report_sha256"] == e["execution_report_sha256"]
    rp = ROOT / f"docs/implementation/{stage}/execution_report.json"
    assert sha(rp) == e["execution_report_sha256"], "Execution report changed during review"
    fp = {name_for(name): digest for name, digest in q["fingerprints"].items()}
    assert fp.get(name_for(rp)) == sha(rp), "Review does not bind execution report"
    for name, digest in fp.items():
        assert isinstance(digest, str) and len(digest) == 64
        assert Path(name).name not in {"HANDOFF.md", "U1_checklist.md", "u1_status.json", "U1_planning_artifacts.json"}
        assert sha(path_for(name)) == digest, "Reviewed bytes differ: " + name
    archived = ROOT / f"docs/implementation/reviews/{q['review_id']}.json"
    assert archived.exists() and sha(archived) == sha(qp), "Review attempt not durably archived"
    event = {
        "review_id": q["review_id"],
        "verdict": q["verdict"],
        "reviewer_session": e["review_session"],
        "reviewer_turn": reviewer_turn,
        "review_json_sha256": sha(qp),
        "execution_report_sha256": sha(rp),
    }
    assert not any(x["review_id"] == event["review_id"] for x in e.get("review_attempts", []))
    e.setdefault("review_attempts", []).append(event)
    if q["verdict"] != "pass" or q.get("blocking_findings"):
        e.update(status="repairing", review_verdict=q["verdict"])
        ledger["phase"] = "repairing"
        save(ledger)
        return event
    report = read(rp)
    for row in report["changed_files"]:
        name = row if isinstance(row, str) else row["path"]
        name = name_for(name)
        assert fp.get(name) == sha(path_for(name)), "Changed file lacks review binding: " + name
    assert stage not in ledger["approved_stages"]
    index = list(ledger["stages"]).index(stage)
    assert list(ledger["stages"])[:index] == ledger["approved_stages"]
    for auth in ledger.get("source_evolution_authorizations", []):
        if auth["target_stage"] != stage or auth.get("adopted_in_review"):
            continue
        new_sha = sha(path_for(auth["path"]))
        assert fp.get(auth["path"]) == new_sha, "Source evolution not covered by current review"
        auth.update(new_sha256=new_sha, adopted_in_review=q["review_id"])
    ledger.setdefault("current_source_bindings", {}).update(fp)
    ledger["approved_stages"].append(stage)
    e.update(
        status="pass",
        review_id=q["review_id"],
        review_verdict="pass",
        review_json_sha256=sha(qp),
        review_turn=reviewer_turn,
    )
    ledger["phase"] = "stage_passed"
    if len(ledger["approved_stages"]) == 8:
        ledger.update(phase="U1_complete", U1_complete=True)
    save(ledger)
    return event


def authorize_evolution(ledger, stage, names):
    baseline(ledger)
    protected = {item["path"] for item in read(ROOT / ledger["baseline_manifest"])["files"]}
    for raw in names:
        name = name_for(raw)
        assert name not in protected and not name.startswith("evaluation/unified/cases/")
        assert name in ledger.get("current_source_bindings", {}), "Only approved U1 source needs this release"
        assert not pending_evolution(ledger, name), "Evolution already authorized"
        old = sha(path_for(name))
        assert old == ledger["current_source_bindings"][name]
        dst = RUNTIME / "u1_source_revisions" / stage / name
        assert not dst.exists()
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(path_for(name).read_bytes())
        ledger.setdefault("source_evolution_authorizations", []).append(
            {
                "path": name,
                "old_sha256": old,
                "archive_path": name_for(dst),
                "target_stage": stage,
                "reason": "Approved U1 source evolves within user-authorized stage; current review must cover new bytes",
            }
        )
    save(ledger)
    return {"stage": stage, "authorized_paths": names}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command",
        choices=["baseline", "status", "prepare-review", "bind-reviewer", "finish-review", "authorize-evolution"],
    )
    parser.add_argument("stage", nargs="?")
    parser.add_argument("extra", nargs="*")
    args = parser.parse_args()
    ledger = read(LEDGER)
    if args.command == "baseline":
        baseline(ledger)
        result = {"baseline": "pass", "protected_files": len(read(ROOT / ledger["baseline_manifest"])["files"])}
    elif args.command == "status":
        result = {
            "phase": ledger["phase"],
            "current_stage": ledger["current_stage"],
            "approved": ledger["approved_stages"],
            "stages": {sid: e["status"] for sid, e in ledger["stages"].items()},
        }
    elif args.command == "prepare-review":
        result = prepare_review(ledger, args.stage)
    elif args.command == "bind-reviewer":
        result = bind_reviewer(ledger, args.stage, args.extra[0])
    elif args.command == "finish-review":
        result = finish_review(ledger, args.stage)
    else:
        result = authorize_evolution(ledger, args.stage, args.extra)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
