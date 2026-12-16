# -*- coding: utf-8 -*-
"""M6-B3 preparation evidence: scope compliance + witnesses (read-only). Writes ONLY docs/implementation/M6-B3/preparation/evidence/*.json."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
OUT = REPO / "docs/implementation/M6-B3/preparation/evidence"
CAND = REPO / "docs/implementation/M6-B3/candidate_source"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    scope = json.loads((REPO / "docs/implementation/runtime/M6-B3_preparation_scope_and_ownership.json").read_text(encoding="utf-8"))
    W = scope["immutable_source_witnesses"]
    rep = {"stage": "M6-B3", "phase": "preparation", "artifact": "scope_and_witnesses", "producer_session": scope["producer_session"], "actual_turn": 5}
    # 1) candidate tree == exactly the 22 new_files
    new_files = sorted(scope["new_files"])
    present = sorted(p.relative_to(REPO).as_posix() for p in CAND.rglob("*") if p.is_file())
    rep["candidate_tree"] = {"expected_n": len(new_files), "present_n": len(present), "missing": sorted(set(new_files) - set(present)),
                             "unexpected": sorted(set(present) - set(new_files)), "exact": set(new_files) == set(present)}
    # 2) all immutable witnesses unchanged (2383) + protected external (25) — summarize, list mismatches
    mism, n = [], 0
    for rel, want in W.items():
        p = REPO / rel
        got = sha(p) if p.is_file() else None
        n += 1
        if got != want:
            mism.append(rel)
    ext = {rel: (sha(REPO / rel) == want) for rel, want in scope["protected_external_source_witnesses"].items()}
    rep["immutable_witnesses"] = {"n_checked": n, "n_mismatch": len(mism), "mismatch_sample": mism[:20], "protected_external": ext,
                                  "note": "mismatches, if any, are root-side ledger re-pins (NB-9 pattern) or other sessions' work — never written by this producer (see report.side_effects)"}
    # 3) source inputs pinned by scope (read-only originals actually used)
    used = {rel: {"scope_sha256": h, "live_sha256": sha(REPO / rel), "match": sha(REPO / rel) == h} for rel, h in scope["source_input_hashes"].items()}
    rep["source_inputs_used"] = used
    # 4) the 7 copied originals vs the candidate copies (pre/post)
    copied = ["services/m4_release.py", "services/review_evidence_514.py", "services/commerce_knowledge_v2.py", "services/knowledge_bundle_selector.py",
              "scripts/data_collection/m4_corpus_sample.py", "scripts/data_collection/m4_corpus_load.py", "scripts/indexing/m4_build_index.py"]
    rep["copy_evolution"] = {c: {"original_sha256": sha(REPO / c), "candidate_sha256": sha(CAND / c), "identical": sha(REPO / c) == sha(CAND / c)} for c in copied}
    # 5) no pycache / no BOM in candidate + preparation
    pyc = [str(p.relative_to(REPO)) for p in (REPO / "docs/implementation/M6-B3").rglob("__pycache__")]
    bom = [str(p.relative_to(REPO)) for p in (REPO / "docs/implementation/M6-B3").rglob("*") if p.is_file() and p.suffix in (".py", ".json", ".md", ".sql", ".txt", ".jsonl") and p.read_bytes()[:3] == b"\xef\xbb\xbf"]
    rep["hygiene"] = {"pycache_dirs": pyc, "bom_files": bom}
    # 6) live legacy witnesses (before-state for the plan; never written)
    legacy = ["knowledge/generated/m4/release/corpus_pointer.json", "knowledge/generated/m4/release/index_pointer.json", "knowledge/generated/m4/release/corpus_gate.json",
              "knowledge/generated/m4/release/index_gate.json", "knowledge/generated/commerce_kb_514/release/current.json", "knowledge/generated/commerce_kb_514/release/gate.json",
              "knowledge/generated/m4/release/binding/index__b80e9cc0.binding.json"]
    rep["legacy800_kb53_witnesses_before"] = {f: sha(REPO / f) for f in legacy if (REPO / f).is_file()}
    rep["all_ok"] = rep["candidate_tree"]["exact"] and all(v["match"] for v in used.values()) and not pyc and not bom and all(ext.values()) and not mism
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "scope_and_witnesses.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"all_ok": rep["all_ok"], "tree": rep["candidate_tree"]["exact"], "immutable_checked": n, "immutable_mismatch": len(mism), "inputs_match": all(v["match"] for v in used.values()),
                      "identical_copies": [k for k, v in rep["copy_evolution"].items() if v["identical"]], "evolved": [k for k, v in rep["copy_evolution"].items() if not v["identical"]], "pycache": len(pyc), "bom": len(bom)}, ensure_ascii=False))
    return 0 if rep["all_ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
