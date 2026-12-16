# -*- coding: utf-8 -*-
"""KB514G-review-1: final validation of review.json + post-activity freeze re-check + one GET to confirm the retrieval POSTs left the dataset unchanged."""
import datetime, hashlib, json, pathlib, sys
C = pathlib.Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\kb514g_pro_review_v1"); OUT = C / "out"
REPO = pathlib.Path(r"E:\python\code\MultiAgent")
for p in (str(REPO), str(REPO / "services")): sys.path.insert(0, p); sys.dont_write_bytecode = True
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
r = json.loads((C / "review.json").read_text(encoding="utf-8"))
req = ["stage", "review_id", "verdict", "reviewer_session", "actual_turn", "native_tier", "producer_session", "producer_actual_turn", "report_sha256", "stopped_manifest_sha256", "grant_sha256", "checks", "blocking_findings", "non_blocking_findings", "limitations", "fingerprints", "publication_approved", "kb_published", "real_embedding", "real_retrieval", "default_chat20_implemented", "local_default_metric_coverage", "local_release_approved", "full_project_complete"]
o = {}
o["required_fields_present"] = all(k in r for k in req)
o["verdict"] = r["verdict"]; o["stage"] = r["stage"]; o["review_id"] = r["review_id"]
o["reviewer_session"] = r["reviewer_session"]; o["actual_turn"] = r["actual_turn"]; o["native_tier"] = r["native_tier"]; o["provider_model"] = [r["provider"], r["model"]]
o["identity_fields_containing_forbidden_tier_word"] = {k: r[k] for k in ("verdict", "reviewer_session", "native_tier", "provider", "model", "actual_turn") if "flash" in str(r[k]).lower()}
o["actual_turn_is_2"] = r["actual_turn"] == 2
o["producer"] = [r["producer_session"], r["producer_actual_turn"]]
o["facts"] = {k: r[k] for k in ("publication_approved", "kb_published", "real_embedding", "real_retrieval", "default_chat20_implemented", "local_default_metric_coverage", "local_release_approved", "full_project_complete", "default_activation")}
o["checks"] = r["checks_summary"]
o["rf_calls_by_reviewer"] = r["rf_calls_by_reviewer"]
o["fingerprints_count"] = len(r["fingerprints"])
o["fingerprints_all_abs_64hex"] = all(pathlib.Path(p).is_absolute() and len(h) == 64 and all(ch in "0123456789abcdef" for ch in h) for p, h in r["fingerprints"].items())
o["fingerprints_self_reference_json"] = [p for p in r["fingerprints"] if p.endswith("review.json")]
o["fingerprints_include_review_md"] = any(p.endswith("review.md") for p in r["fingerprints"])
o["fingerprints_review_md_matches_current"] = r["fingerprints"].get(str(C / "review.md")) == sha(C / "review.md")
# post-activity freeze re-check
man = json.loads((REPO / "docs/implementation/runtime/KB514G_stopped_manifest.json").read_text(encoding="utf-8"))
o["FINAL_freeze_manifest_files"] = f'{sum(sha(REPO / k) == v for k, v in man["files"].items())}/24'
o["FINAL_freeze_immutable"] = f'{sum(sha(REPO / k) == v for k, v in man["immutable_source_witnesses"].items())}/85'
o["FINAL_identity_sha_unchanged"] = sha(C / "reviewer_identity_turn2.json") == "bd7508e9afdb9b62ad131982de1eb52882acad8806b0c2fe5fa59b20bc6da78f"
refs = {"docs/implementation/runtime/KB514G_stopped_manifest.json": "f62fe6d4619fb5f6916a7f3a97716839bb31daea5c16fd63340aab186902e22a", "docs/implementation/runtime/KB514G_resume_publish_grant.json": "8ea2fb0b81f4a76346d0e85ad1c82ee20c4452f3102b2a0f747960ca874469d5", "docs/implementation/KB514G/execution_report.json": "e6b19d0abbed018e623098e26c658810dba12b059903e0f0974a9f82d5d96f69"}
o["FINAL_ref_sha_match"] = {pathlib.Path(k).name: sha(REPO / k) == v for k, v in refs.items()}
# one GET: dataset state unchanged after the 6 retrieval POSTs
import commerce_knowledge_release as legacy
rf = legacy.make_client()
for m in ("post", "put", "patch", "delete"):
    setattr(rf, m, (lambda mm: (lambda *a, **k: (_ for _ in ()).throw(RuntimeError(f"guard {mm}"))))(m))
sets = legacy.list_datasets_public(rf); ds = {d["name"]: d for d in sets}
o["FINAL_rf_get_dataset_state"] = {"target": {"docs": ds["commerce_kb_514_commerce-kb-514-v1"]["document_count"], "chunks": ds["commerce_kb_514_commerce-kb-514-v1"]["chunk_count"]}, "old_kb": {"docs": ds["commerce_m5_knowledge_v1"]["document_count"], "chunks": ds["commerce_m5_knowledge_v1"]["chunk_count"]},
    "m4": {"docs": ds["m4_review_corpus_v1"]["document_count"], "chunks": ds["m4_review_corpus_v1"]["chunk_count"]}, "dataset_count": len(sets), "GET": 1, "POST": 0}
o["FINAL_dataset_state_unchanged"] = o["FINAL_rf_get_dataset_state"]["target"] == {"docs": 53, "chunks": 53} and len(sets) == 7
o["files_in_C"] = sorted(str(p.relative_to(C)).replace("\\", "/") for p in C.rglob("*") if p.is_file())
o["review_json_sha256"] = sha(C / "review.json"); o["review_md_sha256"] = sha(C / "review.md"); o["at_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
(OUT / "final_validation.json").write_text(json.dumps(o, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(o, ensure_ascii=False, indent=1))
