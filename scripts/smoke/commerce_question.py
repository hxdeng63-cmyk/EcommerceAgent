# -*- coding: utf-8 -*-
"""M5-03 自然语言问句 CLI（所有权：scripts/smoke/commerce_question.py）。

链路：真实问句 → CommercePlanner（KB+模型 draft+锚定+00 闸）→ （--execute 时）02 facade 全链执行。

用法：
  python -X utf8 scripts/smoke/commerce_question.py --question "比较2018年6月与7月的销售额" [--execute]
  python -X utf8 scripts/smoke/commerce_question.py --dev-case DEV-M-02 [--execute]
输出：Temp/m5_03_runs/<ts>_<slug>/planner_trace.json + plan.json（ready/clarify/unsupported 终态；
      failed 仅 trace+error）。--execute 时 ready 计划经 02 facade run_plan 产 report（数字全来自确定性链）。

计数分列：model_attempts/llm_responses/drafts_parsed/drafts_schema_valid/anchoring_enforced/
plans_assembled/plans_contract_valid/tool_executed/report_status；无规则快捷入口（统计位恒 0 独立保留）。
无真实 LLM 响应 → failed 显式落盘，不手填 JSON。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "services"))

from agent.commerce.planner import CommercePlanner  # noqa: E402

OUT_BASE = REPO / "Temp/m5_03_runs"
DEV_CASES = REPO / "evaluation/commerce/cases/development/cases.json"


def _slug(q: str) -> str:
    h = hashlib.sha256(q.encode("utf-8")).hexdigest()[:8]
    head = re.sub(r"[^0-9A-Za-z]+", "_", q)[:24].strip("_") or "q"
    return f"{head}_{h}"


def _load_dev_question(case_id: str) -> str:
    d = json.loads(DEV_CASES.read_text(encoding="utf-8"))
    for c in d["cases"]:
        if c["id"] == case_id:
            return c["semantic"]  # 问句文本本身；query_plan_expect 不进入任何 Prompt/路由
    raise SystemExit(f"dev case 不存在: {case_id}")


def main() -> int:
    ap = argparse.ArgumentParser(prog="commerce_question")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--question", help="真实用户问句")
    g.add_argument("--dev-case", help="正式开发 20 题之一（只用 semantic 问句文本）")
    ap.add_argument("--execute", action="store_true", help="ready 计划经 02 facade 真实执行")
    ap.add_argument("--out", default=None, help="输出目录（默认 Temp/m5_03_runs/<ts>_<slug>）")
    ap.add_argument("--kb-off", action="store_true", help="模拟 KB 不可用（fail-closed 记录；不回查旧库）")
    a = ap.parse_args()
    question = a.question or _load_dev_question(a.dev_case)
    label = a.dev_case or "adhoc"

    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = Path(a.out) if a.out else OUT_BASE / f"{ts}_{_slug(question)}"
    out_dir.mkdir(parents=True, exist_ok=True)

    knowledge = None
    if not a.kb_off:
        from commerce_knowledge import CommerceKnowledge
        knowledge = CommerceKnowledge()

    planner = CommercePlanner(knowledge=knowledge)
    t0 = datetime.now(timezone.utc)
    outcome = planner.plan_question(question)
    t1 = datetime.now(timezone.utc)

    trace = outcome["trace"]
    counters = trace["counters"]
    plan = outcome.get("plan")
    plan_path = None
    if plan is not None:
        plan_path = out_dir / "plan.json"
        plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")

    tool_executed = False
    report_status = None
    run_dir = None
    if a.execute and outcome["status"] == "ready" and plan is not None:
        from commerce_facade import CommerceRuntime, run_plan
        runtime = CommerceRuntime.create()
        run_dir = out_dir / "run"
        res = run_plan(plan, runtime, {}, out_dir=run_dir)
        tool_executed = True
        report_status = res["status"]

    counters["tool_executed"] = tool_executed
    counters["report_status"] = report_status
    trace["elapsed_s"] = round((t1 - t0).total_seconds(), 1)
    trace["label"] = label
    (out_dir / "planner_trace.json").write_text(
        json.dumps({"status": outcome["status"], "error": outcome.get("error"),
                     "counters": counters, "trace": trace}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    payload = {"cli": "ok", "status": outcome["status"],
                "error": outcome.get("error"),
                "out_dir": str(out_dir),
                "counters": counters,
                "plan_id": (plan or {}).get("plan_id")}
    print(json.dumps(payload, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
