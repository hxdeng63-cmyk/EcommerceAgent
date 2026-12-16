# -*- coding: utf-8 -*-
"""U1-04 故障注入探针（fixture 显式标注：真实报告副本上逐项篡改；零业务调用）。

篡改矩阵（每项=先取真实 FactRef 确认 OK，再单字段篡改 → 必须 100% 拒绝）：
T1 改数 / T2 改筛选 / T3 改单位 / T4 改时期 / T5 错 report_sha / T6 错 child_task_id
/ T7 错 source_field / T8 缺 source_field / T9 网络数补 SQL 失败（composer 语义）
/ T10 背景相关性伪装因果 / T11 同期 vs 现代资料误标（守卫权威分类拦截）。
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
for _p in (str(REPO / "services"),):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from unified_fact_guard import FactRef, classify_era, verify_fact
from unified_response import compose_response, verify_response

CHECKS: list[dict] = []
FAILURES: list[str] = []


def check(name, ok, **detail):
    CHECKS.append({"check": name, "ok": bool(ok), **detail})
    if not ok:
        FAILURES.append(name)
        print(f"[FAIL] {name}: {json.dumps(detail, ensure_ascii=False)[:300]}")


def main() -> int:
    started = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
    work = Path(tempfile.mkdtemp(prefix="u104fault_"))
    ev = REPO / "docs/implementation/U1-04/probes/evidence"
    ev.mkdir(parents=True, exist_ok=True)

    # 真实报告（turn13 绑定运行）拷贝到临时目录作篡改底版（原件不动）
    src_report = None
    run5 = REPO / "docs/implementation/U1-03/probes/evidence/multiturn/20261209T160050"
    for p in run5.rglob("report.json"):
        if "ct_cd3efd7baca0435d" in str(p):
            src_report = p
            break
    assert src_report is not None, "real report missing"
    rep_dir = work / "tasks" / "ct_cd3efd7baca0435d"
    rep_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src_report, rep_dir / "report.json")
    src_plan = src_report.parent / "plan.json"
    if src_plan.is_file():
        shutil.copy2(src_plan, rep_dir / "plan.json")
    rep_sha = __import__("hashlib").sha256((rep_dir / "report.json").read_bytes()).hexdigest()

    base = FactRef(metric_id="m01_monthly_goods_revenue_delivered_brl",
                    value="867953.46", unit="BRL", period="2018-07",
                    filters={"period": "2018-07"},
                    source_field="stats.monthly.executions[0].rows[0].revenue",
                    child_task_id="ct_cd3efd7baca0435d", report_sha=rep_sha,
                    report_path=str(rep_dir / "report.json"), display="raw")
    base_v = verify_fact(base)
    check("BASELINE_real_report_verifies", base_v.ok, code=base_v.code,
           located=base_v.located_value, note="真实报告基线（未篡改）必须通过")

    def mutated(**kw) -> FactRef:
        d = base.as_dict()
        d.update(kw)
        return FactRef(**d)

    # T1 改数
    v = verify_fact(mutated(value="867953.47"))
    check("T1_value_tamper_rejected", not v.ok and v.code == "VALUE_TAMPERED",
           code=v.code, detail=v.detail)
    # T2 改筛选
    v = verify_fact(mutated(filters={"period": "2018-06"}))
    check("T2_filter_tamper_rejected", not v.ok and v.code in ("FILTER_TAMPERED",
                                                                "FILTER_KEY_NOT_IN_REPORT"),
           code=v.code, detail=v.detail)
    # T3 改单位
    v = verify_fact(mutated(unit="count"))
    check("T3_unit_tamper_rejected", not v.ok and v.code == "UNIT_TAMPERED",
           code=v.code)
    # T4 改时期
    v = verify_fact(mutated(period="2018-06"))
    check("T4_period_tamper_rejected", not v.ok and v.code == "PERIOD_TAMPERED",
           code=v.code, detail=v.detail)
    # T5 错 report_sha
    v = verify_fact(mutated(report_sha="0" * 64))
    check("T5_report_sha_mismatch_rejected", not v.ok and v.code == "REPORT_SHA_MISMATCH",
           code=v.code)
    # T6 错 child_task_id
    v = verify_fact(mutated(child_task_id="ct_0000000000000000"))
    check("T6_child_task_id_mismatch_rejected", not v.ok and v.code == "TASK_ID_MISMATCH",
           code=v.code)
    # T7 错 source_field
    v = verify_fact(mutated(source_field="stats.monthly.executions[0].rows[9].revenue"))
    check("T7_wrong_source_field_rejected", not v.ok and v.code == "WRONG_SOURCE_FIELD",
           code=v.code)
    # T8 缺 source_field
    v = verify_fact(mutated(source_field=""))
    check("T8_missing_source_field_rejected", not v.ok and v.code == "MISSING_SOURCE_FIELD",
           code=v.code)
    # T9 网络数补 SQL 失败（composer 语义：核心校验失败 → 数字区空+verification_failed）
    resp = compose_response(
        request_id="t9_web_fill",
        core_factrefs=[mutated(value="867953.47")],   # 被篡改 → 校验失败
        main_sections={"intro": "本期概况导读。",
                        "background": "公开网页提及 2018 年巴西电商包裹延迟（来源见证据区）。"},
        evidence=[{"kind": "web", "title": "某 2018 新闻", "url": "http://x.example/2018",
                    "retrieved_at_utc": "2026-12-07T03:35:51+00:00",
                    "era": "contemporaneous_2017_2018",
                    "claim_type": "background_correlation"}])
    check("T9_web_fill_sql_fail_rejected",
          resp["status"] == "verification_failed"
          and resp["sections"]["core_numbers"]["rows"] == []
          and "网络" in resp["sections"]["core_numbers"]["note"],
          status=resp["status"], rows=resp["sections"]["core_numbers"]["rows"],
          note="SQL 失败/校验失败时网络数不得进数字区")
    # T10 背景相关性伪装因果（因果动词 + 仅背景证据 → 拒）
    resp2 = compose_response(
        request_id="t10_causal",
        core_factrefs=[base],
        main_sections={"narrative": "物流延误导致 2018-07 差评率上升（0.6056 为背景参考）。",
                        "background": "公开资料仅显示同期存在延误讨论。"},
        evidence=[{"kind": "web", "title": "同期讨论", "url": "http://x.example/2018",
                    "retrieved_at_utc": "2026-12-07T03:35:51+00:00",
                    "claim_type": "background_correlation",
                    "era": "contemporaneous_2017_2018"}])
    codes2 = [p["status_code"] for p in resp2["parts"]]
    check("T10_correlation_as_causal_rejected",
          resp2["status"] == "verification_failed"
          and "CORRELATION_AS_CAUSAL" in codes2,
          status=resp2["status"], codes=codes2)
    # T11 同期 vs 现代误标（守卫权威分类拦截：2016 页面 ≠ 2017-2018 同期）
    era_2016 = classify_era({"url": "http://www.revistaportuaria.com.br/noticia/data/2016"})
    era_2018 = classify_era({"url": "http://x.example/noticia/data/2018",
                              "published_date": "2018-03-01"})
    check("T11_era_mislabel_blocked_by_authoritative_classification",
          era_2016 == "modern_archive" and era_2018 == "contemporaneous_2017_2018",
          era_2016=era_2016, era_2018=era_2018,
          note="守卫以 published_date/url 权威判定时代；2016 页面不得冒充 2017-2018 同期")

    shutil.rmtree(work, ignore_errors=True)
    result = {"record_type": "U1-04 fault injection probe (fixture-marked tamper matrix on REAL report copies; zero business calls)",
               "classification": {"fixture": "真实报告副本上的逐项篡改注入（报告本体为 turn13 绑定真实运行产物）",
                                   "real": "被篡改底版=真实磁盘报告"},
               "ok": not FAILURES, "failures": FAILURES,
               "checks_total": len(CHECKS), "checks": CHECKS,
               "started_at_utc": started,
               "finished_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())}
    out = Path(__file__).resolve().parent / "evidence" / "fault_injection_result.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": result["ok"], "checks_total": result["checks_total"],
                       "failures": FAILURES}, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
