# M6-B3 candidate_source — isolated candidate implementation (preparation phase)

producer_session `session-c77b0dfa-e892-458b-9dc0-ae5e717486b6` · actual_turn 5 · phase **preparation** · execution_approved **false**

This tree is the **candidate** copy/evolution of the live review pipeline for M6-B3 (exactly the 22 scope-authorized paths). The live app never imports it;
it never modifies any live file; it never opens admin/RF connections; every write path refuses without an exact root
grant. It is reviewed independently before root issues any execution grant.

## What is here (22 files; all new paths under this directory)

| candidate path | origin | role |
|---|---|---|
| `services/m6_corpus_v2.py` | **new** | FULL accepted-corpus builder: DS02 (hash-verified) + real readonly DW514 association via existing `readonly_factory()` + existing `sql_guard`; acceptance rule `m6-accept-v1`; content-addressed manifest; per-2000 batch mapping + SHA; independent set-based rebuild |
| `services/m6_review_metadata_v2.py` | **new** | new metadata identity (`commerce_kb514_reviews_m6v1`.`m6_review_text_v2` / `m6_review_index_map_v2`, version-keyed), reader/writer accounts, **planned** DDL/GRANT text (placeholders only), profile loader (no fallback), `Grant` gate, keyset reader, no-DELETE load plan, RF index action plan |
| `services/m4_release.py` | copy→evolved (r1–r3) | live signatures intact + **requires explicit non-live `release_dir`**; r3: the two legacy-compat `sys.path.insert(0, REPO/services)` sites are gone (D6 snapshot must be passed explicitly or an explicit live repo bound via `_bind_live_repo_for_d6_bridge`); m6-section helpers renamed `_m6_sha_obj` / `_m6_read_json` / `m6_before_after_drift` so no legacy helper is shadowed; **adds the version-specific API (m6 section)**: `versions/<kind>__<v8>/` pointer/manifest/binding, version records with `auth_sha256`; r2: `verify_authority`/`write_version`/`read_version_with_authority`/`move_current` **require an anchored trust view** (record sha in the root policy + tuple + expiry) — `authority=='root'` is shape, not trust; no mutable global pointer; live release dirs refused |
| `services/review_evidence_514.py` | copy→evolved (r1+r3) | existing `load_verified_corpus_514` / `index_mapping_514` unchanged; **adds** `load_corpus_v2_pinned(...)`; r3 (IC8/NB-R2-2): the copy **did** insert candidate root/services/etl into sys.path at import and imported `m4_release` bare — now `m4_release` is loaded by file path (same-dir candidate copy) and nothing is ever inserted |
| `services/commerce_knowledge_v2.py` | copy→evolved (r2) | KB53 reader/authority; r1 copy was byte-identical but **inserted the repo root into sys.path at import** (RC8 finding); r2 removes the insertion and requires an explicit `repo` (`REPO_REQUIRED`); all KB53 authority/bundle/pin checks unchanged |
| `services/knowledge_bundle_selector.py` | copy→evolved (r1+r2) | adds third pin namespace `kb514_reviews` (+ `reviews_pin()`); r2: the r1 copy still inserted **candidate_source** into sys.path to import `agent.unified.contract` (RC8) — now the live contract module is loaded by file path from an **explicit** `_bind_live_repo(repo)`; unbound → `LIVE_REPO_NOT_BOUND`; `legacy` / `kb514` validation unchanged |
| `services/m6_authority_v2.py` | **new (r2 helper)** | root trust anchor: production trust = pinned immutable policy file (sha `468d2409…`, approvals **empty**); authority/grant accepted only if record sha ∈ anchored list + tuple match + `now < expires_at` (aware ISO; `now >= expiry` refused); `FixtureTrust` is in-memory and never reachable from the production CLI |
| `scripts/data_collection/m4_corpus_sample.py` | copy→evolved | no import-time live paths, no sys.path insertion, admin helper → refusal stub; entry `main()` only does `--build-full-corpus` (offline, read-only); live `--probe/--build/--recompute` refused |
| `scripts/data_collection/m4_corpus_load.py` | copy→evolved | **the two legacy `DELETE FROM m4_review_sanitized_text` sites are gone from the candidate path** (live body kept as `_LIVE_REFERENCE_main_DELETE_REPLACES_LEGACY_TABLE`, never called); `main()` = dry-run → `m6_review_metadata_v2.apply_load` (new db, version-keyed, batch INSERT, failed batch never published) |
| `scripts/indexing/m4_build_index.py` | copy→evolved | `.env` reading removed (`_rf_parts` → refusal; bounded client only via existing client internals, injected); legacy backup→DELETE+INSERT `_load_index_map` kept only as `_LIVE_REFERENCE_…` (never called); `main()` writes the index action plan, refuses `--build/--freeze/--check` without grant |
| `ops/reviews/m6_reviews_cli.py` | **new** | unified candidate entry: `build-corpus` (real offline), `plan` (zero connection), `apply`/`index` (refuse), `read` (pinned version dir); explicit `--repo/--out-dir`; live/frozen paths refused |
| `tests/test_m6_review_corpus_v2.py` | **new** | SYNTHETIC policy fixtures + **real DW514** corpus verification |
| `tests/test_m6_review_metadata_v2.py` | **new** | SYNTHETIC (fake connectors): plan text, grant gate, profile validation, zero-connection refusals, version-keyed paging, load plan |
| `tests/test_m4_multi_version_release.py` | **new** | SYNTHETIC fixture trees: pointer moves / old pin readable / forged authority / wrong pin / drift / path escape / live dir refusal / selector namespaces |
| `__init__.py` ×7 | **new** | package markers |

Read-only originals (never copied-forward semantics changed, never modified): `scripts/data_collection/m4_corpus_common.py`, `02_reviews.py`
(DS02 sanitizer), `services/sql_guard.py`, `services/commerce_metric_entry.py`, `registry20.py`, `review_index.py`, `m4_ragflow_transport.py`,
`review_retrieval.py` (`_rf_client` — the only sanctioned way to obtain a bounded RF client), live `m4_release.py`/`review_evidence_514.py`/
`commerce_knowledge_v2.py`/`knowledge_bundle_selector.py`.

## Running (own process; explicit parameters; never from the live app)

```
python -B -X utf8 docs/implementation/M6-B3/candidate_source/ops/reviews/m6_reviews_cli.py build-corpus --repo <repo> --out-dir <scratch>
python -B -X utf8 docs/implementation/M6-B3/candidate_source/ops/reviews/m6_reviews_cli.py plan          --repo <repo> --out-dir <prep> --corpus-dir <scratch>/corpus
python -B -X utf8 docs/implementation/M6-B3/candidate_source/ops/reviews/m6_reviews_cli.py apply|index   --repo <repo> --out-dir <scratch>   # → REFUSED grant_required (0 connections)
python -B -X utf8 -m unittest discover -s docs/implementation/M6-B3/candidate_source/tests -p "test_*.py" -v
```

## Identity separation (always)

raw source identity = Olist CSV SHA `012b61c7…` (review_key prefix) + DS02 JSONL SHAs · DW parent = registry20 `parent_514` (db / data_version /
manifest sha) · corpus identity = content-addressed `corpus_version` · index identity = content-addressed over corpus+parent+chunk_spec ·
dataset/doc/chunk IDs = server-assigned, **None/pending** until public GET receipts. The legacy 800 corpus keeps its own D6 identity (`b1bc516f…`);
nothing rewrites it to 514.

## Not done here (by design)

No profile/account/db/table created, no DDL/DML/GRANT executed, no RF dataset/doc/chunk created/uploaded/parsed, no embedding/model calls,
no KB53 publisher use, no live pointer/gate/pin movement, no B5 integration. See `docs/implementation/M6-B3/preparation/execution_plan.json`
for the exact planned statements and API actions.

## revision2 (RC1–RC10) — what changed and why

- **B-1** map table key is a leading prefix: `UNIQUE KEY(index_version, corpus_version, review_key)`; text identity stays `(corpus_version, review_key)`.
- **B-2** Doris canonical privileges: reader `SELECT_PRIV` on both tables; writer `LOAD_PRIV` on both tables (verification runs through the reader identity → writer needs no `SELECT_PRIV`); `CREATE/DROP/ALTER/GRANT/ADMIN/NODE/EXPORT` never granted; `SHOW ALL GRANTS` readback steps in the plan. (`TEXT` is a Doris `STRING` alias — unchanged.)
- **B-3 / B-4** authority and execution grants are trusted only by record-hash membership in the immutable root policy (`docs/implementation/runtime/M6-B3_preparation_trust_policy_r2.json`, sha pinned in `m6_authority_v2.py`; **approvals empty** → nothing is approved); timezone-aware `expires_at`, `now >= expiry` refused, naive/malformed refused, checked **before any connection**; production CLI `read` requires `--authority` and always resolves the production trust (never a fixture).
- **B-5** map reader filters by `index_version` AND `corpus_version` before keyset paging; rows keyed `(index_version, review_key)`; IV1/IV2 on the same corpus read back separately; duplicate/cross rows refused.
- **B-6** explicit `parser_config` and `.txt` doc naming are part of the deterministic index identity (new prospective `index_version`; r1's `1c903846…` is superseded honestly); ragflow_sdk 0.26 `list_documents/list_chunks` are list-only → short-page completion + stable-identity dedup (unstable pagination refuses); per-batch doc-name subset counts + cumulative counts; one-chunk-per-review is **proven by enumerating chunk ids/content sha**, not assumed; server behaviour remains **unverified** → a future bounded parser probe gate precedes batch 0.
- **NB-1** initialization phases + foreign-object existence preflight + owned-receipt resume + rollback bounded to newly owned objects.
- **NB-2/3** `execution_plan_sha256` = exact file sha (receipt file, no self-reference); sys.path claims corrected (two copies did insert paths — fixed); producer source snapshot vs consumer binding stay distinct (B5 needs its own grant).
- **Process deviations from r1 are preserved verbatim** in `preparation_r2/execution_report.json` (live release/x probe, extra helper, pycache, 3 test children); r2 runs exactly 2 test child processes.

Legacy compatibility note: the `legacy`/`kb514` pin paths and the KB53 reader checks keep their live semantics; candidate modules run only in their own process with explicit parameters and are never imported by the live app.

## revision3 (execution_implementation) — IC1–IC13

New files: `services/m6_review_execution_v2.py` (bounded real executor), `services/m6_review_provisioning_v2.py` (root anchor + provisioning driver + atomic publication), `ops/reviews/m6_execute_cli.py`, `tests/test_m6_review_execution_v2.py`, `tests/test_m6_review_provisioning_v2.py`.

- **Trust (IC5)**: production trust is the protected root anchor `docs/implementation/runtime/M6-B3_ROOT_TRUST_ANCHOR.json` (fixed path/ownership, SHA pinned by the root scope, **not a cryptographic signature** — stated plainly). The repository root is **derived from the module location**; `--repo` pointing elsewhere is refused (`repo_redirection_refused`). `execution_registry`/`release_registry` are `null` now → every real new authorization is refused (`registry_not_anchored`). Registry paths are sandboxed to `docs/implementation/runtime`, their exact file-byte SHA comes FROM the anchor, records are approved by canonical-record SHA + tuple + finite expiry. No caller policy/sha substitution, no FixtureTrust/injected clock in production. Anchor evolution is root-only (archive old bytes → new scope).
- **Plan binding (IC2)**: the grant binds the TOP `execution_plan.json` exact file SHA; subplans (load / index actions / identity / statements) are independently re-hashed on load and compared; no mutable `plan_sha` field is ever an expected value; expected CV/IV come from the approved plan (NB-R2-3).
- **Load (IC3)**: exact batch keys carried end-to-end; missing/unexpected records refuse before connection; mysql.connector `%s` only; per-batch **reader** readback of exact keys/count/distinct/version/text-SHA/source/parent/batch before `loaded_unpublished`; idempotent resume verifies existing rows and never DELETEs/replaces; failed readback stops unpublished with true attempt receipts.
- **RF (IC4 / NB-R2-1)**: list-only pagination enumerates **unique actual IDs**; same display_name under different IDs is a collision (refused, not deduped); stalled/duplicate pages and caps are explicit; per-batch subset vs cumulative union; one chunk per review proven by enumerating chunk IDs + content SHA; every mutation (incl. `async_parse_documents`) requires its exact grant action + expiry before invocation.
- **Release authority (IC6)**: pre-index execution permit ≠ post-GET release authority. Final approval binds a non-circular release **payload digest** (actual dataset/doc/chunk IDs + metadata/source binding + parent/CV/IV; auth envelope fields excluded). binding content, pointer.binding_sha and manifest are verified against the approved payload — swapped bindings/datasets refuse even with self-consistent local hashes.
- **Publication (IC7)**: full-64 version identity; 8-char prefix collision refused; exclusive staging → atomic rename; same version+bytes idempotent; different bytes never overwrite; failed staging leaves no partial dir.
- **Provisioning (IC9)**: only under a future exact initialization permit; admin connection comes internally from the existing `engine.default_connection_factory` (never invoked in this phase, never `.env` read here); fixed new db/2 tables/2 users; SELECT_PRIV reader / LOAD_PRIV writer; SHOW ALL GRANTS incl. roles/wildcards; secrets generated internally; exactly two NEW profiles created exclusively (0600), existing → refused; foreign objects → refused; owned receipt pending root adoption.
- **Label note (NB-R2-4)**: the `authority` string is intentionally not consulted — trust is anchored-record membership only; a future policy must not rely on the label.
- **Process (IC12)**: exactly ONE test child process for the whole phase (combined in-process runner: 5 suites + in-process CLI `main()` probes); all launches logged with argv/start/end/exit/deadline. r2's 16-launch deviation is preserved verbatim in the reports, not retro-authorised.
