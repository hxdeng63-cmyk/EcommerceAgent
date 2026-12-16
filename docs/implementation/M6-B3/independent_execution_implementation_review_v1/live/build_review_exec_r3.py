# -*- coding: utf-8 -*-
"""Assemble the M6-B3 execution_implementation review-1 deliverables (recovery, actual8). Reuses ONLY the independent evidence produced in the
interrupted actual7 turn (independent_checks_exec_r3.json 71 checks, freeze_verify_exec_r3.json, scripts/logs — all byte-identical to the
root-preserved partial archive) plus the in-process recovery verification (recovery_verify_exec_r3.json). No test, probe, CLI or OS child is run
here. Writes ONLY into the reviewer live root and the reviewer visualization dir. Fingerprints: unique path -> 64hex, no self-reference,
no private profile / .env."""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import sys

REPO = r"E:\python\code\MultiAgent"
LIVE = os.path.join(REPO, "Temp", "mc_root", "M6_B3_execution_implementation_review1_live")
VIS = r"C:\Users\Administrator\.codex\visualizations\2026\12\15\01a27aa1-eccb-7823-97fb-a7a50fb89def\m6_b3_execution_implementation_pro_review_v1"
SESSION = "session-cc8eb927-dd3c-4f36-b519-df74dcfee266"
REL = "Temp/mc_root/M6_B3_execution_implementation_review1_live/"
PARTIAL = "docs/implementation/M6-B3/independent_execution_review_partial_before_recovery/"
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
    ic = jload(os.path.join(LIVE, "independent_checks_exec_r3.json"))
    fz = jload(os.path.join(LIVE, "freeze_verify_exec_r3.json"))
    rv = jload(os.path.join(LIVE, "recovery_verify_exec_r3.json"))
    man = jload(os.path.join(REPO, "docs", "implementation", "runtime", "M6-B3_execution_implementation_stopped_manifest_r3.json"))
    rep = jload(os.path.join(REPO, "docs", "implementation", "M6-B3", "execution_implementation", "execution_report.json"))
    obs = jload(os.path.join(REPO, "docs", "implementation", "runtime", "M6-B3_execution_implementation_root_observations.json"))
    F = rv["facts"]; K = rv["key_checks"]; P = F["cli_probes"]
    n_ok = ic["n_checks"] - ic["n_failed"]
    freezenow = rv["freeze_now"]; auth = rv["authority_sha_now"]
    frozen_ok = fz["all_ok"] and all(v["match"] == v["total"] and v["missing"] == 0 and v["mismatch"] == 0 for v in freezenow.values())
    scope_ok = auth["scope"] == "52c7810619f10f9fc93ed5954bfc45e3b7ee52192729883eb0e79f9b29cb000f" and auth["manifest"] == "aae1640741f920b954713d4c5f070f3e040b19f3c0a5452f0649a1afac039824" and auth["report"] == "cf624d2b67a72e5f70c72e2acfd1ba4ba1fe1a24258ef09701c1459d5bc8a59d"

    blocking = [
        {"id": "B-1", "severity": "high", "domain": "delivered operator (IC1/IC3/IC4)", "title": "No executable operator chain is wired: m6_execute_cli.main refuses unconditionally with actual_execution_not_authorized even after an anchored grant approves and the plan validates; no writer/reader/RF client is constructed and no driver is called",
         "source": "root observation 1 (replayed and confirmed independently)",
         "evidence": {"static": K["cli_main_never_reaches_a_driver_after_grant_and_plan_validation"], "emulated_non_null_registry": F["cli_with_non_null_registry_emulated"], "author_disclosure": rep["not_done_or_not_claimed"][0]},
         "impact": "the phase's acceptance condition (a complete controlled initialize/load/index/map/publish operator that CAN run under a valid future permit, proven on an isolated positive adapter) is not met: a future root permit could not use the delivered CLI without further code. Zero real IO is correct for this phase, but an unconditional phase refusal cannot stand in for the missing operator.",
         "required_repair": "wire main(): build writer/reader/RF clients from the new profiles under the anchored permit, call the executor (apply_load / index orchestration / map load / publish) and keep the registry/expiry gates BEFORE each mutation; keep the zero-IO refusal only for the absent-permit case"},
        {"id": "B-2", "severity": "high", "domain": "RF index orchestration (IC4)", "title": "No RF batch orchestrator exists: upload -> async_parse -> poll -> per-doc chunk proof -> index-map INSERT -> receipt is not implemented anywhere in the executor services or CLI; the executor never calls the RF SDK, and the only RF-calling code is the retained legacy m4_build_index._build_chunks copy without MutationGate, plan binding or pagination rules",
         "source": "root observation 2 (replayed and confirmed independently)",
         "evidence": {"rf_sdk_calls_in_executor_services_and_cli": F["rf_sdk_calls_in_executor_services_and_cli"], "orchestrator_candidates": F["orchestrator_candidates_in_executor"], "legacy_copy_calls": F["rf_sdk_calls_in_legacy_build_index_copy_summary"], "run_fixture_calls": F["run_fixture_calls"], "author_tests": K["author_execution_tests_have_no_rf_store_and_no_end_to_end_index_test"]},
         "impact": "IC4 (list-only pagination with unique actual IDs, batch subset vs cumulative, one-chunk proof, MutationGate before every RPC incl. async_parse) is implemented only as passive helpers tested with synthetic lambdas; no code path performs the 22-batch indexing, the <=3 probe, or the map/receipt writes. run_fixture's docstring claims the RF and release chain; its body stops after apply_load.",
         "required_repair": "implement a batch orchestrator that, per batch, passes MutationGate('upload'/'parse'/'load_index_map'), uploads with the planned doc names, parses, polls with expiry-aware read-only after expiry, enumerates chunks via paginate_unique/prove_one_chunk, writes the version-keyed map rows through the writer adapter, verifies through the reader, and persists receipts; test it on a fake RF store end to end"},
        {"id": "B-3", "severity": "high", "domain": "provisioning (IC8)", "title": "The only profile writer and the only profile reader in the candidate disagree: run_provisioning writes target={db,tables} while load_m6_profile requires target.parent_db/parent_data_version/parent_manifest_sha256, so a provisioned reader/writer profile is rejected (TARGET_INVALID) by the metadata factory",
         "source": "root observation 3 (profile/target compatibility) — confirmed independently",
         "evidence": K["profile_written_by_provisioning_is_rejected_by_the_metadata_reader_factory"],
         "impact": "even if B-1/B-2 were fixed, the provisioned identities could never connect; the writer/reader chain is not adaptable to the real factory as delivered.",
         "required_repair": "make provisioning write the full target block (db, tables, parent_db, parent_data_version, parent_manifest_sha256 from the approved plan's dw_parent) and the plan sha the factory expects; add a positive fixture that feeds a provisioned profile into make_reader_factory/make_writer_factory with an injected connector"},
        {"id": "B-4", "severity": "medium", "domain": "provisioning SQL (IC8)", "title": "CREATE USER ... IDENTIFIED BY '%s' wraps the mysql.connector placeholder in single quotes; the connector already quotes a bound str, so the statement sends ''<pwd>'' (two literals) — CREATE USER fails or sets an unintended credential; GRANT/SHOW text and parsing are otherwise canonical",
         "source": "root observation 3 (quoting) — confirmed independently by static reading; NOT executed against a connector/server",
         "evidence": K["create_user_uses_quoted_percent_s_placeholder_inside_single_quotes"],
         "required_repair": "use IDENTIFIED BY %s (unquoted placeholder); verify with a fake cursor that the bound parameter arrives once, unquoted by the caller"},
        {"id": "B-5", "severity": "medium", "domain": "apply_load robustness (IC3)", "title": "Refusals raised at the second batch_guard(cur) of a batch (m6_review_execution_v2.py:181-182, outside the try) and raw writer exceptions escape apply_load; the caller gets an exception instead of a state with the receipts of already-loaded batches",
         "source": "reviewer finding (interrupted turn)",
         "evidence": {"second_guard_expiry": K["expired_on_guard2_of_a_batch_escapes_as_a_raw_refusal_without_receipt_finding"], "writer_exception": K["writer_exception_escapes_apply_load_as_a_raw_exception_no_controlled_receipt"], "controlled_case_for_contrast": K["expired_on_guard1_of_batch1_stops_controlled_with_batch0_retained_unpublished"]},
         "impact": "IC3 requires 'failed readback/batch stops unpublished, receipts retain true attempt states'; an expiry or adapter failure at the second guard or inside the writer loses the receipt trail (3 rows were already inserted and unpublished in the reviewer's probe).",
         "required_repair": "move the second guard inside the try and wrap writer_exec/reader_exec calls so every failure yields a controlled state with receipts; add tests for expiry at the second guard and for writer exceptions in a later batch"},
    ]
    non_blocking = [
        {"id": "NB-1", "severity": "low", "title": "IC8 sys.path: FIXED — no candidate module (incl. review_evidence_514, m4_release) inserts any path at import in mixed order; the author's r2 order-dependent selector assertion can no longer fail for that reason", "evidence": F["sys_path_insertions_on_import"]},
        {"id": "NB-2", "severity": "low (process)", "title": "Author's 2 failed child launches + final in-process 52 pass are preserved honestly; the fixture-profile ACL path launches a nested icacls OS subprocess per profile (2 per provisioning run, also from tests) — any real run counts them toward the child budget", "evidence": {"author_report": rep["tests"]["child_launches"]["used"], "icacls": K["profile_acl_restriction_launches_a_nested_os_subprocess_on_windows"]}},
        {"id": "NB-3", "severity": "info", "title": "Plan binding, load planning, readback, resume, pagination helpers, one-chunk proof, MutationGate, release payload binding, trust anchor and publish_version_dir behave correctly on reviewer fixtures (see dispositions); these are primitives, not an operator", "evidence": {k: v["ok"] for k, v in K.items()}},
        {"id": "NB-4", "severity": "info", "title": "CLI `plan` without --plan reports plan_required (not plan_missing); cosmetic", "evidence": P["plan_missing"]},
    ]
    disposition = {
        "IC0 (operator/provisioning code, zero IO)": {"status": "NOT MET (B-1, B-2, B-3)", "detail": "zero real IO held (all 11 CLI probes refused, zero connection); but the delivered operator cannot execute under a valid permit and the RF chain is absent"},
        "IC1 (real plan hashes, expected CV/IV from plan)": {"status": "MET (primitives)", "detail": "top file sha bound by grant; subplan digests recomputed; mutated subplan / removed key / SQL template drift / action drift refused; self-consistent mutated plan refused by grant-bound top sha; expected IV from plan, not grant self-value"},
        "IC2 (complete load planning + apply + readback + resume)": {"status": "PARTIAL (B-5)", "detail": "exact keys carried; %s only; missing/extra/unsorted keys refused; reader readback per batch (keys/count/version/textSHA/source/parent/batch); failed readback stops unpublished; resume verifies existing rows; BUT second-guard and writer exceptions escape without receipts"},
        "IC3 (RF list pagination, subset vs cumulative, one chunk, MutationGate incl. parse)": {"status": "PARTIAL (B-2)", "detail": "helpers correct on fixtures: unique IDs, same-name/different-ID collision refused, stalled/cap refused, overlapping pages idempotent, batch subset exact, one chunk + content sha proven, MutationGate allows exactly granted actions and refuses expired parse; but no orchestrator applies them to a real batch sequence"},
        "IC4 (root trust anchor, repo derivation, registries null)": {"status": "MET", "detail": "anchor sha pinned; repo derived from module location; --repo redirection refused; registries null -> registry_not_anchored for every mutating command; fixture trust disallowed in production; CLI exposes no fixture/clock/trust flags"},
        "IC5 (pre-index permit vs post-GET release authority; payload/binding/dataset substitution)": {"status": "MET (primitives)", "detail": "release payload excludes auth envelope; dataset substitution, swapped binding docs (with recomputed hash), unanchored root-labelled authority, missing binding, pointer drift and expired authority all refused; positive anchored payload verified"},
        "IC6 (immutable atomic version dirs)": {"status": "MET (primitives)", "detail": "full64 identity; prefix collision refused; same bytes idempotent; different bytes refused; short version refused; no staging residue"},
        "IC7 (sys.path / mixed import order)": {"status": "MET", "detail": "zero insertions across all candidate modules in mixed order"},
        "IC8 (provisioning driver under future permit)": {"status": "NOT MET (B-3, B-4)", "detail": "canonical SELECT_PRIV/LOAD_PRIV grants, no IF NOT EXISTS, SHOW ALL GRANTS parsed exactly incl. backticked/catalog-prefixed shapes, wildcard/role/extra priv refused, permit required, exclusive profile creation; BUT profile/factory mismatch and CREATE USER quoting defect; driver never invoked by CLI (correct for phase)"},
        "IC9 (staged plans: init + <=3 probe + full + post-GET + publish)": {"status": "NOT VERIFIABLE", "detail": "plan stages and probe keys are documented (3 keys from batch 0); the executor that would run them is not wired; server one-chunk behaviour remains unverified (correctly stated by the author)"},
        "IC10 (readers IV/CV keyset; old800/KB53/pins untouched)": {"status": "MET (reuse)", "detail": "r2 readers unchanged in substance; r1/r2 corpus artifacts and all live originals byte-identical (freeze re-verified)"},
        "IC11 (process: <=2 total child launches, argv/deadline receipts)": {"status": "DEVIATION RECORDED", "detail": "author reports 2 launches (budget respected) but the first failed and several in-process fixes followed; icacls nested launches are not counted by the author; not retro-authorised; no real DB/RF writes"},
        "IC12 (no real IO; production refuses absent activation; fixtures prove positives)": {"status": "PARTIAL", "detail": "no real IO confirmed; production refusal confirmed; positive fixtures prove load primitives and helpers only — not the full chain the condition asks for"},
        "root_observation_1 (unconditional refusal / operator wiring)": "CONFIRMED (B-1)",
        "root_observation_2 (run_fixture load-only; no RF orchestration)": "CONFIRMED (B-2)",
        "root_observation_3 (IDENTIFIED BY quoting; profile/target compatibility)": "CONFIRMED (B-3, B-4)",
        "root_observation_4 (expiry rechecks before every mutation)": "PARTIAL: MutationGate rechecks per call; load guard#1 controlled, guard#2 escapes (B-5); provision statements carry a single permit check up front and no per-statement expiry recheck (not exercised)",
        "root_observation_5 (child launches / icacls)": "RECORDED (NB-2)",
        "root_observation_6 (execution + artifact-binding probes)": "binding probes PASS on primitives (IC5); execution probes cannot be replayed end to end because no executor path exists (B-1/B-2)",
    }
    not_tested = [
        "NOT_TESTED: end-to-end execution of any command under a non-null registry (no operator path exists; only the refusal was exercised with an emulated non-null anchor view)",
        "NOT_TESTED: real mysql.connector parameter binding / Doris DDL/GRANT/SHOW GRANTS behaviour (static reading only; no connector or server was contacted)",
        "NOT_TESTED: real ragflow_sdk upload/parse/list behaviour; one-chunk-per-document server behaviour (author also marks it unverified)",
        "NOT_TESTED: real provisioning (permit, admin_exec, profiles, icacls) — only fake admin stores and reviewer fixtures; no profile or .env was read, hashed or created",
        "NOT_TESTED: the author's 52-test suite was not re-run by the reviewer in the interrupted turn (the reviewer's own 71 checks were run instead); the author's child-launch receipts were not re-derived",
        "UNKNOWN: tool calls whose results were lost when the actual7 process exited early — the partial archive and the live root agree byte-for-byte on the 8 preserved files, but any unpublished intermediate state is unknown",
    ]
    checks = [
        {"id": "C-0-identity", "ok": ident["reviewer_session"] == SESSION and ident["actual_turn"] == 7 and ident["revision"] == 3, "detail": {**ident, "note": "identity file still carries actual_turn 7 from the interrupted turn; this recovery report is actual_turn 8 (recovery addendum)"}},
        {"id": "C-1-freeze", "ok": frozen_ok and scope_ok, "detail": {"recomputed_now": {k: f"{v['match']}/{v['total']} (missing {v['missing']}, mismatch {v['mismatch']})" for k, v in freezenow.items()}, "authority_sha": auth, "interrupted_turn_json": rv["freeze_json_summary"]}},
        {"id": "C-2-partial-archive", "ok": rv["archive_vs_live"]["all_identical"], "detail": {"n_files": rv["archive_vs_live"]["n"], "note": "root-preserved partial archive == reviewer live root, byte-identical"}},
        {"id": "C-3-independent-checks-interrupted-turn", "ok": ic["n_failed"] == 0, "detail": {"checks": f"{n_ok}/{ic['n_checks']}", "script_sha": rv["checks_summary"]["script_sha"], "log_sha": rv["checks_summary"]["log_sha"], "note": "several 'ok' checks are FINDING checks: they pass because a defect was reproduced (B-1..B-5); 71/71 must not be read as 71 functional passes"}},
        {"id": "C-4-author-tests", "ok": None, "detail": {"reported": "52 pass in-process after 2 failed child launches", "reviewer_rerun": "NOT_TESTED in the interrupted turn; not re-run in recovery (budget 0)"}},
        {"id": "C-5-report-consistency", "ok": True, "detail": {"producer_actual_turn": rep["actual_turn"], "stopped_writing": rep["stopped_writing"], "self_approved": rep["self_approved"], "flags": {k: rep[k] for k in ("execution_approved", "actual_execution_authorized", "metadata_execution_approved", "ragflow_execution_approved", "metadata_applied", "ragflow_published", "full_b3_complete", "default_integration", "default_activation", "local_release_approved", "full_project_complete")}, "author_claims_implemented": rep["implemented"], "reviewer_disagrees_on": ["B-1", "B-2", "B-3", "B-4", "B-5"]}},
    ]
    limitations = [
        "L-1 This report is a RECOVERY of the interrupted actual7 review (same reviewer). It reuses the 71 independent checks, the freeze verification and the static readings produced in that turn; no test, probe, CLI call or OS child was launched in recovery (budget 0).",
        "L-2 The reviewer's script needed many iterations in the interrupted turn (fixture record identity, guard-call counting, a with-block scope error, here-string quoting, one wrong template-key set); each failure is preserved in the live root logs. One recovery verification call failed at its print step and was re-issued once (single diagnostic); its JSON was then written successfully.",
        "L-3 Everything is static or fixture-based: no admin/DB/RF/profile/.env/model/network IO. Doris/connector behaviour is asserted from official documentation and source reading, not from a server.",
        "L-4 The r1/r2 corpus, B1/B2/20/48/KB/index800 evidence was reused by SHA only, not re-run.",
        "L-5 Verdict scope: FAIL applies to the delivered execution_implementation (r3) as an operator; it does not retract the preparation-phase PASS (r2), which covered the plan text and primitives only.",
    ]
    review = {
        "stage": "M6-B3", "phase": "execution_implementation", "revision": 3, "review_id": "M6-B3-execution-implementation-review-1", "artifact": "independent_execution_implementation_review",
        "reviewer_session": SESSION, "actual_turn": 8, "independent_checks_actual_turn": 7, "interrupted_actual_turn": 7, "recovery_addendum": "docs/implementation/runtime/M6-B3_execution_review_interruption_recovery_addendum.json", "recovery_addendum_sha256": auth["recovery_addendum"],
        "native_tier": "pro", "provider": ident["provider"], "model": ident["model"], "independent_from_author": True, "producer_session": "session-c77b0dfa-e892-458b-9dc0-ae5e717486b6", "producer_actual_turn": 7,
        "scope_sha256": auth["scope"], "source_addendum_sha256": auth["source_addendum"], "stopped_manifest_sha256": auth["manifest"], "report_sha256": auth["report"], "trust_anchor_sha256": auth["anchor"],
        "verdict": "fail", "blocking_findings": blocking, "non_blocking": non_blocking, "disposition": disposition, "not_tested_or_unknown": not_tested, "checks": checks,
        "independent_checks": ic["checks"], "key_facts": {k: F[k] for k in ("cli_probes", "cli_with_non_null_registry_emulated", "expiry_on_second_guard", "profile_written_by_provisioning_vs_metadata_factory", "rf_sdk_calls_in_executor_services_and_cli", "rf_sdk_calls_in_legacy_build_index_copy_summary", "orchestrator_candidates_in_executor", "run_fixture_calls", "sys_path_insertions_on_import")},
        "partial_evidence_preserved": PARTIAL, "official_references": URLS,
        "limitations": limitations,
        "implementation_approved_for_future_exact_grant": False, "execution_plan_reviewed": True, "execution_plan_approved": False,
        "execution_plan_approved_meaning": "the staged plan (init / <=3 probe / root adoption / 22 batches / post-GET / publish) is documented and its bindings were checked on primitives; it is NOT approved because the operator that would execute it is not wired and the provisioning profile contract is broken",
        "actual_execution_authorized": False, "execution_approved": False, "metadata_execution_approved": False, "ragflow_execution_approved": False, "metadata_applied": False, "ragflow_published": False, "full_b3_complete": False,
        "default_integration": False, "default_activation": False, "local_release_approved": False, "full_project_complete": False, "stopped_writing": True, "self_approved": False,
        "root_signs_any_grant": True, "root_anchor_approves_nothing": True, "next": "r4 (author session-97d04c99…, isolated candidate_source_r4) will be reviewed by the same reviewer in actual9 after its freeze; this report closes r3 only",
        "scope_or_pointer_modified": False, "old_failures_and_sources_preserved": True, "generated_at": _dt.datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    fps, seen = [], set()

    def add(p, rel):
        if rel in seen:
            return
        seen.add(rel)
        if os.path.isfile(p) and not any(x in rel.lower() for x in (".env", "profile", "credential")):
            fps.append({"path": rel, "sha256": sha_file(p)})
    for rel in ("docs/implementation/runtime/M6-B3_execution_implementation_scope_and_ownership.json", "docs/implementation/runtime/M6-B3_execution_implementation_source_addendum.json", "docs/implementation/runtime/M6-B3_execution_implementation_stopped_manifest_r3.json",
                "docs/implementation/runtime/M6-B3_ROOT_TRUST_ANCHOR.json", "docs/implementation/runtime/M6-B3_execution_implementation_root_observations.json", "docs/implementation/runtime/M6-B3_execution_review_interruption_recovery_addendum.json",
                "docs/implementation/runtime/M6-B3_pre_execution_source/manifest.json", "docs/implementation/runtime/M6-B3_preparation_stopped_manifest_r2.json", "docs/implementation/runtime/M6-B3_preparation_review2_root_disposition.json",
                "docs/implementation/M6-B3/independent_preparation_review_v2/review.json", "docs/implementation/M6-B3/preparation/corpus/corpus_manifest.json", "docs/implementation/M6-B3/preparation/corpus/accepted_keys.txt",
                "services/commerce_metric_expansion/engine.py", "services/m4_ragflow_transport.py", "services/sql_guard.py", "scripts/data_collection/m4_corpus_common.py"):
        add(os.path.join(REPO, *rel.split("/")), rel)
    for rel in sorted(man["files"]):
        if not rel.endswith("evidence_manifest.json"):
            add(os.path.join(REPO, *rel.split("/")), rel)
    for n in sorted(os.listdir(os.path.join(REPO, *PARTIAL.split("/")))):
        add(os.path.join(REPO, *PARTIAL.split("/"), n), PARTIAL + n)
    for n in sorted(os.listdir(LIVE)):
        p = os.path.join(LIVE, n)
        if os.path.isfile(p) and n not in ("review.json", "review.md", "fingerprints.txt", "build_review_exec_r3.log"):
            add(p, REL + n)
    review["fingerprints"] = fps
    review["fingerprint_count"] = len(fps)
    assert all(re.fullmatch(r"[0-9a-f]{64}", f["sha256"]) for f in fps) and len({f["path"] for f in fps}) == len(fps)
    for base in (VIS, LIVE):
        with open(os.path.join(base, "review.json"), "w", encoding="utf-8", newline="\n") as fh:
            json.dump(review, fh, indent=1, ensure_ascii=False)
        with open(os.path.join(base, "fingerprints.txt"), "w", encoding="utf-8", newline="\n") as fh:
            for f in fps:
                fh.write(f"{f['sha256']}  {f['path']}\n")
    md = f"""# M6-B3 execution_implementation 独立首审（review_id=M6-B3-execution-implementation-review-1，恢复收尾 actual8）

- reviewer_session `{SESSION}`（independent_checks_actual_turn=7，interrupted_actual_turn=7，本报告 actual_turn=8，native pro，{ident['provider']}/{ident['model']}）；producer `session-c77b0dfa-e892-458b-9dc0-ae5e717486b6` actual7 已停写
- scope `{auth['scope']}`；source_addendum `{auth['source_addendum']}`；stopped_manifest `{auth['manifest']}`；report `{auth['report']}`；trust anchor `{auth['anchor']}`（registries=null）
- 本报告复用 actual7 中断前已留下的 71 项独立检查、冻结核验与静态判断（root 保存的 8 份部分存档与审阅者 live root 字节一致）；恢复阶段零测试/零探针/零子进程

## 结论：**FAIL**（r3 execution_implementation 作为可执行 operator 未达验收条件；不撤销 r2 准备阶段 PASS）
implementation_approved_for_future_exact_grant=false · execution_plan_reviewed=true · execution_plan_approved=false。actual_execution_authorized / execution_approved / metadata_execution_approved / ragflow_execution_approved / metadata_applied / ragflow_published / full_b3_complete / default_integration / default_activation / local_release_approved / full_project_complete 全部 false。root anchor 为空，本阶段零 DB/RF/admin/profile/env/模型/网络操作。

## 阻断发现
- **B-1 无可执行 operator 链**（root 观察 1，独立复现）：`m6_execute_cli.main` 在 anchored grant 批准且 plan 校验通过后仍无条件返回 `actual_execution_not_authorized`，不构造 writer/reader/RF client、不调用任何 driver（emulated 非空 registry 下到达码即此）。零真实 IO 正确，但无条件 phase refusal 不能代替缺失的 operator。
- **B-2 无 RF 批编排**（root 观察 2，独立复现）：executor services 与 CLI **零 RF SDK 调用**；upload→async_parse→poll→逐 doc chunk 证明→index-map 写入→receipt 的编排不存在；唯一调用 RF 的是保留的 legacy `m4_build_index._build_chunks` 副本（无 MutationGate/plan 绑定/分页规则，候选 main 不调用）。`run_fixture` docstring 声称 RF 与 release 全链，函数体只到 `apply_load`；作者测试无 fake RF store、无端到端索引测试。
- **B-3 profile 写读契约不一致**（root 观察 3，独立复现）：provisioning 写 `target={{db,tables}}`，metadata factory 要求 `parent_db/parent_data_version/parent_manifest_sha256` → 自家写出的 profile 被 `TARGET_INVALID` 拒绝。
- **B-4 `CREATE USER … IDENTIFIED BY '%s'`**（root 观察 3，静态确认，未对连接器执行）：connector 已为绑定字符串加引号，外层再包引号将发送两个字面量。
- **B-5 `apply_load` 异常逃逸**（审阅者发现）：第二次 `batch_guard`（181–182 行，try 之外）过期与 writer 原始异常均逃逸，无受控状态/receipt（探针中 3 行已写入未发布）；guard#1 处过期则受控停止（对照）。

## 原条件逐项处置
""" + "\n".join(f"- **{k}**：{v['status']} — {v['detail']}" if isinstance(v, dict) else f"- **{k}**：{v}" for k, v in disposition.items()) + "\n\n## 非阻断\n" + "\n".join(f"- **{n['id']}** {n['title']}" for n in non_blocking) + "\n\n## 未测/未知\n" + "\n".join(f"- {x}" for x in not_tested) + "\n\n## 限制\n" + "\n".join(f"- {x}" for x in limitations) + f"""

## 官方参考
""" + "\n".join(f"- {k}: {v}" for k, v in URLS.items()) + f"""

## 指纹
唯一 path→sha256 共 {len(fps)} 行（不含自身；不含任何 profile/.env）；全部为复用的 actual7 证据与本次 in-process 恢复核验输出。
"""
    for base in (VIS, LIVE):
        with open(os.path.join(base, "review.md"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(md)
    print(json.dumps({"verdict": review["verdict"], "blocking": [b["id"] for b in blocking], "non_blocking": [n["id"] for n in non_blocking], "fingerprints": len(fps), "checks_reused": f"{n_ok}/{ic['n_checks']}", "freeze_now": {k: f"{v['match']}/{v['total']}" for k, v in freezenow.items()}, "archive_identical": rv["archive_vs_live"]["all_identical"]}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
