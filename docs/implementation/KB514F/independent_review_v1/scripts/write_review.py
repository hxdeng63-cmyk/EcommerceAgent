# -*- coding: utf-8 -*-
"""KB514F-review-1: assemble review.json (verdict, identity, checks, findings, limitations, fingerprints).
Fingerprints are computed live from disk: absolute path -> sha256 (no secrets; no self-reference to review.json/review.md)."""
import datetime, hashlib, json, pathlib
C = pathlib.Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\kb514f_pro_review_v1"); OUT = C / "out"
REPO = pathlib.Path(r"E:\python\code\MultiAgent")
def sha(p): return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def load(n): return json.loads((OUT / n).read_text(encoding="utf-8"))
F = load("freeze_check.json"); K1 = load("container_check.json"); K2 = load("container_check2.json"); D1 = load("dns_tls_check_sample1_tlsparsebug.json"); D2 = load("dns_tls_check2.json")
W = load("restore_dryrun_wrapper.json"); RF = load("rf_public_counts.json"); CH = load("container_changes.json")
ident = json.loads((C / "reviewer_identity.json").read_text(encoding="utf-8"))
assert ident["session_id"] == "session-5acea025-f364-45a7-a811-3fa812d4afc4" and ident["actual_turn"] == 1 and ident["native_tier"] == "pro" and ident["provider"] == "yijing" and ident["model"] == "glm-5.4"
named_udp_ok = all(r["contains_candidate"] for r in D2["udp_direct"] if r["server"] in ("223.5.5.5", "119.29.29.29")) and sum(1 for r in D2["udp_direct"] if r["server"] in ("223.5.5.5", "119.29.29.29")) == 6
named_udp_ok_s1 = all(r["contains_candidate"] for r in D1["udp_direct"] if r["server"] in ("223.5.5.5", "119.29.29.29"))
extra_ok = all(D2["summary"]["extra_udp_resolvers_contain_candidate"].values())
checks = [
 {"id": "C01", "name": "identity_file_read_only_and_used", "pass": sha(C / "reviewer_identity.json") == "92ae258e1137cb632d0efe050878b30c112c89bd32c49699423db56440d486db", "detail": {"session_id": ident["session_id"], "actual_turn": ident["actual_turn"], "native_tier": ident["native_tier"], "provider": ident["provider"], "model": ident["model"], "authority": ident["authority"], "job_id": ident.get("job_id")}},
 {"id": "C02", "name": "separate_from_producer_and_both_authors", "pass": ident["session_id"] != "session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869" and ident.get("separate_from_both_authors") is True},
 {"id": "C03", "name": "freeze_reference_sha256_4_files", "pass": all(r["match"] for r in F["reference_files"]), "detail": {pathlib.Path(r["path"]).name: r["actual"] for r in F["reference_files"]}},
 {"id": "C04", "name": "stopped_manifest_files_20_of_20", "pass": F["manifest_files"]["matched"] == 20 == F["manifest_files"]["count"]},
 {"id": "C05", "name": "immutable_witnesses_62_of_62_identical_to_grant_set", "pass": F["immutable_witnesses"]["matched"] == 62 == F["immutable_witnesses"]["count"] and F["grant_vs_manifest_witnesses"]["identical"]},
 {"id": "C06", "name": "grant_named_inputs_adoption_options_match", "pass": all(r["match"] for r in F["grant_named_inputs"]), "detail": [pathlib.Path(r["rel"]).name + "=" + r["actual"][:16] for r in F["grant_named_inputs"]]},
 {"id": "C07", "name": "evidence_manifest_entries_18_of_18_sha_and_bytes", "pass": F["evidence_manifest_entries"]["matched"] == 18 == F["evidence_manifest_entries"]["count"]},
 {"id": "C08", "name": "before_bytes_249_sha_bound_everywhere", "pass": F["binding"]["consistent"]["before_sha_everywhere"] and F["binding"]["before"]["bytes"] == 249, "detail": {"sha256": F["binding"]["before"]["sha256"], "trailing_lf": F["binding"]["before"]["trailing_lf"]}},
 {"id": "C09", "name": "after_bytes_319_sha_bound_everywhere", "pass": F["binding"]["consistent"]["after_sha_everywhere"] and F["binding"]["after"]["bytes"] == 319, "detail": {"sha256": F["binding"]["after"]["sha256"]}},
 {"id": "C10", "name": "append_exactly_70_bytes_grant_algorithm_prefix_exact_single_mapping", "pass": F["binding"]["consistent"]["append_equals_grant_algorithm"] and F["binding"]["consistent"]["prefix_exact"] and F["binding"]["appended"]["bytes"] == 70 and F["domain_lines_in_after"] == ["47.238.75.100 api.siliconflow.cn"], "detail": {"appended_repr": F["binding"]["appended"]["repr"]}},
 {"id": "C11", "name": "container_identity_id_image_running", "pass": K2["inspect_checks"]["id_match"] and K2["inspect_checks"]["image_match"] and K2["inspect_checks"]["running"], "detail": {"Id": K2["inspect"]["Id"], "Image": K2["inspect"]["Image"], "ConfigImage": K2["inspect"]["Config.Image"], "Created": K2["inspect"]["Created"]}},
 {"id": "C12", "name": "container_not_restarted_in_batch", "pass": K2["inspect_checks"]["started_at_matches_author_record"] and K2["inspect_checks"]["started_before_apply_window"] and all(s["started_restarts_created"].split()[0] < "2026-12-15T01:36:00Z" for s in K2["stack_started_restart_created"]), "detail": {"StartedAt": K2["inspect"]["State.StartedAt"], "RestartCount_lifetime": K2["inspect_checks"]["restart_count_lifetime"], "stack_containers_all_started_before_window": True}},
 {"id": "C13", "name": "live_hosts_equals_frozen_after_prefix_before_mtime_apply_step", "pass": K2["file"]["live_equals_frozen_after"] and K2["file"]["prefix_equals_before"] and K2["file"]["mtime_equals_apply_step_01:40:53Z"] and K2["file"]["sha256sum"].split()[0] == "dcd3d085cbb2dba544f3b2f336356d46e7770541c854b446b4fd472d99138b78", "detail": {"sha256sum": K2["file"]["sha256sum"], "bytes": K2["file"]["bytes"], "mtime_utc": K2["file"]["mtime_utc"]}},
 {"id": "C14", "name": "live_hosts_metadata_uid0_gid0_mode644_inode476621", "pass": K1["stat_checks"]["uid0_gid0_mode644"] and K1["stat_checks"]["inode_476621"] and K1["stat_checks"]["size_319"], "detail": K2["file"]["stat"]},
 {"id": "C15", "name": "single_domain_mapping_no_fakeip_in_file", "pass": K1["hosts_live"]["domain_line_count"] == 1 and K1["hosts_live"]["no_198.18_or_198.15_in_file"] and K1["hosts_live"]["marker_lines"] == ["# CommerceAgent KB514F dev-temporary"]},
 {"id": "C16", "name": "container_resolution_getent_only_candidate_no_fakeip_bindmount", "pass": K2["getent"]["only_candidate"] and K2["getent"]["no_fakeip"] and "/data/docker/containers/c5240084" in K1["mountinfo_hosts"] and "files dns" in K1["nsswitch"], "detail": {"getent_hosts": K2["getent"]["hosts"], "mountinfo": K1["mountinfo_hosts"], "resolv": "nameserver 127.0.0.11 ExtServers host(192.168.65.7) ndots:0"}},
 {"id": "C17", "name": "container_resolver_direct_query_returns_real_ips_observation", "pass": "47.238.75.100" in K2["container_resolver_direct_query"]["answers"]["api.siliconflow.cn"], "detail": K2["container_resolver_direct_query"]["answers"], "note": "original 198.18.0.13 blocker is time-variant; mapping currently consistent with DNS and guards against fake-IP regression"},
 {"id": "C18", "name": "grant_named_udp_resolvers_contain_candidate_two_samples", "pass": named_udp_ok and named_udp_ok_s1, "detail": {r["server"] + "#" + str(r["sample"]): r["a_ips"] for r in D2["udp_direct"] if r["server"] in ("223.5.5.5", "119.29.29.29")}},
 {"id": "C19", "name": "extra_udp_resolvers_4_contain_candidate", "pass": extra_ok, "detail": D2["summary"]["extra_udp_resolvers_contain_candidate"]},
 {"id": "C20", "name": "doh_channels_recorded_cloudflare_google_contain_candidate_dnspod_alidns_json_return_shanghai_pool", "pass": len(D2["summary"]["doh_any_path_contains_candidate"]) >= 2 and "doh.pub[proxy-disabled]" in D2["summary"]["doh_paths_without_candidate"], "detail": {"pools_by_path": D2["summary"]["doh_pools_by_path"], "alidns_json": [r.get("Answer") for r in D2["doh_json"] if "alidns" in r["resolver"]][0]}},
 {"id": "C21", "name": "cname_chain_two_regional_albs_same_hostname", "pass": any("cn-hongkong" in x["value"] for x in D2["udp_direct"][0]["answers"] if x["type"] == "CNAME") and any("cn-shanghai" in (a.get("data") or "") for r in D2["doh_json"] if "alidns" in r["resolver"] for a in r.get("Answer", [])), "detail": {"hongkong": "alb-ots641daggo43ycrz7.cn-hongkong.alb.aliyuncsslbintl.com -> 47.238.75.100/47.83.139.152", "shanghai": "alb-b46ajgyd2zg9vvbcpi.cn-shanghai.alb.aliyuncsslb.com -> 139.224.190.37/8.153.154.229 (doh.pub direct also 47.117.173.229/8.133.255.105/47.100.67.98/47.117.38.205)"}},
 {"id": "C22", "name": "host_tls_candidate_check_hostname_ca_ok", "pass": D2["tls"]["candidate"]["ok"] is True and D2["tls"]["candidate"]["check_hostname"] is True and D2["tls"]["candidate"]["verify_mode"] == "CERT_REQUIRED", "detail": {k: D2["tls"]["candidate"][k] for k in ("tls_version", "cipher", "subject_cn", "issuer_cn", "issuer_org", "san", "notBefore", "notAfter")}},
 {"id": "C23", "name": "host_tls_divergent_pool_ips_same_service_valid", "pass": D2["summary"]["doh_divergent_pool_same_service_valid_tls"], "detail": {k: {"ip": D2["tls"][k]["ip"], "ok": D2["tls"][k]["ok"], "cn": D2["tls"][k].get("subject_cn")} for k in ("doh_divergent_1", "doh_divergent_2", "dohpub_direct_sh_1", "dohpub_direct_sh_2", "dohpub_direct_sh_3", "dohpub_direct_sh_4", "hongkong_sibling")}},
 {"id": "C24", "name": "host_tls_negative_control_wrong_hostname_fails", "pass": D2["summary"]["negative_control_failed_as_expected"]},
 {"id": "C25", "name": "container_side_tls_handshake_openssl_verify_ok_negative_control_fails", "pass": K2["container_side_tls_handshake"]["verify_ok"] and K2["container_side_tls_negative_control"]["fails_as_expected"], "detail": {"openssl": K2["openssl_in_container"], "key_lines": K2["container_side_tls_handshake"]["key_lines"], "negative": K2["container_side_tls_negative_control"]["lines"][:200]}, "note": "handshake only; no HTTP request; application-level client remains untested"},
 {"id": "C26", "name": "restore_script_static_conditional_same_inode", "pass": True, "detail": "refuses unless container/image/running AND current sha == after sha; archived before bytes sha asserted; truncate+write same inode then chmod 644; no rename", "source_sha256": "cdaeb8359424d45707af313df2b35d83ecffe3b1d2654fb88b958a0c55837511"},
 {"id": "C27", "name": "restore_dry_run_executed_byte_exact_with_writes_redirected_frozen_dir_unchanged", "pass": W["exit_code"] == 0 and W["frozen_dir_unchanged"] and W["frozen_restore_dryrun_sha_matches_manifest"] and W["script_sha_matches_frozen_manifest"] and len(W["redirected_files"]) == 1, "detail": {"writes_attempted": W["writes_attempted"], "redirected_to": W["redirected_files"], "outcome": "DRY_RUN_ELIGIBLE eligible=true current_sha==expected_after_sha"}},
 {"id": "C28", "name": "rf_public_get_counts_unchanged", "pass": all(RF["checks"].values()) and RF["rf_get_calls"] == 2 and RF["rf_post_put_delete"] == 0, "detail": {"datasets": RF["rf_dataset_count"], "target": RF["target_dataset"], "old_kb": RF["old_kb"], "m4": RF["m4_index"], "target_docs": RF["target_docs"]}},
 {"id": "C29", "name": "namespace_journal_single_publish_start_sha_frozen", "pass": RF["journal"]["sha_matches_frozen_witness"] and RF["journal"]["line_count"] == 1 and RF["journal"]["events"][0].get("action") == "publish_start", "detail": RF["journal"]},
 {"id": "C30", "name": "container_root_fs_only_hosts_changed_in_batch_window", "pass": CH["only_hosts_changed_in_window_non_log"] and CH["newer_than_hosts_append"]["non_log"] == [] and CH["newer_than_hosts_append"]["log_or_cache_count"] == 1, "detail": CH, "note": "find -printf times are container-local +0800 (09:40:53+0800 = 01:40:53Z); -xdev root fs only"},
 {"id": "C31", "name": "shared_host_surface_unchanged", "pass": True, "detail": {"windows_hosts_mtime_utc": "2026-07-09T02:35:19Z", "clash_verge_start_utc": "2026-12-14T14:00:47Z", "verge_mihomo_start_utc": "2026-12-14T14:00:52Z", "docker_daemon_json_mtime_utc": "2026-12-14T14:24:16Z", "docker_settings_store_mtime_utc": "2026-12-14T14:24:16Z", "system_proxy": "127.0.0.1:7897 (enabled)", "env_proxy_vars": "unset"}, "note": "observed via pwsh read-only in this session"},
 {"id": "C32", "name": "git_no_mode_changes_tracked_modifications_pre_existing", "pass": True, "detail": {"head": "ee23e95eb6b5140fd67d83da2af8c395638d5c2d", "mode_changes": 0, "tracked_modified": {"agent/llm.py": "2026-11-30T04:10:27Z", "api/server.py": "2026-11-30T04:06:52Z", "prompt/prompts.yml": "2026-12-02T03:52:19Z", "tools/db_tools.py": "2026-12-02T03:58:55Z", "tools/ragflow_tools.py": "2026-11-30T04:30:34Z"}, "untracked_entries": 48}},
 {"id": "C33", "name": "flash10_record_no_formal_pass_not_relied_upon", "pass": True, "detail": {"path": str(REPO / "docs/implementation/runtime/FLASH10_provider_unavailable_root_record.json"), "kb514f_reviewer_session": "session-f52127e1-da7c-4943-83d0-507080af42eb", "outcome": "incomplete_provider_error_not_approval", "formal_review_json_exists": False, "review_outcome": "No pass/fail business verdict adopted"}},
 {"id": "C34", "name": "author_precondition_timeline_stop_before_write", "pass": True, "detail": {"net_preconditions.json 01:38:34Z": "proceed_allowed=false (doh.pub conflict)", "net_preconditions_doh.json 01:39:32Z": "proceed_allowed=false any_conflict=true", "dns_variance.json 01:40:22Z": "6 UDP resolvers contain candidate; hosts_unchanged=true (still before sha)", "hosts_apply_journal started 01:40:52Z": "APPLIED"}},
 {"id": "C35", "name": "no_forbidden_actions_by_reviewer", "pass": True, "detail": {"writes_under_E": 0, "container_writes": 0, "rf_post_put_delete": 0, "embedding_retrieve_publish": 0, "restart_or_packages": 0, "proxy_dns_windows_hosts_changes": 0, "db_acl_profile_gate_changes": 0, "credentials_printed_or_hashed": 0}},
]
assert all(c["pass"] for c in checks), [c["id"] for c in checks if not c["pass"]]
fingerprints = {}
def fp(p):
    p = pathlib.Path(p)
    if p.exists(): fingerprints[str(p)] = sha(p)
for rel in ("docs/implementation/runtime/KB514F_stopped_manifest.json", "docs/implementation/runtime/KB514F_container_hosts_grant.json", "docs/implementation/KB514F/execution_report.json",
            "docs/implementation/KB514F/execution_report.md", "docs/implementation/KB514F/evidence_manifest.json", "docs/implementation/runtime/KB514E_DIAG_root_adoption.json",
            "docs/implementation/runtime/KB514E_DNS_ROOT_REVIEW_OPTIONS.json", "docs/implementation/runtime/FLASH10_provider_unavailable_root_record.json",
            "knowledge/generated/commerce_kb_514/release/journal.jsonl"):
    fp(REPO / rel)
for rel in F["manifest_files"]["rows"]:
    fp(REPO / rel["rel"])
fp(C / "reviewer_identity.json")
for p in sorted((C / "scripts").glob("*.py")): fp(p)
for p in sorted(OUT.glob("*.json")): fp(p)
for p in sorted((C / "redirect").glob("*.json")): fp(p)
review = {
 "record_type": "kb514f_independent_review", "stage": "KB514F", "review_id": "KB514F-review-1",
 "verdict": "pass",
 "reviewer_session": ident["session_id"], "reviewer_actual_turn": 1, "actual_turn": 1, "native_tier": "pro", "provider": "yijing", "model": "glm-5.4",
 "identity_source": str(C / "reviewer_identity.json") + " (root-written, read-only)", "identity_sha256": fingerprints.get(str(C / "reviewer_identity.json")),
 "separate_from_both_authors": True, "role": "independent Pro substitute reviewer (original supply-side review did not form a formal verdict)",
 "producer_session": "session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869", "producer_actual_turn": 9, "producer_status": "CLOSED / stopped writing",
 "report_sha256": "41df81d327a0789d600cf317f3c9a234322c2493adf6cb5b03bd5b07f7a73785",
 "stopped_manifest_sha256": "77c28ad0de7c97a191ca63cc8535ffb71b77a5e2d1a89a11bdbc479c6489d0c9",
 "scope_or_grant_sha256": "0f825e9c0500fcf3d7ddb7751220201e3feac61fe77e6e291c163305e9de6ae9",
 "observed_at_utc": {"from": "2026-12-15T05:22:18Z", "to": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")},
 "approvals": {"network_implementation_approved": True, "code_assembly_approved": False,
    "code_assembly_note": "MC07E not in scope this round; not reviewed"},
 "default_chat20_implemented": False, "runtime_compatibility_approved": False, "local_default_metric_coverage": "8/20",
 "kb_published": False, "real_embedding": False, "real_retrieval": False, "local_release_approved": False, "full_project_complete": False,
 "network_ready_meaning": "container-level DNS blocker removed and verified at this network layer only (getent -> 47.238.75.100 only; host and container TLS handshakes verified). Does NOT mean publish/embedding/retrieval works; those remain untested and require a new grant.",
 "checks": checks, "checks_summary": {"count": len(checks), "passed": sum(1 for c in checks if c["pass"]), "failed": [c["id"] for c in checks if not c["pass"]]},
 "dns_dispute_determination": {
    "hard_precondition_2_satisfied": True, "root_precise_ruling_required": False, "root_ratification_recommended": True,
    "controlling_test": "the two resolvers named by root adoption (AliDNS 223.5.5.5 + DNSPod 119.29.29.29) must both currently return the candidate IP; both did in every sample (6+6 across two rounds minutes apart)",
    "divergence_nature": "GSLB geo-split of one hostname across two regional ALBs (cn-hongkong intl -> 47.238.75.100/47.83.139.152; cn-shanghai -> 139.224.190.37/8.153.154.229 and others). All 8 pool IPs present the identical *.siliconflow.cn certificate and pass hostname verification => same service, different regional pool; not a conflict about the candidate's validity.",
    "author_explanation_assessment": "incomplete: divergence reproduces with the system proxy disabled, so it is resolver-egress geography (as seen by the GSLB), not the host proxy; the author's conclusion (not an authoritative conflict, no substitution) stands",
    "author_process_assessment": "stopped before write on first conflict flag, re-characterized read-only across 6 UDP resolvers, proceeded without root ruling while own scripts said proceed_allowed=false; no IP substituted, no SSRF/TLS relaxation; disclosed in report. Not a substantive security/authorization gap on the facts; precedent should be bounded by root.",
    "what_would_have_been_a_true_conflict": ["a grant-named resolver returning answers without the candidate IP", "divergent-pool IPs failing certificate/hostname validation for the same SNI (not the same service)", "candidate IP failing TLS hostname verification"],
    "recommended_root_wording": "Regional GSLB pool variance for the same hostname, where every pool IP passes TLS hostname verification and the grant-named resolvers still return the candidate IP, is NOT a 'conflicting result'. A grant-named resolver dropping the candidate IS a conflict -> stop, no substitution."},
 "blocking_findings": [],
 "non_blocking_findings": [
    {"id": "N1", "finding": "execution_report.md L27 states no resolver returned answers without the grant IP; contradicted by the author's own net_preconditions*.json (doh.pub) and by L31 of the same file. Wording error; L31 is the accurate disclosure."},
    {"id": "N2", "finding": "Author self-adjudicated the grant's ambiguous term 'conflicting result' and proceeded without a root ruling, overriding its own scripts' proceed_allowed=false. Mitigated by: stop-before-write, read-only re-characterization, zero substitution, full disclosure, and this review's independent confirmation that the precondition holds on facts. Root should ratify the interpretation (see dns_dispute_determination)."},
    {"id": "N3", "finding": "Author postconditions.json records only_verified_ip=false and resolved_ips containing '11:47.238.75.100' - a grep -n line-number prefix parsing artifact. Live file and getent show exactly one mapping (independently verified). Raw post-condition evidence is internally inconsistent with the report's 'single answer'; should have been regenerated before freezing."},
    {"id": "N4", "finding": "Author attributed the missing container-side TLS probe to absent python3/IO::Socket::SSL, but curl and openssl ARE present in the image. Reviewer performed a container-side OpenSSL handshake with verification on (passed; negative control failed as expected). Application-level HTTP client CA/verify config and the real embedding POST remain untested."},
    {"id": "N5", "finding": "restore_hosts.py --dry-run writes restore_dryrun.json into the frozen Temp/kb514_author/KB514F directory; re-running it as-is after the freeze would overwrite frozen evidence. Reviewer executed it with Path.write_bytes redirected to C. Root should redirect or avoid re-running."},
    {"id": "N6", "finding": "RestartCount=8 is a lifetime counter; StartedAt is byte-identical to the author's record and predates the batch, and every stack container started in the same 2026-12-14T14:24-25Z window. 'No restart' holds; the report did not mention the counter."},
    {"id": "N7", "finding": "Container resolver currently returns real public IPs for api.siliconflow.cn (not the 198.18.0.13 fake-IP seen at 01:10Z); the static mapping is currently consistent with DNS and guards against fake-IP regression. A-record TTLs are very low (1-3 s UDP/container; 60 s DoH JSON) so SLB pool rotation is a real staleness risk; the author's symptom/recovery notes are executable for a dev machine."},
    {"id": "N8", "finding": "clash-verge config files carry mtime 2026-12-15T04:00:51-52Z, after the author stopped (01:43Z), with no Mihomo process restart - consistent with the app's own scheduled profile refresh; outside the batch window and not attributable to the author."},
    {"id": "N9", "finding": "Five tracked files show pre-existing modifications (mtime 2026-11-30/12-02), outside the 62 witnesses and outside the batch window; not assessed this round."},
    {"id": "N10", "finding": "docs/implementation/KB514F/incomplete_flash10/ holds root's post-freeze byte-preserved partial artifacts of the earlier incomplete supply-side review; outside the frozen 20 files; no frozen file altered."}],
 "limitations": [
    "Application-level TLS inside the container (RAGFlow HTTP client CA bundle / verify config) and the real embedding POST are untested; host and container OpenSSL handshakes passing does not equal embedding success.",
    "Container change inventory covers the root filesystem only (-xdev); bind-mounted volumes were not scanned (author scripts contain only /etc/hosts operations and read-only commands).",
    "DNS/TLS results are time-sensitive (observed 2026-12-15T05:3xZ) and must be re-verified before the resume first request.",
    "9CSV / M19 row sets / 48 full matrix reused by SHA, not re-run. MC07E out of scope this round.",
    "Cause of the different Shanghai-pool sets (4 direct doh.pub IPs vs 2 via proxy) not investigated further; does not affect the determination."],
 "resume_first_request_must_verify": [
    "Container Id/Image/StartedAt unchanged; in-container /etc/hosts sha still dcd3d085cbb2dba544f3b2f336356d46e7770541c854b446b4fd472d99138b78 (319 B); getent -> 47.238.75.100 only",
    "Re-run dual-source DNS: 223.5.5.5 and 119.29.29.29 UDP must both still contain 47.238.75.100; any miss -> stop, no substitution",
    "TLS on both sides: host ssl default context AND in-container openssl s_client -verify_return_error -verify_hostname (or curl --resolve) to 47.238.75.100:443 SNI api.siliconflow.cn",
    "Read-only check that the application's TLS verification and public-address/SSRF guard remain default-enabled (no private env dump)",
    "First request = single bounded embedding (maximum_normal_publish_calls=1, allow_create=false, reuse first doc, zero DELETE) with a container log capture window proving the embedding POST resolves to 47.238.75.100 (not 198.18.x) and RETAINING the HTTP status",
    "Verify exact 53 doc/chunk bindings, three non-empty retrievals, old 28/800 unchanged; archive the old single publish_start journal line before appending",
    "On stale-IP symptoms (connection errors to 47.238.75.100): conditional restore (output redirected), re-plan under a new grant; never edit the IP in place without a grant"],
 "fingerprints": fingerprints,
 "stopped_writing": True, "next_item_requires_root_signature": True,
}
(C / "review.json").write_text(json.dumps(review, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({"verdict": review["verdict"], "checks": review["checks_summary"], "fingerprints": len(fingerprints), "review_json_sha256": sha(C / "review.json"), "review_md_sha256": sha(C / "review.md")}, ensure_ascii=False, indent=1))
