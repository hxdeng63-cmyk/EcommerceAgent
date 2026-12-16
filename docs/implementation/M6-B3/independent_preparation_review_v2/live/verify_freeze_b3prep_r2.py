# -*- coding: utf-8 -*-
"""M6-B3 preparation review-2 freeze verification (reviewer session-cc8eb927-dd3c-4f36-b519-df74dcfee266, actual_turn=6).
Programmatic per-entry SHA256: r2 stopped manifest (files / immutable / external / source_hashes), the r1 FAIL review + its 153 fingerprints
(byte-identical now; only the 13 authorised r2 sources may differ and their r1 bytes must be archived), the r1 corpus artifacts
(reused byte-identically), the pinned root trust policy, the r1 root disposition, root observations r2, residual incident paths,
candidate tree exactness (24 files, no extras, no __pycache__). Read-only on E:. Deterministic result JSON."""
from __future__ import annotations

import hashlib
import json
import os
import sys

ROOT = r"E:\python\code\MultiAgent"
LIVE = os.path.join(ROOT, "Temp", "mc_root", "M6_B3_preparation_review2_live")
EXP = {"scope": "a8bb103dbcd36d042e8400f3e4c65e4930b11f44869f91ad5c3854b6639047f2", "manifest": "2de5fafaa3afb06640ccb2222551e41a0c8acf43ef4ac58eff039c2cc8f6295c",
       "report": "5154f91a3ead006297801fdd396d2428b9e53ba5ba915f684a77c70c06b1d2f2", "trust": "468d2409e56878a8d4111898457313dbb3803e566c97f6df7447aa8aac7ce483",
       "r1_review": "d9f51a1447c9b87527c5552c12c4ceee80a4774c228c8abb2dfdf80f34bb6293", "r1_scope": "bb2cd1b3c5a19bb45ff78cb998837367814bb47482f97072dbb4ac18f193f163",
       "r1_manifest": "2e9684021dcc2f3989657c0c0eef95499ea7465b9d101210a58c7a724c857987", "r1_disposition": "c62a6c307d020a927b98308230e66799685b4e67b729d9ab3083ebd1b8afceff"}
R1_CORPUS = {"docs/implementation/M6-B3/preparation/corpus/corpus_manifest.json": "fb536298fe8a0cca71d31ce49a5a64f92b2d32cc03774ee5137fc699ccb1a89f",   # file bytes (pinned identically by the r1 and r2 manifests)
             "docs/implementation/M6-B3/preparation/corpus/accepted_keys.txt": "7979c295b5fc0faa4f73dc9238a3a82c41c5bbf9f270e73d8e2f3ec887fb163d",
             "docs/implementation/M6-B3/preparation/corpus/sanitized_reviews.jsonl": "bf6177979f927322ddaac9412d327992807826b72a746f069dd716273283598f"}
R1_CORPUS_INNER = {"manifest_sha256_field": "917e43535634ef063bbeadd24997d3639249b97c6302aacfe37dc4f19ff0c17b", "corpus_version": "8da92c5398564fcfc6044ae0f122374c0b9da9ca5e4180cc03acd714f463389e"}


def sha_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for ch in iter(lambda: fh.read(1 << 20), b""):
            h.update(ch)
    return h.hexdigest()


def jload(p):
    with open(p, "r", encoding="utf-8") as fh:
        return json.load(fh)


def resolve(rel):
    return rel if os.path.isabs(rel) else os.path.join(ROOT, *rel.split("/"))


def vmap(mapping, skip=()):
    m, miss, bad = 0, [], []
    for rel, exp in mapping.items():
        if rel in skip:
            continue
        p = resolve(rel)
        if not os.path.isfile(p):
            miss.append(rel); continue
        a = sha_file(p)
        if a == exp.lower():
            m += 1
        else:
            bad.append({"path": rel, "expected": exp, "actual": a})
    n = len(mapping) - sum(1 for k in mapping if k in skip)
    return {"total": n, "match": m, "missing": miss, "mismatch": bad, "all_match": m == n}


def main():
    if __name__ != "__main__":
        return 0
    out = {"reviewer_session": "session-cc8eb927-dd3c-4f36-b519-df74dcfee266", "actual_turn": 6, "stage": "M6-B3", "phase": "preparation", "revision": 2}
    man = jload(resolve("docs/implementation/runtime/M6-B3_preparation_stopped_manifest_r2.json"))
    scope = jload(resolve("docs/implementation/runtime/M6-B3_preparation_revision2_scope_and_ownership.json"))
    rep = jload(resolve("docs/implementation/M6-B3/preparation_r2/execution_report.json"))
    r1man = jload(resolve("docs/implementation/runtime/M6-B3_preparation_stopped_manifest_r1.json"))
    r1rev = jload(resolve("docs/implementation/M6-B3/independent_preparation_review_v1/review.json"))
    trust = jload(resolve("docs/implementation/runtime/M6-B3_preparation_trust_policy_r2.json"))
    out["authority_sha_ok"] = {"scope": sha_file(resolve("docs/implementation/runtime/M6-B3_preparation_revision2_scope_and_ownership.json")) == EXP["scope"], "manifest": sha_file(resolve("docs/implementation/runtime/M6-B3_preparation_stopped_manifest_r2.json")) == EXP["manifest"],
                              "report": sha_file(resolve("docs/implementation/M6-B3/preparation_r2/execution_report.json")) == EXP["report"], "trust_policy": sha_file(resolve("docs/implementation/runtime/M6-B3_preparation_trust_policy_r2.json")) == EXP["trust"],
                              "r1_review": sha_file(resolve("docs/implementation/M6-B3/independent_preparation_review_v1/review.json")) == EXP["r1_review"], "r1_scope": sha_file(resolve("docs/implementation/runtime/M6-B3_preparation_scope_and_ownership.json")) == EXP["r1_scope"],
                              "r1_manifest": sha_file(resolve("docs/implementation/runtime/M6-B3_preparation_stopped_manifest_r1.json")) == EXP["r1_manifest"], "r1_root_disposition": sha_file(resolve("docs/implementation/runtime/M6-B3_preparation_review1_root_disposition.json")) == EXP["r1_disposition"]}
    out["identity"] = {"producer_session": man["producer_session"], "producer_closed_turn": man["producer_actual_closed_turn"], "scope_producer_turn": scope["producer_expected_actual_turn"], "scope_reviewer": scope["reviewer_session"], "scope_reviewer_turn": scope["reviewer_expected_actual_turn"],
                       "phase": man["phase"], "revision": man["revision"], "manifest_scope_sha_ok": man["scope_sha256"] == EXP["scope"], "manifest_report_sha_ok": man["report_sha256"] == EXP["report"],
                       "scope_pins": {"previous_scope_ok": scope["previous_scope_sha256"] == EXP["r1_scope"], "failed_review_ok": scope["failed_review_sha256"] == EXP["r1_review"], "root_disposition_ok": scope["root_disposition_sha256"] == EXP["r1_disposition"], "trusted_root_policy_ok": scope["trusted_root_policy_sha256"] == EXP["trust"]},
                       "flags_manifest": {k: man[k] for k in ("execution_approved", "metadata_applied", "ragflow_published", "full_b3_complete", "default_integration", "default_activation", "local_release_approved", "full_project_complete")},
                       "flags_scope": {k: scope[k] for k in ("execution_approved", "metadata_execution_approved", "ragflow_execution_approved", "default_integration", "default_activation", "local_release_approved", "full_project_complete")},
                       "flags_report": {k: rep[k] for k in ("execution_approved", "metadata_execution_approved", "ragflow_execution_approved", "metadata_applied", "ragflow_published", "full_b3_complete", "default_integration", "default_activation", "local_release_approved", "full_project_complete", "stopped_writing", "self_approved")}}
    out["trust_policy"] = {"issuer": trust.get("issuer"), "schema": trust.get("schema"), "n_approved_release_authorities": len(trust.get("approved_release_authorities", [])), "n_approved_execution_grants": len(trust.get("approved_execution_grants", [])),
                           "production_fixture_trust_allowed": trust.get("production_fixture_trust_allowed"), "n_legacy_nonexpiring": len(trust.get("legacy_nonexpiring_authorities", [])), "in_manifest_files": "docs/implementation/runtime/M6-B3_preparation_trust_policy_r2.json" in man["files"], "in_immutable": "docs/implementation/runtime/M6-B3_preparation_trust_policy_r2.json" in man["immutable_source_witnesses"]}
    out["files"] = vmap(man["files"]); out["immutable"] = vmap(man["immutable_source_witnesses"]); out["external"] = vmap(man["protected_external_source_witnesses"]); out["source_hashes"] = vmap(man["source_hashes"])
    out["scope_manifest_immutable_identical"] = scope["immutable_source_witnesses"] == man["immutable_source_witnesses"]
    out["scope_manifest_external_identical"] = scope["protected_external_source_witnesses"] == man["protected_external_source_witnesses"]
    auth = set(scope["allowed_existing_files"]) | set(scope["new_files"])
    out["authorized_set_exact"] = {"n_allowed_existing": len(scope["allowed_existing_files"]), "n_new": len(scope["new_files"]), "source_hashes_keys_equal_authorized": sorted(man["source_hashes"]) == sorted(auth), "n_candidate_total_r1_plus_r2": len(set(r1man["source_hashes"]) | auth)}
    cand = "docs/implementation/M6-B3/candidate_source"
    found = sorted(os.path.relpath(os.path.join(dp, f), ROOT).replace("\\", "/") for dp, dn, fn in os.walk(resolve(cand)) for f in fn)
    out["candidate_tree"] = {"n_found": len(found), "equals_r1_22_plus_r2_2": found == sorted(set(r1man["source_hashes"]) | auth), "extra": sorted(set(found) - set(r1man["source_hashes"]) - auth), "missing": sorted((set(r1man["source_hashes"]) | auth) - set(found)),
                             "pycache_dirs": sorted(os.path.relpath(os.path.join(dp, d), ROOT).replace("\\", "/") for dp, dn, fn in os.walk(resolve(cand)) for d in dn if d == "__pycache__")}
    dirs_ok = tuple(scope["allowed_output_dirs"])
    out["files_outside_scope"] = [f for f in man["files"] if f not in set(r1man["source_hashes"]) and f not in auth and not any(f.startswith(d + "/") for d in dirs_ok)
                                  and f not in ("docs/implementation/runtime/M6-B3_preparation_revision2_scope_and_ownership.json", "docs/implementation/runtime/M6-B3_preparation_trust_policy_r2.json",
                                                "docs/implementation/runtime/M6-B3_preparation_revision2_root_observations.json", "docs/implementation/runtime/M6-B3_preparation_review1_root_disposition.json")
                                  and not f.startswith("docs/implementation/M6-B3/independent_preparation_review_v1/") and not f.startswith("docs/implementation/M6-B3/preparation/") and not f.startswith("docs/implementation/runtime/M6-B3_preparation_revision2_source/")
                                  and not f.startswith("Temp/kb514_author/M6-B3/preparation/") and not f.startswith("Temp/kb514_author/M6-B3/preparation_r2/")]
    out["r2_output_roots"] = sorted({f.rsplit("/", 1)[0] for f in man["files"] if f.startswith(("docs/implementation/M6-B3/preparation_r2", "Temp/kb514_author/M6-B3/preparation_r2"))})
    # r1 FAIL review + fingerprints: everything except the 13 authorised r2 sources must be byte-identical
    fps = r1rev["fingerprints"]; fp_bad = []
    for f in fps:
        p = resolve(f["path"]); cur = sha_file(p) if os.path.isfile(p) else None
        if cur != f["sha256"]:
            fp_bad.append({"path": f["path"], "r1": f["sha256"], "now": cur})
    changed_ok = {c["path"] for c in fp_bad} <= auth
    out["r1_fingerprints_153"] = {"n": len(fps), "match": len(fps) - len(fp_bad), "changed": sorted(c["path"] for c in fp_bad), "changed_subset_of_authorised_r2_sources": changed_ok,
                                  "covered_by_r2_immutable": sum(1 for f in fps if f["path"] in man["immutable_source_witnesses"])}
    out["r1_review_adopted_files"] = {f: sha_file(resolve("docs/implementation/M6-B3/independent_preparation_review_v1/" + f)) for f in sorted(os.listdir(resolve("docs/implementation/M6-B3/independent_preparation_review_v1"))) if os.path.isfile(resolve("docs/implementation/M6-B3/independent_preparation_review_v1/" + f))}
    out["r1_review_adopted_pinned_in_immutable"] = {"docs/implementation/M6-B3/independent_preparation_review_v1/" + k: man["immutable_source_witnesses"].get("docs/implementation/M6-B3/independent_preparation_review_v1/" + k) == v for k, v in out["r1_review_adopted_files"].items()}
    out["r1_live_copies"] = (lambda d, my: {"n": len(d), "all_byte_identical_to_reviewer_live_originals": all(os.path.isfile(resolve(my + f)) and sha_file(resolve(my + f)) == sha_file(resolve("docs/implementation/M6-B3/independent_preparation_review_v1/live/" + f)) for f in d)} if os.path.isdir(resolve("docs/implementation/M6-B3/independent_preparation_review_v1/live")) else {"n": 0})(
        sorted(f for f in os.listdir(resolve("docs/implementation/M6-B3/independent_preparation_review_v1/live")) if os.path.isfile(resolve("docs/implementation/M6-B3/independent_preparation_review_v1/live/" + f))) if os.path.isdir(resolve("docs/implementation/M6-B3/independent_preparation_review_v1/live")) else [], "Temp/mc_root/M6_B3_preparation_review1_live/")
    out["r1_corpus_artifacts_unchanged"] = {k: sha_file(resolve(k)) == v for k, v in R1_CORPUS.items()}
    _cm = jload(resolve("docs/implementation/M6-B3/preparation/corpus/corpus_manifest.json"))
    out["r1_corpus_identity_fields_unchanged"] = {"manifest_sha256_field": _cm["manifest_sha256"] == R1_CORPUS_INNER["manifest_sha256_field"], "corpus_version": _cm["corpus_version"] == R1_CORPUS_INNER["corpus_version"], "n_accepted": _cm["n_accepted"] == 42687, "pinned_identically_by_r1_and_r2": r1man["files"].get("docs/implementation/M6-B3/preparation/corpus/corpus_manifest.json") == man["immutable_source_witnesses"].get("docs/implementation/M6-B3/preparation/corpus/corpus_manifest.json")}
    out["r1_manifest_files_minus_r2_sources"] = vmap(r1man["files"], skip=auth)
    out["r1_immutable_vs_now"] = vmap(r1man["immutable_source_witnesses"], skip=auth)
    # source evolution archive: r1 bytes of the 11 evolved sources
    arch = jload(resolve(scope["source_evolution_archive"])); ent = arch.get("files", {})
    out["source_archive"] = {"manifest": scope["source_evolution_archive"], "n_entries": len(ent), "entries": {}}
    for k in scope["allowed_existing_files"]:
        e = ent.get(k) if isinstance(ent.get(k), dict) else None
        ap = (e or {}).get("archive")
        out["source_archive"]["entries"][k] = {"sha_equals_r1_stopped": (e or {}).get("sha256") == r1man["source_hashes"].get(k), "archive": ap, "archive_bytes_equal_r1": bool(ap) and os.path.isfile(resolve(ap)) and sha_file(resolve(ap)) == r1man["source_hashes"].get(k)}
    out["evolved_now_r2_sha"] = {k: sha_file(resolve(k)) == man["source_hashes"][k] for k in scope["allowed_existing_files"]}
    out["residuals"] = {"candidate_source/services/m6_release_v2.py": os.path.exists(resolve("docs/implementation/M6-B3/candidate_source/services/m6_release_v2.py")), "knowledge/generated/m4/release/x": os.path.exists(resolve("knowledge/generated/m4/release/x")),
                        "candidate __pycache__": len(out["candidate_tree"]["pycache_dirs"]) > 0, "output/unified/execution_plan.json": os.path.exists(resolve("output/unified/execution_plan.json"))}
    out["root_observations_r2_pinned"] = "docs/implementation/runtime/M6-B3_preparation_revision2_root_observations.json" in man["files"]
    ok = (all(out["authority_sha_ok"].values()) and all(out["identity"]["scope_pins"].values()) and all(out[k]["all_match"] for k in ("files", "immutable", "external", "source_hashes", "r1_manifest_files_minus_r2_sources", "r1_immutable_vs_now"))
          and out["scope_manifest_immutable_identical"] and out["scope_manifest_external_identical"] and out["authorized_set_exact"]["source_hashes_keys_equal_authorized"] and out["candidate_tree"]["equals_r1_22_plus_r2_2"] and not out["candidate_tree"]["pycache_dirs"]
          and not out["files_outside_scope"] and out["r1_fingerprints_153"]["changed_subset_of_authorised_r2_sources"] and all(out["r1_review_adopted_pinned_in_immutable"].values()) and all(out["r1_corpus_artifacts_unchanged"].values()) and all(out["r1_corpus_identity_fields_unchanged"].values())
          and all(v["archive_bytes_equal_r1"] and v["sha_equals_r1_stopped"] for v in out["source_archive"]["entries"].values()) and all(out["evolved_now_r2_sha"].values()) and not any(out["residuals"].values())
          and out["trust_policy"]["n_approved_release_authorities"] == 0 and out["trust_policy"]["n_approved_execution_grants"] == 0 and out["trust_policy"]["production_fixture_trust_allowed"] is False and out["trust_policy"]["n_legacy_nonexpiring"] == 0 and out["root_observations_r2_pinned"])
    out["all_ok"] = ok
    with open(os.path.join(LIVE, "freeze_verify_b3prep_r2.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(out, fh, indent=1, ensure_ascii=False)
    print(json.dumps({k: v for k, v in out.items() if k not in ("r1_review_adopted_files", "identity")}, ensure_ascii=False, indent=1, default=str)[:6500])
    return 0


if __name__ == "__main__":
    sys.exit(main())
