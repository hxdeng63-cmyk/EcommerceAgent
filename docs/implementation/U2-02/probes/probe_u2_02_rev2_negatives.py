# -*- coding: utf-8 -*-
"""U2-02 rev2 反例探针：镜像C独立反例四项+扩展（fixture=最终套件真实报告只读）。

X1 category换名→CATEGORY_TAMPERED；X2 amount声明ratio→UNIT_TAMPERED（列绑定）；
X3 share声明BRL→UNIT_TAMPERED（列绑定）；X4 share分数贴%→UNIT_TAMPERED（×100纪律）；
X5 m11缺category→CATEGORY_TAMPERED；X6 非品类行贴category→CATEGORY_TAMPERED；
X7 错列locator→WRONG_SOURCE_FIELD/VALUE_TAMPERED；
L1 合法amount+BRL/L2 share+share/L3 share+ratio/L4 share×100+% 全过；
P 全部clean refs仍过（C原clean_amount/clean_share对照）；旧20项投影探针回归另跑。
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
from copy import deepcopy
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
for _p in (str(REPO / "services"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from unified_fact_guard import FactRef, verify_fact  # noqa: E402
from unified_report_projection import project_category_factrefs  # noqa: E402

REAL_REPORT = Path(REPO / "output/unified/u2_ce03_20261210T165200/conversations")
CHECKS, FAILURES = [], []


def check(name, ok, **detail):
    CHECKS.append({"check": name, "ok": bool(ok), **detail})
    if not ok:
        FAILURES.append(name)


def find_final_report() -> tuple[Path, str, str, dict]:
    root = REAL_REPORT
    convs = sorted(root.glob("conv_*"))
    for c in convs:
        for rp in sorted((c / "tasks").glob("ct_*/report.json")):
            rep = json.loads(rp.read_text(encoding="utf-8"))
            sm = rep.get("stats", {}).get("monthly", {})
            if any({"category", "amount"} <= set(e.get("columns") or [])
                    for e in sm.get("executions") or []):
                import hashlib
                return rp, hashlib.sha256(rp.read_bytes()).hexdigest(), \
                    str(rep.get("task_id")), rep
    raise SystemExit("final-suite category report not found")


def ref_for(rep_rows_ref, *, metric, value, unit, period, category="", tail_field="amount",
            exec_idx=1, row_idx=0, child, sha, path):
    return FactRef(metric_id=metric, value=value, unit=unit, period=period,
                   filters={"period": period},
                   source_field=f"stats.monthly.executions[{exec_idx}].rows[{row_idx}].{tail_field}",
                   child_task_id=child, report_sha=sha, report_path=path,
                   category=category)


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="u2_02_rev2_"))
    rp, sha, child, rep = find_final_report()
    sm = rep["stats"]["monthly"]["executions"]
    cat_exec = next(e for e in sm if {"category", "amount", "share"} <= set(e["columns"]))
    cols = cat_exec["columns"]
    rows = [dict(zip(cols, r)) for r in cat_exec["rows"]]
    r0 = rows[0]
    period = "2018-06"
    amt = f"{float(r0['amount']):.2f}"
    share_dp4 = str(Decimal2(str(r0["share"])))
    share_pct = str((float(r0["share"]) * 100).__format__(".4f"))

    base_amount = ref_for(None, metric="m11_category_sales_contribution", value=amt,
                           unit="BRL", period=period, category=str(r0["category"]),
                           tail_field="amount", child=child, sha=sha, path=str(rp))
    base_share = ref_for(None, metric="m11_category_sales_contribution", value=share_dp4,
                          unit="share", period=period, category=str(r0["category"]),
                          tail_field="share", child=child, sha=sha, path=str(rp))

    v = verify_fact(base_amount)
    check("L1_amount_brl_ok", v.ok, code=v.code)
    v = verify_fact(base_share)
    check("L2_share_share_ok", v.ok, code=v.code)
    v = verify_fact(deepcopy(base_share) | {} if False else FactRef(
        **{**base_share.__dict__, "unit": "ratio"}))
    check("L3_share_ratio_ok", v.ok, code=v.code)
    v = verify_fact(FactRef(**{**base_share.__dict__, "unit": "%", "value": share_pct,
                                "display": "pct"}))
    check("L4_share_pct_x100_ok", v.ok, code=v.code)

    # X1 category换名
    bad = FactRef(**{**base_amount.__dict__, "category": "health_care"})
    v = verify_fact(bad)
    check("X1_category_swap_rejected", (not v.ok) and v.code == "CATEGORY_TAMPERED",
          code=v.code, detail=v.detail[:120])
    # X2 amount声明ratio
    bad = FactRef(**{**base_amount.__dict__, "unit": "ratio"})
    v = verify_fact(bad)
    check("X2_amount_ratio_rejected", (not v.ok) and v.code == "UNIT_TAMPERED",
          code=v.code, detail=v.detail[:120])
    # X3 share声明BRL
    bad = FactRef(**{**base_share.__dict__, "unit": "BRL"})
    v = verify_fact(bad)
    check("X3_share_brl_rejected", (not v.ok) and v.code == "UNIT_TAMPERED",
          code=v.code, detail=v.detail[:120])
    # X4 share分数贴%（无×100）
    bad = FactRef(**{**base_share.__dict__, "unit": "%"})
    v = verify_fact(bad)
    check("X4_fraction_pct_rejected", (not v.ok) and v.code == "UNIT_TAMPERED",
          code=v.code, detail=v.detail[:120])
    # X5 m11缺category
    bad = FactRef(**{**base_amount.__dict__, "category": ""})
    v = verify_fact(bad)
    check("X5_missing_category_rejected", (not v.ok) and v.code == "CATEGORY_TAMPERED",
          code=v.code, detail=v.detail[:120])
    # X6 非品类行贴category（overview revenue行）
    bad = ref_for(None, metric="m01_monthly_goods_revenue_delivered_brl", value="856077.86",
                   unit="BRL", period=period, category="health_beauty",
                   tail_field="revenue", exec_idx=0, row_idx=0, child=child, sha=sha,
                   path=str(rp))
    v = verify_fact(bad)
    check("X6_overview_with_category_rejected", (not v.ok)
          and v.code == "CATEGORY_TAMPERED", code=v.code, detail=v.detail[:120])
    # X7 错列locator（品类行avg_order_value不存在）
    bad = ref_for(None, metric="m11_category_sales_contribution", value=amt, unit="BRL",
                   period=period, category=str(r0["category"]), tail_field="avg_order_value",
                   child=child, sha=sha, path=str(rp))
    v = verify_fact(bad)
    check("X7_wrong_column_rejected", (not v.ok)
          and v.code in ("WRONG_SOURCE_FIELD", "VALUE_TAMPERED"), code=v.code)
    # P clean对照（C原两项）
    v = verify_fact(base_amount)
    check("P_clean_amount_ok", v.ok, code=v.code)
    v = verify_fact(base_share)
    check("P_clean_share_ok", v.ok, code=v.code)
    # P 投影产物全过（真实端到端refs）
    pr = project_category_factrefs(rep, requested_period="2018-06", child_task_id=child,
                                    report_sha=sha, report_path=str(rp))
    bad_proj = [r.source_field for r in pr.core if not verify_fact(r).ok]
    check("P_projection_refs_all_verify", pr.extraction_ok and not bad_proj,
          n_refs=len(pr.core), bad=bad_proj[:5])
    check("P_conservation_exact", pr.conservation_ok is True
          and pr.conservation_detail.get("exact_match") is True)

    result = {"record_type": "U2-02 rev2 counterexample probe (mirrors reviewer U2-02-R1-B1)",
               "fixture": {"report": str(rp), "sha256": sha, "child_task_id": child,
                            "row0_category": str(r0["category"]), "amount": amt,
                            "share_dp4": share_dp4, "share_pct": share_pct},
               "checks_total": len(CHECKS), "failures": FAILURES, "checks": CHECKS}
    out = Path(__file__).resolve().parent / "evidence" / "rev2_counterexamples_result.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"ok": not FAILURES, "checks_total": len(CHECKS),
                       "failures": FAILURES}, ensure_ascii=False))
    shutil.rmtree(tmp, ignore_errors=True)
    return 0 if not FAILURES else 1


def Decimal2(s):
    from decimal import Decimal
    return Decimal(s).quantize(Decimal("0.0001"))


if __name__ == "__main__":
    sys.exit(main())
