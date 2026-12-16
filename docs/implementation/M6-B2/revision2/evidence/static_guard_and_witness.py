# -*- coding: utf-8 -*-
"""M6-B2 revision2 static evidence (read-only; no DB): render every B1+B2 statement and run the existing guard;
dependency witnesses; scope/archive byte checks; read-only files (CLI, sales SQL, B1 tests, view SQL, r1 evidence) unchanged.
Writes ONLY into docs/implementation/M6-B2/revision2/evidence (UTF-8, no BOM)."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import analysis_surface as A  # noqa: E402
from sql_guard import SqlGuardError  # noqa: E402

OUT = REPO / "docs/implementation/M6-B2/revision2/evidence/static_guard_and_witness.json"
DB = "commerce_dw_cand_g514423729791"
CASES = {"rfm_segment": dict(start="2016-01-01", as_of="2018-12-01", lookback_days=365),
         "customer_cohort_retention": dict(cohort_start="2017-01-01", cohort_end="2017-04-01", as_of="2018-01-01", max_relative_month=12),
         "abc_product": dict(start="2016-01-01", as_of="2018-12-01"), "abc_category": dict(start="2016-01-01", as_of="2018-12-01"),
         "abc_seller": dict(start="2016-01-01", as_of="2018-12-01"),
         "logistics_compare": dict(start="2016-09-15", as_of="2018-01-01"),
         "anomaly_scan": dict(start="2016-09-01", as_of="2017-06-01", target_month="2017-05", metric="late_rate", baseline_months=3, k="3.0"),
         "sales_decomp": dict(start_a="2017-11-01", end_a="2018-01-01", start_b="2018-01-01", end_b="2018-03-01", as_of="2018-12-01")}
READ_ONLY = ["ops/analysis/run_analysis.py", "services/sql/analysis_sales_decomp.sql", "tests/test_analysis_surface.py", "tests/test_customer_analysis_tools.py",
             "services/sql/cand/m4_order_scope.sql", "services/sql/analysis_rfm.sql", "services/sql/analysis_customer_cohort.sql", "services/sql/analysis_abc_product.sql",
             "services/sql/analysis_abc_category.sql", "services/sql/analysis_abc_seller.sql", "docs/implementation/M6-B2/implementation/evidence_manifest.json",
             "docs/implementation/M6-B2/implementation/execution_report.json", "docs/implementation/M6-B2/independent_review_v1/review.json"]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def literals(tool, P):
    import datetime as dt
    D = dt.date.fromisoformat
    as_of = D(P["as_of"]); lit = {"as_of_ts": A._lit_ts(as_of), "as_of_date": A._lit_date(as_of)}
    if tool in ("rfm_segment", "logistics_compare"):
        st = D(P["start"]); eff = max(st, as_of - dt.timedelta(days=P["lookback_days"])) if P.get("lookback_days") else st
        lit.update(start_ts=A._lit_ts(st), eff_start_ts=A._lit_ts(eff)); lit["start_ts"] = A._lit_ts(st)
    elif tool == "customer_cohort_retention":
        lit.update(cohort_start=A._lit_date(D(P["cohort_start"])), cohort_end=A._lit_date(D(P["cohort_end"])), max_k=A._lit_int(P["max_relative_month"]))
    elif tool.startswith("abc"):
        lit.update(start_ts=A._lit_ts(D(P["start"])), unknown_sentinel=A._lit_str(A.ABC_KEY[tool][2]))
    elif tool == "anomaly_scan":
        t = dt.date(int(P["target_month"][:4]), int(P["target_month"][5:7]), 1)
        lit.update(start_ts=A._lit_ts(D(P["start"])), target_start_ts=A._lit_ts(t), target_end_ts=A._lit_ts(A._month_add(P["target_month"] + "-01", 1)))
    else:
        lit.update(start_a_ts=A._lit_ts(D(P["start_a"])), end_a_ts=A._lit_ts(D(P["end_a"])), start_b_ts=A._lit_ts(D(P["start_b"])), end_b_ts=A._lit_ts(D(P["end_b"])))
    return lit


def main() -> int:
    scope = json.loads((REPO / "docs/implementation/runtime/M6-B2_revision2_scope_and_ownership.json").read_text(encoding="utf-8"))
    W = scope["immutable_source_witnesses"]
    rep = {"stage": "M6-B2", "revision": 2, "artifact": "static_guard_and_witness", "producer_session": A.PRODUCER_SESSION, "actual_turn": 4,
           "allowed_objects": sorted(A.ALLOWED_OBJECTS), "tools": {"b1": list(A.B1_TOOLS), "b2": list(A.B2_TOOLS)},
           "rule_versions": {t: A.RULE_VERSION_BY_TOOL.get(t, A.RULE_VERSION) for t in A.TOOLS},
           "review_event_policy": A.REVIEW_EVENT_POLICY["version"], "anomaly_rule": A.ANOMALY_RULE["method"],
           "templates": {}, "dependency_witnesses": A._dependency_witnesses(), "read_only_files": {}, "counts": {}}
    n = {"b1": 0, "b2": 0}
    for tool, p in CASES.items():
        P = A.validate_params(tool, p); stmts, rel, tsha = A.load_template(tool); lit = literals(tool, P); res = {}
        for name, s in stmts.items():
            try:
                sql = A.render(s, db=DB, literals=lit); g = A.guard(sql, DB)
                res[name] = {"ok": True, "sha256": A._sha_text(sql), "referenced": g.referenced_views}
                n["b1" if tool in A.B1_TOOLS else "b2"] += 1
            except (SqlGuardError, A.SurfaceRefused) as e:
                res[name] = {"ok": False, "code": str(getattr(e, "code", e))}
        rep["templates"][tool] = {"path": rel, "sha256": tsha, "statements": res}
    rep["counts"] = {"b1_statements_guarded_ok": n["b1"], "b2_statements_guarded_ok": n["b2"]}
    for f in READ_ONLY:
        live = sha(REPO / f)
        rep["read_only_files"][f] = {"live": live, "scope_witness": W.get(f), "unchanged": (W.get(f) == live) if f in W else None}
    arch = scope["source_evolution_archive"]
    rep["scope"] = {"path": "docs/implementation/runtime/M6-B2_revision2_scope_and_ownership.json", "sha256": sha(REPO / "docs/implementation/runtime/M6-B2_revision2_scope_and_ownership.json"),
                    "archive": arch, "archive_sha256": sha(REPO / arch),
                    "failed_review_sha256_ok": sha(REPO / scope["failed_review"]) == scope["failed_review_sha256"],
                    "root_disposition_sha256_ok": sha(REPO / scope["root_disposition"]) == scope["root_disposition_sha256"],
                    "allowed_existing_files": scope["allowed_existing_files"], "new_files": scope["new_files"], "allowed_output_dirs": scope["allowed_output_dirs"]}
    am = json.loads((REPO / arch).read_text(encoding="utf-8"))["files"]
    rep["evolved_files_pre_r2_bytes"] = {f: {"archived_r1": am.get(f, {}).get("sha256"), "live_r2": sha(REPO / f)} for f in scope["allowed_existing_files"]}
    rep["all_ok"] = (all(v["ok"] for t in rep["templates"].values() for v in t["statements"].values())
                     and all(v["match"] for v in rep["dependency_witnesses"].values())
                     and all(v["unchanged"] in (True, None) for v in rep["read_only_files"].values())
                     and rep["scope"]["failed_review_sha256_ok"] and rep["scope"]["root_disposition_sha256_ok"])
    OUT.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"all_ok": rep["all_ok"], "counts": rep["counts"], "read_only_witnessed_unchanged": all(v["unchanged"] for v in rep["read_only_files"].values() if v["unchanged"] is not None)}, ensure_ascii=False))
    return 0 if rep["all_ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
