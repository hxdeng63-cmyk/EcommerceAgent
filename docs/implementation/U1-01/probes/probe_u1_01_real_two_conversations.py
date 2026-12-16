# -*- coding: utf-8 -*-
"""U1-01 真实两会话同支持问句探针 rev2（真实 v3 Planner LLM + 真实 Doris SQL）。

要求映射（root 补充令 6/7）：
- 两个真实独立 conversation：各自独占 tasks/events/links SQLite（构造期专属路径）；
  同一支持问句各真实执行一次（真实 Graph 全链），产生不同真实 task_id，
  各自归属自己的完整原 Report（JSON/MD）/ReportSHA/路径；
- 同会话再提交同题：必须复用（dedup_existing 同 task_id）且零新 SQL
  （事件数与调度 acquire 数不变）；不按 turn 换 namespace/不加 nonce；
- 证据树=仓库内持久目录（成功后不清理）：conversations 树完整保留（含
  checkpoint.sqlite/checkpoint_reopen.json/plan/decision/report.json/report.md/
  任务与事件库/links 库），调度线程关闭后再实算全树 SHA manifest 绑定；
- 真实失败保留分母如实记录；本探针不是正式48例成绩，不冒充；
- 分类：REAL——真实调用了既有 LLM 服务与 Doris（真实网络调用发生）；未做网页 research。
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
for _p in (str(REPO / "services"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from unified_commerce_adapter import CommerceAnalysisCapability  # noqa: E402
from unified_dispatcher import GlobalExecutionDispatcher  # noqa: E402

CHECKS: list[dict] = []
FAILURES: list[str] = []


def check(name: str, ok: bool, **detail) -> None:
    CHECKS.append({"check": name, "ok": bool(ok), **detail})
    if not ok:
        FAILURES.append(name)
        print(f"[FAIL] {name}: {detail}")


def sha_file(p: Path) -> str | None:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def main() -> int:
    run_id = time.strftime("%Y%m%dT%H%M%S", time.localtime())
    ev_dir = REPO / "docs/implementation/U1-01/probes/evidence/real_two_conversations" / run_id
    conv_root = ev_dir / "conversations"
    ev_dir.mkdir(parents=True, exist_ok=True)
    started = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())

    old_m5 = REPO / "output/commerce/_system/commerce_tasks.sqlite"
    old_m5_sha_before = sha_file(old_m5)

    disp = GlobalExecutionDispatcher(poll_interval_s=0.05)
    cap = CommerceAnalysisCapability(conv_root, dispatcher=disp)  # 默认真实 runner

    question = "2018年6月经营情况如何？"
    conv_a = "conv_" + hashlib.sha256(f"real2_A:{run_id}".encode()).hexdigest()[:32]
    conv_b = "conv_" + hashlib.sha256(f"real2_B:{run_id}".encode()).hexdigest()[:32]

    business_runs = []
    results = {}
    for tag, conv in (("A", conv_a), ("B", conv_b)):
        r = cap.submit(conversation_id=conv,
                        turn_id="turn_" + hashlib.sha256(f"t1:{tag}:{run_id}".encode()).hexdigest()[:32],
                        user_utterance=question + f"（会话{tag}原话）",
                        resolved_question=question)
        t0 = time.monotonic()
        state = None
        err = None
        try:
            state = cap.wait_settled(conv, r["task_id"], timeout_s=300.0, poll_s=0.2)
        except Exception as e:  # noqa: BLE001 — 真实失败如实记录
            err = f"{type(e).__name__}: {e}"[:300]
        elapsed = round(time.monotonic() - t0, 1)
        v = cap.verified_result_ref(conv, r["task_id"])
        row = cap.space(conv).tasks.get(r["task_id"])
        evs = cap.space(conv).events.query(r["task_id"], after_seq=0, limit=300)
        results[tag] = {"submit": r, "state": state, "wait_error": err,
                         "elapsed_s": elapsed, "verified": v, "row": {
                             "chain": row["chain"] if row is not None else None,
                             "plan_fingerprint": row["plan_fingerprint"] if row is not None else None,
                             "error_code": row["error_code"] if row is not None else None},
                         "events": [{"seq": e["seq"], "type": e["type"], "node": e["node"]}
                                     for e in evs]}
        business_runs.append({"tag": tag, "attempted": True,
                               "succeeded": state == "succeeded"})

    ra, rb = results["A"], results["B"]
    check("R1_two_conversations_executed",
          ra["state"] == "succeeded" and rb["state"] == "succeeded",
          state_a=ra["state"], state_b=rb["state"],
          err_a=ra["wait_error"], err_b=rb["wait_error"])
    check("R2_distinct_task_ids",
          ra["submit"]["task_id"] != rb["submit"]["task_id"],
          task_a=ra["submit"]["task_id"], task_b=rb["submit"]["task_id"])
    check("R3_each_own_report_and_sha",
          ra["verified"]["verified"] and rb["verified"]["verified"]
          and ra["verified"]["result_ref"] != rb["verified"]["result_ref"]
          and str(conv_a) in ra["verified"]["result_ref"]
          and str(conv_b) in rb["verified"]["result_ref"]
          and ra["verified"]["report_sha256"] == sha_file(Path(ra["verified"]["result_ref"]))
          and rb["verified"]["report_sha256"] == sha_file(Path(rb["verified"]["result_ref"])),
          ref_a=ra["verified"]["result_ref"], sha_a=ra["verified"]["report_sha256"],
          ref_b=rb["verified"]["result_ref"], sha_b=rb["verified"]["report_sha256"])
    check("R4_real_sql_evidence_both",
          any(e["type"] == "sql_ok" for e in ra["events"])
          and any(e["type"] == "sql_ok" for e in rb["events"]),
          events_a=[e["type"] for e in ra["events"]],
          events_b=[e["type"] for e in rb["events"]])
    check("R5_persistent_tree_result_refs_exist",
          Path(ra["verified"]["result_ref"]).is_file()
          and Path(rb["verified"]["result_ref"]).is_file(),
          note="证据树不清理：result_ref 真实存在且位于各自 conversation 下")

    # ---- 同会话再提交同题：必须复用且零新 SQL ----
    reuse = {}
    for tag, conv, first in (("A", conv_a, ra), ("B", conv_b, rb)):
        ev_before = cap.space(conv).events.count(first["submit"]["task_id"])
        acq_before = len([x for x in disp.ledger_snapshot() if x["kind"] == "acquire"])
        r2 = cap.submit(conversation_id=conv,
                         turn_id="turn_" + hashlib.sha256(f"t2:{tag}:{run_id}".encode()).hexdigest()[:32],
                         user_utterance=question + f"（会话{tag}再问）",
                         resolved_question=question)
        time.sleep(0.5)
        ev_after = cap.space(conv).events.count(first["submit"]["task_id"])
        acq_after = len([x for x in disp.ledger_snapshot() if x["kind"] == "acquire"])
        reuse[tag] = {"outcome": r2["outcome"], "same_task": r2["task_id"] == first["submit"]["task_id"],
                       "events_unchanged": ev_after == ev_before,
                       "acquires_unchanged": acq_after == acq_before}
    check("R6_same_conversation_reuse_zero_new_sql",
          all(x["outcome"] == "dedup_existing" and x["same_task"]
              and x["events_unchanged"] and x["acquires_unchanged"]
              for x in reuse.values()),
          reuse=reuse)

    if old_m5.is_file():
        check("R7_old_m5_untouched", sha_file(old_m5) == old_m5_sha_before,
              sha_before=old_m5_sha_before, sha_after=sha_file(old_m5))

    # ---- 关闭自有线程后再实算全树 manifest（不清理任何产物） ----
    cap.shutdown()
    disp.shutdown()
    time.sleep(0.2)
    tree: list[dict] = []
    for p in sorted(conv_root.rglob("*")):
        if p.is_file():
            tree.append({"path": str(p.relative_to(ev_dir)).replace("\\", "/"),
                          "bytes": p.stat().st_size, "sha256": sha_file(p)})

    attempted = len(business_runs)
    succeeded = sum(1 for x in business_runs if x["succeeded"])
    result = {
        "record_type": "U1-01 rev2 real two-conversation probe: two REAL independent conversation namespaces, same support question, real v3 planner LLM + real Doris SQL; each owns its full original Report/SHA/path; same-conversation reuse verified with zero new SQL; full evidence tree preserved (no cleanup) and bound by manifest",
        "classification": {
            "real": ["两次真实 Graph 执行（真实 v3 Planner LLM 调用 + 真实 Doris SQL + 真实 Report 落盘，各自独立 conversation 命名空间）"],
            "network_note": "真实调用了既有 LLM 服务与 Doris 服务（真实网络调用发生）；未做网页 research",
            "fixture": ["调度/许可机制证据见 core_result.rev2.json 与 closure_control_result.json（本探针不重复）"],
            "not_called": ["knowledge/research 能力（U1-02+）", "Supervisor/预算（U1-02）"],
            "not_a_formal_score": "本探针不是正式48例成绩，不冒充 U1-07 验收",
        },
        "run_id": run_id,
        "question": question,
        "conversations": {"A": conv_a, "B": conv_b},
        "business_results": {tag: {"task_id": results[tag]["submit"]["task_id"],
                                    "state": results[tag]["state"],
                                    "chain": results[tag]["row"]["chain"],
                                    "plan_fingerprint": results[tag]["row"]["plan_fingerprint"],
                                    "result_ref": results[tag]["verified"]["result_ref"],
                                    "report_sha256": results[tag]["verified"]["report_sha256"],
                                    "elapsed_s": results[tag]["elapsed_s"],
                                    "wait_error": results[tag]["wait_error"],
                                    "error_code": results[tag]["row"]["error_code"],
                                    "event_chain": [e["type"] for e in results[tag]["events"]]}
                              for tag in ("A", "B")},
        "reuse_checks": reuse,
        "real_call_denominator": {
            "new_probe_real_graph_executions_attempted": attempted,
            "new_probe_real_graph_executions_succeeded": succeeded,
            "new_probe_real_graph_executions_failed": attempted - succeeded,
            "new_probe_reuse_submissions_zero_new_sql": len(reuse),
            "historical_author_self_reported_not_independently_verifiable": {
                "turn3_attempts": 4, "turn3_business_successes": 3,
                "note": "A3 报告分母按现状保留为作者自报历史；仅 ct_10420614167e4e4b 留档可独立复核；不重建已删除旧证据"},
        },
        "evidence_tree": {"root": str(ev_dir),
                           "preserved": True,
                           "files": tree,
                           "file_count": len(tree)},
        "ok": not FAILURES,
        "failures": FAILURES,
        "checks_total": len(CHECKS),
        "checks": CHECKS,
        "started_at_utc": started,
        "finished_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
    }
    out = ev_dir / "real_two_conversations_result.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": result["ok"], "attempted": attempted, "succeeded": succeeded,
                       "task_a": results["A"]["submit"]["task_id"],
                       "task_b": results["B"]["submit"]["task_id"],
                       "sha_a": results["A"]["verified"]["report_sha256"],
                       "sha_b": results["B"]["verified"]["report_sha256"],
                       "checks_total": result["checks_total"],
                       "failures": FAILURES}, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
