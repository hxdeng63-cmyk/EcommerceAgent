# -*- coding: utf-8 -*-
"""U1-04 真实集成探针（REAL）：真实报告守恒 + 真实 KB/网页证据 + 真实混合部分失败。

- 守恒：真实磁盘 Commerce Report（U1-02 140844 / U1-03 160050 绑定运行）上的
  FactRef 全部字段级校验通过（monthly 三指标/logistics 分组/cohort/pair m10）；
- 真实 KB：CommerceKnowledge（commerce-m5-kb-v1）真实检索 → save_kb_evidence；
- 真实网页：U1-02 124808 运行持久化的真实 Tavily+抓取结果 → save_web_evidence
  （时代权威分类）；
- 真实混合部分失败：U1-02 113255 运行的真实 research 传输失败（ReadTimeout）
  作为混合请求 Part B → partial_failure + 真实可用部分（commerce）分列，
  严禁包装全成功；compose 终检 verify_response。
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
for _p in (str(REPO / "services"),):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from unified_fact_guard import (FactRef, classify_era, save_kb_evidence,
                                 save_web_evidence, verify_fact)
from unified_response import compose_response, verify_response

CHECKS: list[dict] = []
FAILURES: list[str] = []


def check(name, ok, **detail):
    CHECKS.append({"check": name, "ok": bool(ok), **detail})
    if not ok:
        FAILURES.append(name)
        print(f"[FAIL] {name}: {json.dumps(detail, ensure_ascii=False)[:300]}")


def sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    started = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
    ev = REPO / "docs/implementation/U1-04/probes/evidence"
    ev.mkdir(parents=True, exist_ok=True)
    refs: list[FactRef] = []

    # ---- 真实报告 1：U1-02 140844（2018-06 概况，monthly） ----
    june = (REPO / "docs/implementation/U1-02/probes/evidence/real_supervisor_e2e"
             / "20261209T140844/conversations/conv_a5c9fffa0cab68694f7a3199feeda868"
             / "tasks/ct_174d527bd1634266")
    june_sha = sha_file(june / "report.json")
    for mid, col, val, unit in (
            ("m01_monthly_goods_revenue_delivered_brl", "revenue", "856077.86", "BRL"),
            ("m02_valid_delivered_orders", "orders", "6099", "count"),
            ("m04_avg_order_value_delivered_brl", "avg_order_value", "140.36",
             "BRL/订单")):
        refs.append(FactRef(metric_id=mid, value=val, unit=unit, period="2018-06",
                             filters={"period": "2018-06"},
                             source_field=f"stats.monthly.executions[0].rows[0].{col}",
                             child_task_id="ct_174d527bd1634266", report_sha=june_sha,
                             report_path=str(june / "report.json"), display="raw"))

    # ---- 真实报告 2：U1-03 160050（2018-07 概况 / logistics 分组 / pair m10） ----
    run5 = REPO / "docs/implementation/U1-03/probes/evidence/multiturn/20261209T160050"
    r5 = json.loads((run5 / "multiturn_result.json").read_text(encoding="utf-8"))
    trs = r5["turn_results"]

    def report_path_of(task_id: str) -> Path:
        return list(run5.rglob(task_id + "/report.json"))[0]

    t12 = trs["U1B-MT-12"][1]
    p12 = report_path_of(t12["task_id"])
    for mid, col, val, unit in (
            ("m01_monthly_goods_revenue_delivered_brl", "revenue", "867953.46", "BRL"),
            ("m02_valid_delivered_orders", "orders", "6159", "count"),
            ("m04_avg_order_value_delivered_brl", "avg_order_value", "140.92",
             "BRL/订单")):
        refs.append(FactRef(metric_id=mid, value=val, unit=unit, period="2018-07",
                             filters={"period": "2018-07"},
                             source_field=f"stats.monthly.executions[0].rows[0].{col}",
                             child_task_id=t12["task_id"], report_sha=t12["report_sha256"],
                             report_path=str(p12), display="raw"))
    # logistics 分组差评率（报告显式 unit 字段）
    t2 = trs["U1B-MT-02"][0]
    refs.append(FactRef(metric_id="bad_review_rate_m16_d04", value="0.6056",
                         unit="ratio", period="2018-06", filters={"group": "late"},
                         source_field="stats.late.bad_review_rate_m16_d04",
                         child_task_id=t2["task_id"], report_sha=t2["report_sha256"],
                         report_path=str(report_path_of(t2["task_id"])), display="raw"))
    refs.append(FactRef(metric_id="bad_review_rate_m16_d04", value="0.0938",
                         unit="ratio", period="2018-06", filters={"group": "on_time"},
                         source_field="stats.on_time.bad_review_rate_m16_d04",
                         child_task_id=t2["task_id"], report_sha=t2["report_sha256"],
                         report_path=str(report_path_of(t2["task_id"])), display="raw"))
    # cohort 全期 m16（rate_4dp 显示形态）
    refs.append(FactRef(metric_id="m16_order_bad_review_rate", value="0.0999",
                         unit="ratio", period="2018-06", filters={"period": "2018-06"},
                         source_field="stats.cohort.m16_overall",
                         child_task_id=t2["task_id"], report_sha=t2["report_sha256"],
                         report_path=str(report_path_of(t2["task_id"])), display="dp4"))
    # pair m10（dp4 显示形态；pair 报告列名=mom_pct，行序 ym ASC→2018-06=index 1）
    t1 = trs["U1B-MT-01"][0]
    refs.append(FactRef(metric_id="m10_sales_mom_pct_goods_revenue", value="-0.1243",
                         unit="比值（×100=%）", period="2018-06",
                         filters={"period": "2018-06"},
                         source_field="stats.monthly.executions[0].rows[1].mom_pct",
                         child_task_id=t1["task_id"], report_sha=t1["report_sha256"],
                         report_path=str(report_path_of(t1["task_id"])), display="dp4"))

    ok_all = True
    for i, ref in enumerate(refs):
        vr = verify_fact(ref)
        check(f"REAL_conserve_{i}_{ref.metric_id.split('_')[0]}_{ref.period}"
              f"_{'+'.join(ref.filters.keys())}", vr.ok, code=vr.code,
              detail=vr.detail, located=vr.located_value,
              report=Path(ref.report_path).name)
        ok_all = ok_all and vr.ok

    # ---- 真实 KB 证据（commerce-m5-kb-v1） ----
    kb_rec = None
    try:
        from commerce_knowledge import CommerceKnowledge
        k = CommerceKnowledge()
        caps = k.capabilities()
        q = k.query("metric", "月度商品金额 revenue 客单价", top_k=2)
        entry_id = ((q.get("entries") or [{}])[0].get("entry_id")) or ""
        prov = q.get("provenance") or {}
        kb_rec = save_kb_evidence(
            kb_version=prov.get("kb_version") or caps.get("kb_version"),
            entry_id=entry_id, dataset_id=str(caps.get("dataset_id") or ""),
            data_version=str(caps.get("data_version") or ""),
            source="commerce_m5_kb(real query)")
        check("REAL_kb_evidence_saved", bool(kb_rec["kb_version"]) and bool(entry_id),
              kb_version=kb_rec["kb_version"], entry_id=entry_id)
    except Exception as e:  # noqa: BLE001 — 真实失败如实（不造 KB 证据）
        check("REAL_kb_evidence_saved", False, err=f"{type(e).__name__}: {e}"[:200])
        kb_rec = {"kind": "kb", "kb_version": "", "entry_id": "",
                   "error": f"{type(e).__name__}"}

    # ---- 真实网页证据（U1-02 A5 绑定运行 113449：真实 Tavily+抓取持久化，答案含完整 URL/时间表） ----
    run_w = (REPO / "docs/implementation/U1-02/probes/evidence/real_e2e"
              / "20261207T113449/real_e2e_result.json")
    rw = json.loads(run_w.read_text(encoding="utf-8"))
    research = rw["turns"]["research"]
    text = str(research.get("answer") or "") + json.dumps(
        research.get("tools") or [], ensure_ascii=False)
    url_m = __import__("re").search(r"http[s]?://[^\s|）)]+", text)
    ret_m = __import__("re").search(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+00:00", text)
    fetch_m = None
    for fm in __import__("re").finditer(
            r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+00:00", text):
        fetch_m = fm
    url = url_m.group(0) if url_m else ""
    retrieved = ret_m.group(0) if ret_m else ""
    fetched = fetch_m.group(0) if fetch_m else None
    web_rec = None
    if url and retrieved:
        web_rec = save_web_evidence(title="真实抓取页面（A5 113449 运行持久化）", url=url,
                                     retrieved_at_utc=retrieved,
                                     fetched_at_utc=fetched, claim_type="background_correlation")
        check("REAL_web_evidence_saved",
              bool(web_rec["url"]) and web_rec["era"] in
              ("modern_archive", "contemporaneous_2017_2018", "modern"),
              url=web_rec["url"], era=web_rec["era"],
              retrieved=retrieved, fetched=fetched,
              note="真实抓取结果独立保存；时代由守卫权威分类（2016 页面=modern_archive，"
                    "不冒充 2017-2018 同期）")
    else:
        check("REAL_web_evidence_saved", False, detail="113449 持久化结果未解析到 URL/时间")

    # ---- 组装发布（真实守恒 → published） ----
    resp = compose_response(
        request_id="real_integration_conserve",
        core_factrefs=[r for r in refs[:6]],          # 前六条真实绑定
        main_sections={
            "intro": "本期概况导读（主 Agent 撰写；不含核心数字改写）。",
            "narrative": "环比与分组差评率的口径解释见核心数字区来源定位。",
            "background": "公开资料仅作背景相关性参考，不构成因果结论。"},
        evidence=[e for e in (kb_rec, web_rec) if e])
    vresp = verify_response(resp)
    check("REAL_compose_published_conserved",
          resp["status"] == "published" and vresp["ok"]
          and len(resp["sections"]["core_numbers"]["rows"]) == 6,
          status=resp["status"], rows=len(resp["sections"]["core_numbers"]["rows"]),
          problems=vresp["problems"])

    # ---- 真实混合部分失败（U1-02 A5 113255：research 真实 ReadTimeout；commerce 真实成功） ----
    run_p = (REPO / "docs/implementation/U1-02/probes/evidence/real_e2e"
              / "20261207T113255/real_e2e_result.json")
    rp = json.loads(run_p.read_text(encoding="utf-8"))
    c_sum = (rp["turns"]["commerce"] or {}).get("summary") or {}
    r_err = str(((rp["turns"]["research"] or {}).get("err")) or "")
    c_path = None
    if c_sum.get("result_ref") and Path(c_sum["result_ref"]).is_file():
        c_path = Path(c_sum["result_ref"])
    if c_path is not None and r_err:
        c_sha = sha_file(c_path.parent / "report.json") if (c_path.parent / "report.json").is_file() \
            else c_sum.get("report_sha256")
        c_ref = FactRef(metric_id="m01_monthly_goods_revenue_delivered_brl",
                         value="856077.86", unit="BRL", period="2018-06",
                         filters={"period": "2018-06"},
                         source_field="stats.monthly.executions[0].rows[0].revenue",
                         child_task_id=str(c_sum.get("task_id")), report_sha=c_sha,
                         report_path=str(c_path.parent / "report.json"), display="raw")
        cvr = verify_fact(c_ref)
        resp_p = compose_response(
            request_id="real_mixed_partial",
            core_factrefs=[c_ref],
            main_sections={"intro": "混合请求：commerce 部分可用；research 部分失败如实分列。"},
            evidence=[],
            mixed_parts=[{"part_id": "commerce", "kind": "commerce_numbers"},
                          {"part_id": "research", "kind": "web", "evidence_ok": False,
                            "fail_reason": r_err[:180]}])
        check("REAL_mixed_partial_failure_honest",
              resp_p["status"] == "partial_failure"
              and "commerce" in resp_p["available_parts"]
              and "research" not in resp_p["available_parts"]
              and cvr.ok,
              status=resp_p["status"], available=resp_p["available_parts"],
              research_err=r_err[:120],
              note="真实传输失败（ReadTimeout）→ 部分失败如实分列，绝不包装全成功；"
                    "commerce 可用部分经同一守卫真实核验")
    else:
        check("REAL_mixed_partial_failure_honest", False,
              detail="113255 真实分部材料缺失", has_commerce=bool(c_path),
              research_err=r_err[:120])

    result = {"record_type": "U1-04 real integration probe (REAL reports/KB/web/mixed-partial-failure; zero fixture except none)",
               "classification": {"real": "全部（真实磁盘报告+真实 KB 检索+真实网页抓取持久化+真实传输失败分母）",
                                   "fixture": []},
               "ok": not FAILURES, "failures": FAILURES,
               "checks_total": len(CHECKS), "checks": CHECKS,
               "started_at_utc": started,
               "finished_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())}
    out = Path(__file__).resolve().parent / "evidence" / "real_integration_result.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": result["ok"], "checks_total": result["checks_total"],
                       "failures": FAILURES}, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
