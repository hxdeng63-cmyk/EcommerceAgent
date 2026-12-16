# -*- coding: utf-8 -*-
"""M6-B2 review-1 TEMPORAL OBSERVABILITY PROBE (reviewer session-cc8eb927-dd3c-4f36-b519-df74dcfee266, actual_turn=3).

Independent disposition of the question: do the review-derived metrics of logistics_compare / anomaly_scan observe reviews that
were created (or answered) AFTER as_of?  The templates state "nothing after as_of is read"; the signed view m4_v_order_scope
computes the D04 representative score over the FULL review history, so purchase/delivery cutoffs alone cannot make a rating
observable at as_of. This probe pulls raw rows (orders + reviews with timestamps) and recomputes in Python:
  (A) full-history rating (what the tool does)        -> must equal the tool's numbers
  (B) as_of-observable rating (review_creation_date < as_of; an answer dated >= as_of counts as unanswered at as_of)
and reports how many orders change rated/bad status, plus whether the author's evidence as_of values are affected.
Read-only; signed guard + signed f92 readonly factory; deterministic result JSON (no timing fields) in the reviewer live root.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import sys
from collections import Counter, defaultdict
from decimal import Decimal

REPO = r"E:\python\code\MultiAgent"
LIVE = os.path.join(REPO, "Temp", "mc_root", "M6_B2_review1_live")
OUT = os.path.join(LIVE, "temporal_probe.json")
for _p in (REPO, os.path.join(REPO, "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import analysis_surface as A  # noqa: E402
import sql_guard  # noqa: E402
import commerce_metric_entry as ME  # noqa: E402

DB = "commerce_dw_cand_g514423729791"
CHECKS, FACTS, SQLLOG = [], {}, []


def check(cid, ok, **detail):
    CHECKS.append({"id": cid, "ok": bool(ok), **detail})
    print(("PASS " if ok else "FAIL ") + cid + ("" if not detail else "  " + json.dumps(detail, ensure_ascii=False, default=str)[:400]))
    return bool(ok)


def sha_text(t):
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


_CONN = None


def live(sql, label):
    g = sql_guard.validate_sql(sql, allowed_views=A.ALLOWED_OBJECTS, app_db=DB)
    global _CONN
    if _CONN is None:
        _CONN = ME.readonly_factory()()
    cur = _CONN.cursor()
    try:
        cur.execute(sql)
        cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
    finally:
        cur.close()
    SQLLOG.append({"label": label, "sql": sql, "sql_sha256": sha_text(sql), "guard_views": g.referenced_views, "rows": len(rows)})
    return rows


def eligible(o):
    return o["dts"] is not None and o["edd"] is not None and o["pts"] is not None and o["dts"] >= o["pts"]


def rate(orders, reviews_by_order, as_of_ts, observable_only):
    """Returns per-group [total, rated, bad] and the set of orders whose (rated, bad) differs from full-history."""
    out = {"on_time": [0, 0, 0], "late": [0, 0, 0]}
    for o in orders:
        grp = "late" if o["dts"].date() > o["edd"] else "on_time"
        out[grp][0] += 1
        rows = reviews_by_order.get(o["order_id"], [])
        if observable_only:
            rows = [{"review_score": r["review_score"], "ans": (r["ans"] if (r["ans"] is not None and r["ans"] < as_of_ts) else None), "key": r["rk"]}
                    for r in rows if r["cre"] is not None and r["cre"] < as_of_ts]
        else:
            rows = [{"review_score": r["review_score"], "ans": r["ans"], "key": r["rk"]} for r in rows]
        if rows:
            score = int(max(rows, key=lambda r: (r["ans"] is not None, r["ans"] or _dt.datetime.min, r["key"]))["review_score"])
            out[grp][1] += 1
            if 1 <= score <= 2:
                out[grp][2] += 1
    return out


def main():
    if __name__ != "__main__":
        return 0
    # ---- Q1: review timestamp range vs the author's as_of values --------------------------------------
    r = live(f"""SELECT MIN(review_creation_date) AS min_cre, MAX(review_creation_date) AS max_cre, MIN(review_answer_timestamp) AS min_ans, MAX(review_answer_timestamp) AS max_ans,
 SUM(CASE WHEN review_creation_date >= '2018-12-01 00:00:00' THEN 1 ELSE 0 END) AS n_cre_ge_2018_12, SUM(CASE WHEN review_answer_timestamp >= '2018-12-01 00:00:00' THEN 1 ELSE 0 END) AS n_ans_ge_2018_12,
 SUM(CASE WHEN review_creation_date >= '2016-12-15 00:00:00' THEN 1 ELSE 0 END) AS n_cre_ge_2016_12_15, SUM(CASE WHEN review_answer_timestamp >= '2016-12-15 00:00:00' THEN 1 ELSE 0 END) AS n_ans_ge_2016_12_15,
 SUM(CASE WHEN review_creation_date IS NULL THEN 1 ELSE 0 END) AS n_cre_null, COUNT(*) AS n_rows, SUM(CASE WHEN score_valid = 1 THEN 1 ELSE 0 END) AS n_valid
 FROM `{DB}`.dwd_fact_review""", "review_ts_range")[0]
    FACTS["review_ts_range"] = {k: (str(v) if isinstance(v, _dt.datetime) else int(v)) for k, v in r.items()}
    check("reviews_exist_after_the_small_sample_as_of_2016_12_15", int(r["n_cre_ge_2016_12_15"]) > 0 and int(r["n_ans_ge_2016_12_15"]) > 0, created_ge=int(r["n_cre_ge_2016_12_15"]), answered_ge=int(r["n_ans_ge_2016_12_15"]), max_creation=str(r["max_cre"]), max_answer=str(r["max_ans"]))
    FACTS["author_evidence_as_of_2018_12_01_unaffected_by_review_leakage"] = int(r["n_cre_ge_2018_12"]) == 0 and int(r["n_ans_ge_2018_12"]) == 0

    # ---- Q2: small-sample window [2016-09-15, 2016-12-15): full-history vs as_of-observable ratings ----------
    S, AS = "2016-09-15", "2016-12-15"
    as_of_ts = _dt.datetime(2016, 12, 15, 0, 0, 0)
    ORD = live(f"""SELECT o.order_id, o.order_purchase_timestamp AS pts, o.order_delivered_customer_date AS dts, o.order_estimated_delivery_date AS edd
 FROM `{DB}`.dwd_fact_order o WHERE o.order_status = 'delivered' AND o.order_purchase_timestamp >= '{S} 00:00:00' AND o.order_purchase_timestamp < '2016-12-16 00:00:00' ORDER BY o.order_id""", "probe_orders")
    ids = sorted(o["order_id"] for o in ORD)
    REV = live(f"""SELECT order_id, review_score, review_creation_date AS cre, review_answer_timestamp AS ans, review_key AS rk FROM `{DB}`.dwd_fact_review WHERE score_valid = 1 ORDER BY order_id, review_key""", "probe_reviews")
    by = defaultdict(list)
    for x in REV:
        by[x["order_id"]].append(x)
    obs15 = [o for o in ORD if o["dts"] is not None and o["dts"] < as_of_ts and eligible(o)]
    full = rate(obs15, by, as_of_ts, False)
    observable = rate(obs15, by, as_of_ts, True)
    lgs = A.run_tool("logistics_compare", start=S, as_of=AS)
    tool = {g: [lgs["groups"][g]["orders_total"], lgs["groups"][g]["denominator"], lgs["groups"][g]["numerator"]] for g in ("on_time", "late")}
    # orders whose rating status / bad flag changes when only as_of-observable reviews are used
    changed = Counter(); future_ans = future_cre = 0; first_future = None
    for o in obs15:
        rows = by.get(o["order_id"], [])
        fa = [x for x in rows if x["ans"] is not None and x["ans"] >= as_of_ts]
        fc = [x for x in rows if x["cre"] is not None and x["cre"] >= as_of_ts]
        future_ans += 1 if fa else 0; future_cre += 1 if fc else 0
        if fa:
            first_future = min(first_future, min(x["ans"] for x in fa)) if first_future else min(x["ans"] for x in fa)
        def status(observable_only):
            rows = by.get(o["order_id"], [])
            if observable_only:
                rows = [x for x in rows if x["cre"] is not None and x["cre"] < as_of_ts]
                rows = [{"review_score": x["review_score"], "ans": (x["ans"] if (x["ans"] is not None and x["ans"] < as_of_ts) else None), "key": x["rk"]} for x in rows]
            else:
                rows = [{"review_score": x["review_score"], "ans": x["ans"], "key": x["rk"]} for x in rows]
            if not rows:
                return (0, 0)
            sc = int(max(rows, key=lambda y: (y["ans"] is not None, y["ans"] or _dt.datetime.min, y["key"]))["review_score"])
            return (1, 1 if 1 <= sc <= 2 else 0)
        a_, b_ = status(False), status(True)
        if a_ != b_:
            changed[f"rated,bad {a_}->{b_}"] += 1
    FACTS["small_sample_2016_12_15"] = {"python_full_history": full, "python_as_of_observable": observable, "tool": tool, "rated_orders_total_full_history": full["on_time"][1] + full["late"][1],
                                        "orders_with_answer_on_or_after_asof": future_ans, "orders_with_creation_on_or_after_asof": future_cre, "first_future_answer": str(first_future),
                                        "orders_changing_status": dict(changed), "delta_rated": [observable[g][1] - full[g][1] for g in ("on_time", "late")], "delta_bad": [observable[g][2] - full[g][2] for g in ("on_time", "late")],
                                        "tool_wilson_late": [lgs["groups"]["late"]["wilson_lo"], lgs["groups"]["late"]["wilson_hi"]]}
    check("probe_reproduces_tool_numbers_with_full_history_reviews", all(full[g] == tool[g] for g in ("on_time", "late")), full=full, tool=tool)
    check("FUTURE_REVIEW_LEAKAGE_CONFIRMED_rating_differs_when_only_as_of_observable_reviews_are_used", observable != full and (future_ans + future_cre) > 0, as_of_observable=observable, full_history=full, orders_with_future_answer=future_ans, orders_with_future_creation=future_cre, first_future_answer=str(first_future), changed=dict(changed))
    # exact Wilson for the as_of-observable late/on_time groups (what the tool WOULD report under correct observability)
    import math
    z = 1.959963984540054

    def wil(k, n):
        if not n:
            return None, None
        p = k / n; z2 = z * z; d = 1 + z2 / n; c = (p + z2 / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / d
        return max(0.0, c - h), min(1.0, c + h)
    FACTS["small_sample_2016_12_15"]["wilson_as_of_observable"] = {g: wil(observable[g][2], observable[g][1]) for g in ("on_time", "late")}
    FACTS["small_sample_2016_12_15"]["bad_rate_pp_full_vs_observable"] = {g: (str(Decimal(full[g][2]) * 100 / Decimal(full[g][1])) if full[g][1] else None, str(Decimal(observable[g][2]) * 100 / Decimal(observable[g][1])) if observable[g][1] else None) for g in ("on_time", "late")}

    # ---- Q3: the author's full-window evidence (as_of 2018-12-01) is unaffected if no review is dated >= as_of --------
    check("author_full_window_evidence_as_of_2018_12_01_has_zero_future_reviews", FACTS["author_evidence_as_of_2018_12_01_unaffected_by_review_leakage"], n_cre_ge=int(r["n_cre_ge_2018_12"]), n_ans_ge=int(r["n_ans_ge_2018_12"]), max_answer=str(r["max_ans"]))

    # ---- Q4: the templates' own claim vs the SQL text ---------------------------------------------------------
    tmpl = {t: open(os.path.join(REPO, *A.TEMPLATES[t].split("/")), encoding="utf-8").read() for t in ("logistics_compare", "anomaly_scan")}
    body = {t: "\n".join(ln for ln in s.splitlines() if not ln.strip().startswith("--")) for t, s in tmpl.items()}
    has_review_ts_filter = {t: any(k in body[t] for k in ("review_creation_date <", "review_answer_timestamp <", "review_creation_date <=", "review_answer_timestamp <=")) for t in body}
    claims = {t: [ln.strip() for ln in tmpl[t].splitlines() if ("nothing after as_of" in ln.lower() or "no future" in ln.lower())][:3] for t in tmpl}
    FACTS["template_claim_vs_sql"] = {"review_timestamp_filter_present_in_body": has_review_ts_filter, "claims": claims}
    check("FUTURE_REVIEW_LEAKAGE_CONFIRMED_templates_claim_nothing_after_as_of_but_have_no_review_timestamp_filter", not any(has_review_ts_filter.values()) and all(claims.values()), **FACTS["template_claim_vs_sql"])
    an = A.run_tool("anomaly_scan", start="2016-09-01", as_of="2018-12-01", target_month="2017-11")
    check("anomaly_as_of_2018_12_01_review_metrics_unaffected_on_this_dw", all(int(v) == 0 for v in [r["n_cre_ge_2018_12"], r["n_ans_ge_2018_12"]]) and an["status"] == "ok", bad_review_rate_target=an["metrics"]["bad_review_rate"]["target"])
    # anomaly with historical as_of: review-derived series cells would differ (demonstrate count of reviews after as_of inside the series window)
    r2 = live(f"""SELECT SUM(CASE WHEN review_creation_date >= '2017-06-01 00:00:00' THEN 1 ELSE 0 END) AS n_cre_ge
 FROM `{DB}`.dwd_fact_review WHERE score_valid = 1 AND order_id IN (SELECT order_id FROM `{DB}`.dwd_fact_order WHERE order_status = 'delivered' AND order_purchase_timestamp >= '2016-09-01 00:00:00' AND order_purchase_timestamp < '2017-06-01 00:00:00')""", "anomaly_hist")[0]
    FACTS["anomaly_historical_as_of_2017_06_01_reviews_created_after_as_of_in_window_orders"] = int(r2["n_cre_ge"])
    check("anomaly_historical_as_of_would_leak_reviews_created_after_as_of", int(r2["n_cre_ge"]) > 0, reviews_created_on_or_after_2017_06_01_for_orders_in_window=int(r2["n_cre_ge"]))
    # sales_decomp has no review dependency
    sd_body = "\n".join(ln for ln in open(os.path.join(REPO, *A.TEMPLATES["sales_decomp"].split("/")), encoding="utf-8").read().splitlines() if not ln.strip().startswith("--"))
    check("sales_decomp_has_no_review_dependency", "dwd_fact_review" not in sd_body and "m4_v_order_scope" not in sd_body)

    res = {"reviewer": "session-cc8eb927-dd3c-4f36-b519-df74dcfee266", "stage": "M6-B2", "actual_turn": 3, "checks": CHECKS, "facts": FACTS, "reviewer_sql_executed": SQLLOG,
           "n_checks": len(CHECKS), "n_failed": sum(1 for c in CHECKS if not c["ok"]), "failed_ids": [c["id"] for c in CHECKS if not c["ok"]]}
    if _CONN is not None:
        try:
            _CONN.close()
        except Exception:
            pass
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(res, fh, indent=1, ensure_ascii=False, default=str)
    print(f"\n== {res['n_checks']} checks, {res['n_failed']} failed (checks named FUTURE_REVIEW_LEAKAGE_CONFIRMED_* are expected to PASS when the defect is real)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
