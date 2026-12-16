# -*- coding: utf-8 -*-
"""M6-B1 as_of TIMESTAMP boundary witness (read-only; guarded SQL via the f92 readonly factory).
B1-ASOF-TIMESTAMP: as_of = 2018-01-01 → cutoff 2018-01-01 00:00:00 half-open on the actual
dwd_fact_order.order_delivered_customer_date. Records (real DW):
  n_observable      delivered ts <  as_of_ts                      (included)
  n_same_day        as_of_ts <= delivered ts < as_of_ts + 1 day    (excluded; later the same day)
  n_exact_midnight  delivered ts == as_of_ts                       (excluded by half-open)
  n_later_days      delivered ts >= as_of_ts + 1 day               (excluded)
  n_date_level_draft  DATE(delivered) <= as_of                      (what the frozen draft's DATE-level predicate
                     would have admitted = n_observable + n_same_day → the same-day leakage root flagged)
All restricted to order_status='delivered' AND purchase_ts < as_of_ts (the template's population).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import analysis_surface as A  # noqa: E402
import commerce_metric_entry as ME  # noqa: E402

OUT = Path(__file__).resolve().parent / "asof_boundary_witness.json"
DB = "commerce_dw_cand_g514423729791"
SQL = (
    "SELECT COUNT(DISTINCT CASE WHEN o.order_delivered_customer_date < '2018-01-01 00:00:00' THEN o.order_id END) AS n_observable, "
    "COUNT(DISTINCT CASE WHEN o.order_delivered_customer_date >= '2018-01-01 00:00:00' AND o.order_delivered_customer_date < '2018-01-02 00:00:00' THEN o.order_id END) AS n_same_day, "
    "COUNT(DISTINCT CASE WHEN o.order_delivered_customer_date = '2018-01-01 00:00:00' THEN o.order_id END) AS n_exact_midnight, "
    "COUNT(DISTINCT CASE WHEN o.order_delivered_customer_date >= '2018-01-02 00:00:00' THEN o.order_id END) AS n_later_days, "
    "COUNT(DISTINCT CASE WHEN DATE(o.order_delivered_customer_date) <= '2018-01-01' THEN o.order_id END) AS n_date_level_draft, "
    "MIN(CASE WHEN o.order_delivered_customer_date >= '2018-01-01 00:00:00' THEN o.order_delivered_customer_date END) AS first_excluded_ts, "
    "MAX(CASE WHEN o.order_delivered_customer_date < '2018-01-01 00:00:00' THEN o.order_delivered_customer_date END) AS last_included_ts "
    "FROM `" + DB + "`.dwd_fact_order o "
    "WHERE o.order_status = 'delivered' AND o.order_purchase_timestamp < '2018-01-01 00:00:00' AND o.order_delivered_customer_date IS NOT NULL"
)


def main() -> int:
    g = A.guard(SQL, DB)
    conn = ME.readonly_factory()()
    try:
        cur = conn.cursor()
        cur.execute(SQL)
        cols = [d[0] for d in cur.description]
        row = dict(zip(cols, cur.fetchone()))
    finally:
        conn.close()
    out = {"stage": "M6-B1", "artifact": "asof_boundary_witness", "producer_session": A.PRODUCER_SESSION, "actual_turn": 2,
           "as_of": "2018-01-01", "as_of_ts": "2018-01-01 00:00:00", "convention": "order_delivered_customer_date < as_of_ts (half-open, actual TIMESTAMP)",
           "db": DB, "sql": SQL, "sql_sha256": A._sha_text(SQL), "guard": {"statement_type": g.statement_type, "referenced_views": g.referenced_views},
           "counts": {k: (str(v) if k.endswith("_ts") else int(v)) for k, v in row.items()},
           "identity": {"date_level_draft_equals_observable_plus_same_day": int(row["n_date_level_draft"]) == int(row["n_observable"]) + int(row["n_same_day"]),
                        "same_day_leakage_admitted_by_draft_predicate": int(row["n_same_day"])}}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out["counts"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
