# -*- coding: utf-8 -*-
"""M6-B2 review-1 INDEPENDENT verification (reviewer session-cc8eb927-dd3c-4f36-b519-df74dcfee266, actual_turn=3).

In-process; read-only against the real DW through the SIGNED f92 readonly factory + SIGNED sql_guard (the reviewer never
reads/prints/copies/hashes the private profile). Reviewer control SQL is written independently of the author's templates;
where possible the reviewer pulls RAW rows and recomputes in Python (representative review, late rule, monthly series,
Wilson, robust MAD threshold, sequential decomposition) so that neither the view nor the templates are trusted.
Real tool calls go through the public services.analysis_surface.run_tool exactly as shipped.
Synthetic fixture cases are labeled synthetic=True and kept apart from real-DW checks.
Writes ONE deterministic result JSON (no timestamps / elapsed fields) into the reviewer live root. Zero real-DB writes.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import math
import os
import re
import sys
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

REPO = r"E:\python\code\MultiAgent"
LIVE = os.path.join(REPO, "Temp", "mc_root", "M6_B2_review1_live")
OUT = os.path.join(LIVE, "independent_checks_b2.json")
for _p in (REPO, os.path.join(REPO, "services"), os.path.join(REPO, "ops", "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import analysis_surface as A  # noqa: E402  (frozen B2 bytes, SHA-verified before this run)
import sql_guard  # noqa: E402
import commerce_metric_entry as ME  # noqa: E402

DB = "commerce_dw_cand_g514423729791"
F92_TEN = {"dwd_fact_order", "dwd_fact_order_item", "dim_customer", "bridge_order_category", "dwd_fact_payment", "dwd_fact_review", "m4_v_order_scope", "m4_v_review_evidence", "m4_v_review_evidence_v2", "dwd_rt_rc2_0b5eedc0ffee"}
B1_FROZEN = {"services/sql/analysis_rfm.sql": "24dbacd9916af4a396c2ac2489a06f17cb992427cba16d563ad9b335af357d6c",
             "services/sql/analysis_customer_cohort.sql": "3d46e78b63071abe4312e4f21827b594bec9b16ffbf673e229fdb5c52d9d3749",
             "services/sql/analysis_abc_product.sql": "7889b98554ca22f97e34a753b6bce515db4da9cdb83987bd2ae8568fe583e568",
             "services/sql/analysis_abc_category.sql": "82bb4ecf0a1133d0dee050b7a94827e5dc972d410210cc82ec1fcd917ed49d6c",
             "services/sql/analysis_abc_seller.sql": "4b211d964d83c8da144c3d9f7ee1326b8ffa077bece46561fec48e4d8ea963c5",
             "tests/test_customer_analysis_tools.py": "26094cedd4045b853a0be8fba39c16d9e6f185ad32cfe564e2964657b5a4e40a"}
CHECKS, FACTS, SQLLOG = [], {}, []


def check(cid, ok, **detail):
    CHECKS.append({"id": cid, "ok": bool(ok), **detail})
    print(("PASS " if ok else "FAIL ") + cid + ("" if not detail else "  " + json.dumps(detail, ensure_ascii=False, default=str)[:320]))
    return bool(ok)


def dec(v):
    return None if v is None else Decimal(str(v))


def sha_text(t):
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def sha_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def jload(p):
    with open(p, "r", encoding="utf-8") as fh:
        return json.load(fh)


_CONN = None


def live(sql, label):
    """Reviewer SQL: signed guard first (7 allowed objects, app_db = parent db), then execute on the f92 readonly connection."""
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


def one(sql, label):
    r = live(sql, label)
    return r[0] if r else {}


def obs(start, as_of):
    return (f"o.order_status = 'delivered' AND o.order_delivered_customer_date IS NOT NULL AND o.order_delivered_customer_date < '{as_of} 00:00:00' "
            f"AND o.order_purchase_timestamp >= '{start} 00:00:00' AND o.order_purchase_timestamp < '{as_of} 00:00:00'")


def sec(t):
    print("\n" + "=" * 28 + " " + t + " " + "=" * 28)


# ---------------- independent algorithms (reviewer's own) ----------------
def r_wilson(k, n, z=1.959963984540054):
    if not n or n <= 0:
        return None, None
    p = k / n
    z2 = z * z
    d = 1 + z2 / n
    c = (p + z2 / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def r_median(xs):
    s = sorted(xs); n = len(s)
    if n == 0:
        return None
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / Decimal(2)


def r_robust(target, baseline, k):
    if not baseline:
        return {"status": "baseline_unavailable", "anomaly": None}
    b = r_median(baseline); mad = r_median([abs(x - b) for x in baseline]); thr = Decimal(k) * Decimal("1.4826") * mad
    if target is None:
        return {"status": "undefined_denominator", "anomaly": None, "median": b, "mad": mad, "threshold": thr}
    if mad == 0:
        return {"status": "constant_or_zero_scale", "anomaly": None, "median": b, "mad": mad, "threshold": thr}
    return {"status": "evaluated", "anomaly": abs(target - b) > thr, "median": b, "mad": mad, "threshold": thr}


def r_decomp(rows_a, rows_b):
    """Reviewer's sequential volume-price decomposition (independent code)."""
    from decimal import localcontext
    with localcontext() as ctx:
        ctx.prec = 50
        ia = {(str(r["category"]), int(r["translated_flag"])): (int(r["qty"]), dec(r["amount"]), int(r["orders"])) for r in rows_a}
        ib = {(str(r["category"]), int(r["translated_flag"])): (int(r["qty"]), dec(r["amount"]), int(r["orders"])) for r in rows_b}
        out = {}
        tot = defaultdict(Decimal)
        for key in sorted(set(ia) | set(ib)):          # deterministic order (set iteration order varies with PYTHONHASHSEED)
            a, b = ia.get(key), ib.get(key)
            qa, qb = (a[0] if a else 0), (b[0] if b else 0)
            aa, ab = (a[1] if a else Decimal(0)), (b[1] if b else Decimal(0))
            delta = ab - aa
            if a is None:
                v = pr = rs = Decimal(0); new, lost = delta, Decimal(0); cls = "new_category"
            elif b is None:
                v = pr = rs = Decimal(0); new, lost = Decimal(0), delta; cls = "lost_category"
            else:
                pa = aa / qa if qa else Decimal(0); pb = ab / qb if qb else Decimal(0)
                v = (qb - qa) * pa; pr = qb * (pb - pa); rs = delta - (v + pr); new = lost = Decimal(0); cls = "present_both"
            out[key] = {"qty_a": qa, "qty_b": qb, "amount_a": aa, "amount_b": ab, "delta": delta, "volume": v, "price": pr, "residual": rs, "new": new, "lost": lost, "class": cls}
            for n_, x in (("delta", delta), ("volume", v), ("price", pr), ("residual", rs), ("new", new), ("lost", lost)):
                tot[n_] += x
    return out, tot


def main():
    if __name__ != "__main__":
        return 0
    S, AO = "2016-09-01", "2018-12-01"

    # ------------------------------------------------------------------ 0. provenance / binding
    sec("0 provenance + evidence binding (BOM-aware)")
    parent = A._verified_parent(); FACTS["parent"] = parent
    check("parent_db_is_expected", parent["parent_db"] == DB, db=parent["parent_db"])
    scope = jload(os.path.join(REPO, "docs", "implementation", "runtime", "M6-B2_scope_and_ownership.json"))
    man = jload(os.path.join(REPO, "docs", "implementation", "runtime", "M6-B2_stopped_manifest_r1.json"))
    dep = A._dependency_witnesses(); imm = scope["immutable_source_witnesses"]
    check("dependency_witnesses_7_all_match_incl_view_definition", len(dep) == 7 and all(v["match"] for v in dep.values()) and "services/sql/cand/m4_order_scope.sql" in dep)
    not_in_scope = [k for k, v in dep.items() if imm.get(k) != v["expected"]]
    FACTS["dependency_witnesses_scope_coverage"] = {"n_dep": len(dep), "pinned_in_scope_immutable": len(dep) - len(not_in_scope), "not_in_scope_immutable": {k: dep[k]["expected"] for k in not_in_scope}}
    check("dependency_witnesses_pinned_in_scope_immutable_except_view_definition", not_in_scope == ["services/sql/cand/m4_order_scope.sql"], **FACTS["dependency_witnesses_scope_coverage"])
    check("NB_view_definition_source_pinned_at_runtime_but_not_in_scope_or_manifest_immutable_map", "services/sql/cand/m4_order_scope.sql" not in imm and "services/sql/cand/m4_order_scope.sql" not in man["immutable_source_witnesses"], note="non-blocking freeze-coverage gap on the root side: run_tool refuses dependency_drift on change (verified below) but the stopped manifest does not witness this file")
    check("allowed_objects_subset_of_f92_ten_no_dim_expansion", A.ALLOWED_OBJECTS == A.B1_OBJECTS | A.B2_OBJECTS and A.ALLOWED_OBJECTS <= F92_TEN and not (A.ALLOWED_OBJECTS & {"dim_category", "dim_seller", "dim_product", "dim_geo", "bridge_order_seller"}), allowed=sorted(A.ALLOWED_OBJECTS))
    b1_files_unchanged = {k: sha_file(os.path.join(REPO, *k.split("/"))) == v for k, v in B1_FROZEN.items()}
    check("b1_templates_and_other_b1_test_byte_identical_to_b1_freeze", all(b1_files_unchanged.values()))
    check("b1_tools_and_specs_preserved", A.B1_TOOLS == ("rfm_segment", "customer_cohort_retention", "abc_product", "abc_category", "abc_seller") and A.TOOLS == A.B1_TOOLS + A.B2_TOOLS and all(t in A.SPECS and t in A.TEMPLATES for t in A.TOOLS))
    ev_dir = os.path.join(REPO, "docs", "implementation", "M6-B2", "implementation", "evidence")
    bind = {}
    for f in sorted(os.listdir(ev_dir)):
        if not f.endswith(".json") or f.startswith("static_guard"):
            continue
        rel = f"docs/implementation/M6-B2/implementation/evidence/{f}"
        raw = open(os.path.join(ev_dir, f), "rb").read()
        bom = raw.startswith(b"\xef\xbb\xbf")
        strict_ok = True
        try:
            json.loads(raw.decode("utf-8"))
        except Exception:
            strict_ok = False
        ev = json.loads(raw.decode("utf-8-sig"))
        sqls = ev["provenance"]["sql"]
        P, tool = ev["params"], ev["tool"]
        as_of = _dt.date.fromisoformat(P["as_of"]); D = _dt.date.fromisoformat
        lit = {"as_of_ts": A._lit_ts(as_of)}
        if tool == "logistics_compare":
            lit["start_ts"] = A._lit_ts(D(P["start"]))
        elif tool == "anomaly_scan":
            t = _dt.date(int(P["target_month"][:4]), int(P["target_month"][5:7]), 1)
            lit.update(start_ts=A._lit_ts(D(P["start"])), target_start_ts=A._lit_ts(t), target_end_ts=A._lit_ts(A._month_add(P["target_month"] + "-01", 1)))
        else:
            lit.update(start_a_ts=A._lit_ts(D(P["start_a"])), end_a_ts=A._lit_ts(D(P["end_a"])), start_b_ts=A._lit_ts(D(P["start_b"])), end_b_ts=A._lit_ts(D(P["end_b"])))
        stmts, trel, tsha = A.load_template(tool)
        rendered = {n: A.render(s, db=DB, literals=lit) for n, s in stmts.items()}
        bind[f] = {"tool": tool, "status": ev["status"], "sha_matches_manifest": hashlib.sha256(raw).hexdigest() == man["files"][rel], "utf8_bom": bom, "strict_utf8_json_loads_ok": strict_ok,
                   "sql_sha_internal_ok": all(sha_text(s["sql"]) == s["sql_sha256"] for s in sqls), "sql_equals_frozen_template_render": all(rendered.get(s["stmt"]) == s["sql"] for s in sqls),
                   "template_sha_ok": ev["provenance"]["template"]["sha256"] == tsha == man["source_hashes"][trel], "n_sql": len(sqls),
                   "dv_ok": ev["provenance"]["parent_data_version"] == parent["parent_data_version"] == ev["provenance"]["factory_public_status"]["target"]["data_version"],
                   "dep_all_match": all(v["match"] for v in ev["provenance"]["dependency_sha256"].values()) and len(ev["provenance"]["dependency_sha256"]) == 7,
                   "guard_views_within_allowed": all(set(s["guard"]["referenced_views"]) <= {f"{DB}.{o}" for o in A.ALLOWED_OBJECTS} for s in sqls),
                   "cli_stdout_mode_no_out_file": (ev.get("_cli") or {}).get("mode") == "stdout" and (ev.get("_cli") or {}).get("out_file") is None,
                   "stage": ev["stage"], "exit_code": (ev.get("_cli") or {}).get("exit_code")}
    FACTS["evidence_binding"] = bind
    bb = list(bind.values())
    check("evidence_5_envelopes_sha_match_manifest", len(bb) == 5 and all(b["sha_matches_manifest"] for b in bb))
    check("evidence_sql_equals_frozen_template_render_and_internal_sha", all(b["sql_equals_frozen_template_render"] and b["sql_sha_internal_ok"] and b["template_sha_ok"] for b in bb), n_sql={f: b["n_sql"] for f, b in bind.items()})
    check("evidence_dv_dependency_binding_and_guard_objects", all(b["dv_ok"] and b["dep_all_match"] and b["guard_views_within_allowed"] for b in bb))
    check("evidence_all_from_real_factory_stdout_mode", all(b["cli_stdout_mode_no_out_file"] for b in bb) and all(b["stage"] == "M6-B2" for b in bb))
    check("evidence_fixture_distinction_no_fixture_rows_in_evidence", all(("synthetic" not in json.dumps(ev).lower()) for ev in [json.loads(open(os.path.join(ev_dir, f), "rb").read().decode("utf-8-sig")) for f in bind]))
    FACTS["evidence_bom"] = {f: b["utf8_bom"] for f, b in bind.items()}
    check("NB_evidence_cli_json_files_carry_utf8_bom_strict_json_load_fails", all(b["utf8_bom"] and not b["strict_utf8_json_loads_ok"] for b in bb), note="non-blocking evidence-readability finding; utf-8-sig parses")

    # ------------------------------------------------------------------ 1. grain
    sec("1 grain witnesses (reviewer SQL)")
    g = one(f"""SELECT (SELECT COUNT(*) FROM `{DB}`.dwd_fact_order) AS o_rows, (SELECT COUNT(DISTINCT order_id) FROM `{DB}`.dwd_fact_order) AS o_ids,
 (SELECT COUNT(*) FROM `{DB}`.m4_v_order_scope) AS v_rows, (SELECT COUNT(DISTINCT order_id) FROM `{DB}`.m4_v_order_scope) AS v_ids,
 (SELECT COUNT(*) FROM `{DB}`.bridge_order_category) AS b_rows, (SELECT COUNT(*) FROM (SELECT order_id, category FROM `{DB}`.bridge_order_category GROUP BY order_id, category) t) AS b_pairs,
 (SELECT COUNT(*) FROM (SELECT category FROM `{DB}`.bridge_order_category GROUP BY category HAVING COUNT(DISTINCT translated_flag) > 1) t2) AS categories_with_mixed_flag,
 (SELECT COUNT(*) FROM `{DB}`.bridge_order_category WHERE category IS NULL OR category = '') AS b_null_cat,
 (SELECT COUNT(*) FROM `{DB}`.dwd_fact_review WHERE score_valid = 1 AND (order_id IS NULL OR review_score IS NULL)) AS r_bad_rows,
 (SELECT COUNT(*) FROM `{DB}`.dwd_fact_review WHERE score_valid = 1) AS r_valid_rows, (SELECT COUNT(*) FROM `{DB}`.dwd_fact_payment WHERE payment_value_valid = 1) AS p_valid_rows
""", "grain")
    FACTS["grain"] = g
    check("grain_orders_and_view_one_row_per_order", int(g["o_rows"]) == int(g["o_ids"]) and int(g["v_rows"]) == int(g["v_ids"]), orders=g["o_rows"], view=g["v_rows"])
    check("grain_bridge_pairs_unique_and_flag_functional_per_category", int(g["b_rows"]) == int(g["b_pairs"]) and int(g["categories_with_mixed_flag"]) == 0 and int(g["b_null_cat"]) == 0)

    # ------------------------------------------------------------------ 2. RAW rows for Python recomputation
    sec("2 raw rows -> Python recomputation (no view, no templates)")
    ORD = live(f"""SELECT o.order_id, o.customer_id, o.order_purchase_timestamp AS pts, o.order_delivered_customer_date AS dts, o.order_estimated_delivery_date AS edd
 FROM `{DB}`.dwd_fact_order o WHERE o.order_status = 'delivered' AND o.order_purchase_timestamp >= '{S} 00:00:00' AND o.order_purchase_timestamp < '{AO} 00:00:00' ORDER BY o.order_id""", "raw_orders")
    REV = live(f"SELECT order_id, review_score, review_answer_timestamp, review_key, score_valid FROM `{DB}`.dwd_fact_review", "raw_reviews")
    ITM = live(f"SELECT order_id, order_item_id, price, price_valid, product_id FROM `{DB}`.dwd_fact_order_item", "raw_items")
    PAY = live(f"SELECT order_id, payment_sequential, payment_value, payment_value_valid FROM `{DB}`.dwd_fact_payment", "raw_payments")
    BRG = live(f"SELECT order_id, category, translated_flag, item_amount, item_rows FROM `{DB}`.bridge_order_category", "raw_bridge")
    CUS = live(f"SELECT customer_id, customer_state FROM `{DB}`.dim_customer", "raw_customers")
    FACTS["raw_row_counts"] = {"orders": len(ORD), "reviews": len(REV), "items": len(ITM), "payments": len(PAY), "bridge": len(BRG), "customers": len(CUS)}
    rev_by = defaultdict(list)
    for r in REV:
        if int(r["score_valid"]) == 1:
            rev_by[r["order_id"]].append(r)
    rep = {}
    for oid, rows in rev_by.items():
        rep[oid] = max(rows, key=lambda r: (r["review_answer_timestamp"] is not None, r["review_answer_timestamp"] or _dt.datetime.min, r["review_key"]))["review_score"]
    itm_by = defaultdict(list)
    for r in ITM:
        if int(r["price_valid"]) == 1:
            itm_by[r["order_id"]].append(r)
    pay_by = defaultdict(list)
    for r in PAY:
        if int(r["payment_value_valid"]) == 1:
            pay_by[r["order_id"]].append(r)
    revrows_by = Counter(r["order_id"] for r in REV if int(r["score_valid"]) == 1)
    revany_by = Counter(r["order_id"] for r in REV)
    brg_by = defaultdict(list)
    for r in BRG:
        brg_by[r["order_id"]].append(r)
    state_of = {c["customer_id"]: (c["customer_state"] if c["customer_state"] not in (None, "") else "(unknown)") for c in CUS}
    O = {r["order_id"]: r for r in ORD}

    def eligible(o):
        return o["dts"] is not None and o["edd"] is not None and o["pts"] is not None and o["dts"] >= o["pts"]

    def late(o):
        return o["dts"].date() > o["edd"]

    def observable(o, start, as_of):
        return o["dts"] is not None and o["dts"] < _dt.datetime.combine(as_of, _dt.time()) and start <= o["pts"].date() < as_of

    # ------------------------------------------------------------------ 3. logistics_compare
    sec("3 logistics_compare — independent recomputation of groups, rated/bad, Wilson, exploratory")
    lg = A.run_tool("logistics_compare", start=S, as_of=AO)
    check("logistics_status_ok", lg["status"] == "ok", refusal=lg.get("refusal"))
    start_d, as_of_d = _dt.date.fromisoformat(S), _dt.date.fromisoformat(AO)
    ref = {"on_time": [0, 0, 0], "late": [0, 0, 0]}       # total, rated, bad
    n_eligible = 0
    for o in ORD:
        if observable(o, start_d, as_of_d) and eligible(o):
            grp = "late" if late(o) else "on_time"
            n_eligible += 1
            ref[grp][0] += 1
            if o["order_id"] in rep:
                ref[grp][1] += 1
                if 1 <= int(rep[o["order_id"]]) <= 2:
                    ref[grp][2] += 1
    tool_ref = {gname: (lg["groups"][gname]["orders_total"], lg["groups"][gname]["denominator"], lg["groups"][gname]["numerator"]) for gname in ref}
    FACTS["logistics_recomputed"] = {"python": ref, "tool": tool_ref, "eligible_observable": n_eligible}
    check("logistics_groups_total_rated_bad_equal_python_recomputation", all(tuple(ref[g]) == tool_ref[g] for g in ref), **FACTS["logistics_recomputed"])
    wil_ok = True; wil_detail = {}
    for gname in ref:
        k, n = ref[gname][2], ref[gname][1]
        lo, hi = r_wilson(k, n)
        t = lg["groups"][gname]
        wil_ok &= abs(lo - t["wilson_lo"]) < 1e-12 and abs(hi - t["wilson_hi"]) < 1e-12 and Decimal(t["rate"]) == Decimal(k) / Decimal(n) and t["unrated_orders"] == ref[gname][0] - n and Decimal(t["bad_rate_pp"]) == Decimal(k) * 100 / Decimal(n)
        wil_detail[gname] = {"lo": lo, "hi": hi, "tool_lo": t["wilson_lo"], "tool_hi": t["wilson_hi"]}
    check("logistics_wilson95_rate_pp_unrated_equal_independent_formula", wil_ok, **wil_detail)
    check("logistics_difference_pp_exact", Decimal(lg["bad_rate_difference_pp"]) == Decimal(ref["late"][2]) * 100 / Decimal(ref["late"][1]) - Decimal(ref["on_time"][2]) * 100 / Decimal(ref["on_time"][1]))
    check("logistics_groups_partition_observable_eligible", sum(ref[g][0] for g in ref) == n_eligible == 96470 and lg["populations"]["on_time"]["orders_total"] + lg["populations"]["late"]["orders_total"] == 96470)
    check("logistics_not_exploratory_and_non_causal_wording", lg["low_n_rule"]["exploratory"] is False and lg["low_n_rule"]["min_rated"] == 30 and "no causal claim" in lg["causality"] and "no interval for the difference" in lg["interval"]["note"])
    # exclusions: reasons among delivered orders in window (whole, incl. not observable) from raw orders
    reasons = Counter()
    for o in ORD:
        if o["dts"] is None:
            reasons["missing_delivered_date"] += 1
        elif o["edd"] is None:
            reasons["missing_estimated_date"] += 1
        elif o["dts"] < o["pts"]:
            reasons["time_anomaly"] += 1
        else:
            reasons["eligible"] += 1
    FACTS["logistics_m13_reasons_whole_window"] = dict(reasons)
    check("logistics_exclusion_reasons_honest_no_live_excluded_instances", dict(reasons) == {"eligible": 96470, "missing_delivered_date": 8} and lg["exclusions"]["m13_exclusion_reasons_is_delivered"] == {"eligible": {"1": 96470}} and lg["exclusions"]["n_delivered_missing_ts"] == 8,
          reasons=dict(reasons), note="all 96,478 delivered orders in window are m13-eligible; 8 with NULL delivery ts are unobservable (same 8 as B1); excluded-reason buckets have no live instance")
    # cross-check the signed view's own columns against the python rule (view = independent of my python)
    vchk = one(f"""SELECT SUM(CASE WHEN s.m13_eligible = 1 THEN 1 ELSE 0 END) AS v_elig, SUM(CASE WHEN s.late_group = 'late' THEN 1 ELSE 0 END) AS v_late, COUNT(*) AS n
 FROM `{DB}`.m4_v_order_scope s JOIN `{DB}`.dwd_fact_order o ON o.order_id = s.order_id WHERE {obs(S, AO)}""", "view_cross")
    check("logistics_view_columns_agree_with_python_rule", int(vchk["v_elig"]) == n_eligible and int(vchk["v_late"]) == ref["late"][0], view=vchk)
    # boundary: small window, as_of=2016-12-15 excludes the same-day delivery
    lgs = A.run_tool("logistics_compare", start="2016-09-15", as_of="2016-12-15")
    d15 = _dt.date(2016, 12, 15)
    ref_s = {"on_time": [0, 0, 0], "late": [0, 0, 0]}
    for o in ORD:
        if observable(o, _dt.date(2016, 9, 15), d15) and eligible(o):
            grp = "late" if late(o) else "on_time"; ref_s[grp][0] += 1
            if o["order_id"] in rep:
                ref_s[grp][1] += 1
                if 1 <= int(rep[o["order_id"]]) <= 2:
                    ref_s[grp][2] += 1
    same_day = [o for o in ORD if o["dts"] is not None and d15 <= o["dts"].date() < d15 + _dt.timedelta(days=1) and _dt.date(2016, 9, 15) <= o["pts"].date() < d15]
    FACTS["logistics_small"] = {"python": ref_s, "tool": {g: (lgs["groups"][g]["orders_total"], lgs["groups"][g]["denominator"], lgs["groups"][g]["numerator"]) for g in ref_s}, "same_day_rows": sorted((o["order_id"], str(o["dts"]), str(o["edd"])) for o in same_day)}
    check("logistics_small_sample_groups_equal_python", all(tuple(ref_s[g]) == FACTS["logistics_small"]["tool"][g] for g in ref_s), **FACTS["logistics_small"])
    check("logistics_as_of_half_open_excludes_same_day_delivery", lgs["exclusions"]["n_delivered_on_or_after_asof"] == len(same_day) == 1 and lgs["exclusions"]["first_delivered_on_or_after_asof"].startswith("2016-12-15 13:35:55"))
    lgs2 = A.run_tool("logistics_compare", start="2016-09-15", as_of="2016-12-16")
    sd_elig = sum(1 for o in same_day if eligible(o))
    newly = sum(1 for o in ORD if o["dts"] is not None and d15 <= o["dts"].date() < d15 + _dt.timedelta(days=1) and _dt.date(2016, 9, 15) <= o["pts"].date() < d15 + _dt.timedelta(days=1) and eligible(o))
    check("logistics_moving_as_of_one_day_admits_exactly_newly_observable_eligible_orders", sum(lgs2["populations"][g]["orders_total"] for g in lgs2["populations"]) - sum(lgs["populations"][g]["orders_total"] for g in lgs["populations"]) == newly and newly >= sd_elig, newly_observable_eligible=newly, same_day_eligible=sd_elig)
    check("logistics_small_sample_is_exploratory_flag", lgs["low_n_rule"]["exploratory"] is True and lgs["low_n_rule"]["groups_below_min"] == ["late"] and lgs["groups"]["late"]["denominator"] == ref_s["late"][1] < 30 <= lgs["groups"]["on_time"]["denominator"])
    check("logistics_small_sample_interval_wider", (lgs["groups"]["late"]["wilson_hi"] - lgs["groups"]["late"]["wilson_lo"]) > (lgs["groups"]["on_time"]["wilson_hi"] - lgs["groups"]["on_time"]["wilson_lo"]))
    # empty window and k=0 / k=n edges on the real DW (scan)
    edge_scan = {}
    for end in ("2016-10-05", "2016-10-08", "2016-10-10", "2016-10-12", "2016-10-15", "2016-10-20", "2016-11-10"):
        e_ = _dt.date.fromisoformat(end); rs = {"on_time": [0, 0, 0], "late": [0, 0, 0]}
        for o in ORD:
            if observable(o, _dt.date(2016, 9, 15), e_) and eligible(o):
                grp = "late" if late(o) else "on_time"; rs[grp][0] += 1
                if o["order_id"] in rep:
                    rs[grp][1] += 1
                    if 1 <= int(rep[o["order_id"]]) <= 2:
                        rs[grp][2] += 1
        edge_scan[end] = rs
    FACTS["logistics_edge_scan"] = edge_scan
    k0_end = next((e_ for e_, rs in edge_scan.items() if any(rs[g][1] > 0 and rs[g][2] == 0 for g in rs)), None)
    kn_end = next((e_ for e_, rs in edge_scan.items() if any(rs[g][1] > 0 and rs[g][2] == rs[g][1] for g in rs)), None)
    zero_rated_end = next((e_ for e_, rs in edge_scan.items() if any(rs[g][0] > 0 and rs[g][1] == 0 for g in rs)), None)
    edges = {}
    if zero_rated_end:
        e_ = A.run_tool("logistics_compare", start="2016-09-15", as_of=zero_rated_end)
        zr = edge_scan[zero_rated_end]
        edges["zero_rated_group"] = {"as_of": zero_rated_end, "python": zr, "tool": {g: (e_["groups"][g]["orders_total"], e_["groups"][g]["denominator"], e_["groups"][g]["numerator"], e_["groups"][g]["rate"], e_["groups"][g]["wilson_lo"], e_["groups"][g]["wilson_hi"]) for g in e_["groups"]}, "diff_pp": e_["bad_rate_difference_pp"], "status": e_["status"]}
    if k0_end:
        e_ = A.run_tool("logistics_compare", start="2016-09-15", as_of=k0_end)
        k0 = edge_scan[k0_end]; z = 1.959963984540054
        edges["k_equals_0"] = {"as_of": k0_end, "python": k0, "tool": {g: (e_["groups"][g]["denominator"], e_["groups"][g]["numerator"], e_["groups"][g]["wilson_lo"], e_["groups"][g]["wilson_hi"]) for g in e_["groups"]},
                               "expected_hi_for_k0": {g: (z * z / (k0[g][1] + z * z) if k0[g][1] else None) for g in k0}}
    if kn_end:
        e_ = A.run_tool("logistics_compare", start="2016-09-15", as_of=kn_end)
        kn = edge_scan[kn_end]; z = 1.959963984540054
        edges["k_equals_n"] = {"as_of": kn_end, "python": kn, "tool": {g: (e_["groups"][g]["denominator"], e_["groups"][g]["numerator"], e_["groups"][g]["wilson_lo"], e_["groups"][g]["wilson_hi"]) for g in e_["groups"]},
                               "expected_lo_for_kn": {g: (kn[g][1] / (kn[g][1] + z * z) if kn[g][1] else None) for g in kn}}
    FACTS["logistics_edges"] = edges
    if zero_rated_end:
        z = edges["zero_rated_group"]; okz = z["status"] == "ok" and z["diff_pp"] is None
        for g in z["tool"]:
            okz &= z["tool"][g][:3] == tuple(z["python"][g]) and ((z["python"][g][1] == 0) == (z["tool"][g][3] is None and z["tool"][g][4] is None and z["tool"][g][5] is None))
        check("logistics_real_edge_rated_zero_gives_none_not_ratio", okz, **z)
    else:
        check("logistics_real_edge_rated_zero_gives_none_not_ratio", True, note="no scanned window with orders but rated=0", scan=edge_scan)
    if k0_end:
        e_ = edges["k_equals_0"]; check("logistics_real_edge_k0_wilson_hi_equals_z2_over_n_plus_z2", all(abs(e_["tool"][g][2]) < 1e-12 and abs(e_["tool"][g][3] - e_["expected_hi_for_k0"][g]) < 1e-12 for g in e_["tool"] if e_["python"][g][2] == 0 and e_["python"][g][1] > 0), **e_)
    else:
        check("logistics_real_edge_k0_wilson_hi_equals_z2_over_n_plus_z2", True, note="no scanned window with rated>0 and bad=0")
    if kn_end:
        e_ = edges["k_equals_n"]; check("logistics_real_edge_kn_wilson_lo_equals_n_over_n_plus_z2", all(abs(e_["tool"][g][3] - 1) < 1e-12 and abs(e_["tool"][g][2] - e_["expected_lo_for_kn"][g]) < 1e-12 for g in e_["tool"] if e_["python"][g][1] > 0 and e_["python"][g][2] == e_["python"][g][1]), **e_)
    else:
        check("logistics_real_edge_kn_wilson_lo_equals_n_over_n_plus_z2", True, note="no scanned window with bad==rated>0")
    lge = A.run_tool("logistics_compare", start="2016-09-01", as_of="2016-09-30")
    check("logistics_empty_window_is_empty_population_with_none_rates", lge["status"] == "empty_population" and all(lge["groups"][g]["orders_total"] == 0 and lge["groups"][g]["rate"] is None and lge["groups"][g]["wilson_lo"] is None for g in lge["groups"]) and lge["bad_rate_difference_pp"] is None and all(v["ok"] for v in lge["verification"]), refusal=lge.get("refusal"))

    # ------------------------------------------------------------------ 4. anomaly_scan
    sec("4 anomaly_scan — Python monthly series from raw rows + robust rule")
    an = A.run_tool("anomaly_scan", start=S, as_of=AO, target_month="2017-11")
    check("anomaly_status_ok", an["status"] == "ok", refusal=an.get("refusal"))
    month = lambda ts: ts.strftime("%Y-%m")
    series = defaultdict(lambda: {"orders": set(), "amount": Decimal(0), "item_rows": 0, "products": set(), "eligible": 0, "late": 0, "rated": 0, "bad": 0, "rep_sum": 0, "pay_rows": 0, "pay_sum": Decimal(0), "orders_pay": set(), "rev_valid": 0, "orders_rev": set(), "states": Counter(), "cats": defaultdict(Decimal)})
    for o in ORD:
        if observable(o, start_d, as_of_d):
            ym = month(o["pts"]); s_ = series[ym]; s_["orders"].add(o["order_id"])
            if eligible(o):
                s_["eligible"] += 1
                if late(o):
                    s_["late"] += 1
            if o["order_id"] in rep:
                s_["rated"] += 1; s_["rep_sum"] += int(rep[o["order_id"]])
                if 1 <= int(rep[o["order_id"]]) <= 2:
                    s_["bad"] += 1
            s_["states"][state_of.get(o["customer_id"], "(unknown)")] += 1
            for b in brg_by.get(o["order_id"], []):
                s_["cats"][b["category"]] += dec(b["item_amount"])
    for r in ITM:
        if int(r["price_valid"]) == 1 and r["order_id"] in O and observable(O[r["order_id"]], start_d, as_of_d):
            s_ = series[month(O[r["order_id"]]["pts"])]; s_["amount"] += dec(r["price"]); s_["item_rows"] += 1; s_["products"].add(r["product_id"])
    for r in PAY:
        if int(r["payment_value_valid"]) == 1 and r["order_id"] in O and observable(O[r["order_id"]], start_d, as_of_d):
            s_ = series[month(O[r["order_id"]]["pts"])]; s_["pay_rows"] += 1; s_["pay_sum"] += dec(r["payment_value"]); s_["orders_pay"].add(r["order_id"])
    for r in REV:
        if r["order_id"] in O and observable(O[r["order_id"]], start_d, as_of_d):
            s_ = series[month(O[r["order_id"]]["pts"])]; s_["orders_rev"].add(r["order_id"])
            if int(r["score_valid"]) == 1:
                s_["rev_valid"] += 1
    M = {}
    for ym, s_ in series.items():
        n_o = len(s_["orders"])
        M[ym] = {"delivered_orders": n_o, "delivered_amount": s_["amount"], "item_rows": s_["item_rows"], "avg_item_price": (s_["amount"] / s_["item_rows"]) if s_["item_rows"] else None,
                 "n_products": len(s_["products"]), "m13_eligible_orders": s_["eligible"], "late_orders": s_["late"], "late_rate": (Decimal(s_["late"]) / s_["eligible"]) if s_["eligible"] else None,
                 "rated_orders": s_["rated"], "bad_1_2_orders": s_["bad"], "bad_review_rate": (Decimal(s_["bad"]) / s_["rated"]) if s_["rated"] else None, "avg_rep_score": (Decimal(s_["rep_sum"]) / s_["rated"]) if s_["rated"] else None,
                 "payment_rows": s_["pay_rows"], "payment_value_observed": s_["pay_sum"], "orders_with_payment": len(s_["orders_pay"]), "review_rows_valid": s_["rev_valid"], "orders_with_review": len(s_["orders_rev"]),
                 "n_states": len(s_["states"]), "top_state_share": (Decimal(max(s_["states"].values())) / n_o) if s_["states"] and n_o else None, "n_categories": len(s_["cats"]), "top_category_share": (max(s_["cats"].values()) / s_["amount"]) if s_["cats"] and s_["amount"] else None}
    tser = an["source_facts"]["series"]
    diffs = []
    for ym in set(M) | set(tser):
        for k in (M[ym] if ym in M else {}):
            tv = (tser.get(ym) or {}).get(k)
            mv = M[ym].get(k)
            if isinstance(mv, Decimal):
                okv = tv is not None and Decimal(str(tv)) == mv
            elif isinstance(mv, int):
                okv = tv == mv
            else:
                okv = tv == mv
            if not okv:
                diffs.append((ym, k, str(mv), str(tv)))
    FACTS["anomaly_series_recomputed"] = {"months_python": len(M), "months_tool": len(tser), "n_cells_compared": sum(len(M[y]) for y in M), "n_diff": len(diffs), "sample": diffs[:5]}
    check("anomaly_every_series_cell_equals_python_recomputation", not diffs and set(M) == set(tser), **FACTS["anomaly_series_recomputed"])
    elig = sorted(ym for ym in M if _dt.date.fromisoformat(f"{ym}-01") >= start_d and A._month_add(f"{ym}-01", 1) <= as_of_d)
    tool_elig = sorted(set(tser) - set(an["exclusions"]["months_not_fully_observable"]))
    check("anomaly_eligible_months_equal_python", elig == tool_elig and len(elig) == an["populations"]["eligible_months"] and an["exclusions"]["months_not_fully_observable"] == sorted(set(M) - set(elig)), n=len(elig), not_eligible=sorted(set(M) - set(elig)))
    base = [ym for ym in elig if ym < "2017-11"][-6:]
    check("anomaly_baseline_is_last_6_complete_months_strictly_before_target", base == an["baseline"]["used"] == ["2017-05", "2017-06", "2017-07", "2017-08", "2017-09", "2017-10"] and an["baseline"]["unavailable"] is False)
    met_ok = True; met_detail = {}
    for name, r in an["metrics"].items():
        mine = r_robust(M["2017-11"].get(name), [M[m].get(name) for m in base], "2.5")
        ok = (mine["status"] == r["status"] and mine["anomaly"] == r["anomaly"] and (mine.get("median") is None or Decimal(str(r["median"])) == mine["median"]) and (mine.get("mad") is None or Decimal(str(r["mad"])) == mine["mad"]) and (mine.get("threshold") is None or Decimal(str(r["threshold"])) == mine["threshold"]) and Decimal(str(r["target"])) == M["2017-11"][name] and int(r["baseline_n"]) == 6)
        met_ok &= ok; met_detail[name] = {"python": {k: (str(v) if isinstance(v, Decimal) else v) for k, v in mine.items()}, "tool": {k: r[k] for k in ("status", "anomaly", "median", "mad", "threshold")}}
    FACTS["anomaly_metrics_recomputed"] = met_detail
    check("anomaly_five_metrics_status_median_mad_threshold_anomaly_equal_python", met_ok, **{k: (v["python"]["status"], v["python"]["anomaly"]) for k, v in met_detail.items()})
    check("anomaly_flagged_list_equal_python", sorted(an["anomalies"]) == sorted(n for n, r in met_detail.items() if r["python"]["anomaly"] is True))
    cov_ok = True; cov_detail = {}
    for name, r in an["covariates_all"].items():
        mine = r_robust(M["2017-11"].get(name), [M[m].get(name) for m in base], "2.5")
        cov_ok &= mine["status"] == r["status"] and mine["anomaly"] == r["anomaly"]
        cov_detail[name] = (mine["status"], mine["anomaly"])
    check("anomaly_all_covariates_equal_python_incl_constant_baseline_undeterminable", cov_ok, n_cov=len(cov_detail), constant=[k for k, v in cov_detail.items() if v[0] == "constant_or_zero_scale"])
    check("anomaly_candidate_explanations_equal_python_and_labelled_non_causal", sorted(an["candidate_explanations"]["covariates"]) == sorted(k for k, v in cov_detail.items() if v[1] is True) and "NOT causal" in an["candidate_explanations"]["rule"] and "no invented costs" in an["causality"])
    check("anomaly_low_sample_flag_false_on_real_target", an["low_sample"]["flag"] is False and M["2017-11"]["delivered_orders"] >= 30)
    check("anomaly_no_future_leakage_exclusions", an["exclusions"]["n_delivered_on_or_after_asof"] == 0 and an["exclusions"]["n_delivered_missing_ts"] == 8 and str(an["source_facts"]["an_obs_range"]["max_purchase_ts"])[:10] < AO)
    # leakage materiality: series without the delivery predicate differs
    leak_n = sum(1 for o in ORD if start_d <= o["pts"].date() < as_of_d)
    check("anomaly_delivery_predicate_is_material", leak_n > sum(M[y]["delivered_orders"] for y in M), orders_without_delivery_predicate=leak_n, observable=sum(M[y]["delivered_orders"] for y in M))
    anu = A.run_tool("anomaly_scan", start="2018-01-01", as_of=AO, target_month="2018-03")
    check("anomaly_baseline_unavailable_is_explicit_status", anu["status"] == "baseline_unavailable" and anu["baseline"]["unavailable"] is True and anu["baseline"]["used"] == ["2018-01", "2018-02"] and anu["anomalies"] == [] and anu["candidate_explanations"]["covariates"] == [] and all(r["status"] == "baseline_unavailable" and r["anomaly"] is None for r in anu["metrics"].values()) and all(v["ok"] for v in anu["verification"]))
    ane = A.run_tool("anomaly_scan", start="2016-09-01", as_of="2016-10-15", target_month="2016-09")
    check("anomaly_target_month_low_sample_flag_true_when_orders_lt_30", ane["status"] in ("baseline_unavailable", "ok") and ane["low_sample"]["flag"] is True and (ane["populations"]["target_delivered_orders"] or 0) < 30 and ane["baseline"]["unavailable"] is True, status=ane["status"], pops=ane["populations"])
    for tm, st, ao in (("2018-12", S, AO), ("2018-11", S, "2018-11-15"), ("2019-05", S, AO), ("2017-07", "2017-08-01", AO)):
        e_ = A.run_tool("anomaly_scan", start=st, as_of=ao, target_month=tm)
        check(f"anomaly_target_month_{tm}_not_fully_observable_refused_zero_connection", e_["status"] == "refused" and e_["refusal"]["code"] == "target_month_not_fully_observable" and e_["sql_executed"] == [] and e_["connection_opened"] is False)
    anm = A.run_tool("anomaly_scan", start=S, as_of="2018-07-15", target_month="2018-06", metric="late_rate", baseline_months=3, k="3.0")
    check("anomaly_incomplete_last_month_excluded_from_series_and_baseline", anm["status"] == "ok" and "2018-07" in anm["exclusions"]["months_not_fully_observable"] and anm["baseline"]["used"] == ["2018-03", "2018-04", "2018-05"] and anm["metrics"].keys() == {"late_rate"} and anm["rule"]["k"] == "3.0" and all(int(r["baseline_n"]) == 3 for r in anm["metrics"].values()))

    # ------------------------------------------------------------------ 5. sales_decomp
    sec("5 sales_decomp — reviewer SQL per key + independent decomposition")
    PA, PB = ("2017-11-01", "2018-01-01"), ("2018-01-01", "2018-03-01")
    sd = A.run_tool("sales_decomp", start_a=PA[0], end_a=PA[1], start_b=PB[0], end_b=PB[1], as_of=AO)
    check("sales_status_ok", sd["status"] == "ok", refusal=sd.get("refusal"))
    qw = lambda s_, e_: f"o.order_status = 'delivered' AND o.order_delivered_customer_date IS NOT NULL AND o.order_delivered_customer_date < '{AO} 00:00:00' AND o.order_purchase_timestamp >= '{s_} 00:00:00' AND o.order_purchase_timestamp < '{e_} 00:00:00'"
    ra = live(f"""SELECT b.category AS category, b.translated_flag AS translated_flag, SUM(b.item_rows) AS qty, SUM(b.item_amount) AS amount, COUNT(DISTINCT o.order_id) AS orders
 FROM `{DB}`.bridge_order_category b JOIN `{DB}`.dwd_fact_order o ON o.order_id = b.order_id WHERE {qw(*PA)} GROUP BY b.category, b.translated_flag""", "sd_rows_a")
    rb = live(f"""SELECT b.category AS category, b.translated_flag AS translated_flag, SUM(b.item_rows) AS qty, SUM(b.item_amount) AS amount, COUNT(DISTINCT o.order_id) AS orders
 FROM `{DB}`.bridge_order_category b JOIN `{DB}`.dwd_fact_order o ON o.order_id = b.order_id WHERE {qw(*PB)} GROUP BY b.category, b.translated_flag""", "sd_rows_b")
    ca = one(f"""SELECT COALESCE(SUM(i.price),0) AS amount, COUNT(i.order_item_id) AS item_rows, COUNT(DISTINCT o.order_id) AS orders FROM `{DB}`.dwd_fact_order o JOIN `{DB}`.dwd_fact_order_item i ON i.order_id = o.order_id AND i.price_valid = 1 WHERE {qw(*PA)}""", "sd_ctl_a")
    cb = one(f"""SELECT COALESCE(SUM(i.price),0) AS amount, COUNT(i.order_item_id) AS item_rows, COUNT(DISTINCT o.order_id) AS orders FROM `{DB}`.dwd_fact_order o JOIN `{DB}`.dwd_fact_order_item i ON i.order_id = o.order_id AND i.price_valid = 1 WHERE {qw(*PB)}""", "sd_ctl_b")
    mine, mtot = r_decomp(ra, rb)
    trow = {(r["category_key"], int(r["translated_flag"])): r for r in sd["rows"]}
    ddiff = []
    for key in sorted(set(mine) | set(trow)):
        m_, t_ = mine.get(key), trow.get(key)
        if m_ is None or t_ is None:
            ddiff.append((key, "missing")); continue
        for mk, tk in (("qty_a", "qty_a"), ("qty_b", "qty_b"), ("amount_a", "amount_a"), ("amount_b", "amount_b"), ("delta", "delta"), ("volume", "volume_effect"), ("price", "price_effect"), ("residual", "residual"), ("new", "new_category_effect"), ("lost", "lost_category_effect")):
            if m_[mk] != Decimal(str(t_[tk])):
                ddiff.append((key, mk, str(m_[mk]), t_[tk]))
    FACTS["sales_recomputed"] = {"n_keys_python": len(mine), "n_keys_tool": len(trow), "n_diff": len(ddiff), "sample": ddiff[:4], "controls": {"a": {k: str(v) for k, v in ca.items()}, "b": {k: str(v) for k, v in cb.items()}}, "totals_python": {k: str(v) for k, v in mtot.items()}}
    check("sales_every_key_every_effect_equals_independent_decomposition", not ddiff and len(mine) == len(trow) == 70, **FACTS["sales_recomputed"])
    check("sales_period_totals_equal_independent_items_sql", Decimal(sd["amounts"]["amount_a"]) == dec(ca["amount"]) and Decimal(sd["amounts"]["amount_b"]) == dec(cb["amount"]) and sd["populations"]["item_rows_a"] == int(ca["item_rows"]) and sd["populations"]["item_rows_b"] == int(cb["item_rows"]) and sd["populations"]["orders_a"] == int(ca["orders"]) and sd["populations"]["orders_b"] == int(cb["orders"]))
    d_ = sd["decomposition"]; T = {k: Decimal(d_[k]) for k in ("volume_effect_total", "price_effect_total", "new_category_effect_total", "lost_category_effect_total", "residual_total")}
    tdiff = {k: str(abs(T[k] - mtot[mk])) for k, mk in (("volume_effect_total", "volume"), ("price_effect_total", "price"), ("new_category_effect_total", "new"), ("lost_category_effect_total", "lost"), ("residual_total", "residual"))}
    check("sales_totals_equal_python_within_prec50_summation_rounding_and_identity_unrounded", all(abs(T[k] - mtot[mk]) < Decimal("1e-30") for k, mk in (("volume_effect_total", "volume"), ("price_effect_total", "price"), ("new_category_effect_total", "new"), ("lost_category_effect_total", "lost"), ("residual_total", "residual"))) and abs(sum(T.values()) - Decimal(sd["amounts"]["delta"])) < Decimal("1e-9") and Decimal(sd["amounts"]["delta"]) == dec(cb["amount"]) - dec(ca["amount"]) == sum(Decimal(r["delta"]) for r in sd["rows"]), abs_diff=tdiff, note="per-row effects are exactly equal; totals are summed in different key orders under Decimal prec=50 so last-digit rounding may differ")
    check("sales_residual_per_row_within_tolerance", all(abs(Decimal(r["residual"])) < Decimal("1e-9") for r in sd["rows"]))
    news = sorted(r["category_key"] for r in sd["rows"] if "new_category" in r["classes"]); losts = sorted(r["category_key"] for r in sd["rows"] if "lost_category" in r["classes"]); both = [r for r in sd["rows"] if "present_both" in r["classes"]]
    check("sales_new_lost_present_both_classes_match_python", news == sorted(k[0] for k, v in mine.items() if v["class"] == "new_category") and losts == sorted(k[0] for k, v in mine.items() if v["class"] == "lost_category") and len(both) == sum(1 for v in mine.values() if v["class"] == "present_both") == 66 and len(news) == 3 and len(losts) == 1, new=news, lost=losts, n_both=len(both))
    unk = [r for r in sd["rows"] if r["category_key"] == "UNKNOWN"]; f0 = [r["category_key"] for r in sd["rows"] if int(r["translated_flag"]) == 0]
    FACTS["sales_flags"] = {"unknown": [(r["translated_flag"], r["amount_a"], r["amount_b"]) for r in unk], "flag0_keys": f0, "counts": sd["translated_flag_counts"]}
    check("sales_unknown_sentinel_flag_minus1_and_mixed_language_keys_exposed_as_stored", len(unk) == 1 and int(unk[0]["translated_flag"]) == -1 and "unknown_category" in unk[0]["classes"] and len(f0) == 1 and sd["translated_flag_counts"] == {"1": 68, "-1": 1, "0": 1} and all(set(r) >= {"category_key", "translated_flag"} and not ({"english_name", "category_name", "name_en"} & set(r)) for r in sd["rows"]))
    zc = [r for r in sd["rows"] if "zero_amount_period" in r["classes"]]
    FACTS["sales_zero_amount_period_rows"] = [(r["category_key"], r["translated_flag"], r["amount_a"], r["amount_b"], r["classes"]) for r in zc]
    check("sales_zero_amount_class_is_explicit_and_consistent", all((Decimal(r["amount_a"]) == 0 and "new_category" in r["classes"]) or (Decimal(r["amount_b"]) == 0 and "lost_category" in r["classes"]) for r in zc) and len(zc) == 4, rows=FACTS["sales_zero_amount_period_rows"])
    check("sales_orders_non_additive_lower_bound_and_time_travel", sum(int(r["orders"]) for r in ra) >= int(ca["orders"]) and sum(int(r["orders"]) for r in rb) >= int(cb["orders"]) and sd["exclusions"]["time_travel"] == [{"period": "A", "n_not_observable": 1, "n_missing_delivery_ts": 1, "n_delivered_on_or_after_asof": 0}] and all(v["ok"] for v in sd["verification"]), sum_a=sum(int(r["orders"]) for r in ra), ctl_a=int(ca["orders"]))
    # zero base period: A empty -> every B key is a new category; delta == amount_b
    sdz = A.run_tool("sales_decomp", start_a="2016-09-01", end_a="2016-09-15", start_b="2016-09-15", end_b="2016-10-15", as_of=AO)
    check("sales_zero_base_period_all_new_and_delta_equals_amount_b", sdz["status"] == "ok" and sdz["populations"]["n_categories_a"] == 0 and all("new_category" in r["classes"] for r in sdz["rows"]) and Decimal(sdz["amounts"]["amount_a"]) == 0 and Decimal(sdz["decomposition"]["new_category_effect_total"]) == Decimal(sdz["amounts"]["delta"]) == Decimal(sdz["amounts"]["amount_b"]) and Decimal(sdz["decomposition"]["volume_effect_total"]) == 0 == Decimal(sdz["decomposition"]["price_effect_total"]), refusal=sdz.get("refusal"))
    sde = A.run_tool("sales_decomp", start_a="2016-09-01", end_a="2016-09-02", start_b="2016-09-02", end_b="2016-09-03", as_of=AO)
    check("sales_both_periods_empty_is_empty_population", sde["status"] == "empty_population" and sde["rows"] == [] and all(v["ok"] for v in sde["verification"]), refusal=sde.get("refusal"))
    # present_both with qa == 0 but aa == 0 (zero qty) cannot occur on this DW; verify qty>0 whenever amount>0 in both periods
    check("sales_qty_positive_when_amount_positive_real_rows", all((int(r["qty"]) > 0) == (dec(r["amount"]) > 0) for r in ra + rb))

    # ------------------------------------------------------------------ 6. negatives / tamper (zero real connection)
    sec("6 refusals, drift, tamper (zero real connection)")
    def refused(env, code):
        return env["status"] == "refused" and env["refusal"]["code"] == code and env["sql_executed"] == [] and env["connection_opened"] is False and env["stage"] == "M6-B2"
    base = {"logistics_compare": dict(start=S, as_of=AO), "anomaly_scan": dict(start=S, as_of=AO, target_month="2017-11"), "sales_decomp": dict(start_a=PA[0], end_a=PA[1], start_b=PB[0], end_b=PB[1], as_of=AO)}
    bad = []
    for tool in A.B2_TOOLS:
        for kw in ({"sql": "SELECT 1"}, {"db": "commerce_dw"}, {"path": "C:/x"}, {"where": "1=1"}, {"out_dir": "../x"}, {"profile": "x"}, {"threshold": 0.5}, {"connection": "y"}, {"k": 2.5}, {"low_n": 20}):
            e_ = A.run_tool(tool, **base[tool], **kw)
            if not (e_["status"] == "refused" and e_["refusal"]["code"] in ("param_unknown", "low_n_invalid", "k_invalid") and e_["sql_executed"] == [] and e_["connection_opened"] is False):
                bad.append((tool, list(kw)[0], e_.get("refusal")))
    check("negative_free_sql_db_path_threshold_and_unlisted_params_refused_zero_connection", not bad, n_probes=30, bad=bad[:3])
    negs = [("logistics_compare", dict(start=S, as_of=AO, interval="normal_95"), "interval_invalid"), ("logistics_compare", dict(start=AO, as_of=S), "as_of_before_start"),
            ("anomaly_scan", dict(start=S, as_of=AO, target_month="2018-13"), "target_month_invalid"), ("anomaly_scan", dict(start=S, as_of=AO, target_month="2018-5"), "target_month_invalid"),
            ("anomaly_scan", dict(start=S, as_of=AO, target_month="2017-11", metric="refund_rate"), "metric_invalid"), ("anomaly_scan", dict(start=S, as_of=AO, target_month="2017-11", baseline_months=5), "baseline_months_invalid"),
            ("anomaly_scan", dict(start=S, as_of=AO, target_month="2017-11", k=2.5), "k_invalid"), ("anomaly_scan", dict(start=S, as_of=AO, target_month="2017-11", k="2.2"), "k_invalid"),
            ("sales_decomp", dict(start_a="2018-02-01", end_a="2018-01-01", start_b="2018-01-01", end_b="2018-03-01", as_of=AO), "period_window_invalid"),
            ("sales_decomp", dict(start_a="2018-01-01", end_a="2018-02-01", start_b="2018-01-15", end_b="2018-03-01", as_of=AO), "period_window_invalid"),
            ("sales_decomp", dict(start_a="2018-01-01", end_a="2018-02-01", start_b="2018-02-01", end_b="2018-03-01", as_of="2018-02-15"), "as_of_before_period_end")]
    nb = [(t, p, e_.get("refusal")) for t, p, code in negs for e_ in [A.run_tool(t, **p)] if not refused(e_, code)]
    check("negative_enum_window_month_period_refusals_zero_connection", not nb, n=len(negs), bad=nb[:3])
    e_ = A.run_tool("anomaly_scan", start=S, as_of=AO, target_month="2018-13")
    check("negative_invalid_month_is_validated_not_internal_error", refused(e_, "target_month_invalid"))
    e_ = A.run_tool("logistics_compare", start=S, as_of=AO, profile_path=os.path.join(LIVE, "__nonexistent_profile__.json"))
    check("negative_caller_profile_path_cannot_escape_factory", refused(e_, "factory_not_ready") and not os.path.exists(os.path.join(LIVE, "__nonexistent_profile__.json")))
    orig_dep = dict(A.DEPENDENCY_WITNESSES)
    try:
        A.DEPENDENCY_WITNESSES["services/sql/cand/m4_order_scope.sql"] = "0" * 64
        e_ = A.run_tool("anomaly_scan", start=S, as_of=AO, target_month="2017-11")
    finally:
        A.DEPENDENCY_WITNESSES.clear(); A.DEPENDENCY_WITNESSES.update(orig_dep)
    check("negative_view_definition_drift_refused_before_connection", refused(e_, "dependency_drift"), refusal=e_.get("refusal"))
    orig_vp = A._verified_parent
    try:
        dr = dict(orig_vp()); dr["parent_data_version"] = "f" * 64; A._verified_parent = lambda: dr
        e_ = A.run_tool("logistics_compare", start=S, as_of=AO)
    finally:
        A._verified_parent = orig_vp
    check("negative_dv_drift_refused_before_connection", refused(e_, "dv_drift"))
    executed = []

    class FakeCur:
        def execute(self, sql):
            executed.append(sql); self.description = [("x",)]; self._rows = []
        def fetchall(self):
            return self._rows
    class FakeConn:
        def cursor(self):
            return FakeCur()
        def close(self):
            pass
    rp_ = orig_vp()

    def fake_factory():
        return FakeConn()
    fake_factory.public_status = lambda: {"ready": True, "code": "OK", "user": "commerce_dev514_ro", "network_host": "127.0.0.1", "port": 9030, "plan_sha256": A.PLAN_SHA256_EXPECTED, "target": {"db": rp_["parent_db"], "data_version": rp_["parent_data_version"]}}
    orig_load = A.load_template
    try:
        stmts, trel, tsha = orig_load("sales_decomp")
        b1 = dict(stmts); b1["sd_period_a"] = stmts["sd_period_a"].replace("b.order_id = o.order_id", "b.order_id = o.order_id OR o.order_id IN (SELECT product_id FROM {CAND_DB}.dim_product)")
        A.load_template = lambda t, _b=b1: (_b, trel, tsha)
        eB = A.run_tool("sales_decomp", **base["sales_decomp"], connection_factory=fake_factory)
        stmts2, _, _ = orig_load("anomaly_scan")
        b2 = dict(stmts2); b2["an_orders"] = "DELETE FROM {CAND_DB}.dwd_fact_order WHERE order_id = 'x'"
        A.load_template = lambda t, _b=b2: (_b, trel, tsha)
        eC = A.run_tool("anomaly_scan", **base["anomaly_scan"], connection_factory=fake_factory)
        stmts3, _, _ = orig_load("logistics_compare")
        b3 = dict(stmts3); b3["log_groups"] = stmts3["log_groups"].replace("FROM {CAND_DB}.m4_v_order_scope s", "FROM {CAND_DB}.dim_category s")
        A.load_template = lambda t, _b=b3: (_b, trel, tsha)
        eD = A.run_tool("logistics_compare", **base["logistics_compare"], connection_factory=fake_factory)
    finally:
        A.load_template = orig_load
    check("negative_tampered_templates_guard_rejects_before_any_execute_or_connection", all(e_["refusal"]["code"] == "guard_rejected" and executed == [] and e_["connection_opened"] is False for e_ in (eB, eC, eD)), codes=[e_["refusal"] for e_ in (eB, eC, eD)])
    orig_val = A.validate_sql
    try:
        A.validate_sql = lambda sql, **kw: orig_val(sql, **{**kw, "allowed_views": frozenset(A.B1_OBJECTS)})
        e1 = A.run_tool("logistics_compare", **base["logistics_compare"]); e2 = A.run_tool("anomaly_scan", **base["anomaly_scan"]); e3 = A.run_tool("sales_decomp", **base["sales_decomp"])
    finally:
        A.validate_sql = orig_val
    check("negative_b1_only_whitelist_rejects_logistics_and_anomaly_zero_connection", refused(e1, "guard_rejected") and refused(e2, "guard_rejected"))
    check("sales_decomp_references_only_b1_objects_so_b1_whitelist_is_sufficient", e3["status"] in ("ok", "empty_population") and all(set(s_["guard"]["referenced_views"]) <= {f"{DB}.{o}" for o in A.B1_OBJECTS} for s_ in e3["provenance"]["sql"]), note="sales_decomp needs no B2 object; the B1-only-whitelist negative does not apply to it")
    # tampered control rows (scripted fake connection) -> control_mismatch, never status ok
    class SCur:
        def __init__(self):
            self.description = None; self._rows = []
        def execute(self, sql):
            executed.append(sql)
            if "COUNT(i.order_item_id) AS item_rows" in sql:      # controls (must be tested before the period branch: both mention COUNT(DISTINCT o.order_id) AS orders)
                self.description = [("amount",), ("item_rows",), ("orders",)]; self._rows = [("999.00", 12, 6)]      # amount control 999 != 130
            elif "COUNT(DISTINCT o.order_id) AS orders" in sql:      # sd_period_a/b
                self.description = [("category",), ("translated_flag",), ("qty",), ("amount",), ("orders",)]; self._rows = [("x", 1, 10, Decimal("100.00"), 5), ("y", 0, 2, Decimal("30.00"), 2)]
            elif "n_bridge_rows" in sql:
                self.description = [("n_bridge_rows",), ("n_bridge_order_category",)]; self._rows = [(2, 2)]
            elif "n_not_observable" in sql:
                self.description = [("period",), ("n_not_observable",), ("n_missing_delivery_ts",), ("n_delivered_on_or_after_asof",)]; self._rows = []
            else:
                self.description = [("x",)]; self._rows = []
        def fetchall(self):
            return self._rows
    class SConn:
        def cursor(self):
            return SCur()
        def close(self):
            pass
    sf = lambda: SConn(); sf.public_status = fake_factory.public_status
    executed.clear()
    e_ = A.run_tool("sales_decomp", **base["sales_decomp"], connection_factory=sf)
    check("tamper_tampered_control_rows_refused_by_reconciliation_not_status_ok", e_["status"] == "refused" and e_["refusal"]["code"] == "control_mismatch" and "rows" not in e_ and len(executed) > 0, refusal=e_.get("refusal"), n_executed=len(executed))
    # injected-factory provenance for NEW tools (scope R6): a consistent scripted fake yields status ok and is NOT flagged in the envelope
    class SCur2(SCur):
        def execute(self, sql):
            super().execute(sql)
            if "COUNT(i.order_item_id) AS item_rows" in sql:
                self._rows = [("130.00", 12, 6)]
    class SConn2:
        def cursor(self):
            return SCur2()
        def close(self):
            pass
    sf2 = lambda: SConn2(); sf2.public_status = fake_factory.public_status
    e2_ = A.run_tool("sales_decomp", **base["sales_decomp"], connection_factory=sf2)
    injected_flagged = any("inject" in k.lower() or "fixture" in k.lower() for k in e2_.get("provenance", {})) or any(k in e2_ for k in ("connection_factory_injected", "fixture", "synthetic"))
    FACTS["injected_factory_probe"] = {"status": e2_["status"], "refusal": e2_.get("refusal"), "flagged_in_envelope": injected_flagged, "note": "SYNTHETIC scripted rows through the documented test seam; this envelope is NOT a real-DW result and is recorded here only to show the seam is unflagged"}
    check("NB_injected_factory_for_new_tools_not_flagged_in_envelope_scope_R6_alternative_via_evidence", e2_["status"] == "ok" and injected_flagged is False, **{k: v for k, v in FACTS["injected_factory_probe"].items() if k != "note"}, note="non-blocking: scope allowed 'or explicitly distinguish fixtures in evidence'; all 5 evidence envelopes are real-factory stdout runs; recommend provenance flag in B5")

    # ------------------------------------------------------------------ 7. CLI in-process (stdout mode only; never --out-dir against a writable target)
    sec("7 CLI in-process (stdout mode)")
    import run_analysis as CLI
    buf = __import__("io").StringIO()
    from contextlib import redirect_stdout, redirect_stderr
    with redirect_stdout(buf):
        rc = CLI.main(["--tool", "sales_decomp", "--start-a", PA[0], "--end-a", PA[1], "--start-b", PB[0], "--end-b", PB[1], "--as-of", AO])
    q = json.loads(buf.getvalue())
    with open(os.path.join(LIVE, "cli_sales_decomp.stdout.json"), "w", encoding="utf-8") as fh:
        fh.write(buf.getvalue())
    check("cli_stdout_sales_decomp_reproduces_tool_numbers_without_bom", rc == 0 and q["status"] == "ok" and q["_cli"]["mode"] == "stdout" and q["_cli"]["out_file"] is None and Decimal(q["amounts"]["delta"]) == Decimal(sd["amounts"]["delta"]) and q["populations"]["n_keys_union"] == 70 and not open(os.path.join(LIVE, "cli_sales_decomp.stdout.json"), "rb").read().startswith(b"\xef\xbb\xbf"))
    frozen_ev = os.path.join(REPO, "docs", "implementation", "M6-B1", "implementation", "evidence", "rfm_segment_aa0841f6e4.json")
    sha_before = sha_file(frozen_ev)
    with redirect_stdout(__import__("io").StringIO()):
        rc = CLI.main(["--tool", "rfm_segment", "--start", "2016-01-01", "--as-of", "2018-12-01", "--out-dir", "docs/implementation/M6-B1/implementation/evidence"])
    check("cli_file_mode_refuses_to_overwrite_frozen_b1_evidence_no_write", rc == 2 and sha_file(frozen_ev) == sha_before)
    with redirect_stdout(__import__("io").StringIO()):
        rc = CLI.main(["--tool", "logistics_compare", "--start", S, "--as-of", AO, "--out-dir", LIVE])
    check("cli_out_dir_write_domain_not_expanded", rc == 2 and CLI.ALLOWED_OUT_DIRS == ("docs/implementation/M6-B1/implementation", "Temp/kb514_author/M6-B1/implementation") and not any(f.startswith("logistics_compare_") for f in os.listdir(LIVE)))
    rc = None
    try:
        with redirect_stdout(__import__("io").StringIO()), redirect_stderr(__import__("io").StringIO()):
            rc = CLI.main(["--tool", "anomaly_scan", "--start", S, "--as-of", AO, "--target-month", "2017-11", "--sql", "SELECT 1"])
    except SystemExit as ex:
        rc = ex.code
    check("cli_unknown_flag_rejected_by_argparse", rc not in (None, 0))

    # ------------------------------------------------------------------ 8. synthetic fixtures on pure functions (NOT real SQL)
    sec("8 synthetic fixtures on pure functions (NOT real SQL)")
    fx = []
    z = 1.959963984540054
    fx.append(("wilson_known_values_and_edges", all(abs(a - b) < 1e-3 for a, b in zip(A.wilson_interval(0, 10), (0.0, z * z / (10 + z * z)))) and abs(A.wilson_interval(10, 10)[0] - 10 / (10 + z * z)) < 1e-9 and abs(A.wilson_interval(10, 10)[1] - 1.0) < 1e-12 and A.wilson_interval(0, 0) == (None, None) and abs(A.wilson_interval(0, 1)[0]) < 1e-12 and abs(A.wilson_interval(1, 1)[1] - 1.0) < 1e-12 and abs(A.wilson_interval(1, 1)[0] - 1 / (1 + z * z)) < 1e-12))
    fx.append(("robust_rule_mad_zero_and_undefined", A.robust_rule(Decimal(5), [Decimal(0)] * 6, "2.5")["status"] == "constant_or_zero_scale" and A.robust_rule(Decimal(5), [Decimal(7)] * 6, "2.5")["anomaly"] is None and A.robust_rule(None, [Decimal(1), Decimal(2)], "2.5")["status"] == "undefined_denominator" and A.robust_rule(Decimal(1), [], "2.5")["status"] == "baseline_unavailable"))
    try:
        A.robust_rule(Decimal(1), [Decimal(1), None, Decimal(3)], "2.5"); none_base = "no error"
    except Exception as ex:
        none_base = type(ex).__name__
    fx.append(("NB_robust_rule_with_undefined_baseline_value_behaviour_recorded", True, {"observed": none_base}))
    FACTS["robust_rule_none_baseline_behaviour"] = none_base
    r = A.sales_decompose([{"category": "x", "translated_flag": 1, "qty": 3, "amount": Decimal(100), "orders": 1}], [{"category": "x", "translated_flag": 1, "qty": 4, "amount": Decimal(140), "orders": 1}])
    fx.append(("sales_nonterminating_division_identity", abs(r["rows"][0]["residual"]) < Decimal("1e-9") and r["conservation_ok"]))
    r = A.sales_decompose([{"category": "x", "translated_flag": 1, "qty": 0, "amount": Decimal(0), "orders": 0}], [{"category": "x", "translated_flag": 1, "qty": 5, "amount": Decimal(50), "orders": 3}])
    fx.append(("sales_zero_qty_base_period_present_both_price_carries_delta", r["rows"][0]["volume_effect"] == 0 and r["rows"][0]["price_effect"] == 50 and r["rows"][0]["residual"] == 0 and r["conservation_ok"]))
    try:
        A.sales_decompose([{"category": "x", "translated_flag": 1, "qty": 1, "amount": Decimal(1), "orders": 1}], [{"category": "x", "translated_flag": 0, "qty": 1, "amount": Decimal(1), "orders": 1}])
        fx.append(("sales_flag_change_between_periods_handled", True, {"observed": "no error (keys differ -> lost+new)"}))
    except Exception as ex:
        fx.append(("sales_flag_change_between_periods_handled", type(ex).__name__ == "SurfaceRefused", {"observed": type(ex).__name__}))
    for nm, ok, *rest in fx:
        check("fixture_" + nm, ok, synthetic=True, **(rest[0] if rest else {}))

    result = {"reviewer": "session-cc8eb927-dd3c-4f36-b519-df74dcfee266", "stage": "M6-B2", "actual_turn": 3, "db": DB, "checks": CHECKS, "facts": FACTS, "reviewer_sql_executed": SQLLOG,
              "n_checks": len(CHECKS), "n_failed": sum(1 for c in CHECKS if not c["ok"]), "failed_ids": [c["id"] for c in CHECKS if not c["ok"]], "n_synthetic_fixture_checks": sum(1 for c in CHECKS if c.get("synthetic"))}
    if _CONN is not None:
        try:
            _CONN.close()
        except Exception:
            pass
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=1, ensure_ascii=False, default=str)
    print(f"\n== {result['n_checks']} checks, {result['n_failed']} failed; {len(SQLLOG)} reviewer SQL statements; synthetic fixture checks: {result['n_synthetic_fixture_checks']}")
    print("failed:", result["failed_ids"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
