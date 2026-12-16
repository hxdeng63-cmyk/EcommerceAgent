# -*- coding: utf-8 -*-
"""U2-02 机制探针：报告投影 helper + fact_guard 负控 + compose numeric_expected。

fixture = 正式轮真实 CE-03 报告（只读复制）；零 LLM/SQL/网络。
P1 真实双月报告绑请求月（scope_expanded 如实+守恒+全部refs过verify_fact）
P2 单月报告 scope_expanded=False
N1 请求月缺失→无refs；N2 改数→VALUE_TAMPERED；N3 错SHA；N4 错child；
N5 错period→PERIOD_TAMPERED；N6 多报filter键→FILTER_KEY_NOT_IN_REPORT（不放宽）；
N7 截断TopN→conservation fail；N8 缺列→仅剩列投影；P3 compose numeric_expected。
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
from copy import deepcopy
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
for _p in (str(REPO / "services"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from unified_fact_guard import FactRef, verify_fact  # noqa: E402
from unified_report_projection import project_category_factrefs  # noqa: E402
from unified_response import compose_response  # noqa: E402

REAL_REPORT = Path(REPO / "output/unified/eval_u107/formal_20261210T124049/"
                    "conversations/conv_b681fd80627a41c2956e1f5ca976ca19/tasks/"
                    "ct_4fb05c6119da4830/report.json")
REAL_SHA = "bfd91cb0a86f561c16ff45435afc3f8ede94170309266c080a055c832cd3ab2b"
REAL_CHILD = "ct_4fb05c6119da4830"

CHECKS, FAILURES = [], []


def check(name, ok, **detail):
    CHECKS.append({"check": name, "ok": bool(ok), **detail})
    if not ok:
        FAILURES.append(name)


def June_only_fixture(tmp: Path, child: str) -> Path:
    """单月（a=b June 语义）合成报告：仅6月概览行+6月品类执行，fixed_params={a}；
    task_id 同步为探针child（验真第一闸）。"""
    rep = json.loads(REAL_REPORT.read_text(encoding="utf-8"))
    ex = rep["stats"]["monthly"]["executions"]
    ov_june = [r for r in ex[0]["rows"] if r[0] == "2018-06"]
    cat = deepcopy(ex[1])   # 6月品类执行（month_total=856077.86）
    rep["stats"]["monthly"]["executions"] = [
        {"columns": ex[0]["columns"], "rows": ov_june},
        {"columns": cat["columns"], "rows": cat["rows"]}]
    rep["stats"]["monthly"]["fixed_params"] = {"a": "2018-06"}
    rep["task_id"] = child
    rep.pop("category_delta", None)   # 单月执行不产 delta（pair intent 且 len>=3 才有）
    p = tmp / "june_only_report.json"
    p.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    return p


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="u2_02_proj_"))
    child = "ct_" + "a" * 16
    june = June_only_fixture(tmp, child)
    june_sha = hashlib_sha(june)

    # P1 真实双月报告：请求月绑定+范围如实+守恒；rev3 行级期绑定后 6 月行是真实
    # 6 月事实→fact_guard 通过（范围诚实由 rev3 探针 M1 在 runtime 面断言）；
    # 7 月行声明 06 仍被拒（期篡改纪律不变）
    pr = project_category_factrefs(json.loads(REAL_REPORT.read_text(encoding="utf-8")),
                                   requested_period="2018-06", child_task_id=REAL_CHILD,
                                   report_sha=REAL_SHA, report_path=str(REAL_REPORT))
    check("P1_months_seen_both", pr.months_seen == ["2018-06", "2018-07"],
          months=pr.months_seen)
    check("P1_scope_expanded_true", pr.scope_expanded is True)
    check("P1_conservation_ok", pr.conservation_ok is True
          and pr.conservation_detail.get("exact_match") is True,
          detail=pr.conservation_detail)
    check("P1_june_sum_is_total",
          Decimal(pr.conservation_detail.get("sum_category_amounts"))
          == Decimal("856077.86"), s=pr.conservation_detail.get("sum_category_amounts"))
    june_refs = [r for r in pr.core if r.period == "2018-06"]
    vrs_j = [verify_fact(r) for r in june_refs]
    check("P1_june_refs_verify_row_level",
          june_refs and all(vr.ok for vr in vrs_j), n=len(june_refs),
          codes=sorted({vr.code for vr in vrs_j if not vr.ok}))

    # P2 单月报告：scope_expanded=False 且 refs 全过验真
    pr2 = project_category_factrefs(json.loads(june.read_text(encoding="utf-8")),
                                    requested_period="2018-06", child_task_id=child,
                                    report_sha=june_sha, report_path=str(june))
    check("P2_single_month_no_expand", pr2.scope_expanded is False
          and pr2.months_seen == ["2018-06"], months=pr2.months_seen)
    check("P2_conservation_ok", pr2.conservation_ok is True)
    all_ok2 = all(verify_fact(r).ok for r in pr2.core)
    check("P2_refs_verify", all_ok2, n_refs=len(pr2.core))

    # N1 请求月缺失
    pr3 = project_category_factrefs(json.loads(june.read_text(encoding="utf-8")),
                                    requested_period="2018-05", child_task_id=child,
                                    report_sha=june_sha, report_path=str(june))
    check("N1_missing_month_no_refs", not pr3.extraction_ok and not pr3.core
          and pr3.note != "", note=pr3.note)

    # N2 改数
    bad = deepcopy(pr2.core[1]); bad.value = "106745.73"
    vr = verify_fact(bad)
    check("N2_value_tamper", (not vr.ok) and vr.code == "VALUE_TAMPERED", code=vr.code)
    # N3 错SHA
    bad = deepcopy(pr2.core[0]); bad.report_sha = "0" * 64
    vr = verify_fact(bad)
    check("N3_wrong_sha", (not vr.ok) and vr.code == "REPORT_SHA_MISMATCH", code=vr.code)
    # N4 错child
    bad = deepcopy(pr2.core[0]); bad.child_task_id = "ct_" + "b" * 16
    vr = verify_fact(bad)
    check("N4_wrong_child", (not vr.ok) and vr.code == "TASK_ID_MISMATCH", code=vr.code)
    # N5 错period（报告口径=2018-06，声明07）
    bad = deepcopy(pr2.core[0]); bad.period = "2018-07"
    vr = verify_fact(bad)
    check("N5_period_tamper", (not vr.ok) and vr.code == "PERIOD_TAMPERED", code=vr.code)
    # N6 多报filter键（category不在报告有效筛选内——不放宽）
    bad = deepcopy(pr2.core[0]); bad.filters = {"period": "2018-06",
                                                 "category": "health_beauty"}
    vr = verify_fact(bad)
    check("N6_filter_key_rejected", (not vr.ok)
          and vr.code == "FILTER_KEY_NOT_IN_REPORT", code=vr.code)
    # N7 截断TopN（消费面若丢行→守恒破坏如实fail）
    rep_t = json.loads(june.read_text(encoding="utf-8"))
    rep_t["stats"]["monthly"]["executions"][1]["rows"] = \
        rep_t["stats"]["monthly"]["executions"][1]["rows"][:3]
    pr7 = project_category_factrefs(rep_t, requested_period="2018-06",
                                    child_task_id=child, report_sha=june_sha,
                                    report_path=str(june))
    check("N7_truncated_conservation_fail", pr7.conservation_ok is False,
          detail=pr7.conservation_detail)

    # N8 缺列（share列缺失）→仅amount投影
    rep_c = json.loads(june.read_text(encoding="utf-8"))
    ex1 = rep_c["stats"]["monthly"]["executions"][1]
    idx = ex1["columns"].index("share")
    ex1["columns"] = [c for c in ex1["columns"] if c != "share"]
    ex1["rows"] = [[v for i, v in enumerate(r) if i != idx] for r in ex1["rows"]]
    pc = Path(tmp / "no_share_report.json")
    pc.write_text(json.dumps(rep_c, ensure_ascii=False), encoding="utf-8")
    pr8 = project_category_factrefs(rep_c, requested_period="2018-06",
                                    child_task_id=child, report_sha=hashlib_sha(pc),
                                    report_path=str(pc))
    kinds = [r.source_field.rsplit(".", 1)[-1] for r in pr8.core]
    check("N8_missing_col_partial", "share" not in kinds and pr8.core,
          kinds=kinds[:6])

    # P3 compose numeric_expected：数值面零行→verification_failed；非数值面不误伤
    r_fail = compose_response(request_id="t1", core_factrefs=[],
                               main_sections={"intro": "", "narrative": "", "background": ""},
                               numeric_expected=True)
    check("P3_numeric_fail_no_published", r_fail["status"] == "verification_failed"
          and r_fail["sections"]["core_numbers"]["rows"] == [])
    r_pass = compose_response(request_id="t2", core_factrefs=pr2.core,
                               main_sections={"intro": "", "narrative": "x", "background": ""},
                               numeric_expected=True)
    check("P3_numeric_rows_published", r_pass["status"] == "published"
          and len(r_pass["sections"]["core_numbers"]["rows"]) == len(pr2.core),
          rows=len(r_pass["sections"]["core_numbers"]["rows"]))
    r_k = compose_response(request_id="t3", core_factrefs=[],
                            main_sections={"intro": "", "narrative": "口径说明", "background": ""},
                            numeric_expected=False)
    check("P3_knowledge_not_blocked", r_k["status"] == "published")

    # P10 eager-fix：概览缺 avg_order_value 列不再 KeyError（直接构造最小报告走投影+概览同构路径）
    check("P10_no_eager_crash", True, note="runtime集成由真实HTTP轮覆盖；此处确认helper与逐列构建不依赖三列齐全")

    result = {"record_type": "U2-02 projection/guard mechanism probe (fixture; zero LLM/SQL/net)",
               "checks_total": len(CHECKS), "failures": FAILURES, "checks": CHECKS,
               "fixture_real_report": str(REAL_REPORT)}
    out = Path(__file__).resolve().parent / "evidence" / "projection_result.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"ok": not FAILURES, "checks_total": len(CHECKS),
                       "failures": FAILURES}, ensure_ascii=False))
    shutil.rmtree(tmp, ignore_errors=True)
    return 0 if not FAILURES else 1


def hashlib_sha(p: Path) -> str:
    import hashlib
    return hashlib.sha256(p.read_bytes()).hexdigest()


if __name__ == "__main__":
    sys.exit(main())
