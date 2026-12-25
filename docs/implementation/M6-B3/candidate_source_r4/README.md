# M6-B3 candidate_source_r4 — isolated candidate implementation (execution_implementation; report revisions 4→7)

producer_session `session-a6285c77-77d5-42cc-9cf6-8ec0c135787d` · latest actual_turn 3 (revision24 one-line test-fixture repair of the revision23 full-append case; revision23 legacy text-probe typed dispatcher; fresh author) · phase **execution_implementation** · execution_approved **false**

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
| `services/m6_review_provisioning_v2.py` | root anchor (protected path/ownership; **no code-pinned anchor SHA → no hash cycle**), registry membership + tuple + expiry, provisioning driver (one statement per action, `IDENTIFIED BY %s`, **official Doris `SHOW GRANTS` aggregated shape** (revision 7), conditional preflight, per-profile expiry gate, parent-bound profile target, injectable ACL), `FileProfileStore` / `MemoryProfileStore`, atomic immutable `publish_version_dir`. |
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

## revision7 (targeted repair, producer actual5) — ROOT-R6-P1..P3

- **P1 — official `SHOW GRANTS` shape.** The parser now consumes Doris' documented aggregated columns `UserIdentity / Comment / Password / Roles / GlobalPrivs / CatalogPrivs /
  DatabasePrivs / TablePrivs / ColPrivs / ResourcePrivs / WorkloadGroupPrivs` (dictionary **and** tuple rows; entries separated by newlines or `;`, privileges by `,`; documented
  case and NULL/empty normalised). Rules are fail-closed: exact principal `'user'@'host'`; business grants must be `internal.<planned db>.<exact table>: <the account's single
  privilege>`; other catalog/db/table (incl. suffix collisions and extra business tables), db-level/global/catalog/column/resource privileges, explicit roles, unknown privilege
  names, scopes without catalog and malformed entries all refuse. The only allow-listed implicit defaults are the documented `internal.information_schema`/`internal.mysql`
  `SELECT_PRIV` and the `normal` workload-group `USAGE_PRIV` — not a permission for any business object, no f92 expansion. The old invented `UserIdent/Privilege/DbName/…` rows
  are **refused** (`row_shape`), and the fake admins in the tests emit the official shape (primary source: the Doris documentation; no network/DB used). Real server output
  remains unverified until a future probe.
- **P2 — conditional preflight.** When `SHOW DATABASES LIKE` returns no row the planned db is absent and `SHOW TABLES FROM <db>` is **not** issued (a faithful adapter would
  raise `UnknownDatabase`). A preflight query failure is a controlled refusal (`preflight_query_failed`), never read as "absent"; foreign db/table/account still refuse.
- **P3 — per-profile expiry gate.** The initialize permit + action + real clock are re-checked immediately before **each** profile write; expiry after the reader is written
  refuses the writer and records the refused action plus a sanitized partial outcome (`profiles_written: [reader]`, file names only; no profile content). No real profile is
  generated or touched in tests (memory stores / mock ACL).
- Only the 7 authorized paths changed (provisioning, operator, both CLIs, both tests, README); the other 24 candidate files are byte-identical to the frozen revision-6 state.

## revision8 (targeted repair, producer actual8; continued from the interrupted actual6 and the actual7 fixture repair) — formal review10 R7-F1 / R7-F2

- **R7-F1 — staged release coverage by identity.** The mandated staged plan keeps probe-stage (≤3 keys) and full-stage `index_map_loaded` receipts in one durable store;
  `release()` previously summed every attempt (N+3 → `release_incomplete`). Coverage is now derived from complete verified **full-stage** receipts only: status
  `loaded_unpublished|resumed_verified`, `count == distinct == n_rows == len(keys)`, keys == every planned key, batches == all plan batches, same dataset / corpus
  version / index version / plan (identity fields carried on the receipt). Probe and partial receipts never count; repeated full / resume receipts must agree
  (`coverage_conflict` otherwise); chunk receipts must cover every planned key exactly once. No guard removed, no receipt history rewritten.
- **R7-F2 — unknown columns.** A `SHOW GRANTS` dictionary row carrying a key outside the 11 official columns whose value is non-empty (after NULL/empty normalisation)
  is refused before projection with a field-name-only reason (`unknown_nonempty_column:<name>`); explicit NULL/empty extras are tolerated for dict rows; tuple arity is **strict** (any item beyond the 11 official columns refuses, whatever its value).
  All P1 refusals unchanged; P2 absent-db preflight and P3 per-profile expiry re-executed green.

- **actual8 fixture correction (root static diagnostic).** `MemoryReceiptStore.list()` returns a copy; the actual7 negative tests mutated that copy, so the truncated /
  conflicting receipts were never persisted. The staged negative tests now inject bad receipts through the fixture API (`MemoryReceiptStore.items` / `append`) and assert
  that the Operator (`_receipts`) actually sees them before expecting the refusal; each negative uses an isolated Operator / release root and a VALID authority (correct payload)
  so the coverage gate is never masked by the payload gate. Forged COMPLETE-looking full receipts (count / distinct / status / batches / wrong key set) are refused even when a
  genuine complete receipt exists in the same store (coverage_conflict / release_incomplete); receipt-level CV / IV / plan identity forgeries are `foreign_receipt`.

## revision9 (stage-cap repair, producer actual10) — ROOT-R8-PROBE-CAP / review12 R12-1, R12-2

- **Execution scope bound to approved bytes.** A permit record must declare `execution_scope` ∈ {`initialize`, `probe`, `full`}; the anchored registry tuple binds it
  (probe also binds `scope_n_keys` ≤ 3 and `scope_probe_keys_sha256` = the plan's frozen probe keys). `initialize` → provisioning only; `probe` → initialize + the probe stage
  (load/index frozen to the plan probe keys, never widened by caller batches); `full` → all plan batches / resume and does **not** need the probe action. Shared RF sub-actions
  no longer upgrade a probe-only record: `index(full)` requires scope `full`. Enforced in the CLI **before** production adapter construction, at the Operator entry, and again
  at every mutation (together with the real-clock expiry). Missing / unknown / tampered scope or cap, or a record whose scope is not the registry-bound tuple → refused.
- **SHOW GRANTS 16-key named dict (review12 R12-2).** The observed 16-column dictionary shape (5 added fields NULL/empty) keeps the exact privilege rules and is accepted;
  each added field non-empty refuses with the field name only; 11-tuple supported; 16-tuple intentionally refused (no versioned tuple shape implemented).

## revision10 (CLI registry-order repair, producer actual12) — ROOT-R9-CLI-REGISTRY-ORDER / F14-1

- **Registry-first early check.** Before any production adapter is constructed, `m6_execute_cli` validates the record against the **same real `RootAnchor` / `RegistryTrustView`**
  the shared Operator uses: anchored membership (canonical record SHA), registry tuple (plan SHA / CV / IV / execution scope + probe cap keys), finite expiry on the real clock.
  Expected identity values come from the loaded approved plan, never from the record's self-values. A copied record whose scope label was edited to `full` is refused
  (`record_not_approved`) with **0 adapter factory calls**; well-formed unregistered, registered-but-expired, cross plan/CV/IV and missing/unknown scope records likewise.
  The early check is additive: Operator entry and per-mutation re-checks are retained. Release: registered authority / expiry / tuple checked before adapters; the post-GET
  actual payload/ID validation stays in `Operator.release`. Legitimate init / probe / full-only (no probe action) positives reach the shared Operator unchanged;
  the production empty anchor still refuses with 0 factory / 0 connection.

## revision11 (default-admin import repair, producer actual14) — ROOT-R10-DEFAULT-ADMIN-IMPORT

- **Default admin loader API.** `production_adapters._admin_exec` imported `importlib.util as _ilu` and called `_ilu.import_module(...)`, but `import_module` lives on
  `importlib`, so the real initialize-only attempt (actual13, attempt v2) failed on the very first preflight SELECT with `AttributeError` before any connection (0 DDL/DCL,
  0 profiles; attempt consumed). Fixed to `importlib.import_module("services.commerce_metric_expansion.engine")`, retaining the exact `engine.__file__` == live path check,
  the live-source witnesses check before any load, and the temporary real-repo `sys.path` insertion restored in `finally` (the candidate tree is never on `sys.path`).
- **Default-branch regression (no `admin_factory_loader`).** The real standard import machinery loads the exact live engine (public code only; the factory is never
  executed); the existing `engine.default_connection_factory` alone is mocked at the lowest level **before** any call could read private config; secret-open and
  socket-deny guards prove 0 private/config IO and 0 network. Counted: module name/`__file__`, factory calls, `dictionary=True` cursor, execute args, `fetchall`,
  commit only for mutations, connection close per statement, and a controlled `admin_statement_failed` + close on a query exception.

## revision12 (partial recovery, SHOW GRANTS FOR, profile base; producer actual16)

- **`SHOW GRANTS FOR` (ROOT-R11 hold).** `SHOW ALL GRANTS FOR` is rejected by the real server (DatabaseError 1105/HY000, V21). Both `PROV.EXEC_STATEMENTS["show_grants_*"]`
  and `META.SHOW_GRANTS_READER/WRITER` now use `SHOW GRANTS FOR '<user>'@'<host>'`; the fake admins refuse ALL+FOR (they no longer endorse invalid syntax). The strict parser
  policy is unchanged (the real 16 named rows already PASS, incl. documented intrinsic metadata SELECT / normal USAGE).
- **Profile base (once).** `production_adapters` passes the `LOCALAPPDATA` **root** as `base_dir`; `profile_path` appends `CommerceAgent` exactly once (revision11 produced
  `CommerceAgent/CommerceAgent/<file>`); an explicit base already ending in `CommerceAgent` is not doubled. The legacy double layout is only ever *checked for existence*
  during recovery, never written.
- **Owned-partial initialization recovery (`initialize_recovery`).** A distinct execution scope/action (`CANONICAL.recovery_scope/action`), CLI subcommand
  `recover-initialize`, shared `Operator.recover_initialize`. The grant must bind the root owned-partial adoption record (`owned_partial_adoption_path` under repo-relative
  public `docs/`/`Temp/` — never `.env`/credential — plus its 64-hex file SHA, origin attempt id and snapshot SHA); the anchored registry tuple binds these keys; the adoption
  record is loaded by its exact file SHA **before** any adapter (CLI and Operator). A recovery record never admits initialize/probe/full stages and old grants never gain recovery.
  Before any mutation: read-only revalidation of the exact two tables, `SHOW CREATE TABLE` canonical SHA == adoption snapshot, 0 rows, exact two user@host, strict `SHOW GRANTS
  FOR` privilege verification, and all four profile locations (canonical once + legacy double) absent. Mutations: two parameterized `ALTER USER … IDENTIFIED BY %s`
  (process-local secrets), then two exclusive profiles + ACL + public validation; permit + action + real-clock expiry re-checked before each mutation; any failure persists a
  sanitized partial receipt (who was rotated / which profile) and stops — no retry, no cleanup, no CREATE/DROP/GRANT/REVOKE/row DML. Success emits an `owned_initialization`
  receipt linked to the origin partial + adoption SHA + recovery attempt (pending root adoption). Fresh `provision` still refuses an existing DB.

## revision12 continuation (author17) — receipt gate + historical origin plan

- **Rotation gate inside the attempt.** The per-mutation expiry/action gate now runs inside the rotation's `_attempt`: an expired gate records that action as
  failed (`refused_action == alter_user_writer`, 0 SQL for it) while the partial receipt keeps the reader-rotated / 0-profiles facts.
- **Historical origin plan ≠ current plan.** `load_owned_partial_adoption` no longer compares the CURRENT record plan with the adoption's HISTORICAL
  `origin_plan_sha256` (the real root adoption originates from code11 / r7 plan `7d5e…`; any fresh recovery plan differs). The origin plan must be valid 64hex; historical
  ownership is authenticated by the approved adoption file SHA + origin id + snapshot/evidence. The CURRENT plan is validated only against the LOADED plan
  (file SHA == record-bound; registry tuple; Operator) — never from the record's self-value, never relaxed.

## revision13 (DML terminator + profile-plan compatibility; producer actual20)

- **Production DML terminator (ROOT-R12 hold).** The real probe-v2 load was refused `one_statement_per_action`: the frozen text/map `INSERT` templates carried no terminal
  semicolon while the strict `PROV.assert_connector_placeholders` guard requires exactly one. Both executable `EXEC` templates (text + index-map) and the public
  `META.plan_load` template now end with a single `;`. The guard is unchanged (copy-only PROV); multi-statement / quoted-placeholder / `%s`-count / `?` guards are intact.
  Regression: the real `production_adapters._writer_exec` branch runs the real `EXEC`-generated templates through the real guard and the real `META` writer factory with
  only the connector transport mocked (synthetic scratch profiles, never `LOCALAPPDATA`), proving executemany/commit/close, refusals before the cursor, connector-failure
  close, and receipts via the shared Operator.
- **Profile creation-plan / execution-plan compatibility (root design contract).** Existing private profiles bind their accepted **creation** plan (r9); later plans differ.
  A grant may carry the optional pair `profile_plan_binding_path` + `profile_plan_binding_sha256` (both or neither; probe/full only; both are required registry tuple keys).
  After the anchored membership/tuple/expiry/action check and BEFORE any adapter, the public `m6-profile-plan-compatibility@1` record (`approved_for_exact_execution_plan`)
  is read once as bytes with its exact FILE SHA (duplicate-key / traversal / credential-path guards), then the exact accepted owned-initialization root-adoption doc it
  references is loaded by FILE SHA (root/type/status/`initialization_complete`/`profiles_owned`/target/parent/CV/IV/accounts). `profile_creation_plan_sha256` must equal that
  adoption's `execution_plan_sha256` and differ from the current plan; `execution_plan_sha256`, CV/IV, target, parent and corpus/index identity witnesses must equal the
  **loaded** plan (never the grant's or the record's self-values). Only then do the real `META` reader/writer factories validate profiles against the **creation** SHA; every
  gate, source witness, plan identity and receipt keeps the current SHA. Without the pair the strict profile-plan == current equality remains (old profile + new plan is
  refused before any connection). The real root adoption and private profiles are unchanged and unread; the real compatibility record will be created by root after review.

## revision14 (default RF import context; producer actual22)

- **ROOT-R13-DEFAULT-RF-FACTORY-IMPORT-CONTEXT.** The live `review_retrieval._rf_client` performs a lazy bare import
  (`from m4_ragflow_transport import make_bounded_ragflow`) that only resolves while the live `services/` dir — inserted by the live module itself at
  import — is on `sys.path`. The candidate loader restored `sys.path` right after `exec_module` and only then invoked the factory, so the real probe-v3
  index child crashed before any receipt. Fix: `_load_live_module_by_path(..., invoke=...)` runs the factory **inside** the same bounded verified live
  import context and restores the exact `before` path in `finally` on success and failure; no live file, global `sys.path`, env or config is touched.
- **Sanitized unexpected failures.** Unexpected bootstrap / RF / SDK exceptions on the shared `Operator.index` path become a controlled
  `OperatorRefused` (code passthrough for controlled codes, else `index_bootstrap_failed`) plus a public `index_attempt_failed` receipt (current plan /
  CV / IV identity, `error_type`, persisted partial-receipt facts, adapter counts) — type/code only, never `str(e)`, args, bodies or secrets.
- Regression: cold default branch (services path excluded, bare transport absent from `sys.modules`, no `rf_client_loader` injection, real live factory),
  lower env/config reads and bounded transport faked, network denied, private opens guarded; module origins and exact path restoration recorded for the
  success and the factory-exception case; `SYNTHETIC_SECRET` never appears in stdout/receipts; successful shared CLI/Operator index through the production
  writer; RPC failure controlled.

## revision15 (RF create wire contract for server VERSION v1.0.0-484-g70ed4c95d; producer actual24)

- **ROOT-R14 RF create contract.** The running server's create handler (upstream 70ed4c95d, cached public handler/service tests) allowlists exactly
  `name, embedding_model, parser_config, language, permission, parser_id, pipeline_id, pipeline_version_id, parse_type` and REQUIRES `parse_type`
  (BuiltIn = 1) plus a registry-resolvable `parser_id`. The installed SDK 0.26 `create_dataset` sends `avatar/description/chunk_method` (rejected as extra
  inputs) and omits both required fields — the real probe-v4 index was refused before any dataset existed. `RfPort.create_dataset` now sends the validated
  allowlisted payload through the EXISTING instance bounded transport (`self.rf.post`, per-request timeout) with `parse_type=1` and the version-correct
  `parser_id` (`naive` → `general`, the upstream registry's historical alias: a field translation, not a parser-semantics switch; CV / index identity / IV unchanged),
  and builds the real SDK `DataSet` from the response. Server refusals surface as `rf_create_refused` with the numeric operation code only (never the
  message/body/auth); malformed responses fail closed (`rf_create_response_malformed`); no fallback / endpoint discovery / retry; SDK, HTTP and live files untouched.
- **Plan binding.** The exact wire contract is emitted into the plan (`rf_create_wire_contract`) and validated by `load_execution_plan` / the operator
  BEFORE any adapter access (`rf_create_contract_mismatch` on drift or absence).
- Regression: real RfPort + installed SDK object shapes + production META writer; only the network boundary (`requests.*`) is faked by a server that enforces
  the cached allowlist/required rules; the raw outgoing create JSON is asserted; the complete shared CLI index exits 0 / `indexed_unpublished` with 3 docs
  uploaded + parsed, exactly 1 chunk per doc with the planned content SHA, and 3 index-map rows through the production writer + reader readback; rejection and
  malformed responses produce sanitized receipts with no extra requests.

## revision16 (component-scoped parser_config wire translation + readback; producer actual25)

- **ROOT-R15-SCOPED-PARSER-CONFIG-SEMANTICS.** The running server (upstream 70ed4c95d, `DropUnscopedParserConfigKeys`) silently DROPS every flat
  `parser_config` key and merges the general pipeline DSL defaults — the revision15 create forwarded the plan's flat dict, so the planned settings never reached
  the components (delimiters would fall back to newline + punctuation defaults). Fix: `EXEC.PARSER_WIRE_TRANSLATION` pins the DSL component IDs
  (`GeneralChunker:SixApplesFall`, `Extractor:AutoExtractDefault`, `Tokenizer:LegalReadersDecide`, `Parser:HipSignsRhyme`) and the exact translation of the
  legacy logical settings for fixed plain-text `.txt` input: `chunk_token_num` → `chunk_token_size`, `delimiter` → `delimiters=["\n"]`; `layout_recognize` /
  `html4excel` / `raptor` / `task_page_size` are documented as not applicable (pdf/spreadsheet options; no raptor component — extra transforms stay off by DSL
  defaults; legacy batch size) and are VERIFIED by readback rather than assumed. `RfPort.create_dataset` refuses to send any unscoped key; after creation the
  operator GETs the server-APPLIED config and `EXEC.verify_parser_readback` checks the critical settings BEFORE upload/parse; the `dataset_created` receipt
  records the OBSERVED witness + digest and the expected relationship (never a request hash presented as observed). Wrong/missing → `parser_readback_mismatch`,
  no upload/parse, no extra query/retry. The translation is bound into the plan and validated before adapters. CV / IV / index identity unchanged.
- Regression: the fake server models the DROP + DSL-default merge (not an echo); the flat payload is refused client-side (and would be a semantic mismatch);
  the scoped payload + readback drives the full shared CLI index to rc 0 / `indexed_unpublished` / 3 docs / 1 chunk each / map 3; wrong/missing critical settings
  stop before upload with a mismatch receipt; plan translation tamper is refused before adapters; secrets absent.

## revision17 (readback decoder safety + fixture JSON-boundary isolation; producer actual26)

- **ROOT-R16 readback decoder safety (product, OP).** `RfPort.dataset_config` never interpolates a raw server value: top-level must be a dict (`rf_readback_malformed`
  + type), the operation code must be an exact int with bool excluded (`rf_readback_code_invalid` + type), a non-zero code surfaces only as the numeric
  `operation_code=N` (`rf_readback_refused`), `data` must be a list (`rf_readback_malformed`), and it must hold EXACTLY ONE dict entry whose id is the requested
  identity — foreign / extra / empty / non-dict entries are refused (`rf_readback_target_mismatch`), never filtered into success. `RfPort.create_dataset` gets the
  same exact-int code guard. No extra GET / fallback / retry; the raw bounded GET (modern fields) and the critical-setting verification before upload/parse are kept.
- **Fixture JSON-boundary isolation (root counterexample).** The installed SDK `DataSet.__init__` pops unknown keys from the dict it is given; the fake POST
  returned its stored dataset object and `_resp.json()` handed back the same reference, so the production `DataSet(self.rf, data)` construction deleted
  `parser_id` from the fake SERVER state and the later GET readback lacked it. The fake's `json()` now returns a deep-isolated value per call (like a real
  deserialized HTTP body). The server state is never "repaired" on GET; a test proves the stored dataset keeps `parser_id`/`parser_config` after the SDK
  consumed the create response.
- **Suite-order independent lazy assertion.** `test_production_adapters_are_lazy…` compares the process module cache before/after construction (no live module
  registered) instead of asserting a global "absent"; production import behaviour is unchanged.

## revision18 (required-leaf critical projection + authenticated cross-plan RF resume; producer actual28)

- **ROOT-R17 CRITICAL PROJECTION (EXEC).** The real server (probe-v5, root V34 audit) applies the general DSL with extra default fields (tags.tag_file_id,
  metadata.metadata / built_in_metadata, non-empty llm_id, image/table_context_size, parent_child, File/Parser/Tokenizer nodes) that the cached summary
  omitted; the whole-node `==` compared the nested critical SUBSET as a whole object and refused them. `verify_parser_readback` now recursively projects ONLY
  the required expected leaves (presence + exact type, bool is not int, + exact value); extra observed fields outside the projection are tolerated; missing /
  wrong / tampered critical leaves still fail closed with PATH + TYPE only (never an observed value). The witness is the matching projection + the full
  observed-config digest. The rule (`parser_readback_rule`, schema `m6-parser-readback-projection@2`) is bound into the plan and validated before adapters.
- **ROOT-R17 AUTHENTICATED RF RESUME (AUTH + OP + CLI).** A root `m6-owned-partial-probe@2` ownership doc (physical ownership of an existing RF dataset created
  by an earlier plan) may be bound to a probe/full grant through the tuple-bound pair `owned_partial_probe_adoption_path` + `sha256` (both-or-neither;
  registry record sha covers both keys). `AUTH.load_owned_partial_probe_v2` authenticates it by exact FILE sha and checks record_type/status/authority/
  stage, CV/IV/index identity, target, dw_parent, corpus witnesses, probe keys vs the LOADED plan, the RF target snapshot (id/name/model/parser, zero-doc
  state, config digest, critical witness), the raw origin plan bytes SHA (never re-parsed), and the root audit chain pins; the record's self-declared
  authority flags must be false (it is an ownership doc, never a permission). In `Operator.index`, with a valid v2 and no current owned receipt, ONLY the bound
  existing dataset is used: raw GET identity + full config digest + projection + initial zero docs → NEW current-plan `dataset_resumed_verified`
  (created_this_attempt=false, origin + root-adoption links); create is never called; a missing dataset or any drift refuses. Same-plan resumes reuse the
  current owned upload receipts (no duplicate upload/parse). Three plan identities stay apart: credential creation (META profile only) / RF origin (old
  receipt + root owner) / CURRENT (grant + new receipts).

## revision19 (current owned receipts + strict v2 ownership chain + negative-fixture control flow; producer actual29)

- **ROOT-R18 CURRENT OWNED RECEIPTS (OP).** `Operator.index` treats `dataset_created` AND `dataset_resumed_verified` (time-ordered) as the CURRENT owned dataset
  receipts everywhere: a repeated same-plan run after a v2 bootstrap follows the normal owned path (existing upload receipts -> no duplicate upload/parse),
  never re-bootstraps, and the historic zero-document snapshot is only checked on the FIRST bootstrap. Plan filtering / id consistency / missing-owned /
  foreign guards are unchanged; no new create for an owned v2 dataset; no receipt rewrite.
- **ROOT-R18 STRICT v2 OWNERSHIP CHAIN (AUTH).** `load_owned_partial_probe_v2` now reads every pinned public record with the strict helper (path escape /
  credential basename / duplicate keys refused, exact FILE sha) and validates SEMANTIC LINKS to the root doc: the origin receipt (plan_sha256 == RF origin
  r14, CV/IV/id/name/model == root RF_target, observed config digest == root snapshot, status parser_readback_mismatch kept as the physical-creation
  evidence of the old failure — not usability), the historical RAW origin plan (identity / target / parent / corpus / parser_config == current; never the
  current schema loader), the independent readonly review (pass; partial_server_facts identity/config/zero docs == root), the root disposition (pass; same
  facts; created identity / zero docs verified) and the live audit result (0 mutations; rf_target identity; config proof == root snapshot with >= 10 typed
  critical leaves; rf_documents count 0 empty short-page-complete). Exact types: `documents_verified` must be int 0 (bool excluded); the root doc's
  `critical_observed` leaves are type-checked. The record's usable/retry flags stay false (an ownership doc, never a permission).
- **Negative-fixture control flow (tests).** Pre-adapter invalid doc / pair cases (adapters_built 0, factory never called) are separated from post-adapter
  LIVE refusals of a syntactically valid doc (adapters built, bounded read-only, 0 create / upload / parse); every case runs to completion with its exact
  code; the unregistered-pair case keeps the ORIGINAL anchor that lacks the pair. New: same-current synthetic stage=full append proves the SAME dataset id,
  only NEW docs uploaded, owned docs not re-uploaded/parsed, historic zero-doc snapshot not eternal.

## revision20 (TEST / provenance only; producer actual30)

No product change (OP / AUTH / EXEC / META / PROV / execute CLI / live / SDK are copy-only). Fixture corrections: the testAUTH synthetic chain builds the
historical origin plan first, then the origin receipt with that sha, then applies the forgery LAST (never silently repaired); the `chain_sha_tampered`
case expects the exact strict-helper code `owned_partial_probe_audit_result_sha_mismatch`; the lower connector fake models the REAL
`UNIQUE KEY(index_version, corpus_version, review_key)` UPSERT (logical attempted writes counted separately); the full-append assertions express coverage
per stage (probe 3 + full 7 = 10 covered rows) with 7 unique reader rows and a one-to-one key → doc/chunk mapping; negative loops run as per-case subTests.

## revision21 (LIVE negative fixture; TEST / provenance only; producer actual31)

No product change. The four post-adapter LIVE negative cases now share ONE valid, unchanged owner/receipt/chain pair (written once, never overwritten);
each case differs only in its own freshly constructed fake server; the config-drift case mutates the SERVER's applied `parser_config`
(`GeneralChunker:SixApplesFall.chunk_token_size = 256`) while the root doc / origin receipt / chain keep pinning the correct snapshot, so the raw GET
digest check refuses with `owned_partial_probe_config_drift` after adapters were built (0 create / upload / parse / map / resumed receipt).

## revision22 (fake HTTP dataset-URL identity + LIVE fail-fast; TEST / provenance only; producer actual32)

No product change. Root-caused by the static observation: the fake HTTP server keyed `/datasets/<id>/documents` with `path.split("/")[3]`, which is the
literal `documents` (the dataset id is segment 2) — self-consistently wrong for positive uploads, and it hid an injected foreign document (true dataset id),
so a LIVE negative mis-saw zero docs and fell into fake upload/parse + the real 2700 s poll (the revision21 hang). Fixed: both routes use the exact
SDK route regex (`/datasets/([0-9a-f]{32})/documents`); a new lower-fake contract test proves through the REAL SDK objects that uploaded docs carry the
exact requested SYNTHETIC id, that the documents GET returns an injected foreign doc for the SAME id and excludes another id, and that chunk.dataset_id
equals the request path. Every LIVE negative wraps the fake `post` with a fail-fast guard (attempt counter BEFORE any mutation; must end at 0), so an
unexpected create/upload/parse can never reach the poll loop again. No production guard / poll cap / sleep changed; no live case removed; no chunks seeded.

## revision23 (typed legacy TEXT-PROBE @1 dispatcher — same strong contract in AUTH + OP + execute CLI; producer actual2, fresh author session-a6285c77)

Root clarification: the genuine legacy record `docs/implementation/runtime/M6-B3_owned_partial_probe_v3_root_adoption.json` (`m6-owned-partial-probe@1`, status
`owned_text_rows_index_pending`: 3 owned text rows, index map 0, RF historically ABSENT) is bound by the SAME probe pair keys as the @2 doc
(`owned_partial_probe_adoption_path` + `sha256`; source17 probe-5 grant, resume 3 → dataset create). Code22 dispatched EVERY probe pair to
`AUTH.load_owned_partial_probe_v2`, so the @1 record was refused by type. It is NOT the initialization-recovery record (`m6-owned-partial-initialization@1`,
`owned_partial_adoption_*` pair) whose loader/recovery path is untouched and whose review35 B2 coverage never exercised this pair.
- **AUTH typed dispatcher.** `AUTH.load_owned_partial_probe(repo, record, plan_state)` = pair shape → repo-relative public path (docs/ or Temp/ only) →
  exact FILE sha → strict JSON (duplicate keys refused) → dispatch on `record_type`: `@1` → `load_owned_partial_probe_v1` (variant `text_only_v1`,
  `rf_ownership=false`) / `@2` → `load_owned_partial_probe_v2` (variant `rf_partial_v2`, `rf_ownership=true`); unknown/malformed type refuses
  (`owned_partial_probe_invalid`), and a failed variant NEVER falls back to the other. The v1 loader validates — against the ACTUAL @1 fields (flat path
  + separate `_sha256` pins) — type/status/authority/stage, CV/IV, target + dw_parent + probe keys vs the LOADED plan, the historical origin plan SHA
  (text-row origin only, raw 64hex, never re-parsed, must differ from the CURRENT plan) + origin attempt id, text-row proofs (exactly the probe keys;
  every row's metadata CV / parent data version / source data version / batch index vs the CURRENT plan, frozen text sha == in-memory body sha,
  `matches_frozen_record=true`, `body_persisted=false`), row counts (text == rows, map == 0, receipt rows == rows), the historical ABSENT RF snapshot
  (`absent=true`, `returned=[]`, `query_name` == planned dataset; NEVER an adoption of an existing dataset), all authority flags false, and the pinned
  chain by exact sha AND semantic links: load receipt (plan == origin, loaded_unpublished, rows/readback/keys, no problems) → independent review
  (pass / independent reviewer / same producer identity / server facts == rows + RF snapshot + the same receipt) → root disposition (pass, same review
  pin + reviewer + facts) → physical initialization owner (root, `owned_initialized_empty_namespace`, same CV/IV, db, parent data version, tables).
- **OP + execute CLI gates use the same dispatcher** (never a CLI-only bypass), both BEFORE any adapter / private factory. With `@1` the Operator
  holds text-rows-only ownership: `_owned_probe_v2` stays None, so `index` keeps the normal gate — RF absent → fresh create under the CURRENT grant,
  RF existing without a CURRENT owned receipt → `foreign_existing_dataset` (a v1 doc can never adopt an existing RF dataset; never delete/recreate);
  `load --stage probe` resumes/loads the matching text rows. With `@2` the revision18/19 resume path is unchanged.
- **Tests.** Fresh @1 coverage: CLI + shared Operator text load/resume positive, RF-absent full fresh index positive (create once, no resume receipt),
  RF-existing foreign refusal, half-pair / unregistered / wrong type / wrong status / identity / body / receipt / chain negatives with 0 factory builds and
  0 mutations; the REAL ROOTv3 text owner vs the actual CURRENT plan (pure public compat, 0 adapter) and the REAL ROOTv2 + current/r9 binding both
  through the dispatcher; the existing `wrong_type` v2→@1 negative (v2 status kept) still refuses. The 136 existing cases, recovery-initialization pair,
  fake HTTP URL contracts, strict projection decoder and exact negative codes are unchanged (>= 138 total).

## revision24 (one-line test-fixture repair of the revision23 full-append case; producer actual3, same fresh author session-a6285c77; code-only artifact 24)

Revision23's full round ran 142 cases with 141 green and ONE error that was a test-harness typo, not product code: the rename of the new
`LegacyTextProbeV1Tests._scratch` helper had also rewritten line 2111 of `CriticalProjectionAndRfResumeTests.test_v2_same_current_full_append_uses_same_id_and_owned_uploads.run`
to `with self._scratch(dd):`, a method that class never had (the source22 fixture is `with self._scratch_repo_patch(dd):`). Revision24 restores exactly that
one line byte-identically to source22. Nothing else changes: the `_scratch` wrapper stays on `LegacyTextProbeV1Tests` only (no inheritance, no global replace, no
duplicate tests), the production guard, the production RfPort + SDK + META lower-fake paths, the exact statuses, cumulative 7, `coverage [3, 3, 7]` and unique
index-map assertions are untouched, the 142-case baseline (136 + the six legacy TEXT-PROBE @1 positives/negatives) is neither reduced nor skipped, and the other
29 source files are copy-only. Outputs move to `execution_implementation_r21` (docs + Temp mirror); the r20 outputs and the revision23 failed checkpoint stay as recorded.
