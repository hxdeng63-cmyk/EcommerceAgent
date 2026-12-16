# -*- coding: utf-8 -*-
"""M6-B3 execution_implementation review-1 freeze verification (reviewer session-cc8eb927-dd3c-4f36-b519-df74dcfee266, actual_turn=7).
Programmatic per-entry SHA256: r3 stopped manifest (files / immutable 2740 / external 33 / source_hashes 18), scope pins (previous scope,
preparation review v2, root disposition, source archive, trusted anchor), the root trust anchor bytes, the prior r2 review + its 107 fingerprints
(byte-identical now except the authorised r3 sources), candidate tree exactness (29 files, no extras, no __pycache__), residual paths,
r1/r2 corpus artifacts unchanged, addendum witnesses. Read-only on E:. Deterministic result JSON."""
from __future__ import annotations

import hashlib
import json
import os
import sys

ROOT = r"E:\python\code\MultiAgent"
LIVE = os.path.join(ROOT, "Temp", "mc_root", "M6_B3_execution_implementation_review1_live")
EXP = {"scope": "52c7810619f10f9fc93ed5954bfc45e3b7ee52192729883eb0e79f9b29cb000f", "addendum": "53d492a0cfac905baa2ecf4373dfa30eee0018a346e93b75ae4c2c06cec8a543",
       "manifest": "aae1640741f920b954713d4c5f070f3e040b19f3c0a5452f0649a1afac039824", "report": "cf624d2b67a72e5f70c72e2acfd1ba4ba1fe1a24258ef09701c1459d5bc8a59d",
       "anchor": "d857252eef3b2140f70718e50c3fae96556c79da5872b0ab4d76f58cb6a45dfb", "r2_review": "8c2d7e33feef76c2926c8861b1017aaf9a6360b7ef494d7efc09b6f85fda87b5",
       "r2_scope": "a8bb103dbcd36d042e8400f3e4c65e4930b11f44869f91ad5c3854b6639047f2", "r2_disposition": "dacfdad744e3f39110527236458f03ddbe34fb2e3a6e80af45720e219071567d",
       "r2_manifest": "2de5fafaa3afb06640ccb2222551e41a0c8acf43ef4ac58eff039c2cc8f6295c", "r1_review": "d9f51a1447c9b87527c5552c12c4ceee80a4774c228c8abb2dfdf80f34bb6293", "r2_trust_policy": "468d2409e56878a8d4111898457313dbb3803e566c97f6df7447aa8aac7ce483"}
R1_CORPUS = {"docs/implementation/M6-B3/preparation/corpus/corpus_manifest.json": "fb536298fe8a0cca71d31ce49a5a64f92b2d32cc03774ee5137fc699ccb1a89f",
             "docs/implementation/M6-B3/preparation/corpus/accepted_keys.txt": "7979c295b5fc0faa4f73dc9238a3a82c41c5bbf9f270e73d8e2f3ec887fb163d",
             "docs/implementation/M6-B3/preparation/corpus/sanitized_reviews.jsonl": "bf6177979f927322ddaac9412d327992807826b72a746f069dd716273283598f"}
UNTOUCHED = {"docs/implementation/M6-B3/candidate_source/services/m6_corpus_v2.py": None, "docs/implementation/M6-B3/candidate_source/tests/test_m6_review_corpus_v2.py": None, "scripts/data_collection/m4_corpus_common.py": "3a8358a828db92ca33e49c75146f3a28e54df58c158d165dcea7b62d355cd3af", "scripts/data_collection/02_reviews.py": "afefdd261ebee0eb3249c4f076eb369b1739118573028e63927fe4e6d079f06f"}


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
    out = {"reviewer_session": "session-cc8eb927-dd3c-4f36-b519-df74dcfee266", "actual_turn": 7, "stage": "M6-B3", "phase": "execution_implementation", "revision": 3}
    man = jload(resolve("docs/implementation/runtime/M6-B3_execution_implementation_stopped_manifest_r3.json"))
    scope = jload(resolve("docs/implementation/runtime/M6-B3_execution_implementation_scope_and_ownership.json"))
    add = jload(resolve("docs/implementation/runtime/M6-B3_execution_implementation_source_addendum.json"))
    rep = jload(resolve("docs/implementation/M6-B3/execution_implementation/execution_report.json"))
    r2man = jload(resolve("docs/implementation/runtime/M6-B3_preparation_stopped_manifest_r2.json"))
    r2rev = jload(resolve("docs/implementation/M6-B3/independent_preparation_review_v2/review.json"))
    anchor = jload(resolve("docs/implementation/runtime/M6-B3_ROOT_TRUST_ANCHOR.json"))
    out["authority_sha_ok"] = {"scope": sha_file(resolve("docs/implementation/runtime/M6-B3_execution_implementation_scope_and_ownership.json")) == EXP["scope"], "addendum": sha_file(resolve("docs/implementation/runtime/M6-B3_execution_implementation_source_addendum.json")) == EXP["addendum"],
                              "manifest": sha_file(resolve("docs/implementation/runtime/M6-B3_execution_implementation_stopped_manifest_r3.json")) == EXP["manifest"], "report": sha_file(resolve("docs/implementation/M6-B3/execution_implementation/execution_report.json")) == EXP["report"],
                              "anchor": sha_file(resolve("docs/implementation/runtime/M6-B3_ROOT_TRUST_ANCHOR.json")) == EXP["anchor"], "r2_review": sha_file(resolve("docs/implementation/M6-B3/independent_preparation_review_v2/review.json")) == EXP["r2_review"],
                              "r2_scope": sha_file(resolve("docs/implementation/runtime/M6-B3_preparation_revision2_scope_and_ownership.json")) == EXP["r2_scope"], "r2_disposition": sha_file(resolve("docs/implementation/runtime/M6-B3_preparation_review2_root_disposition.json")) == EXP["r2_disposition"],
                              "r2_manifest": sha_file(resolve("docs/implementation/runtime/M6-B3_preparation_stopped_manifest_r2.json")) == EXP["r2_manifest"], "r1_review": sha_file(resolve("docs/implementation/M6-B3/independent_preparation_review_v1/review.json")) == EXP["r1_review"],
                              "r2_trust_policy": sha_file(resolve("docs/implementation/runtime/M6-B3_preparation_trust_policy_r2.json")) == EXP["r2_trust_policy"]}
    out["identity"] = {"producer_session": man["producer_session"], "producer_closed_turn": man["producer_actual_closed_turn"], "scope_producer_turn": scope["producer_expected_actual_turn"], "scope_reviewer": scope["reviewer_session"], "scope_reviewer_turn": scope["reviewer_expected_actual_turn"],
                       "phase": man["phase"], "revision": man["revision"], "manifest_scope_sha_ok": man["scope_sha256"] == EXP["scope"], "manifest_addendum_sha_ok": man["source_addendum_sha256"] == EXP["addendum"], "manifest_report_sha_ok": man["report_sha256"] == EXP["report"],
                       "scope_pins": {"previous_scope_ok": scope["previous_scope_sha256"] == EXP["r2_scope"], "preparation_review_ok": scope["preparation_review_sha256"] == EXP["r2_review"], "root_disposition_ok": scope["root_disposition_sha256"] == EXP["r2_disposition"], "anchor_ok": scope["trusted_root_anchor_sha256"] == EXP["anchor"]},
                       "flags_manifest": {k: man[k] for k in ("execution_approved", "metadata_execution_approved", "ragflow_execution_approved", "metadata_applied", "ragflow_published", "full_b3_complete", "default_activation", "full_project_complete")},
                       "flags_scope": {k: scope[k] for k in ("actual_execution_authorized", "metadata_execution_approved", "ragflow_execution_approved", "default_integration", "default_activation", "local_release_approved", "full_project_complete")},
                       "flags_report": {k: rep[k] for k in ("execution_approved", "actual_execution_authorized", "metadata_execution_approved", "ragflow_execution_approved", "metadata_applied", "ragflow_published", "full_b3_complete", "default_integration", "default_activation", "local_release_approved", "full_project_complete", "stopped_writing", "self_approved")}}
    out["anchor"] = {"schema": anchor.get("schema"), "issuer": anchor.get("issuer"), "trusted_repository_root": anchor.get("trusted_repository_root"), "execution_registry": anchor.get("execution_registry"), "release_registry": anchor.get("release_registry"),
                     "legacy_nonexpiring": anchor.get("legacy_nonexpiring_release_records"), "no_approval_now": anchor.get("no_approval_now"), "fixture_allowed": anchor.get("fixture_trust_allowed_in_production"), "pinned_in_immutable": man["immutable_source_witnesses"].get("docs/implementation/runtime/M6-B3_ROOT_TRUST_ANCHOR.json") == EXP["anchor"]}
    out["files"] = vmap(man["files"]); out["immutable"] = vmap(man["immutable_source_witnesses"]); out["external"] = vmap(man["protected_external_source_witnesses"]); out["source_hashes"] = vmap(man["source_hashes"])
    out["addendum_witnesses"] = vmap(add["immutable_source_witnesses"])
    out["scope_manifest_immutable_identical"] = {**scope["immutable_source_witnesses"], **add["immutable_source_witnesses"]} == man["immutable_source_witnesses"]
    out["scope_manifest_immutable_delta_is_exactly_addendum"] = set(man["immutable_source_witnesses"]) - set(scope["immutable_source_witnesses"]) == set(add["immutable_source_witnesses"]) and all(scope["immutable_source_witnesses"].get(k) == man["immutable_source_witnesses"].get(k) for k in scope["immutable_source_witnesses"])
    out["scope_manifest_external_identical"] = scope["protected_external_source_witnesses"] == man["protected_external_source_witnesses"]
    auth = set(scope["allowed_existing_files"]) | set(scope["new_files"])
    out["authorized_set_exact"] = {"n_allowed_existing": len(scope["allowed_existing_files"]), "n_new": len(scope["new_files"]), "source_hashes_keys_equal_authorized": sorted(man["source_hashes"]) == sorted(auth)}
    cand = "docs/implementation/M6-B3/candidate_source"
    found = sorted(os.path.relpath(os.path.join(dp, f), ROOT).replace("\\", "/") for dp, dn, fn in os.walk(resolve(cand)) for f in fn)
    r2_all = set(r2man["source_hashes"])
    r1_keep = set(rep["scope"]["candidate_tree"]["authorized_unmodified_r1_r2"])          # r1 files that were never re-authorised and must stay byte-identical to r1
    out["authorized_unmodified_r1_r2_pinned_in_immutable"] = {k: man["immutable_source_witnesses"].get(k) == jload(resolve("docs/implementation/runtime/M6-B3_preparation_stopped_manifest_r1.json"))["source_hashes"].get(k) for k in sorted(r1_keep)}
    out["candidate_tree"] = {"n_found": len(found), "equals_r1_keep_plus_r2_sources_plus_r3_authorized": found == sorted(r1_keep | r2_all | auth), "extra": sorted(set(found) - r1_keep - r2_all - auth), "missing": sorted((r1_keep | r2_all | auth) - set(found)),
                             "pycache_dirs": sorted(os.path.relpath(os.path.join(dp, d), ROOT).replace("\\", "/") for dp, dn, fn in os.walk(resolve(cand)) for d in dn if d in ("__pycache__", ".pytest_cache"))}
    out["untouched_r1_r2_candidate_sources"] = {k: sha_file(resolve(k)) == r2man["source_hashes"][k] for k in sorted(r2_all - auth)}
    out["untouched_live_rules"] = {k: sha_file(resolve(k)) == v for k, v in UNTOUCHED.items() if v}
    out["files_outside_scope"] = [f for f in man["files"] if f not in r2_all and f not in auth and not any(f.startswith(d + "/") for d in scope["allowed_output_dirs"])
                                  and f not in ("docs/implementation/runtime/M6-B3_execution_implementation_scope_and_ownership.json", "docs/implementation/runtime/M6-B3_execution_implementation_source_addendum.json", "docs/implementation/runtime/M6-B3_ROOT_TRUST_ANCHOR.json",
                                                "docs/implementation/runtime/M6-B3_execution_implementation_root_observations.json", "docs/implementation/runtime/M6-B3_preparation_review2_root_disposition.json")
                                  and not f.startswith("docs/implementation/runtime/M6-B3_pre_execution_source/") and not f.startswith("Temp/kb514_author/M6-B3/execution_implementation/")]
    # r2 review + fingerprints: everything except the authorised r3 sources byte-identical
    fps = r2rev["fingerprints"]; fp_bad = []
    for f in fps:
        p = resolve(f["path"]); cur = sha_file(p) if os.path.isfile(p) else None
        if cur != f["sha256"]:
            fp_bad.append({"path": f["path"], "r2": f["sha256"], "now": cur})
    out["r2_fingerprints_107"] = {"n": len(fps), "match": len(fps) - len(fp_bad), "changed": sorted(c["path"] for c in fp_bad), "changed_detail": sorted(fp_bad, key=lambda c: c["path"]), "changed_subset_of_authorised_r3_sources": {c["path"] for c in fp_bad} <= auth, "covered_by_r3_immutable": sum(1 for f in fps if f["path"] in man["immutable_source_witnesses"])}
    out["r2_review_adopted_pinned_in_immutable"] = {k: man["immutable_source_witnesses"].get(k) == v for k, v in (("docs/implementation/M6-B3/independent_preparation_review_v2/review.json", EXP["r2_review"]), ("docs/implementation/M6-B3/independent_preparation_review_v2/review.md", None), ("docs/implementation/M6-B3/independent_preparation_review_v1/review.json", EXP["r1_review"])) if v is not None}
    out["r1_r2_corpus_artifacts_unchanged"] = {k: sha_file(resolve(k)) == v for k, v in R1_CORPUS.items()}
    out["r2_manifest_files_minus_r3_sources"] = vmap(r2man["files"], skip=auth)
    out["r2_immutable_vs_now"] = vmap(r2man["immutable_source_witnesses"], skip=auth)
    arch = jload(resolve(scope["source_archive"])); ent = arch.get("files", {})
    out["source_archive"] = {"manifest": scope["source_archive"], "n_entries": len(ent), "entries": {}}
    for k in scope["allowed_existing_files"]:
        e = ent.get(k) if isinstance(ent.get(k), dict) else None
        ap = (e or {}).get("archive")
        out["source_archive"]["entries"][k] = {"sha_equals_r2_stopped": (e or {}).get("sha256") == r2man["source_hashes"].get(k), "archive": ap, "archive_bytes_equal_r2": bool(ap) and os.path.isfile(resolve(ap)) and sha_file(resolve(ap)) == r2man["source_hashes"].get(k)}
    out["evolved_now_r3_sha"] = {k: sha_file(resolve(k)) == man["source_hashes"][k] for k in scope["allowed_existing_files"] + scope["new_files"]}
    out["residuals"] = {"candidate_source/services/m6_release_v2.py": os.path.exists(resolve("docs/implementation/M6-B3/candidate_source/services/m6_release_v2.py")), "knowledge/generated/m4/release/x": os.path.exists(resolve("knowledge/generated/m4/release/x")),
                        "candidate __pycache__": len(out["candidate_tree"]["pycache_dirs"]) > 0, "output/unified/execution_plan.json": os.path.exists(resolve("output/unified/execution_plan.json"))}
    out["root_observations_pinned"] = "docs/implementation/runtime/M6-B3_execution_implementation_root_observations.json" in man["files"]
    ok = (all(out["authority_sha_ok"].values()) and all(out["identity"]["scope_pins"].values()) and all(out[k]["all_match"] for k in ("files", "immutable", "external", "source_hashes", "addendum_witnesses", "r2_manifest_files_minus_r3_sources", "r2_immutable_vs_now"))
          and out["scope_manifest_immutable_identical"] and out["scope_manifest_external_identical"] and out["authorized_set_exact"]["source_hashes_keys_equal_authorized"] and out["candidate_tree"]["equals_r1_keep_plus_r2_sources_plus_r3_authorized"] and not out["candidate_tree"]["pycache_dirs"] and all(out["authorized_unmodified_r1_r2_pinned_in_immutable"].values())
          and not out["files_outside_scope"] and out["r2_fingerprints_107"]["changed_subset_of_authorised_r3_sources"] and all(out["r2_review_adopted_pinned_in_immutable"].values()) and all(out["r1_r2_corpus_artifacts_unchanged"].values())
          and all(out["untouched_r1_r2_candidate_sources"].values()) and all(out["untouched_live_rules"].values())
          and all(v["archive_bytes_equal_r2"] and v["sha_equals_r2_stopped"] for v in out["source_archive"]["entries"].values()) and all(out["evolved_now_r3_sha"].values()) and not any(out["residuals"].values())
          and out["anchor"]["pinned_in_immutable"] and out["anchor"]["execution_registry"] is None and out["anchor"]["release_registry"] is None and out["anchor"]["no_approval_now"] is True and out["anchor"]["fixture_allowed"] is False and out["root_observations_pinned"])
    out["all_ok"] = ok
    with open(os.path.join(LIVE, "freeze_verify_exec_r3.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(out, fh, indent=1, ensure_ascii=False)
    print(json.dumps({k: v for k, v in out.items() if k not in ("identity", "source_archive")}, ensure_ascii=False, indent=1, default=str)[:6000])
    print("source_archive ok:", all(v["archive_bytes_equal_r2"] and v["sha_equals_r2_stopped"] for v in out["source_archive"]["entries"].values()), len(out["source_archive"]["entries"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
