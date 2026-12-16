# -*- coding: utf-8 -*-
"""M6-B3 execution_implementation review-1 INDEPENDENT verification (reviewer session-cc8eb927-dd3c-4f36-b519-df74dcfee266, actual_turn=7).
Phase scope: execution implementation code + concrete plans. Static/fixture only: no admin/DB/RF/profile IO, no .env read, no model/network.
Reviewer builds her own fixtures (plans, batches, records, fake writer/reader/RF stores, FixtureTrust) and drives the candidate APIs directly;
the author's tests are NOT an oracle. Deterministic result JSON (no timing fields)."""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import inspect
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
LIVE = REPO / "Temp" / "mc_root" / "M6_B3_execution_implementation_review1_live"
CAND = REPO / "docs" / "implementation" / "M6-B3" / "candidate_source"
PREP3 = REPO / "docs" / "implementation" / "M6-B3" / "execution_implementation"
OUT = LIVE / "independent_checks_exec_r3.json"
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import sql_guard  # noqa: E402

CHECKS, FACTS = [], []
HEX64 = re.compile(r"^[0-9a-f]{64}$")
KEY_RE = re.compile(r"^rk_[0-9a-f]{16}_[0-9]{6}$")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def check(cid, ok, **detail):
    CHECKS.append({"id": cid, "ok": bool(ok), **detail})
    print(("PASS " if ok else "FAIL ") + cid + ("" if not detail else "  " + json.dumps(detail, ensure_ascii=False, default=str)[:420]))
    return bool(ok)


def sec(t):
    print("\n" + "=" * 24 + " " + t + " " + "=" * 24)


def code_of(fn):
    try:
        r = fn()
        return "ACCEPTED" if not (isinstance(r, str) and HEX64.fullmatch(r)) else "ACCEPTED"
    except Exception as e:  # noqa: BLE001
        return getattr(e, "code", type(e).__name__)


def sha_b(b):
    return hashlib.sha256(b).hexdigest()


def main():
    if __name__ != "__main__":
        return 0
    E = load("m6_exec_r", CAND / "services/m6_review_execution_v2.py")
    P = load("m6_prov_r", CAND / "services/m6_review_provisioning_v2.py")
    META = load("m6_meta_r", CAND / "services/m6_review_metadata_v2.py")
    AUTH = load("m6_auth_r", CAND / "services/m6_authority_v2.py")
    CLI = load("m6_cli_r", CAND / "ops/reviews/m6_execute_cli.py")
    REL = load("m6_rel_r", CAND / "services/m4_release.py")
    NOW = datetime(2026, 12, 16, 7, 0, tzinfo=timezone.utc)
    EXP = "2030-01-01T00:00:00+08:00"
    PARENT = {"db": "commerce_dw_cand_g514423729791", "data_version": "514423729791a8eb73e88c7bbfca4795405552728e42f1e0751e3bf9afc163f0", "manifest_path": "x", "manifest_sha256": "bba39105016521ce3846fc10e0b9511dc76942710bb7c6075ebe7dbad98533b2"}
    TARGET = {"db": META.NEW_DB, "tables": list(META.TABLES)}
    CV, IV, RAW = "1" * 64, "2" * 64, "3" * 64

    # ------------------------------------------------------------------ 0. the delivered operator: is there an executable chain at all?
    sec("0 delivered operator coverage (root observations replayed)")
    exec_src = (CAND / "services/m6_review_execution_v2.py").read_text(encoding="utf-8"); cli_src = (CAND / "ops/reviews/m6_execute_cli.py").read_text(encoding="utf-8"); prov_src = (CAND / "services/m6_review_provisioning_v2.py").read_text(encoding="utf-8")
    tree = ast.parse(exec_src)
    exec_funcs = [n.name for n in tree.body if isinstance(n, ast.FunctionDef)]
    # does ANY candidate module invoke the RF SDK (create_dataset/upload_documents/async_parse_documents/list_documents/list_chunks) as a CALL?
    def enclosing(t, node):
        return [x.name for x in t.body if isinstance(x, ast.FunctionDef) and x.lineno <= node.lineno <= (x.end_lineno or x.lineno)]
    calls, legacy_calls = {}, {}
    for p in list((CAND / "services").glob("*.py")) + list((CAND / "ops/reviews").glob("*.py")) + list((CAND / "scripts").rglob("*.py")):
        t = ast.parse(p.read_text(encoding="utf-8"))
        for n in ast.walk(t):
            if isinstance(n, ast.Call):
                f = n.func
                nm = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else None)
                if nm in ("create_dataset", "upload_documents", "async_parse_documents", "list_documents", "list_chunks", "parse_documents", "delete_documents"):
                    (legacy_calls if p.name == "m4_build_index.py" else calls).setdefault(p.name, []).append({"call": nm, "line": n.lineno, "in": enclosing(t, n)})
    FACTS.append({"rf_sdk_calls_in_executor_services_and_cli": calls, "rf_sdk_calls_in_legacy_build_index_copy": legacy_calls, "executor_functions": exec_funcs})
    check("executor_services_and_cli_never_call_the_rf_sdk_as_a_function", not calls, found=calls)
    # the legacy copy's RF path (m4_build_index._build_chunks/_list_all_docs) is the pre-r3 live pipeline kept as reference: no MutationGate, no plan binding, no paginate_unique; the candidate main() never calls it
    bidx = (CAND / "scripts/indexing/m4_build_index.py").read_text(encoding="utf-8")
    check("legacy_build_index_rf_path_is_unreferenced_by_candidate_main_and_has_no_mutation_gate", "_build_chunks(" not in bidx[bidx.index("def main("):] and "MutationGate" not in bidx and "require_grant_for_plan" not in bidx,
          note="the only RF-calling code in the candidate is the retained legacy pipeline (reachable only from _LIVE_REFERENCE_main / cmd_* reference copies); it is not wired to the r3 executor, grant binding or pagination rules")
    # is there any function that iterates batches and performs upload->parse->poll->map? (an orchestrator would reference upload/parse/list AND batches)
    orch = [n.name for n in tree.body if isinstance(n, ast.FunctionDef) and any(w in ast.get_source_segment(exec_src, n) for w in ("upload", "async_parse")) and "batches" in ast.get_source_segment(exec_src, n)]
    FACTS.append({"orchestrator_candidates_in_executor": orch})
    check("no_rf_batch_orchestrator_function_exists_in_executor", not orch, candidates=orch)
    # CLI main: after anchored grant + plan validation, is there a branch that reaches a driver call?
    main_src = inspect.getsource(CLI.main)
    reaches = any(s in main_src for s in ("apply_load(", "run_provisioning(", "publish_version_dir(", "paginate_unique(", "prove_one_chunk("))
    check("cli_main_never_reaches_a_driver_after_grant_and_plan_validation", not reaches and "actual_execution_not_authorized" in main_src,
          note="root observation 1 replayed: grant approved + plan validated -> unconditional actual_execution_not_authorized; no writer/reader/RF client construction, no driver call")
    # run_fixture: body calls which driver functions?
    rf_src = inspect.getsource(CLI.run_fixture)
    called = [s for s in ("load_execution_plan(", "require_grant_for_plan(", "build_load_plan(", "apply_load(", "paginate_unique(", "verify_batch_subset(", "prove_one_chunk(", "verify_release_against_authority(", "upload", "parse") if s in rf_src]
    FACTS.append({"run_fixture_calls": called})
    check("run_fixture_only_exercises_load_primitives_despite_docstring_claiming_rf_and_release", "apply_load(" in called and not any(s in called for s in ("paginate_unique(", "prove_one_chunk(", "verify_release_against_authority(")) and "RF 分页" in rf_src, calls=called)
    # author's test suite: any fake RF store / orchestrator test?
    texec = (CAND / "tests/test_m6_review_execution_v2.py").read_text(encoding="utf-8")
    check("author_execution_tests_have_no_rf_store_and_no_end_to_end_index_test", not re.search(r"class Fake\w*RF|upload_documents\(|async_parse_documents\(|list_documents\(", texec), note="RF side is tested only through the pure helpers (paginate_unique/prove_one_chunk) with synthetic lambdas")

    # ------------------------------------------------------------------ 1. plan binding (IC2) with my own plan
    sec("1 plan binding: top file sha, subplan digests, mutation, keys, expected CV/IV from plan")
    keys = [f"rk_012b61c7593e34f5_{i:06d}" for i in range(1, 7)]
    recs = {k: {"review_key": k, "sanitized_text": f"Bom {k[-3:]}\nGostei {k[-3:]}", "sanitized_version": "m4san1_7548f8a6328430b99ff05fe5"} for k in keys}
    for k in recs:
        recs[k]["hashes"] = {"sanitized_text_sha256": sha_b(recs[k]["sanitized_text"].encode())}
    batches = [{"batch_index": 0, "n_keys": 3, "keys": keys[:3], "batch_sha256": E.digest(keys[:3]), "key_first": keys[0], "key_last": keys[2]},
               {"batch_index": 1, "n_keys": 3, "keys": keys[3:], "batch_sha256": E.digest(keys[3:]), "key_first": keys[3], "key_last": keys[5]}]

    def mkplan(cv=CV, iv=IV, tamper=None, sub=None):
        plan = {"corpus_version": cv, "index_version": iv, "dataset_name": META.DATASET_NAME_V2, "new_db": META.NEW_DB, "tables": list(META.TABLES),
                "load": {"batch_size": 2000, "n_batches": 2, "n_rows": 6, "delete_statements": []},
                "index_actions": {"steps": [{"seq": 1, "action": "create_dataset", "mutation": True, "requires": "trusted grant action=create_dataset"}, {"seq": 12, "action": "async_parse_documents", "mutation": True, "requires": "trusted grant action=parse"}], "pagination": {"completion": "short page"}},
                "index_identity": {"index_rule": "m6-index-identity-v2", "corpus_version": cv, "dw_parent": PARENT, "dataset_name_planned": META.DATASET_NAME_V2, "parser_config": {"chunk_token_num": 512}, "doc_naming": "m6r_<review_key>.txt"},
                "planned_statements": META.planned_statements(), "corpus_reuse": {"raw_source_data_version": RAW}}
        if tamper: tamper(plan)
        plan["subplan_digests"] = sub or {"load": E.digest(plan["load"]), "index_actions": E.digest(plan["index_actions"]), "index_identity": E.digest(plan["index_identity"]), "planned_statements": E.digest(plan["planned_statements"])}
        return plan
    with tempfile.TemporaryDirectory(dir=str(LIVE)) as d:
        d = Path(d); pp = d / "execution_plan.json"; pp.write_text(json.dumps(mkplan(), sort_keys=True), encoding="utf-8"); fsha = E.file_sha256(pp)
        st = E.load_execution_plan(pp, expected_file_sha256=fsha)
        check("plan_load_ok_with_exact_file_sha_and_subplans", st["corpus_version"] == CV and st["index_version"] == IV and st["plan_file_sha256"] == fsha)
        check("plan_file_sha_mismatch_refused", code_of(lambda: E.load_execution_plan(pp, expected_file_sha256="0" * 64)) == "plan_file_sha_mismatch")
        # mutate a subplan value but keep the recorded digest -> subplan drift (even if the attacker recomputes the top sha and re-issues the grant)
        m1 = mkplan(); m1["load"]["n_rows"] = 5; pp.write_text(json.dumps(m1, sort_keys=True), encoding="utf-8")     # mutate a subplan AFTER its digest was recorded
        check("mutated_subplan_with_stale_digest_refused", code_of(lambda: E.load_execution_plan(pp, expected_file_sha256=E.file_sha256(pp))) == "plan_subplan_drift")
        m1b = mkplan(); del m1b["load"]["n_rows"]; pp.write_text(json.dumps(m1b, sort_keys=True), encoding="utf-8")
        check("subplan_key_removed_refused", code_of(lambda: E.load_execution_plan(pp, expected_file_sha256=E.file_sha256(pp))) == "plan_subplan_drift")
        m1c = mkplan(); m1c["planned_statements"][0]["sql"] = m1c["planned_statements"][0]["sql"].replace("CREATE DATABASE", "CREATE DATABASE IF NOT EXISTS"); pp.write_text(json.dumps(m1c, sort_keys=True), encoding="utf-8")
        check("planned_sql_template_drift_refused", code_of(lambda: E.load_execution_plan(pp, expected_file_sha256=E.file_sha256(pp))) == "plan_subplan_drift")
        m1d = mkplan(); m1d["index_actions"]["steps"][0]["action"] = "delete_everything"; pp.write_text(json.dumps(m1d, sort_keys=True), encoding="utf-8")
        check("index_action_drift_refused", code_of(lambda: E.load_execution_plan(pp, expected_file_sha256=E.file_sha256(pp))) == "plan_subplan_drift")
        # attacker recomputes subplan digests too: the plan is then self-consistent; it is refused only by the grant-bound top sha
        m2 = mkplan(tamper=lambda p: p["load"].__setitem__("n_rows", 5), sub=None); pp.write_text(json.dumps(m2, sort_keys=True), encoding="utf-8")
        g_orig = {"record_type": "m6-execution-grant", "authority": "root", "stage": "M6-B3", "execution_plan_sha256": fsha, "corpus_version": CV, "index_version": IV, "dataset_name": META.DATASET_NAME_V2, "target": TARGET, "allowed_actions": ["load_text"], "expires_at": EXP}
        fx = AUTH.FixtureTrust([], [g_orig])
        st2 = E.load_execution_plan(pp, expected_file_sha256=E.file_sha256(pp))
        check("self_consistent_mutated_plan_refused_by_grant_bound_top_sha", code_of(lambda: E.require_grant_for_plan(META.Grant(g_orig), fx, plan_state=st2, action="load_text", now=NOW)) == "grant_plan_mismatch")
        # missing keys in batch / extra records
        lp = E.build_load_plan(st["plan"], batches, recs)
        check("build_load_plan_carries_exact_keys_and_percent_placeholders", [b["keys"] for b in lp["batches"]] == [batches[0]["keys"], batches[1]["keys"]] and all("%s" in b["insert_sql"] and "?" not in b["insert_sql"] for b in lp["batches"]) and lp["raw_source_data_version"] == RAW and lp["dw_parent"]["data_version"] == PARENT["data_version"] and lp["delete_statements"] == [])
        b_missing = [{**batches[0], "keys": batches[0]["keys"][:2]}]
        check("batch_missing_records_refused", code_of(lambda: E.build_load_plan(st["plan"], b_missing, recs)) in ("batch_keys_invalid", "batch_records_missing", "plan_records_mismatch"))
        extra = dict(recs); extra["rk_012b61c7593e34f5_000099"] = recs[keys[0]]
        check("unexpected_extra_record_refused", code_of(lambda: E.build_load_plan(st["plan"], batches, extra)) == "plan_records_mismatch")
        check("unsorted_or_malformed_keys_refused", code_of(lambda: E.build_load_plan(st["plan"], [{**batches[0], "keys": list(reversed(batches[0]["keys"]))}, batches[1]], recs)) == "batch_keys_unsorted")
        # expected IV comes from the plan, not the grant: grant anchored for IV2 while the plan says IV -> refused
        g_other = {**g_orig, "index_version": "b" * 64}; fx2 = AUTH.FixtureTrust([], [g_other])
        check("expected_iv_comes_from_plan_not_grant_self_value", code_of(lambda: E.require_grant_for_plan(META.Grant(g_other), fx2, plan_state=st, action="load_text", now=NOW)) == "grant_version_mismatch")

        # ------------------------------------------------------------------ 2. apply_load on MY fake writer/reader (mysql %s semantics)
        sec("2 apply_load: real driver on reviewer fake writer/reader adapters")
        class W:
            def __init__(s): s.rows = {}; s.calls = []; s.fail = None
            def __call__(s, sql, args):
                s.calls.append(sql)
                if s.fail and s.fail in sql: raise RuntimeError("writer down")
                assert sql.lstrip().upper().startswith("INSERT") and "%s" in sql and "?" not in sql
                for a in args: s.rows[a[1]] = dict(zip(("corpus_version", "review_key", "sanitized_text", "sanitized_version", "text_sha256", "source_data_version", "dw_parent_data_version", "batch_index"), a))
                return len(args)
        class R:
            def __init__(s, w): s.w = w; s.calls = []; s.drop = 0; s.corrupt = None
            def __call__(s, sql, args):
                s.calls.append(sql); assert "?" not in sql and sql.lstrip().upper().startswith("SELECT")
                cv_, ks = args[0], set(args[1:]); rows = [dict(s.w.rows[k]) for k in sorted(ks) if k in s.w.rows]
                if s.drop: rows = rows[:-s.drop]
                if s.corrupt: rows = [dict(r, **{s.corrupt: "bad"}) if rows and r is rows[0] else r for r in rows]
                return rows
        g = META.Grant(g_orig); fxg = AUTH.FixtureTrust([], [g_orig])
        gate = E.MutationGate(g, fxg, st, now_fn=lambda: NOW)
        w = W(); r = R(w)
        res = E.apply_load(lp, recs, grant=g, trust=fxg, writer_exec=w, reader_exec=r, now=NOW, batch_guard=lambda cur: gate.allow("load_text"))
        check("apply_load_positive_all_batches_loaded_unpublished_with_exact_readback", res["status"] == "all_loaded_unpublished" and res["loaded_batches"] == [0, 1] and len(w.rows) == 6 and all(x["status"] == "loaded_unpublished" for x in res["receipts"]) and res["published"] is False and res["pointer_moved"] is False, status=res["status"])
        check("writer_received_parameterized_inserts_with_all_fields", len(w.calls) == 2 and all("%s" in c for c in w.calls) and w.rows[keys[0]]["source_data_version"] == RAW and w.rows[keys[0]]["dw_parent_data_version"] == PARENT["data_version"] and w.rows[keys[0]]["batch_index"] == 0)
        w2 = W(); r2 = R(w2); r2.drop = 1
        res2 = E.apply_load(lp, recs, grant=g, trust=fxg, writer_exec=w2, reader_exec=r2, now=NOW, batch_guard=lambda cur: gate.allow("load_text"))
        check("readback_missing_row_stops_unpublished_with_true_receipt", res2["status"] == "failed_readback" and res2["failed"]["batch_index"] == 0 and res2["failed"]["rows_readback"] == 2 and res2["loaded_batches"] == [] and res2["published"] is False)
        w3 = W(); r3 = R(w3); r3.corrupt = "text_sha256"
        check("readback_wrong_text_sha_refused", code_of(lambda: E.apply_load(lp, recs, grant=g, trust=fxg, writer_exec=w3, reader_exec=r3, now=NOW, batch_guard=lambda cur: gate.allow("load_text"))) == "ACCEPTED" and E.apply_load(lp, recs, grant=g, trust=fxg, writer_exec=W(), reader_exec=r3, now=NOW, batch_guard=lambda cur: gate.allow("load_text"))["status"] == "failed_readback")
        w4 = W(); r4 = R(w4); w4.fail = "INSERT"
        w_code = code_of(lambda: E.apply_load(lp, recs, grant=g, trust=fxg, writer_exec=w4, reader_exec=r4, now=NOW, batch_guard=lambda cur: gate.allow("load_text")))
        check("writer_exception_escapes_apply_load_as_a_raw_exception_no_controlled_receipt", w_code == "RuntimeError", observed=w_code,
              note="a raw RuntimeError from the writer adapter escapes apply_load (no controlled failed_batch state/receipt); a mid-run writer failure in a later batch would lose the earlier receipts for the caller unless it catches the exception itself")
        # expiry: the gate's now_fn is consulted exactly once per allow(); batch b consumes 2 allow() calls (guard#1 in try, guard#2 outside the try)
        g_exp = {**g_orig, "expires_at": "2026-12-16T08:00:00Z"}; fx_e = AUTH.FixtureTrust([], [g_exp]); ge = META.Grant(g_exp)
        exp = datetime(2026, 12, 16, 8, 0, tzinfo=timezone.utc)
        def gate_with(schedule):
            c = {"n": 0}
            def now_fn():
                v = schedule[min(c["n"], len(schedule) - 1)]; c["n"] += 1; return v
            return E.MutationGate(ge, fx_e, st, now_fn=now_fn)
        # case A: expiry lands on guard#1 of batch 1 (3rd allow) -> inside the try -> controlled stop, batch 0 receipts retained
        gA = gate_with([NOW, NOW, exp]); wA = W(); rA = R(wA)
        resA = E.apply_load(lp, recs, grant=ge, trust=fx_e, writer_exec=wA, reader_exec=rA, now=NOW, batch_guard=lambda cur: gA.allow("load_text"))
        check("expired_on_guard1_of_batch1_stops_controlled_with_batch0_retained_unpublished", isinstance(resA, dict) and resA["status"] == "stopped_expired" and resA["loaded_batches"] == [0] and resA["failed"] == {"batch_index": 1, "code": "expired", "status": "not_mutated"} and resA["published"] is False and len(wA.rows) == 3, status=resA.get("status") if isinstance(resA, dict) else resA)
        # case B: expiry lands on guard#2 of batch 1 (4th allow, m6_review_execution_v2.py:181-182, OUTSIDE the try) -> raw refusal escapes, no state/receipt
        gB = gate_with([NOW, NOW, NOW, exp]); wB = W(); rB = R(wB)
        resB = code_of(lambda: E.apply_load(lp, recs, grant=ge, trust=fx_e, writer_exec=wB, reader_exec=rB, now=NOW, batch_guard=lambda cur: gB.allow("load_text")))
        FACTS.append({"expiry_on_second_guard": {"observed": resB, "rows_written_before_escape": len(wB.rows)}})
        check("expired_on_guard2_of_a_batch_escapes_as_a_raw_refusal_without_receipt_finding", isinstance(resB, str) and resB == "expired" and len(wB.rows) == 3, observed=resB, rows_written=len(wB.rows),
              note="second batch_guard(cur) (line 181-182) is outside the try/except; the refusal escapes apply_load: the caller gets an exception instead of a state with the batch-0 receipts (here 3 rows already inserted, unpublished). Author's test expires only before guard#1.")
        # resume: pre-existing rows verified field-by-field; mismatch -> refused (never delete/replace)
        cv_rows = [dict(w.rows[k], batch_index=0) for k in keys[:3]]
        rr = E.verify_resume_rows(lp, recs, r, cv_rows=cv_rows)
        check("resume_verifies_existing_rows_by_content", rr["verified"] == 3 and rr["mismatch"] == [] and rr["by_batch"] == {0: sorted(keys[:3])})
        bad_rows = [dict(w.rows[k], batch_index=0) for k in keys[:3]]; bad_rows[1]["sanitized_text"] = "tampered"
        check("resume_mismatch_refused_not_replaced", E.verify_resume_rows(lp, recs, r, cv_rows=bad_rows)["mismatch"] == [keys[1]])

        # ------------------------------------------------------------------ 3. RF helpers on my own paginators (collision/stall/cap/subset/one-chunk)
        sec("3 RF helpers: unique ids, name collision, stalled page, cap, subset vs cumulative, one chunk")
        docs = [{"id": f"d{i:03d}", "name": f"m6r_{k}.txt", "run": "DONE"} for i, k in enumerate(keys)]
        def pager(pages):
            return lambda page, page_size: pages[page - 1] if page - 1 < len(pages) else []
        pu = E.paginate_unique(pager([docs[:4], docs[4:]]), page_size=4, id_of=lambda x: x["id"], name_of=lambda x: x["name"], sort_key=lambda x: x["id"])
        check("paginate_unique_enumerates_all_unique_ids_across_short_page", pu["n"] == 6 and pu["pages"] == 2 and pu["complete"] and pu["names"][docs[0]["name"]] == "d000")
        dup_name = docs[:3] + [{"id": "dXYZ", "name": docs[0]["name"], "run": "DONE"}]
        check("same_display_name_different_id_is_a_collision_not_dedup", code_of(lambda: E.paginate_unique(pager([dup_name]), page_size=4, id_of=lambda x: x["id"], name_of=lambda x: x["name"], sort_key=lambda x: x["id"])) == "duplicate_name_collision")
        check("stalled_page_refused", code_of(lambda: E.paginate_unique(pager([docs[:4], docs[:4], docs[:4]]), page_size=4, id_of=lambda x: x["id"], name_of=lambda x: x["name"], sort_key=lambda x: x["id"])) == "pagination_stalled")
        check("page_cap_refused", code_of(lambda: E.paginate_unique(lambda page, page_size: [{"id": f"x{page}_{i}", "name": f"n{page}_{i}"} for i in range(4)], page_size=4, id_of=lambda x: x["id"], name_of=lambda x: x["name"], sort_key=lambda x: x["id"], max_pages=5)) == "pagination_cap")
        overlap = docs[:4] + docs[2:6]                      # page 2 overlaps page 0 by 2 ids -> idempotent
        check("overlapping_pages_are_idempotent_for_same_id", E.paginate_unique(pager([overlap[:4], overlap[4:]]), page_size=4, id_of=lambda x: x["id"], name_of=lambda x: x["name"], sort_key=lambda x: x["id"])["n"] == 6)
        vs = E.verify_batch_subset(pu, keys[:3], doc_name_of_key=lambda k: f"m6r_{k}.txt")
        check("batch_subset_exact_ids", vs == {"n_keys": 3, "n_docs": 3, "ids": ["d000", "d001", "d002"]})
        check("batch_docs_missing_refused", code_of(lambda: E.verify_batch_subset(E.paginate_unique(pager([docs[3:]]), page_size=4, id_of=lambda x: x["id"], name_of=lambda x: x["name"], sort_key=lambda x: x["id"]), keys[:3], doc_name_of_key=lambda k: f"m6r_{k}.txt")) == "batch_docs_missing")
        content = "review_key=" + keys[0] + "|order_id=o|review_score=5|sanitized_version=v\nBom 001"
        one = [{"id": "c1", "content": content}]
        pr = E.prove_one_chunk(docs[0], lambda item, page, page_size: one if page == 1 else [], expected_content_sha256=sha_b(content.encode()), content_of=lambda c: c["content"])
        check("prove_one_chunk_positive", pr == {"chunk_id": "c1", "content_sha256": sha_b(content.encode())})
        check("two_chunks_refused", code_of(lambda: E.prove_one_chunk(docs[0], lambda item, page, page_size: one + [{"id": "c2", "content": content}] if page == 1 else [], expected_content_sha256=sha_b(content.encode()), content_of=lambda c: c["content"])) == "chunk_count_mismatch")
        check("chunk_content_sha_mismatch_refused", code_of(lambda: E.prove_one_chunk(docs[0], lambda item, page, page_size: [{"id": "c1", "content": content + "x"}] if page == 1 else [], expected_content_sha256=sha_b(content.encode()), content_of=lambda c: c["content"])) == "chunk_content_sha_mismatch")
        # MutationGate: every action incl. parse checked; expired -> refused; read after expiry is not gated (by design, gate only guards mutations)
        g_all = {**g_orig, "allowed_actions": ["load_text", "create_dataset", "upload", "parse", "probe", "load_index_map"]}; fx_all = AUTH.FixtureTrust([], [g_all]); g_all_obj = META.Grant(g_all)
        acts = {a: code_of(lambda a=a: E.MutationGate(g_all_obj, fx_all, st, now_fn=lambda: NOW).allow(a)) for a in ("create_dataset", "upload", "parse", "probe", "load_index_map", "load_text", "delete_everything")}
        check("mutation_gate_allows_exactly_the_granted_actions_and_refuses_others", all(acts[a] == "ACCEPTED" for a in ("create_dataset", "upload", "parse", "probe", "load_index_map", "load_text")) and acts["delete_everything"] == "grant_action_forbidden", **acts)
        g_exp_all = {**g_all, "expires_at": "2026-12-16T08:00:00Z"}
        check("mutation_gate_expired_refuses_parse_mutation", code_of(lambda: E.MutationGate(META.Grant(g_exp_all), AUTH.FixtureTrust([], [g_exp_all]), st, now_fn=lambda: exp).allow("parse")) == "expired")

        # ------------------------------------------------------------------ 4. release authority (IC6): replay root binding probes
        sec("4 post-GET release authority: payload binding, dataset substitution, swapped binding, missing binding")
        payload = E.release_payload(corpus_version=CV, index_version=IV, dw_parent=PARENT, dataset_id="DS_REAL", doc_map={k: f"d{i:03d}" for i, k in enumerate(keys)}, chunk_map={k: f"c{i}" for i, k in enumerate(keys)}, metadata_binding={"db": META.NEW_DB, "map_table": META.TABLE_MAP}, source_binding={"raw": RAW, "parent": PARENT["data_version"]})
        pd = E.release_payload_digest(payload)
        a_rel = REL.issue_authority(kind="index", corpus_version=CV, index_version=IV, dataset_name=META.DATASET_NAME_V2, target=TARGET, expires_at=EXP); a_rel["release_payload_sha256"] = pd
        fxr = AUTH.FixtureTrust([a_rel], [])
        binding = {"dataset_id": "DS_REAL", "docs": payload["docs"], "chunks": payload["chunks"], "metadata_binding": payload["metadata_binding"], "source_binding": payload["source_binding"], "release_payload_sha256": pd}
        binding["binding_sha256"] = E.digest({k: v for k, v in binding.items() if k != "binding_sha256"})
        manifest = {"manifest_sha256": "m" * 64, "release_payload_sha256": pd, "dataset_id": "DS_REAL", "auth_sha256": REL.authority_sha256(a_rel)}
        pointer = {"manifest_sha256": "m" * 64, "binding_sha256": binding["binding_sha256"]}
        vr = E.verify_release_against_authority(payload, authority=a_rel, trust=fxr, binding=binding, pointer=pointer, manifest=manifest, now=NOW)
        check("release_positive_payload_bound_by_anchored_authority", vr["verified"] is True and vr["release_payload_sha256"] == pd)
        sub_ds = {**payload, "dataset_id": "DS_OTHER"}; sub_ds_pd = E.release_payload_digest(sub_ds)
        check("dataset_substituted_in_payload_refused_even_with_self_consistent_local_hashes", code_of(lambda: E.verify_release_against_authority(sub_ds, authority=a_rel, trust=fxr, binding={**binding, "dataset_id": "DS_OTHER"}, pointer=pointer, manifest={**manifest, "dataset_id": "DS_OTHER"}, now=NOW)) == "release_payload_mismatch")
        swb = {**binding, "docs": {**payload["docs"], keys[0]: "dEVIL"}}; swb["binding_sha256"] = E.digest({k: v for k, v in swb.items() if k != "binding_sha256"})
        check("swapped_binding_docs_refused_even_with_recomputed_binding_hash", code_of(lambda: E.verify_release_against_authority(payload, authority=a_rel, trust=fxr, binding=swb, pointer={**pointer, "binding_sha256": swb["binding_sha256"]}, manifest=manifest, now=NOW)) == "binding_payload_mismatch")
        forged = REL.issue_authority(kind="index", corpus_version=CV, index_version=IV, dataset_name=META.DATASET_NAME_V2, target=TARGET, expires_at="2099-01-01T00:00:00+08:00"); forged["release_payload_sha256"] = pd
        check("root_labelled_unanchored_release_authority_refused", code_of(lambda: E.verify_release_against_authority(payload, authority=forged, trust=fxr, binding=binding, pointer=pointer, manifest=manifest, now=NOW)) == "authority_not_trusted")
        check("missing_binding_refused", code_of(lambda: E.verify_release_against_authority(payload, authority=a_rel, trust=fxr, binding={}, pointer=pointer, manifest=manifest, now=NOW)) == "binding_required")
        check("pointer_binding_drift_refused", code_of(lambda: E.verify_release_against_authority(payload, authority=a_rel, trust=fxr, binding=binding, pointer={**pointer, "binding_sha256": "0" * 64}, manifest=manifest, now=NOW)) == "pointer_binding_mismatch")
        check("expired_release_authority_refused", code_of(lambda: E.verify_release_against_authority(payload, authority=a_rel, trust=fxr, binding=binding, pointer=pointer, manifest=manifest, now=datetime(2031, 1, 1, tzinfo=timezone.utc))) == "expired")
        check("release_payload_excludes_auth_envelope_no_cycle", not any(k in payload for k in E.AUTH_ENVELOPE_FIELDS) and "release_payload_sha256" not in json.dumps(payload))

        # ------------------------------------------------------------------ 5. trust anchor (IC5) + CLI (in-process, argv via main(argv))
        sec("5 trust anchor and CLI: registries null -> refuse; --repo redirection; no fixture flag")
        anchor = P.load_root_anchor()
        check("production_anchor_derives_repo_and_has_null_registries", anchor.registry("execution") is None and anchor.registry("release") is None and anchor.repo == P.derived_repository_root() and anchor.trusted_repository_root == P.derived_repository_root())
        check("repo_redirection_refused", code_of(lambda: P.load_root_anchor(str(d))) == "repo_redirection_refused" and code_of(lambda: P.load_root_anchor(str(REPO))) == "ACCEPTED")
        check("nothing_approved_when_registries_null", code_of(lambda: anchor.approve_record("execution", g_orig, now=NOW)) == "registry_not_anchored")
        import io
        from contextlib import redirect_stdout
        probes = {}
        with tempfile.TemporaryDirectory(dir=str(LIVE)) as d2:
            d2 = Path(d2); pl = d2 / "plan.json"; pl.write_text(json.dumps(mkplan(), sort_keys=True), encoding="utf-8"); gp = d2 / "g.json"; gp.write_text(json.dumps({**g_orig, "execution_plan_sha256": E.file_sha256(pl)}), encoding="utf-8")
            for name, argv in (("plan_ok", ["plan", "--plan", str(pl), "--out-dir", str(d2 / "o")]), ("plan_missing", ["plan", "--out-dir", str(d2 / "o")]), ("repo_redirect", ["plan", "--repo", str(d2), "--out-dir", str(d2 / "o")]),
                               ("load_no_grant", ["load", "--out-dir", str(d2 / "o")]), ("index_no_grant", ["index", "--out-dir", str(d2 / "o")]), ("release_no_grant", ["release", "--out-dir", str(d2 / "o")]), ("provision_no_grant", ["provision", "--out-dir", str(d2 / "o")]), ("publish_no_grant", ["publish", "--out-dir", str(d2 / "o")]),
                               ("load_with_grant", ["load", "--grant", str(gp), "--plan", str(pl), "--out-dir", str(d2 / "o")]), ("provision_with_grant", ["provision", "--grant", str(gp), "--plan", str(pl), "--out-dir", str(d2 / "o")]), ("live_path", ["plan", "--out-dir", str(REPO / "output/unified")])):
                buf = io.StringIO()
                try:
                    with redirect_stdout(buf):
                        rc = CLI.main(argv)
                except SystemExit as e:
                    rc = e.code if isinstance(e.code, int) else "json-exit"; buf.write(str(e.code))
                m = re.search(r'"code": "([a-z_]+)"', buf.getvalue())
                probes[name] = {"exit": rc, "code": m.group(1) if m else ("PATH_FORBIDDEN" if "PATH_FORBIDDEN" in buf.getvalue() else None)}
                probes[name]["d2_exists_after"] = d2.exists()
            # even a grant anchored in a NON-null registry would still hit actual_execution_not_authorized (no driver wiring): emulate by monkeypatching the anchor view in-process
            class FakeAnchor:
                def registry(self, kind): return {"records": {}}
                def approve_record(self, kind, record, *, now, extra_checks=None): return "f" * 64
            orig_load = P.load_root_anchor; orig_mods = CLI._modules
            try:
                P.load_root_anchor = lambda requested_repo=None: FakeAnchor(); CLI._modules = lambda: {"exec": E, "prov": P, "meta": META, "rel": REL, "auth": AUTH}
                buf = io.StringIO()
                assert gp.is_file() and pl.is_file(), f"fixture files missing: {gp.is_file()} {pl.is_file()}"
                with redirect_stdout(buf):
                    try:
                        rc = CLI.main(["load", "--grant", str(gp), "--plan", str(pl), "--out-dir", str(d2 / "o")])
                    except SystemExit as e:
                        rc = e.code if isinstance(e.code, int) else "json-exit"; buf.write(str(e.code))
                m = re.search(r'"code": "([a-z_]+)"', buf.getvalue())
            finally:
                P.load_root_anchor = orig_load; CLI._modules = orig_mods
            FACTS.append({"cli_with_non_null_registry_emulated": {"exit": rc, "code": m.group(1) if m else None, "stdout": buf.getvalue()[:400]}})
            check("cli_with_approved_grant_and_valid_plan_still_refuses_actual_execution_not_authorized_no_driver_wired", m and m.group(1) == "actual_execution_not_authorized", code=m.group(1) if m else None,
                  note="root observation 1 replayed with an emulated non-null registry: no writer/reader/RF client is built and no driver is called; the delivered CLI cannot execute even under a future valid permit without further code")
        FACTS.append({"cli_probes": probes})
        FACTS.append({"d2_files_after_cli_probes": sorted(p.name for p in d2.iterdir()) if d2.exists() else "D2_REMOVED", "gp_exists": gp.is_file(), "pl_exists": pl.is_file(), "d2": str(d2)})
        check("cli_all_mutating_commands_refused_with_null_registries_zero_connection", all(probes[k]["code"] == "registry_not_anchored" and probes[k]["exit"] == 2 for k in ("load_no_grant", "index_no_grant", "release_no_grant", "provision_no_grant", "publish_no_grant", "load_with_grant", "provision_with_grant")), **{k: v["code"] for k, v in probes.items()})
        check("cli_plan_ok_repo_redirect_refused_missing_plan_live_path", probes["plan_ok"]["exit"] == 0 and probes["repo_redirect"]["code"] == "repo_redirection_refused" and probes["plan_missing"]["code"] in ("plan_required", "plan_missing") and probes["live_path"]["code"] == "PATH_FORBIDDEN")
        check("cli_exposes_no_fixture_or_clock_or_trust_flag", not any(a in cli_src for a in ("--fixture", "--clock", "--trust", "--policy", "--anchor-sha", "--registry")))

        # ------------------------------------------------------------------ 6. provisioning (IC8): SQL text, %s quoting, SHOW GRANTS parse, profile/factory compatibility
        sec("6 provisioning: IDENTIFIED BY quoting, SHOW GRANTS parse, profile vs metadata factory")
        cu = [v for k, v in P.PLANNED_STATEMENTS.items() if k.startswith("grant")]
        check("planned_grants_canonical_and_minimal", "SELECT_PRIV" in P.PLANNED_STATEMENTS["grant_reader"] and "LOAD_PRIV" in P.PLANNED_STATEMENTS["grant_writer"] and "SELECT_PRIV" not in P.PLANNED_STATEMENTS["grant_writer"] and "IF NOT EXISTS" not in P.PLANNED_STATEMENTS["create_db"] + P.PLANNED_STATEMENTS["create_text"] + P.PLANNED_STATEMENTS["create_map"])
        # mysql.connector paramstyle: with cursor.execute(sql, (pwd,)) the connector substitutes %s with a properly quoted literal; writing '%s' would yield ''pwd'' (two literals)
        src_cu = prov_src
        check("create_user_uses_quoted_percent_s_placeholder_inside_single_quotes", "IDENTIFIED BY '%s'" in src_cu, note="mysql.connector (paramstyle 'format') already quotes a bound str; wrapping %s in single quotes sends ''<pwd>'' which Doris parses as an empty string followed by an identifier -> CREATE USER fails or sets an unintended credential; the correct form is IDENTIFIED BY %s")
        # profile written by provisioning vs load_m6_profile contract
        body = {"schema": P.PROFILE_SCHEMA["reader"], "user": P.READER_USER, "password": "x" * 32, "host": "127.0.0.1", "port": 9030, "account_host": "172.20.0.1", "target": {"db": P.PLANNED_NEW_DB, "tables": list(P.PLANNED_TABLES)}, "plan": {"authority": "root", "sha256": "p" * 64}}
        with tempfile.TemporaryDirectory(dir=str(LIVE)) as d3:
            pf = Path(d3) / "prof.json"; pf.write_text(json.dumps(body), encoding="utf-8")
            r_code = code_of(lambda: META.load_m6_profile(pf, kind="reader", repo=REPO, expected_plan_sha256="p" * 64, parent={"db": PARENT["db"], "data_version": PARENT["data_version"], "manifest_path": "x", "manifest_sha256": PARENT["manifest_sha256"]}))
        FACTS.append({"profile_written_by_provisioning_vs_metadata_factory": r_code})
        check("profile_written_by_provisioning_is_rejected_by_the_metadata_reader_factory", r_code == "TARGET_INVALID", observed=r_code,
              note="provisioning writes target={db,tables}; load_m6_profile requires target.parent_db / parent_data_version / parent_manifest_sha256 -> the only profile writer and the only profile reader in the candidate disagree; a provisioned reader/writer could never connect")
        # SHOW ALL GRANTS parse against realistic Doris shapes
        rows_r = [("GRANT SELECT_PRIV ON commerce_kb514_reviews_m6v1.m6_review_text_v2 TO 'commerce_kb514_m6ro'@'172.20.0.1'; GRANT SELECT_PRIV ON commerce_kb514_reviews_m6v1.m6_review_index_map_v2 TO 'commerce_kb514_m6ro'@'172.20.0.1';",)]
        rows_w = [("GRANT LOAD_PRIV ON commerce_kb514_reviews_m6v1.m6_review_text_v2 TO 'commerce_kb514_m6rw'@'172.20.0.1';",), ("GRANT LOAD_PRIV ON commerce_kb514_reviews_m6v1.m6_review_index_map_v2 TO 'commerce_kb514_m6rw'@'172.20.0.1';",)]
        check("show_grants_parse_exact_reader_writer", code_of(lambda: P.verify_privileges(rows_r, rows_w)) == "ACCEPTED" and P.verify_privileges(rows_r, rows_w) == {"reader": sorted([("SELECT_PRIV", "m6_review_index_map_v2"), ("SELECT_PRIV", "m6_review_text_v2")]), "writer": sorted([("LOAD_PRIV", "m6_review_index_map_v2"), ("LOAD_PRIV", "m6_review_text_v2")])})
        check("show_grants_wildcard_and_role_refused", code_of(lambda: P.verify_privileges([("GRANT SELECT_PRIV ON *.*.* TO 'u'@'%';",)], rows_w)) == "privilege_wildcard_or_role" and code_of(lambda: P.verify_privileges([("GRANT 'role_x' TO 'u'@'%';",)], rows_w)) == "privilege_wildcard_or_role")
        check("show_grants_missing_table_or_extra_priv_refused", code_of(lambda: P.verify_privileges([("GRANT SELECT_PRIV ON commerce_kb514_reviews_m6v1.m6_review_text_v2 TO 'u'@'%';",)], rows_w)) == "privilege_mismatch" and code_of(lambda: P.verify_privileges(rows_r + [("GRANT CREATE_PRIV ON commerce_kb514_reviews_m6v1.m6_review_text_v2 TO 'u'@'%';",)], rows_w)) == "privilege_mismatch")
        # backticked Doris shape (SHOW CREATE/GRANT output often uses backticks and catalog prefix): does the parser still match?
        bt = [("GRANT SELECT_PRIV ON internal.commerce_kb514_reviews_m6v1.`m6_review_text_v2` TO 'commerce_kb514_m6ro'@'172.20.0.1'; GRANT SELECT_PRIV ON internal.commerce_kb514_reviews_m6v1.`m6_review_index_map_v2` TO 'commerce_kb514_m6ro'@'172.20.0.1';",)]
        FACTS.append({"show_grants_backticked_catalog_prefixed": code_of(lambda: P.verify_privileges(bt, rows_w))})
        check("show_grants_parser_accepts_realistic_backticked_catalog_prefixed_rows", FACTS[-1]["show_grants_backticked_catalog_prefixed"] == "ACCEPTED", observed=FACTS[-1]["show_grants_backticked_catalog_prefixed"])
        check("run_provisioning_never_called_by_cli_and_requires_permit", "run_provisioning(" not in main_src and code_of(lambda: P.run_provisioning(permit=None, anchor=anchor, admin_exec=None, reader_exec=None, writer_exec=None, profile_base=Path(d2), now=NOW)) == "permit_required")
        # icacls nested subprocess: counted; only reachable from write_profile_exclusive on nt
        check("profile_acl_restriction_launches_a_nested_os_subprocess_on_windows", "subprocess.run" in prov_src and '["icacls"' in prov_src, note="each profile write launches icacls (2 launches for reader+writer) -> counts toward the 2-child budget in any real provisioning run; fixture tests that write profiles also launch it")

        # ------------------------------------------------------------------ 7. publish_version_dir (IC7): full64, prefix collision, immutable, atomic
        sec("7 publish_version_dir: full64 identity, prefix collision, immutability, atomic failure")
        with tempfile.TemporaryDirectory(dir=str(LIVE)) as d4:
            rr_ = Path(d4) / "rel"
            v1 = "a" * 64; v1b = "a" * 8 + "b" * 56; v2 = "b" * 64
            files = {"pointer.json": b"{}", "manifest.json": b"{}"}
            r1_ = P.publish_version_dir(rr_, kind="index", full_version=v1, files=files)
            check("publish_first_version_ok", r1_["status"] == "published" and (rr_ / "versions" / f"index__{v1}" / "pointer.json").is_file())
            check("publish_same_bytes_idempotent", P.publish_version_dir(rr_, kind="index", full_version=v1, files=files)["status"] == "idempotent_same_bytes")
            check("publish_same_version_different_bytes_refused", code_of(lambda: P.publish_version_dir(rr_, kind="index", full_version=v1, files={"pointer.json": b"{\"x\":1}", "manifest.json": b"{}"})) == "version_dir_immutable")
            check("publish_prefix_collision_refused", code_of(lambda: P.publish_version_dir(rr_, kind="index", full_version=v1b, files=files)) == "prefix_collision")
            check("publish_other_full_version_ok", P.publish_version_dir(rr_, kind="index", full_version=v2, files=files)["status"] == "published" and not list((rr_ / "versions").glob(".staging-*")))
            check("publish_short_version_refused", code_of(lambda: P.publish_version_dir(rr_, kind="index", full_version="a" * 8, files=files)) == "version_invalid")

        # ------------------------------------------------------------------ 8. IC8 sys.path: no candidate module inserts candidate root; mixed import order
        sec("8 sys.path: candidate modules must not insert candidate root; combined import order")
        before = list(sys.path)
        for n in [k for k in list(sys.modules) if k.startswith(("m6_", "m4_release", "knowledge_bundle", "review_evidence", "commerce_knowledge"))]:
            del sys.modules[n]
        inserted = []
        for p in sorted((CAND / "services").glob("*.py")) + [CAND / "ops/reviews/m6_execute_cli.py", CAND / "ops/reviews/m6_reviews_cli.py"]:
            b = list(sys.path); load("m6_order_" + p.stem, p); inserted.append((p.name, [x for x in sys.path if x not in b]))
        cand_root = str(CAND)
        leaks = [(n, x) for n, xs in inserted for x in xs if cand_root in x or cand_root.replace("\\", "/") in x.replace("\\", "/")]
        FACTS.append({"sys_path_insertions_on_import": inserted})
        check("no_candidate_module_inserts_the_candidate_root_or_subdirs_on_import", not leaks, leaks=leaks)
        # m4_release legacy-compat inserts (REPO/services) — still live-path inserts, legacy section only
        legacy_ins = [(n, x) for n, xs in inserted for x in xs]
        check("sys_path_inserts_remaining_are_only_legacy_live_compat_paths", all("candidate_source" not in x for _, x in legacy_ins), remaining=legacy_ins)

    res = {"reviewer": "session-cc8eb927-dd3c-4f36-b519-df74dcfee266", "stage": "M6-B3", "phase": "execution_implementation", "revision": 3, "actual_turn": 7, "checks": CHECKS, "facts": FACTS,
           "n_checks": len(CHECKS), "n_failed": sum(1 for c in CHECKS if not c["ok"]), "failed_ids": [c["id"] for c in CHECKS if not c["ok"]], "real_io": 0}
    OUT.write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    print(f"\n== {res['n_checks']} checks, {res['n_failed']} failed; real IO: 0")
    print("failed:", res["failed_ids"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
