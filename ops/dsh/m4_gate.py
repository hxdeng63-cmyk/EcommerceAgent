"""Root coordination for the authorized sequential M4 batch (not approval)."""

import hashlib
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNTIME = ROOT / "docs/implementation/runtime"
PACK = ROOT / "技术文档/DSH执行任务/M4"
CACHE = Path("C:/Users/Administrator/.dsh/storages/session_projcache/sessions")
LEDGER = RUNTIME / "m4_status.json"
FIELDS = ["id", "sessionId", "tier", "model", "provider", "status", "startedAt", "endedAt", "error", "stopReason"]


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def boundary(sid):
    return read(CACHE / (sid + ".json"))["record"]["rows"]["turnBoundary"]["val"]


def closed(sid):
    b = boundary(sid)
    assert b["openTurnStartSeq"] is None, f"{sid} is still running; no concurrent writer/reviewer"
    return b["lastTurn"]


def ready(stage):
    er = read(ROOT / f"docs/implementation/{stage}/execution_report.json")
    assert er.get("ready_for_review") is True or er.get("status") == "ready_for_review"
    return er


def review(stage):
    return read(ROOT / f"docs/implementation/reviews/{stage}_review.json")


def assert_security_released(ledger):
    hold = RUNTIME / "M4_security_hold.json"
    if not hold.exists():
        return
    # The review binds the historical hold bytes. Preserve them and use a
    # separate release attestation rather than invalidating that fingerprint.
    release = read(RUNTIME / "M4_security_release.json")
    current = ROOT / "docs/implementation/reviews/M4-01_review.json"
    q = read(current)
    assert release["hold_sha256"] == sha(hold)
    assert release["independent_review_json_sha256"] == sha(current)
    assert release["independent_review_id"] == q["review_id"]
    assert q["verdict"] == "pass" and not q.get("blocking_findings")
    assert not ledger["stages"]["M4-01"].get("security_hold")


def assert_upstream_baseline():
    baseline = read(RUNTIME / "M4_pre_dispatch_protected_hashes.json")
    for section in ("files", "D06_fingerprints", "D07_fingerprints"):
        for name, expected in baseline[section].items():
            path = Path(name)
            path = path if path.is_absolute() else ROOT / path
            assert sha(path) == expected, "Protected D01-D07 baseline drift: " + name


def assert_inner_report_bindings(stage, entry):
    if not entry.get("root_inner_binding_check_required"):
        return
    path = ROOT / f"docs/implementation/{stage}/m4_05_analysis_report.json"
    fp = read(path)["artifact_index"]
    assert "scripts/smoke/logistics_review_query.py" in fp, "Missing current CLI source binding"
    for name, binding in fp.items():
        if "sha256" not in binding:
            continue
        source = Path(name)
        source = source if source.is_absolute() else ROOT / source
        assert sha(source) == binding["sha256"], "Inner business-report binding drift: " + name


def save(ledger):
    ledger["updated_at"] = datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")
    write(LEDGER, ledger)
    labels = {
        "pending": "待执行",
        "executing": "执行中",
        "dispatching": "派发中",
        "reviewing": "独立审批中",
        "repairing": "定点修复中",
        "pass": "通过",
    }
    lines = [
        "# M4 评论检索与物流差评实施清单",
        "",
        "用户已授权六步计划。原生pro执行、不同会话flash审批；flash不可用时由不同pro替补。逐步独立pass后root放行，不以执行自检代替审批。",
        "",
        "|阶段|任务|状态|独立审批|",
        "|---|---|---|---|",
    ]
    for sid, entry in ledger["stages"].items():
        rid = entry.get("review_id")
        link = f"[{rid} {entry.get('review_verdict', '')}](reviews/{sid}_review.md)" if rid else "—"
        lines.append(f"|{sid}|{entry['title']}|{labels.get(entry['status'], entry['status'])}|{link}|")
    lines += [
        "",
        f"当前独立通过{len(ledger['approved_stages'])}/6；当前阶段{ledger['current_stage']}。",
        "",
        "G4硬过滤/ID映射/版本校验通过后才能输出已核验评论综合结论。500—1000条索引小样与全量统计分列；Recall@5设计目标不是实测成绩；人工与代理辅助标注分列。",
    ]
    (ROOT / "docs/implementation/M4_checklist.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def call(request, name):
    req = RUNTIME / "m4_requests" / (name + ".json")
    write(req, request)
    result = subprocess.run(
        ["node", str(ROOT / "ops/dsh/call.mjs"), str(req)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=195,
    )
    if result.returncode:
        raise RuntimeError(
            "Transport failed; may already be delivered. Inspect receipt/public session before resending: "
            + result.stdout[-900:]
            + result.stderr[-300:]
        )
    return json.loads(result.stdout)


def submit(ledger, stage, entry, request, phase):
    ledger.update(current_stage=stage, phase=phase)
    entry["status"] = phase
    save(ledger)
    q = call(request, stage + "_" + phase + "_request")
    return q


def main():
    command, stage = sys.argv[1:3]
    ledger = read(LEDGER)
    entry = ledger["stages"][stage]
    producer = entry.get("executor_session") or ledger["executor_session"]
    report_path = ROOT / f"docs/implementation/{stage}/execution_report.json"
    if command == "show":
        qpath = ROOT / f"docs/implementation/reviews/{stage}_review.json"
        q = read(qpath) if qpath.exists() else {}
        print(
            json.dumps(
                {
                    "stage": stage,
                    "status": entry["status"],
                    "producer": boundary(producer),
                    "reviewer": boundary(entry["review_session"]) if entry.get("review_session") else None,
                    "report_present": report_path.exists(),
                    "review_id": q.get("review_id"),
                    "verdict": q.get("verdict"),
                    "blocking": q.get("blocking_findings", []),
                },
                ensure_ascii=False,
            )
        )
    elif command in ("collect-executor", "collect-review"):
        is_exec = command == "collect-executor"
        key = "executor_job" if is_exec else "review_job"
        assert entry.get(key), "Resumed turns have no new job; use public current closed turn, not an old spawn result"
        kind = "pro_completion" if is_exec else "review_completion"
        q = call(
            {
                "name": "dsh_worker_result",
                "arguments": {"job_id": entry[key], "wait_seconds": 0},
                "timeout_ms": 15000,
                "output_fields": FIELDS,
                "receipt_file": str(RUNTIME / f"{stage}_{kind}.json"),
            },
            stage + "_" + kind,
        )
        print(json.dumps(q, ensure_ascii=False))
    elif command == "execute":
        assert_security_released(ledger)
        assert_upstream_baseline()
        ids = list(ledger["stages"])
        index = ids.index(stage)
        assert index > 0 and ids[index - 1] in ledger["approved_stages"]
        prev = ids[index - 1]
        assert review(prev)["verdict"] == "pass"
        assert (
            sha(ROOT / f"docs/implementation/reviews/{prev}_review.json")
            == ledger["stages"][prev]["review_json_sha256"]
        )
        assert entry["status"] == "pending"
        prior = closed(producer)
        task_file = PACK / (stage + "_execute.txt")
        assert "现在不要执行" not in task_file.read_text(encoding="utf-8"), (
            "Complete concrete stage task before dispatch"
        )
        entry.update(executor_session=producer, executor_prior_turn=prior, minimum_executor_turn=prior + 1)
        q = submit(
            ledger,
            stage,
            entry,
            {
                "name": "dsh_session_prompt",
                "arguments": {"session": producer, "task": "", "wait_seconds": 120, "handoff": False},
                "task_file": str(task_file),
                "timeout_ms": 150000,
                "output_fields": ["sessionId", "delivered", "done", "waitedSeconds"],
            },
            "dispatching",
        )
        assert q.get("delivered") is True
        entry["status"] = "executing"
        ledger["phase"] = "executing"
        save(ledger)
        print(json.dumps(q))
    elif command == "dispatch-review":
        tier = sys.argv[3]
        assert tier in ("flash", "pro")
        ready(stage)
        assert_upstream_baseline()
        turn = closed(producer)
        assert turn >= entry.get("minimum_executor_turn", 1)
        assert stage not in ledger["approved_stages"] and not entry.get("review_job")
        if entry.get("executor_job"):
            ec = read(RUNTIME / f"{stage}_pro_completion.json")
            assert ec.get("status") == "done" and not ec.get("error")
        task = (PACK / f"{stage}_review.txt").read_text(encoding="utf-8")
        origin = ledger.get("executor_origin_receipt", "docs/implementation/runtime/M4-01_pro_dispatch.json")
        task += (
            "\n你的真实身份收据为docs/implementation/runtime/"
            + stage
            + "_"
            + tier
            + "_review_dispatch.json；若工具尚未写完稍后读取，不猜身份。当前执行者起源收据="
            + origin
            + "；准确绑定当前执行会话/回合，不能误用已停旧writer身份，不冒称每个续办回合都是新spawn。"
        )
        task += "\n指纹不要绑定会在root放行和后续派发时必然变化的m4_status.json/leader_continuation.json/HANDOFF等协调台账；仅当上下文读取，审批应绑定不可变执行/来源/验证工件。M4-02_review误绑定台账的后续合法变更有独立root annotation，非执行物漂移。"
        task += (
            "\n当前执行报告SHA256="
            + sha(report_path)
            + "；必须绑定此当前版本。source审计/上游保护见runtime/M4_pre_dispatch_protected_hashes.json；首阶段LLM计数/传输差异线索见runtime/M4-01_llm_readonly_audit.json。只查公开证据，不读取任何agent私有analysis。"
        )
        q = submit(
            ledger,
            stage,
            entry,
            {
                "name": "dsh_spawn_worker",
                "arguments": {"tier": tier, "cwd": str(ROOT), "task": task},
                "timeout_ms": 180000,
                "output_fields": FIELDS,
                "receipt_file": str(RUNTIME / f"{stage}_{tier}_review_dispatch.json"),
            },
            "reviewing",
        )
        assert q.get("sessionId") and q["sessionId"] != producer
        entry.update(executor_turn=turn, review_job=q["id"], review_session=q["sessionId"], review_tier=tier)
        save(ledger)
        print(json.dumps(q, ensure_ascii=False))
    elif command == "approve":
        assert not entry.get("root_gate_hold"), (
            "Root-scoped finding remains open; fix and obtain independent closure before approval"
        )
        q = review(stage)
        assert not entry.get("security_hold"), (
            "Root must verify independent security closure and release the hold first"
        )
        assert_security_released(ledger)
        assert_upstream_baseline()
        assert_inner_report_bindings(stage, entry)
        assert q["verdict"] == "pass" and not q.get("blocking_findings")
        closed(producer)
        closed(entry["review_session"])
        assert producer != entry["review_session"]
        fp = q["fingerprints"]
        assert fp.get(f"docs/implementation/{stage}/execution_report.json") == sha(report_path)
        for name, expected in fp.items():
            path = Path(name)
            path = path if path.is_absolute() else ROOT / path
            assert isinstance(expected, str) and sha(path) == expected, "Reviewed artifact drift: " + name
        identity = q.get("reviewer", {})
        assert identity.get("session_id", identity.get("sessionId", entry["review_session"])) == entry["review_session"]
        rc = read(RUNTIME / f"{stage}_review_completion.json")
        assert rc["status"] == "done" and not rc.get("error")
        entry.update(
            status="pass",
            review_id=q["review_id"],
            review_verdict="pass",
            blocking_ids=[],
            execution_report_sha256=sha(report_path),
            review_json_sha256=sha(ROOT / f"docs/implementation/reviews/{stage}_review.json"),
            executor_turn=closed(producer),
            review_turn=closed(entry["review_session"]),
        )
        if stage not in ledger["approved_stages"]:
            ledger["approved_stages"].append(stage)
        ledger.update(
            current_stage=stage,
            phase="gate_passed" if len(ledger["approved_stages"]) < 6 else "M4_complete",
            M4_complete=len(ledger["approved_stages"]) == 6,
        )
        save(ledger)
        print("Independent gate recorded", q["review_id"])
    elif command == "repair":
        q = review(stage)
        assert q["verdict"] in ("fail", "blocked", "changes_requested"), (
            "For a pass finding use an explicit root-scoped followup, not an invented failure"
        )
        assert entry.get("repair_for_review_id") != q["review_id"], (
            "Already dispatched; inspect public turn before resending"
        )
        prior = closed(producer)
        closed(entry["review_session"])
        focus = PACK / (stage + "_repair_focus.txt")
        task = (
            "你仍为原执行者，不是审批者。只修当前独立审批阻断，不写reviews/global，不开始下一阶段，保留原任务所有安全/所有权约束。当前review_id="
            + q["review_id"]
        )
        task += "\n" + (
            focus.read_text(encoding="utf-8")
            if focus.exists()
            else json.dumps(q.get("blocking_findings", []), ensure_ascii=False)
        )
        task += "\n只重跑受影响必要验证；JSON/MD/当前结果/命令与hash统一生成，旧版superseded。ready后结束，root交原独立审查者复审。"
        entry.update(executor_prior_turn=prior, minimum_executor_turn=prior + 1, repair_for_review_id=q["review_id"])
        result = submit(
            ledger,
            stage,
            entry,
            {
                "name": "dsh_session_prompt",
                "arguments": {"session": producer, "task": task, "wait_seconds": 120, "handoff": False},
                "timeout_ms": 150000,
                "output_fields": ["sessionId", "delivered", "done", "waitedSeconds"],
            },
            "repairing",
        )
        print(json.dumps(result, ensure_ascii=False))
    elif command == "rereview":
        q = review(stage)
        assert stage not in ledger["approved_stages"]
        assert q["verdict"] != "pass" or entry.get("security_hold") or entry.get("root_gate_hold"), (
            "A current pass needs an explicit root revision reason"
        )
        assert entry.get("last_rereview_for") != q["review_id"], (
            "Already dispatched; inspect actual reviewer turn before any resend"
        )
        ready(stage)
        turn = closed(producer)
        assert turn >= entry.get("minimum_executor_turn", 1)
        prior = closed(entry["review_session"])
        next_id = q["review_id"].rsplit("-", 1)[0] + "-" + str(int(q["review_id"].rsplit("-", 1)[1]) + 1)
        focus = PACK / (stage + "_rereview_focus.txt")
        task = "你继续原独立审批身份。原spawn job已完成，本次同会话续审，不虚构新job。执行者当前closed turn" + str(turn)
        task += "；请审当前版本并发布" + next_id + "，当前execution_report.json SHA256=" + sha(report_path)
        task += "\n先保留前轮JSON/MD不可变历史。只审变化和必要回归，未变证据核SHA后复用；不覆写执行物或当前结果，输出用隔离Temp。仅写reviews，顶层绑定当前报告hash和实际source/evidence。"
        task += "\n" + (
            focus.read_text(encoding="utf-8")
            if focus.exists()
            else json.dumps(q.get("blocking_findings", []), ensure_ascii=False)
        )
        task += "\n真实无阻断则pass，否则准确fail；不能把前轮pass自动用于变更源码。JSON/MD同源、当前唯一权威。完成即结束，root放行后下一步。"
        entry.update(
            executor_turn=turn,
            review_prior_turn=prior,
            review_expected_turn=prior + 1,
            expected_review_id=next_id,
            last_rereview_for=q["review_id"],
        )
        result = submit(
            ledger,
            stage,
            entry,
            {
                "name": "dsh_session_prompt",
                "arguments": {"session": entry["review_session"], "task": task, "wait_seconds": 120, "handoff": False},
                "timeout_ms": 150000,
                "output_fields": ["sessionId", "delivered", "done", "waitedSeconds"],
            },
            "reviewing",
        )
        print(json.dumps(result, ensure_ascii=False))
    elif command == "refresh":
        save(ledger)
        print("M4 checklist refreshed")
    else:
        raise ValueError(command)


if __name__ == "__main__":
    main()
