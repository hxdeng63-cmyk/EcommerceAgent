# -*- coding: utf-8 -*-
"""M6-B2 review-1 freeze verification (reviewer session-cc8eb927-dd3c-4f36-b519-df74dcfee266, actual_turn=3).
Programmatic per-entry SHA256 of the B2 stopped manifest (files 29 / immutable 2163 / external 16 / source_hashes 7),
the B1 frozen tree (38 files minus the 3 authorised evolved sources; 2124 immutable; 16 external),
the source-evolution archive (pre-B2 bytes of the 3 evolved sources must equal the B1-frozen SHA),
the stray-write incident path, and scope containment. Read-only on E:. Writes ONE deterministic result JSON
(no timestamps / elapsed fields) into the reviewer live root."""
from __future__ import annotations

import hashlib
import json
import os
import sys

ROOT = r"E:\python\code\MultiAgent"
LIVE = os.path.join(ROOT, "Temp", "mc_root", "M6_B2_review1_live")
B2_MAN = ROOT + r"\docs\implementation\runtime\M6-B2_stopped_manifest_r1.json"
B2_SCOPE = ROOT + r"\docs\implementation\runtime\M6-B2_scope_and_ownership.json"
B1_MAN = ROOT + r"\docs\implementation\runtime\M6-B1_stopped_manifest_r2.json"
EXP = {"b2_manifest": "3eeaef00f1f1cff0801029b7cdc7a3b7b332b7abb0202356ebad775b35ceb3f3",
       "b2_scope": "cc5d76fbf85f9c111c56677bf6617375a59511686d35f3dd6fc6a650db492eb0",
       "b2_report": "e9fd54d81140734b55985e1fd43bdb2964481edada49ae7978af5c9a4b91a08a",
       "b1_manifest": "9ccb8cede5efe18514c14388ca491e47a5af48fd72c5cb08bb8c050a6501b176"}
EVOLVED = {"services/analysis_surface.py": "349f6c55580a0078dd9141e7819143b465638981ffab135e407568e77c3e0810",
           "ops/analysis/run_analysis.py": "533963dee6c35556a25501d080c564710d6edd494ddcc2b6e5f39afc8f028ae4",
           "tests/test_analysis_surface.py": "21e667b9ad70268d59cdf7866ebf6f2dbe997d412ec3934555b09180ecf731cf"}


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
            miss.append(rel)
            continue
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
    out = {"reviewer_session": "session-cc8eb927-dd3c-4f36-b519-df74dcfee266", "actual_turn": 3, "stage": "M6-B2"}
    out["authority_sha_ok"] = {"b2_manifest": sha_file(B2_MAN) == EXP["b2_manifest"], "b2_scope": sha_file(B2_SCOPE) == EXP["b2_scope"],
                              "b2_report": sha_file(resolve("docs/implementation/M6-B2/implementation/execution_report.json")) == EXP["b2_report"],
                              "b1_manifest": sha_file(B1_MAN) == EXP["b1_manifest"]}
    man, scope, b1 = jload(B2_MAN), jload(B2_SCOPE), jload(B1_MAN)
    out["identity"] = {"producer_session": man["producer_session"], "producer_closed_turn": man["producer_actual_closed_turn"], "scope_producer_turn": scope["producer_expected_actual_turn"],
                       "planned_reviewer": scope["planned_independent_reviewer_session"], "reviewer_turn": scope["reviewer_expected_actual_turn"],
                       "scope_sha_in_manifest": man["scope_sha256"] == EXP["b2_scope"], "report_sha_in_manifest": man["report_sha256"] == EXP["b2_report"],
                       "flags": {k: man[k] for k in ("default_integration", "default_activation", "local_release_approved", "full_project_complete")}}
    out["b2_files"] = vmap(man["files"])
    out["b2_immutable"] = vmap(man["immutable_source_witnesses"])
    out["b2_external"] = vmap(man["protected_external_source_witnesses"])
    out["b2_source_hashes"] = vmap(man["source_hashes"])
    out["scope_manifest_immutable_identical"] = scope["immutable_source_witnesses"] == man["immutable_source_witnesses"]
    out["scope_manifest_external_identical"] = scope["protected_external_source_witnesses"] == man["protected_external_source_witnesses"]
    # scope containment: every manifest file is a scope file (new/evolved) or under an allowed output dir
    allowed = set(scope["new_files"]) | set(scope["allowed_existing_files"]) | {"docs/implementation/runtime/M6-B2_scope_and_ownership.json"}
    outside = [f for f in man["files"] if f not in allowed and not any(f.startswith(d + "/") for d in scope["allowed_output_dirs"])]
    out["manifest_files_outside_scope"] = outside
    out["source_hashes_keys_equal_scope_sources"] = sorted(man["source_hashes"]) == sorted(set(scope["new_files"]) | set(scope["allowed_existing_files"]))
    out["scope_sources_in_manifest_files_same_sha"] = all(man["files"].get(k) == v for k, v in man["source_hashes"].items())
    # which B2 immutable entries are new relative to B1 (must be B2 scope/outputs/archive, nothing else)
    new_imm = sorted(set(man["immutable_source_witnesses"]) - set(b1["immutable_source_witnesses"]))
    dropped_imm = sorted(set(b1["immutable_source_witnesses"]) - set(man["immutable_source_witnesses"]))
    changed_common = [k for k in b1["immutable_source_witnesses"] if k in man["immutable_source_witnesses"] and b1["immutable_source_witnesses"][k] != man["immutable_source_witnesses"][k]]
    out["immutable_delta_vs_b1"] = {"new_entries": new_imm, "n_new": len(new_imm), "dropped": dropped_imm, "changed_common": changed_common,
                                    "new_entries_all_in_b2_scope_or_archive": all(k in allowed or any(k.startswith(d + "/") for d in scope["allowed_output_dirs"]) or k.startswith("docs/implementation/runtime/M6-B2_pre_dispatch_source/") or k.startswith("docs/implementation/runtime/M6-B2") for k in new_imm)}
    # B1 frozen tree: everything except the 3 authorised evolved sources must be byte-identical to the B1 manifest
    out["b1_files_minus_evolved"] = vmap(b1["files"], skip=set(EVOLVED))
    out["b1_immutable"] = vmap(b1["immutable_source_witnesses"])
    out["b1_external"] = vmap(b1["protected_external_source_witnesses"])
    out["b1_evolved_now_have_b2_sha"] = {k: sha_file(resolve(k)) == man["source_hashes"][k] for k in EVOLVED}
    out["b1_frozen_sql_templates_unchanged"] = {k: sha_file(resolve(k)) == v for k, v in b1["files"].items() if k.startswith("services/sql/analysis_")}
    # source evolution archive: pre-B2 bytes of the 3 evolved sources
    arch_rel = scope["source_evolution_archive"]
    arch_path = resolve(arch_rel)
    arch = jload(arch_path)
    out["archive"] = {"path": arch_rel, "sha_ok": sha_file(arch_path) == scope["source_evolution_archive_sha256"], "top_keys": sorted(arch.keys())}
    files_field = next((v for k, v in arch.items() if isinstance(v, dict) and any(str(x).endswith(".py") for x in v)), None)
    if files_field is None:
        files_field = {}
    arch_checks = {}
    for k, old_sha in EVOLVED.items():
        ent = files_field.get(k)
        if isinstance(ent, dict):
            ap, asha = ent.get("path") or ent.get("archive_path") or ent.get("archived_as"), ent.get("sha256")
            archived_in = resolve(ap) if ap and not os.path.isabs(ap) else ap
            arch_checks[k] = {"manifest_sha": asha, "sha_equals_b1_frozen": asha == old_sha, "archive_file": ap,
                              "archive_bytes_sha_ok": bool(archived_in) and os.path.isfile(archived_in) and sha_file(archived_in) == old_sha}
        else:
            arch_checks[k] = {"raw": ent}
    out["archive"]["evolved_sources"] = arch_checks
    # stray write incident
    stray = resolve("services/sql/sales_decomp.sql")
    out["incident_stray_file"] = {"path": "services/sql/sales_decomp.sql", "exists": os.path.exists(stray)}
    out["sql_dir_analysis_templates"] = sorted(f for f in os.listdir(resolve("services/sql")) if f.startswith("analysis_"))
    out["all_ok"] = (all(out["authority_sha_ok"].values()) and all(out[k]["all_match"] for k in ("b2_files", "b2_immutable", "b2_external", "b2_source_hashes", "b1_files_minus_evolved", "b1_immutable", "b1_external"))
                     and out["scope_manifest_immutable_identical"] and out["scope_manifest_external_identical"] and not outside and out["source_hashes_keys_equal_scope_sources"]
                     and out["scope_sources_in_manifest_files_same_sha"] and all(out["b1_evolved_now_have_b2_sha"].values()) and all(out["b1_frozen_sql_templates_unchanged"].values())
                     and out["archive"]["sha_ok"] and all(v.get("sha_equals_b1_frozen") and v.get("archive_bytes_sha_ok") for v in arch_checks.values()) and not out["incident_stray_file"]["exists"])
    with open(os.path.join(LIVE, "freeze_verify_b2.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, ensure_ascii=False)
    print(json.dumps({k: (v if not isinstance(v, dict) or "all_match" not in v else {"match": v["match"], "total": v["total"], "missing": len(v["missing"]), "mismatch": len(v["mismatch"])}) for k, v in out.items() if k != "identity"}, ensure_ascii=False, indent=1, default=str)[:6000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
