# -*- coding: utf-8 -*-
"""M6-B2 review-2 freeze verification (reviewer session-cc8eb927-dd3c-4f36-b519-df74dcfee266, actual_turn=4).
Programmatic per-entry SHA256 of: r2 stopped manifest (files / immutable / external / source_hashes), the prior r1 FAIL review and its 88
fingerprints (must be byte-identical now), the r1 stopped manifest sources vs the r2 source archive (R1 seven sources) and the
pre-dispatch archive (B1 three sources), and every file the revision must have left unchanged. Read-only on E:.
Writes ONE deterministic result JSON (no timing fields) into the reviewer live root."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys

ROOT = r"E:\python\code\MultiAgent"
LIVE = os.path.join(ROOT, "Temp", "mc_root", "M6_B2_review2_live")
R2_MAN = ROOT + r"\docs\implementation\runtime\M6-B2_stopped_manifest_r2.json"
R2_SCOPE = ROOT + r"\docs\implementation\runtime\M6-B2_revision2_scope_and_ownership.json"
R2_REPORT = ROOT + r"\docs\implementation\M6-B2\revision2\execution_report.json"
R1_MAN = ROOT + r"\docs\implementation\runtime\M6-B2_stopped_manifest_r1.json"
R1_REVIEW = ROOT + r"\docs\implementation\M6-B2\independent_review_v1\review.json"
EXP = {"r2_manifest": "5c3620400d1dcb22326c67455f247374de11df3676877bb32001e7e54fc48cd5", "r2_scope": "644641f4c1423ccc63b0973f407e0f92301442ef4c49a0f5b09480704a98c62e",
       "r2_report": "f80975e61d953cc89b7de600fb5c844d1e28580605471a5b39d409f61f287d89", "r1_manifest": "3eeaef00f1f1cff0801029b7cdc7a3b7b332b7abb0202356ebad775b35ceb3f3",
       "r1_review": "005d5455bb753a2f5d242800e2cd377f0b3c6208ffcdd179268b3898808afc4f", "r1_scope": "cc5d76fbf85f9c111c56677bf6617375a59511686d35f3dd6fc6a650db492eb0"}
EVOLVED = {"services/analysis_surface.py": ("a4d881c8ae41f135b6ef796c0513c6669198c895e51ff6f7f4502f0eadb770d1", "4e8fbe58ac0e5fc4311cd2a55a379a7a61b49d74ddeab9f3fd5976df7c2fd41a"),
           "services/sql/analysis_logistics_compare.sql": ("92a7e775e1eac488ab50dffe14a94e92c571d9228501790db8bc844e06376500", "1a2f292a3a01c74c2eccb728577b20f8c4e8f050f4524652f2f8b723328850ce"),
           "services/sql/analysis_anomaly_scan.sql": ("b1edee1286e184567182b57a6e15b4ba044563a05894d1d99b75aa211d8c40af", "917ccd0caadf66c1bb6d667e72100db52327e75709e6f9b9fd245bfe40e3b20f"),
           "tests/test_ops_analysis_tools.py": ("ed0f05d9c7bfb4cc83f61a16332e395fe6925b39c7fd2b237fc5578675edd353", "cf7f86f9c8827778fc4556035b96d48b89f1ce2612e81bd6cd85e4f8574f70fc")}
MUST_STAY = {"ops/analysis/run_analysis.py": "3a7e9cbba090295025d17a5cf07905c0ea065fc9cf419d6deffdfcfeba33e064", "services/sql/analysis_sales_decomp.sql": "3123ca4ad1ee15c4ea520f34f6bb98ed0f56b511a59c7b37a2672e8fbbd12eee",
             "tests/test_analysis_surface.py": "1a1c4e4d74479611cb89265d616bfaaaab6d1a7007109eb9e8ee0c1d752a89fc", "tests/test_customer_analysis_tools.py": "26094cedd4045b853a0be8fba39c16d9e6f185ad32cfe564e2964657b5a4e40a",
             "services/sql/cand/m4_order_scope.sql": "d53174eebb7924dd9524357fcbe8cdb18cb5a2fa23e24004e86d57690d8a40b8",
             "services/sql/analysis_rfm.sql": "24dbacd9916af4a396c2ac2489a06f17cb992427cba16d563ad9b335af357d6c", "services/sql/analysis_customer_cohort.sql": "3d46e78b63071abe4312e4f21827b594bec9b16ffbf673e229fdb5c52d9d3749",
             "services/sql/analysis_abc_product.sql": "7889b98554ca22f97e34a753b6bce515db4da9cdb83987bd2ae8568fe583e568", "services/sql/analysis_abc_category.sql": "82bb4ecf0a1133d0dee050b7a94827e5dc972d410210cc82ec1fcd917ed49d6c",
             "services/sql/analysis_abc_seller.sql": "4b211d964d83c8da144c3d9f7ee1326b8ffa077bece46561fec48e4d8ea963c5",
             "docs/implementation/M6-B2/implementation/evidence_manifest.json": "fb5d3bf6be29898e1419d6356b52c920042dd99b43c393b8f534ce276439b7c1",
             "docs/implementation/M6-B2/implementation/execution_report.json": "e9fd54d81140734b55985e1fd43bdb2964481edada49ae7978af5c9a4b91a08a"}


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
    out = {"reviewer_session": "session-cc8eb927-dd3c-4f36-b519-df74dcfee266", "actual_turn": 4, "stage": "M6-B2", "revision": 2}
    out["authority_sha_ok"] = {"r2_manifest": sha_file(R2_MAN) == EXP["r2_manifest"], "r2_scope": sha_file(R2_SCOPE) == EXP["r2_scope"], "r2_report": sha_file(R2_REPORT) == EXP["r2_report"],
                              "r1_manifest": sha_file(R1_MAN) == EXP["r1_manifest"], "r1_review": sha_file(R1_REVIEW) == EXP["r1_review"], "r1_scope": sha_file(resolve("docs/implementation/runtime/M6-B2_scope_and_ownership.json")) == EXP["r1_scope"]}
    man, scope, r1man, r1rev = jload(R2_MAN), jload(R2_SCOPE), jload(R1_MAN), jload(R1_REVIEW)
    out["identity"] = {"producer_session": man["producer_session"], "producer_closed_turn": man["producer_actual_closed_turn"], "scope_producer_turn": scope["producer_expected_actual_turn"],
                       "scope_reviewer": scope["reviewer_session"], "scope_reviewer_turn": scope["reviewer_expected_actual_turn"], "manifest_scope_sha_ok": man["scope_sha256"] == EXP["r2_scope"], "manifest_report_sha_ok": man["report_sha256"] == EXP["r2_report"],
                       "failed_review_pin_ok": scope["failed_review_sha256"] == EXP["r1_review"], "previous_scope_pin_ok": scope["previous_scope_sha256"] == EXP["r1_scope"], "r1_review_verdict": r1rev["verdict"],
                       "flags": {k: man[k] for k in ("default_integration", "default_activation", "local_release_approved", "full_project_complete")}}
    out["r2_files"] = vmap(man["files"]); out["r2_immutable"] = vmap(man["immutable_source_witnesses"]); out["r2_external"] = vmap(man["protected_external_source_witnesses"]); out["r2_source_hashes"] = vmap(man["source_hashes"])
    out["scope_manifest_immutable_identical"] = scope["immutable_source_witnesses"] == man["immutable_source_witnesses"]
    out["scope_manifest_external_identical"] = scope["protected_external_source_witnesses"] == man["protected_external_source_witnesses"]
    allowed = set(scope["new_files"]) | set(scope["allowed_existing_files"]) | {"docs/implementation/runtime/M6-B2_revision2_scope_and_ownership.json"}
    extra_src = [f for f in man["source_hashes"] if f not in allowed]
    out["manifest_files_outside_scope"] = [f for f in man["files"] if f not in allowed and f not in extra_src and not any(f.startswith(d + "/") for d in scope["allowed_output_dirs"])]
    out["read_only_source_witnesses_beyond_allowed"] = {f: {"sha": man["source_hashes"][f], "equals_r1_sha": man["source_hashes"][f] == (r1man["source_hashes"].get(f) or MUST_STAY.get(f)), "equals_bytes_now": sha_file(resolve(f)) == man["source_hashes"][f]} for f in extra_src}
    out["source_hashes_scope_sources_plus_readonly_witnesses"] = sorted(man["source_hashes"]) == sorted(set(scope["new_files"]) | set(scope["allowed_existing_files"]) | set(extra_src))
    # NB-2: the view SQL is now in the root scope witness map
    out["nb2_view_sql_in_scope_immutable"] = scope["immutable_source_witnesses"].get("services/sql/cand/m4_order_scope.sql") == MUST_STAY["services/sql/cand/m4_order_scope.sql"]
    out["nb2_view_sql_in_manifest_immutable"] = man["immutable_source_witnesses"].get("services/sql/cand/m4_order_scope.sql") == MUST_STAY["services/sql/cand/m4_order_scope.sql"]
    # prior r1 FAIL review + its 88 fingerprints are frozen (byte-identical now) and covered by the r2 immutable map
    fps = r1rev["fingerprints"]
    fp_bad = []
    for f in fps:
        p = resolve(f["path"])
        cur = sha_file(p) if os.path.isfile(p) else None
        if cur != f["sha256"]:
            fp_bad.append({"path": f["path"], "r1": f["sha256"], "now": cur})
    not_covered = [f["path"] for f in fps if f["path"] not in man["immutable_source_witnesses"]]
    out["r1_fingerprints_88"] = {"n": len(fps), "unique": len({f["path"] for f in fps}), "match": len(fps) - len(fp_bad), "all_still_byte_identical": not fp_bad, "changed_are_exactly_the_4_authorised_evolved_sources": {c["path"] for c in fp_bad} == set(EVOLVED), "changed": fp_bad, "covered_by_r2_immutable": len(fps) - len(not_covered), "not_covered": not_covered}
    r1_dir = "docs/implementation/M6-B2/independent_review_v1/"
    out["r1_review_adopted_files"] = {f: sha_file(resolve(r1_dir + f)) for f in sorted(os.listdir(resolve(r1_dir))) if os.path.isfile(resolve(r1_dir + f))} if os.path.isdir(resolve(r1_dir)) else {}
    out["r1_review_adopted_in_immutable"] = {r1_dir + k: man["immutable_source_witnesses"].get(r1_dir + k) == v for k, v in out["r1_review_adopted_files"].items()}
    live_dir = r1_dir + "live/"
    my_live = "Temp/mc_root/M6_B2_review1_live/"
    copies = sorted(f for f in os.listdir(resolve(live_dir)) if os.path.isfile(resolve(live_dir + f))) if os.path.isdir(resolve(live_dir)) else []
    out["r1_live_copies"] = {"n": len(copies), "all_byte_identical_to_reviewer_live_originals": all(os.path.isfile(resolve(my_live + f)) and sha_file(resolve(live_dir + f)) == sha_file(resolve(my_live + f)) for f in copies),
                             "all_pinned_in_immutable": all(man["immutable_source_witnesses"].get(live_dir + f) == sha_file(resolve(live_dir + f)) for f in copies), "reviewer_live_originals_still_present": sum(1 for f in copies if os.path.isfile(resolve(my_live + f)))}
    # r1 manifest sources: evolved 4 now carry r2 sha; everything else in r1 files must be unchanged
    out["r1_files_minus_evolved"] = vmap(r1man["files"], skip=set(EVOLVED))
    out["evolved_now_r2_sha"] = {k: sha_file(resolve(k)) == r2 for k, (_, r2) in EVOLVED.items()}
    out["r1_immutable_vs_now"] = vmap(r1man["immutable_source_witnesses"])
    # source archives
    def archive_check(manifest_rel, expect_map):
        p = resolve(manifest_rel)
        a = jload(p); files_field = a.get("files", {})
        res = {"manifest": manifest_rel, "manifest_sha256": sha_file(p), "scope_pin_ok": scope.get("source_evolution_archive") == manifest_rel and (scope.get("source_evolution_archive_sha256") in (None, sha_file(p))), "entries": {}}
        for k, exp in expect_map.items():
            ent = files_field.get(k)
            ap = ent.get("archive") if isinstance(ent, dict) else None
            res["entries"][k] = {"manifest_sha": (ent or {}).get("sha256"), "equals_expected": (ent or {}).get("sha256") == exp, "archive": ap,
                                 "archive_bytes_ok": bool(ap) and os.path.isfile(resolve(ap)) and sha_file(resolve(ap)) == exp}
        return res
    out["r1_sources_archive"] = archive_check(scope["source_evolution_archive"], {k: v[0] for k, v in EVOLVED.items()} | {k: v for k, v in MUST_STAY.items() if k in r1man["source_hashes"]})
    r1_scope = jload(resolve("docs/implementation/runtime/M6-B2_scope_and_ownership.json"))
    out["b1_sources_archive"] = archive_check("docs/implementation/runtime/M6-B2_pre_dispatch_source/manifest.json", {"services/analysis_surface.py": "349f6c55580a0078dd9141e7819143b465638981ffab135e407568e77c3e0810", "ops/analysis/run_analysis.py": "533963dee6c35556a25501d080c564710d6edd494ddcc2b6e5f39afc8f028ae4", "tests/test_analysis_surface.py": "21e667b9ad70268d59cdf7866ebf6f2dbe997d412ec3934555b09180ecf731cf"})
    out["b1_sources_archive"]["r1_scope_pin_ok"] = r1_scope.get("source_evolution_archive") == "docs/implementation/runtime/M6-B2_pre_dispatch_source/manifest.json" and r1_scope.get("source_evolution_archive_sha256") == out["b1_sources_archive"]["manifest_sha256"]
    out["must_stay_unchanged"] = {k: sha_file(resolve(k)) == v for k, v in MUST_STAY.items()}
    out["manifest_files_keys"] = sorted(man["files"].keys())
    # r1 evidence dir (BOM originals) and r1 outputs must be byte-identical (covered by r1_files_minus_evolved) and NOT rewritten as no-BOM
    def has_bom(p):
        with open(p, "rb") as fh:
            return fh.read(3) == b"\xef\xbb\xbf"
    out["r1_evidence_bom_preserved"] = {f: has_bom(resolve("docs/implementation/M6-B2/implementation/evidence/" + f)) for f in os.listdir(resolve("docs/implementation/M6-B2/implementation/evidence")) if f.endswith(".json") and not f.startswith("static")}
    r2ev = "docs/implementation/M6-B2/revision2/evidence/"
    out["r2_evidence_no_bom"] = {f: not has_bom(resolve(r2ev + f)) for f in sorted(os.listdir(resolve(r2ev))) if f.endswith(".json")}
    def strict_json_ok(p):
        with open(p, "rb") as fh:
            return json.loads(fh.read().decode("utf-8")) is not None
    out["r2_evidence_strict_utf8_json_ok"] = {f: strict_json_ok(resolve(r2ev + f)) for f in sorted(os.listdir(resolve(r2ev))) if f.endswith(".json")}
    out["all_ok"] = (all(out["authority_sha_ok"].values()) and all(out[k]["all_match"] for k in ("r2_files", "r2_immutable", "r2_external", "r2_source_hashes", "r1_files_minus_evolved", "r1_immutable_vs_now"))
                     and out["scope_manifest_immutable_identical"] and out["scope_manifest_external_identical"] and not out["manifest_files_outside_scope"] and out["source_hashes_scope_sources_plus_readonly_witnesses"] and all(v["equals_r1_sha"] and v["equals_bytes_now"] for v in out["read_only_source_witnesses_beyond_allowed"].values())
                     and out["nb2_view_sql_in_scope_immutable"] and out["nb2_view_sql_in_manifest_immutable"] and {c["path"] for c in out["r1_fingerprints_88"]["changed"]} == set(EVOLVED) and out["r1_fingerprints_88"]["match"] == 84 and all(out["evolved_now_r2_sha"].values())
                     and all(out["must_stay_unchanged"].values()) and out["r1_sources_archive"]["scope_pin_ok"] and all(v["equals_expected"] and v["archive_bytes_ok"] for v in out["r1_sources_archive"]["entries"].values())
                     and all(v["equals_expected"] and v["archive_bytes_ok"] for v in out["b1_sources_archive"]["entries"].values()) and out["b1_sources_archive"]["r1_scope_pin_ok"] and all(out["r1_review_adopted_in_immutable"].values())
                     and out["r1_live_copies"]["all_byte_identical_to_reviewer_live_originals"] and out["r1_live_copies"]["all_pinned_in_immutable"] and all(out["r2_evidence_no_bom"].values()) and all(out["r2_evidence_strict_utf8_json_ok"].values()))
    with open(os.path.join(LIVE, "freeze_verify_r2.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(out, fh, indent=1, ensure_ascii=False)
    print(json.dumps({k: v for k, v in out.items() if k not in ("manifest_files_keys", "r1_review_adopted_files", "identity")}, ensure_ascii=False, indent=1, default=str)[:7000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
