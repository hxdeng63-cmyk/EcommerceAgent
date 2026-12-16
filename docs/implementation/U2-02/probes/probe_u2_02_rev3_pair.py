# -*- coding: utf-8 -*-
"""U2-02 rev3 纯文件回归探针（零LLM/SQL/网络；root观察同法复现+全部正负控）。

M1 回放MT01 T1（旧ctx explicit=05、原formal不可变report 05/06）：
   05事实refs过fact_guard（period basis=catalog_exec_order）；scope_expanded=true；
   guard诚实降级partial_failure（SCOPE_EXPANDED可用性条目；05行可见不滤）
M2 回放MT01 T2（ctx=[06,07]、report 06/07）：published；overview逐行ym=06/07各贴
   正确期；品类两块按目录序=06/07；全refs验真；无scope降级
N1 06行声明07→PERIOD_TAMPERED；N2 05行声明06→PERIOD_TAMPERED；
N3 overview 05行贴06→PERIOD_TAMPERED（旧行级缺陷负控）；
C1 context裸月补全（new_baseline）/C2 无年份不猜/C3 单月不变/C4 2019锚年/C5 MT05澄清不受影响
P1 rev2四反例仍拒/P2 合法单位全过/P3 CE03单月报告published不变
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
from copy import deepcopy
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
for _p in (str(REPO / "services"), str(REPO / "agent"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from unified_fact_guard import FactRef, verify_fact  # noqa: E402
from unified_report_projection import project_category_factrefs  # noqa: E402
from unified_runtime import UnifiedRuntime  # noqa: E402
import agent.unified.context as cx  # noqa: E402

MT01 = Path(REPO / "evaluation/unified/results/formal_20261210T124049/case_U1B-MT-01.json")
CE03RUN1 = Path(REPO / "output/unified/u2_ce03_r2_20261210T170600/ce03_run1.json")

CHECKS, FAILURES = [], []


def check(name, ok, **detail):
    CHECKS.append({"check": name, "ok": bool(ok), **detail})
    if not ok:
        FAILURES.append(name)


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="u2_02_rev3_"))
    case = json.loads(MT01.read_text(encoding="utf-8"))
    t1 = case["turns"][0]["response"]
    t2 = case["turns"][1]["response"]

    # ---- M1：MT01 T1 回放（root同法：__new__ runtime + 原response/不可变report） ----
    rt = UnifiedRuntime.__new__(UnifiedRuntime)
    out1 = deepcopy(t1)
    # 会话面扁平键已含 result_ref/report_sha256/task_id（root观察确认）
    g1 = rt._with_guard(out1, "conv_replay_t1")
    proj1 = out1.get("category_projection") or {}
    check("M1_scope_expanded_honest", proj1.get("scope_expanded") is True
          and proj1.get("months_seen") == ["2018-05", "2018-06"],
          proj={k: proj1.get(k) for k in ("months_seen", "requested_period")})
    check("M1_partial_failure_not_published", (g1.get("guard") or {}).get("status") == "partial_failure",
          status=(g1.get("guard") or {}).get("status"))
    codes = [u.get("status_code") for u in (g1.get("guard") or {}).get("unavailable") or []]
    check("M1_scope_reason_visible", "SCOPE_EXPANDED" in codes, codes=codes)
    check("M1_may05_refs_verified", (g1.get("guard") or {}).get("numbers_rows", 0) >= 3
          and all(r.get("verification_ok") for r in (g1.get("guard") or {}).get("core_numbers") or []),
          rows=(g1.get("guard") or {}).get("numbers_rows"))
    may_rows = [r for r in (g1.get("guard") or {}).get("core_numbers") or []
                if r.get("period") == "2018-05"]
    check("M1_may05_rows_present", len(may_rows) >= 3,
          n=len(may_rows), sample=[(r.get("metric_id"), r.get("value")) for r in may_rows[:2]])
    # 直接fact_guard面：05品类ref（catalog序第一块）过
    rep1 = json.loads(Path(t1["result_ref"]).read_text(encoding="utf-8"))
    pr1 = project_category_factrefs(rep1, requested_period="2018-05",
                                     child_task_id=str(t1.get("task_id")),
                                     report_sha=str(t1.get("report_sha256") or ""),
                                     report_path=str(t1["result_ref"]))
    v05 = [verify_fact(r) for r in pr1.core]
    check("M1_guard_may_refs_ok", pr1.core and all(v.ok for v in v05),
          n=len(pr1.core), bad=[x.code for x in v05 if not x.ok][:4])

    # ---- M2：MT01 T2 回放（[06,07]） ----
    out2 = deepcopy(t2)
    g2 = rt._with_guard(out2, "conv_replay_t2")
    proj2 = out2.get("category_projection") or {}
    check("M2_published_no_scope_fail", (g2.get("guard") or {}).get("status") == "published"
          and proj2.get("scope_expanded") is False,
          status=(g2.get("guard") or {}).get("status"), expanded=proj2.get("scope_expanded"))
    rows2 = (g2.get("guard") or {}).get("core_numbers") or []
    periods = sorted({r.get("period") for r in rows2})
    check("M2_periods_0607", periods == ["2018-06", "2018-07"], periods=periods)
    rev06 = [r for r in rows2 if r.get("source_field", "").endswith("rows[0].revenue")
             and r.get("period") == "2018-06"]
    rev07 = [r for r in rows2 if r.get("source_field", "").endswith("rows[1].revenue")
             and r.get("period") == "2018-07"]
    check("M2_overview_rows_labeled_by_own_ym", bool(rev06) and bool(rev07),
          rev06=len(rev06), rev07=len(rev07))
    check("M2_all_verified", all(r.get("verification_ok") for r in rows2)
          and len(rows2) >= 6, rows=len(rows2))
    # 品类块按目录序：第一块=06（health_beauty 106745.72）、第二块=07（health_beauty 103524.22）
    hb = [r for r in rows2 if r.get("category") == "health_beauty"
          and r.get("unit") == "BRL"]
    check("M2_category_blocks_in_order",
          any(r.get("value") == "106745.72" and r.get("period") == "2018-06" for r in hb)
          and any(r.get("value") == "103524.22" and r.get("period") == "2018-07" for r in hb),
          hb=[(r.get("value"), r.get("period")) for r in hb[:6]])

    # ---- N1/N2/N3 期标签负控（直接fact_guard面） ----
    cat_exec_idx = 1   # T1报告exec1=05块
    ref_ok = FactRef(metric_id="m11_category_sales_contribution",
                     value="119364.98", unit="BRL", period="2018-05",
                     filters={"period": "2018-05"},
                     source_field=f"stats.monthly.executions[{cat_exec_idx}].rows[0].amount",
                     child_task_id=str(t1.get("task_id")),
                     report_sha=str(t1.get("report_sha256") or ""),
                     report_path=str(t1["result_ref"]), category="watches_gifts")
    v = verify_fact(ref_ok)
    check("P_may_ref_passes", v.ok, code=v.code, detail=v.detail[:120])
    bad = FactRef(**{**ref_ok.__dict__, "period": "2018-06", "filters": {"period": "2018-06"}})
    v = verify_fact(bad)
    check("N1_may_row_declared_june_rejected", (not v.ok) and v.code == "PERIOD_TAMPERED",
          code=v.code, detail=v.detail[:150])
    ref_june_row = FactRef(metric_id="m11_category_sales_contribution",
                            value="106745.72", unit="BRL", period="2018-06",
                            filters={"period": "2018-06"},
                            source_field="stats.monthly.executions[2].rows[0].amount",
                            child_task_id=str(t1.get("task_id")),
                            report_sha=str(t1.get("report_sha256") or ""),
                            report_path=str(t1["result_ref"]), category="health_beauty")
    v = verify_fact(ref_june_row)
    check("P_june_row_passes", v.ok, code=v.code)
    bad = FactRef(**{**ref_june_row.__dict__, "period": "2018-05",
                      "filters": {"period": "2018-05"}})
    v = verify_fact(bad)
    check("N2_june_row_declared_may_rejected", (not v.ok) and v.code == "PERIOD_TAMPERED",
          code=v.code)
    # N3 overview 05行贴06（旧行级缺陷复现必须拒绝）
    bad_ov = FactRef(metric_id="m01_monthly_goods_revenue_delivered_brl",
                      value="977544.69", unit="BRL", period="2018-06",
                      filters={"period": "2018-06"},
                      source_field="stats.monthly.executions[0].rows[0].revenue",
                      child_task_id=str(t1.get("task_id")),
                      report_sha=str(t1.get("report_sha256") or ""),
                      report_path=str(t1["result_ref"]))
    v = verify_fact(bad_ov)
    check("N3_overview_row_ym_binding_rejects", (not v.ok) and v.code == "PERIOD_TAMPERED",
          code=v.code, detail=v.detail[:150])
    ok_ov = FactRef(**{**bad_ov.__dict__, "period": "2018-05",
                        "filters": {"period": "2018-05"}})
    v = verify_fact(ok_ov)
    check("P_overview_row_correct_period_passes", v.ok, code=v.code)

    # ---- C1..C5 context 面 ----
    tc = cx.resolve_turn([], "比较2018年5月与6月商品金额和环比")
    check("C1_bare_month_pair_completed", tc.explicit_filters.get("period")
          == ["2018-05", "2018-06"], got=tc.explicit_filters)
    tc = cx.resolve_turn([], "比较一下5月和6月的销售额")
    check("C2_no_year_no_guess", "period" not in tc.explicit_filters,
          got=tc.explicit_filters)
    tc = cx.resolve_turn([], "2018年6月的订单差评率是多少？")
    check("C3_single_month_unchanged", tc.explicit_filters.get("period") == "2018-06")
    tc = cx.resolve_turn([], "2019年1月与2月对比")
    check("C4_year_anchored_2019", tc.explicit_filters.get("period")
          == ["2019-01", "2019-02"], got=tc.explicit_filters)
    tc = cx.resolve_turn([], "看一下订单差评率的近况。")
    check("C5_mt05_clarify_untouched", tc.clarify_pending and tc.detail.get("rule")
          == "clarify_needed_no_month", rule=tc.detail.get("rule"))

    # ---- P1/P2 rev2 反例仍拒（复用B14探针断言面：抽两项核心） ----
    ce = json.loads(CE03RUN1.read_text(encoding="utf-8"))
    t = ce["turns"][0]["response"]
    rp = Path(t["result_ref"])
    rep_ce = json.loads(rp.read_text(encoding="utf-8"))
    exs = rep_ce["stats"]["monthly"]["executions"]
    cat_e = next(i for i, e in enumerate(exs)
                 if {"category", "amount", "share"} <= set(e.get("columns") or []))
    cols = exs[cat_e]["columns"]
    rd0 = dict(zip(cols, exs[cat_e]["rows"][0]))
    sha_ce = str(t.get("report_sha256") or "")
    amt_ref = FactRef(metric_id="m11_category_sales_contribution",
                       value=f"{float(rd0['amount']):.2f}", unit="BRL", period="2018-06",
                       filters={"period": "2018-06"},
                       source_field=f"stats.monthly.executions[{cat_e}].rows[0].amount",
                       child_task_id=str(t.get("task_id")), report_sha=sha_ce,
                       report_path=str(rp), category=str(rd0["category"]))
    v = verify_fact(amt_ref)
    check("P_ce03_amount_brl_passes", v.ok, code=v.code)
    bad = FactRef(**{**amt_ref.__dict__, "category": "health_care"})
    v = verify_fact(bad)
    check("P1_category_swap_still_rejected", (not v.ok) and v.code == "CATEGORY_TAMPERED",
          code=v.code)
    bad = FactRef(**{**amt_ref.__dict__, "unit": "ratio"})
    v = verify_fact(bad)
    check("P2_amount_ratio_still_rejected", (not v.ok) and v.code == "UNIT_TAMPERED",
          code=v.code)

    result = {"record_type": "U2-02 rev3 pure-file regression (zero LLM/SQL/net; root replay method)",
               "fixture": {"mt01_case": str(MT01), "ce03_run1": str(CE03RUN1)},
               "checks_total": len(CHECKS), "failures": FAILURES, "checks": CHECKS}
    out = Path(__file__).resolve().parent / "evidence" / "rev3_pair_regression_result.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"ok": not FAILURES, "checks_total": len(CHECKS),
                       "failures": FAILURES}, ensure_ascii=False))
    shutil.rmtree(tmp, ignore_errors=True)
    return 0 if not FAILURES else 1


if __name__ == "__main__":
    sys.exit(main())
