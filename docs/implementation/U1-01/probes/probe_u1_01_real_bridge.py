# -*- coding: utf-8 -*-
"""U1-01 真实桥接探针（真实 LLM/Doris Graph 一次执行 + 同题复用 + 旧M5并存核验）。

- 真实链路：UnifiedTaskSpace(冻结 TaskStore/EventStore/AtomicStore) × 冻结
  CommerceWorker × production_runner_v3（默认真实 v3 planner；不加任何未计费
  包装代理）→ 真实 run_commerce_graph（真实模型+真实 Doris SQL→Report 落盘）；
- 同题复用：同会话重复 resolved_question → create_or_reuse dedup_existing →
  同 task_id、零新执行、零新事件、零新许可；
- 并存：旧 M5 库 output/commerce/_system 仅哈希前后比对（零触碰）；
- 真实失败留分母：模型/SQL 失败如实记录 error_code/掩码消息，不以 fixture 冒充。
分类：本探针=REAL（业务 LLM+SQL 各≥1 次真实调用尝试）；调度机制 fixture 证据
见 core_result.json。
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
for _p in (str(REPO / "services"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from unified_commerce_adapter import CommerceAnalysisCapability  # noqa: E402
from unified_dispatcher import GlobalExecutionDispatcher  # noqa: E402
from unified_tasks import UnifiedTaskSpace  # noqa: E402

CHECKS: list[dict] = []
FAILURES: list[str] = []


def check(name: str, ok: bool, **detail) -> None:
    CHECKS.append({"check": name, "ok": bool(ok), **detail})
    if not ok:
        FAILURES.append(name)


def sha_file(p: Path) -> str | None:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def main() -> int:
    started = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
    tmp = Path(tempfile.mkdtemp(prefix="u1_01_real_"))
    root = tmp / "conversations"
    old_m5 = REPO / "output/commerce/_system/commerce_tasks.sqlite"
    old_m5_sha_before = sha_file(old_m5)

    disp = GlobalExecutionDispatcher(worker_idle_shutdown_s=1.0)
    cap = CommerceAnalysisCapability(root, dispatcher=disp)  # runner 默认=真实 v3
    conv = "conv_" + hashlib.sha256(b"real_bridge_u1_01").hexdigest()[:32]

    question = "2018年6月经营情况如何？"
    t_submit0 = time.monotonic()
    r1 = cap.submit(conversation_id=conv,
                     turn_id="turn_" + hashlib.sha256(b"t1").hexdigest()[:32],
                     user_utterance="2018年6月经营情况如何？",
                     resolved_question=question)
    submit_s = time.monotonic() - t_submit0
    tid = r1["task_id"]
    outcome = r1["outcome"]

    state = None
    err = None
    t0 = time.monotonic()
    try:
        state = cap.wait_settled(conv, tid, timeout_s=300.0)
    except Exception as e:  # noqa: BLE001 — 真实失败/超时如实记录
        err = f"{type(e).__name__}: {e}"[:300]
    elapsed = time.monotonic() - t0

    row = cap.space(conv).tasks.get(tid)
    v = cap.verified_result_ref(conv, tid)
    evs = cap.space(conv).events.query(tid, after_seq=0, limit=200)
    obs = disp.observation(tid)
    led = disp.ledger_snapshot()
    acq = [x for x in led if x["kind"] == "acquire"]

    business_success = state == "succeeded" and v["verified"]
    check("R1_submit_idempotent_created", outcome == "created"
          and submit_s < 2.0, outcome=outcome, submit_seconds=round(submit_s, 3))
    check("R1_not_in_caller_thread",
          obs is not None and obs["runner_thread"]
          and obs["runner_thread"].startswith("commerce-worker"),
          runner_thread=obs["runner_thread"] if obs else None)
    check("R1_real_graph_result",
          business_success,
          state=state, error=row["error_code"] if row is not None else None,
          elapsed_s=round(elapsed, 1), err=err)
    check("R1_verified_result_ref_bound",
          v["child_task_id"] == tid and v["conversation_id"] == conv
          and bool(v["result_ref"]) and bool(v["report_sha256"])
          and v["report_sha256"] == sha_file(Path(v["result_ref"]))
          if business_success else True,
          ref=v["result_ref"], report_sha=v["report_sha256"])
    check("R1_permit_released_after_settle",
          obs is not None and obs["released"]
          and obs["release_reason"] == "execution_settled"
          and disp.available_slots() == 2,
          release_reason=obs["release_reason"] if obs else None,
          available=disp.available_slots())
    check("R1_events_persisted_in_conversation_store",
          cap.space(conv).events_db.name == "commerce_events.sqlite"
          and len(evs) >= 2,
          event_count=len(evs),
          event_types=[e["type"] for e in evs][:12])

    # ---- 同题复用（零新执行） ----
    ev_before = cap.space(conv).events.count(tid)
    acq_before = len(acq)
    r2 = cap.submit(conversation_id=conv,
                     turn_id="turn_" + hashlib.sha256(b"t2").hexdigest()[:32],
                     user_utterance="再问一次2018年6月经营情况",
                     resolved_question=question)
    time.sleep(0.5)
    ev_after = cap.space(conv).events.count(tid)
    acq_after = len([x for x in disp.ledger_snapshot() if x["kind"] == "acquire"])
    check("R2_same_question_reuse_no_new_sql",
          r2["outcome"] == "dedup_existing" and r2["task_id"] == tid
          and ev_after == ev_before and acq_after == acq_before
          and cap.get(conv, tid)["state"] == state,
          outcome=r2["outcome"], task_id=r2["task_id"],
          events_before=ev_before, events_after=ev_after,
          acquires_before=acq_before, acquires_after=acq_after,
          state_unchanged=cap.get(conv, tid)["state"])

    # ---- 旧 M5 库并存零触碰 ----
    if old_m5.is_file():
        check("R3_old_m5_store_untouched",
              sha_file(old_m5) == old_m5_sha_before
              and cap.space(conv).tasks_db != old_m5,
              sha_before=old_m5_sha_before, sha_after=sha_file(old_m5))
    else:
        check("R3_old_m5_store_absent_recorded", True, note="old M5 store not present")

    cap.shutdown()
    disp.shutdown()

    result = {
        "record_type": "U1-01 real bridge probe: one REAL commerce_analysis execution via frozen TaskStore/CommerceWorker + production_runner_v3 (real LLM+Doris SQL), plus same-question reuse and old-M5 coexistence checks",
        "classification": {
            "real": ["一次真实 Graph 执行尝试（真实 v3 planner LLM 调用 + 真实 Doris SQL + 真实 Report 落盘）" if business_success else "一次真实 Graph 执行尝试（失败如实留分母）"],
            "fixture": ["调度机制（容量/FIFO/许可）已在 core_result.json 以 fixture 覆盖，本探针不重复"],
            "historical_reuse": ["冻结 TaskStore/EventStore/AtomicStore/CommerceWorker/production_runner_v3 全部零改动复用"],
            "not_called": ["knowledge/research 能力（U1-02+）", "Supervisor/预算（U1-02）"],
        },
        "business_result": {
            "question": question,
            "task_id": tid,
            "conversation_id": conv,
            "state": state,
            "error_code": row["error_code"] if row is not None else None,
            "error_message_masked": row["error_message_masked"] if row is not None else None,
            "chain": row["chain"] if row is not None else None,
            "plan_fingerprint": row["plan_fingerprint"] if row is not None else None,
            "result_ref": v["result_ref"],
            "report_sha256": v["report_sha256"],
            "elapsed_s": round(elapsed, 1),
            "business_success": business_success,
            "wait_error": err,
        },
        "real_calls_denominator": {
            "graph_executions_attempted": 1,
            "graph_executions_succeeded": 1 if business_success else 0,
            "new_sql_executions_on_reuse": 0,
        },
        "events": [{"seq": e["seq"], "type": e["type"], "node": e["node"]} for e in evs],
        "dispatcher_observation": ({k: v for k, v in obs.items() if k != "space"}
                                    if obs is not None else None),
        "ok": not FAILURES,
        "failures": FAILURES,
        "checks_total": len(CHECKS),
        "checks": CHECKS,
        "started_at_utc": started,
        "finished_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
        "tmp_root": str(tmp),
    }
    out = Path(__file__).resolve().parent / "evidence" / "real_bridge_result.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if business_success:
        art = Path(__file__).resolve().parent / "evidence" / "real_bridge_artifacts"
        art.mkdir(parents=True, exist_ok=True)
        saved = []
        task_dir = Path(v["result_ref"]).parent
        for name in ("report.json", "decision.json", "plan.json", "report.md"):
            src = task_dir / name
            if src.is_file():
                (art / f"{tid}_{name}").write_bytes(src.read_bytes())
                saved.append({"name": name, "sha256": sha_file(src)})
        result["artifacts_preserved"] = {"dir": str(art), "files": saved}
        shutil.rmtree(tmp, ignore_errors=True)  # 原始 temp 已复制留档，临时目录清理
    print(json.dumps({"ok": result["ok"], "business_success": business_success,
                       "state": state, "report_sha256": v["report_sha256"],
                       "checks_total": result["checks_total"],
                       "failures": FAILURES}, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
