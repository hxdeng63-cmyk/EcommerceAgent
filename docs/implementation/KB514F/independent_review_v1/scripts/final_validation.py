# -*- coding: utf-8 -*-
"""KB514F-review-1: final validation of review.json + post-activity freeze re-check (read-only on E/identity)."""
import hashlib, json, pathlib
C = pathlib.Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\kb514f_pro_review_v1")
REPO = pathlib.Path(r"E:\python\code\MultiAgent")
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
r = json.loads((C / "review.json").read_text(encoding="utf-8"))
req = ["stage", "review_id", "verdict", "reviewer_session", "actual_turn", "native_tier", "producer_session", "producer_actual_turn", "report_sha256", "stopped_manifest_sha256", "scope_or_grant_sha256", "checks", "blocking_findings", "non_blocking_findings", "limitations", "fingerprints"]
out = {}
out["required_fields_present"] = all(k in r for k in req)
out["verdict"] = r["verdict"]; out["stage"] = r["stage"]; out["review_id"] = r["review_id"]
out["reviewer_session"] = r["reviewer_session"]; out["actual_turn"] = r["actual_turn"]; out["native_tier"] = r["native_tier"]; out["provider_model"] = [r["provider"], r["model"]]
out["identity_fields_containing_forbidden_tier_word"] = {k: r[k] for k in ("verdict", "reviewer_session", "native_tier", "provider", "model", "actual_turn") if "flash" in str(r[k]).lower()}
out["actual_turn_is_1_not_10"] = r["actual_turn"] == 1 and r["actual_turn"] != 10
out["approvals"] = r["approvals"]
out["shared_fields"] = {k: r[k] for k in ("default_chat20_implemented", "runtime_compatibility_approved", "kb_published", "real_embedding", "real_retrieval", "local_release_approved", "full_project_complete", "local_default_metric_coverage")}
out["fingerprints_count"] = len(r["fingerprints"])
out["fingerprints_all_abs_64hex"] = all(pathlib.Path(p).is_absolute() and len(h) == 64 and all(c in "0123456789abcdef" for c in h) for p, h in r["fingerprints"].items())
out["fingerprints_self_reference"] = [p for p in r["fingerprints"] if p.endswith("review.json") or p.endswith("review.md")]
man = json.loads((REPO / "docs/implementation/runtime/KB514F_stopped_manifest.json").read_text(encoding="utf-8"))
out["FINAL_freeze_manifest_files"] = f'{sum(sha(REPO / k) == v for k, v in man["files"].items())}/20'
out["FINAL_freeze_immutable"] = f'{sum(sha(REPO / k) == v for k, v in man["immutable_source_witnesses"].items())}/62'
out["FINAL_identity_sha_unchanged"] = sha(C / "reviewer_identity.json") == "92ae258e1137cb632d0efe050878b30c112c89bd32c49699423db56440d486db"
refs = {"docs/implementation/runtime/KB514F_stopped_manifest.json": "77c28ad0de7c97a191ca63cc8535ffb71b77a5e2d1a89a11bdbc479c6489d0c9",
        "docs/implementation/runtime/KB514F_container_hosts_grant.json": "0f825e9c0500fcf3d7ddb7751220201e3feac61fe77e6e291c163305e9de6ae9",
        "docs/implementation/KB514F/execution_report.json": "41df81d327a0789d600cf317f3c9a234322c2493adf6cb5b03bd5b07f7a73785",
        "docs/implementation/runtime/FLASH10_provider_unavailable_root_record.json": "0db44ac5ae277f117910552aa956219058a64cce54d6f82265b0087709f20a11"}
out["FINAL_ref_sha_match"] = {pathlib.Path(k).name: sha(REPO / k) == v for k, v in refs.items()}
out["files_in_C"] = sorted(str(p.relative_to(C)).replace("\\", "/") for p in C.rglob("*") if p.is_file())
out["review_json_sha256"] = sha(C / "review.json"); out["review_md_sha256"] = sha(C / "review.md")
(C / "out" / "final_validation.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(out, ensure_ascii=False, indent=1))
