# -*- coding: utf-8 -*-
"""M6-PLAN-review-1: final validation of review.json/results.json + post-activity freeze re-check (read-only on E/identity)."""
import datetime, hashlib, json, pathlib
REPO = pathlib.Path(r"E:\python\code\MultiAgent"); ROOT = pathlib.Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e")
C = ROOT / "m6_plan_pro_review_r2"; OUT = C / "out"
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
r = json.loads((C / "review.json").read_text(encoding="utf-8")); res = json.loads((C / "results.json").read_text(encoding="utf-8"))
req = ["stage", "review_id", "verdict", "reviewer_session", "actual_turn", "native_tier", "producer_session", "producer_actual_turn", "report_sha256", "stopped_manifest_sha256", "scope_sha256", "checks", "blocking_findings", "non_blocking_findings", "limitations", "fingerprints", "planning_only", "plan_approved", "product_implemented", "implementation_authorized", "default_activation", "local_release_approved", "full_project_complete"]
o = {}
o["required_fields_present"] = all(k in r for k in req)
o["verdict"] = r["verdict"]; o["stage"] = r["stage"]; o["review_id"] = r["review_id"]
o["reviewer_session"] = r["reviewer_session"]; o["actual_turn"] = r["actual_turn"]; o["native_tier"] = r["native_tier"]; o["provider_model"] = [r["provider"], r["model"]]
o["identity_fields_containing_forbidden_tier_word"] = {k: r[k] for k in ("verdict", "reviewer_session", "native_tier", "provider", "model", "actual_turn") if "flash" in str(r[k]).lower()}
o["producer"] = [r["producer_session"], r["producer_actual_turn"]]
o["shas"] = {k: r[k] for k in ("report_sha256", "stopped_manifest_sha256", "scope_sha256")}
o["flags"] = {k: r[k] for k in ("planning_only", "plan_approved", "product_implemented", "implementation_authorized", "default_activation", "local_release_approved", "full_project_complete")}
o["checks"] = r["checks_summary"]; o["findings"] = {"blocking": len(r["blocking_findings"]), "non_blocking": [f["id"] for f in r["non_blocking_findings"]]}
o["fingerprints_count"] = len(r["fingerprints"]); o["fingerprints_all_abs_64hex"] = all(pathlib.Path(p).is_absolute() and len(h) == 64 and all(ch in "0123456789abcdef" for ch in h) for p, h in r["fingerprints"].items())
o["fingerprints_self_reference_json"] = [p for p in r["fingerprints"] if p.endswith("review.json")]; o["fingerprints_include_review_md"] = any(p.endswith("review.md") for p in r["fingerprints"])
o["fingerprints_review_md_matches_current"] = r["fingerprints"].get(str(C / "review.md")) == sha(C / "review.md")
o["results_checks"] = res["checks_summary"]; o["results_static_audit_all_pass"] = res["static_audit_all_pass"]
man = json.loads((REPO / "docs/implementation/runtime/M6_PLAN_revision2_stopped_manifest.json").read_text(encoding="utf-8"))
o["FINAL_freeze_manifest_files"] = f'{sum(sha(REPO / k) == v for k, v in man["files"].items())}/5'
o["FINAL_freeze_immutable"] = f'{sum(sha(REPO / k) == v for k, v in man["immutable_inputs"].items())}/23'
o["FINAL_identity_sha_unchanged"] = sha(C / "reviewer_identity_turn3.json") == "70bdaa4b41205e53bfb2275d34b2eee37c17552e3bde229288a53f4704a9922e"
o["FINAL_ref_sha_match"] = {"stopped_manifest": sha(REPO / "docs/implementation/runtime/M6_PLAN_revision2_stopped_manifest.json") == "b9d9ce5d95c4a8ac68e667a40f42ed64832c70fd32500cf9c75097a1a82f6bb0",
    "inventory": sha(REPO / "docs/implementation/M6-PLAN/revision2/inventory.json") == "10f9efb47c6e18863351decf254413533c36f5d727f2d306bdafb646fad7a573", "scope": sha(REPO / "docs/implementation/runtime/M6_PLAN_revision2_scope.json") == "8e01311866655658f66af3390a42a444c49edb90174a0b17e3efe0d3e3f651a5"}
o["prior_review_originals_unchanged"] = {"kb514f_review_json": sha(ROOT / "kb514f_pro_review_v1/review.json") == "75da8155eb9f7cb1b54f167ac1a38cc27ff21ad7759b190f5d7c4407956ef100", "kb514g_review_json": sha(ROOT / "kb514g_pro_review_v1/review.json") == "4871b167ec4ec42d8050983f4c3f45b6ed9b81a627b91eaf3c3503849cb652d2"}
o["files_in_C"] = sorted(str(p.relative_to(C)).replace("\\", "/") for p in C.rglob("*") if p.is_file())
o["output_shas"] = {"review.json": sha(C / "review.json"), "review.md": sha(C / "review.md"), "results.json": sha(C / "results.json"), "static_audit.py": sha(C / "static_audit.py"), "out/static_audit.json": sha(OUT / "static_audit.json")}
o["at_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
(OUT / "final_validation.json").write_text(json.dumps(o, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(o, ensure_ascii=False, indent=1))
