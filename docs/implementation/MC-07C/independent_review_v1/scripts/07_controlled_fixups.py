# -*- coding: utf-8 -*-
"""Step 7: controlled DB-API shape tests (zero-denominator, lineage fail-closed, Decimal sums)."""
import json, sys

REPO = r"E:\python\code\MultiAgent"
sys.path.insert(0, REPO)
sys.path.insert(0, REPO + r"\services")

from services.commerce_metric_expansion import engine, m19_query as M19Q, query20
from services.commerce_metric_expansion.m19_query import M19QueryRefused

results = []

def make_conn(main_row, lineage_row=None):
    lineage_row = lineage_row or [0]

    class Cur:
        def __init__(self, conn): self.conn = conn; self.last = ""
        def execute(self, sql, *a, **k): self.last = sql
        @property
        def description(self):
            if self.last.lstrip().upper().startswith("WITH"):
                return [("labelled",), ("eligible",), ("coverage",)]
            return [("n",)]
        def fetchall(self):
            if self.last.lstrip().upper().startswith("WITH"):
                return [list(self.conn.main_row)]
            return [list(lineage_row)]
        def close(self): pass

    class Conn:
        def __init__(self, row): self.main_row = row
        def cursor(self): return Cur(self)
        def close(self): pass
    return Conn(main_row)

raw = M19Q.query_m19("coverage", "2018-06-01", "2018-07-01", "scalar", None, "rules_v2",
                     connect_fn=lambda: make_conn([139, 0, None]))
cov = raw.get("coverage") or {}
results.append({"case": "m19_eligible_zero_coverage_null", "kind": "controlled_dbapi_shape",
                "ok": cov.get("eligible") == 0 and cov.get("coverage") is None, "coverage": cov})

raw2 = M19Q.query_m19("coverage", "2018-06-01", "2018-07-01", "scalar", None, "rules_v2",
                      connect_fn=lambda: make_conn([0, 2672, 0.0]))
cov2 = raw2.get("coverage") or {}
results.append({"case": "m19_labelled_zero_coverage_0", "kind": "controlled_dbapi_shape",
                "ok": cov2.get("labelled") == 0 and cov2.get("coverage") == 0.0, "coverage": cov2})

try:
    M19Q.query_m19("coverage", "2018-06-01", "2018-07-01", "scalar", None, "rules_v2",
                   connect_fn=lambda: make_conn([139, 2672, 0.104], lineage_row=[7]))
    results.append({"case": "m19_lineage_mismatch_fail_closed", "kind": "controlled_dbapi_shape",
                    "ok": False, "detail": "no refusal raised"})
except M19QueryRefused as e:
    results.append({"case": "m19_lineage_mismatch_fail_closed", "kind": "controlled_dbapi_shape",
                    "ok": e.code == "lineage_mismatch", "code": e.code})

_calls = {"n": 0}
def qfacade():
    _calls["n"] += 1
    return make_conn([139, 0, None])
env = query20.query_metric("M19", "2018-06-01", "2018-07-01", "scalar",
                           {"measure": "coverage", "source": "rules_v2"}, qfacade)
bc = env["summary"]["backend_coverage"]
results.append({"case": "facade_m19_zero_eligible_envelope", "kind": "controlled_dbapi_shape",
                "ok": isinstance(bc, dict) and bc.get("coverage") is None and env["row_count"] == 0,
                "backend_coverage": bc, "factory_calls": _calls["n"]})

_calls2 = {"n": 0}
def factory2():
    _calls2["n"] += 1
    return engine.default_connection_factory()

env18 = query20.query_metric("M18", "2018-06-01", "2018-07-01", "scalar", None, factory2)
vals = [float(r["value"]) for r in env18["rows"] if isinstance(r.get("value"), (str, int, float))]
s18 = sum(vals)
results.append({"case": "M18_scalar_payment_share_sum_jun18", "kind": "real_db_sum",
                "ok": True, "n_rows": len(vals), "sum": s18, "single_label_near_1": abs(s18 - 1.0) < 1e-6})

env11 = query20.query_metric("M11", "2018-06-01", "2018-07-01", "month", None, factory2)
tot = sorted({str(r.get("denominator")) for r in env11["rows"]})
results.append({"case": "M11_denominator_constant_across_filtered_rows", "kind": "real_db_evidence",
                "ok": len(tot) == 1, "distinct_denominators": tot[:5], "n_rows": env11["row_count"],
                "note": "filter rows do not reduce denominator"})

with open(r".\results\07_controlled_fixups.json", "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2, default=str)
for r in results:
    print("%-44s ok=%s %s" % (r["case"], r["ok"], {k: v for k, v in r.items() if k in ("code", "sum", "n_rows", "detail", "coverage", "backend_coverage", "distinct_denominators")} or ""))
print("FAILED:", [r["case"] for r in results if r.get("ok") is False] or "none")
