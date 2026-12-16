# -*- coding: utf-8 -*-
"""U3-01 证据清单（SHA256）+ 运行前后源码清单比对 + 关键断言复算。
用法：python evaluation/unified/u3_01_evidence_manifest.py <repo_root>
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

REPO = Path(sys.argv[1]).resolve()
# v2：证据根目录显式可配置（默认第一版目录；v2 传 output/u3_01/v2），不覆盖旧清单
OUT = (REPO / sys.argv[2]).resolve() if len(sys.argv) > 2 else REPO / "output/u3_01"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def main() -> int:
    b = {r["path"]: r["sha256"] for r in load(OUT / "manifest/source_before_real.json")["files"] if r.get("sha256")}
    a = {r["path"]: r["sha256"] for r in load(OUT / "manifest/source_after_real.json")["files"] if r.get("sha256")}
    changed_during = sorted(k for k in a if k in b and a[k] != b[k])
    runtime_changed = [k for k in changed_during if not k.startswith("evaluation/")]

    files = []
    for p in sorted(OUT.rglob("*")):
        if p.is_file() and "conversations" not in p.parts and p.name != "evidence_manifest.json":
            files.append({"path": p.relative_to(REPO).as_posix(), "bytes": p.stat().st_size, "sha256": sha(p)})

    run = OUT / (sys.argv[3] if len(sys.argv) > 3 else "real/run1")
    page = load(run / "page.result.json")
    api = load(run / "api.result.json")
    A = api["thread_A"]
    # 会话根由真实 result_ref 定位（…/<conversations>/<conv>/tasks/<task>/report.json）
    conv_root = Path(A["A2"]["task_evidence"]["ui"]["result_ref"]).parents[3]
    conv = conv_root / A["conversation_id"] / "_system"
    import sqlite3

    def rows(db, sql):
        c = sqlite3.connect(str(db))
        c.row_factory = sqlite3.Row
        try:
            return [dict(r) for r in c.execute(sql).fetchall()]
        finally:
            c.close()

    tasks = rows(conv / "commerce_tasks.sqlite", "SELECT task_id, state, question_raw, created_at_utc FROM commerce_tasks")
    links = rows(conv / "unified_links.sqlite", "SELECT capability, user_utterance, resolved_question, child_task_id, created_at_utc FROM unified_capability_calls")
    turns = rows(conv / "unified_turns.sqlite", "SELECT turn_index, raw_question, resolved_question, action, state, task_id, clarify_pending, explicit_json, inherited_json, detail_json, pending_json FROM unified_turns ORDER BY turn_index")
    ev = {t["task_id"]: rows(conv / "commerce_events.sqlite", f"SELECT COUNT(*) n FROM commerce_events WHERE task_id='{t['task_id']}'")[0]["n"] for t in tasks}

    def rep(task_tag):
        e = A[task_tag]["task_evidence"]
        return {"task_id": e["task_id"], "report_sha256": e["report_sha256"],
                "sql_sha256": sorted({q["sha256"] for q in e["sql"]}),
                "values": {r["metric_id"]: r["value"] for r in A[task_tag]["core_numbers"]}}

    checks = {
        "page_default_contract": page["defaults"] == {"capability": "auto", "mode": "conversation"}
                                 and page["page_request"]["post_data"].get("capability") == "auto"
                                 and page["page_request"]["post_data"].get("mode") == "conversation"
                                 and not page["selects_touched"],
        "page_routed_commerce_and_research": sorted(page["submission"]["routed"]) == ["commerce_analysis_agent", "web_research_agent"],
        "page_turn_index_persisted": page["submission"]["turn_index"] == 1,
        "page_one_task_succeeded_guard_published": page["submission"]["turn_state"] == "succeeded"
                                                   and page["submission"]["guard_status"] == "published"
                                                   and len(rows(Path(page["task_evidence"]["ui"]["result_ref"]).parents[2] / "_system/commerce_tasks.sqlite", "SELECT task_id FROM commerce_tasks")) == 1,
        "page_report_values": {r["metric_id"]: r["value"] for r in page["submission"]["core_numbers"] if r["metric_id"].startswith(("m01", "m02"))}
                              == {"m01_monthly_goods_revenue_delivered_brl": "856077.86", "m02_valid_delivered_orders": "6099"},
        "page_background_source_url_and_date": any("agenciadenoticias.ibge.gov.br" in (x.get("url") or "") for x in (page["submission"].get("background") or []))
                                               and bool(page["task_evidence"]["ui"]["report_sha256"]),
        "A1_clarify_no_task": A["A1"]["state"] == "awaiting_clarification" and A["A1"]["task_id"] is None
                             and A["A1"]["context"]["detail"]["rule"] == "clarify_needed_no_month_mixed",
        "A_thread_echo_bound": A["A2"]["thread_id"] == A["thread_id"]
                              and A["A2"]["conversation_id"] == A["conversation_id"],
        "A2_restores_mixed_one_task": A["A2"]["context"]["resolved_question"] == "2018年6月经营概况，并补充同期巴西物流背景",
        "A_two_tasks_total_after_three_turns": len(tasks) == 2 and all(t["state"] == "succeeded" for t in tasks),
        "A_links_raw_vs_resolved": [(l["user_utterance"], l["resolved_question"]) for l in links] == [
            ("2018年6月。", "2018年6月经营概况"), ("换成7月呢", "2018年7月经营概况")],
        "A3_month_override_inherit": A["A3"]["context"]["explicit_filters"] == {"period": ["2018-07"]}
                                    and A["A3"]["context"]["inherited_filters"].get("source_turn") == 2,
        "A_reports_differ_by_month": rep("A2")["values"]["m01_monthly_goods_revenue_delivered_brl"] == "856077.86"
                                    and rep("A3")["values"]["m01_monthly_goods_revenue_delivered_brl"] == "867953.46"
                                    and rep("A2")["sql_sha256"] != rep("A3")["sql_sha256"],
        "B_isolated_and_explicit_commerce": api["isolated"] and api["thread_B"]["capability_effective"] == "commerce",
        "api_requests_all_http_200": all(r.get("http") == 200 for r in api["requests"]),
        "api_requests_not_replayed": not any(r.get("replayed_from_disk") for r in api["requests"]),
        "workers_released_no_hang": all((A[k]["task_evidence"]["ui"]["in_flight"] or {}).get("released")
                                       and (A[k]["task_evidence"]["ui"]["in_flight"] or {}).get("worker_future_done")
                                       for k in ("A2", "A3"))
                                    and page["task_evidence"]["ui"]["in_flight"].get("worker_future_done") is True,
        "runtime_source_unchanged_during_real_runs": not runtime_changed,
    }
    # A2 单任务：A2 完成时刻之前只应有 1 个任务行（以任务行创建顺序与 links 顺序核对）
    checks["A2_single_commerce_task"] = [l["resolved_question"] for l in links][:1] == ["2018年6月经营概况"] and len(links) == 2
    man = {"kind": "u3_01_evidence_manifest",
           "evidence_root": OUT.relative_to(REPO).as_posix(),
           "real_run": ((OUT / "real/run1").relative_to(REPO).as_posix() if (OUT / "real/run1").is_dir() else None),
           "server_receipts": ["docs/implementation/U3-01/start_receipt.json",
                              "docs/implementation/U3-01/stop_receipt.json"],
           "thread_A": {"thread_id": A["thread_id"], "conversation_id": A["conversation_id"], "tasks": tasks,
                        "events_per_task": ev, "report": {"A2": rep("A2"), "A3": rep("A3")}},
           "thread_B": {k: api["thread_B"][k] for k in ("thread_id", "conversation_id", "capability_effective", "state")},
           "source_changed_between_manifests": changed_during,
           "runtime_source_changed_during_real_runs": runtime_changed,
           "checks": checks, "all_checks_ok": all(checks.values()),
           "files": files}
    (OUT / "evidence_manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"checks": checks, "changed_during": changed_during}, ensure_ascii=False, indent=1))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
