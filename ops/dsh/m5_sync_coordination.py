"""Refresh mutable root handoff metadata from actual M5 receipts/boundaries."""

from datetime import UTC, datetime

import m5_gate as g


def main():
    ledger = g.read(g.LEDGER)
    stage = ledger["current_stage"]
    entry = ledger["stages"][stage]
    leader_path = g.RUNTIME / "leader_continuation.json"
    leader = g.read(leader_path)
    producer = g.boundary(entry["executor_session"])
    public = leader.setdefault("M5", {})
    public.update(
        ledger="runtime/m5_status.json",
        approved_stages=ledger["approved_stages"],
        current_stage=stage,
        phase=ledger["phase"],
        executor_session=entry["executor_session"],
        executor_origin_receipt=entry["executor_origin_receipt"],
        executor_running_turn=producer["lastTurn"] if producer.get("openTurnStartSeq") is not None else None,
        executor_last_turn=producer["lastTurn"],
        review_session=entry.get("review_session"),
        review_job=entry.get("review_job"),
        review_expected_turn=entry.get("review_expected_turn"),
    )
    aux_session = "session-598c98bb-ded3-4fde-81e2-4d35d616ba7a"
    aux_boundary = g.boundary(aux_session)
    public.update(
        aux_session=aux_session,
        aux_last_turn=aux_boundary["lastTurn"],
        aux_running=aux_boundary.get("openTurnStartSeq") is not None,
    )
    public.pop("aux_expected_turn", None)
    public.pop("delivery", None)
    aux_is_current = entry["executor_session"] == aux_session
    aux_completed = [
        sid for sid in ledger["approved_stages"] if ledger["stages"][sid]["executor_session"] == aux_session
    ]
    aux_scope = (
        f"Current {stage} author, predecessor gated"
        if aux_is_current
        else "Approved author stages="
        + ",".join(aux_completed)
        + "; Temp-only auxiliary work may follow; next production phase06 only after05 pass."
    )
    public["aux_scope"] = aux_scope
    case_receipt = g.RUNTIME / "M5_cases_source_audit_dispatch.json"
    if case_receipt.exists():
        receipt = g.read(case_receipt)
        public["independent_cases"] = dict(ledger.get("independent_cases", {}))
        public["independent_cases"].update(
            session=receipt["sessionId"], job_origin=receipt["id"], boundary=g.boundary(receipt["sessionId"])
        )
    if ledger.get("browser_preflight"):
        public["browser_preflight"] = ledger["browser_preflight"]
    leader.update(
        current_stage=stage,
        phase=ledger["phase"],
        current_authorized_batch="M3-core/M5 eight stages",
        authorized_batch_complete=ledger["M5_complete"],
        full_project_complete=False,
        updated_at=datetime.now(UTC).isoformat(timespec="seconds"),
    )
    leader["next"] = [
        "User authorized all eight stages. Persist M5-00..07; no final at an intermediate milestone.",
        f"Current {stage}: {ledger['phase']}. Inspect actual public turn, current report and independent review before action; never resend on timeout alone.",
        "Native flash failed with actual quota_exhausted receipt; user authorized fresh independent pro fallback. Authors cannot self-approve.",
        "m5_gate.py handles execute/dispatch-review/collect-review/repair/rereview/approve. Snapshot exact public bytes before review or repair using m5_snapshot.py.",
        "Concrete execute/review tasks00..07 are under 技术文档/DSH执行任务/M5/. One production writer; Temp-only source/case work may run independently.",
        "Protected baseline93 exact refs/archives remain immutable. New namespace Commerce app; no MySQL/root fallback, no eval labels as business router. No git commit/push/reset.",
        "Next dependent stage requires actual independent pass and current fingerprints. Freeze raw-source acceptance before formal07; no expected tuning.",
        "Only after all eight stages pass, publish batch handoff/delivery and synchronize original d282 closed18 by native session_prompt; full project remains broader.",
    ]
    g.write(leader_path, leader)
    ledger["auxiliary"] = {
        "session": aux_session,
        "last_turn": aux_boundary["lastTurn"],
        "running": aux_boundary.get("openTurnStartSeq") is not None,
        "task": aux_scope,
    }
    g.save(ledger)
    handoff_path = g.ROOT / "HANDOFF.md"
    if handoff_path.exists():
        lines = handoff_path.read_text(encoding="utf-8-sig").splitlines()
        prefix = "3. 用户已于2026-12-05明确执行["
        phase = {
            "dispatching": "任务派发中",
            "executing": "执行中",
            "repairing": "定点修复中",
            "reviewing": "独立审批中",
            "gate_passed": "独立门禁通过",
            "M5_complete": "本批已完成",
        }.get(ledger["phase"], ledger["phase"])
        progress = (
            f"3. 用户已于2026-12-05明确执行[M3核心知识接入与M5双场景Web MVP八阶段方案](技术文档/CommerceAgent_M3-M5_DSH推进方案_V1.0.md)。"
            f"当前独立通过{len(ledger['approved_stages'])}/8，{stage}{phase}；实际状态与真实job/turn见"
            "[本批清单](docs/implementation/M5_checklist.md)及docs/implementation/runtime/m5_status.json。"
            "任务书/原生DSH请求在技术文档/DSH执行任务/M5/；必须连续推进00..07，不能在中间阶段结束本批。"
            "开发20/验收40输入与独立源期望已冻结采用（runtime/M5_case_adoption.json），API绑定另列、实际成绩以最终07为准。"
            "每阶段pro执行/独立flash审批，flash实际不可用时全新独立pro后备；作者不能自审。"
            "保持93旧基线、原V1、五件已有修改文件及已批阶段/冻结用例指纹；旧D07 NL错误/calls=0与M4非人工金标边界保留。"
            "本批只含核心知识+双场景MVP，人工金标/六库全量/剩余原件指标与全项目完工不自动成立。"
        )
        for i, line in enumerate(lines):
            if line.startswith(prefix):
                lines[i] = progress
                handoff_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                break
    print("Root M5 coordination refreshed from actual public boundaries")


if __name__ == "__main__":
    main()
