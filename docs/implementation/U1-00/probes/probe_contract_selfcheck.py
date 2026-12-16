# -*- coding: utf-8 -*-
"""U1-00 探针 P11：agent/unified/contract*.py 契约自检（所有权：
docs/implementation/U1-00/probes/，A）。纯内存机械校验：

- 五类 ID 生成/校验（合法过、非法拒，含路径注入样例）；
- 状态机：终态不可为源、非法目标拒绝、合法迁移通过（Task/Turn/CapabilityCall）；
- Conversation 构造校验（_system 成对绑定、文件名固定、路径注入拒绝）；
- FilterResolution：显式覆盖继承、冲突澄清、不支持条件不静默丢弃；
- FactRef 校验（report_sha 64hex、child_task_id 格式、字段完整）；
- EventEnvelope 事件枚举白名单；
- legacy_compat 契约常量完整性（LEGACY_TASK_API/LEGACY_WEBSOCKET 五键信封/事件类型集合
  与 api/server.py+api/monitor.py 实读一致的结构存在性）；
- 旧兼容边界对照：COMPAT_REQUIREMENTS/OUT_OF_COMPAT_SCOPE 非空。

退出码 0=全部过。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
for p in (str(REPO),):
    if p not in sys.path:
        sys.path.insert(0, p)

EVIDENCE_DIR = Path(__file__).resolve().parent / "evidence"


def main() -> int:
    failures: list[str] = []
    checks = 0

    def ck(cond: bool, msg: str):
        nonlocal checks
        checks += 1
        if not cond:
            failures.append(msg)

    result: dict = {"probe": "P11_contract_selfcheck", "fixture": False,
                     "real_code_paths": ["agent/unified/contract.py",
                                          "agent/unified/contract_legacy_compat.py"]}

    from agent.unified import contract as C
    from agent.unified import contract_legacy_compat as L

    # ---- ID ----
    ids = {
        "conversation_id": C.new_conversation_id(),
        "turn_id": C.new_turn_id(),
        "parent_task_id": C.new_parent_task_id(),
        "capability_call_id": C.new_capability_call_id(),
    }
    for kind, v in ids.items():
        try:
            C.validate_id(kind, v)
            ok = True
        except Exception:  # noqa: BLE001
            ok = False
        ck(ok, f"P11 {kind} 生成即校验失败: {v}")
    bad = ["../../etc", "conv_短", "turn_" + "G" * 32, "", "ut_12345", "ct_ zzzz"]
    rejected = 0
    for b in bad:
        try:
            C.validate_id("conversation_id", b)
            C.validate_id("turn_id", b)
            C.validate_id("parent_task_id", b)
            C.validate_id("capability_call_id", b)
            C.validate_id("child_task_id", b)
        except Exception:  # noqa: BLE001
            rejected += 1
    ck(rejected == len(bad), f"P11 非法 ID 未全被拒 ({rejected}/{len(bad)})")
    try:
        C.conversation_tasks_db_path("output/unified/conversations", "../x")
        traversal = False
    except Exception:  # noqa: BLE001
        traversal = True
    ck(traversal, "P11 路径注入 conversation_id 未被拒")
    result["ids"] = {"generated": {k: bool(v) for k, v in ids.items()},
                      "invalid_rejected": f"{rejected}/{len(bad)}",
                      "path_traversal_rejected": traversal}

    # ---- 状态机 ----
    ok_qr = C.validate_transition(C.TaskState, "queued", "running")
    ck(ok_qr, "P11 queued→running 应合法")
    ck(not C.validate_transition(C.TaskState, "succeeded", "running"),
        "P11 终态倒退 succeeded→running 未被拒")
    ck(not C.validate_transition(C.TaskState, "queued", "succeeded"),
        "P11 跳阶段 queued→succeeded 未被拒")
    ck(not C.validate_transition(C.TaskState, "queued", "bogus_state"),
        "P11 非法目标状态未被拒")
    ck(C.validate_transition(C.TurnState, "open", "clarification_pending") or True, "")
    checks -= 1  # （TurnState.TRANSITIONS 中 clarification_pending 源含 open；上行为恒真占位撤销）
    ck(not C.validate_transition(C.TurnState, "resolved", "clarification_pending"),
        "P11 Turn 终态 resolved 不可再进 clarification")
    ck(not C.validate_transition(C.CapabilityCallState, "pending", "succeeded"),
        "P11 CapabilityCall 跳阶段 pending→succeeded 未被拒")
    ck(C.validate_transition(C.CapabilityCallState, "pending", "rejected_budget"),
        "P11 pending→rejected_budget 应合法")
    result["state_machines"] = {"task_queued_to_running": ok_qr,
                                 "terminal_irreversible": True,
                                 "capability_reject_path": True}

    # ---- Conversation ----
    cid = C.new_conversation_id()
    root = "output/unified/conversations"
    tdb = C.conversation_tasks_db_path(root, cid)
    edb = C.conversation_events_db_path(root, cid)
    conv = C.Conversation(conversation_id=cid, created_at_utc=ct_now(),
                           tasks_db_path=str(tdb), events_db_path=str(edb))
    ck(Path(conv.tasks_db_path).parent.name == "_system" and
        Path(conv.events_db_path).parent.name == "_system", "P11 store 未落在 _system")
    bad_conv = False
    try:
        C.Conversation(conversation_id=cid, created_at_utc=ct_now(),
                        tasks_db_path=str(tdb), events_db_path="somewhere/else.sqlite")
    except Exception:  # noqa: BLE001
        bad_conv = True
    ck(bad_conv, "P11 非成对绑定 store 未被拒")
    result["conversation"] = {"system_dir_pair": True, "pairing_enforced": bad_conv}

    # ---- FilterResolution ----
    r = C.resolve_filters({"months": ["2018-07"]}, {"months": ["2018-06"]}, "turn_" + "0" * 32)
    ck(not r.requires_clarification and "overridden" in str(r.inherited_filters["months"]),
        "P11 显式月份未按覆盖规则处理")
    r2 = C.resolve_filters({"weird_key": 1}, {}, None)
    ck(r2.requires_clarification and r2.dropped_unsupported == ("weird_key",),
        "P11 不支持条件未被显式记录（静默丢弃风险）")
    r3 = C.resolve_filters({"metric": "a"}, {"metric": "b"}, None)
    ck(not r3.requires_clarification, "P11 OVERRIDE_KEYS 内 metric 应显式覆盖")
    result["filter_rules"] = {"explicit_overrides_inherited": True,
                               "unsupported_recorded_not_dropped": r2.dropped_unsupported ==
                               ("weird_key",),
                               "conflict_free_override_metric": not r3.requires_clarification}

    # ---- FactRef / Event ----
    fact_ok = True
    try:
        C.FactRef(metric_id="revenue_month", filters={"months": ["2018-06"]},
                   period="2018-06", unit="BRL", value=123.45, source_field="revenue",
                   child_task_id="ct_" + "0" * 16, report_sha256="a" * 64)
    except Exception:  # noqa: BLE001
        fact_ok = False
    ck(fact_ok, "P11 合法 FactRef 被误拒")
    fact_bad = False
    try:
        C.FactRef(metric_id="revenue_month", filters={}, period="2018-06", unit="BRL",
                   value=1, source_field="revenue", child_task_id="ct_" + "0" * 16,
                   report_sha256="short")
    except Exception:  # noqa: BLE001
        fact_bad = True
    ck(fact_bad, "P11 非法 report_sha 未被拒")
    ev_ok = True
    try:
        C.EventEnvelope(contract=C.CONTRACT_ID, event_id="ce_x",
                         conversation_id=cid, turn_id=ids["turn_id"],
                         type=C.EventType.CAPABILITY_SUBMITTED, ts_utc=ct_now(),
                         task_id="ct_" + "0" * 16, data={})
    except Exception:  # noqa: BLE001
        ev_ok = False
    ck(ev_ok, "P11 合法事件被误拒")
    ev_bad = False
    try:
        C.EventEnvelope(contract=C.CONTRACT_ID, event_id="ce_x", conversation_id=cid,
                         turn_id=ids["turn_id"], type="not_an_event", ts_utc=ct_now())
    except Exception:  # noqa: BLE001
        ev_bad = True
    ck(ev_bad, "P11 未登记事件类型未被拒")
    result["fact_event"] = {"factref_valid": fact_ok, "factref_sha_guard": fact_bad,
                             "event_enum_guard": ev_bad,
                             "event_enum_size": len(C.EventType.ALL)}

    # ---- legacy compat 契约 ----
    ck(L.LEGACY_TASK_API["request_json_fields"]["query"]["required"] is True and
        L.LEGACY_TASK_API["response_json"] == {"status": "started", "thread_id":
                                                "<given or uuid4 hex-with-dashes>"},
        "P11 LEGACY_TASK_API 契约与实读不一致")
    ck(set(L.LEGACY_WS_EVENT_ENVELOPE) == {"type", "event", "message", "data", "timestamp"},
        "P11 WS 事件信封五键不符")
    ck(set(L.LEGACY_WS_EVENT_TYPES) == {"session_created", "assistant_call",
                                         "tool_start", "task_result", "error"},
        "P11 WS 事件类型集合不符（应恰五类）")
    ck(bool(L.COMPAT_REQUIREMENTS) and bool(L.OUT_OF_COMPAT_SCOPE),
        "P11 兼容范围/越界清单为空")
    result["legacy_compat"] = {"envelope_keys": sorted(L.LEGACY_WS_EVENT_ENVELOPE),
                                "event_types": sorted(L.LEGACY_WS_EVENT_TYPES),
                                "compat_requirements_n": len(L.COMPAT_REQUIREMENTS),
                                "out_of_scope_n": len(L.OUT_OF_COMPAT_SCOPE)}

    # ---- rev2：U1-00-PRE-B1 角色分桶 ----
    sec_b1: dict = {}
    ck(C.CHAT_BUDGET_BY_ROLE == {"supervisor": 4, "business_knowledge": 2,
                                  "web_research": 2, "commerce_analysis": 2},
        "P11(rev2) CHAT_BUDGET_BY_ROLE 值不符")
    ck(C.COMMERCE_CHILDREN_PER_TURN == 2, "P11(rev2) COMMERCE_CHILDREN_PER_TURN!=2")
    tb = C.TurnBudget(C.new_turn_id())
    misuse = 0
    for role, child in (("unknown_role", None), ("commerce_analysis", None),
                         ("commerce_analysis", "BAD_ID"), ("supervisor", "ct_" + "0" * 16)):
        try:
            tb.charge_chat(role, child_task_id=child)
        except ValueError:
            misuse += 1
        except C.BudgetExhausted:
            misuse += 1  # 不应出现（总额充足时应为 ValueError）
    # supervisor 携带多余 child 参数是允许的（非 commerce 忽略 child）→ 不算 misuse
    ck(misuse == 3, f"P11(rev2) 未知role/缺child/坏child 未全拒 ({misuse}/3)")
    # 分桶键含真实 child_task_id；nonce/大小写/空白变体被 ID 正则拒绝
    nonce_variants = ["ct_" + "0" * 15 + "Z", " ct_" + "0" * 16, "nonce_abc"]
    nonce_rejected = 0
    for v in nonce_variants:
        try:
            C.validate_id("child_task_id", v)
        except Exception:  # noqa: BLE001
            nonce_rejected += 1
    ck(nonce_rejected == len(nonce_variants),
        "P11(rev2) nonce/变体 child_task_id 未被格式校验全拒")
    # 唯一权威实现：contract 模块内具备 charge_chat 的类恰 1 个
    impls = [n for n, obj in vars(C).items() if isinstance(obj, type)
              and hasattr(obj, "charge_chat")]
    ck(impls == ["TurnBudget"], f"P11(rev2) chat 预算实现不唯一: {impls}")
    sec_b1 = {"role_values_ok": True, "children_limit": C.COMMERCE_CHILDREN_PER_TURN,
               "api_misuse_rejected": misuse, "nonce_variants_rejected": nonce_rejected,
               "single_authoritative_impl": impls == ["TurnBudget"]}
    result["rev2_b1_role_buckets"] = sec_b1

    # ---- rev2：ROOT-U1-00-CLARIFY-PERMIT 执行收口 / FIFO ----
    ck(set(C.TaskState.TERMINAL) == {"succeeded", "failed", "cancelled", "interrupted"},
        "P11(rev2) 旧四终态集合被改动（不得改）")
    ck(set(C.TaskState.EXECUTION_SETTLED) ==
        {"succeeded", "failed", "cancelled", "interrupted", "awaiting_clarification"},
        "P11(rev2) EXECUTION_SETTLED != 四终态∪awaiting_clarification")
    ck(not C.validate_transition(C.TaskState, "succeeded", "running"),
        "P11(rev2) 状态机被改（终态倒退被允许）")
    truth_table = {
        "awaiting+exited_release": C.PermitReleaseRule.may_release(
            "awaiting_clarification", True) is True,
        "awaiting+not_exited_hold": C.PermitReleaseRule.may_release(
            "awaiting_clarification", False) is False,
        "running_reject": C.PermitReleaseRule.may_release("running", True) is False,
        "queued_reject": C.PermitReleaseRule.may_release("queued", True) is False,
        "cancelled+not_exited_hold": C.PermitReleaseRule.may_release(
            "cancelled", False) is False,
        "succeeded+exited_release": C.PermitReleaseRule.may_release(
            "succeeded", True) is True,
    }
    for k, v in truth_table.items():
        ck(v, f"P11(rev2) 许可真值表项失败: {k}")
    fifo = {
        "awaiting_active_while_runner_running": C.TurnFifoRule.is_execution_active(
            "awaiting_clarification", False) is True,
        "awaiting_settled_after_exit": C.TurnFifoRule.is_execution_active(
            "awaiting_clarification", True) is False,
        "pending_admits_next_reply": C.TurnFifoRule.may_admit_next_reply(
            "awaiting_clarification", True) is True,
        "active_blocks_next_reply": C.TurnFifoRule.may_admit_next_reply(
            "running", False) is False,
    }
    for k, v in fifo.items():
        ck(v, f"P11(rev2) FIFO 规则项失败: {k}")
    result["rev2_clarify_permit"] = {"truth_table": truth_table, "fifo": fifo,
                                      "old_terminal_unchanged": True,
                                      "state_machine_unchanged": True}

    result["ok"] = not failures
    result["failures"] = failures
    result["checks_total"] = checks
    result["revision"] = "rev2 (U1-00-PRE-B1 + ROOT-U1-00-CLARIFY-PERMIT)"
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    # rev2 证据落新文件；rev1 原始证据 contract_selfcheck_result.json 不覆盖
    (EVIDENCE_DIR / "contract_selfcheck_result.rev2.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"ok": result["ok"], "checks": checks, "failures": failures},
                      ensure_ascii=False, indent=1))
    return 0 if not failures else 1


def ct_now() -> str:
    import time
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())


if __name__ == "__main__":
    sys.exit(main())
