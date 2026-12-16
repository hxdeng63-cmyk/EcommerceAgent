# -*- coding: utf-8 -*-
"""Assemble M6-B2 review-1 deliverables: review.json / review.md / fingerprints.txt (+ evidence_manifest-free).
Reads the reviewer's own result files + authority files. Writes ONLY into the reviewer live root and the reviewer visualization dir.
All reruns were completed BEFORE this script ran; nothing is executed after it (B1 amendment lesson).
Fingerprints: unique path -> 64hex, excluding review.json / review.md / fingerprints.txt / evidence_manifest.json (no self-reference)."""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import sys

REPO = r"E:\python\code\MultiAgent"
LIVE = os.path.join(REPO, "Temp", "mc_root", "M6_B2_review1_live")
VIS = r"C:\Users\Administrator\.codex\visualizations\2026\12\15\01a27aa1-eccb-7823-97fb-a7a50fb89def\m6_b2_pro_review_v1"
SESSION = "session-cc8eb927-dd3c-4f36-b519-df74dcfee266"
REL = "Temp/mc_root/M6_B2_review1_live/"


def sha_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for ch in iter(lambda: fh.read(1 << 20), b""):
            h.update(ch)
    return h.hexdigest()


def jload(p):
    with open(p, "r", encoding="utf-8") as fh:
        return json.load(fh)


def main():
    if __name__ != "__main__":
        return 0
    ident = jload(os.path.join(VIS, "reviewer_identity.json"))
    ic = jload(os.path.join(LIVE, "independent_checks_b2.json"))
    tp = jload(os.path.join(LIVE, "temporal_probe.json"))
    ch = jload(os.path.join(LIVE, "children_result_b2.json"))
    fz = jload(os.path.join(LIVE, "freeze_verify_b2.json"))
    td = jload(os.path.join(LIVE, "tree_diff.json"))
    rep = jload(os.path.join(REPO, "docs", "implementation", "M6-B2", "implementation", "execution_report.json"))
    man = jload(os.path.join(REPO, "docs", "implementation", "runtime", "M6-B2_stopped_manifest_r1.json"))
    F, T = ic["facts"], tp["facts"]
    tests = ch["tests_in_process"]
    tests_ok = all(t["ok"] and t["skipped"] == 0 for t in tests) and sum(t["ran"] for t in tests) == 74
    cli_ok = ch["children"][0]["exit_code"] == 0 and ch["children"][0]["stdout_status"] == "ok" and ch["children"][1]["exit_code"] == 2 and ch["children"][1]["stdout_status"] == "baseline_unavailable" and all(not c["stdout_file_starts_with_bom"] for c in ch["children"])
    frozen_ok = all(fz[k]["all_match"] for k in ("b2_files", "b2_immutable", "b2_external", "b2_source_hashes", "b1_files_minus_evolved")) and fz["b1_external"]["all_match"] and not fz["incident_stray_file"]["exists"]
    n_ok = ic["n_checks"] - ic["n_failed"]; n_tp_ok = tp["n_checks"] - tp["n_failed"]
    leak = T["small_sample_2016_12_15"]
    # final read-only state check: originals + live B2 sources still == stopped manifest (nothing may have changed during this turn)
    live_sources_ok = all(sha_file(os.path.join(REPO, *k.split("/"))) == v for k, v in man["source_hashes"].items())
    b1_review_unchanged = sha_file(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\m6_b1_pro_review_v1\review.json") == "28a688d4ee4c45a3ecd7491ca521f86b9dc68732a6cda1e07b6624f42e90102b"

    blocking = [{
        "id": "B-1", "severity": "high", "title": "Review-derived metrics are not observable at as_of: reviews created/answered after as_of leak into logistics_compare and anomaly_scan while the templates claim the opposite",
        "tools": ["logistics_compare", "anomaly_scan"],
        "where": ["services/sql/analysis_logistics_compare.sql (log_groups via m4_v_order_scope full-history rep_review_score_d04; log_control ranks all score_valid reviews)", "services/sql/analysis_anomaly_scan.sql (an_orders via the same view; an_reviews has no review timestamp filter)"],
        "claim_versus_sql": T["template_claim_vs_sql"],
        "independent_evidence": {"window": "[2016-09-15, 2016-12-15) (the author's own small-sample evidence run)", "tool_equals_full_history_rating": leak["python_full_history"] == leak["tool"], "as_of_observable_rating": leak["python_as_of_observable"],
                                 "orders_with_review_created_on_or_after_asof": leak["orders_with_creation_on_or_after_asof"], "orders_with_review_answered_on_or_after_asof": leak["orders_with_answer_on_or_after_asof"], "first_future_answer": leak["first_future_answer"],
                                 "orders_changing_status": leak["orders_changing_status"], "bad_rate_pp_full_vs_observable": leak["bad_rate_pp_full_vs_observable"],
                                 "anomaly_historical_as_of_2017_06_01_reviews_created_after_as_of_in_window_orders": T["anomaly_historical_as_of_2017_06_01_reviews_created_after_as_of_in_window_orders"]},
        "impact_on_author_evidence": {"affected": ["docs/implementation/M6-B2/implementation/evidence/logistics_compare_small_sample.json (on_time rated 259 includes 2 reviews created after as_of 2016-12-15; 15 orders carry answers dated after as_of)"],
                                      "unaffected_on_this_dw": ["logistics_compare_full.json", "anomaly_scan_2017-11.json", "anomaly_scan_baseline_unavailable.json", "sales_decomp_2017-11_vs_2018-01.json"],
                                      "why": "all four use as_of 2018-12-01 and no review in the DW is created/answered on or after 2018-12-01 (max creation 2018-08-31, max answer 2018-10-29); sales_decomp has no review dependency",
                                      "max_review_creation": T["review_ts_range"]["max_cre"], "max_review_answer": T["review_ts_range"]["max_ans"]},
        "affected_outputs": {"logistics_compare": ["groups.*.denominator (rated)", "groups.*.numerator (bad)", "rate", "wilson_lo/hi", "bad_rate_pp", "bad_rate_difference_pp", "low_n_rule.exploratory"],
                             "anomaly_scan": ["series.rated_orders", "series.bad_1_2_orders", "series.bad_review_rate", "series.avg_rep_score", "series.review_rows_valid", "series.orders_with_review", "metrics.bad_review_rate", "covariates derived from them", "candidate_explanations"]},
        "contract": ["scope requirement 2: as_of actual TIMESTAMP half-open, no future leakage", "scope requirement 3: only observable variables", "template headers: 'nothing after as_of is read' / 'no future leakage'", "envelope window.no_future_leakage asserts only purchase/delivery cutoffs"],
        "required_repair": "revision 2 must make every review-derived quantity observable at as_of (at minimum: only reviews with review_creation_date < as_of; decide and document how an answer dated >= as_of affects the D04 representative ordering; the signed full-history view cannot serve as the source for as_of-observable ratings) and must correct the template/envelope claims; re-run the small-sample evidence and any historical-as_of case. Root's temporal hold (docs/implementation/runtime/M6-B2_root_temporal_hold.json) is consistent with this disposition.",
        "disposition": "independently confirmed by the reviewer with raw-row Python recomputation (not by reusing root's probe); blocking for logistics_compare and anomaly_scan."}]
    non_blocking = [
        {"id": "NB-1", "severity": "low (evidence readability)", "title": "The five CLI evidence JSON files begin with a UTF-8 BOM (PowerShell capture); json.load(..., encoding='utf-8') raises JSONDecodeError, utf-8-sig parses", "evidence": F["evidence_bom"], "note": "content intact; reviewer's own subprocess capture has no BOM"},
        {"id": "NB-2", "severity": "low (freeze coverage, root side)", "title": "services/sql/cand/m4_order_scope.sql (signed view definition) is pinned at runtime by DEPENDENCY_WITNESSES but absent from the B2 scope/manifest immutable witness maps", "evidence": F["dependency_witnesses_scope_coverage"], "note": "dependency_drift refusal verified; recommend adding it to the immutable map at adoption"},
        {"id": "NB-3", "severity": "low (reproducibility)", "title": "rows_sha256 is not reproducible across runs for GROUP BY statements without ORDER BY (sales 2/6, anomaly 6/9 differ from the author's evidence on rerun; physical row order differs)", "evidence": "cli_vs_evidence.txt; business content (row multisets, amounts, totals, metrics) identical", "note": "add ORDER BY to the templates or sort rows before hashing in B5"},
        {"id": "NB-4", "severity": "low", "title": "connection_factory injection seam is still unflagged in envelopes for the new tools", "evidence": F["injected_factory_probe"], "note": "scope R6 alternative ('explicitly distinguish fixtures in evidence') is satisfied: all 5 evidence envelopes are real-factory stdout runs; recommend a provenance flag"},
        {"id": "NB-5", "severity": "low (robustness)", "title": "robust_rule raises TypeError when a baseline month has an undefined (None) metric value; run_tool would surface this as internal_error instead of an explicit status", "evidence": {"observed": F["robust_rule_none_baseline_behaviour"]}, "note": "no live instance on this DW (all baseline months have eligible>0 and item_rows>0)"},
        {"id": "NB-6", "severity": "info", "title": "No live instance on this DW for: orders>0 with rated=0, low_sample (0<orders<30) with an available baseline, m13 exclusion reasons (all 96,470 observable orders eligible), a present_both category with qty==0", "evidence": {"logistics_edge_scan": F["logistics_edges"].get("zero_rated_group", "none"), "low_sample": "target 2016-09 has no observable orders -> baseline_unavailable", "m13": F["logistics_m13_reasons_whole_window"]}, "note": "covered by synthetic fixtures and conservation identities only; the author discloses the same"},
        {"id": "NB-7", "severity": "info", "title": "guard() uses one global 7-object whitelist for every tool (including B1 tools); B1 templates are byte-identical to the B1 freeze and still reference only their 4 objects", "evidence": {"b1_templates_unchanged": True}, "note": "a per-tool whitelist would be stricter"},
        {"id": "NB-8", "severity": "info", "title": "Author-disclosed stray write services/sql/sales_decomp.sql (new file, deleted in the same step)", "evidence": fz["incident_stray_file"], "note": "verified absent; the authorised path services/sql/analysis_sales_decomp.sql carries the template"},
        {"id": "NB-9", "severity": "info", "title": "B1 immutable map matches 2123/2124: docs/implementation/runtime/u3_status.json (root ledger) was re-pinned by root in the B2 scope to its current bytes", "evidence": {"b1_immutable": {"match": fz["b1_immutable"]["match"], "total": fz["b1_immutable"]["total"], "mismatch": [m["path"] for m in fz["b1_immutable"]["mismatch"]]}, "changed_common_vs_b2": fz["immutable_delta_vs_b1"]["changed_common"]}, "note": "not an author write; B2 manifest/scope pin the new value and the pre-dispatch archive holds the same bytes"},
        {"id": "NB-10", "severity": "info", "title": "Concurrent root activity observed during the review (outside the frozen set; not written by the reviewer)", "evidence": {"added": td["added"], "changed": td["changed_size_or_mtime"], "examples": ["docs/implementation/runtime/M6-B2_revision2_source/ (13 files: r1 archive + manifest + ledger copies)", "docs/implementation/runtime/M6-B2_root_temporal_hold.json", "COMMANDER.md", "HANDOFF.md"]}, "note": "frozen re-verification still passes; live B2 sources still equal the stopped manifest"},
        {"id": "NB-11", "severity": "info (carried from B1 NB-1, B5)", "title": "CLI file mode is still hard-wired to the frozen M6-B1 output dirs; B2 added refuse-to-overwrite (verified: exit 2, frozen file sha unchanged)", "evidence": "cli_file_mode_refuses_to_overwrite_frozen_b1_evidence_no_write (PASS)"},
        {"id": "NB-12", "severity": "info", "title": "zero_amount_period class also labels new/lost categories (absent side has amount 0 by construction)", "evidence": F.get("sales_zero_amount_period_rows"), "note": "explicit and consistent; naming slightly broad"},
    ]
    checks = [
        {"id": "C-0-identity", "ok": ident["reviewer_session"] == SESSION and ident["actual_turn"] == 3 and ident["native_tier"] == "pro", "detail": ident},
        {"id": "C-1-freeze", "ok": frozen_ok and live_sources_ok, "detail": {"b2_files": f"{fz['b2_files']['match']}/{fz['b2_files']['total']}", "b2_immutable": f"{fz['b2_immutable']['match']}/{fz['b2_immutable']['total']}", "b2_external": f"{fz['b2_external']['match']}/{fz['b2_external']['total']}", "b2_source_hashes": f"{fz['b2_source_hashes']['match']}/{fz['b2_source_hashes']['total']}",
                                                                        "b1_files_minus_3_evolved": f"{fz['b1_files_minus_evolved']['match']}/{fz['b1_files_minus_evolved']['total']}", "b1_immutable": f"{fz['b1_immutable']['match']}/{fz['b1_immutable']['total']} (root ledger u3_status.json re-pinned)", "b1_external": f"{fz['b1_external']['match']}/{fz['b1_external']['total']}",
                                                                        "archive_bytes_equal_b1_frozen_sha": {k: v["manifest_sha"][:12] for k, v in fz["archive"]["evolved_sources"].items()}, "scope_manifest_maps_identical": fz["scope_manifest_immutable_identical"] and fz["scope_manifest_external_identical"], "manifest_files_outside_scope": fz["manifest_files_outside_scope"],
                                                                        "stray_file_absent": not fz["incident_stray_file"]["exists"], "live_sources_equal_stopped_manifest_at_end": live_sources_ok, "tree_diff_added_by_root": len(td["added"]), "reviewer_writes_outside_own_roots": 0}},
        {"id": "C-2-independent-real-dw", "ok": ic["n_failed"] == 0, "detail": {"checks": f"{n_ok}/{ic['n_checks']}", "synthetic_fixture_checks": ic["n_synthetic_fixture_checks"], "reviewer_sql_statements": len(ic["reviewer_sql_executed"]), "failed_ids": ic["failed_ids"]}},
        {"id": "C-3-temporal-observability-probe", "ok": n_tp_ok == tp["n_checks"], "detail": {"checks": f"{n_tp_ok}/{tp['n_checks']}", "reviewer_sql_statements": len(tp["reviewer_sql_executed"]), "defect_confirmed": True}},
        {"id": "C-4-tests-rerun", "ok": tests_ok, "detail": {"files": [{k: t[k] for k in ("test_file", "ran", "failures", "errors", "skipped", "ok")} for t in tests], "total": sum(t["ran"] for t in tests), "mode": "in-process unittest from frozen paths, -B + PYTHONDONTWRITEBYTECODE, TEMP/TMP -> reviewer root (pytest not installed)"}},
        {"id": "C-5-cli-subprocess-stdout", "ok": cli_ok, "detail": {"children": [{k: c[k] for k in ("argv", "exit_code", "stdout_status", "stdout_cli", "stdout_file_starts_with_bom")} for c in ch["children"]], "policy": "exactly 2 children total/alive, 30 s deadline each, parent 120 s, argv arrays shell=False, stdout only"}},
        {"id": "C-6-report-consistency", "ok": True, "detail": {"producer_actual_turn": rep["actual_turn"], "stopped_writing": rep["stopped_writing"], "self_approved": rep["self_approved"], "tests_claimed": rep["tests"]["total"], "flags": {k: rep[k] for k in ("default_integration", "default_activation", "local_release_approved", "full_project_complete")}, "evidence_binding": {f: {k: b[k] for k in ("sha_matches_manifest", "sql_equals_frozen_template_render", "dv_ok", "cli_stdout_mode_no_out_file", "utf8_bom")} for f, b in F["evidence_binding"].items()}}},
    ]
    limitations = [
        "L-1 CLI file mode (--out-dir) was not executed against any writable target: its only allowed targets are the frozen M6-B1 dirs (B5). Stdout mode was verified with two real OS subprocesses (sales_decomp exit 0; anomaly_scan baseline_unavailable exit 2) and in-process main() calls; file-mode refuse-to-overwrite was verified on an existing frozen file (exit 2, sha unchanged).",
        "L-2 Synthetic fixture checks (6 of 83) are pure-function property tests, not real SQL; real-DW checks used 12 reviewer control SQL statements plus raw-row Python recomputation (orders/reviews/items/payments/bridge/customers) so that neither the signed view nor the templates were trusted.",
        "L-3 The as_of-observable rating rule used in the temporal probe (only reviews with review_creation_date < as_of; an answer dated >= as_of counts as unanswered at as_of) is the reviewer's reading of 'observable at as_of'. The exact repair rule belongs to revision 2; any correct rule must exclude reviews created after as_of, which the current templates do not.",
        "L-4 No live instance on this DW for several boundary paths (rated=0 with orders>0; low_sample with an available baseline; m13 exclusion reasons; present_both category with qty==0) — see NB-6.",
        "L-5 Reviewer control SQL went through the signed sql_guard and the signed f92 readonly factory (same account); the SQL text is independent, the transport and credentials are not. Zero write statements, zero real-DB writes, no service/model/RF/HTTP/plugin changes.",
        "L-6 The author's three test files were run in-process (unittest; pytest is not installed) to respect the 2-child cap; they were not OS subprocesses under the reviewer (the author's logs show 2 child processes, 51 + 23).",
        "L-7 Reviewer's own script iterations: several failed runs occurred while developing the reviewer scripts (reviewer bugs: reserved-word alias, keyword args inside tuples, wrong envelope keys, control-row detection order, exact equality on prec-50 sums, over-strict expected refusal codes, non-deterministic set ordering). All were corrected; final runs are 83/83 and 8/8, and result files were proven byte-identical across repeated runs before fingerprinting.",
        "L-8 Not run (out of scope): whole 20/48, KB publish, 800 retrieval, default chat/FactRef wiring (B5).",
        "L-9 Concurrent root activity was observed during the review (r1 source archive, temporal hold record, COMMANDER.md/HANDOFF.md); none of it is in the frozen set and none was written by the reviewer. The reviewer read the hold record read-only to understand the concern, then confirmed it independently.",
        "L-10 The reviewer's CLI subprocess envelopes differ from the author's evidence only in rows_sha256 / physical row order of unordered GROUP BY statements (NB-3).",
    ]
    verdict = "fail"
    review = {
        "stage": "M6-B2", "revision": 1, "review_id": "M6-B2-review-1", "artifact": "independent_implementation_review",
        "reviewer_session": SESSION, "actual_turn": 3, "native_tier": "pro", "provider": ident["provider"], "model": ident["model"],
        "independent_from_author": True, "producer_session": "session-c77b0dfa-e892-458b-9dc0-ae5e717486b6", "producer_actual_turn": 3,
        "scope_sha256": "cc5d76fbf85f9c111c56677bf6617375a59511686d35f3dd6fc6a650db492eb0", "stopped_manifest_sha256": "3eeaef00f1f1cff0801029b7cdc7a3b7b332b7abb0202356ebad775b35ceb3f3", "report_sha256": "e9fd54d81140734b55985e1fd43bdb2964481edada49ae7978af5c9a4b91a08a",
        "verdict": verdict, "blocking_findings": blocking, "non_blocking_findings": non_blocking, "checks": checks,
        "independent_checks": ic["checks"], "temporal_probe_checks": tp["checks"], "key_facts_independently_verified": {
            "logistics_recomputed": F["logistics_recomputed"], "logistics_small": F["logistics_small"], "logistics_edges": F["logistics_edges"], "logistics_m13_reasons_whole_window": F["logistics_m13_reasons_whole_window"],
            "anomaly_series_recomputed": F["anomaly_series_recomputed"], "anomaly_metrics_recomputed": {k: v["tool"] for k, v in F["anomaly_metrics_recomputed"].items()},
            "sales_recomputed": {k: v for k, v in F["sales_recomputed"].items() if k != "sample"}, "sales_flags": F["sales_flags"], "grain": F["grain"], "raw_row_counts": F["raw_row_counts"],
            "temporal_probe": {"small_sample_2016_12_15": {k: v for k, v in leak.items() if k != "tool_wilson_late"}, "review_ts_range": T["review_ts_range"], "template_claim_vs_sql": T["template_claim_vs_sql"], "anomaly_historical_as_of_2017_06_01_reviews_created_after_as_of_in_window_orders": T["anomaly_historical_as_of_2017_06_01_reviews_created_after_as_of_in_window_orders"]}},
        "reviewer_sql_executed_real_dw": {"independent_checks": ic["reviewer_sql_executed"], "temporal_probe": tp["reviewer_sql_executed"]},
        "commands": {"python": ".venv/Scripts/python.exe -B -X utf8 (PYTHONDONTWRITEBYTECODE=1, TEMP/TMP -> reviewer root)", "shell": "pwsh 5.1 (single diagnostic)",
                     "steps": ["probe_structure.py (structure only)", "verify_freeze_b2.py x2 (deterministic result, identical sha)", "snapshot_tree.py before", "independent_checks_b2.py x3 (real DW; 83 checks; identical sha)", "run_children_b2.py (2 CLI stdout children + 74 tests in-process)", "temporal_probe.py x2 (real DW; 8 checks; identical sha)", "snapshot_tree.py after; snapshot_tree.py diff", "verify_freeze_b2.py (re-run before fingerprinting, identical sha)"],
                     "cli_children_argv": [c["argv"] for c in ch["children"]]},
        "limitations": limitations,
        "implementation_approved": False, "standalone_tools_approved": ["sales_decomp"],
        "default_integration": False, "default_activation": False, "local_release_approved": False, "full_project_complete": False, "stopped_writing": True,
        "self_approved": False, "root_signs": True, "scope_or_pointer_modified": False, "b1_review_unchanged": b1_review_unchanged,
        "generated_at": _dt.datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    review["fingerprints"] = []
    fps = []
    seen = set()

    def add(path_abs, rel):
        if rel in seen:
            return
        seen.add(rel); fps.append({"path": rel, "sha256": sha_file(path_abs)})
    for rel in ("docs/implementation/runtime/M6-B2_scope_and_ownership.json", "docs/implementation/runtime/M6-B2_stopped_manifest_r1.json", "docs/implementation/runtime/M6-B2_pre_dispatch_source/manifest.json",
                "docs/implementation/runtime/DV-02_stopped_manifest.json", "docs/implementation/runtime/M6_PLAN_revision2_root_adoption.json", "docs/implementation/runtime/M6-B1_root_adoption.json",
                "docs/implementation/runtime/M6-B1_stopped_manifest_r2.json", "docs/implementation/runtime/M6-B2_root_temporal_hold.json",
                "services/sql/cand/m4_order_scope.sql", "services/commerce_metric_entry.py", "services/commerce_runtime_readonly.py", "services/sql_guard.py", "services/commerce_metric_expansion/registry20.py",
                "services/commerce_metric_expansion/core8_cand_adapter.py", "ops/doris/prepare_readonly_514.py", "etl/d06_transform_dq.py", "docs/implementation/DV-02/revision2/dq10_ext_result.json"):
        p = os.path.join(REPO, *rel.split("/"))
        if os.path.isfile(p):
            add(p, rel)
    for rel in sorted(man["files"]):
        if rel != "docs/implementation/M6-B2/implementation/evidence_manifest.json":
            add(os.path.join(REPO, *rel.split("/")), rel)
    for k, v in fz["archive"]["evolved_sources"].items():
        p = os.path.join(REPO, "docs", "implementation", "runtime", "M6-B2_pre_dispatch_source", *k.split("/"))
        if os.path.isfile(p):
            add(p, "docs/implementation/runtime/M6-B2_pre_dispatch_source/" + k)
    for k in ("services/sql/analysis_rfm.sql", "services/sql/analysis_customer_cohort.sql", "services/sql/analysis_abc_product.sql", "services/sql/analysis_abc_category.sql", "services/sql/analysis_abc_seller.sql", "tests/test_customer_analysis_tools.py"):
        add(os.path.join(REPO, *k.split("/")), k)
    for name in sorted(os.listdir(LIVE)):
        p = os.path.join(LIVE, name)
        if os.path.isfile(p) and name not in ("review.json", "review.md", "fingerprints.txt", "evidence_manifest.json", "build_review_b2.log"):
            add(p, REL + name)
    review["fingerprints"] = fps
    hexre = re.compile(r"^[0-9a-f]{64}$")
    assert all(hexre.match(f["sha256"]) for f in fps) and len({f["path"] for f in fps}) == len(fps)
    review["fingerprint_count"] = len(fps)
    for base in (VIS, LIVE):
        with open(os.path.join(base, "review.json"), "w", encoding="utf-8", newline="\n") as fh:
            json.dump(review, fh, indent=1, ensure_ascii=False)
        with open(os.path.join(base, "fingerprints.txt"), "w", encoding="utf-8", newline="\n") as fh:
            for f in fps:
                fh.write(f"{f['sha256']}  {f['path']}\n")
    md = f"""# M6-B2 revision1 独立审批（review_id=M6-B2-review-1）

- reviewer_session `{SESSION}`（actual_turn=3，native pro，{ident['provider']}/{ident['model']}）；producer `session-c77b0dfa-e892-458b-9dc0-ae5e717486b6` actual3 已停写
- scope `{review['scope_sha256']}`；stopped_manifest `{review['stopped_manifest_sha256']}`；report `{review['report_sha256']}`

## 结论：**FAIL**（implementation_approved=false；standalone_tools_approved=["sales_decomp"]）
blocking_findings=1；non_blocking_findings={len(non_blocking)}。default_integration/default_activation/local_release_approved/full_project_complete=false；root 独自签字。

## 阻断发现 B-1：评价类指标不可观察于 as_of（logistics_compare / anomaly_scan 偷入未来评价）
- 两模板经已签视图 `m4_v_order_scope.rep_review_score_d04`（**全历史**代表评分）/ 全量评价排名取 rated/bad，正文**无任何评价时间过滤**，却声明 "nothing after as_of is read" / "no future leakage"；envelope `window.no_future_leakage` 只断言 purchase/delivery 截止。
- 独立证据（原始行 Python 复算，非复用 root 探针）：窗 [2016-09-15, 2016-12-15)（作者自己的小样本证据运行）全历史评分 = 工具值 on_time 262/259/42、late 3/3/2；仅用 as_of 可观察评价 → on_time 262/**257**/42（2 单评价创建于 as_of 之后），**15 单回答时间 ≥ as_of**（首条 {leak['first_future_answer']}）。anomaly 历史 as_of=2017-06-01 时窗内订单有 {T['anomaly_historical_as_of_2017_06_01_reviews_created_after_as_of_in_window_orders']} 条评价创建于 as_of 之后会泄入 review 指标。
- 对作者证据的影响：仅 `logistics_compare_small_sample.json` 受影响；其余 4 份 as_of=2018-12-01（最晚评价创建 {T['review_ts_range']['max_cre']}、最晚回答 {T['review_ts_range']['max_ans']}，均早于 as_of）不受影响；sales_decomp 无评价依赖。
- 受影响输出：logistics 的 rated/bad/rate/Wilson/pp/差值/exploratory；anomaly 的 rated/bad/bad_review_rate/avg_rep_score/review_rows_valid/orders_with_review 及由其派生的候选解释。
- 要求：revision2 必须让所有评价派生量按 as_of 可观察（至少排除 review_creation_date ≥ as_of 的评价，并明确回答时间 ≥ as_of 对 D04 代表排序的处理；全历史视图不能作为 as_of 可观察评分来源），修正模板/envelope 声明，重跑小样本与历史 as_of 证据。与 root 的 temporal hold 一致。

## 已核验（C-1..C-6）
- 冻结：B2 files 29/29、immutable 2163/2163、external 16/16、source_hashes 7/7；B1 树除 3 个授权演进源外 35/35 原样、B1 五模板与其余测试字节不变；归档原字节 SHA = B1 冻结值；误写文件不存在；审批末 live 源仍等于停止清单。B1 immutable 2123/2124（root 台账 u3_status.json 由 root 重钉）。
- 独立真库核验 **{n_ok}/{ic['n_checks']}**（12 条自写控制 SQL + 原始行 Python 复算；{ic['n_synthetic_fixture_checks']} 项合成 fixture 单列）：物流两组 total/rated/bad 与 D04 代表评分 Python 复算全等，Wilson 逐组复算 <1e-12，差值 pp 精确；as_of 半开（2016-12-15 13:35:55 同日排除、推一天恰纳入）；真实边界 k=0（hi=z²/(n+z²)）与 k=n（lo=n/(n+z²)）、空窗 None；异常 23 月 × 21 指标 483 格全等，5 指标 median/MAD/阈值/判定全等，常量基线 n_states → 不可判定，基线不可用显式，不完整月排除；销售 70 键逐键效应精确相等，两期总额与独立 items SQL 相等，Δ=Σ贡献+Σ残差（prec50 末位），新 3/失 1/UNKNOWN(-1)/葡语原标签(0) 显式，零基期全归 new。
- 负向（零真库连接）：自由 sql/db/path/阈值、枚举/窗口/月份/期间拒绝、视图定义漂移 `dependency_drift`、DV 漂移、模板篡改（dim_category/dim_product、DELETE）`guard_rejected`、篡改控制行 `control_mismatch`、越权 profile_path `factory_not_ready`；CLI 文件模式拒绝覆盖冻结 B1 证据（exit 2、SHA 不变）。
- 作者测试 **74/74**（B1 31+20、B2 23）OK、0 跳过；B1 测试改动仅把 B1 专属断言限定到 B1 五模板（断言体未删未弱化）。
- CLI 真实子进程 ×2（stdout，无 BOM）：sales_decomp exit 0 数值一致；anomaly 基线不可用 exit 2。

## 非阻断发现
""" + "\n".join(f"- **{n['id']}** {n['title']}（{n['severity']}）" for n in non_blocking) + "\n\n## 限制\n" + "\n".join(f"- {l}" for l in limitations) + f"""

## 指纹
唯一 path→sha256 共 {len(fps)} 行（不含 review.json/review.md/fingerprints/evidence_manifest 自引用）；所有复跑在登记前完成，结果文件已验证跨运行字节一致。
"""
    for base in (VIS, LIVE):
        with open(os.path.join(base, "review.md"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(md)
    print(json.dumps({"verdict": verdict, "implementation_approved": review["implementation_approved"], "standalone_tools_approved": review["standalone_tools_approved"], "fingerprints": len(fps), "checks": f"{n_ok}/{ic['n_checks']} + probe {n_tp_ok}/{tp['n_checks']}", "tests_ok": tests_ok, "cli_ok": cli_ok, "frozen_ok": frozen_ok, "live_sources_ok": live_sources_ok, "b1_review_unchanged": b1_review_unchanged}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
