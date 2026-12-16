# -*- coding: utf-8 -*-
"""KB514G-review-1 (independent Pro substitute, turn 2): freeze + journal-prefix + namespace/promoted/candidate binding verification.
READ-ONLY on E; writes only under the reviewer's C directory."""
import datetime, hashlib, json, pathlib
REPO = pathlib.Path(r"E:\python\code\MultiAgent")
C = pathlib.Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\kb514g_pro_review_v1"); OUT = C / "out"; OUT.mkdir(parents=True, exist_ok=True)
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
NS = REPO / "knowledge/generated/commerce_kb_514"; B = NS / "bundles/commerce-kb-514-v1"
R = {"record_type": "kb514g_review_freeze_check", "review_id": "KB514G-review-1", "reviewer_session": "session-5acea025-f364-45a7-a811-3fa812d4afc4", "actual_turn": 2,
     "observed_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
REF = {"docs/implementation/runtime/KB514G_stopped_manifest.json": "f62fe6d4619fb5f6916a7f3a97716839bb31daea5c16fd63340aab186902e22a",
       "docs/implementation/runtime/KB514G_resume_publish_grant.json": "8ea2fb0b81f4a76346d0e85ad1c82ee20c4452f3102b2a0f747960ca874469d5",
       "docs/implementation/KB514G/execution_report.json": "e6b19d0abbed018e623098e26c658810dba12b059903e0f0974a9f82d5d96f69"}
R["reference_files"] = [{"path": str(REPO / k), "expected": v, "actual": sha(REPO / k), "match": sha(REPO / k) == v} for k, v in REF.items()]
man = json.loads((REPO / "docs/implementation/runtime/KB514G_stopped_manifest.json").read_text(encoding="utf-8"))
grant = json.loads((REPO / "docs/implementation/runtime/KB514G_resume_publish_grant.json").read_text(encoding="utf-8"))
rep = json.loads((REPO / "docs/implementation/KB514G/execution_report.json").read_text(encoding="utf-8"))
ev = json.loads((REPO / "docs/implementation/KB514G/evidence_manifest.json").read_text(encoding="utf-8"))
def check_map(m):
    rows = [{"rel": k, "expected": v, "actual": sha(REPO / k) if (REPO / k).exists() else None, "match": (REPO / k).exists() and sha(REPO / k) == v} for k, v in m.items()]
    return {"count": len(rows), "matched": sum(r["match"] for r in rows), "drifted": [r["rel"] for r in rows if not r["match"]], "rows": rows}
R["manifest_header"] = {k: man[k] for k in ("stage", "producer_session", "producer_actual_closed_turn", "report_sha256", "grant_sha256", "journal_prefix_preserved", "default_activation", "local_release_approved", "knowledge_published_author_reported")}
R["manifest_files_24"] = check_map(man["files"])
R["immutable_85"] = check_map(man["immutable_source_witnesses"])
R["immutable_grant_vs_manifest"] = {"grant_count": len(grant["immutable_source_witnesses"]), "manifest_count": len(man["immutable_source_witnesses"]), "identical": grant["immutable_source_witnesses"] == man["immutable_source_witnesses"]}
# journal archive / substitution binding
sub = man["historical_live_file_substitutions"]["knowledge/generated/commerce_kb_514/release/journal.jsonl"]
gsub = grant["historical_live_file_substitutions"]["knowledge/generated/commerce_kb_514/release/journal.jsonl"]
arch = (REPO / sub["archive_path"]).read_bytes(); cur_j = (NS / "release/journal.jsonl").read_bytes()
lines = cur_j.split(b"\n"); lines_nl = [l for l in lines if l]
jl = [json.loads(l) for l in lines_nl]
R["journal_substitution_binding"] = {"manifest_sub": sub, "grant_sub_identical_to_manifest": gsub == sub, "grant_required_prefix_sha256": grant["required_journal_prefix_sha256"],
    "archive_sha_actual": hashlib.sha256(arch).hexdigest(), "archive_sha_matches_old_and_archive_field": hashlib.sha256(arch).hexdigest() == sub["old_sha256"] == sub["archive_sha256"] == grant["required_journal_prefix_sha256"],
    "current_journal_sha256": hashlib.sha256(cur_j).hexdigest(), "current_matches_manifest_file_sha": hashlib.sha256(cur_j).hexdigest() == man["files"]["knowledge/generated/commerce_kb_514/release/journal.jsonl"],
    "current_bytes": len(cur_j), "archive_bytes": len(arch), "archive_is_byte_prefix_of_current": cur_j[:len(arch)] == arch, "first_line_bytes_equal_archive_first_line": lines_nl[0] + b"\n" == arch,
    "line_count": len(jl), "ends_with_lf": cur_j.endswith(b"\n"),
    "lines": [{k: j.get(k) for k in ("seq", "action", "at", "dataset_id", "kb_version", "state", "gate", "content_binding_sha256", "manifest_sha256", "entry_count") if k in j} for j in jl],
    "actions": [j.get("action") for j in jl], "seqs": [j.get("seq") for j in jl]}
sbm = json.loads((REPO / "docs/implementation/runtime/KB514G_source_before/manifest.json").read_text(encoding="utf-8"))
R["source_before_manifest"] = sbm
# evidence manifest entries (sha+bytes)
rows = []
for sec in ("inputs", "author_evidence", "product_written_release_files", "product_written_promoted_files"):
    for e in ev[sec]:
        p = REPO / e["path"]; rows.append({"section": sec, "path": e["path"], "match": sha(p) == e["sha256"], "bytes_match": p.stat().st_size == e["bytes"]})
R["evidence_manifest_entries"] = {"count": len(rows), "matched": sum(r["match"] and r["bytes_match"] for r in rows), "rows": rows}
rows = [{"path": e["path"], "match": sha(REPO / e["path"]) == e["sha256"], "bytes_match": (REPO / e["path"]).stat().st_size == e["bytes"]} for e in rep["evidence_files"]]
R["report_evidence_files"] = {"count": len(rows), "matched": sum(r["match"] and r["bytes_match"] for r in rows)}
# candidate (immutable) vs promoted (new) vs releases/0001
cand_m = json.loads((B / "candidate/entry_manifest.json").read_bytes()); prom_m = json.loads((B / "entry_manifest.json").read_bytes())
rel_m = json.loads((B / "releases/0001__83ec4d1f.entry_manifest.json").read_bytes())
cand_e = (B / "candidate/entries.json").read_bytes(); prom_e = (B / "entries.json").read_bytes(); rel_e = (B / "releases/0001__83ec4d1f.entries.json").read_bytes()
cand_c = (B / "candidate/chunks.json").read_bytes(); prom_c = (B / "chunks.json").read_bytes(); rel_c = (B / "releases/0001__83ec4d1f.chunks.json").read_bytes()
entries = json.loads(prom_e); chunks = json.loads(prom_c)
R["candidate_vs_promoted"] = {
    "candidate_manifest": {"sha256": sha(B / "candidate/entry_manifest.json"), "released": cand_m.get("released"), "dataset_id": cand_m.get("dataset_id"), "publish_ready": cand_m.get("publish_ready"), "approval_id": cand_m.get("approval_id"), "entry_count": cand_m.get("entry_count"), "equals_grant_witness": sha(B / "candidate/entry_manifest.json") == grant["immutable_source_witnesses"]["knowledge/generated/commerce_kb_514/bundles/commerce-kb-514-v1/candidate/entry_manifest.json"]},
    "promoted_manifest": {"sha256": sha(B / "entry_manifest.json"), "released": prom_m.get("released"), "dataset_id": prom_m.get("dataset_id"), "release_seq": prom_m.get("release_seq"), "publish_ready": prom_m.get("publish_ready"), "approval_id": prom_m.get("approval_id"), "entry_count": prom_m.get("entry_count"), "keys": sorted(prom_m.keys())},
    "releases_0001_manifest_sha256": sha(B / "releases/0001__83ec4d1f.entry_manifest.json"),
    "promoted_manifest_equals_releases_0001": (B / "entry_manifest.json").read_bytes() == (B / "releases/0001__83ec4d1f.entry_manifest.json").read_bytes(),
    "promoted_manifest_filename_hash_prefix_match": prom_m is not None and sha(B / "entry_manifest.json").startswith("83ec4d1f"),
    "promoted_entries_bytes_equal_candidate": prom_e == cand_e, "releases_entries_equal_promoted": rel_e == prom_e, "promoted_chunks_bytes_equal_candidate": prom_c == cand_c, "releases_chunks_equal_promoted": rel_c == prom_c,
    "entries_sha256": hashlib.sha256(prom_e).hexdigest(), "chunks_sha256": hashlib.sha256(prom_c).hexdigest(),
    "entries_count": len(entries) if isinstance(entries, list) else len(entries.get("entries", [])), "chunks_count": len(chunks) if isinstance(chunks, list) else len(chunks.get("chunks", [])),
    "promoted_vs_candidate_manifest_diff_keys": sorted(k for k in set(cand_m) | set(prom_m) if cand_m.get(k) != prom_m.get(k))}
# current / gate / staging / approval
cur = json.loads((NS / "release/current.json").read_bytes()); gate = json.loads((NS / "release/gate.json").read_bytes()); stg = json.loads((NS / "release/staging/commerce-kb-514-v1/state.json").read_bytes())
appr = json.loads((NS / "approvals/commerce-kb-514-v1/aa057a638ecd0f3b.approval.json").read_bytes())
bind = cur.get("bindings", {})
R["current_gate_staging"] = {
    "current": {k: cur.get(k) for k in ("state", "gate", "release_seq", "dataset_id", "manifest_sha256", "approval_id", "entry_count", "rolled_back_from_seq", "kb_version", "released_at", "at")},
    "current_keys": sorted(cur.keys()), "bindings_count": len(bind),
    "bindings_doc_ids_unique": len({b.get("doc_id") for b in bind.values()}) == len(bind), "bindings_chunk_ids_unique": len({b.get("chunk_id") for b in bind.values()}) == len(bind), "bindings_doc_names_unique": len({b.get("doc_name") for b in bind.values()}) == len(bind),
    "bindings_entry_ids_equal_manifest_entries": set(bind) == {e["entry_id"] for e in (entries if isinstance(entries, list) else entries.get("entries", []))},
    "gate": gate, "staging_keys": sorted(stg.keys()) if isinstance(stg, dict) else type(stg).__name__, "approval_keys": sorted(appr.keys()),
    "approval": {k: appr.get(k) for k in ("approval_id", "manifest_sha256", "candidate_manifest_sha256", "kb_version", "entry_count", "approved_by", "state") if k in appr},
    "current_manifest_sha_full_equals_promoted_file_sha": cur.get("manifest_sha256") == sha(B / "entry_manifest.json"),
    "gate_bound_manifest_equals_promoted_file_sha": gate.get("bound_manifest_sha256") == sha(B / "entry_manifest.json"),
    "current_dataset_equals_grant_target": cur.get("dataset_id") == grant["target_dataset_id"], "promoted_dataset_equals_grant_target": prom_m.get("dataset_id") == grant["target_dataset_id"]}
R["all_pass"] = (all(r["match"] for r in R["reference_files"]) and R["manifest_files_24"]["matched"] == 24 and R["immutable_85"]["matched"] == 85 and R["immutable_grant_vs_manifest"]["identical"]
    and R["journal_substitution_binding"]["archive_sha_matches_old_and_archive_field"] and R["journal_substitution_binding"]["archive_is_byte_prefix_of_current"] and R["journal_substitution_binding"]["line_count"] == 4
    and R["evidence_manifest_entries"]["matched"] == 24 and R["report_evidence_files"]["matched"] == 10
    and R["candidate_vs_promoted"]["candidate_manifest"]["released"] is False and R["candidate_vs_promoted"]["candidate_manifest"]["dataset_id"] is None and R["candidate_vs_promoted"]["candidate_manifest"]["equals_grant_witness"]
    and R["candidate_vs_promoted"]["promoted_manifest"]["released"] is True and R["candidate_vs_promoted"]["promoted_manifest_equals_releases_0001"] and R["candidate_vs_promoted"]["promoted_entries_bytes_equal_candidate"] and R["candidate_vs_promoted"]["promoted_chunks_bytes_equal_candidate"]
    and R["current_gate_staging"]["current_manifest_sha_full_equals_promoted_file_sha"] and R["current_gate_staging"]["gate_bound_manifest_equals_promoted_file_sha"] and R["current_gate_staging"]["bindings_count"] == 53
    and R["current_gate_staging"]["bindings_doc_ids_unique"] and R["current_gate_staging"]["bindings_chunk_ids_unique"] and R["current_gate_staging"]["bindings_doc_names_unique"])
(OUT / "freeze_check.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({k: R[k] for k in ("manifest_files_24", "immutable_85", "immutable_grant_vs_manifest", "journal_substitution_binding", "source_before_manifest", "evidence_manifest_entries", "report_evidence_files", "candidate_vs_promoted", "current_gate_staging", "all_pass")}, ensure_ascii=False, indent=1, default=str)[:9000])
