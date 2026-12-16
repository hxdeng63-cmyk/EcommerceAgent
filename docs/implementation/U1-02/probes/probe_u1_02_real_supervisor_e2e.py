# -*- coding: utf-8 -*-
"""U1-02 rev2 真实最小 E2E（经 Supervisor 统一工厂路由三能力；turn6）。

- 三次独立 turn：同一工厂 build_supervisor_for_turn 分别路由 commerce/knowledge/
  research（不是直接 child.invoke）；
- commerce：Supervisor→task→桥→真实 Planner LLM+真实 Doris SQL→Report；
  Planner 每笔 HTTP 前扣 owner（本轮）桶；BoundedChargedCommerceModel.ALL_ATTEMPT_LOGS
  逐笔持久化（NF2/NF4）；
- knowledge/research：Supervisor→task→编译子层（真实有界聊天+真实只读工具）；
  UnifiedBoundedChatModel.ALL_HTTP_ATTEMPTS 逐笔持久化；
- 分母独立累加：dispatches/completions/business_failures/transport_failures/unknown；
- 证据树持久（不清理）+全树 SHA manifest；dev 面，不冒充正式48例。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
for _p in (str(REPO / "services"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from langchain_core.messages import HumanMessage

from concurrent.futures import TimeoutError as _FutTimeoutError  # noqa: F401

from agent.unified import budget as UB
from agent.unified.model import (BoundedChargedCommerceModel,
                                  UnifiedBoundedChatModel)
from agent.unified.supervisor import build_supervisor_for_turn, supervisor_config
from unified_commerce_adapter import CommerceAnalysisCapability

CHECKS: list[dict] = []
FAILURES: list[str] = []


def check(name: str, ok: bool, **detail) -> None:
    CHECKS.append({"check": name, "ok": bool(ok), **detail})
    if not ok:
        FAILURES.append(name)
        print(f"[FAIL] {name}: {detail}")


def sha_file(p: Path) -> str | None:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def _routed(state) -> list:
    out = []
    for m in (state.get("messages") or []):
        for tc in (getattr(m, "tool_calls", None) or []):
            if tc.get("name") == "task":
                out.append((tc.get("args") or {}).get("subagent_type"))
    return out


def _task_summary(state) -> dict | None:
    for m in reversed(state.get("messages") or []):
        if type(m).__name__ == "ToolMessage":
            try:
                data = json.loads(str(m.content))
                if isinstance(data, dict) and data.get("task_id"):
                    return data
            except ValueError:
                pass
    return None


def _last_ai(state) -> str:
    for m in reversed(state.get("messages") or []):
        if type(m).__name__ == "AIMessage":
            return str(m.content)[:1200]
    return ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=None,
                     help="可选模型名透传（默认 None=既有默认行为；turn10 用户授权）")
    ap.add_argument("--only", default=None,
                     help="仅跑指定能力回合（commerce/knowledge/research；调试用）")
    args = ap.parse_args()
    run_id = time.strftime("%Y%m%dT%H%M%S", time.localtime())
    ev_dir = REPO / "docs/implementation/U1-02/probes/evidence/real_supervisor_e2e" / run_id
    (ev_dir / "conversations").mkdir(parents=True, exist_ok=True)
    started = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
    old_m5 = REPO / "output/commerce/_system/commerce_tasks.sqlite"
    old_m5_before = sha_file(old_m5)

    attempts_base_unified = len(UnifiedBoundedChatModel.ALL_HTTP_ATTEMPTS)
    attempts_base_commerce = len(BoundedChargedCommerceModel.ALL_ATTEMPT_LOGS)
    denominator = {"dispatches": 0, "completions": 0, "business_failures": 0,
                    "transport_failures": 0, "unknown": 0}
    turns_out: dict[str, dict] = {}

    plan = [
        ("commerce", "2018年6月经营情况如何？"),
        ("knowledge", "请解释 logistics_bad_review 链 late/on_time 成对差评率的业务口径，"
                       "并引用 entry_id 与 kb_version。"),
        ("research", "请检索公开资料：2018年前后巴西电商物流/包裹延迟行业报告，"
                      "并抓取其中一条，给出真实URL与检索/抓取时间（分开字段）。"),
    ]
    expected_route = {"commerce": "commerce_analysis_agent",
                       "knowledge": "business_knowledge_agent",
                       "research": "web_research_agent"}

    for tag, question in plan:
        if args.only and tag != args.only:
            continue
        turn_id = "turn_" + hashlib.sha256(f"u102r2:{tag}:{run_id}".encode()).hexdigest()[:32]
        budget = UB.begin_turn_budget(turn_id,
                                       deadline=(dl := UB.TurnDeadline(turn_id)))
        base_u = sum(len(x) for x in UnifiedBoundedChatModel.ALL_HTTP_ATTEMPTS)
        base_c = sum(len(x) for x in BoundedChargedCommerceModel.ALL_ATTEMPT_LOGS)
        cap = CommerceAnalysisCapability(
            str(ev_dir / "conversations"), require_turn_budget=True,
            model_override=args.model)
        conv = "conv_" + hashlib.sha256(f"u102r2:{tag}:{run_id}".encode()).hexdigest()[:32]
        captured_parent = {}

        def _capturing_factory(**kw):
            captured_parent["model"] = kw.get("model")
            from deepagents import create_deep_agent as _cda
            return _cda(**kw)
        graph, subs, dl_used = build_supervisor_for_turn(capability=cap, budget=budget,
                                                          deadline=dl,
                                                          model_name=args.model,
                                                          deep_agent_factory=_capturing_factory)
        err = None
        state = None
        t0 = time.monotonic()
        try:
            state = graph.invoke({"messages": [HumanMessage(content=question)]},
                                  config=supervisor_config(budget=budget, deadline=dl_used,
                                                            conversation_id=conv))
        except Exception as e:  # noqa: BLE001 — 真实失败如实记录
            err = f"{type(e).__name__}: {e}"[:300]
        elapsed = round(time.monotonic() - t0, 1)
        routed = _routed(state) if state else []
        summary = _task_summary(state) if state else None
        answer = _last_ai(state) if state else ""
        unified_delta = []
        for arr in UnifiedBoundedChatModel.ALL_HTTP_ATTEMPTS:
            unified_delta.extend(arr)
        unified_attempts = unified_delta[base_u:]
        commerce_logs = []
        for arr in BoundedChargedCommerceModel.ALL_ATTEMPT_LOGS:
            commerce_logs.extend(arr)
        commerce_attempts = commerce_logs[base_c:]
        snap = budget.snapshot()
        turns_out[tag] = {
            "turn_id": turn_id, "question": question, "routed": routed,
            "expected_route": expected_route[tag], "err": err,
            "model": args.model or "default(glm-5.3-flash)",
            "parent_responses": ((captured_parent["model"].responses or [])
                                  if captured_parent.get("model") is not None else []),
            "elapsed_s": elapsed,
            "commerce_summary": summary,
            "answer_excerpt": answer[:400],
            "http_attempts_unified": unified_attempts,
            "http_attempts_commerce": commerce_attempts,
            "budget_snapshot": snap,
            "charges": [{"kind": x.kind, "key": x.key, "charged": x.charged,
                          "remaining": x.remaining, "ts_utc": x.ts_utc}
                          for x in budget.ledger],
        }
        denominator["dispatches"] += len(routed)
        if summary is not None and summary.get("state") not in (None, "succeeded"):
            denominator["business_failures"] += 1   # 真实业务失败（如实分列）
        elif err is not None:
            if "MODEL_UNAVAILABLE" in err or "ReadTimeout" in err or "transport" in err:
                denominator["transport_failures"] += 1
            else:
                denominator["unknown"] += 1
        else:
            denominator["completions"] += 1
        check(f"E2E_{tag}_routed_correctly",
              routed == [expected_route[tag]],
              routed=routed, expected=expected_route[tag], err=err)
        if tag == "commerce":
            v_ok = bool(summary and summary.get("state") == "succeeded"
                         and summary.get("verified"))
            check(f"E2E_{tag}_real_report_verified", v_ok,
                  summary=summary, err=err, elapsed_s=elapsed)
            if summary and summary.get("result_ref") and Path(summary["result_ref"]).is_file():
                check(f"E2E_{tag}_report_sha_bound",
                      sha_file(Path(summary["result_ref"])) == summary.get("report_sha256"),
                      sha=summary.get("report_sha256"))
        else:
            check(f"E2E_{tag}_answered",
                  bool(answer) and err is None,
                  answer_excerpt=answer[:250], err=err)
        UB.end_turn_budget(turn_id)

    # 证据树 manifest
    tree: list[dict] = []
    for p in sorted((ev_dir / "conversations").rglob("*")):
        if p.is_file():
            tree.append({"path": str(p.relative_to(ev_dir)).replace("\\", "/"),
                          "bytes": p.stat().st_size, "sha256": sha_file(p)})
    if old_m5.is_file():
        check("OLD_M5_untouched", sha_file(old_m5) == old_m5_before,
              sha_before=old_m5_before, sha_after=sha_file(old_m5))

    result = {
        "record_type": "U1-02 rev2 real supervisor-routed E2E (three separate turns through the SAME unified factory; real Planner LLM+Doris / real KB / real Tavily+fetch; per-attempt HTTP logs persisted; dev-scope only)",
        "model_override": args.model or "default(glm-5.3-flash)",
        "denominator": denominator,
        "statistical_scope_note": "独立分母先记实际派发/完成/业务失败/传输失败/unknown；"
                                   "保留 A5 三轮与 ReadTimeout 历史（SHA 引用不覆盖）；"
                                   "本面为 dev，不冒充正式48例",
        "turns": turns_out,
        "evidence_tree": {"root": str(ev_dir), "files": tree, "file_count": len(tree)},
        "ok": not FAILURES,
        "failures": FAILURES,
        "checks_total": len(CHECKS),
        "checks": CHECKS,
        "started_at_utc": started,
        "finished_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
    }
    out = ev_dir / "real_supervisor_e2e_result.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": result["ok"], "denominator": denominator,
                       "checks_total": result["checks_total"],
                       "failures": FAILURES}, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
