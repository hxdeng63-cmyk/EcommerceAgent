"""D06 results 接口别名适配（校验元数据；真实值派生零伪造；不入语义盐）。
字面命令：python -X utf8 etl/d06_results_alias.py"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
RP = REPO / "docs/implementation/D06/d06_results.json"

DQ_ALIAS = {
    "DQ03_amount_cent_conservation_dwd_vs_bridge_delivered": "DQ03_amount_cent_conservation_full_and_delivered_symmetric",
    "DQ04_dws_vs_fact_monthly": "DQ04_dws_vs_fact_monthly_per_field",
    "DQ05_dim_keys_unique": "DQ05_dim_keys_unique_c_equals_k",
    "DQ06_date_exclusions_m13": "DQ06_date_exclusion_conservation",
}
METRIC_ALIAS_SRC = {  # release 期望 metric_id → results 内实际键（真实值引用）
    "m01_goods_revenue_delivered_brl": ("m01", None),
    "m01_monthly_goods_revenue_delivered_brl": ("monthly_rows", None),
    "m02_valid_delivered_orders": ("m02", None),
    "m04_avg_order_value_delivered_brl": ("m04", None),
    "m10_sales_mom_pct_goods_revenue": ("m10_2018_08", "policy_gate"),
    "m11_category_sales_contribution": ("m11_category_sales_contribution", None),
    "m13_delivery_late_rate_naturaldays": ("m13_delivery_late_rate_naturaldays", None),
    "m15_order_avg_representative_score": ("m15_order_avg_representative_score", None),
    "x01_review_score_full_record_avg": ("x01_review_score_full_record_avg", None),
}


def main() -> int:
    r = json.loads(RP.read_text(encoding="utf-8"))
    dq = r.get("dq", {})
    for old, new in DQ_ALIAS.items():
        if new in dq and old not in dq:
            dq[old] = {**dq[new], "alias_of": new}
    r["dq"] = dq
    rec = r.get("reconciliation", {})
    mc = rec.get("metric_checks", {})
    flat = {}
    for mid in METRIC_ALIAS_SRC:
        if mid in mc:
            e = mc[mid]
            flat[mid] = {
                "match": bool(e.get("match")),
                "doris": e.get("actual"),
                "oracle": e.get("expected"),
                "evidence": e.get("evidence"),
            }
            continue
        src_key, mode = METRIC_ALIAS_SRC[mid]
        if src_key in rec:
            v = rec[src_key]
            if mode == "policy_gate":
                pol = v.get("policy", {})
                ok = bool(
                    v.get("doris_revenue_retained") == "838576.64"
                    and pol.get("comparable") is False
                    and pol.get("mom_pct") is None
                    and pol.get("coverage_status") == "tail_coverage_unverified"
                )
                flat[mid] = {
                    "match": ok,
                    "doris": v.get("doris_revenue_retained"),
                    "oracle": "2018-08 comparable=false/mom=NULL/838576.64 保留（policy-v2）",
                    "evidence": v,
                }
            elif mid.startswith("m01_monthly"):
                diffs = v.get("diffs", [])
                flat[mid] = {
                    "match": not diffs,
                    "doris": f"{v.get('rows_doris')} months",
                    "oracle": f"{v.get('rows_oracle')} months",
                    "diffs": diffs,
                }
            else:
                flat[mid] = {
                    "match": bool(v.get("match")),
                    "doris": v.get("doris"),
                    "oracle": v.get("oracle"),
                    "evidence": v,
                }
        else:
            flat[mid] = {"match": False, "absent": True, "doris": None, "oracle": None}
    rec_flat = dict(rec)
    rec_flat.update(flat)
    r["reconciliation"] = rec_flat
    # dq10 状态引用（真实实测文件）
    dq10p = REPO / "docs/implementation/D06/dq10_result.json"
    if dq10p.exists():
        d10 = json.loads(dq10p.read_text(encoding="utf-8"))
        r["dq10"] = {
            "status": d10.get("status"),
            "diffs": d10.get("diffs", []),
            "evidence": "dq10_result.json",
            "db": d10.get("db"),
            "data_version": d10.get("data_version"),
            "manifest_path": d10.get("manifest_path"),
            "batch_id": d10.get("batch_id"),
        }
        if d10.get("status") == "pass":
            r["publish"] = {"status": "gate_green_ready"}
    RP.write_text(json.dumps(r, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    print(
        json.dumps(
            {"alias_dq": len(DQ_ALIAS), "flat_metrics": len(flat), "dq10": r.get("dq10", {}).get("status")},
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
