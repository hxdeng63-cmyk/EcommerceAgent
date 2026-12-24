"""Root coordination for the authorized eight-stage M3-core/M5 batch."""

import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import m4_gate as previous

ROOT = previous.ROOT
RUNTIME = ROOT / "docs/implementation/runtime"
LEDGER = RUNTIME / "m5_status.json"
PACK = ROOT / "技术文档/DSH执行任务/M5"
FIELDS = previous.FIELDS
read, write, sha = previous.read, previous.write, previous.sha
boundary, closed = previous.boundary, previous.closed


def baseline(ledger):
    manifest_path = ROOT / ledger["baseline_manifest"]
    assert sha(manifest_path) == ledger["baseline_manifest_sha256"]
    manifest = read(manifest_path)
    for item in manifest["files"]:
        assert sha(Path(item["path"])) == item["sha256"], "Protected M4/upstream drift: " + item["path"]
        assert sha(ROOT / item["archive_path"]) == item["sha256"], "Baseline archive drift"
    previous.assert_security_released(read(previous.LEDGER))
    # A later stage must not silently invalidate an earlier M5 approval.
    # Legitimate source upgrades need a separate explicit root release record
    # and renewed review, rather than weakening the predecessor gate here.
    for stage in ledger["approved_stages"]:
        entry = ledger["stages"][stage]
        qp = ROOT / f"docs/implementation/reviews/{stage}_review.json"
        assert sha(qp) == entry["review_json_sha256"], "Approved review drift: " + stage
        q = read(qp)
        assert q["verdict"] == "pass" and not q.get("blocking_findings")
        for name, digest in q["fingerprints"].items():
            path = Path(name)
            path = path if path.is_absolute() else ROOT / path
            assert sha(path) == digest, "Previously approved M5 artifact drift: " + name
    if ledger.get("case_adoption"):
        adoption_path = ROOT / ledger["case_adoption"]
        assert sha(adoption_path) == ledger["case_adoption_sha256"]
        adoption = read(adoption_path)
        for item in adoption["files"]:
            assert sha(ROOT / item["path"]) == item["sha256"], "Frozen case input drift: " + item["path"]

        def verify_case_refs(value):
            if isinstance(value, dict):
                if isinstance(value.get("path"), str) and isinstance(value.get("sha256"), str):
                    ref = Path(value["path"])
                    ref = ref if ref.is_absolute() else ROOT / ref
                    assert sha(ref) == value["sha256"], "Frozen case source reference drift: " + value["path"]
                for child in value.values():
                    verify_case_refs(child)
            elif isinstance(value, list):
                for child in value:
                    verify_case_refs(child)

        verify_case_refs(read(ROOT / adoption["manifest"]))
    if ledger.get("api_binding_adoption"):
        ap = ROOT / ledger["api_binding_adoption"]
        assert sha(ap) == ledger["api_binding_adoption_sha256"], "API binding adoption drift"
        adopted = read(ap)
        for item in adopted["files"]:
            assert sha(ROOT / item["path"]) == item["sha256"], "Frozen API transport binding drift: " + item["path"]
        assert sha(ROOT / adopted["validation"]) == adopted["validation_sha256"], (
            "API binding adoption validation drift"
        )


def save(ledger):
    ledger["updated_at"] = datetime.now(UTC).isoformat(timespec="seconds")
    write(LEDGER, ledger)
    labels = {
        "pending": "待执行",
        "dispatching": "派发中",
        "executing": "执行中",
        "reviewing": "独立审批中",
        "repairing": "定点修复中",
        "pass": "通过",
    }
    lines = [
        "# M3核心知识接入 / M5 双场景 Web MVP",
        "",
        "用户已授权八阶段方案；pro执行、不同会话flash独立审批，flash不可用时另派独立pro。",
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
        f"当前独立通过 {len(ledger['approved_stages'])}/8；当前阶段 {ledger['current_stage']}。",
        "",
        "本批范围是核心知识+双场景Web MVP；不自动表示六库全量、剩余指标或人工金标已完成。",
    ]
    (ROOT / "docs/implementation/M5_checklist.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def report(stage):
    return read(ROOT / f"docs/implementation/{stage}/execution_report.json")


def ready(stage):
    r = report(stage)
    assert r.get("ready_for_review") is True or r.get("status") == "ready_for_review"
    return r


def review(stage):
    return read(ROOT / f"docs/implementation/reviews/{stage}_review.json")


def verify_review_fingerprints(stage, q):
    rp = ROOT / f"docs/implementation/{stage}/execution_report.json"
    fp = q["fingerprints"]
    assert fp.get(f"docs/implementation/{stage}/execution_report.json") == sha(rp)
    forbidden = ["HANDOFF.md", "M5_checklist.md", "m5_status.json", "leader_continuation.json", "技术方案同步记录.md"]
    for name, digest in fp.items():
        assert isinstance(digest, str) and len(digest) == 64, "Exact SHA-256 required: " + name
        assert not any(Path(name).name == f for f in forbidden), "Mutable coordination artifact bound"
        p = Path(name)
        p = p if p.is_absolute() else ROOT / p
        assert sha(p) == digest, "Reviewed artifact drift: " + name
    return len(fp)


def call(request, label):
    req = RUNTIME / "m5_requests" / (label + ".json")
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
            "May already be delivered; inspect receipt/public turn before resending: "
            + result.stdout[-900:]
            + result.stderr[-250:]
        )
    value = json.loads(result.stdout)
    assert value.get("ok", True) is not False, "DSH rejected request"
    # A failed worker result is an authentic lifecycle result, not a rejected
    # transport request. Keep it available for explicit fallback coordination.
    if request["name"] != "dsh_worker_result":
        assert not value.get("error"), "DSH rejected request"
    return value


def submit(ledger, stage, request, phase):
    ledger.update(current_stage=stage, phase=phase)
    ledger["stages"][stage]["status"] = phase
    save(ledger)
    return call(request, stage + "_" + phase)


def main():
    cmd, stage = sys.argv[1:3]
    ledger = read(LEDGER)
    entry = ledger["stages"][stage]
    producer = entry["executor_session"]
    rp = ROOT / f"docs/implementation/{stage}/execution_report.json"
    qp = ROOT / f"docs/implementation/reviews/{stage}_review.json"
    if cmd == "show":
        q = read(qp) if qp.exists() else {}
        print(
            json.dumps(
                {
                    "stage": stage,
                    "status": entry["status"],
                    "producer": boundary(producer),
                    "reviewer": boundary(entry["review_session"]) if entry.get("review_session") else None,
                    "report_present": rp.exists(),
                    "review_id": q.get("review_id"),
                    "verdict": q.get("verdict"),
                    "blocking": q.get("blocking_findings", []),
                },
                ensure_ascii=False,
            )
        )
    elif cmd in ("execute", "execute-fresh"):
        baseline(ledger)
        assert entry["status"] == "pending"
        ids = list(ledger["stages"])
        i = ids.index(stage)
        assert i > 0 and ids[i - 1] in ledger["approved_stages"]
        prev = ids[i - 1]
        assert review(prev)["verdict"] == "pass"
        assert (
            sha(ROOT / f"docs/implementation/reviews/{prev}_review.json")
            == ledger["stages"][prev]["review_json_sha256"]
        )
        # No active production writer may overlap, including a different session.
        for item in ledger["stages"].values():
            if item.get("status") in ("dispatching", "executing", "repairing"):
                closed(item["executor_session"])
        prior = closed(producer)
        task_file = PACK / f"{stage}_execute.txt"
        assert task_file.exists(), "Concrete stage task required before dispatch"
        execution_task = (PACK / "M5_common_execute.txt").read_text(encoding="utf-8")
        addendum = PACK / "M5_execution_addendum.txt"
        if addendum.exists():
            execution_task += "\n" + addendum.read_text(encoding="utf-8")
        execution_task += "\n" + task_file.read_text(encoding="utf-8")
        if cmd == "execute-fresh":
            origin = RUNTIME / f"{stage}_fresh_pro_dispatch.json"
            assert not origin.exists(), "Inspect existing actual receipt; never duplicate a spawn"
            task = execution_task
            task += "\n你是本阶段新原生pro会话，真实身份从" + origin.relative_to(ROOT).as_posix() + "读取。"
            task += "\n前阶段" + prev + "已独立通过，review=" + ledger["stages"][prev]["review_id"]
            task += "，report SHA=" + ledger["stages"][prev]["execution_report_sha256"]
            task += "；保护基线=" + ledger["baseline_manifest"] + "；只据当前已批产物承接，不沿用旧作者回合编号。"
            value = submit(
                ledger,
                stage,
                {
                    "name": "dsh_spawn_worker",
                    "arguments": {"tier": "pro", "cwd": str(ROOT), "task": task},
                    "timeout_ms": 180000,
                    "output_fields": FIELDS,
                    "receipt_file": str(origin),
                },
                "dispatching",
            )
            assert value.get("sessionId") and value["sessionId"] != producer
            entry.update(
                executor_prior_turn=0,
                minimum_executor_turn=1,
                previous_planned_executor=producer,
                executor_session=value["sessionId"],
                executor_origin_receipt=origin.relative_to(ROOT).as_posix(),
                executor_job=value["id"],
                fresh_context=True,
            )
            # Pending stages sharing the former main writer follow this actual new owner.
            for future in ledger["stages"].values():
                if future["status"] == "pending" and future["executor_session"] == producer:
                    future.update(
                        executor_session=value["sessionId"], executor_origin_receipt=origin.relative_to(ROOT).as_posix()
                    )
            assert value.get("status") in ("running", "done"), "Actual worker unavailable; inspect receipt"
        else:
            entry.update(executor_prior_turn=prior, minimum_executor_turn=prior + 1)
            value = submit(
                ledger,
                stage,
                {
                    "name": "dsh_session_prompt",
                    "arguments": {"session": producer, "task": execution_task, "wait_seconds": 120, "handoff": False},
                    "timeout_ms": 150000,
                    "output_fields": ["sessionId", "delivered", "done", "waitedSeconds"],
                },
                "dispatching",
            )
            assert value.get("delivered") is True
        entry["status"] = ledger["phase"] = "executing"
        save(ledger)
        print(json.dumps(value, ensure_ascii=False))
    elif cmd == "dispatch-review":
        tier = sys.argv[3]
        assert tier in ("flash", "pro")
        baseline(ledger)
        ready(stage)
        turn = closed(producer)
        assert turn >= entry["minimum_executor_turn"]
        assert not entry.get("review_job") and stage not in ledger["approved_stages"]
        specific = PACK / f"{stage}_review.txt"
        assert specific.exists()
        task = (PACK / "M5_review_template.txt").read_text(encoding="utf-8")
        task += "\n" + specific.read_text(encoding="utf-8")
        task += "\n真实身份以runtime/" + stage + "_" + tier + "_review_dispatch.json回执为准；不是作者。"
        task += "\n执行者session=" + producer + "，当前closed turn=" + str(turn)
        origin = entry.get("executor_origin_receipt")
        assert origin and (ROOT / origin).exists(), "Actual executor origin receipt required"
        task += "；这是已有附着session续办，不虚构新spawn job；原身份收据=" + origin
        task += "\n当前执行报告SHA256=" + sha(rp) + "；必须绑定本轮当前版本。"
        task += "\n预期review_id=" + stage + "-review-1；禁止绑定M5_checklist/HANDOFF/leader/m5_status等动态协调文件。"
        if tier == "pro" and entry.get("fallback_reason"):
            task += "\n独立pro后备真实原因：" + entry["fallback_reason"]
        value = submit(
            ledger,
            stage,
            {
                "name": "dsh_spawn_worker",
                "arguments": {"tier": tier, "cwd": str(ROOT), "task": task},
                "timeout_ms": 180000,
                "output_fields": FIELDS,
                "receipt_file": str(RUNTIME / f"{stage}_{tier}_review_dispatch.json"),
            },
            "reviewing",
        )
        assert value.get("sessionId") and value["sessionId"] != producer
        entry.update(
            executor_turn=turn,
            review_job=value["id"],
            review_session=value["sessionId"],
            review_tier=tier,
            expected_review_id=stage + "-review-1",
            review_expected_turn=1,
        )
        save(ledger)
        print(json.dumps(value, ensure_ascii=False))
    elif cmd == "fallback-review":
        baseline(ledger)
        assert stage not in ledger["approved_stages"]
        assert entry.get("review_tier") == "flash"
        assert not qp.exists(), "A written review requires normal repair, not a replacement approver"
        failed_turn = closed(entry["review_session"])
        completion_path = RUNTIME / f"{stage}_review_completion.json"
        completion = read(completion_path)
        assert completion["id"] == entry["review_job"]
        assert completion["status"] == "failed", "Only an actually failed unavailable worker may fall back"
        archive = RUNTIME / f"{stage}_flash_review_failed_completion.json"
        data = completion_path.read_bytes()
        if archive.exists():
            assert archive.read_bytes() == data
        else:
            archive.write_bytes(data)
        reason = (
            "quota_exhausted"
            if "quota_exhausted" in str(completion.get("error", "")).lower()
            else "flash_worker_failed_without_review"
        )
        attempt = {
            "job": entry["review_job"],
            "session": entry["review_session"],
            "tier": "flash",
            "status": "failed",
            "closed_turn": failed_turn,
            "reason_code": reason,
            "failed_completion": archive.relative_to(ROOT).as_posix(),
            "actual_review_written": False,
        }
        attempts = entry.setdefault("review_attempts", [])
        assert not any(item["job"] == attempt["job"] for item in attempts)
        attempts.append(attempt)
        entry["fallback_reason"] = (
            "用户已授权flash不可用转全新独立pro；本阶段flash真实失败且未写审批；"
            + reason
            + "；精确回执="
            + attempt["failed_completion"]
        )
        for key in ("review_job", "review_session", "review_tier", "expected_review_id", "review_expected_turn"):
            entry.pop(key, None)
        save(ledger)
        dispatched = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), "dispatch-review", stage, "pro"], cwd=ROOT
        )
        assert dispatched.returncode == 0, "Inspect dispatch/public receipt before any retry"
    elif cmd == "collect-review":
        assert entry.get("review_job")
        value = call(
            {
                "name": "dsh_worker_result",
                "arguments": {"job_id": entry["review_job"], "wait_seconds": 0},
                "timeout_ms": 15000,
                "output_fields": FIELDS,
                "receipt_file": str(RUNTIME / f"{stage}_review_completion.json"),
            },
            stage + "_review_completion",
        )
        print(json.dumps(value, ensure_ascii=False))
    elif cmd == "repair":
        q = review(stage)
        assert q["verdict"] in ("changes_requested", "fail", "blocked")
        assert entry.get("repair_for_review_id") != q["review_id"]
        prior = closed(producer)
        closed(entry["review_session"])
        number = q["review_id"].rsplit("-", 1)[1]
        focus = PACK / f"{stage}_repair_focus_{number}.txt"
        if not focus.exists():
            focus = PACK / f"{stage}_repair_focus.txt"
        assert focus.exists()
        task = "你继续原执行者身份，不是审批者；只修真实阻断，保留原任务所有权和安全约束；不写reviews/global，不开始下一阶段。\n"
        task += focus.read_text(encoding="utf-8")
        task += "\n旧报告/源码/结果先保留精确原字节再修改；必要验证与当前SHA/JSON/MD统一，ready后结束回合由root复审。"
        entry.update(executor_prior_turn=prior, minimum_executor_turn=prior + 1, repair_for_review_id=q["review_id"])
        value = submit(
            ledger,
            stage,
            {
                "name": "dsh_session_prompt",
                "arguments": {"session": producer, "task": task, "wait_seconds": 120, "handoff": False},
                "timeout_ms": 150000,
                "output_fields": ["sessionId", "delivered", "done", "waitedSeconds"],
            },
            "repairing",
        )
        print(json.dumps(value, ensure_ascii=False))
    elif cmd == "rereview":
        q = review(stage)
        assert stage not in ledger["approved_stages"]
        assert q["verdict"] != "pass" or entry.get("root_gate_hold")
        assert entry.get("last_rereview_for") != q["review_id"]
        baseline(ledger)
        ready(stage)
        turn = closed(producer)
        assert turn >= entry["minimum_executor_turn"]
        prior = closed(entry["review_session"])
        number = q["review_id"].rsplit("-", 1)[1]
        focus = PACK / f"{stage}_rereview_focus_{number}.txt"
        if not focus.exists():
            focus = PACK / f"{stage}_rereview_focus.txt"
        assert focus.exists()
        rid = q["review_id"].rsplit("-", 1)[0] + "-" + str(int(q["review_id"].rsplit("-", 1)[1]) + 1)
        task = (
            "继续原独立审批身份；原spawn job已完成，本轮同会话续审不虚构新job。保留前轮JSON/MD原字节历史。当前producer closed"
            + str(turn)
            + "，审查新报告SHA="
            + sha(rp)
            + "，发布"
            + rid
            + "。\n"
        )
        task += focus.read_text(encoding="utf-8")
        task += "\n只审实际变化和必要回归，未变证据核SHA后复用；独立Temp，不覆写执行物；fingerprints平铺实际path→SHA，JSON/MD同源，完成结束。"
        entry.update(
            executor_turn=turn,
            review_prior_turn=prior,
            review_expected_turn=prior + 1,
            expected_review_id=rid,
            last_rereview_for=q["review_id"],
        )
        value = submit(
            ledger,
            stage,
            {
                "name": "dsh_session_prompt",
                "arguments": {"session": entry["review_session"], "task": task, "wait_seconds": 120, "handoff": False},
                "timeout_ms": 150000,
                "output_fields": ["sessionId", "delivered", "done", "waitedSeconds"],
            },
            "reviewing",
        )
        print(json.dumps(value, ensure_ascii=False))
    elif cmd == "release-root-hold":
        baseline(ledger)
        assert entry.get("root_gate_hold") is True
        assert entry.get("root_gate_finding") == "ROOT-M5-01-FP64", "Only this recorded mechanical hold is handled"
        hold_path = ROOT / entry["root_gate_hold_path"]
        assert sha(hold_path) == entry["root_gate_hold_sha256"]
        hold = read(hold_path)
        q = review(stage)
        assert q["verdict"] == "pass" and not q.get("blocking_findings")
        assert q["review_id"] == entry["expected_review_id"] and q["review_id"] != hold["review_id"]
        assert sha(rp) == hold["execution_report_sha256"], "Mechanical correction must not change the execution source"
        assert closed(producer) >= entry["minimum_executor_turn"]
        assert closed(entry["review_session"]) >= entry["review_expected_turn"]
        completion = read(RUNTIME / f"{stage}_review_completion.json")
        assert completion["id"] == entry["review_job"] and completion["sessionId"] == entry["review_session"]
        assert completion["status"] == "done" and not completion.get("error")
        count = verify_review_fingerprints(stage, q)
        release_path = RUNTIME / f"{stage}_root_gate_release.json"
        assert not release_path.exists()
        write(
            release_path,
            {
                "record_type": "root mechanical release after corrected independent review; not author approval",
                "finding_id": entry["root_gate_finding"],
                "hold": entry["root_gate_hold_path"],
                "hold_sha256": entry["root_gate_hold_sha256"],
                "corrected_review_id": q["review_id"],
                "corrected_review_sha256": sha(qp),
                "execution_report_sha256": sha(rp),
                "fingerprints_verified": count,
                "released_at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
            },
        )
        entry.update(
            root_gate_hold=False,
            root_gate_release=release_path.relative_to(ROOT).as_posix(),
            root_gate_release_sha256=sha(release_path),
        )
        save(ledger)
        print("Root mechanical hold released after", count, "exact current fingerprints")
    elif cmd == "approve":
        baseline(ledger)
        assert not entry.get("root_gate_hold")
        q = review(stage)
        assert q["verdict"] == "pass" and not q.get("blocking_findings")
        assert q["review_id"] == entry["expected_review_id"]
        assert closed(producer) >= entry["minimum_executor_turn"]
        review_turn = closed(entry["review_session"])
        assert review_turn >= entry["review_expected_turn"]
        assert producer != entry["review_session"]
        completion = read(RUNTIME / f"{stage}_review_completion.json")
        assert completion["id"] == entry["review_job"] and completion["sessionId"] == entry["review_session"]
        assert completion["status"] == "done" and not completion.get("error")
        verify_review_fingerprints(stage, q)
        entry.update(
            status="pass",
            review_id=q["review_id"],
            review_verdict="pass",
            blocking_ids=[],
            execution_report_sha256=sha(rp),
            review_json_sha256=sha(qp),
            executor_turn=closed(producer),
            review_turn=review_turn,
        )
        if stage not in ledger["approved_stages"]:
            ledger["approved_stages"].append(stage)
        complete = len(ledger["approved_stages"]) == 8
        ledger.update(current_stage=stage, phase="M5_complete" if complete else "gate_passed", M5_complete=complete)
        save(ledger)
        print("Independent gate recorded", q["review_id"])
    elif cmd == "refresh":
        save(ledger)
        print("M5 checklist refreshed")
    else:
        raise ValueError(cmd)


if __name__ == "__main__":
    main()
