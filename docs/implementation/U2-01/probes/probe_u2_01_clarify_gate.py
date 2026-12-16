# -*- coding: utf-8 -*-
"""U2-01 机制正负控探针：conversation.py 澄清门（fixture capability；零LLM/SQL/网络）。

判据对齐冻结 score_u1_07.py U1B-MT-05（L773-794）与 context.py 规则语义：
 P1 缺月（近况）→ 门拦截：state=awaiting_clarification、task_id=None、submit计数0、
    持久行 clarify_pending=1/state=awaiting_clarification/task_id NULL
 P2 纯月跟进 → rule=clarify_followup 合并、恰一次submit、新ctx非pending
 P3 带完整月新基线 → 不澄清、submit=1
 P4 已完成上下文换月（month_override）→ 不误拦、submit=1、rule=month_override
 P5 unsupported（seller_state）→ 分支不变、submit=0
 P6 knowledge（口径问题）→ 分支不变（假runnable）
 P7 force_action=commerce 带月正常问 → 不退化、submit=1
 P8 重开同store → T1 pending仍在、T2纯月仍合并（持久续接）
 N1 旧worker真实awaiting通路代码原样（源文本断言，无行为改动）
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
import uuid
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
for _p in (str(REPO / "services"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from agent.unified.conversation import ConversationSession  # noqa: E402

CHECKS, FAILURES = [], []


def check(name, ok, **detail):
    CHECKS.append({"check": name, "ok": bool(ok), **detail})
    if not ok:
        FAILURES.append(name)


class AIMessage:  # 类名须恰为 AIMessage（会话面按 type(m).__name__ 提取答案）
    def __init__(self, content):
        self.content = content


class FakeDeadline:
    def remaining_s(self):
        return 300.0


class FakeBudget:
    def __init__(self, n):
        self.turn_id = "turn_" + hashlib.sha256(str(n).encode()).hexdigest()[:32]


class FakeCapability:
    def __init__(self, tmp):
        self.tmp = tmp
        self.submit_count = 0
        self.submitted_questions = []

    def _report(self, n):
        d = self.tmp / f"fake_task_{n}"
        d.mkdir(parents=True, exist_ok=True)
        rp = d / "report.json"
        rp.write_text(json.dumps({"fake": True, "n": n}), encoding="utf-8")
        return rp

    def submit(self, *, conversation_id, turn_id, user_utterance,
               resolved_question, turn_budget=None, turn_deadline=None):
        self.submit_count += 1
        self.submitted_questions.append(resolved_question)
        return {"task_id": "ct_" + hashlib.sha256(f"{self.submit_count}:{resolved_question}".encode()).hexdigest()[:16],
                "outcome": "created", "owner_turn_id": turn_id,
                "capability_call_id": "cap_" + "1" * 32}

    def wait_settled(self, conversation_id, task_id, timeout_s=300.0):
        return "succeeded"

    def get(self, conversation_id, task_id):
        return {"state": "succeeded"}

    def verified_result_ref(self, conversation_id, task_id):
        rp = self._report(self.submit_count)
        return {"child_task_id": task_id, "result_ref": str(rp),
                "report_sha256": hashlib.sha256(rp.read_bytes()).hexdigest(),
                "verified": True}


class FakeKnowledgeRunnable:
    def invoke(self, state, config=None):
        return {"messages": [AIMessage("口径说明：M01=已送达且有效明细订单的SUM(item_amount)。")]}


def knowledge_factory(budget, deadline):
    return FakeKnowledgeRunnable()


def new_session(root, conv, cap, kf=None):
    return ConversationSession(root, conv, capability=cap, knowledge_factory=kf)


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="u2_01_gate_"))
    root = tmp / "conversations"
    root.mkdir(parents=True)
    conv = "conv_" + uuid.uuid4().hex

    cap = FakeCapability(tmp)
    s = new_session(root, conv, cap)

    # P1 缺月（近况）→ 门拦截
    r1 = s.ask("看一下订单差评率的近况。", budget=FakeBudget(1), deadline=FakeDeadline())
    check("P1_gate_state_awaiting", r1.get("state") == "awaiting_clarification",
          state=r1.get("state"))
    check("P1_gate_task_none", r1.get("task_id") is None, task_id=r1.get("task_id"))
    check("P1_gate_zero_submit", cap.submit_count == 0, submits=cap.submit_count)
    check("P1_gate_message", bool(r1.get("clarification_message")), msg=r1.get("clarification_message"))
    check("P1_context_pending_kept", ((r1.get("context") or {}).get("pending_clarification") or {})
          .get("code") == "MISSING_MONTH", ctx=r1.get("context"))
    row = s.history()[-1] if s.history() else None
    # 直接读store行核持久
    import sqlite3
    conn = sqlite3.connect(str(s.turns_db))
    conn.row_factory = sqlite3.Row
    t1row = conn.execute("SELECT * FROM unified_turns WHERE turn_index=1").fetchone()
    conn.close()
    check("P1_persist_clarify_flag", bool(t1row and t1row["clarify_pending"] == 1),
          flag=None if t1row is None else t1row["clarify_pending"])
    check("P1_persist_state_task", bool(t1row and t1row["state"] == "awaiting_clarification"
                                        and t1row["task_id"] is None),
          state=None if t1row is None else t1row["state"],
          task_id=None if t1row is None else t1row["task_id"])

    # P2 纯月跟进 → clarify_followup 合并，恰一次submit
    r2 = s.ask("2018年6月。", budget=FakeBudget(2), deadline=FakeDeadline())
    check("P2_followup_rule", ((r2.get("context") or {}).get("detail") or {})
          .get("rule") == "clarify_followup", rule=(r2.get("context") or {}).get("detail", {}).get("rule"))
    check("P2_one_submit", cap.submit_count == 1, submits=cap.submit_count)
    check("P2_merged_question", (r2.get("context") or {}).get("resolved_question")
          == "2018年6月的订单差评率是多少？", resolved=(r2.get("context") or {}).get("resolved_question"))
    check("P2_state_succeeded", r2.get("state") == "succeeded", state=r2.get("state"))

    # P8 重开同store → T1 pending仍在、T3再一轮正常
    s2 = new_session(root, conv, cap)
    hist = s2.history()
    check("P8_reopen_pending_kept", bool(hist) and hist[0].clarify_pending
          and hist[0].pending_clarification, n=len(hist))
    r3 = s2.ask("换成2018年7月的订单差评率。", budget=FakeBudget(3), deadline=FakeDeadline())
    check("P8_override_not_blocked", cap.submit_count == 2
          and ((r3.get("context") or {}).get("detail") or {}).get("rule") == "month_override",
          rule=(r3.get("context") or {}).get("detail", {}).get("rule"),
          submits=cap.submit_count)

    # P3 带完整月新基线（新会话）→ 不澄清
    conv2 = "conv_" + uuid.uuid4().hex
    cap2 = FakeCapability(tmp)
    s3 = new_session(root, conv2, cap2)
    r4 = s3.ask("2018年6月的订单差评率是多少？", budget=FakeBudget(4), deadline=FakeDeadline())
    check("P3_full_month_no_clarify", r4.get("state") == "succeeded"
          and r4.get("task_id") and not ((r4.get("context") or {}).get("clarify_pending")),
          state=r4.get("state"))

    # P4 已完成上下文换月 → 不误拦
    r5 = s3.ask("换成2018年7月看看。", budget=FakeBudget(5), deadline=FakeDeadline())
    check("P4_override_after_base", cap2.submit_count == 2
          and ((r5.get("context") or {}).get("detail") or {}).get("rule") == "month_override",
          rule=(r5.get("context") or {}).get("detail", {}).get("rule"))
    # 环比（coref）→ 不误拦
    r5b = s3.ask("这个月的环比呢？", budget=FakeBudget(6), deadline=FakeDeadline())
    check("P4_coref_not_blocked", cap2.submit_count == 3
          and ((r5b.get("context") or {}).get("detail") or {}).get("rule") == "coref_pair_from_base",
          rule=(r5b.get("context") or {}).get("detail", {}).get("rule"))

    # P5 unsupported 分支不变
    r6 = s3.ask("卖家所在州的订单情况？", budget=FakeBudget(7), deadline=FakeDeadline())
    check("P5_unsupported_unchanged", r6.get("action") == "unsupported"
          and r6.get("task_id") is None and cap2.submit_count == 3,
          action=r6.get("action"))

    # P6 knowledge 分支不变
    s4 = new_session(root, "conv_" + uuid.uuid4().hex, FakeCapability(tmp),
                     knowledge_factory)
    capk = s4.capability
    r7 = s4.ask("订单差评率是怎么算的？", budget=FakeBudget(8), deadline=FakeDeadline())
    check("P6_knowledge_unchanged", r7.get("action") == "knowledge"
          and "口径" in str(r7.get("answer")), action=r7.get("action"))

    # P7 force_action=commerce 带月正常问 → 不退化
    r8 = s4.ask("2018年6月的经营概况。", budget=FakeBudget(9), deadline=FakeDeadline(),
                force_action="commerce")
    check("P7_force_commerce_ok", r8.get("action") == "commerce"
          and r8.get("task_id") is not None, state=r8.get("state"))

    # N1 旧 worker awaiting 通路源文本原样
    src = (REPO / "agent/unified/conversation.py").read_text(encoding="utf-8")
    check("N1_worker_awaiting_path_intact",
          'if state == "awaiting_clarification":' in src
          and '"code": "MISSING_MONTH"' in src and '"message": "等待用户补充月份"' in src)

    result = {
        "record_type": "U2-01 clarify-gate mechanism probe (fixture; zero LLM/SQL/network)",
        "patch": {"file": "agent/unified/conversation.py", "old_sha256": "438d8db097a4405ec5d6aa0f9e6bb56168ce1a8b99b3855b894793036657821c",
                   "new_sha256": hashlib.sha256(src.encode("utf-8")).hexdigest(),
                   "diff": "docs/implementation/U2-01/evolution_diff.patch"},
        "checks_total": len(CHECKS), "failures": FAILURES, "checks": CHECKS,
        "tmp_root": str(tmp),
    }
    out = Path(__file__).resolve().parent / "evidence" / "clarify_gate_result.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"ok": not FAILURES, "checks_total": len(CHECKS),
                       "failures": FAILURES}, ensure_ascii=False))
    shutil.rmtree(tmp, ignore_errors=True)
    return 0 if not FAILURES else 1


if __name__ == "__main__":
    sys.exit(main())
