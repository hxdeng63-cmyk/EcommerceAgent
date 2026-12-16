# -*- coding: utf-8 -*-
"""U1-03 多轮 worker（真实子进程单 turn 执行器；由父探针按 turn 派生）。

每进程执行一个 conversation 的一个 turn：加载该会话 turns 历史（持久层）→
确定性解析→路由执行（commerce=真实桥 glm-5.4 授权透传；knowledge=真实编译子层）
→持久化→输出 JSON。进程退出即真实「服务关闭」；下一 turn 由新进程续接
（MT9 重启证据）。--mode recovery/recover-check 供崩溃恢复真实证据（fixture runner）。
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

from agent.unified import budget as UB
from agent.unified.conversation import ConversationSession
from unified_commerce_adapter import CommerceAnalysisCapability

CHECKS: list[dict] = []
FAILURES: list[str] = []


def check(name, ok, **detail):
    CHECKS.append({"check": name, "ok": bool(ok), **detail})
    if not ok:
        FAILURES.append(name)


class FixtureRunner:
    """崩溃恢复用 fixture runner（不触真实 Graph；长睡眠模拟在途任务）。"""

    def __init__(self, sleep_s: float = 60.0):
        self.sleep_s = sleep_s

    def __call__(self, question_raw: str, task_id: str, **kw):
        import time as _t
        _t.sleep(self.sleep_s)
        return {"status": "succeeded"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--conv", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--question", default=None)
    ap.add_argument("--model", default=None)
    ap.add_argument("--mode", default="turn", choices=["turn", "recovery", "recover-check"])
    args = ap.parse_args()

    root = Path(args.root)
    started = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
    result: dict = {"mode": args.mode, "conv": args.conv, "pid": None,
                     "started_at_utc": started, "model": args.model or "default"}

    if args.mode == "recovery":
        # 真实子进程内：fixture 长任务提交（queued）→ 立即退出（=进程死亡，不等待）
        import os
        result["pid"] = os.getpid()
        cap = CommerceAnalysisCapability(root, require_turn_budget=True,
                                          dispatcher=None, runner=FixtureRunner(120.0))
        session = ConversationSession(root, args.conv, capability=cap)
        turn_id = "turn_" + hashlib.sha256(f"rec:{args.conv}".encode()).hexdigest()[:32]
        b = UB.begin_turn_budget(turn_id, deadline=UB.TurnDeadline(turn_id))
        sub = session.capability.submit(conversation_id=session.conversation_id,
                                         turn_id=turn_id, user_utterance="崩溃恢复注入",
                                         resolved_question="2018年6月的订单差评率是多少？（崩溃恢复注入）",
                                         turn_budget=b, turn_deadline=None)
        result["submitted_task_id"] = sub["task_id"]
        result["state_at_exit"] = sub["state"]
        UB.end_turn_budget(turn_id)
        # 故意不 wait、不 shutdown —— 进程退出即真实死亡
        Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2),
                                   encoding="utf-8")
        return 0

    if args.mode == "recover-check":
        import os
        result["pid"] = os.getpid()
        cap = CommerceAnalysisCapability(root, require_turn_budget=True,
                                          dispatcher=None, runner=FixtureRunner(0.1))
        session = ConversationSession(root, args.conv, capability=cap, recover=True)
        tid = result.get("x")  # 占位
        result["recovered_states"] = {}
        conn = __import__("sqlite3").connect(str(session.space.tasks_db))
        conn.row_factory = __import__("sqlite3").Row
        rows = conn.execute("SELECT task_id,state FROM commerce_tasks").fetchall()
        conn.close()
        result["recovered_states"] = {r["task_id"]: r["state"] for r in rows}
        check("recover_interrupted_no_replay",
              all(v == "interrupted" for v in result["recovered_states"].values())
              and len(result["recovered_states"]) >= 1,
              states=result["recovered_states"],
              note="启动恢复：queued/running→interrupted；无自动重放（无新提交）")
        result["ok"] = not FAILURES
        result["failures"] = FAILURES
        result["checks"] = CHECKS
        Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2),
                                   encoding="utf-8")
        return 0 if result["ok"] else 1

    # ---- 正常单 turn ----
    import os
    result["pid"] = os.getpid()
    conv = args.conv
    disp = None
    cap = CommerceAnalysisCapability(root, require_turn_budget=True,
                                      model_override=(args.model or None),
                                      dispatcher=None)
    session = ConversationSession(root, conv, capability=cap, model_name=args.model)

    def knowledge_factory(budget, deadline):
        from agent.unified.specialists import knowledge_compiled_subagent
        return knowledge_compiled_subagent(budget=budget, deadline=deadline,
                                            model_name=args.model)["runnable"]

    session.knowledge_factory = knowledge_factory
    history_before = [t.as_dict() for t in session.history()]
    result["history_before_turns"] = [t["turn_index"] for t in history_before]
    result["catalog_extension"] = session.catalog_extension   # 授权注册审计面
    turn_id = "turn_" + hashlib.sha256(
        f"u103:{conv}:{len(history_before) + 1}:{args.question}".encode()).hexdigest()[:32]
    b = UB.begin_turn_budget(turn_id, deadline=(dl := UB.TurnDeadline(turn_id)))
    try:
        out = session.ask(args.question, budget=b, deadline=dl)
    finally:
        UB.end_turn_budget(turn_id)
    result["turn"] = out
    result["history_after_turns"] = [t.turn_index for t in session.history()]
    result["finished_at_utc"] = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                               encoding="utf-8")
    print(json.dumps({"pid": result["pid"], "action": out.get("action"),
                       "state": out.get("state"), "outcome": out.get("outcome"),
                       "task_id": out.get("task_id"),
                       "err": out.get("err") or out.get("error")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
