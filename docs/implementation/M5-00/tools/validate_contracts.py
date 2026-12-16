# -*- coding: utf-8 -*-
"""M5-00 契约验证器 v3（B02 链-意图跨状态一致 + key↔intent 只读 catalog 映射 +
task_event chain-null 规则 + 幂等字段 + 正反例自检；零第三方依赖）。

运行：python validate_contracts.py
- 契约/样例（含新 queued 样例）全部通过；
- 内嵌负例（含两条跨链意图反例/key↔intent 错配）必须逐一被拒。
退出码：0=全过；4=失败。
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
HERE = REPO / "config/contracts/commerce_m5"
MONTHLY_INTENTS = ["month_pair_compare", "month_overview", "late_rate_month", "category_top",
                    "category_share_sum", "category_named", "category_diagnostic_allstatus",
                    "grain_discipline"]
LOGISTICS_INTENT = "logistics_late_vs_on_time_bad_review"
SENTINELS = {"clarify", "unsupported"}
PATTERN_CACHE: dict[str, re.Pattern] = {}


def _d07_key_intent_map() -> dict[str, str]:
    """00 只读 catalog() 取实际 Key→Intent 映射（不进 DB/网络）。"""
    sys.path.insert(0, str(REPO / "services"))
    import monthly_analysis as ma  # noqa: E402
    return {k: v["intent"] for k, v in ma.catalog().items()}


def _check(node, schema, path, errs):
    t = schema.get("type")
    if isinstance(t, list):
        def _m(x):
            if x == "number":
                return isinstance(node, (int, float)) and not isinstance(node, bool)
            py = {"object": dict, "array": list, "string": str, "integer": int,
                   "boolean": bool, "null": type(None)}
            return x in py and isinstance(node, py[x])
        if not any(_m(x) for x in t):
            errs.append(f"{path}: expect {t}")
            return
        if node is None:
            return
        t = None
    if t == "object" or "properties" in schema:
        if not isinstance(node, dict):
            errs.append(f"{path}: expect object")
            return
        for k in schema.get("required", []):
            if k not in node:
                errs.append(f"{path}.{k}: required missing")
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            for k in node:
                if k not in props:
                    errs.append(f"{path}.{k}: additionalProperties violation")
        for k, v in node.items():
            if k in props:
                _check(v, props[k], f"{path}.{k}", errs)
        return
    if t == "array":
        if not isinstance(node, list):
            errs.append(f"{path}: expect array")
            return
        if len(node) < schema.get("minItems", 0):
            errs.append(f"{path}: minItems")
        if "maxItems" in schema and len(node) > schema["maxItems"]:
            errs.append(f"{path}: maxItems")
        for i, item in enumerate(node):
            _check(item, schema.get("items", {}), f"{path}[{i}]", errs)
        return
    if "const" in schema and node != schema["const"]:
        errs.append(f"{path}: const mismatch")
        return
    if "enum" in schema and node not in schema["enum"]:
        errs.append(f"{path}: {node!r} not in enum")
        return
    if "pattern" in schema:
        pat = PATTERN_CACHE.setdefault(schema["pattern"], re.compile(schema["pattern"]))
        if not isinstance(node, str) or not pat.match(node):
            errs.append(f"{path}: pattern fail")
        return
    if "maxLength" in schema and isinstance(node, str) and len(node) > schema["maxLength"]:
        errs.append(f"{path}: maxLength")
    if "minimum" in schema and isinstance(node, (int, float)) and node < schema["minimum"]:
        errs.append(f"{path}: minimum")
    if t == "string" and not isinstance(node, str):
        errs.append(f"{path}: expect string")
    elif t == "integer" and not isinstance(node, int):
        errs.append(f"{path}: expect integer")
    elif t == "boolean" and not isinstance(node, bool):
        errs.append(f"{path}: expect boolean")


def check_x_if_then(plan: dict, rules: list, errs, prefix: str = "") -> None:
    status = plan.get("status")
    for rule in rules:
        if rule.get("if_status") != status or not rule.get("enforced"):
            continue
        allowed = rule.get("intent_allowed")
        if allowed and plan.get("intent") not in allowed:
            errs.append(f"{prefix}x-if-then[{rule['id']}]: intent 不在 ready 允许集")
        for k in rule.get("required_nonempty", []):
            if not plan.get(k):
                errs.append(f"{prefix}x-if-then[{rule['id']}]: status={status} 要求非空 {k}")
        for k in rule.get("required_absent", []):
            if plan.get(k) is not None:
                errs.append(f"{prefix}x-if-then[{rule['id']}]: status={status} 禁止出现 {k}")
        for k in rule.get("forbid_nonempty", []):
            if plan.get(k):
                errs.append(f"{prefix}x-if-then[{rule['id']}]: status={status} 禁止非空 {k}")
        for k in rule.get("forbid_intent", []) or []:
            if plan.get("intent") == k:
                errs.append(f"{prefix}x-if-then[{rule['id']}]: status={status} 禁止 intent={k}")


def check_chain_intent(plan: dict, errs, prefix: str = "") -> None:
    """x-status-intent-allowed 强制（全部 status）：跨链意图拒绝，哨兵除外。"""
    chain, intent = plan.get("chain"), plan.get("intent")
    if intent in SENTINELS:
        return
    if chain == "monthly_ops" and intent not in MONTHLY_INTENTS:
        errs.append(f"{prefix}CHAIN_INTENT_MISMATCH: monthly_ops 链不允许 intent={intent!r}")
    if chain == "logistics_bad_review" and intent != LOGISTICS_INTENT:
        errs.append(f"{prefix}CHAIN_INTENT_MISMATCH: logistics 链不允许 intent={intent!r}")


def check_cross_field(plan: dict, key_map: dict, errs, prefix: str = "") -> None:
    status, chain, intent = plan.get("status"), plan.get("chain"), plan.get("intent")
    params = plan.get("params", {}) or {}
    if status == "ready":
        if chain == "monthly_ops":
            if intent not in MONTHLY_INTENTS:
                errs.append(f"{prefix}R1/R4: ready+monthly_ops intent 非法")
            if params.get("d07_question_key") and params.get("months"):
                errs.append(f"{prefix}R1: CONFLICT_KEY_AND_MONTHS")
            if not params.get("d07_question_key") and not params.get("months"):
                errs.append(f"{prefix}R1: ready monthly 需要 d07_question_key 或 months 之一")
            if params.get("metrics_logistics"):
                errs.append(f"{prefix}R1: monthly 链禁止 metrics_logistics")
            if params.get("compare"):
                errs.append(f"{prefix}R1: monthly 链禁止 compare")
            if params.get("needs_reviews") is True:
                errs.append(f"{prefix}R1: monthly 链无需 needs_reviews=true")
            if params.get("d07_question_key"):
                expect = key_map.get(params["d07_question_key"])
                if expect is not None and intent != expect:
                    errs.append(f"{prefix}R5b: KEY_INTENT_MISMATCH key={params['d07_question_key']} "
                                 f"catalog intent={expect!r} != plan intent={intent!r}")
        elif chain == "logistics_bad_review":
            if intent != LOGISTICS_INTENT:
                errs.append(f"{prefix}R2/R4: ready+logistics intent 非法")
            if not params.get("compare"):
                errs.append(f"{prefix}R2: ready logistics 必须 compare")
            if params.get("needs_reviews") is not True:
                errs.append(f"{prefix}R2: ready logistics 必须 needs_reviews=true")
            if params.get("metrics_monthly"):
                errs.append(f"{prefix}R2: logistics 链禁止 metrics_monthly")
            if params.get("d07_question_key"):
                errs.append(f"{prefix}R2: logistics 链禁止 d07_question_key")
    if status == "clarify" and plan.get("rejected_reason") is not None:
        errs.append(f"{prefix}clarify: 禁止 rejected_reason")
    if status == "unsupported" and plan.get("clarifications"):
        errs.append(f"{prefix}unsupported: 禁止非空 clarifications")
    w = params.get("window") or {}
    if w.get("start") and w.get("end_exclusive") and not (w["start"] < w["end_exclusive"]):
        errs.append(f"{prefix}R3: WINDOW_NOT_HALF_OPEN")


def check_task_event(data: dict, sch: dict, errs, prefix: str) -> None:
    _check(data["task"], sch["task_schema"], f"{prefix}.task", errs)
    for i, ev in enumerate(data["events"]):
        _check(ev, sch["event_schema"], f"{prefix}.events[{i}]", errs)
    seqs = [ev["seq"] for ev in data["events"]]
    if seqs != sorted(seqs):
        errs.append(f"{prefix}: seq not ascending")
    task = data["task"]
    exec_nodes = {"sql", "retrieve", "analysis", "report"}
    has_exec = any(ev.get("node") in exec_nodes for ev in data["events"])
    if task.get("chain") is None:
        if task.get("state") == "succeeded" or has_exec:
            errs.append(f"{prefix}: chain=null 不允许于已识别/已执行任务")
    # 已识别则事件链一致（本样例集无跨链事件可检，规则随 M5-05 API 审计细化）


def _negatives(key_map: dict) -> list[tuple[str, dict]]:
    ep = {"statistics_cohort": "全量当前 Doris delivered_valid cohort（is_delivered=1，含 M13 日期排除并分列）；订单级 D04 代表评分 rep_review_score_d04；raw score_band/other 不参与订单统计口径",
           "raw_evidence": "评论证据仅取已核 800 评论索引（NB01 六重校验；raw review_score 仅过滤证据面）；覆盖率=已索引候选/全量候选（含空正文）分列"}

    def base(**kw):
        d = {"contract": "commerce_m5/query_plan@1", "plan_id": "qp_000000000000",
              "chain": "monthly_ops", "intent": "month_pair_compare",
              "question_raw": "q", "status": "ready", "params": {}, "evidence_policy": ep}
        d.update(kw)
        return d
    n: list[tuple[str, dict]] = []
    d = base(); d["params"] = {}; n.append(("N1_ready_monthly_missing_key_and_months", d))
    d = base(chain="monthly_ops", intent=LOGISTICS_INTENT); d["params"] = {"months": ["2018-07"]}; n.append(("N2_ready_cross_chain_intent", d))
    d = base(chain="logistics_bad_review", intent=LOGISTICS_INTENT, status="clarify"); d["intent"] = "month_pair_compare"; d["clarifications"] = [{"code": "MISSING_MONTH", "message": "m"}]; n.append(("N3_clarify_cross_chain_intent_monthly_on_logistics", d))
    d = base(chain="monthly_ops", status="clarify"); d["intent"] = LOGISTICS_INTENT; d["clarifications"] = [{"code": "MISSING_MONTH", "message": "m"}]; n.append(("N4_clarify_cross_chain_intent_logistics_on_monthly", d))
    # N5: ready d07 key 与 intent 错配（key 实际 intent=category_top，plan intent=month_overview）
    wrong_key = next(k for k, v in key_map.items() if v == "category_top")
    d = base(); d["intent"] = "month_overview"; d["params"] = {"d07_question_key": wrong_key}; n.append(("N5_key_intent_mismatch", d))
    d = base(status="unsupported", intent="unsupported", rejected_reason=None); n.append(("N6_unsupported_null_reason", d))
    d = base(); d["params"] = {"window": {"start": "2018-07-01", "end_exclusive": "2018-07-01"}}; n.append(("N7_window_not_half_open", d))
    d = base(); d["params"] = {"d07_question_key": "compare_2018_06_07", "months": ["2018-06"]}; n.append(("N8_conflict_key_and_months", d))
    d = base(chain="logistics_bad_review", intent=LOGISTICS_INTENT); d["params"] = {"compare": {"group_a": {"logistics": "late"}, "group_b": {"logistics": "on_time"}}, "needs_reviews": True, "metrics_monthly": ["revenue_month"]}; n.append(("N9_logistics_chain_metrics_monthly", d))
    d = base(); d["intent"] = "clarify"; n.append(("N10_ready_intent_sentinel", d))
    return n


def main() -> int:
    failures: list[str] = []
    ok_files = 0
    contracts = {}
    for name in ("query_plan.contract.json", "task_event.contract.json", "report_chart.contract.json"):
        p = HERE / name
        try:
            contracts[name] = json.loads(p.read_text(encoding="utf-8"))
            ok_files += 1
        except Exception as e:  # noqa: BLE001
            failures.append(f"{name}: parse {e}")
    qp = contracts.get("query_plan.contract.json")
    key_map = {}
    try:
        key_map = _d07_key_intent_map()
    except Exception as e:  # noqa: BLE001
        failures.append(f"catalog read: {e}")
    positives = []
    for p in sorted((HERE / "examples").glob("*.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            ok_files += 1
        except Exception as e:  # noqa: BLE001
            failures.append(f"{p.name}: parse {e}")
            continue
        positives.append(p.name)
        if p.name.startswith("query_plan"):
            errs: list[str] = []
            _check(data, qp, p.name, errs)
            check_x_if_then(data, qp.get("x-if-then", []), errs, p.name + ": ")
            check_chain_intent(data, errs, p.name + ": ")
            check_cross_field(data, key_map, errs, p.name + ": ")
            failures.extend(errs)
        elif p.name.startswith("task_event"):
            errs = []
            check_task_event(data, contracts["task_event.contract.json"], errs, p.name)
            failures.extend(errs)
        elif p.name.startswith("report_chart"):
            errs = []
            sch = contracts["report_chart.contract.json"]
            _check(data["report"], sch["report_schema"], f"{p.name}.report", errs)
            _check(data["chart_dataset"], sch["chart_dataset_schema"], f"{p.name}.chart", errs)
            failures.extend(errs)
    caught, missed = [], []
    for name, case in _negatives(key_map):
        errs: list[str] = []
        _check(case, qp, name, errs)
        check_x_if_then(case, qp.get("x-if-then", []), errs, name + ": ")
        check_chain_intent(case, errs, name + ": ")
        check_cross_field(case, key_map, errs, name + ": ")
        (caught if errs else missed).append(name)
    result = {"validator_v3": "ok" if not failures and not missed else "FAILED",
               "files_ok": ok_files, "positives_ok": len(positives),
               "negatives_caught": len(caught), "negatives_missed": missed,
               "d07_key_intent_map_n": len(key_map),
               "failures": failures}
    print(json.dumps(result, ensure_ascii=False))
    return 0 if not failures and not missed else 4


if __name__ == "__main__":
    sys.exit(main())
