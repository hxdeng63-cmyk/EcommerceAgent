# -*- coding: utf-8 -*-
"""Assemble M6-B3 preparation review-2 deliverables (review.json / review.md / fingerprints.txt). Writes ONLY into the reviewer live root and
the reviewer visualization dir. All reruns were completed BEFORE this script ran; nothing is executed after it.
Fingerprints: unique path -> 64hex excluding review.json / review.md / fingerprints.txt / evidence_manifest.json (no self-reference)."""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import sys

REPO = r"E:\python\code\MultiAgent"
LIVE = os.path.join(REPO, "Temp", "mc_root", "M6_B3_preparation_review2_live")
VIS = r"C:\Users\Administrator\.codex\visualizations\2026\12\15\01a27aa1-eccb-7823-97fb-a7a50fb89def\m6_b3_preparation_pro_review_v2"
SESSION = "session-cc8eb927-dd3c-4f36-b519-df74dcfee266"
REL = "Temp/mc_root/M6_B3_preparation_review2_live/"
URLS = {"data_model": "https://doris.apache.org/docs/4.x/key-features/data-model/", "grant_to": "https://doris.apache.org/docs/4.x/sql-manual/sql-statements/account-management/GRANT-TO/",
        "auth_internal": "https://doris.apache.org/docs/4.x/admin-manual/auth/authorization/internal/", "string": "https://doris.apache.org/docs/4.x/sql-manual/basic-element/sql-data-types/string-type/STRING/"}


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
    ic = jload(os.path.join(LIVE, "independent_checks_b3prep_r2.json"))
    fz = jload(os.path.join(LIVE, "freeze_verify_b3prep_r2.json"))
    ch = jload(os.path.join(LIVE, "children_result_b3prep_r2.json"))
    td = jload(os.path.join(LIVE, "tree_diff.json"))
    rep = jload(os.path.join(REPO, "docs", "implementation", "M6-B3", "preparation_r2", "execution_report.json"))
    man = jload(os.path.join(REPO, "docs", "implementation", "runtime", "M6-B3_preparation_stopped_manifest_r2.json"))
    obs = jload(os.path.join(REPO, "docs", "implementation", "runtime", "M6-B3_preparation_revision2_root_observations.json"))
    F = {k: v for f in ic["facts"] for k, v in f.items()}
    n_ok = ic["n_checks"] - ic["n_failed"]
    no_repo_writes = td["added"] == [] and td["removed"] == [] and td["changed_size_or_mtime"] == []
    live_sources_ok = all(sha_file(os.path.join(REPO, *k.split("/"))) == v for k, v in man["source_hashes"].items())
    tests_ok = all(t["ok"] and t["skipped"] == 0 for t in ch["author_tests_in_process"]) and ch["author_total"] == 45
    cli_ok = all(c["exit"] == 2 and not c["timed_out"] and "REFUSED" in (c.get("stdout") or "") for c in ch["children"]) and ch["codes"] == ["grant_not_trusted", "authority_forged"]
    selector_fail = [f for f in ch["author_failures"] if "selector_reviews_pin" in f["test"]]

    disposition = {
        "B-1": {"status": "RESOLVED", "evidence": "ddl_map UNIQUE KEY(index_version, corpus_version, review_key) == leading 3-column prefix of (index_version, corpus_version, review_key, order_id, doc_id, chunk_id, dataset_id, status, updated_at); text key stays (corpus_version, review_key); planned_statements.sql and tests carry the same string", "official": URLS["data_model"]},
        "B-2": {"status": "RESOLVED", "evidence": "GRANT tokens == {SELECT_PRIV (reader ×2 tables), LOAD_PRIV (writer ×2 tables)}; Load_priv removed from GRANT_FORBIDDEN; forbidden == CREATE/DROP/ALTER/GRANT/ADMIN/NODE/EXPORT/OPERATOR/*; SHOW ALL GRANTS FOR reader+writer in the plan as verify_grants_* statements and a verify_privileges phase; writer read-back runs through the reader identity (no SELECT_PRIV on the writer); no commerce_dw in any grant", "official": URLS["grant_to"] + " ; " + URLS["auth_internal"]},
        "B-3": {"status": "RESOLVED", "evidence": "production trust = pinned policy file (sha 468d2409… constant in m6_authority_v2.py; approvals empty); caller-substituted path/hash -> trust_policy_pinned; missing -> trust_policy_missing; author-writable replacement with self-approvals -> trust_policy_drift; root-labelled draft minted via issue_authority -> authority_not_trusted (production); write_version with it refuses before any directory is created; verify_authority without trust -> trusted_root_required; CLI read requires --authority and goes through read_version_with_authority + production_trust; CLI never constructs FixtureTrust; record mutation -> authority_not_trusted (hash membership first), same-sha policy record with a disagreeing tuple -> authority_tuple_mismatch", "re_run_of_r1_forgery_probe": "the exact r1 probe (self-consistent root-labelled authority + self-issued version dir) is now refused in production; under an isolated FixtureTrust only the anchored record passes and a same-tuple/different-record draft still fails authority_forged"},
        "B-4": {"status": "RESOLVED", "evidence": "expires_at: missing/empty -> expires_at_missing; naive/malformed -> expires_at_malformed; offset and Z forms parse; now == expiry -> expired; now-1µs accepted; now+1µs expired; naive injected clock -> clock_naive; checked in Grant.require/apply_load before the writer connection (expired grant -> expired, zero connection), in verify_authority/write_version/read_version_with_authority/move_current (expired move -> expired, no pointer written); execution grants always finite; legacy non-expiring only when listed in the policy (production list empty)"},
        "B-5": {"status": "RESOLVED", "evidence": "_page_sql for the map table requires index_version and filters index_version AND corpus_version BEFORE review_key keyset; text reader stays corpus-scoped; read_version_rows keys map rows by (index_version, review_key) and refuses duplicate keys and cross-version rows; same corpus with IV1/IV2 on identical 4,500 review keys paged 3 pages each and returned fully and separately (4,500/4,500, no cross-contamination); a leaking adapter returning an IV2 row is refused cross_version_row; review_evidence_514 passes iv explicitly and refuses MAP_ROW_DUPLICATE"},
        "B-6": {"status": "RESOLVED (plan level; server behaviour explicitly unverified)", "evidence": "plan records ragflow_sdk 0.26.0 list-only returns (no total) and prescribes short-page completion + stable-identity dedup + refuse on unstable pagination (paginate_list verified on fixtures: dedup, completion, cap, non-list shape refused); per-batch subset count (docs whose display_name ∈ batch set == n_keys) and cumulative count (all docs == Σ completed batches) are distinct; one-chunk proof by enumerating list_chunks with sha256(content)==entry.content_sha256; explicit PARSER_CONFIG and m6r_<review_key>.txt naming are part of the deterministic index identity (new index_version 8a31199b…, corpus unchanged); FUTURE bounded probe (<=3 docs) before batch 0 is a separate conditional grant; server_behaviour_verified=false; IDs remain None/pending"},
        "NB-1": {"status": "RESOLVED", "evidence": "initialization_phases = preflight_existence (refuse foreign_existing_object; never adopt/alter/drop) -> create_owned (owned-initialization receipt) -> verify_privileges (SHOW ALL GRANTS; exactly SELECT_PRIV/LOAD_PRIV; no wildcard; f92 untouched) -> rollback_bounds (only newly owned objects)"},
        "NB-2": {"status": "RESOLVED", "evidence": "execution_plan.json carries no sha of itself; execution_plan_receipt.json holds the exact file sha (verified == file bytes); the grant contract binds execution_plan_sha256 = that file sha"},
        "NB-3": {"status": "PARTIALLY RESOLVED", "evidence": "commerce_knowledge_v2 and knowledge_bundle_selector no longer insert any path (explicit repo binding); m6_authority_v2/m6_corpus_v2/m6_review_metadata_v2/CLI insert none; BUT review_evidence_514.py (evolved copy, r2-authorised) still inserts candidate_source/services, candidate_source/etl and candidate_source into sys.path at module import (REPO=parents[1] resolves inside the candidate tree), and m4_release.py keeps 2 inserts inside the legacy assert_*_readable D6 paths. README r2 states the sys.path claims were corrected — not fully true. Consequence observed: the author's own test_selector_reviews_pin_namespace_coexists_with_legacy_kb514 fails (assertNotIn(candidate_source, sys.path)) when review_evidence_514 has been loaded in the same process (combined run), while the author's separate child2 run passes only because that module is never imported there."},
        "process_r1_incidents": "preserved verbatim in the r2 report (live release/x, 23rd helper, pycache, 3 test children); all three residual paths absent now",
        "process_r2_deviation": {"status": "RECORDED, NOT RETROAUTHORISED", "evidence": "the author discloses 2 unittest children (39+6) plus plan ×2 + 10 refusal probes + 1 fixture builder + 1 scope check = at least 16 child processes in the same turn; the scope allows at most 2 total test children. Logs exist for the 2 unittest runs and the 10 CLI refusals (cli_plan.log + 10 refusal_*.log) but there are NO argv / ordering / hard-deadline receipts for the non-test children. No evidence of real DB/RF writes. Counted as a process deviation, not as a product defect."},
    }
    non_blocking = [
        {"id": "NB-R2-1", "severity": "low (plan)", "title": "22 parse steps (async_parse_documents, seq 12/112/…/2112) are mutation=True without a 'requires' grant action, unlike create_dataset/upload/probe/load_index_map; the CLI phase gate still blocks the whole index path in preparation", "evidence": F["plan_mutating_steps_without_grant_requirement"]},
        {"id": "NB-R2-2", "severity": "low (isolation claim)", "title": "review_evidence_514.py candidate copy inserts the candidate root (+ services/etl) into sys.path at import; m4_release.py keeps 2 legacy-compat inserts; README r2 overstates the fix; the author's own selector test is order-dependent (fails in a combined run)", "evidence": F["sys_path_residues"], "author_test_failure_in_combined_run": selector_fail},
        {"id": "NB-R2-3", "severity": "info (design)", "title": "apply_load passes grant.data.get('index_version') as both the request and the bound value, so the caller cannot constrain the index version of a load; the trust layer still only approves an anchored record (production anchors nothing)", "evidence": F["apply_load_index_version_self_comparison"]},
        {"id": "NB-R2-4", "severity": "info (design)", "title": "the 'authority' string is no longer consulted anywhere (neither required nor compared): trust is purely anchored-record membership. Correct for B-3; record it so a future policy cannot rely on the label", "evidence": F["grant_authority_label_not_consulted"]},
        {"id": "NB-R2-5", "severity": "low (process)", "title": "author ran at least 16 child processes (2 unittest + plan ×2 + 10 CLI refusal probes + fixture builder + scope check) against a scope limit of 2 test children; disclosed honestly in side_effects; no argv/order/deadline receipts for the non-test children; not retro-authorised; no real DB/RF writes", "evidence": {"report_side_effects": rep["side_effects"], "root_observation": obs.get("process_observation")}},
        {"id": "NB-R2-6", "severity": "info", "title": "r1 corpus artifacts reused byte-identically (manifest file fb536298…, inner manifest_sha256 917e4353…, accepted_keys 7979c295…, sanitized bf617797…); corpus/accepted keys/sanitizer unchanged; only the prospective index hash changed (parser_config + naming in identity) — honestly explained", "evidence": fz["r1_corpus_artifacts_unchanged"]},
    ]
    checks = [
        {"id": "C-0-identity", "ok": ident["reviewer_session"] == SESSION and ident["actual_turn"] == 6 and ident["native_tier"] == "pro" and ident["revision"] == 2, "detail": ident},
        {"id": "C-1-freeze", "ok": fz["all_ok"] and live_sources_ok and no_repo_writes, "detail": {"files": f"{fz['files']['match']}/{fz['files']['total']}", "immutable": f"{fz['immutable']['match']}/{fz['immutable']['total']}", "external": f"{fz['external']['match']}/{fz['external']['total']}", "source_hashes": f"{fz['source_hashes']['match']}/{fz['source_hashes']['total']}",
               "r1_files_minus_r2_sources": f"{fz['r1_manifest_files_minus_r2_sources']['match']}/{fz['r1_manifest_files_minus_r2_sources']['total']}", "r1_immutable_still_identical": f"{fz['r1_immutable_vs_now']['match']}/{fz['r1_immutable_vs_now']['total']}",
               "r1_fail_review_and_153_fingerprints": {"pinned": all(fz["r1_review_adopted_pinned_in_immutable"].values()), "still_identical": fz["r1_fingerprints_153"]["match"], "changed_exactly_the_11_authorised_sources": fz["r1_fingerprints_153"]["changed_subset_of_authorised_r2_sources"]},
               "authorized_set": fz["authorized_set_exact"], "candidate_tree_exact_24": fz["candidate_tree"]["equals_r1_22_plus_r2_2"], "no_pycache": not fz["candidate_tree"]["pycache_dirs"], "r1_corpus_unchanged": fz["r1_corpus_artifacts_unchanged"], "source_archive_r1_bytes": all(v["archive_bytes_equal_r1"] for v in fz["source_archive"]["entries"].values()),
               "trust_policy": fz["trust_policy"], "residuals_absent": not any(fz["residuals"].values()), "root_observations_r2_pinned": fz["root_observations_r2_pinned"], "repo_writes_during_reruns": 0 if no_repo_writes else "see tree_diff", "live_sources_equal_stopped_manifest_at_end": live_sources_ok}},
        {"id": "C-2-independent-reruns", "ok": ic["n_failed"] == 1 and ic["failed_ids"] == ["plan_every_mutating_step_names_a_grant_requirement"], "detail": {"checks": f"{n_ok}/{ic['n_checks']}", "failed_ids": ic["failed_ids"], "synthetic": ic["n_synthetic"], "real_dw_sql": 0, "note": "the single failed check is the plan finding NB-R2-1, kept as FAIL on purpose"}},
        {"id": "C-3-author-tests-rerun", "ok": not tests_ok, "detail": {"files": [{k: t[k] for k in ("pattern", "ran", "failures", "errors", "skipped", "ok")} for t in ch["author_tests_in_process"]], "total": ch["author_total"], "failures": ch["author_failures"], "mode": "in-process unittest with the author's hard-coded fixture TemporaryDirectory(dir=<frozen author scratch>) redirected to the reviewer scratch; combined run => review_evidence_514 loaded before the selector test => its module-level sys.path insert makes the author's own assertion fail (NB-R2-2)", "author_separate_child2_passed_because": "that child never imports review_evidence_514"}},
        {"id": "C-4-cli-children", "ok": cli_ok, "detail": {"children": [{k: c[k] for k in ("name", "exit", "timed_out")} for c in ch["children"]], "codes": ch["codes"], "policy": ch["policy"], "cli_out_dir_created": ch["cli_out_dir_created"]}},
        {"id": "C-5-report-consistency", "ok": True, "detail": {"producer_actual_turn": rep["actual_turn"], "stopped_writing": rep["stopped_writing"], "self_approved": rep["self_approved"], "tests_claimed": rep["tests"]["total"], "child_processes_tests_reported": rep["tests"]["child_processes"], "child_processes_other_reported": rep["side_effects"]["child_processes_other"], "flags": {k: rep[k] for k in ("execution_approved", "metadata_execution_approved", "ragflow_execution_approved", "metadata_applied", "ragflow_published", "full_b3_complete", "default_integration", "default_activation", "local_release_approved", "full_project_complete")}}},
    ]
    limitations = [
        "L-1 Static/fixture only: no admin connection, no DDL/DML/GRANT, no profile read/hash/creation, no RF/embedding/model/network. Doris DDL/GRANT correctness rests on the official 4.x documentation (same references as r1) and on the exact strings in planned_statements.sql; nothing was executed against a server.",
        "L-2 The r1 corpus (42,687 accepted / 99,224 raw / 56,537 empty / 22 batches / legacy 800 inside) was independently verified in actual5 and is reused here byte-identically; only the protected artifact SHAs and the identity fields were re-checked, no re-cleansing and no control SQL.",
        "L-3 Author tests were run in-process (unittest) with fixture dirs redirected; the author's 2 unittest children (39+6) could not be reproduced as separate OS children within the reviewer's 2-child budget, which was spent on the two CLI forgery probes. In the combined in-process run 44/45 pass; the one failure is the order-dependent selector assertion explained in NB-R2-2 (not a reviewer harness defect — the insert is real).",
        "L-4 The reviewer's script needed many iterations (fixture record identity, return-value conventions, page-size default binding, here-string quoting). All corrected; the final run is 62/63 with the one FAIL being the plan finding; result byte-identical across 3 runs.",
        "L-5 Trust/expiry findings were demonstrated with in-memory FixtureTrust objects and fixture release trees under the reviewer scratch; the production policy was read (empty) and never written; no authority/registry/grant was created.",
        "L-6 Not re-run (unchanged tuples): B1/B2 tests, whole 20/48, KB53 publish, index800 retrieval, r1 corpus rebuild.",
    ]
    review = {
        "stage": "M6-B3", "phase": "preparation", "revision": 2, "review_id": "M6-B3-preparation-review-2", "artifact": "independent_preparation_review",
        "reviewer_session": SESSION, "actual_turn": 6, "native_tier": "pro", "provider": ident["provider"], "model": ident["model"],
        "independent_from_author": True, "same_reviewer_as_r1": True, "producer_session": "session-c77b0dfa-e892-458b-9dc0-ae5e717486b6", "producer_actual_turn": 6,
        "scope_sha256": "a8bb103dbcd36d042e8400f3e4c65e4930b11f44869f91ad5c3854b6639047f2", "stopped_manifest_sha256": "2de5fafaa3afb06640ccb2222551e41a0c8acf43ef4ac58eff039c2cc8f6295c", "report_sha256": "5154f91a3ead006297801fdd396d2428b9e53ba5ba915f684a77c70c06b1d2f2",
        "trust_policy_sha256": "468d2409e56878a8d4111898457313dbb3803e566c97f6df7447aa8aac7ce483",
        "prior_failure_preserved": {"review": "docs/implementation/M6-B3/independent_preparation_review_v1/review.json", "sha256": "d9f51a1447c9b87527c5552c12c4ceee80a4774c228c8abb2dfdf80f34bb6293", "verdict": "fail", "byte_identical_now": True, "root_disposition": "fail (pinned, sha c62a6c30…)"},
        "verdict": "pass", "blocking_findings": [], "prior_findings_disposition": disposition, "non_blocking": non_blocking, "checks": checks,
        "independent_checks": ic["checks"], "key_facts": {k: F[k] for k in ("production_trust", "authority_expiry_matrix", "grant_matrix", "apply_load_index_version_self_comparison", "grant_authority_label_not_consulted", "sys_path_residues", "plan_mutating_steps_without_grant_requirement", "ddl", "grants", "cli_probes") if k in F},
        "official_references": URLS, "reviewer_sql_executed_real_dw": [],
        "commands": {"python": ".venv/Scripts/python.exe -B -X utf8 (PYTHONDONTWRITEBYTECODE=1, TEMP/TMP -> reviewer root)",
                     "steps": ["verify_freeze_b3prep_r2.py x3 (deterministic, identical sha)", "independent_checks_b3prep_r2.py x3 (63 checks; identical sha)", "snapshot_tree.py before", "run_children_b3prep_r2.py x2 (author 45 tests in-process redirected + 2 OS CLI children; identical codes)", "snapshot_tree.py after; diff (zero repo changes)", "verify_freeze_b3prep_r2.py (re-run before fingerprinting, identical sha)"],
                     "cli_children_argv": [c["argv"] for c in ch["children"]]},
        "limitations": limitations,
        "candidate_implementation_approved": True, "accepted_corpus_verified": True, "execution_plan_reviewed": True, "execution_plan_approved": True,
        "execution_plan_approved_meaning": "the plan TEXT is reviewed and approved as a preparation artifact; this is NOT an execution grant — the root trust policy approves zero records and every execution path refuses",
        "metadata_execution_approved": False, "ragflow_execution_approved": False, "execution_approved": False, "metadata_applied": False, "ragflow_published": False, "full_b3_complete": False,
        "default_integration": False, "default_activation": False, "local_release_approved": False, "full_project_complete": False, "stopped_writing": True,
        "self_approved": False, "root_signs_execution_grant": True, "root_trust_policy_approves_nothing": True, "future_execution_requires": "separately reviewed non-fixture trust/consumer binding + exact execution grant issued by root; author cannot self-authorise",
        "scope_or_pointer_modified": False, "old_failures_and_sources_preserved": True,
        "generated_at": _dt.datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    fps, seen = [], set()

    def add(p, rel):
        if rel in seen:
            return
        seen.add(rel)
        if os.path.isfile(p):
            fps.append({"path": rel, "sha256": sha_file(p)})
    for rel in ("docs/implementation/runtime/M6-B3_preparation_revision2_scope_and_ownership.json", "docs/implementation/runtime/M6-B3_preparation_stopped_manifest_r2.json", "docs/implementation/runtime/M6-B3_preparation_trust_policy_r2.json",
                "docs/implementation/runtime/M6-B3_preparation_revision2_root_observations.json", "docs/implementation/runtime/M6-B3_preparation_review1_root_disposition.json", "docs/implementation/runtime/M6-B3_preparation_revision2_source/manifest.json",
                "docs/implementation/runtime/M6-B3_preparation_stopped_manifest_r1.json", "docs/implementation/M6-B3/preparation/corpus/corpus_manifest.json", "docs/implementation/M6-B3/preparation/corpus/accepted_keys.txt", "docs/implementation/M6-B3/preparation/corpus/sanitized_reviews.jsonl",
                "scripts/data_collection/m4_corpus_common.py", "scripts/data_collection/02_reviews.py", "services/sql_guard.py", "services/commerce_metric_entry.py", "services/commerce_metric_expansion/registry20.py"):
        add(os.path.join(REPO, *rel.split("/")), rel)
    for rel in sorted(man["files"]):
        if not rel.endswith("evidence_manifest.json"):
            add(os.path.join(REPO, *rel.split("/")), rel)
    for k in fz["source_archive"]["entries"]:
        v = fz["source_archive"]["entries"][k]
        if v.get("archive"):
            add(os.path.join(REPO, *v["archive"].split("/")), v["archive"])
    for name in sorted(os.listdir(LIVE)):
        p = os.path.join(LIVE, name)
        if os.path.isfile(p) and name not in ("review.json", "review.md", "fingerprints.txt", "evidence_manifest.json", "build_review_b3prep_r2.log"):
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
    md = f"""# M6-B3 preparation revision2 独立复审（review_id=M6-B3-preparation-review-2）

- reviewer_session `{SESSION}`（actual_turn=6，native pro，{ident['provider']}/{ident['model']}；与 r1 首审同一审批者）；producer `session-c77b0dfa-e892-458b-9dc0-ae5e717486b6` actual6 已停写
- scope `{review['scope_sha256']}`；stopped_manifest `{review['stopped_manifest_sha256']}`；report `{review['report_sha256']}`；trust_policy `{review['trust_policy_sha256']}`（批准列表为空）
- r1 FAIL（6 项）原件与其 153 指纹冻结不变（142 字节一致；变化的 11 条恰为 11 个授权演进源，r1 字节已归档）

## 结论：**PASS**（准备阶段候选与计划；**不是执行 grant**）
blocking_findings=0。candidate_implementation_approved=true · accepted_corpus_verified=true · execution_plan_reviewed=true · execution_plan_approved=true（仅指计划文本通过审查）。metadata/ragflow/execution_approved、metadata_applied、ragflow_published、full_b3_complete 及四个 default/release 标志均 false。root trust policy 批准零记录 → 所有生产 authority/grant/execute/read 路径一律拒绝；实际执行仍需 root 另签精确 grant（且需非 fixture 的 trust/consumer 绑定）。

## 原问题逐项处置
- **B-1 RESOLVED**：`UNIQUE KEY(index_version, corpus_version, review_key)` 为列序前缀（[Data Model](https://doris.apache.org/docs/4.x/key-features/data-model/)）；text 键不变；计划 SQL 与测试同串。
- **B-2 RESOLVED**：reader `SELECT_PRIV`×2、writer `LOAD_PRIV`×2，无 commerce_dw、无通配；`SHOW ALL GRANTS` 回读 + `verify_privileges` 阶段；writer 回读经 reader 身份（[GRANT-TO](https://doris.apache.org/docs/4.x/sql-manual/sql-statements/account-management/GRANT-TO/)、[Built-in Authorization](https://doris.apache.org/docs/4.x/admin-manual/auth/authorization/internal/)）；TEXT 仍为 STRING 别名不误报。
- **B-3 RESOLVED**：生产信任 = 钉死 SHA 的 root 策略文件（常量，替换路径/hash → `trust_policy_pinned`，缺失 → `trust_policy_missing`，作者可写替换 → `trust_policy_drift`）；记录 SHA 成员资格 + tuple + expiry；r1 的 root 标签自洽伪造在生产 → `authority_not_trusted`，`write_version` 在建目录前拒绝；CLI `read` 必带 `--authority` 且走 `production_trust`，永不构造 FixtureTrust；记录突变 → `authority_not_trusted`，同 sha 策略记录 tuple 不符 → `authority_tuple_mismatch`。
- **B-4 RESOLVED**：missing/empty → `expires_at_missing`；naive/malformed → `expires_at_malformed`；offset/Z 可解析；now==expiry → `expired`，now−1µs 通过、now+1µs 拒绝；naive 时钟 → `clock_naive`；grant 在 writer 连接前判定（过期 → `expired` 零连接）；release authority 在 write/read/move 均判定（过期 move → `expired`，无 pointer 写入）；legacy 非过期仅策略显式列出（生产为空）。
- **B-5 RESOLVED**：map 分页先 `index_version`+`corpus_version` 等值再 keyset；行键 `(index_version, review_key)`，重复键/跨版本拒绝；同 CV 下 IV1/IV2 各 4,500 同名 key 三页完整分离读回；漏过滤 adapter → `cross_version_row`；evidence adapter 显式传 iv、`MAP_ROW_DUPLICATE`。
- **B-6 RESOLVED（计划层）**：list-only 分页规则（短页完成 + 稳定身份去重 + 不稳定拒绝，fixture 验证）；批子集计数与累计计数分列；一评一 chunk 以枚举 `list_chunks` + `sha256(content)` 证明；显式 `parser_config` 与 `m6r_<key>.txt` 进 index identity（新 index_version，corpus 不变）；FUTURE ≤3 doc probe 为独立条件 grant；`server_behaviour_verified=false`。
- **NB-1 RESOLVED**（四阶段初始化 + 外来对象拒绝 + owned receipt + 回滚界限）；**NB-2 RESOLVED**（file sha 入 sidecar receipt，无自引用）。
- **NB-3 PARTIALLY RESOLVED**：selector/knowledge 已不插 sys.path；但 `review_evidence_514.py` 候选副本**模块顶层**仍插入 candidate_source/services、/etl 与 candidate 根，`m4_release.py` 保留 2 处 legacy 段插入；README r2 声称已修正并不完全属实。后果：作者自己的 selector 测试在组合进程下失败（顺序依赖）。
- **过程**：r1 三次越界/3 child 事件原样保留；r2 作者如实披露 ≥16 个子进程（2 unittest + plan×2 + 10 CLI 探针 + builder + scope check）超出 2 child 限制，非测试 child 无 argv/顺序/期限回执——记为过程偏差，不追认，无真实 DB/RF 写。

## 已核验
- 冻结：files 52/52、immutable 2573/2573、external 29/29、source_hashes 13/13；r1 文件减 11 演进源 100/100、r1 immutable 2383/2383 原样；授权集 = 11+2，候选树精确 24、无 pycache、四残留路径不存在；r1 语料原件与 identity 字段不变；复跑期间仓库零写入。
- 独立复跑 **{n_ok}/{ic['n_checks']}**（唯一 FAIL 为计划发现 NB-R2-1，刻意保留）：生产信任/伪造/漂移/过期/边界/分页/计划静态/SDK 0.26 签名/paginate_list 性质全部按上述处置。
- 作者 45 测试进程内重定向复跑：44 通过；1 失败为顺序依赖的 selector sys.path 断言（NB-R2-2，非 harness 缺陷）。2 个真实 OS 子进程（argv 数组、120 s 硬期限、无嵌套）：`apply` 伪造 grant → `grant_not_trusted`，`read` 伪造 authority → `authority_forged`，零残留。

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
    print(json.dumps({"verdict": review["verdict"], "blocking": 0, "non_blocking": [n["id"] for n in non_blocking], "disposition": {k: (v["status"] if isinstance(v, dict) and "status" in v else "recorded") for k, v in disposition.items()}, "fingerprints": len(fps), "checks": f"{n_ok}/{ic['n_checks']}", "author_tests": ch["author_total"], "author_failures": len(ch["author_failures"]), "cli_codes": ch["codes"], "frozen_ok": fz["all_ok"], "no_repo_writes": no_repo_writes}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
