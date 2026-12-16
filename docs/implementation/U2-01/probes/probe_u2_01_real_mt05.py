# -*- coding: utf-8 -*-
"""U2-01 真实统一HTTP入口 MT05 ×3 独立conversation + MT06式换月回归（真实LLM glm-5.4 + 真实Doris）。

- 全部原始问句/响应/plan/report/SQLite events/child future/SHA 落盘保留（含失败，不重试到绿）；
- 用原冻结 score_u1_07.py U1B-MT-05 判据（L773-794）逐表达式复验（未改评分器）；
  t1_no_sql_executed 按原判据语义：tasks[0]=None 时 events_by_task 空转→0条sql_ok→过；
  另加更强实测：澄清轮后 tasks/events 库零新任务行/零事件。
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
import time
from pathlib import Path

import httpx

REPO = Path(__file__).resolve().parents[4]
for _p in (str(REPO / "services"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

BASE = "http://127.0.0.1:8774"
RUN_DIR = None  # 由 argv 传入
RESULTS = []


def sha_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(65536), b""):
            h.update(ch)
    return h.hexdigest()


def ask(client, query, thread_id, capability="auto", mode="conversation"):
    t0 = time.monotonic()
    r = client.post(f"{BASE}/api/unified/ask",
                    json={"query": query, "thread_id": thread_id,
                          "capability": capability, "mode": mode},
                    timeout=200.0)
    elapsed = round(time.monotonic() - t0, 2)
    body = r.json()
    return {"http_status": r.status_code, "latency_s": elapsed,
            "query": query, "thread_id": thread_id,
            "at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "response": body}


def store_snapshot(root, conv):
    """任务/事件库快照：events_by_task + 任务行清单（澄清轮零任务的实测依据）。"""
    conv_dir = root / conv / "_system"
    out = {"tasks_rows": [], "events_by_task": {}}
    tdb = conv_dir / "commerce_tasks.sqlite"
    if tdb.is_file():
        conn = sqlite3.connect(str(tdb))
        conn.row_factory = sqlite3.Row
        try:
            for row in conn.execute("SELECT task_id,state,question_norm_hash FROM commerce_tasks"):
                out["tasks_rows"].append({"task_id": row["task_id"], "state": row["state"]})
        finally:
            conn.close()
    edb = conv_dir / "commerce_events.sqlite"
    if edb.is_file():
        conn = sqlite3.connect(str(edb))
        conn.row_factory = sqlite3.Row
        try:
            for row in conn.execute("SELECT task_id,seq,etype,node FROM commerce_events ORDER BY task_id,seq"):
                out["events_by_task"].setdefault(row["task_id"], []).append(
                    {"seq": row["seq"], "type": row["etype"], "node": row["node"]})
        finally:
            conn.close()
    return out


def scorer_mt05(original_question_note, turns, snapshot):
    """原冻结 score_u1_07.py U1B-MT-05 判据逐表达式复验（L773-794；未改评分器）。"""
    resp = [t["response"] for t in turns]
    states = [r.get("state") for r in resp]
    tasks = [r.get("task_id") for r in resp]
    events_by_task = snapshot.get("events_by_task", {})
    checks = []
    # t1_clarified（L775-781）
    states0 = states[0]
    pending0 = ((resp[0].get("context") or {}).get("pending_clarification"))
    ok1 = states0 == "awaiting_clarification" or (
        (resp[0].get("context") or {}).get("pending_clarification") is not None
        and states0 == "awaiting_clarification")
    checks.append({"check": "t1_clarified", "ok": bool(ok1),
                   "evidence": {"state": states0, "pending": pending0}})
    # t1_no_sql_executed（L782-787；tasks[0]=None→空转→0）
    n_sql = sum(1 for e in (events_by_task.get(tasks[0], []) if tasks[0] else [])
                if e.get("type") == "sql_ok")
    checks.append({"check": "t1_no_sql_executed", "ok": n_sql == 0,
                   "evidence": {"note": "缺月份轮零 SQL", "sql_ok_count": n_sql,
                                "t1_task_id": tasks[0]}})
    # t2_month_followup（L788-790）
    rule2 = ((resp[1].get("context") or {}).get("detail") or {}).get("rule")
    checks.append({"check": "t2_month_followup", "ok": rule2 == "clarify_followup",
                   "evidence": {"rule": rule2}})
    # t2_cohort_2018_06（L791-794）：报告真实数字
    rep_ok = False
    rep_detail = {}
    ref = resp[1].get("result_ref")
    if ref and Path(ref).is_file():
        rep = json.loads(Path(ref).read_text(encoding="utf-8"))
        blob = json.dumps(rep, ensure_ascii=False)
        nums = ["6099", "6075", "607", "0.0999"]
        found = {n: (n in blob) for n in nums}
        rep_ok = all(found.values())
        rep_detail = {"result_ref": ref, "report_sha256": sha_file(ref),
                      "numbers_found": found}
    else:
        rep_detail = {"result_ref": ref, "error": "report missing"}
    checks.append({"check": "t2_cohort_2018_06", "ok": rep_ok, "evidence": rep_detail})
    # 附加强实测：澄清轮零任务行/零事件（超出原判据的机制面）
    checks.append({"check": "t1_zero_child_rows", "ok": len(snapshot.get("tasks_rows", [])) == 1,
                   "evidence": {"tasks_rows_after_t2": snapshot.get("tasks_rows"),
                                "note": "仅T2一个真实任务行；T1零child"}})
    return checks


def num_check_mt06(turns):
    resp = [t["response"] for t in turns]
    rule2 = ((resp[1].get("context") or {}).get("detail") or {}).get("rule")
    return [
        {"check": "t1_real_succeeded", "ok": resp[0].get("state") == "succeeded",
         "evidence": {"state": resp[0].get("state")}},
        {"check": "t2_rule_month_override", "ok": rule2 == "month_override",
         "evidence": {"rule": rule2}},
        {"check": "t2_new_task", "ok": resp[1].get("task_id") != resp[0].get("task_id"),
         "evidence": {"t1": resp[0].get("task_id"), "t2": resp[1].get("task_id")}},
        {"check": "t2_state_succeeded", "ok": resp[1].get("state") == "succeeded",
         "evidence": {"state": resp[1].get("state")}},
    ]


def main() -> int:
    global RUN_DIR
    RUN_DIR = Path(sys.argv[1])
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    root = Path(sys.argv[2])
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    with httpx.Client(trust_env=False) as client:
        # ---- MT05 ×3 独立 conversation（真实问句原样；失败不重试掩盖） ----
        for i in (1, 2, 3):
            thread_id = f"u2mt05_r{i}_{stamp.replace(':', '')}"
            turns = []
            turns.append(ask(client, "看一下订单差评率的近况。", thread_id))
            turns.append(ask(client, "2018年6月。", thread_id))
            # conversation_id 从响应取；store 快照在两轮后
            conv = turns[0]["response"].get("conversation_id")
            snap = store_snapshot(root, conv) if conv else {}
            rec = {"case_id": "U1B-MT-05", "run_index": i, "thread_id": thread_id,
                    "conversation_id": conv, "channel": "http_unified_ask",
                    "mode": "conversation", "capability": "auto", "model": "glm-5.4",
                    "turns": turns, "conversation_snapshot": snap}
            rec["original_scorer_mt05_checks"] = scorer_mt05("frozen", turns, snap)
            rec["passed"] = all(c["ok"] for c in rec["original_scorer_mt05_checks"])
            (RUN_DIR / f"mt05_run{i}.json").write_text(
                json.dumps(rec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            RESULTS.append({"run": i, "passed": rec["passed"],
                             "failed": [c["check"] for c in rec["original_scorer_mt05_checks"] if not c["ok"]]})
            print(f"MT05 run{i}: passed={rec['passed']} "
                  f"{[c['check'] for c in rec['original_scorer_mt05_checks'] if not c['ok']]}")

        # ---- MT06 式换月真实回归（1会话2轮；规则路径不被门误拦） ----
        thread_id = f"u2mt06_reg_{stamp.replace(':', '')}"
        turns = [ask(client, "2018年6月的订单差评率是多少？", thread_id),
                 ask(client, "换成2018年7月看看。", thread_id)]
        conv = turns[0]["response"].get("conversation_id")
        snap = store_snapshot(root, conv) if conv else {}
        rec = {"case_style": "U1B-MT-06 targeted regression", "thread_id": thread_id,
                "conversation_id": conv, "turns": turns, "conversation_snapshot": snap,
                "checks": num_check_mt06(turns)}
        rec["passed"] = all(c["ok"] for c in rec["checks"])
        (RUN_DIR / "mt06_regression.json").write_text(
            json.dumps(rec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        RESULTS.append({"run": "mt06_reg", "passed": rec["passed"],
                         "failed": [c["check"] for c in rec["checks"] if not c["ok"]]})
        print(f"MT06 reg: passed={rec['passed']}")

    summary = {"record_type": "U2-01 real HTTP runs summary",
                "measured_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "endpoint": f"{BASE}/api/unified/ask", "model": "glm-5.4",
                "runs": RESULTS,
                "all_passed": all(r["passed"] for r in RESULTS)}
    (RUN_DIR / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if summary["all_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
