# -*- coding: utf-8 -*-
"""M6-B3 preparation_r2 evidence: scope compliance + witnesses (read-only). Writes ONLY docs/implementation/M6-B3/preparation_r2/evidence/*.json."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
OUT = REPO / "docs/implementation/M6-B3/preparation_r2/evidence"
CAND = REPO / "docs/implementation/M6-B3/candidate_source"


def sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main() -> int:
    scope = json.loads((REPO / "docs/implementation/runtime/M6-B3_preparation_revision2_scope_and_ownership.json").read_text(encoding="utf-8"))
    W = scope["immutable_source_witnesses"]
    rep = {"stage": "M6-B3", "phase": "preparation", "revision": 2, "artifact": "scope_and_witnesses", "producer_session": scope["producer_session"], "actual_turn": 6}
    r1_scope = json.loads((REPO / scope["previous_scope"]).read_text(encoding="utf-8"))
    existing, new_files = sorted(scope["allowed_existing_files"]), sorted(scope["new_files"])
    allowed_all = set(existing) | set(new_files) | set(r1_scope["new_files"])          # r1-authorized 22 + r2 helper 2 (11 existing evolve in place)
    present = sorted(p.relative_to(REPO).as_posix() for p in CAND.rglob("*") if p.is_file())
    rep["candidate_tree"] = {"n_existing": len(existing), "n_new": len(new_files), "expected_n": len(existing) + len(new_files), "present_n": len(present),
                             "missing": sorted(allowed_all - set(present)), "unexpected": sorted(set(present) - allowed_all), "exact": allowed_all == set(present), "authorized_total": len(allowed_all)}
    arch = json.loads((REPO / scope["source_evolution_archive"]).read_text(encoding="utf-8"))["files"]
    rep["existing_candidate_r1_to_r2"] = {c: {"r1_archived": (arch.get(c) or {}).get("sha256"), "r2_live": sha(REPO / c), "evolved": (arch.get(c) or {}).get("sha256") != sha(REPO / c)} for c in existing}
    rep["new_files_r2"] = {c: {"sha256": sha(REPO / c), "pre_existing": c in arch} for c in new_files}
    mism, n = [], 0
    for rel, want in W.items():
        p = REPO / rel; n += 1
        if (sha(p) if p.is_file() else None) != want:
            mism.append(rel)
    ext = {rel: (sha(REPO / rel) == want) for rel, want in scope["protected_external_source_witnesses"].items()}
    rep["immutable_witnesses"] = {"n_checked": n, "n_mismatch": len(mism), "mismatch_sample": mism[:20], "protected_external": ext,
                                  "note": "mismatches, if any, are root-side ledger re-pins or other sessions' work — never written by this producer"}
    rep["source_inputs_used"] = {rel: {"r1_scope_sha256": h, "live_sha256": sha(REPO / rel), "match": sha(REPO / rel) == h, "immutable_in_r2": rel in W and W[rel] == h} for rel, h in r1_scope["source_input_hashes"].items()}
    rep["previous_scope_pinned"] = sha(REPO / scope["previous_scope"]) == scope["previous_scope_sha256"]
    pyc = [str(p.relative_to(REPO)) for p in (REPO / "docs/implementation/M6-B3").rglob("__pycache__")] + [str(p.relative_to(REPO)) for p in (REPO / "Temp/kb514_author/M6-B3/preparation_r2").rglob("__pycache__")]
    bom = [str(p.relative_to(REPO)) for p in list((REPO / "docs/implementation/M6-B3").rglob("*")) + list((REPO / "Temp/kb514_author/M6-B3/preparation_r2").rglob("*"))
           if p.is_file() and "independent_preparation_review_v1" not in str(p) and p.suffix in (".py", ".json", ".md", ".sql", ".txt", ".jsonl", ".log") and p.read_bytes()[:3] == b"\xef\xbb\xbf"]   # reviewer-owned snapshot excluded (read-only, not mine)
    rep["hygiene"] = {"pycache_dirs": pyc, "bom_files": bom, "pytest_cache": [str(p.relative_to(REPO)) for p in REPO.rglob(".pytest_cache")][:5]}
    tp = scope["trusted_root_policy"]; tpj = json.loads((REPO / tp).read_text(encoding="utf-8"))
    rep["trust_policy"] = {"path": tp, "sha_ok": sha(REPO / tp) == scope["trusted_root_policy_sha256"], "approvals_empty": tpj.get("approved_release_authorities") == [] and tpj.get("approved_execution_grants") == [],
                           "legacy_nonexpiring_empty": tpj.get("legacy_nonexpiring_authorities") == [], "fixture_allowed_in_production": tpj.get("production_fixture_trust_allowed")}
    rep["r1_corpus_frozen"] = {f: {"immutable_witness": W.get(f), "match": W.get(f) == sha(REPO / f)} for f in (
        "docs/implementation/M6-B3/preparation/corpus/corpus_manifest.json", "docs/implementation/M6-B3/preparation/corpus/accepted_keys.txt",
        "docs/implementation/M6-B3/preparation/corpus/sanitized_reviews.jsonl", "docs/implementation/M6-B3/preparation/corpus/batches/batch_index.json",
        "docs/implementation/M6-B3/preparation/execution_plan.json", "docs/implementation/M6-B3/independent_preparation_review_v1/review.json")}
    man = json.loads((REPO / "docs/implementation/M6-B3/preparation/corpus/corpus_manifest.json").read_text(encoding="utf-8"))
    rep["r1_corpus_identity"] = {"manifest_sha256": man["manifest_sha256"], "corpus_version": man["corpus_version"], "accepted_keys_sha256": man["accepted_keys_sha256"], "n_accepted": man["n_accepted"]}
    rep["r1_process_incidents_preserved"] = ["knowledge/generated/m4/release/x stray output (created+removed in-step)", "candidate_source/services/m6_release_v2.py extra 23rd file (merged into m4_release.py, deleted)",
                                             "pycache under candidate_source/services (removed)", "3 test child processes in r1 (r2 uses exactly 2)"]
    rep["live_tree_probe_absent"] = not (REPO / "knowledge/generated/m4/release/x").exists()
    legacy = ["knowledge/generated/m4/release/corpus_pointer.json", "knowledge/generated/m4/release/index_pointer.json", "knowledge/generated/m4/release/corpus_gate.json",
              "knowledge/generated/m4/release/index_gate.json", "knowledge/generated/commerce_kb_514/release/current.json", "knowledge/generated/commerce_kb_514/release/gate.json"]
    rep["legacy800_kb53_witnesses_before"] = {f: sha(REPO / f) for f in legacy if (REPO / f).is_file()}
    rep["all_ok"] = (rep["candidate_tree"]["exact"] and all(v["match"] for v in rep["source_inputs_used"].values()) and not pyc and not bom and all(ext.values()) and not mism
                     and rep["trust_policy"]["sha_ok"] and rep["trust_policy"]["approvals_empty"] and all(v["match"] for v in rep["r1_corpus_frozen"].values()) and rep["live_tree_probe_absent"])
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "scope_and_witnesses.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"all_ok": rep["all_ok"], "tree": rep["candidate_tree"]["exact"], "n_files": rep["candidate_tree"]["present_n"], "immutable_checked": n, "immutable_mismatch": len(mism),
                      "evolved_existing": [k.split("/")[-1] for k, v in rep["existing_candidate_r1_to_r2"].items() if v["evolved"]], "new": list(rep["new_files_r2"]),
                      "trust_ok": rep["trust_policy"]["sha_ok"], "r1_corpus_frozen": all(v["match"] for v in rep["r1_corpus_frozen"].values()), "pycache": len(pyc), "bom": len(bom)}, ensure_ascii=False))
    return 0 if rep["all_ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
