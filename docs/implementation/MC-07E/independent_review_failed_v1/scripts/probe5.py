# -*- coding: utf-8 -*-
"""Probe 5: numeric accuracy/conservation of REAL reports (M18 4 rows, M19 8 themes, M19 coverage, M02) —
Decimal conservation + envelope/SQL provenance inspection. Read-only."""
import json, sys
from decimal import Decimal
from pathlib import Path
base = Path(sys.argv[1]); out = {}
reps = {}
for rp in sorted(base.glob("rt4/conversations/*/tasks/*/report.json")):
    r = json.loads(rp.read_text(encoding="utf-8")); ms = r.get("metric_surface") or {}
    key = ms.get("metric_code") + ("/cov" if (ms.get("params") or {}).get("measure") == "coverage" else "")
    reps[key] = r
D = lambda x: Decimal(str(x))
if "M18" in reps:
    ms = reps["M18"]["metric_surface"]; rows = ms["rows"]
    s_val = sum(D(r_["value"]) for r_ in rows); s_num = sum(D(r_["numerator_amount"]) for r_ in rows)
    den = {str(r_["denominator_amount"]) for r_ in rows}
    out["M18"] = {"rows": len(rows), "payment_types": [r_["payment_type"] for r_ in rows], "sum_value": str(s_val), "sum_numerator_amount": str(s_num),
                  "denominators": sorted(den), "denominator_conserved": len(den) == 1 and s_num == D(den.pop()),
                  "per_row_ratio_ok": all(abs(D(r_["numerator_amount"]) / D(r_["denominator_amount"]) - D(r_["value"])) < Decimal("1e-12") for r_ in rows),
                  "window": ms.get("window"), "envelope_window": (ms.get("raw_query20_envelope") or {}).get("window"), "plan_window": (ms.get("plan") or {}).get("window")}
if "M19" in reps:
    ms = reps["M19"]["metric_surface"]; rows = ms["rows"]
    s_ratio = sum(D(r_["ratio"]) for r_ in rows); s_cnt = sum(D(r_["cnt"]) for r_ in rows)
    out["M19"] = {"rows": len(rows), "themes": [r_["theme"] for r_ in rows], "sum_ratio": str(s_ratio), "sum_cnt": str(s_cnt),
                  "denominators": sorted({str(r_["denominator"]) for r_ in rows}), "cnt_eq_numerator": all(r_["cnt"] == r_["numerator"] for r_ in rows),
                  "per_row_ratio_ok": all(abs(D(r_["numerator"]) / D(r_["denominator"]) - D(r_["ratio"])) < Decimal("1e-15") for r_ in rows),
                  "sum_cnt_eq_denominator": s_cnt == D(rows[0]["denominator"]), "window": ms.get("window")}
if "M19/cov" in reps:
    c = reps["M19/cov"]["metric_surface"]["coverage"]
    out["M19cov"] = {**c, "coverage_consistent": abs(D(c["labelled"]) / D(c["eligible"]) - D(c["coverage"])) < Decimal("1e-15"),
                     "labelled_eq_M19_denominator": ("M19" in reps and c["labelled"] == reps["M19"]["metric_surface"]["rows"][0]["denominator"])}
if "M02" in reps:
    ms = reps["M02"]["metric_surface"]; r0 = ms["rows"][0]
    out["M02"] = {"value": r0["value"], "orders": r0["orders"], "revenue": r0["revenue"], "numerator": r0["numerator"], "denominator": r0["denominator"],
                  "null_denominator_honest": r0["denominator"] is None, "value_eq_orders_eq_numerator": r0["value"] == r0["orders"] == r0["numerator"],
                  "window": ms.get("window"), "sql_sha256": ms.get("sql_sha256")}
    env = ms.get("raw_query20_envelope") or {}
    out["M02"]["envelope_keys"] = sorted(env.keys())
    out["M02"]["envelope_sql_present"] = any(k in env for k in ("sql", "query", "sql_text"))
    out["M02"]["provenance_keys"] = sorted((ms.get("provenance") or {}).keys())
print(json.dumps(out, ensure_ascii=False, indent=2, default=str))
Path(sys.argv[2]).write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
