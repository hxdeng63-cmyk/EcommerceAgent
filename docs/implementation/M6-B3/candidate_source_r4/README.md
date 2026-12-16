# M6-B3 candidate_source_r4 — isolated candidate implementation (execution_implementation, revision 4)

producer_session `session-97d04c99-5270-4a8a-b1b7-a1de45995953` · actual_turn 2 · phase **execution_implementation** · revision 4 · execution_approved **false**

This tree is the r4 **isolated** copy/evolution of `candidate_source` (the r3 tree is frozen: the original independent reviewer still reads it; nothing there is modified).
Exactly 31 paths: 29 byte-identical copies of the r3 sources at copy time (11 of them `copy_only` and still byte-identical: the 8 `__init__.py` markers,
`m4_corpus_sample.py`, `m6_corpus_v2.py`, `test_m6_review_corpus_v2.py`), 18 evolvable copies, plus 2 new files
(`services/m6_review_operator_v2.py`, `tests/test_m6_review_operator_v2.py`). The live app never imports it; no live file is modified;
no admin/DB/RF/profile write happens in this phase — the protected root anchor has `execution_registry = release_registry = null`, so every real
call refuses `registry_not_anchored` **before any adapter is constructed**.

## What is here

| path (under `candidate_source_r4/`) | role |
|---|---|
| `services/m6_review_operator_v2.py` | **new r4 — the ONE shared real operator.** `Operator.provision / load / index / release / spot_check` are used by the production CLI **and** by the fixture tests (fixtures inject only the lowest-level IO adapters). Production adapters are lazy: admin = existing `engine.default_connection_factory` (internal env), writer/reader = the two NEW profiles, RF = existing `review_retrieval._rf_client`; `live_source_witnesses` are verified before any live module is loaded. |
| `ops/reviews/m6_execute_cli.py` | production CLI: `plan` (zero connection) · `provision` · `load --stage probe\|full` · `index --stage probe\|full` · `release` · `spotcheck`. Registry null → refuse before adapters; otherwise **dispatches to the operator** (no unconditional `actual_execution_not_authorized`, no fixture switch, no injected clock). |
| `ops/reviews/m6_reviews_cli.py` | plan builder (r4 sections: `inputs` witnesses, deterministic `probe`, subplan digests, live/candidate witnesses, commands, stages, budget) + `read` (anchor-backed trust) + `apply/index` → `delegate_to_execute_cli`. |
| `services/m6_review_execution_v2.py` | plan binding (file SHA + independently recomputed subplans incl. `inputs`/`probe`), input witnesses, exact-key load plan, apply with **idempotent resume** + per-batch reader readback, index-map plan/apply, unique-ID pagination, one-chunk proof, mutation gate (real clock), post-GET release payload + reader-side reconstruction. |
| `services/m6_review_provisioning_v2.py` | root anchor (protected path/ownership; **no code-pinned anchor SHA → no hash cycle**), registry membership + tuple + expiry, provisioning driver (one statement per action, `IDENTIFIED BY %s`, Doris `SHOW ALL GRANTS` table shape, parent-bound profile target, injectable ACL), `FileProfileStore` / `MemoryProfileStore`, atomic immutable `publish_version_dir`. |
| `services/m6_review_metadata_v2.py` | identities, plan text (no `IF NOT EXISTS`), `%s`-only `plan_load` with keys, `load_m6_profile(store=…)` (parent trio required), `Grant` gate, keyset reader; direct `apply_load` → `operator_required`. |
| `services/m6_authority_v2.py` | `CANONICAL` names (shared by every module + CLI; asserted by a test), `record_sha256` (both self-hash keys excluded), `RegistryTrustView` (anchor-backed trust; release registry tuple must bind `release_payload_sha256`). |
| `services/m4_release.py` | m6 section: **full64** version dirs (8-char prefix collision refused), exclusive staging → atomic rename, immutable/idempotent; `read_version_with_authority` recomputes the payload from manifest+binding and refuses substituted dataset/binding even when local hashes are self-consistent. |
| `services/m6_corpus_v2.py`, `scripts/data_collection/m4_corpus_sample.py`, `tests/test_m6_review_corpus_v2.py`, `__init__.py` ×8 | **copy_only** — exact r3 bytes (SHA verified). |
| `services/commerce_knowledge_v2.py`, `knowledge_bundle_selector.py`, `review_evidence_514.py`, `scripts/data_collection/m4_corpus_load.py`, `scripts/indexing/m4_build_index.py` | r3 copies with r4 notes/delegation (no sys.path insertion; legacy bridges explicit). |
| `tests/test_m6_review_operator_v2.py` | **new r4** — the full positive chain on the SAME operator path with fake IO (real SDK 0.26 data classes), negative paths, production-CLI refusals, canonical names, lazy adapters. |
| other tests | r3 suites updated for r4 semantics (resume, full64 dirs, payload binding, `%s`, parent-bound target, mock ACL — **no icacls / no nested subprocess**). |

## Trust model (plain)

* Trust = the **protected root-owned file** `docs/implementation/runtime/M6-B3_ROOT_TRUST_ANCHOR.json` (fixed path/ownership, schema/issuer/stage/`trusted_repository_root`
  checked; NOT a cryptographic signature). The candidate derives the repository root from its own location and refuses `--repo` redirection.
* The anchor names the execution/release registries (path under `docs/implementation/runtime` + **file-byte SHA from the anchor**). Records are approved by
  canonical-record SHA + registry tuple + finite expiry (re-checked with the real clock before **every** mutation). Null registries approve nothing.
* r4 change: the code no longer pins the anchor's file SHA. Pinning it created a cycle (code → anchor → registry → plan → code) that would force a code change
  (and a new plan/registry) whenever root activates a registry. Between an independent PASS and root activation of the exact registry **no code change is needed**.
  Anchor evolution stays root-only (archive old bytes → new scope).
* Release authority (post-GET) is separate from the pre-index permit: the release registry tuple must bind `release_payload_sha256` — the digest of the actual
  dataset/doc/chunk IDs + metadata/source binding + parent/CV/IV (auth envelope excluded → no hash cycle).

## Running (own process; explicit parameters; never from the live app)

```
python -B -X utf8 docs/implementation/M6-B3/candidate_source_r4/ops/reviews/m6_reviews_cli.py plan --corpus-dir docs/implementation/M6-B3/preparation/corpus --out-dir <out>
python -B -X utf8 docs/implementation/M6-B3/candidate_source_r4/ops/reviews/m6_execute_cli.py plan --plan <out>/execution_plan.json --out-dir <out>
python -B -X utf8 docs/implementation/M6-B3/candidate_source_r4/ops/reviews/m6_execute_cli.py load|index|provision|release …   # → REFUSED registry_not_anchored (0 adapters)
python -B -X utf8 -m unittest discover -s docs/implementation/M6-B3/candidate_source_r4/tests -p "test_*.py" -v
```

Scratch for tests: `Temp/kb514_author/M6-B3/execution_implementation_r2/scratch` (author's allowed output dir; auto-cleaned).

## Future staged execution (all under separately reviewed exact permits; see `execution_plan.json`)

`initialize` (admin via the existing factory; 2 new profiles) → `probe` (≤3 deterministic batch-0 keys, text + index; reused in batch 0) → root review/adoption
→ `full` 22 batches (no admin) → `spotcheck` → post-GET release approval (`release`; full64 version dir; **no current pointer move** — B5 decides) → the separate
854 post-index audits. Server behaviour (one chunk per doc, content SHA, `run` values) is **UNVERIFIED** until the probe.

## Not done here (by design)

No profile/account/db/table created, no DDL/DML/GRANT executed, no RF dataset/doc/chunk created/uploaded/parsed, no embedding/model calls, no KB53 publisher use,
no live pointer/gate/pin movement, no B5 integration, no real registry/authority/owned receipt created.
