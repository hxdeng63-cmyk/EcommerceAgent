# -*- coding: utf-8 -*-
"""U1-03 机制探针（fixture；零 LLM/SQL/外网）：多轮解析与持久化语义。

C1 解析矩阵：覆盖/并集/coref/澄清跟进/不支持维度/知识路由/相对月份（逐 turn 断言
   resolved/filters/source_turn/action）；
C2 持久化与重启（同进程模拟会话关闭重开：新 ConversationSession 载入历史续接）；
C3 跨会话隔离：同题两会话各自 created（fixture runner），不跨 conversation 复用；
C4 澄清许可：T1 awaiting_clarification settled 后 T2 可立即提交（CLARIFY-PERMIT）；
C5 恢复：queued→interrupted（recover=True），无自动重放（真实 reopen 语义）。
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
for _p in (str(REPO / "services"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from agent.unified import budget as UB
from agent.unified.context import resolve_turn, TurnContext
from agent.unified.conversation import ConversationSession
from unified_commerce_adapter import CommerceAnalysisCapability
from unified_dispatcher import GlobalExecutionDispatcher

CHECKS: list[dict] = []
FAILURES: list[str] = []


def check(name, ok, **detail):
    CHECKS.append({"check": name, "ok": bool(ok), **detail})
    if not ok:
        FAILURES.append(name)
        print(f"[FAIL] {name}: {json.dumps(detail, ensure_ascii=False)[:300]}")


class FastRunner:
    def __init__(self, settle: str = "succeeded"):
        self.settle = settle

    def __call__(self, question_raw: str, task_id: str, **kw):
        out = Path(kw["out_dir"])
        out.mkdir(parents=True, exist_ok=True)
        (out / "report.json").write_text(json.dumps(
            {"echo": question_raw, "metric_probe_value": "0.123456",
             "m16_bad_rate_high_precision": "0.09991769547325102880658436214"}),
            encoding="utf-8")
        return {"status": self.settle,
                 "decision": {"status": "complete_verified" if self.settle == "succeeded"
                               else "awaiting_clarification"},
                 "final_state": {"plan": {"chain": "monthly_ops"}}}


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="u103mech_"))
    started = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())

    # ============ C1 解析矩阵 ============
    h1 = [TurnContext(1, "2018年6月的订单差评率是多少？",
                       "2018年6月的订单差评率是多少？", "commerce",
                       verified_result_refs=[{"child_task_id": "ct_x1"}])]
    t = resolve_turn(h1, "换成2018年7月")
    check("C1_month_override_full_year", t.action == "commerce"
          and t.resolved_question == "2018年7月的订单差评率是多少？"
          and t.explicit_filters.get("period") == ["2018-07"]
          and t.inherited_filters.get("period") == ["2018-06"]
          and t.inherited_filters.get("source_turn") == 1,
          resolved=t.resolved_question, filters=t.explicit_filters)
    t = resolve_turn(h1, "看7月的。")
    check("C1_month_override_relative", t.resolved_question == "2018年7月的订单差评率是多少？",
          resolved=t.resolved_question)
    h2 = [TurnContext(1, "2018年6月经营概况。", "2018年6月经营概况。", "commerce",
                       verified_result_refs=[{"child_task_id": "ct_x2"}])]
    t = resolve_turn(h2, "这个月的环比是多少？")
    check("C1_coref_pair", t.resolved_question == "比较2018年5月与2018年6月商品金额和环比"
          and t.inherited_filters.get("source_turn") == 1,
          resolved=t.resolved_question)
    t = resolve_turn(h2, "环比呢？")
    check("C1_coref_short", t.resolved_question == "比较2018年5月与2018年6月商品金额和环比",
          resolved=t.resolved_question)
    h3 = [TurnContext(1, "钟表礼品类（watches_gifts）的订单差评率是多少？",
                       "钟表礼品类（watches_gifts）的订单差评率是多少？", "commerce",
                       verified_result_refs=[{"child_task_id": "ct_x3"}])]
    t = resolve_turn(h3, "那美妆健康类（health_beauty）呢？")
    check("C1_category_override", t.resolved_question.endswith("美妆健康类（health_beauty）呢？")
          or "health_beauty" in t.resolved_question,
          resolved=t.resolved_question)
    t = resolve_turn(h3, "把美妆健康类（health_beauty）也加进来一起算。")
    check("C1_category_union", t.explicit_filters.get("category")
          == ["watches_gifts", "health_beauty"]
          and "并集去重" in t.resolved_question,
          resolved=t.resolved_question)
    t = resolve_turn([], "看一下订单差评率的近况。")
    check("C1_clarify_needed", t.clarify_pending and t.action == "commerce"
          and t.pending_clarification["code"] == "MISSING_MONTH",
          pending=t.pending_clarification)
    h4 = [TurnContext(1, "看一下订单差评率的近况。", "看一下订单差评率的近况。", "commerce",
                       clarify_pending=True,
                       pending_clarification={"topic": "cohort", "code": "MISSING_MONTH"})]
    t = resolve_turn(h4, "2018年6月。")
    check("C1_clarify_followup", t.resolved_question == "2018年6月的订单差评率是多少？",
          resolved=t.resolved_question)
    t = resolve_turn(h2, "那2018年6月的按卖家所在州（seller_state）拆分呢？")
    check("C1_unsupported_dimension", t.action == "unsupported"
          and t.detail.get("dimension") == "seller_state",
          detail=t.detail)
    t = resolve_turn(h2, "客单价这个指标是怎么算的？")
    check("C1_knowledge_route", t.action == "knowledge", action=t.action)

    # ============ C2 持久化+重启续接 ============
    disp = GlobalExecutionDispatcher(worker_idle_shutdown_s=0.4)
    cap = CommerceAnalysisCapability(work / "conversations", dispatcher=disp,
                                      runner=FastRunner("succeeded"))
    conv = "conv_" + "c2" * 16
    s1 = ConversationSession(work / "conversations", conv, capability=cap)
    turn_id = "turn_" + "a" * 32
    b1 = UB.begin_turn_budget(turn_id, deadline=UB.TurnDeadline(turn_id))
    r1 = s1.ask("2018年6月的订单差评率是多少？", budget=b1, deadline=None)
    UB.end_turn_budget(turn_id)
    check("C2_t1_created", r1["action"] == "commerce" and r1["state"] == "succeeded"
          and r1["outcome"] == "created", state=r1.get("state"))
    # 重开（同 conversation；新对象=重启语义）
    s2 = ConversationSession(work / "conversations", conv, capability=cap)
    hist = s2.history()
    check("C2_history_persisted_and_reloaded", len(hist) == 1
          and hist[0].raw_question == "2018年6月的订单差评率是多少？"
          and hist[0].verified_result_refs and hist[0].verified_result_refs[0]["state"]
          == "succeeded",
          turns=len(hist), refs=hist[0].verified_result_refs)
    turn_id2 = "turn_" + "b" * 32
    b2 = UB.begin_turn_budget(turn_id2, deadline=UB.TurnDeadline(turn_id2))
    r2 = s2.ask("换成2018年7月", budget=b2, deadline=None)
    UB.end_turn_budget(turn_id2)
    check("C2_t2_after_restart_override", r2["outcome"] == "created"
          and "2018年7月" in r2["context"]["resolved_question"],
          resolved=r2["context"]["resolved_question"])

    # ============ C3 跨会话隔离（同题不复用） ============
    conv_a, conv_b = "conv_" + "d" * 32, "conv_" + "e" * 32
    sa = ConversationSession(work / "conversations", conv_a, capability=cap)
    sb = ConversationSession(work / "conversations", conv_b, capability=cap)
    turn_id3 = "turn_" + "c" * 32
    b3 = UB.begin_turn_budget(turn_id3, deadline=UB.TurnDeadline(turn_id3))
    ra1 = sa.ask("2018年6月经营概况。", budget=b3, deadline=None)
    rb1 = sb.ask("2018年6月经营概况。", budget=b3, deadline=None)
    UB.end_turn_budget(turn_id3)
    check("C3_two_convs_same_question_different_tasks",
          ra1["task_id"] != rb1["task_id"] and ra1["outcome"] == rb1["outcome"] == "created",
          a=ra1["task_id"], b=rb1["task_id"])

    # ============ C4 澄清许可（awaiting_clarification settled → 下一 turn 可派发） ============
    disp_c = GlobalExecutionDispatcher(worker_idle_shutdown_s=0.4)
    cap_c = CommerceAnalysisCapability(work / "conversations_c4", dispatcher=disp_c,
                                        runner=FastRunner("succeeded"))
    conv_c = "conv_" + "f" * 32
    sc = ConversationSession(work / "conversations_c4", conv_c, capability=cap_c)
    # T1：近况 → planner（fixture）返回 awaiting_clarification？fixture settle 需要
    # clarification 形态：用 FastRunner settle=succeeded 但手工改用 clarify 面不可行——
    # 真实语义由 12 例 MT5 覆盖；此处以 runner 输出 awaiting_clarification decision 验证
    class ClarifyRunner(FastRunner):
        def __call__(self, question_raw, task_id, **kw):
            r = super().__call__(question_raw, task_id, **kw)
            r["decision"] = {"status": "clarify",
                              "clarification": {"missing": "month"}}
            r["status"] = "succeeded"
            return r
    cap_c2 = CommerceAnalysisCapability(work / "conversations_c4", dispatcher=disp_c,
                                         runner=ClarifyRunner())
    sc2 = ConversationSession(work / "conversations_c4", conv_c, capability=cap_c2)
    turn_id4 = "turn_" + "6" * 32
    b4 = UB.begin_turn_budget(turn_id4, deadline=UB.TurnDeadline(turn_id4))
    r_c1 = sc2.ask("看一下订单差评率的近况。", budget=b4, deadline=None)
    UB.end_turn_budget(turn_id4)
    check("C4_t1_awaiting_clarification", r_c1["state"] == "awaiting_clarification"
          and r_c1["context"]["clarify_pending"] is True,
          state=r_c1.get("state"))
    turn_id5 = "turn_" + "7" * 32
    b5 = UB.begin_turn_budget(turn_id5, deadline=UB.TurnDeadline(turn_id5))
    r_c2 = sc2.ask("2018年6月。", budget=b5, deadline=None)
    UB.end_turn_budget(turn_id5)
    check("C4_t2_dispatch_ok_after_clarify", r_c2["outcome"] == "created"
          and r_c2["task_id"] != r_c1["task_id"],
          note="CLARIFY-PERMIT：澄清 turn 已 settled 释放许可；后续答复不被阻挡",
          task2=r_c2.get("task_id"))

    disp.shutdown(); disp_c.shutdown()

    # ============ C5 恢复（真实 reopen：queued→interrupted） ============
    # worker/recovery 由父 12 例探针以真实子进程覆盖；此处同进程 reopen 语义复核
    disp_r = GlobalExecutionDispatcher(worker_idle_shutdown_s=30.0)
    cap_r = CommerceAnalysisCapability(work / "conversations_rec", dispatcher=disp_r,
                                        runner=FastRunner("succeeded"))
    # 直接近库造一行 queued（等价于进程死亡残留）
    sr = ConversationSession(work / "conversations_rec", "conv_" + "9" * 32,
                              capability=cap_r, recover=False)
    turn_id6 = "turn_" + "8" * 32
    b6 = UB.begin_turn_budget(turn_id6, deadline=UB.TurnDeadline(turn_id6))
    sub = sr.capability.submit(conversation_id=sr.conversation_id, turn_id=turn_id6,
                                user_utterance="残留注入", resolved_question="2018年5月的订单差评率是多少？（残留）",
                                turn_budget=b6, turn_deadline=None)
    UB.end_turn_budget(turn_id6)
    sr2 = ConversationSession(work / "conversations_rec", sr.conversation_id,
                               capability=cap_r, recover=True)
    conn = __import__("sqlite3").connect(str(sr2.space.tasks_db))
    row = conn.execute("SELECT state FROM commerce_tasks WHERE task_id=?",
                        (sub["task_id"],)).fetchone()
    conn.close()
    check("C5_reopen_marks_interrupted_no_replay", row is not None and row[0] == "interrupted"
          and sr2.space.interrupted_on_recover == [sub["task_id"]],
          state=row[0] if row else None,
          recovered=sr2.space.interrupted_on_recover)
    disp_r.shutdown()

    shutil.rmtree(work, ignore_errors=True)
    result = {"record_type": "U1-03 mechanism probe (fixture; zero LLM/SQL/external)",
               "ok": not FAILURES, "failures": FAILURES, "checks_total": len(CHECKS),
               "checks": CHECKS, "started_at_utc": started,
               "finished_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())}
    out = Path(__file__).resolve().parent / "evidence" / "mechanism_result.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": result["ok"], "checks_total": result["checks_total"],
                       "failures": FAILURES}, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
