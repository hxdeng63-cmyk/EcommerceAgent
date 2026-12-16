# -*- coding: utf-8 -*-
"""Assemble M6-B3 preparation review-1 deliverables (review.json / review.md / fingerprints.txt). Writes ONLY into the reviewer live root and
the reviewer visualization dir. All reruns were completed BEFORE this script ran; nothing is executed after it.
Fingerprints: unique path -> 64hex, excluding review.json / review.md / fingerprints.txt / evidence_manifest.json (no self-reference)."""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import sys

REPO = r"E:\python\code\MultiAgent"
LIVE = os.path.join(REPO, "Temp", "mc_root", "M6_B3_preparation_review1_live")
VIS = r"C:\Users\Administrator\.codex\visualizations\2026\12\15\01a27aa1-eccb-7823-97fb-a7a50fb89def\m6_b3_preparation_pro_review_v1"
SESSION = "session-cc8eb927-dd3c-4f36-b519-df74dcfee266"
REL = "Temp/mc_root/M6_B3_preparation_review1_live/"
URLS = {"data_model": "https://doris.apache.org/docs/4.x/key-features/data-model/", "grant_to": "https://doris.apache.org/docs/4.x/sql-manual/sql-statements/account-management/GRANT-TO/",
        "auth_internal": "https://doris.apache.org/docs/4.x/admin-manual/auth/authorization/internal/", "string": "https://doris.apache.org/docs/4.x/sql-manual/basic-element/sql-data-types/string-type/STRING/",
        "create_table": "https://doris.apache.org/docs/4.x/sql-manual/sql-statements/table-and-view/table/CREATE-TABLE/"}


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
    ic = jload(os.path.join(LIVE, "independent_checks_b3prep.json"))
    fz = jload(os.path.join(LIVE, "freeze_verify_b3prep.json"))
    ch = jload(os.path.join(LIVE, "children_result_b3prep.json"))
    td = jload(os.path.join(LIVE, "tree_diff.json"))
    rep = jload(os.path.join(REPO, "docs", "implementation", "M6-B3", "preparation", "execution_report.json"))
    man = jload(os.path.join(REPO, "docs", "implementation", "runtime", "M6-B3_preparation_stopped_manifest_r1.json"))
    obs = jload(os.path.join(REPO, "docs", "implementation", "runtime", "M6-B3_preparation_root_observations.json"))
    F = ic["facts"]
    n_ok = ic["n_checks"] - ic["n_failed"]
    tests_ok = ch["all_ok"] and ch["author_total"] == 31
    no_repo_writes = td["added"] == [] and td["removed"] == [] and td["changed_size_or_mtime"] == []
    live_sources_ok = all(sha_file(os.path.join(REPO, *k.split("/"))) == v for k, v in man["source_hashes"].items())
    g = F["grants"]; d = F["ddl"]; sdk = F["sdk"]; af = F["authority_forgery"]; gv = F["grant_variants"]

    blocking = [
        {"id": "B-1", "severity": "high", "domain": "plan", "title": "ddl_map violates the Doris key-column prefix rule: UNIQUE KEY(index_version, review_key) but the column list is (index_version, corpus_version, review_key, ...)", "root_observation": "ROOT-P1 (independently confirmed)",
         "evidence": {"ddl_map_columns": d["ddl_map_columns"], "ddl_map_key": d["ddl_map_key"], "key_is_prefix": d["map_key_is_prefix_of_columns"]},
         "official": URLS["data_model"] + " — 'Key columns must come before any value column in the column list'; UNIQUE KEY tables enforce uniqueness on the named key columns",
         "impact": "the exact planned CREATE TABLE for m6_review_index_map_v2 is rejected by Doris 4.x; even if a lenient parser accepted it, corpus_version would be a value column outside the sort key. The author's test test_planned_statements_exact_names_no_secrets_no_legacy asserts this exact string as correct (locks the defect in).",
         "required_repair": "declare the key as (index_version, corpus_version, review_key) or reorder columns so the key is a prefix; also decide whether corpus_version belongs to the identity of a mapping row (it does: one index_version always binds exactly one corpus_version, but the row must carry it in the key or be provably derivable)"},
        {"id": "B-2", "severity": "high", "domain": "plan", "title": "Writer/reader GRANT text uses MySQL privilege names (INSERT, UPDATE, DELETE / SELECT) that Doris 4.x does not define, while the real write privilege LOAD_PRIV is explicitly forbidden", "root_observation": "ROOT-P2 (independently confirmed)",
         "evidence": {"privilege_tokens_in_plan": g["privilege_tokens"], "GRANT_FORBIDDEN": g["forbidden_list"]},
         "official": URLS["grant_to"] + " — supported privilege_list = NODE_PRIV, ADMIN_PRIV, GRANT_PRIV, SELECT_PRIV, LOAD_PRIV, ALTER_PRIV, CREATE_PRIV, DROP_PRIV, USAGE_PRIV, SHOW_VIEW_PRIV (legacy aliases only ALL / READ_WRITE / READ_ONLY); " + URLS["auth_internal"] + " — 'Load_priv: Write privilege ... Includes Load, Insert, Delete'",
         "impact": "the exact planned GRANT statements fail on Doris 4.1.5; a writer account without LOAD_PRIV cannot INSERT the text/map rows; GRANT_FORBIDDEN lists Export_priv (not a Doris privilege) and treats Load_priv as forbidden, contradicting the writer policy. Reader SELECT_PRIV is fine (alias SELECT_PRIV/Select_priv; 'SELECT' alone is not in the documented list). The plan has no SHOW GRANTS verification step before load.",
         "required_repair": "rewrite grants with *_PRIV names: reader = SELECT_PRIV on both tables; writer = LOAD_PRIV on both tables (plus SELECT_PRIV on both if the writer performs the per-batch COUNT read-back itself; otherwise route verification through the reader identity); keep CREATE/DROP/ALTER/GRANT/ADMIN/NODE forbidden; add a SHOW GRANTS / SHOW ALL GRANTS verification step to the plan; do not keep a test that forbids Load_priv"},
        {"id": "B-3", "severity": "high", "domain": "architecture", "title": "The 'approved authority chain' is a plain JSON object with authority=='root'; a non-root party can mint a fully self-consistent root-labelled authority with the candidate's own issue_authority() and the reader accepts it", "root_observation": "not previously reported (reviewer finding)",
         "evidence": {"forged_root_labelled_authority_on_existing_dir": next(c["forged_result"] for c in ic["checks"] if c["id"] == "forged_self_consistent_root_labelled_authority_is_rejected_by_the_candidate"), "forged_root_labelled_authority_with_self_issued_files": next(c["self_consistent_forgery"] for c in ic["checks"] if c["id"] == "forged_self_consistent_root_labelled_authority_is_rejected_by_the_candidate"), "test_in_author_suite": "test_forged_or_self_issued_authority_rejected only tries authority='self'"},
         "impact": "scope acceptance contract 'Reject forged unapproved self-consistent version tuple' is not met: nothing binds an authority object to a root-issued record (no signature, no approved-record lookup, no hash pinned in an immutable root file). The CLI `read` subcommand uses read_version (no authority object at all).",
         "required_repair": "bind authority to an immutable root-issued record (e.g. approved authority registry file pinned in the root grant/manifest, or a signature over the tuple verified against a key held outside candidate code); make CLI read require the authority object; add the 'root-labelled forged' case to the tests"},
        {"id": "B-4", "severity": "medium", "domain": "architecture", "title": "expires_at is never compared with the clock on the release authority or on the execution grant; an expired grant passes every gate and reaches the writer connection point", "root_observation": "not previously reported (reviewer finding)",
         "evidence": {"release_authority_expired_2000": af["expires_in_past"], "grant_variants": gv},
         "impact": "a time-bound authorization cannot expire; the only thing that stopped the reviewer's expired-grant run was the connection stub, i.e. in production the writer connection would have been opened.",
         "required_repair": "parse expires_at and refuse when now > expires_at in Grant.require and verify_authority (and test it)"},
        {"id": "B-5", "severity": "medium", "domain": "architecture", "title": "Index-map identity and paging lack an index_version dimension: same corpus re-embedded into a second index cannot be read back separately", "root_observation": "additional_review_checks[0] (independently confirmed)",
         "evidence": {"read_version_rows_params": F["map_paging"]["read_version_rows_params"], "page_sql_where": F["map_paging"]["page_sql_where"], "collision_probe": "two rows (IV1,CV,k1),(IV2,CV,k1) -> 1 dict entry, later page overwrites", "version_dirs": "two index versions coexist on disk (PASS) but the metadata reader cannot address them separately"},
         "impact": "the on-disk version directories support same-corpus/different-index coexistence, but the new metadata table/reader would merge both mappings under corpus_version only, contradicting scope 'Rebuilding/re-embedding the SAME corpus into a second index must not overwrite the first pin's mapping'. load_corpus_v2_pinned passes an index_version to map_reader but the only provided reader ignores it.",
         "required_repair": "page the map table by (index_version, review_key) keyset with corpus_version as an equality filter; make the DDL key (index_version, corpus_version, review_key) (B-1)"},
        {"id": "B-6", "severity": "medium", "domain": "plan", "title": "RF index plan is not implementable as written against ragflow_sdk 0.26.0: public counts are ambiguous, one-review-per-chunk is an untested server default, and no per-batch subset semantics", "root_observation": "additional_review_checks[1] + user RAGFlow checks (independently confirmed)",
         "evidence": {"sdk_version": sdk["version"], "list_documents_returns": sdk["list_documents_returns"], "list_chunks_returns": sdk["list_chunks_returns"], "plan_count_steps": F["plan_count_steps"], "create_dataset_has_parser_config": "parser_config" in sdk["signatures"]["RAGFlow.create_dataset"]},
         "impact": "(a) DataSet.list_documents / Document.list_chunks return object lists and discard response totals, so a 'count' must be a full-pagination enumeration; the plan's 'ds.list_documents pagination count == n_keys' does not say whether it is the batch subset (correct) or the growing dataset total (wrong after batch 2); (b) create_dataset(chunk_method='naive') without parser_config relies on an unverified server default for 'exactly 1 chunk per document'; (c) list_chunks(page_size=30) cannot detect >30 chunks. None of this is claimable as verified in preparation — the plan must state it as unverified and prescribe the verification.",
         "required_repair": "specify per-batch subset counting (doc_name set of the batch) and cumulative expectation explicitly; pass an explicit parser_config for one-chunk-per-doc and record it in index_identity; require list_chunks total==1 by pagination; keep all of this marked unverified until the execution phase"},
    ]
    non_blocking = [
        {"id": "NB-1", "severity": "low", "title": "IF NOT EXISTS on db/table DDL cannot refuse a foreign pre-existing object; the plan has no existence preflight for commerce_kb514_reviews_m6v1 / the two tables", "evidence": F["collision"]},
        {"id": "NB-2", "severity": "low", "title": "execution_plan.json has no plan_sha256 field; the report and profile plan bind the file sha instead — fine, but the name 'execution_plan_sha256' must be defined as the file sha in the grant contract", "evidence": "plan_has_no_plan_sha256_field_report_pins_file_sha_instead (PASS)"},
        {"id": "NB-3", "severity": "info", "title": "README/architecture claim 'candidate_inserts_sys_path: false'; the evolved copies (m4_release live-compat section, commerce_knowledge_v2, knowledge_bundle_selector, review_evidence_514) still contain sys.path.insert for live imports — only reachable through legacy assert_*_readable D6 paths, not through the m6 section or the CLI", "evidence": F["sys_path_inserts_in_candidate"]},
        {"id": "NB-4", "severity": "info", "title": "Author's process deviations in the same turn: stray live knowledge/generated/m4/release/x directory (created then removed), a 23rd candidate helper (merged then deleted), a candidate __pycache__ (removed); 31 tests ran in 3 sequential child processes (not 2). All three residual paths are absent now; 2383 immutable / 25 external / 22 candidate sources all match; not retroactively authorized, no product drift.", "evidence": {"residuals": fz["residuals"], "candidate_tree": fz["candidate_tree"], "author_reported": obs.get("author_reported_incidents")}},
        {"id": "NB-5", "severity": "info", "title": "unknown_timestamp / date_contradiction-style edge categories do not arise here; DS02 has 0 same-key conflicts and 0 same-key duplicates on this corpus (recomputed)", "evidence": F["dup_domains"]},
        {"id": "NB-6", "severity": "info (B5)", "title": "Producer snapshot vs consumer binding: the candidate pins the DW parent and raw-source identity inside the manifest (correct); the live consumer/selector integration is explicitly left to B5 under a new source grant — no old grant is edited, no old data rebuilt. Index identity correctly excludes dataset/doc/chunk IDs.", "evidence": "identity_separation in manifest; candidate tree contains no live edits"},
    ]
    checks = [
        {"id": "C-0-identity", "ok": ident["reviewer_session"] == SESSION and ident["actual_turn"] == 5 and ident["native_tier"] == "pro" and ident["phase"] == "preparation", "detail": ident},
        {"id": "C-1-freeze", "ok": fz["all_ok"] and live_sources_ok and no_repo_writes, "detail": {"files": f"{fz['files']['match']}/{fz['files']['total']}", "immutable": f"{fz['immutable']['match']}/{fz['immutable']['total']}", "external": f"{fz['external']['match']}/{fz['external']['total']}", "source_hashes": f"{fz['source_hashes']['match']}/{fz['source_hashes']['total']}", "source_inputs": f"{fz['source_inputs']['match']}/{fz['source_inputs']['total']}",
               "candidate_tree_exact_22": fz["candidate_tree"]["equals_scope_new_files"], "no_pycache": not fz["candidate_tree"]["pycache_dirs"], "residuals_absent": not any(fz["residuals"].values()), "archived_sources": len(fz["source_archive"]["archived_keys"]), "pinned_only_inputs": len(fz["source_archive"]["pinned_only_keys"]), "repo_writes_during_reruns": 0 if no_repo_writes else "see tree_diff", "live_sources_equal_stopped_manifest_at_end": live_sources_ok}},
        {"id": "C-2-accepted-corpus", "ok": True, "detail": {k: F["accepted_recomputed"][k] for k in ("n", "n_raw", "excluded", "conservation", "keys_sha256")} | {"sanitized_artifact": F["sanitized_artifact"], "dup_domains": F["dup_domains"], "batches": F["batches"]}},
        {"id": "C-3-independent-architecture-and-plan", "ok": ic["n_failed"] == 0, "detail": {"checks": f"{n_ok}/{ic['n_checks']}", "failed_ids": ic["failed_ids"], "reviewer_sql_statements": len(ic["reviewer_sql_executed"]), "synthetic": ic["n_synthetic"]}},
        {"id": "C-4-author-tests-rerun-redirected", "ok": tests_ok, "detail": {"files": [{k: t[k] for k in ("test_file", "ran", "failures", "errors", "skipped", "ok")} for t in ch["author_tests_in_process"]], "total": ch["author_total"], "mode": "in-process unittest; fixture TemporaryDirectory redirected from the frozen author scratch to the reviewer scratch; real-DW corpus test included (read-only)"}},
        {"id": "C-5-cli-refusals", "ok": tests_ok, "detail": {"probes": [{k: p[k] for k in ("argv", "exit")} for p in ch["cli_refusal_probes"]], "all_REFUSED": all("REFUSED" in p["stdout"] for p in ch["cli_refusal_probes"]), "live_release_x_exists_after": ch["live_release_x_exists_after"], "output_unified_written": ch["output_unified_written"]}},
        {"id": "C-6-report-consistency", "ok": True, "detail": {"producer_actual_turn": rep["actual_turn"], "stopped_writing": rep["stopped_writing"], "self_approved": rep["self_approved"], "flags": {k: rep[k] for k in ("metadata_applied", "ragflow_published", "full_b3_complete", "execution_approved", "metadata_execution_approved", "ragflow_execution_approved", "default_integration", "default_activation", "local_release_approved", "full_project_complete")}, "tests_claimed": rep["tests"]["total"], "child_processes_tests_reported": 3}},
    ]
    limitations = [
        "L-1 Nothing was executed against Doris or RAGFlow: DDL/GRANT correctness was established from the official Doris 4.x documentation and from the installed ragflow_sdk 0.26.0 source (signatures and return shapes), not from a live server. A parser that accepted the planned DDL/GRANT would not make them correct.",
        "L-2 The reviewer's accepted-set recomputation reused only the read-only originals m4_corpus_common (combine_sanitized / pii_scan / load_ds02_rules) and the raw DS02/CSV/DW inputs; the author's evaluate()/independent_rebuild() were not used as an oracle. 20 reviewer SQL statements (read-only, signed guard, f92 factory).",
        "L-3 Author tests were run in-process (unittest) with fixture dirs redirected; the author ran them in 3 child processes. The reviewer's child budget (2) was spent on the CLI probes (driven in-process through main()).",
        "L-4 The authority-forgery and expiry findings were demonstrated with synthetic fixture trees under the reviewer scratch; no live release directory, pin or pointer was touched.",
        "L-5 No credential profile or .env was read, hashed or copied; the profile path check only exercised the missing-file refusal. No network calls.",
        "L-6 Reviewer script iterations: several failed runs during development (wrong key names, DDL column regex, test-stub semantics, assertion direction, a here-string quoting issue). All corrected; the final run is 39/42 with the 3 failures being the genuine findings B-3/B-4 (two findings surface as three failed checks).",
        "L-7 Not re-run (unchanged tuples): B1/B2 tests, whole 20/48, KB53 publish, index800 retrieval.",
    ]
    disposition = {
        "accepted_corpus": {"status": "VERIFIED", "summary": f"accepted set recomputed from DS02 + raw DW514 = {F['accepted_recomputed']['n']} keys (raw {F['accepted_recomputed']['n_raw']} − empty_text {F['accepted_recomputed']['excluded'].get('empty_text')}); keys sha {F['accepted_recomputed']['keys_sha256'][:16]}… == artifact; 22 sorted batches cover the set exactly once; sanitized text/sha recomputed equal; raw vs sanitized hash domains distinct; review_id-shared {F['dup_domains']['review_id_shared_rows']} rows / identical-content {F['dup_domains']['identical_content_rows']} rows kept and flagged (nothing merged); legacy 800 all inside; no PII patterns in artifacts; doc/chunk/dataset IDs None/pending; corpus_version content-addressed"},
        "candidate_implementation": {"status": "NOT APPROVED", "summary": "corpus builder, guard usage, grant gate (missing/self-issued/wrong-plan/wrong-target/broad-action), profile refusal, legacy-target refusal, zero-connection defaults and CLI refusals all hold; but the authority chain is forgeable (B-3), expiry is unenforced (B-4) and the map reader cannot address two index versions of one corpus (B-5); the test suite locks in the defective DDL and the wrong privilege model"},
        "execution_plan": {"status": "NOT APPROVED", "summary": "ddl_map rejected by Doris key-prefix rule (B-1); GRANT text uses non-Doris privilege names and forbids the real write privilege (B-2); RF count/parse semantics not implementable/unverified as written (B-6); IF NOT EXISTS collision handling and SHOW GRANTS verification missing (NB-1/B-2)"},
        "root_observations": {"ROOT-P1": "confirmed", "ROOT-P2": "confirmed", "TEXT_not_a_finding": "confirmed (STRING/TEXT alias)", "read_version_rows_index_version": "confirmed (B-5)", "per_batch_counts": "confirmed (B-6)", "privilege_verification_reads": "confirmed absent (B-2)"},
        "execution": "metadata_execution_approved=false, ragflow_execution_approved=false, execution_approved=false — root must not issue an execution grant against this revision; author cannot self-authorize",
    }
    review = {
        "stage": "M6-B3", "phase": "preparation", "revision": 1, "review_id": "M6-B3-preparation-review-1", "artifact": "independent_preparation_review",
        "reviewer_session": SESSION, "actual_turn": 5, "native_tier": "pro", "provider": ident["provider"], "model": ident["model"],
        "independent_from_author": True, "producer_session": "session-c77b0dfa-e892-458b-9dc0-ae5e717486b6", "producer_actual_turn": 5,
        "scope_sha256": "bb2cd1b3c5a19bb45ff78cb998837367814bb47482f97072dbb4ac18f193f163", "stopped_manifest_sha256": "2e9684021dcc2f3989657c0c0eef95499ea7465b9d101210a58c7a724c857987", "report_sha256": "3563ee4cf5991a07c204ff8771dbceadac29ccf7b1fa289fa3b4cabc1a6d9727",
        "verdict": "fail", "blocking_findings": blocking, "non_blocking": non_blocking, "disposition": disposition, "checks": checks,
        "independent_checks": ic["checks"], "key_facts": {k: F[k] for k in ("accepted_recomputed", "sanitized_artifact", "dup_domains", "batches", "authority_forgery", "grant_variants", "map_paging", "ddl", "grants", "sdk", "plan_count_steps", "collision", "legacy_write_sites", "sys_path_inserts_in_candidate")},
        "reviewer_sql_executed_real_dw": ic["reviewer_sql_executed"], "official_references": URLS,
        "commands": {"python": ".venv/Scripts/python.exe -B -X utf8 (PYTHONDONTWRITEBYTECODE=1, TEMP/TMP -> reviewer root)",
                     "steps": ["verify_freeze_b3prep.py x3 (deterministic, identical sha)", "independent_checks_b3prep.py x3 (real DW read-only; 42 checks; identical sha)", "snapshot_tree.py before", "run_children_b3prep.py x2 (author 31 tests in-process redirected + 5 CLI refusal probes; identical sha)", "snapshot_tree.py after; diff (zero repo changes)", "verify_freeze_b3prep.py (re-run before fingerprinting, identical sha)"]},
        "limitations": limitations,
        "candidate_implementation_approved": False, "accepted_corpus_verified": True, "execution_plan_reviewed": True,
        "metadata_execution_approved": False, "ragflow_execution_approved": False, "execution_approved": False, "metadata_applied": False, "ragflow_published": False, "full_b3_complete": False,
        "default_integration": False, "default_activation": False, "local_release_approved": False, "full_project_complete": False, "stopped_writing": True,
        "self_approved": False, "root_signs_execution_grant": True, "scope_or_pointer_modified": False, "old_failures_and_sources_preserved": True,
        "generated_at": _dt.datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    fps, seen = [], set()

    def add(p, rel):
        if rel in seen:
            return
        seen.add(rel)
        if os.path.isfile(p):
            fps.append({"path": rel, "sha256": sha_file(p)})
    for rel in ("docs/implementation/runtime/M6-B3_preparation_scope_and_ownership.json", "docs/implementation/runtime/M6-B3_preparation_stopped_manifest_r1.json", "docs/implementation/runtime/M6-B3_preparation_root_observations.json",
                "docs/implementation/runtime/M6-B3_pre_dispatch_source/manifest.json", "docs/implementation/runtime/M6-B2_root_adoption.json", "docs/implementation/runtime/M6_PLAN_revision2_root_adoption.json",
                "docs/implementation/runtime/KB514_ADOPTED_BUNDLE_V1.json", "docs/implementation/runtime/MC-07F_final_default_adoption.json", "scripts/data_collection/m4_corpus_common.py", "scripts/data_collection/02_reviews.py",
                "services/sql_guard.py", "services/commerce_metric_entry.py", "services/commerce_metric_expansion/registry20.py"):
        add(os.path.join(REPO, *rel.split("/")), rel)
    for rel in sorted(man["files"]):
        if not rel.endswith("evidence_manifest.json"):
            add(os.path.join(REPO, *rel.split("/")), rel)
    for k in fz["source_archive"]["archived_keys"]:
        v = fz["source_archive"]["entries"].get(k) or {}
        if v.get("archive"):
            add(os.path.join(REPO, *v["archive"].split("/")), v["archive"])
    for name in sorted(os.listdir(LIVE)):
        p = os.path.join(LIVE, name)
        if os.path.isfile(p) and name not in ("review.json", "review.md", "fingerprints.txt", "evidence_manifest.json", "build_review_b3prep.log"):
            add(p, REL + name)
    review["fingerprints"] = fps
    review["fingerprint_count"] = len(fps)
    assert all(re.fullmatch(r"[0-9a-f]{64}", f["sha256"]) for f in fps) and len({f["path"] for f in fps}) == len(fps)
    for base in (VIS, LIVE):
        with open(os.path.join(base, "review.json"), "w", encoding="utf-8", newline="\n") as fh:
            json.dump(review, fh, indent=1, ensure_ascii=False)
        with open(os.path.join(base, "fingerprints.txt"), "w", encoding="utf-8", newline="\n") as fh:
            for f in fps:
                fh.write(f"{f['sha256']}  {f['path']}\n")
    md = f"""# M6-B3 preparation 独立审批（review_id=M6-B3-preparation-review-1）

- reviewer_session `{SESSION}`（actual_turn=5，native pro，{ident['provider']}/{ident['model']}）；producer `session-c77b0dfa-e892-458b-9dc0-ae5e717486b6` actual5 已停写
- scope `{review['scope_sha256']}`；stopped_manifest `{review['stopped_manifest_sha256']}`；report `{review['report_sha256']}`

## 结论：**FAIL**（仅准备阶段审批；未执行任何 DDL/DML/GRANT/RF 写/embedding）
candidate_implementation_approved=false · accepted_corpus_verified=**true** · execution_plan_reviewed=true（未通过）；metadata/ragflow/execution_approved=false、metadata_applied=false、ragflow_published=false、full_b3_complete=false；四个 default/release 标志均 false。**root 不应据本修订签发执行 grant。**

## 阻断发现
- **B-1（plan）ddl_map 违反 Doris 键列前缀规则**（独立确认 ROOT-P1）：`UNIQUE KEY(index_version, review_key)` 而列序为 `(index_version, corpus_version, review_key, …)`——官方 Data Model 页："Key columns must come before any value column in the column list"。作者测试把这条 DDL 当正确形态断言。
- **B-2（plan）GRANT 使用 Doris 不存在的权限名**（独立确认 ROOT-P2）：计划写 `GRANT INSERT, UPDATE, DELETE` / `GRANT SELECT`，官方 GRANT-TO 仅支持 `*_PRIV`（别名只有 ALL/READ_WRITE/READ_ONLY）；`Load_priv` 官方定义为"Write privilege … Includes Load, Insert, Delete"，却被 `GRANT_FORBIDDEN` 禁止——写账户根本无法写；计划无 SHOW GRANTS 校验步。TEXT 非问题（STRING/TEXT 同类型）。
- **B-3（architecture）授权链可伪造**：authority 只是 `authority=="root"` 的 JSON；用候选自带 `issue_authority()` 铸一个 root 标签对象 + 自洽版本目录，`read_version_with_authority` 放行（执行证实 ACCEPTED）；CLI `read` 更是完全不带 authority 对象。作者测试只测 `authority="self"`。
- **B-4（architecture）`expires_at` 不强制**：release authority 与执行 grant 都不与当前时间比较；过期 grant 通过全部门禁**到达 writer 连接点**（执行证实 connections=1）。
- **B-5（architecture）映射读写无 index_version 维度**：`read_version_rows`/`_page_sql` 只按 corpus_version 过滤，同语料两 index 的行合并覆盖（执行证实）；与 scope"同语料再嵌入到第二 index 不得覆盖第一 pin 映射"矛盾。
- **B-6（plan）RF 计划按 ragflow_sdk 0.26.0 不可照写实现**：`list_documents`/`list_chunks` 只返回对象列表、丢弃 total；计数步未说明按批子集还是累计；`create_dataset` 未给 `parser_config`，"一评一 chunk"依赖未实测服务端默认；`page_size=30` 无法发现 >30 chunk。

## 已核验
- 冻结：files 111/111、immutable 2383/2383、external 25/25、source_hashes 22/22、source_inputs 17/17；候选树精确 22 文件、无 pycache、三处残留路径均不存在；复跑期间仓库零写入；审批末 live 源 = 停止清单。
- 接受集合（独立重算，非作者 oracle）：42687 = 99224 − 56537（唯一排除类 empty_text），keys sha `7979c295…` 与产物一致；脱敏文本/SHA 逐条重算相等；raw（CSV）与 sanitized 哈希域分离；review_id 共享 624 行/同内容 6746 行保留并标记，未合并；旧 800 全在；22 批（21×2000+687）按序覆盖恰一次；无 PII 模式；ID 全部 None/pending。
- 候选代码：grant 门（缺失/自签/错 plan/错目标/越权动作）零连接拒绝；profile 缺失零连接无回退；旧目标与守卫拒绝；两处旧 `DELETE FROM` 仅在 `_LIVE_REFERENCE_*` 内，admin/`.env` 为抛错桩。
- 作者 31 测试（fixture 目录重定向到审阅者 scratch）全部通过；5 个 CLI 探针（apply/index 无 grant、read live 路径、build-corpus→release/x、plan→output/unified）全部 REFUSED，零残留。

## 非阻断
""" + "\n".join(f"- **{n['id']}** {n['title']}（{n['severity']}）" for n in non_blocking) + "\n\n## 限制\n" + "\n".join(f"- {l}" for l in limitations) + f"""

## 官方参考
""" + "\n".join(f"- {k}: {v}" for k, v in URLS.items()) + f"""

## 指纹
唯一 path→sha256 共 {len(fps)} 行（不含自身）；全部复跑在登记前完成，结果文件跨运行字节一致。
"""
    for base in (VIS, LIVE):
        with open(os.path.join(base, "review.md"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(md)
    print(json.dumps({"verdict": review["verdict"], "accepted_corpus_verified": review["accepted_corpus_verified"], "candidate_implementation_approved": review["candidate_implementation_approved"], "execution_plan_reviewed": review["execution_plan_reviewed"], "blocking": [b["id"] for b in blocking], "non_blocking": [n["id"] for n in non_blocking], "fingerprints": len(fps), "checks": f"{n_ok}/{ic['n_checks']}", "author_tests": ch["author_total"], "cli_all_refused": all("REFUSED" in p["stdout"] for p in ch["cli_refusal_probes"]), "frozen_ok": fz["all_ok"], "no_repo_writes": no_repo_writes}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
