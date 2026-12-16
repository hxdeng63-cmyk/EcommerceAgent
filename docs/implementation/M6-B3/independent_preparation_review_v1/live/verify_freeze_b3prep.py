# -*- coding: utf-8 -*-
"""M6-B3 preparation review-1 freeze verification (reviewer session-cc8eb927-dd3c-4f36-b519-df74dcfee266, actual_turn=5).
Programmatic per-entry SHA256 of the preparation stopped manifest (files 111 / immutable 2383 / external 25 / source_hashes 22),
scope.source_input_hashes (17), the pre-dispatch source archive, residual incident paths, candidate tree exactness (22 files, no extras,
no __pycache__), prior adoption pin and root observations pin. Read-only on E:. Deterministic result JSON (no timing fields)."""
from __future__ import annotations

import hashlib
import json
import os
import sys

ROOT = r"E:\python\code\MultiAgent"
LIVE = os.path.join(ROOT, "Temp", "mc_root", "M6_B3_preparation_review1_live")
EXP = {"scope": "bb2cd1b3c5a19bb45ff78cb998837367814bb47482f97072dbb4ac18f193f163", "manifest": "2e9684021dcc2f3989657c0c0eef95499ea7465b9d101210a58c7a724c857987",
       "report": "3563ee4cf5991a07c204ff8771dbceadac29ccf7b1fa289fa3b4cabc1a6d9727"}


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


def vmap(mapping):
    m, miss, bad = 0, [], []
    for rel, exp in mapping.items():
        p = resolve(rel)
        if not os.path.isfile(p):
            miss.append(rel); continue
        a = sha_file(p)
        if a == exp.lower():
            m += 1
        else:
            bad.append({"path": rel, "expected": exp, "actual": a})
    return {"total": len(mapping), "match": m, "missing": miss, "mismatch": bad, "all_match": m == len(mapping)}


def main():
    if __name__ != "__main__":
        return 0
    out = {"reviewer_session": "session-cc8eb927-dd3c-4f36-b519-df74dcfee266", "actual_turn": 5, "stage": "M6-B3", "phase": "preparation", "revision": 1}
    man = jload(resolve("docs/implementation/runtime/M6-B3_preparation_stopped_manifest_r1.json"))
    scope = jload(resolve("docs/implementation/runtime/M6-B3_preparation_scope_and_ownership.json"))
    rep = jload(resolve("docs/implementation/M6-B3/preparation/execution_report.json"))
    out["authority_sha_ok"] = {"scope": sha_file(resolve("docs/implementation/runtime/M6-B3_preparation_scope_and_ownership.json")) == EXP["scope"], "manifest": sha_file(resolve("docs/implementation/runtime/M6-B3_preparation_stopped_manifest_r1.json")) == EXP["manifest"], "report": sha_file(resolve("docs/implementation/M6-B3/preparation/execution_report.json")) == EXP["report"]}
    out["identity"] = {"producer_session": man["producer_session"], "producer_closed_turn": man["producer_actual_closed_turn"], "scope_producer_turn": scope["producer_expected_actual_turn"], "scope_reviewer": scope["reviewer_session"], "scope_reviewer_turn": scope["reviewer_expected_actual_turn"],
                       "phase": man["phase"], "manifest_scope_sha_ok": man["scope_sha256"] == EXP["scope"], "manifest_report_sha_ok": man["report_sha256"] == EXP["report"],
                       "flags_manifest": {k: man[k] for k in ("metadata_applied", "ragflow_published", "execution_approved", "full_b3_complete", "default_integration", "default_activation", "local_release_approved", "full_project_complete")},
                       "flags_scope": {k: scope[k] for k in ("default_integration", "default_activation", "metadata_execution_approved", "ragflow_execution_approved", "local_release_approved", "full_project_complete")},
                       "flags_report": {k: rep[k] for k in ("metadata_applied", "ragflow_published", "full_b3_complete", "execution_approved", "metadata_execution_approved", "ragflow_execution_approved", "default_integration", "default_activation", "local_release_approved", "full_project_complete", "stopped_writing", "self_approved")}}
    out["files"] = vmap(man["files"]); out["immutable"] = vmap(man["immutable_source_witnesses"]); out["external"] = vmap(man["protected_external_source_witnesses"]); out["source_hashes"] = vmap(man["source_hashes"])
    out["source_inputs"] = vmap(scope["source_input_hashes"])
    out["scope_manifest_immutable_identical"] = scope["immutable_source_witnesses"] == man["immutable_source_witnesses"]
    out["scope_manifest_external_identical"] = scope["protected_external_source_witnesses"] == man["protected_external_source_witnesses"]
    # candidate tree: exactly the 22 authorized files, nothing else (no pycache, no 23rd helper)
    cand = "docs/implementation/M6-B3/candidate_source"
    found = sorted(os.path.relpath(os.path.join(dp, f), ROOT).replace("\\", "/") for dp, dn, fn in os.walk(resolve(cand)) for f in fn)
    out["candidate_tree"] = {"n_found": len(found), "equals_scope_new_files": found == sorted(scope["new_files"]), "source_hashes_keys_equal_new_files": sorted(man["source_hashes"]) == sorted(scope["new_files"]), "extra": sorted(set(found) - set(scope["new_files"])), "missing": sorted(set(scope["new_files"]) - set(found)),
                             "pycache_dirs": sorted(os.path.relpath(os.path.join(dp, d), ROOT).replace("\\", "/") for dp, dn, fn in os.walk(resolve(cand)) for d in dn if d == "__pycache__"), "non_py_files": [f for f in found if not f.endswith((".py", ".md"))]}
    # manifest containment: every file is a candidate source, an output-dir file, the scope, or the root observations
    allowed_dirs = scope["allowed_output_dirs"]
    out["files_outside_scope"] = [f for f in man["files"] if f not in scope["new_files"] and f != "docs/implementation/runtime/M6-B3_preparation_scope_and_ownership.json" and f != "docs/implementation/runtime/M6-B3_preparation_root_observations.json" and not any(f.startswith(d + "/") for d in allowed_dirs)]
    # residual incident paths + live release/x
    out["residuals"] = {"candidate_source/services/m6_release_v2.py": os.path.exists(resolve("docs/implementation/M6-B3/candidate_source/services/m6_release_v2.py")),
                        "knowledge/generated/m4/release/x": os.path.exists(resolve("knowledge/generated/m4/release/x")),
                        "candidate __pycache__": len(out["candidate_tree"]["pycache_dirs"]) > 0}
    # pins: prior adoption (B2), approved plan, source archive, root observations
    out["pins"] = {"prior_adoption": sha_file(resolve(scope["prior_adoption"])) == scope["prior_adoption_sha256"], "approved_plan_exists": os.path.isfile(resolve(scope["approved_plan"])),
                   "source_archive_sha_ok": sha_file(resolve(scope["source_archive"])) == scope["source_archive_sha256"],
                   "root_observations_pinned_in_manifest_files": "docs/implementation/runtime/M6-B3_preparation_root_observations.json" in man["files"], "root_observations_also_in_immutable": "docs/implementation/runtime/M6-B3_preparation_root_observations.json" in man["immutable_source_witnesses"]}
    # source archive entries must equal scope.source_input_hashes for the 9 source scripts/services + the DS02 rule files
    arch = jload(resolve(scope["source_archive"]))
    ent = arch.get("files", {})
    out["source_archive"] = {"manifest": scope["source_archive"], "n_entries": len(ent), "entries": {}}
    for k, exp in scope["source_input_hashes"].items():
        e = ent.get(k)
        ap = e.get("archive") if isinstance(e, dict) else None
        out["source_archive"]["entries"][k] = {"sha_equals_scope_input": (e or {}).get("sha256") == exp if isinstance(e, dict) else None, "archive": ap, "archive_bytes_ok": bool(ap) and os.path.isfile(resolve(ap)) and sha_file(resolve(ap)) == exp}
    out["source_archive"]["archived_keys"] = sorted(k for k in ent if isinstance(ent[k], dict))
    out["source_archive"]["pinned_only_keys"] = sorted(k for k in scope["source_input_hashes"] if k not in ent)
    # live originals equal the pinned source inputs (live source unchanged) — only for files that exist live
    out["live_source_inputs_equal_scope_pins"] = {k: (sha_file(resolve(k)) == v) for k, v in scope["source_input_hashes"].items() if os.path.isfile(resolve(k)) and not k.startswith("data/")}
    # current default grant / live knowledge artifacts untouched = covered by immutable map (all match above)
    out["all_ok"] = (all(out["authority_sha_ok"].values()) and all(out[k]["all_match"] for k in ("files", "immutable", "external", "source_hashes", "source_inputs")) and out["scope_manifest_immutable_identical"] and out["scope_manifest_external_identical"]
                     and out["candidate_tree"]["equals_scope_new_files"] and out["candidate_tree"]["source_hashes_keys_equal_new_files"] and not out["candidate_tree"]["pycache_dirs"] and not out["candidate_tree"]["extra"] and not out["candidate_tree"]["missing"]
                     and not out["files_outside_scope"] and not any(out["residuals"].values()) and out["pins"]["prior_adoption"] and out["pins"]["source_archive_sha_ok"] and out["pins"]["root_observations_pinned_in_manifest_files"]
                     and all(v["archive_bytes_ok"] and v["sha_equals_scope_input"] for k, v in out["source_archive"]["entries"].items() if isinstance(ent.get(k), dict)) and len([k for k in out["source_archive"]["entries"] if isinstance(ent.get(k), dict)]) == 8 and all(out["live_source_inputs_equal_scope_pins"].values()))
    with open(os.path.join(LIVE, "freeze_verify_b3prep.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(out, fh, indent=1, ensure_ascii=False)
    print(json.dumps({k: v for k, v in out.items() if k not in ("source_archive",)}, ensure_ascii=False, indent=1, default=str)[:6000])
    print("source_archive:", {k: (v["sha_equals_scope_input"], v["archive_bytes_ok"]) for k, v in out["source_archive"]["entries"].items()})
    return 0


if __name__ == "__main__":
    sys.exit(main())
