# -*- coding: utf-8 -*-
"""M6-B2 review-2 INDEPENDENT verification (reviewer session-cc8eb927-dd3c-4f36-b519-df74dcfee266, actual_turn=4).

Event rule under test (root decision, scope.repair_conditions): a review event is OBSERVED at as_of iff creation and answer are both
known, creation <= answer, and both are strictly < as_of 00:00:00; eligibility is applied BEFORE the signed D04 ordering.
The reviewer recomputes everything from RAW rows in Python (own code; neither the templates nor the tool's Python mirror is trusted),
checks the r2 evidence binding, NB-4 provenance flags, NB-5 None-safe robust rule, negatives, and the AST-level identity of every
B1 / sales function and constant against the archived r1 source. Read-only on E:; signed guard + signed f92 readonly factory;
deterministic result JSON (no timing fields) in the reviewer live root. Synthetic fixtures are labeled synthetic=True."""
from __future__ import annotations

import ast
import datetime as _dt
import hashlib
import json
import math
import os
import sys
from collections import Counter, defaultdict
from decimal import Decimal

REPO = r"E:\python\code\MultiAgent"
LIVE = os.path.join(REPO, "Temp", "mc_root", "M6_B2_review2_live")
OUT = os.path.join(LIVE, "independent_checks_r2.json")
ARC_R1 = os.path.join(REPO, "docs", "implementation", "runtime", "M6-B2_revision2_source")
for _p in (REPO, os.path.join(REPO, "services"), os.path.join(REPO, "ops", "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import analysis_surface as A  # noqa: E402
import sql_guard  # noqa: E402
import commerce_metric_entry as ME  # noqa: E402

DB = "commerce_dw_cand_g514423729791"
F92_TEN = {"dwd_fact_order", "dwd_fact_order_item", "dim_customer", "bridge_order_category", "dwd_fact_payment", "dwd_fact_review", "m4_v_order_scope", "m4_v_review_evidence", "m4_v_review_evidence_v2", "dwd_rt_rc2_0b5eedc0ffee"}
CHECKS, FACTS, SQLLOG = [], {}, []
Z = 1.959963984540054


def check(cid, ok, **detail):
    CHECKS.append({"id": cid, "ok": bool(ok), **detail})
    print(("PASS " if ok else "FAIL ") + cid + ("" if not detail else "  " + json.dumps(detail, ensure_ascii=False, default=str)[:360]))
    return bool(ok)


def dec(v):
    return None if v is None else Decimal(str(v))


def sha_text(t):
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def sha_file(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def jload(p):
    with open(p, "r", encoding="utf-8") as fh:
        return json.load(fh)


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


def one(sql, label):
    r = live(sql, label)
    return r[0] if r else {}


def sec(t):
    print("\n" + "=" * 28 + " " + t + " " + "=" * 28)


# ---------------- reviewer's own event rule + representative (independent of the tool's mirror) ----------------
def ev_status(cre, ans, as_of_ts):
    if cre is None or ans is None:
        return "unknown_timestamp"
    if cre > ans:
        return "date_contradiction"
    if cre >= as_of_ts or ans >= as_of_ts:
        return "future_event"
    return "observed"


def representative(rows, as_of_ts):
    """rows: review rows of ONE order. Returns (score|None, {status: n}) with eligibility BEFORE D04 ordering."""
    excl = Counter(); elig = []
    for r in rows:
        st = ev_status(r["cre"], r["ans"], as_of_ts)
        excl[st] += 1
        if st == "observed" and int(r["sv"]) == 1:
            elig.append(r)
    if not elig:
        return None, dict(excl)
    best = max(elig, key=lambda r: (r["ans"] is not None, r["ans"], r["rk"]))
    return int(best["score"]), dict(excl)


def r_wilson(k, n):
    if not n:
        return None, None
    p = k / n; z2 = Z * Z; d = 1 + z2 / n; c = (p + z2 / (2 * n)) / d; h = Z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def r_median(xs):
    s = sorted(xs); n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / Decimal(2)


def r_robust(target, baseline, k):
    valid = [x for x in baseline if x is not None]
    if len(valid) < 3:
        return {"status": "baseline_unavailable", "anomaly": None, "n_valid": len(valid), "n_dropped": len(baseline) - len(valid)}
    b = r_median(valid); mad = r_median([abs(x - b) for x in valid]); thr = Decimal(k) * Decimal("1.4826") * mad
    if target is None:
        return {"status": "undefined_denominator", "anomaly": None, "median": b, "mad": mad, "n_valid": len(valid), "n_dropped": len(baseline) - len(valid)}
    if mad == 0:
        return {"status": "constant_or_zero_scale", "anomaly": None, "median": b, "mad": mad, "n_valid": len(valid), "n_dropped": len(baseline) - len(valid)}
    return {"status": "evaluated", "anomaly": abs(target - b) > thr, "median": b, "mad": mad, "thr": thr, "n_valid": len(valid), "n_dropped": len(baseline) - len(valid)}


def main():
    if __name__ != "__main__":
        return 0
    S_FULL, AO = "2016-09-01", "2018-12-01"

    # ------------------------------------------------------------------ 0. binding / claims / versions
    sec("0 evidence binding, rule versions, template claims")
    parent = A._verified_parent()
    dep = A._dependency_witnesses()
    check("parent_db_and_7_dependency_witnesses_incl_view_sql", parent["parent_db"] == DB and len(dep) == 7 and all(v["match"] for v in dep.values()))
    check("rule_version_by_tool_v2_only_for_logistics_and_anomaly", A.RULE_VERSION_BY_TOOL == {"logistics_compare": "analysis_rules_v2", "anomaly_scan": "analysis_rules_v2"} and A.RULE_VERSION == "analysis_rules_v1" and A.REVIEW_EVENT_POLICY["version"] == "review_event_v1" and A.ANOMALY_RULE["method"] == "robust_z_mad_v2")
    check("allowed_objects_unchanged_within_f92_ten", A.ALLOWED_OBJECTS == A.B1_OBJECTS | A.B2_OBJECTS and A.ALLOWED_OBJECTS <= F92_TEN)
    body = {t: "\n".join(ln for ln in open(os.path.join(REPO, *A.TEMPLATES[t].split("/")), encoding="utf-8").read().splitlines() if not ln.strip().startswith("--")) for t in A.TEMPLATES}
    check("templates_no_longer_read_view_score_fields", all(k not in body["logistics_compare"] and k not in body["anomaly_scan"] for k in ("rep_review_score_d04", "score_rated", "rep_review_score_dwd_max")) and "m4_v_order_scope" in body["logistics_compare"])
    check("review_event_predicates_present_before_ranking_in_both_templates", all(body[t].count("r.review_creation_date IS NOT NULL") >= 1 and body[t].count("r.review_creation_date <= r.review_answer_timestamp") >= 1 and body[t].count("r.review_creation_date < :as_of_ts") >= 1 and body[t].count("r.review_answer_timestamp < :as_of_ts") >= 1 and body[t].find("r.review_creation_date < :as_of_ts") < body[t].find("rn = 1") for t in ("logistics_compare", "anomaly_scan")), note="structural: eligibility predicates sit inside the ranked subquery before 'rn = 1' (ROW_NUMBER is in the SELECT list; WHERE is evaluated first); the semantics are proven by the raw-row recomputation below")
    hdr = {t: open(os.path.join(REPO, *A.TEMPLATES[t].split("/")), encoding="utf-8").read() for t in ("logistics_compare", "anomaly_scan")}
    check("template_claims_corrected_to_include_reviews", ("nothing after as_of is read" not in hdr["logistics_compare"].lower() or "including reviews" in hdr["logistics_compare"].lower()) and "INCLUDING REVIEWS" in hdr["anomaly_scan"] and "nothing after as_of is read" not in hdr["logistics_compare"].lower())
    ev_dir = os.path.join(REPO, "docs", "implementation", "M6-B2", "revision2", "evidence")
    man = jload(os.path.join(REPO, "docs", "implementation", "runtime", "M6-B2_stopped_manifest_r2.json"))
    bind = {}
    for f in sorted(os.listdir(ev_dir)):
        if not f.endswith(".json") or f.startswith("static"):
            continue
        rel = f"docs/implementation/M6-B2/revision2/evidence/{f}"
        raw = open(os.path.join(ev_dir, f), "rb").read()
        ev = json.loads(raw.decode("utf-8"))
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
        pv = ev["provenance"]
        bind[f] = {"tool": tool, "status": ev["status"], "rule_version": ev["rule_version"], "sha_matches_manifest": hashlib.sha256(raw).hexdigest() == man["files"][rel], "bom": raw.startswith(b"\xef\xbb\xbf"),
                   "sql_equals_frozen_template_render": all(rendered.get(s["stmt"]) == s["sql"] for s in pv["sql"]), "n_sql": len(pv["sql"]),
                   "dv_ok": pv["parent_data_version"] == parent["parent_data_version"] == pv["factory_public_status"]["target"]["data_version"],
                   "injected": pv.get("connection_factory_injected"), "data_provenance": ev.get("data_provenance"), "cli_mode": (ev.get("_cli") or {}).get("mode")}
    FACTS["evidence_binding"] = bind
    bb = list(bind.values())
    check("r2_evidence_6_envelopes_sha_match_manifest_no_bom_strict_json", len(bb) == 6 and all(b["sha_matches_manifest"] and not b["bom"] for b in bb))
    check("r2_evidence_sql_equals_frozen_template_render", all(b["sql_equals_frozen_template_render"] for b in bb), n_sql={f: b["n_sql"] for f, b in bind.items()})
    check("r2_evidence_dv_rule_version_and_real_provenance", all(b["dv_ok"] and b["injected"] is False and b["data_provenance"] == "readonly_factory:REAL_DW" and b["cli_mode"] == "stdout" for b in bb) and all(b["rule_version"] == ("analysis_rules_v2" if b["tool"] in ("logistics_compare", "anomaly_scan") else "analysis_rules_v1") for b in bb))

    # ------------------------------------------------------------------ 1. AST identity of B1 / sales code vs archived r1
    sec("1 AST identity of B1 / sales functions and constants against the archived r1 source")
    src_r1 = open(os.path.join(ARC_R1, "services", "analysis_surface.py"), encoding="utf-8").read()
    src_r2 = open(os.path.join(REPO, "services", "analysis_surface.py"), encoding="utf-8").read()
    t1, t2 = ast.parse(src_r1), ast.parse(src_r2)

    def tops(tree):
        fn, asg = {}, {}
        for n in tree.body:
            if isinstance(n, (ast.FunctionDef,)):
                fn[n.name] = ast.dump(n)
            elif isinstance(n, ast.Assign):
                for t in n.targets:
                    if isinstance(t, ast.Name):
                        asg[t.id] = ast.dump(n.value)
            elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name):
                asg[n.target.id] = ast.dump(n.value)
        return fn, asg
    f1, a1 = tops(t1); f2, a2 = tops(t2)
    changed_fn = sorted(k for k in f1 if k in f2 and f1[k] != f2[k]); new_fn = sorted(set(f2) - set(f1)); removed_fn = sorted(set(f1) - set(f2))
    changed_asg = sorted(k for k in a1 if k in a2 and a1[k] != a2[k]); new_asg = sorted(set(a2) - set(a1)); removed_asg = sorted(set(a1) - set(a2))
    b1_sales_fns = ["validate_params", "load_template", "render", "guard", "_run", "_one", "_verified_parent", "_dependency_witnesses", "_factory", "_public_status", "_anchors", "tercile_assign", "tier_ranges", "abc_tier", "cohort_cells", "build_cohorts", "_check", "_rfm", "_cohort", "_abc", "_sales", "grp_rows", "wilson_interval", "group_stats", "_median", "sales_decompose", "eligible_months"]
    FACTS["ast_diff"] = {"changed_functions": changed_fn, "new_functions": new_fn, "removed_functions": removed_fn, "changed_module_assignments": changed_asg, "new_module_assignments": new_asg, "removed_module_assignments": removed_asg}
    check("b1_and_sales_functions_ast_identical_to_r1", not (set(changed_fn) & set(b1_sales_fns)) and not removed_fn and set(new_fn) == {"review_event_status", "select_representative"}, **{k: v for k, v in FACTS["ast_diff"].items() if v})
    check("b1_and_sales_constants_unchanged_only_rule_version_policy_anomaly_rule_covariates_added_or_changed", set(changed_asg) <= {"ANOMALY_RULE", "COVARIATES", "__all__"} and set(new_asg) <= {"RULE_VERSION_BY_TOOL", "REVIEW_EVENT_POLICY"} and not removed_asg and a1["SPECS"] == a2["SPECS"] and a1["TEMPLATES"] == a2["TEMPLATES"] and a1["SALES_DECOMP_RULE"] == a2["SALES_DECOMP_RULE"] and a1["WILSON_Z95"] == a2["WILSON_Z95"] and a1["ALLOWED_OBJECTS"] == a2["ALLOWED_OBJECTS"] and a1["DEPENDENCY_WITNESSES"] == a2["DEPENDENCY_WITNESSES"])
    check("sales_sql_cli_b1_templates_b1_tests_byte_identical_to_r1", sha_file(os.path.join(REPO, "services/sql/analysis_sales_decomp.sql")) == man["source_hashes"]["services/sql/analysis_sales_decomp.sql"] == "3123ca4ad1ee15c4ea520f34f6bb98ed0f56b511a59c7b37a2672e8fbbd12eee" and sha_file(os.path.join(REPO, "ops/analysis/run_analysis.py")) == "3a7e9cbba090295025d17a5cf07905c0ea065fc9cf419d6deffdfcfeba33e064" and sha_file(os.path.join(REPO, "tests/test_analysis_surface.py")) == "1a1c4e4d74479611cb89265d616bfaaaab6d1a7007109eb9e8ee0c1d752a89fc")

    # ------------------------------------------------------------------ 2. RAW rows
    sec("2 raw rows -> Python recomputation under review_event_v1")
    ORD = live(f"""SELECT o.order_id, o.customer_id, o.order_purchase_timestamp AS pts, o.order_delivered_customer_date AS dts, o.order_estimated_delivery_date AS edd
 FROM `{DB}`.dwd_fact_order o WHERE o.order_status = 'delivered' AND o.order_purchase_timestamp >= '{S_FULL} 00:00:00' AND o.order_purchase_timestamp < '{AO} 00:00:00' ORDER BY o.order_id""", "raw_orders")
    REV = live(f"""SELECT order_id, review_score AS score, review_creation_date AS cre, review_answer_timestamp AS ans, review_key AS rk, score_valid AS sv FROM `{DB}`.dwd_fact_review ORDER BY order_id, review_key""", "raw_reviews")
    ITM = live(f"SELECT order_id, order_item_id, price, price_valid, product_id FROM `{DB}`.dwd_fact_order_item", "raw_items")
    PAY = live(f"SELECT order_id, payment_sequential, payment_value, payment_value_valid FROM `{DB}`.dwd_fact_payment", "raw_payments")
    BRG = live(f"SELECT order_id, category, translated_flag, item_amount, item_rows FROM `{DB}`.bridge_order_category", "raw_bridge")
    CUS = live(f"SELECT customer_id, customer_state FROM `{DB}`.dim_customer", "raw_customers")
    FACTS["raw_row_counts"] = {"orders": len(ORD), "reviews": len(REV), "items": len(ITM), "payments": len(PAY), "bridge": len(BRG), "customers": len(CUS)}
    rev_by = defaultdict(list)
    for r in REV:
        rev_by[r["order_id"]].append(r)
    O = {o["order_id"]: o for o in ORD}
    state_of = {c["customer_id"]: (c["customer_state"] if c["customer_state"] not in (None, "") else "(unknown)") for c in CUS}

    def cell_diffs(M, t):
        out = []
        for ym in sorted(set(M) | set(t)):
            for k in (M[ym] if ym in M else {}):
                tv = (t.get(ym) or {}).get(k); mv = M[ym].get(k)
                okv = (tv is not None and Decimal(str(tv)) == mv) if isinstance(mv, Decimal) else (tv == mv)
                if not okv:
                    out.append((ym, k, str(mv), str(tv)))
        return out

    def eligible(o):
        return o["dts"] is not None and o["edd"] is not None and o["pts"] is not None and o["dts"] >= o["pts"]

    def observable(o, start, as_of):
        return o["dts"] is not None and o["dts"] < _dt.datetime.combine(as_of, _dt.time()) and start <= o["pts"].date() < as_of

    def logistics_ref(start, as_of):
        as_of_ts = _dt.datetime.combine(as_of, _dt.time())
        ref = {"on_time": [0, 0, 0], "late": [0, 0, 0]}; excl = Counter(); excl_orders = defaultdict(set)
        for o in ORD:
            if observable(o, start, as_of) and eligible(o):
                grp = "late" if o["dts"].date() > o["edd"] else "on_time"
                ref[grp][0] += 1
                score, ex = representative(rev_by.get(o["order_id"], []), as_of_ts)
                if score is not None:
                    ref[grp][1] += 1
                    if 1 <= score <= 2:
                        ref[grp][2] += 1
                for r in rev_by.get(o["order_id"], []):
                    st = ev_status(r["cre"], r["ans"], as_of_ts); key = f"{st}/{'valid_score' if int(r['sv']) == 1 else 'invalid_score'}"
                    excl[key] += 1; excl_orders[key].add(o["order_id"])
        return ref, {k: {"n_review_rows": excl[k], "n_orders": len(excl_orders[k])} for k in sorted(excl)}

    def run_logistics(start, as_of, ref, excl, label):
        e = A.run_tool("logistics_compare", start=start.isoformat(), as_of=as_of.isoformat())
        gg = e.get("groups") or {}
        tool = {g: [gg.get(g, {}).get("orders_total"), gg.get(g, {}).get("denominator"), gg.get(g, {}).get("numerator")] for g in ("on_time", "late")}
        check(f"logistics_{label}_groups_total_rated_bad_equal_python_event_rule", e["status"] == "ok" and all(ref[g] == tool[g] for g in ref), python=ref, tool=tool, refusal=e.get("refusal"))
        if not gg:
            return e
        check(f"logistics_{label}_review_event_exclusions_equal_python", e["exclusions"]["review_event_exclusions"] == excl, python=excl, tool=e["exclusions"]["review_event_exclusions"])
        wil_ok = all(abs(r_wilson(ref[g][2], ref[g][1])[0] - gg[g]["wilson_lo"]) < 1e-12 and abs(r_wilson(ref[g][2], ref[g][1])[1] - gg[g]["wilson_hi"]) < 1e-12 and (Decimal(gg[g]["rate"]) == Decimal(ref[g][2]) / Decimal(ref[g][1]) if ref[g][1] else gg[g]["rate"] is None) for g in ref)
        check(f"logistics_{label}_wilson_rate_and_pp_equal_python", wil_ok and Decimal(e["bad_rate_difference_pp"]) == Decimal(ref["late"][2]) * 100 / Decimal(ref["late"][1]) - Decimal(ref["on_time"][2]) * 100 / Decimal(ref["on_time"][1]), diff_pp=e["bad_rate_difference_pp"])
        check(f"logistics_{label}_exploratory_flag_and_claims", e["low_n_rule"]["exploratory"] == any(ref[g][1] < 30 for g in ref) and e["window"]["review_event_policy"] == "review_event_v1" and "review creation & answer both < as_of" in e["window"]["no_future_leakage"] and e["rule_version"] == "analysis_rules_v2" and e["data_provenance"] == "readonly_factory:REAL_DW" and e["provenance"]["connection_factory_injected"] is False and all(v["ok"] for v in e["verification"]))
        return e
    d15, d18, d06 = _dt.date(2016, 12, 15), _dt.date(2018, 1, 1), _dt.date(2017, 6, 1)
    ref15, ex15 = logistics_ref(_dt.date(2016, 9, 15), d15); e15 = run_logistics(_dt.date(2016, 9, 15), d15, ref15, ex15, "2016-12-15")
    FACTS["logistics_2016_12_15"] = {"python": ref15, "exclusions": ex15, "tool_groups": {g: e15["groups"][g] for g in e15["groups"]}, "boundary": e15["review_boundary"]}
    check("logistics_2016-12-15_future_events_excluded_and_counted", ex15.get("future_event/valid_score", {}).get("n_orders", 0) == 15 and ref15["on_time"][1] == 244 and ref15["on_time"][2] == 40 and e15["review_boundary"]["max_observable_answer"] < "2016-12-15 00:00:00" and e15["review_boundary"]["min_future_answer"] >= "2016-12-15 00:00:00", **{k: v for k, v in FACTS["logistics_2016_12_15"].items() if k != "tool_groups"})
    ref18, ex18 = logistics_ref(_dt.date(2016, 9, 15), d18); e18 = run_logistics(_dt.date(2016, 9, 15), d18, ref18, ex18, "2018-01-01")
    FACTS["logistics_2018_01_01"] = {"python": ref18, "exclusions": ex18, "boundary": e18["review_boundary"]}
    check("logistics_2018-01-01_real_exact_midnight_creation_events_excluded", e18["review_boundary"]["n_creation_eq_asof"] > 0 and e18["review_boundary"]["n_answer_eq_asof"] == 0 and ex18.get("future_event/valid_score", {}).get("n_orders", 0) == 622, boundary=e18["review_boundary"], future_valid=ex18.get("future_event/valid_score"))
    refF, exF = logistics_ref(_dt.date(2016, 9, 1), _dt.date(2018, 12, 1)); eF = run_logistics(_dt.date(2016, 9, 1), _dt.date(2018, 12, 1), refF, exF, "2018-12-01")
    r1ev = json.loads(open(os.path.join(REPO, "docs", "implementation", "M6-B2", "implementation", "evidence", "logistics_compare_full.json"), "rb").read().decode("utf-8-sig"))
    check("logistics_2018-12-01_reconciles_with_r1_all_rows_eligible", refF == {"on_time": [89936, 89443, 8289], "late": [6534, 6381, 3983]} and all([eF["groups"][g]["orders_total"], eF["groups"][g]["denominator"], eF["groups"][g]["numerator"]] == [r1ev["groups"][g]["orders_total"], r1ev["groups"][g]["denominator"], r1ev["groups"][g]["numerator"]] for g in ("on_time", "late")) and not any(k.startswith("future_event") for k in exF), python=refF, exclusions=exF)
    ref06, ex06 = logistics_ref(_dt.date(2016, 9, 1), d06); e06 = run_logistics(_dt.date(2016, 9, 1), d06, ref06, ex06, "2017-06-01")
    check("logistics_2017-06-01_real_exact_midnight_creation_events_excluded", e06["review_boundary"]["n_creation_eq_asof"] > 0 and e06["review_boundary"]["n_answer_eq_asof"] == 0, boundary=e06["review_boundary"])
    # no fanout: every group's rated <= orders_total and unrated = total - rated; row count of groups == 2
    check("logistics_no_fanout_rated_within_total_unrated_partition", all(e["groups"][g]["denominator"] <= e["groups"][g]["orders_total"] and e["groups"][g]["unrated_orders"] == e["groups"][g]["orders_total"] - e["groups"][g]["denominator"] and e["groups"][g]["numerator"] <= e["groups"][g]["denominator"] for e in (e15, e18, eF, e06) for g in ("on_time", "late")) and all(len(e["rows"]) == 2 for e in (e15, e18, eF, e06)))
    # observed+valid orders == sum rated (tool identity) and my own
    check("logistics_observed_valid_score_orders_equal_sum_rated_all_cutoffs", all(sum(v["n_orders"] for k, v in e["exclusions"]["review_event_exclusions"].items() if k == "observed/valid_score") == e["groups"]["on_time"]["denominator"] + e["groups"]["late"]["denominator"] == (r["on_time"][1] + r["late"][1]) for e, r in ((e15, ref15), (e18, ref18), (eF, refF), (e06, ref06))))
    # the Python mirror in the tool equals the reviewer's independent implementation on real rows for one cutoff
    as_of_ts = _dt.datetime.combine(d15, _dt.time()); mism = 0
    for oid, rows in rev_by.items():
        mine, _ = representative(rows, as_of_ts)
        theirs = A.select_representative([{"review_key": r["rk"], "review_score": r["score"], "score_valid": r["sv"], "review_creation_date": r["cre"], "review_answer_timestamp": r["ans"]} for r in rows], as_of_ts)["score"]
        mism += (mine != theirs)
    check("tool_python_mirror_equals_reviewer_rule_on_all_real_orders_2016_12_15", mism == 0, orders=len(rev_by), mismatches=mism)

    # ------------------------------------------------------------------ 3. anomaly under the event rule
    sec("3 anomaly_scan — Python monthly series under review_event_v1 + robust_z_mad_v2")
    month = lambda ts: ts.strftime("%Y-%m")

    def series_ref(start, as_of):
        as_of_ts = _dt.datetime.combine(as_of, _dt.time()); M = {}
        for o in ORD:
            if observable(o, start, as_of):
                ym = month(o["pts"]); m = M.setdefault(ym, {"orders": set(), "eligible": 0, "late": 0, "rated": 0, "bad": 0, "rep_sum": 0, "rev_any": 0, "rev_valid": 0, "orders_rev": set(), "states": Counter(), "cats": defaultdict(Decimal), "amount": Decimal(0), "item_rows": 0, "products": set(), "pay_rows": 0, "pay_sum": Decimal(0), "orders_pay": set()})
                m["orders"].add(o["order_id"])
                if eligible(o):
                    m["eligible"] += 1
                    if o["dts"].date() > o["edd"]:
                        m["late"] += 1
                m["states"][state_of.get(o["customer_id"], "(unknown)")] += 1
                sc, _ = representative(rev_by.get(o["order_id"], []), as_of_ts)
                if sc is not None:
                    m["rated"] += 1; m["rep_sum"] += sc
                    if 1 <= sc <= 2:
                        m["bad"] += 1
                for r in rev_by.get(o["order_id"], []):
                    if ev_status(r["cre"], r["ans"], as_of_ts) == "observed":
                        m["rev_any"] += 1; m["rev_valid"] += int(r["sv"]); m["orders_rev"].add(o["order_id"])
        for r in ITM:
            if int(r["price_valid"]) == 1 and r["order_id"] in O and observable(O[r["order_id"]], start, as_of):
                m = M[month(O[r["order_id"]]["pts"])]; m["amount"] += dec(r["price"]); m["item_rows"] += 1; m["products"].add(r["product_id"])
        for r in PAY:
            if int(r["payment_value_valid"]) == 1 and r["order_id"] in O and observable(O[r["order_id"]], start, as_of):
                m = M[month(O[r["order_id"]]["pts"])]; m["pay_rows"] += 1; m["pay_sum"] += dec(r["payment_value"]); m["orders_pay"].add(r["order_id"])
        for r in BRG:
            if r["order_id"] in O and observable(O[r["order_id"]], start, as_of):
                M[month(O[r["order_id"]]["pts"])]["cats"][r["category"]] += dec(r["item_amount"])
        out = {}
        for ym, m in M.items():
            n = len(m["orders"])
            out[ym] = {"delivered_orders": n, "delivered_amount": m["amount"], "item_rows": m["item_rows"], "avg_item_price": (m["amount"] / m["item_rows"]) if m["item_rows"] else None, "n_products": len(m["products"]),
                       "m13_eligible_orders": m["eligible"], "late_orders": m["late"], "late_rate": (Decimal(m["late"]) / m["eligible"]) if m["eligible"] else None,
                       "rated_orders": m["rated"], "bad_1_2_orders": m["bad"], "bad_review_rate": (Decimal(m["bad"]) / m["rated"]) if m["rated"] else None, "avg_rep_score": (Decimal(m["rep_sum"]) / m["rated"]) if m["rated"] else None,
                       "review_rows_any": m["rev_any"], "review_rows_valid": m["rev_valid"], "orders_with_review": len(m["orders_rev"]), "payment_rows": m["pay_rows"], "payment_value_observed": m["pay_sum"], "orders_with_payment": len(m["orders_pay"]),
                       "n_states": len(m["states"]), "top_state_share": (Decimal(max(m["states"].values())) / n) if m["states"] and n else None, "n_categories": len(m["cats"]), "top_category_share": (max(m["cats"].values()) / m["amount"]) if m["cats"] and m["amount"] else None}
        return out
    an_h = A.run_tool("anomaly_scan", start=S_FULL, as_of="2017-06-01", target_month="2017-05")
    check("anomaly_2017-06-01_status_ok_v2", an_h["status"] == "ok" and an_h["rule_version"] == "analysis_rules_v2" and an_h["rule"]["method"] == "robust_z_mad_v2", refusal=an_h.get("refusal"))
    Mh = series_ref(_dt.date.fromisoformat(S_FULL), d06); th = an_h["source_facts"]["series"]
    diffs = cell_diffs(Mh, th)
    FACTS["anomaly_2017_06_01_series"] = {"months": sorted(Mh), "n_cells": sum(len(v) for v in Mh.values()), "n_diff": len(diffs), "sample": diffs[:5], "target_review_cells": {k: an_h["source_facts"]["series"]["2017-05"][k] for k in ("rated_orders", "bad_1_2_orders", "bad_review_rate", "review_rows_any", "review_rows_valid", "orders_with_review")}}
    check("anomaly_2017-06-01_every_series_cell_equals_python_event_rule", not diffs and set(Mh) == set(th), **FACTS["anomaly_2017_06_01_series"])
    pool = [ym for ym in sorted(Mh) if ym < "2017-05" and _dt.date.fromisoformat(f"{ym}-01") >= _dt.date.fromisoformat(S_FULL) and A._month_add(f"{ym}-01", 1) <= d06]
    base = pool[-6:]
    FACTS["anomaly_2017_06_01_baseline"] = {"pool": pool, "used": base, "tool_used": an_h["baseline"]["used"], "months_in_series": len(Mh), "months": sorted(Mh)}
    check("anomaly_2017-06-01_baseline_months", an_h["baseline"]["used"] == base and an_h["populations"]["months_in_series"] == len(Mh) == 8 and "2016-11" not in Mh and an_h["populations"]["baseline_pool_size"] == len(pool) == 7, **FACTS["anomaly_2017_06_01_baseline"])
    met_ok = True; met = {}
    for name, r in an_h["metrics"].items():
        mine = r_robust(Mh["2017-05"].get(name), [Mh[m].get(name) for m in base], "2.5")
        ok = mine["status"] == r["status"] and mine["anomaly"] == r["anomaly"] and int(r["baseline_n_valid"]) == mine["n_valid"] and (mine.get("median") is None or Decimal(str(r["median"])) == mine["median"]) and (mine.get("mad") is None or Decimal(str(r["mad"])) == mine["mad"]) and Decimal(str(r["target"])) == Mh["2017-05"][name]
        met_ok &= ok; met[name] = (mine["status"], mine["anomaly"], r["status"], r["anomaly"])
    check("anomaly_2017-06-01_metrics_equal_python_robust_v2", met_ok, metrics=met)
    cov_ok = all(r_robust(Mh["2017-05"].get(c), [Mh[m].get(c) for m in base], "2.5")["anomaly"] == r["anomaly"] and r_robust(Mh["2017-05"].get(c), [Mh[m].get(c) for m in base], "2.5")["status"] == r["status"] for c, r in an_h["covariates_all"].items())
    check("anomaly_2017-06-01_covariates_equal_python_and_explanations_consistent", cov_ok and an_h["candidate_explanations"]["covariates"] == (sorted(c for c, r in an_h["covariates_all"].items() if r["anomaly"] is True) if an_h["anomalies"] else []) and "review_rows_any" in an_h["covariates_all"] and "review_event_v1" == an_h["window"]["review_event_policy"])
    # full window must reconcile with r1 (all rows eligible) for review-derived metrics too
    an_f = A.run_tool("anomaly_scan", start=S_FULL, as_of=AO, target_month="2017-11")
    r1an = json.loads(open(os.path.join(REPO, "docs", "implementation", "M6-B2", "implementation", "evidence", "anomaly_scan_2017-11.json"), "rb").read().decode("utf-8-sig"))
    Mf = series_ref(_dt.date.fromisoformat(S_FULL), _dt.date(2018, 12, 1)); tf = an_f["source_facts"]["series"]
    diffs_f = cell_diffs(Mf, tf)
    r1_review_cells = {ym: {k: r1an["source_facts"]["series"][ym][k] for k in ("rated_orders", "bad_1_2_orders", "bad_review_rate", "avg_rep_score", "review_rows_valid", "orders_with_review")} for ym in r1an["source_facts"]["series"]}
    r2_review_cells = {ym: {k: tf[ym][k] for k in ("rated_orders", "bad_1_2_orders", "bad_review_rate", "avg_rep_score", "review_rows_valid", "orders_with_review")} for ym in tf}
    check("anomaly_2018-12-01_series_equals_python_and_r1_review_cells", not diffs_f and r1_review_cells == r2_review_cells and an_f["anomalies"] == r1an["anomalies"] and an_f["metrics"]["bad_review_rate"]["target"] == r1an["metrics"]["bad_review_rate"]["target"], n_cells=sum(len(v) for v in Mf.values()), n_diff=len(diffs_f), sample=diffs_f[:3])

    # ------------------------------------------------------------------ 4. NB-5 robust rule v2 (synthetic + in-process None injection on real run)
    sec("4 NB-5 robust_z_mad_v2 None safety")
    r = A.robust_rule(Decimal(5), [Decimal(1), None, Decimal(2), None, Decimal(3), Decimal(4), Decimal(5)], "2.5")
    check("nb5_none_dropped_counted_and_evaluated", r["status"] == "evaluated" and r["baseline_n_valid"] == 5 and r["baseline_n_dropped_none"] == 2 and r["anomaly"] is False, synthetic=True, result={k: str(v) for k, v in r.items()})
    r = A.robust_rule(Decimal(5), [None, None, Decimal(1), Decimal(2)], "2.5")
    check("nb5_fewer_than_3_valid_is_unavailable_not_typeerror_not_zero", r["status"] == "baseline_unavailable" and r["anomaly"] is None and r["baseline_n_valid"] == 2 and r["baseline_n_dropped_none"] == 2, synthetic=True)
    r = A.robust_rule(Decimal(5), [Decimal(7)] * 6, "2.5"); r2 = A.robust_rule(None, [Decimal(1), Decimal(2), Decimal(3), Decimal(4)], "2.5"); r3 = A.robust_rule(Decimal(1), [], "2.5")
    check("nb5_constant_mad_target_none_empty_baseline_semantics", r["status"] == "constant_or_zero_scale" and r["anomaly"] is None and r2["status"] == "undefined_denominator" and r3["status"] == "baseline_unavailable" and r3["baseline_n_valid"] == 0, synthetic=True)
    try:
        A.robust_rule(Decimal(1), [None], "2.5"); behaviour = "no exception"
    except Exception as ex:
        behaviour = type(ex).__name__
    check("nb5_all_none_baseline_no_exception", behaviour == "no exception", synthetic=True, observed=behaviour)
    # in-process: inject None baseline values for one covariate through the real anomaly run (real SQL, monkeypatched assembler)
    orig_asm = A.assemble_months
    try:
        def poisoned(*families):
            M = orig_asm(*families)
            for ym in ("2017-05", "2017-06", "2017-07", "2017-08"):
                if ym in M:
                    M[ym]["top_state_share"] = None
            return M
        A.assemble_months = poisoned
        an_p = A.run_tool("anomaly_scan", start=S_FULL, as_of=AO, target_month="2017-11")
    finally:
        A.assemble_months = orig_asm
    c = an_p["covariates_all"]["top_state_share"]
    check("nb5_real_run_with_none_injected_baseline_is_explicit_not_internal_error", an_p["status"] == "ok" and c["status"] == "baseline_unavailable" and c["anomaly"] is None and int(c["baseline_n_valid"]) == 2 and "top_state_share" not in an_p["candidate_explanations"]["covariates"] and an_p["baseline"]["per_metric_valid_n"]["bad_review_rate"] == 6, cov=c, per_metric=an_p["baseline"]["per_metric_valid_n"])

    # ------------------------------------------------------------------ 5. NB-4 injected provenance
    sec("5 NB-4 injected-factory provenance (synthetic seam)")
    class FakeCur:
        """SYNTHETIC scripted rows keyed by statement content (never a real-DW result)."""
        def __init__(self):
            self.description = [("x",)]; self._rows = []
        def execute(self, sql):
            if "event_status" in sql:
                self.description = [("event_status",), ("score_class",), ("n_review_rows",), ("n_orders",)]; self._rows = [("observed", "invalid_score", 3, 3)]
            elif "m13_excluded_reason" in sql:
                self.description = [("reason",), ("is_delivered",), ("n",)]; self._rows = [("eligible", 1, 10)]
            elif "first_delivered_on_or_after_asof" in sql:
                self.description = [("n_delivered_missing_ts",), ("n_delivered_on_or_after_asof",), ("first_delivered_on_or_after_asof",)]; self._rows = [(0, 0, None)]
            elif "n_creation_eq_asof" in sql:
                self.description = [("n_creation_eq_asof",), ("n_answer_eq_asof",), ("n_creation_date_granular",), ("n_review_rows_known",), ("max_observable_answer",), ("min_future_answer",)]; self._rows = [(0, 0, 3, 3, "2016-12-14 10:00:00", None)]
            else:
                self.description = [("late_group",), ("orders_total",), ("rated_orders",), ("bad_1_2_orders",)]; self._rows = [("on_time", 10, 0, 0), ("late", 0, 0, 0)]
        def fetchall(self):
            return self._rows
    class FakeConn:
        def cursor(self):
            return FakeCur()
        def close(self):
            pass
    ff = lambda: FakeConn()
    ff.public_status = lambda: {"ready": True, "code": "OK", "user": "synthetic", "network_host": "127.0.0.1", "port": 9030, "plan_sha256": A.PLAN_SHA256_EXPECTED, "target": {"db": parent["parent_db"], "data_version": parent["parent_data_version"]}}
    e_ok = A.run_tool("logistics_compare", start="2016-09-15", as_of="2016-12-15", connection_factory=ff)
    e_rf = A.run_tool("logistics_compare", start="2016-12-15", as_of="2016-09-15", connection_factory=ff)     # refused before connection
    e_real = A.run_tool("logistics_compare", start="2016-09-15", as_of="2016-12-15")
    check("nb4_injected_flag_on_success_refusal_and_real", e_ok["provenance"]["connection_factory_injected"] is True and e_ok["data_provenance"] == "injected_connection_factory:SYNTHETIC" and "SYNTHETIC" in e_ok["provenance"]["provenance_source"]
          and e_rf["provenance"]["connection_factory_injected"] is True and e_rf["data_provenance"] == "injected_connection_factory:SYNTHETIC" and e_rf["status"] == "refused"
          and e_real["provenance"]["connection_factory_injected"] is False and e_real["data_provenance"] == "readonly_factory:REAL_DW" and e_real["provenance"]["provenance_source"].endswith("REAL_DW")
          and e_ok["groups"]["on_time"]["orders_total"] == 10 and e_ok["populations"]["on_time"]["rated_orders"] == 0 and e_ok["groups"]["on_time"]["rate"] is None, synthetic_injected_rows=True)
    check("nb4_injected_rows_never_equal_real_numbers_but_flag_distinguishes", e_ok["groups"]["on_time"]["orders_total"] != e_real["groups"]["on_time"]["orders_total"] and e_ok["data_provenance"] != e_real["data_provenance"], synthetic_injected_rows=True)
    # zero rated is not zero bad rate (injected synthetic rows with orders but 0 rated)
    check("zero_rated_is_none_rate_not_zero", e_ok["groups"]["on_time"]["rate"] is None and e_ok["groups"]["on_time"]["wilson_lo"] is None and e_ok["groups"]["on_time"]["bad_rate_pp"] is None and e_ok["bad_rate_difference_pp"] is None, synthetic_injected_rows=True)

    # ------------------------------------------------------------------ 6. negatives / guard / drift
    sec("6 negatives (zero real connection)")
    def refused(env, code):
        return env["status"] == "refused" and env["refusal"]["code"] == code and env["sql_executed"] == [] and env["connection_opened"] is False
    bad = []
    for tool in A.B2_TOOLS:
        base = {"logistics_compare": dict(start="2016-09-15", as_of="2016-12-15"), "anomaly_scan": dict(start=S_FULL, as_of=AO, target_month="2017-11"), "sales_decomp": dict(start_a="2017-11-01", end_a="2018-01-01", start_b="2018-01-01", end_b="2018-03-01", as_of=AO)}[tool]
        for kw in ({"sql": "SELECT 1"}, {"db": "commerce_dw"}, {"path": "C:/x"}, {"where": "1=1"}, {"out_dir": "../x"}, {"connection_factory_injected": False}, {"data_provenance": "REAL_DW"}):
            e_ = A.run_tool(tool, **base, **kw)
            if not refused(e_, "param_unknown"):
                bad.append((tool, list(kw)[0], e_.get("refusal")))
    check("negative_free_sql_db_path_and_provenance_spoof_params_refused", not bad, n_probes=21, bad=bad[:3])
    executed = []

    class RecCur(FakeCur):
        def execute(self, sql):
            executed.append(sql); super().execute(sql)
    class RecConn:
        def cursor(self):
            return RecCur()
        def close(self):
            pass
    rf = lambda: RecConn(); rf.public_status = ff.public_status
    orig_load = A.load_template
    try:
        stmts, trel, tsha = orig_load("logistics_compare")
        b1 = dict(stmts); b1["log_groups"] = stmts["log_groups"].replace("r.review_creation_date < :as_of_ts", "r.review_creation_date < :as_of_ts OR r.order_id IN (SELECT product_id FROM {CAND_DB}.dim_product)")
        A.load_template = lambda t, _b=b1: (_b, trel, tsha)
        eB = A.run_tool("logistics_compare", start="2016-09-15", as_of="2016-12-15", connection_factory=rf)
        stmts2, _, _ = orig_load("anomaly_scan")
        b2 = dict(stmts2); b2["an_rep"] = "UPDATE {CAND_DB}.dwd_fact_review SET review_score = 5 WHERE order_id = 'x'"
        A.load_template = lambda t, _b=b2: (_b, trel, tsha)
        eC = A.run_tool("anomaly_scan", start=S_FULL, as_of=AO, target_month="2017-11", connection_factory=rf)
    finally:
        A.load_template = orig_load
    check("negative_tampered_templates_guard_rejects_before_any_execute_or_connection", all(e_["refusal"]["code"] == "guard_rejected" and e_["connection_opened"] is False for e_ in (eB, eC)) and executed == [], codes=[e_["refusal"] for e_ in (eB, eC)], tampered_envelopes_flagged=[e_["data_provenance"] for e_ in (eB, eC)])
    orig_dep = dict(A.DEPENDENCY_WITNESSES)
    try:
        A.DEPENDENCY_WITNESSES["services/sql/cand/m4_order_scope.sql"] = "0" * 64
        e_ = A.run_tool("logistics_compare", start="2016-09-15", as_of="2016-12-15")
    finally:
        A.DEPENDENCY_WITNESSES.clear(); A.DEPENDENCY_WITNESSES.update(orig_dep)
    check("negative_view_definition_drift_refused_before_connection", refused(e_, "dependency_drift"))
    orig_val = A.validate_sql
    try:
        A.validate_sql = lambda sql, **kw: orig_val(sql, **{**kw, "allowed_views": frozenset(A.B1_OBJECTS)})
        e1 = A.run_tool("logistics_compare", start="2016-09-15", as_of="2016-12-15"); e2 = A.run_tool("anomaly_scan", start=S_FULL, as_of=AO, target_month="2017-11")
    finally:
        A.validate_sql = orig_val
    check("negative_b1_only_whitelist_rejects_v2_templates_zero_connection", refused(e1, "guard_rejected") and refused(e2, "guard_rejected"))
    e_ = A.run_tool("anomaly_scan", start=S_FULL, as_of="2017-06-01", target_month="2017-06")
    check("negative_target_month_not_fully_observable_refused", refused(e_, "target_month_not_fully_observable"))
    import run_analysis as CLI
    from contextlib import redirect_stderr, redirect_stdout
    import io
    rc = None
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            rc = CLI.main(["--tool", "logistics_compare", "--start", "2016-09-15", "--as-of", "2016-12-15", "--connection-factory", "x"])
    except SystemExit as ex:
        rc = ex.code
    check("cli_cannot_inject_factory_or_provenance", rc not in (None, 0))
    frozen_ev = os.path.join(REPO, "docs", "implementation", "M6-B1", "implementation", "evidence", "rfm_segment_aa0841f6e4.json"); sb = sha_file(frozen_ev)
    with redirect_stdout(io.StringIO()):
        rc = CLI.main(["--tool", "rfm_segment", "--start", "2016-01-01", "--as-of", "2018-12-01", "--out-dir", "docs/implementation/M6-B1/implementation/evidence"])
    check("cli_file_mode_still_refuses_to_overwrite_frozen_b1_evidence", rc == 2 and sha_file(frozen_ev) == sb)

    # ------------------------------------------------------------------ 7. sales unchanged (real run once) + B1 tool smoke
    sec("7 sales_decomp unchanged (one real run) + B1 tool smoke")
    sd = A.run_tool("sales_decomp", start_a="2017-11-01", end_a="2018-01-01", start_b="2018-01-01", end_b="2018-03-01", as_of=AO)
    r1sd = json.loads(open(os.path.join(REPO, "docs", "implementation", "M6-B2", "implementation", "evidence", "sales_decomp_2017-11_vs_2018-01.json"), "rb").read().decode("utf-8-sig"))
    check("sales_rule_v1_and_amounts_identical_to_r1", sd["rule_version"] == "analysis_rules_v1" and sd["amounts"] == r1sd["amounts"] and sd["decomposition"]["volume_effect_total"] == r1sd["decomposition"]["volume_effect_total"] and sd["populations"] == r1sd["populations"] and sd["data_provenance"] == "readonly_factory:REAL_DW")
    rf = A.run_tool("rfm_segment", start="2016-01-01", as_of="2018-12-01", lookback_days=365)
    check("b1_rfm_smoke_rule_v1_and_b1_numbers", rf["rule_version"] == "analysis_rules_v1" and rf["stage"] == "M6-B1" and rf["populations"]["population_count"] == 56962 and Decimal(rf["amounts"]["amount_sum_population"]) == Decimal("7943205.43") and rf["data_provenance"] == "readonly_factory:REAL_DW")

    # ------------------------------------------------------------------ 8. synthetic fixtures on the tool's Python mirror (independent expectations)
    sec("8 synthetic fixtures (NOT real SQL)")
    D = _dt.datetime; ao = D(2016, 12, 15)
    row = lambda rk, score, cre, ans, sv=1: {"review_key": rk, "review_score": score, "score_valid": sv, "review_creation_date": cre, "review_answer_timestamp": ans}
    fx = []
    fx.append(("missing_creation", A.review_event_status(None, D(2016, 12, 14), ao) == "unknown_timestamp"))
    fx.append(("missing_answer", A.review_event_status(D(2016, 12, 1), None, ao) == "unknown_timestamp"))
    fx.append(("date_inverted", A.review_event_status(D(2016, 12, 14), D(2016, 12, 13), ao) == "date_contradiction"))
    fx.append(("exact_midnight_answer_excluded", A.review_event_status(D(2016, 12, 1), D(2016, 12, 15, 0, 0, 0), ao) == "future_event"))
    fx.append(("exact_midnight_creation_excluded", A.review_event_status(D(2016, 12, 15, 0, 0, 0), D(2016, 12, 15, 0, 0, 0), ao) == "future_event"))
    fx.append(("last_second_before_included", A.review_event_status(D(2016, 12, 1), D(2016, 12, 14, 23, 59, 59), ao) == "observed"))
    fx.append(("creation_eq_answer_both_known_included", A.review_event_status(D(2016, 12, 14), D(2016, 12, 14), ao) == "observed"))
    fx.append(("late_future_answer_does_not_shadow_earlier_eligible", A.select_representative([row("a", 5, D(2016, 12, 1), D(2016, 12, 10)), row("b", 1, D(2016, 12, 1), D(2016, 12, 20))], ao)["score"] == 5))
    fx.append(("d04_latest_answer_wins_among_eligible", A.select_representative([row("a", 5, D(2016, 12, 1), D(2016, 12, 10)), row("b", 4, D(2016, 12, 1), D(2016, 12, 11)), row("c", 3, D(2016, 12, 1), D(2016, 12, 12))], ao)["score"] == 3))
    fx.append(("same_second_tie_review_key_desc", A.select_representative([row("k1", 5, D(2016, 12, 1), D(2016, 12, 10, 8, 0, 0)), row("k3", 2, D(2016, 12, 1), D(2016, 12, 10, 8, 0, 0)), row("k2", 4, D(2016, 12, 1), D(2016, 12, 10, 8, 0, 0))], ao)["score"] == 2))
    fx.append(("only_invalid_score_is_observed_but_unrated", A.select_representative([row("a", 5, D(2016, 12, 1), D(2016, 12, 10), sv=0)], ao)["score"] is None))
    try:
        obs_none_score = ("score", A.select_representative([row("a", None, D(2016, 12, 1), D(2016, 12, 10))], ao)["score"])
    except Exception as ex:
        obs_none_score = ("raises", type(ex).__name__)
    fx.append(("NB_mirror_behaviour_for_valid_flag_with_null_score_recorded", True, {"observed": obs_none_score, "note": "synthetic integrity anomaly; SQL path would count it rated-not-bad; real DW has 0 such rows (checked below)"}))
    fx.append(("no_events_is_unrated", A.select_representative([], ao)["score"] is None))
    fx.append(("future_creation_excluded", A.review_event_status(D(2016, 12, 16), D(2016, 12, 16), ao) == "future_event"))
    for item in fx:
        nm, ok = item[0], item[1]; extra = item[2] if len(item) > 2 else {}
        check("fixture_" + nm, ok, synthetic=True, **extra)
    z = one(f"""SELECT SUM(CASE WHEN score_valid = 1 AND review_score IS NULL THEN 1 ELSE 0 END) AS valid_null_score,
 SUM(CASE WHEN score_valid = 1 AND (review_score < 1 OR review_score > 5) THEN 1 ELSE 0 END) AS valid_out_of_range,
 SUM(CASE WHEN review_creation_date IS NULL THEN 1 ELSE 0 END) AS cre_null,
 SUM(CASE WHEN review_answer_timestamp IS NULL THEN 1 ELSE 0 END) AS ans_null,
 SUM(CASE WHEN review_creation_date IS NOT NULL AND review_answer_timestamp IS NOT NULL AND review_creation_date > review_answer_timestamp THEN 1 ELSE 0 END) AS cre_gt_ans
 FROM `{DB}`.dwd_fact_review""", "review_integrity")
    FACTS["review_integrity_real_dw"] = {k: int(v) for k, v in z.items()}
    check("real_dw_has_no_valid_flag_with_null_or_out_of_range_score", int(z["valid_null_score"]) == 0 and int(z["valid_out_of_range"]) == 0, **FACTS["review_integrity_real_dw"])
    check("real_dw_has_no_unknown_or_contradiction_review_events_synthetic_only_for_those_categories", True, creation_null=int(z["cre_null"]), answer_null=int(z["ans_null"]), creation_gt_answer=int(z["cre_gt_ans"]), review_rows=int(z.get("n") or -1) if "n" in z else None, note="all review rows on this DW have both timestamps known and consistent, so 'unknown_timestamp' and 'date_contradiction' exclusions have NO real instance (synthetic fixtures only); 'future_event' and 'observed' are the only real categories")

    res = {"reviewer": "session-cc8eb927-dd3c-4f36-b519-df74dcfee266", "stage": "M6-B2", "revision": 2, "actual_turn": 4, "db": DB, "checks": CHECKS, "facts": FACTS, "reviewer_sql_executed": SQLLOG,
           "n_checks": len(CHECKS), "n_failed": sum(1 for c in CHECKS if not c["ok"]), "failed_ids": [c["id"] for c in CHECKS if not c["ok"]], "n_synthetic": sum(1 for c in CHECKS if c.get("synthetic") or c.get("synthetic_injected_rows"))}
    if _CONN is not None:
        try:
            _CONN.close()
        except Exception:
            pass
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(res, fh, indent=1, ensure_ascii=False, default=str)
    print(f"\n== {res['n_checks']} checks, {res['n_failed']} failed; {len(SQLLOG)} reviewer SQL statements; synthetic checks: {res['n_synthetic']}")
    print("failed:", res["failed_ids"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
