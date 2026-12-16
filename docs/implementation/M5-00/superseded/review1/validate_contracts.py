# -*- coding: utf-8 -*-
"""M5-00 契约验证器（自包含 mini JSON-Schema 子集 + x-if-then 规则；零第三方依赖）。

用法：python validate_contracts.py  → 校验 3 契约 + 6 样例全部可解析且过白名单。
支持关键字：type/const/enum/required/properties/additionalProperties/pattern/
items/minItems/maxItems/maxLength/minimum + x-if-then（status 条件白名单）。
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[4] / "config/contracts/commerce_m5"

PATTERN_CACHE: dict[str, re.Pattern] = {}


def _check(node, schema, path, errs):
    t = schema.get("type")
    if isinstance(t, list):
        def _matches(x):
            if x == "number":
                return isinstance(node, (int, float)) and not isinstance(node, bool)
            pytypes = {"object": dict, "array": list, "string": str,
                        "integer": int, "boolean": bool, "null": type(None)}
            return x in pytypes and isinstance(node, pytypes[x])
        if not any(_matches(x) for x in t):
            errs.append(f"{path}: expect {t}, got {type(node).__name__}")
            return
        if node is None:
            return  # null 通过；后续 object/properties 分支不适用
        t = None  # 联合类型：通过后再走 const/enum 检查
    if t == "object" or "properties" in schema:
        if not isinstance(node, dict):
            errs.append(f"{path}: expect object, got {type(node).__name__}")
            return
        for k in schema.get("required", []):
            if k not in node:
                errs.append(f"{path}.{k}: required missing")
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            for k in node:
                if k not in props:
                    errs.append(f"{path}.{k}: additionalProperties=false violation")
        for k, v in node.items():
            if k in props:
                _check(v, props[k], f"{path}.{k}", errs)
        return
    if t == "array":
        if not isinstance(node, list):
            errs.append(f"{path}: expect array")
            return
        if "minItems" in schema and len(node) < schema["minItems"]:
            errs.append(f"{path}: minItems {schema['minItems']}")
        if "maxItems" in schema and len(node) > schema["maxItems"]:
            errs.append(f"{path}: maxItems {schema['maxItems']}")
        for i, item in enumerate(node):
            _check(item, schema.get("items", {}), f"{path}[{i}]", errs)
        return
    if "const" in schema and node != schema["const"]:
        errs.append(f"{path}: const mismatch {node!r} != {schema['const']!r}")
        return
    if "enum" in schema and node not in schema["enum"]:
        errs.append(f"{path}: {node!r} not in enum {schema['enum']}")
        return
    if "pattern" in schema:
        pat = PATTERN_CACHE.setdefault(schema["pattern"], re.compile(schema["pattern"]))
        if not isinstance(node, str) or not pat.match(node):
            errs.append(f"{path}: pattern fail {node!r}")
        return
    if "maxLength" in schema and isinstance(node, str) and len(node) > schema["maxLength"]:
        errs.append(f"{path}: maxLength {schema['maxLength']}")
    if "minimum" in schema and isinstance(node, (int, float)) and node < schema["minimum"]:
        errs.append(f"{path}: minimum {schema['minimum']}")
    if t == "string" and not isinstance(node, str):
        errs.append(f"{path}: expect string")
    elif t == "integer" and not isinstance(node, int):
        errs.append(f"{path}: expect integer")
    elif t == "boolean" and not isinstance(node, bool):
        errs.append(f"{path}: expect boolean")


def _check_x_if_then(plan: dict, rules: list, errs):
    status = plan.get("status")
    intent = plan.get("intent")
    for rule in rules:
        if rule.get("if", {}).get("status") != status:
            continue
        for req in rule.get("then_required", []):
            if not plan.get(req):
                errs.append(f"x-if-then: status={status} requires non-empty {req}")
        for bad in rule.get("then_intent_not_in", []) or []:
            if intent == bad:
                errs.append(f"x-if-then: status={status} forbids intent={bad}")
        if rule.get("then_required_absent") and plan.get(rule["then_required_absent"][0]) is not None:
            errs.append(f"x-if-then: status={status} requires {rule['then_required_absent'][0]} absent")


def main() -> int:
    failures: list[str] = []
    ok_files = 0
    contracts = ["query_plan.contract.json", "task_event.contract.json", "report_chart.contract.json"]
    parsed = {}
    for name in contracts:
        p = HERE / name
        try:
            parsed[name] = json.loads(p.read_text(encoding="utf-8"))
            ok_files += 1
        except Exception as e:  # noqa: BLE001
            failures.append(f"{name}: parse error {e}")
    ex_dir = HERE / "examples"
    for p in sorted(ex_dir.glob("*.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            ok_files += 1
        except Exception as e:  # noqa: BLE001
            failures.append(f"{p.name}: parse error {e}")
            continue
        if p.name.startswith("query_plan"):
            errs: list[str] = []
            _check(data, parsed["query_plan.contract.json"], p.name, errs)
            _check_x_if_then(data, parsed["query_plan.contract.json"].get("x-if-then", []), errs)
            # chain 规则
            if data.get("chain") == "logistics_bad_review" and data.get("status") == "ok":
                if not data.get("params", {}).get("compare"):
                    errs.append(f"{p.name}: logistics ok plan requires params.compare")
            failures.extend(errs)
        elif p.name.startswith("task_event"):
            errs = []
            sch = parsed["task_event.contract.json"]
            _check(data["task"], sch["task_schema"], f"{p.name}.task", errs)
            for i, ev in enumerate(data["events"]):
                _check(ev, sch["event_schema"], f"{p.name}.events[{i}]", errs)
            seqs = [ev["seq"] for ev in data["events"]]
            if seqs != sorted(seqs):
                failures.append(f"{p.name}: events seq not ascending")
            failures.extend(errs)
        elif p.name.startswith("report_chart"):
            errs = []
            sch = parsed["report_chart.contract.json"]
            _check(data["report"], sch["report_schema"], f"{p.name}.report", errs)
            _check(data["chart_dataset"], sch["chart_dataset_schema"], f"{p.name}.chart_dataset", errs)
            failures.extend(errs)
    print(json.dumps({"validate_contracts": "ok" if not failures else "FAILED",
                       "files_ok": ok_files, "failures": failures}, ensure_ascii=False))
    return 0 if not failures else 4


if __name__ == "__main__":
    sys.exit(main())
