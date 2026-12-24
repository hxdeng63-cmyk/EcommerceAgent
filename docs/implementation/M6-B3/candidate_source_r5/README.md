# M6-B3 candidate_source_r4 — isolated candidate implementation (execution_implementation; report revisions 4→7)

## C01 评论配置兼容

V1.0.0 交付分支从 source32 冻结候选采纳此目录，保留原脚本入口。通过完整校验的 `probe` 和 `full` 执行许可可携带配置兼容绑定。旧配置创建计划的 SHA-256 仅供本次操作的 reader 和 writer 工厂使用。执行计划、回执和发布标识继续使用当前执行计划。

分窗执行在许可和窗口控制通过后，先校验绑定当前计划的 reader 与 writer 配置，再调用 RAGFlow。预检不会连接数据库，后续每次连接仍重新校验配置。发布独立核验 release 权限，使用绑定当前计划的 reader 重读映射和精确总量。配置与当前计划不匹配时返回 `PLAN_SHA_MISMATCH`，发布目录和发布回执均不会创建。

在仓库根目录使用安装了 `mysql-connector-python` 的 Python 运行离线回归。最后一个参数为尚不存在的临时目录。脚本为测试创建隔离副本，并生成合成授权、评论、数据库行及 RAGFlow 文档。

```sh
python -I -B -X utf8 tests/m6/c01_profile_compatibility.py Temp/c01-replay
```

下方记录保留历史候选背景。C01 离线验证不授予实际执行或发布权限。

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

## revision25 / source25 / candidate_source_r5 (bounded full index-map + typed owned-three resume @3 + resumed-dataset release; fresh author session-c9452ba9, actual2, code_producer_actual_turn 2)

Three repairs of the actual-scale observation `M6-B3_full_mapping_repair_root_observation.json` (d71e23a9…), each keeping its identity chain explicit. The
four identities stay separate: private credential creation (r9, factory-internal only), RF physical creation (r14), the three documents + map rows origin
(r21, plan bf0021…), and the NEW current plan (r22, this revision). Same namespace / CVIV / index semantics / owned dataset id / config 8bfba0af…; no
create / delete / recreate / foreign-document adoption; the data-identity algorithm is untouched.

1. **Bounded index-map (EXEC `m6_review_execution_v2.py`)** — `build_index_map_plan` still describes the WHOLE map (rows / expected / insert sql) but
   exposes `subbatches` of at most `INDEX_MAP_SUBBATCH_MAX = 2000` keys, each with its own pre-read `readback_sql`, `counts_sql` (`COUNT(*)` + `COUNT(DISTINCT
   review_key)`) and args — the whole-map `readback_sql/counts_sql` exist only for maps ≤ 2000 keys (API small-sample compatible). `apply_index_map`
   iterates the subbatches: bounded pre-read, strict resume check, the real clock/grant `guard(now)` immediately BEFORE every INSERT sub-batch, INSERT ≤ 2000
   rows, bounded per-key readback (count == distinct == len, every key exactly once with the expected order_id/doc_id/chunk_id/dataset_id and status
   `indexed`). On `require_exact_total` (the operator's `full` stage) one extra global `SELECT COUNT(*), COUNT(DISTINCT review_key)` with only the 2
   version parameters (no IN list) must equal n_rows. Any failure stops with the completed / failed / mutated sub-batch positions, rows inserted and
   `mutation_attempted` (never delete / overwrite / claim full success). The operator still writes exactly ONE `index_map_loaded` per stage after the
   whole map applied (all keys, all batches, count == distinct == n_rows) — the release rule rejecting partial / truncated "full" receipts is unchanged.
2. **Typed `m6-owned-partial-probe@3` (AUTH `m6_authority_v2.py`)** — the same tuple-bound registry pair (`owned_partial_probe_adoption_path` + `…_sha256`)
   now dispatches a third typed variant (variant `owned_three_v3`): a root-signed record whose every pin is verified against the public chain — the
   REAL r21 origin plan (raw file sha, never the current plan), the SAME owned dataset (id / name / embedding / parser / observed config digest 8bfba0af… /
   typed critical leaves), exactly three owned documents with one chunk each (doc / chunk ids + content / body / header shas == the probe keys), the
   13 origin receipts by RAW file sha (1 resumed / 3 uploaded / 3 parse / 3 chunked / 1 map-loaded / 1 load_batch / 1 load_plan) with per-kind semantic
   links back to the dataset / docs / keys / plan, the root F6 physical facts record, the independent review (verdict pass, every typed flag, 0 mutations,
   reviewer != producer) and the root disposition — plus all authority flags false. Any half pair / wrong sha / unknown type / foreign dataset / config /
   chunk / receipt / F6 / review / disposition link refuses with its exact code and never falls back to another variant. The root FACTS record type
   (`m6-owned-completed-three-review-probe-root-facts@1`) is only an upstream fact — passing it as the pair is refused. The loader returns the 13-entry
   `origin_receipt_allowlist` of raw (name, path, file_sha256); the ROOT record itself is signed only after this code freeze (proposal + machine schema +
   SYNTH fixture in `execution_implementation_r22`; nothing live is written here).
3. **Operator (`m6_review_operator_v2.py`)** — `FileReceiptStore.binding_view(name)` exposes the file name + RAW sha binding; `_receipts` accepts an
   origin receipt ONLY by exact (name, raw sha) allowlist match inside the authenticated @3 context (and, for same-plan repeat / full append / release,
   inside the allowlist embedded in a CURRENT `dataset_resumed_verified` receipt that passes its own digest / count check); every other old-plan record
   is still `foreign_receipt`; new receipts always carry the current plan identity. `index()` on the @3 path verifies the dataset LIVE (id / name /
   config digest / parser readback), enumerates exactly the three owned documents (no foreign), proves one chunk per document with the owned chunk id and
   content sha, writes ONE current `dataset_resumed_verified` (created_this_attempt false, origin r21 plan, allowlist digest, root adoption sha) and then
   reuses the allowlisted origin upload / parse / chunk receipts — no re-upload / re-parse / new create. `release()` accepts `dataset_resumed_verified`
   ONLY with the complete lineage (root_adoption_sha256, origin_execution_plan_sha256 ≠ current, origin_attempt_id, parser_readback verified,
   created_this_attempt false, and the v2 origin-created-receipt pair OR the v3 allowlist digest + count); forged / truncated full receipts are still
   refused and no `dataset_created` is ever fabricated. The execute CLI shares the same dispatcher (the registry membership / tuple / expiry / current plan
   gate runs before any adapter is built).
4. **Builder (`m6_reviews_cli.py`)** — new r22 plan: record type `m6_execution_plan@25`, revision 25 / candidate_revision 5 / source_revision 25,
   producer session-c9452ba9… actual 2, code_producer_actual_turn 2, witnesses = the 31 r5 files; the r21 plan (bf0021…) is never rewritten.
   Tests: `test_m6_authority_v2.py` (+2 real-chain @3 tests), `test_m6_review_execution_v2.py` (+4 bounded sub-batch tests incl. a 42687-row fake
   map), `test_m6_review_operator_v2.py` (+ owned-three resume over the production operator / RfPort / fake HTTP, 42687-row full-scale bounded INSERT /
   IN, second-sub-batch failure / expiry never producing a full receipt, dup / missing / wrong-sha readback, resumed-dataset release positives /
   negatives). Scratch under `Temp/kb514_author/M6-B3/source25_r5_fresh_author2`; 22 copy-only files keep their r4 bytes.
Logged verification (3 serial children, full3 exit 1): 157 tests, 3 failures + 1 error — ALL FOUR in test fixtures / assertions, none in a product path
(root qualification `M6-B3_source25_full3_root_observation_qualification.json`: "negative_fixture_did_not_remove_any_record"); the run stays recorded as FAILED.

## revision26 / source26 / code26 (test-fixture + plan-provenance repair; same author session-c9452ba9, actual3, code_producer_actual_turn 3, layout 5 unchanged)

Fixture + provenance follow-up ONLY (scope `M6-B3_source26_author3_scope.json`): no business behaviour changes; the AUTH / EXEC / OP core and
`test_m6_review_execution_v2.py` stay byte-identical (26 copy-only files). The source25 full3 failure is not rewritten — its 3 failures + 1 error are
repaired at their real cause:

1. **`test_m6_authority_v2.py`** — the `receipts_12` negative now REALLY drops one origin receipt: `_synth(drop_receipt=(kind, ordinal-within-kind))`
   locates the receipt programmatically (the source25 fixture compared `("load_plan", 0)` with the GLOBAL list index, matched nothing and silently produced a
   valid 13-record chain), asserts exactly one receipt of that kind is gone and its file absent from the scoped copy, and the test asserts `len == 12`
   BEFORE the production loader is called (expected `owned_partial_probe_origin_receipts_invalid`; the production guard itself is unchanged). Every
   negative row runs under `subTest` so one failing row can never hide the later rows; every expected code is unchanged. The live scratch moves to the
   CURRENT scope dir `Temp/kb514_author/M6-B3/s26_a3` (the source25 assertion on the old live dir is replaced; nothing is written into the old tree).
2. **`test_m6_review_operator_v2.py`** — `_posts` returns a list, so the strict zero-create / zero-upload / zero-parse assertions compare `len(...)`
   (still 0, 0, 0 / 0, 0, 0, 0 — nothing loosened). The release positive no longer uses a hand-built resumed receipt: the CURRENT cross-plan
   `dataset_resumed_verified` record is GENERATED by the production path (typed @3 chain → production CLI probe resume → operator-written receipt → full
   stage through the same operator → published, 0 `dataset_created`), and every certification field of that real record is tampered on a copy (field
   provably present before, provably changed after) → `resumed_lineage_incomplete`; an UNROOTED fixture that never carried the fields is refused the
   same way and is labelled as such (not as a tamper); the legacy @2-shaped lineage stays accepted; truncated / subset-claiming full receipts and
   probe-only stores stay refused (`release_incomplete` / `coverage_conflict`).
3. **Builder / execute CLI (metadata only)** — new r23 plan `m6_execution_plan@26` (receipt `@26`): revision 26 / source_revision 26 /
   candidate_revision 5 / producer session-c9452ba9… actual 3 / code_producer_actual_turn 3, witnesses = the CURRENT 31 r5 files (the five evolved files
   at their code26 bytes, the other 26 at their frozen bytes). CV / IV / index_identity / accepted 42687 / 22 batches / owned RF dataset id are the same
   as r21 / r22. Four identities kept apart: private credential creation (r9, factory-internal, never read), RF physical creation (r14), three-document +
   map origin (r21, 13 origin receipts byte-identical), NEW current plan (r23). The r22 plan / report / all failed-run evidence stay read-only; the
   typed @3 proposal + machine schema remain root-unsigned (validated in-child by the production AUTH loader against the real public chain + a SYNTH record).

## revision27 / source27 / code27 (F20 release-resume fix + fixture repair; same author session-c9452ba9, actual4, code_producer_actual_turn 4, layout 5 unchanged)

Scope `M6-B3_source27_author4_scope.json` (root assessed the source26 failure first: independent Factual9 review FAIL; root adopted the bounded failure
classification, NOT the code). Six owned files evolve (README, builder, execute CLI metadata, `m6_review_operator_v2.py`, `test_m6_authority_v2.py`,
`test_m6_review_operator_v2.py`); the production AUTH / EXEC cores, `test_m6_review_execution_v2.py` and the remaining files stay byte-identical (25 copy).

1. **F20 — release over an authenticated history (OP, minimal)** — `_dataset_receipts` used every row that the allowlist-aware `_receipts` returned,
   so the historical r21 `dataset_resumed_verified` row (plan_sha256 = r21) was judged AGAIN as if it were a CURRENT resume record and refused with
   `resumed_lineage_incomplete` although the correct current record sat beside it. Fix: `_current_receipts` first validates every foreign binding
   through `_receipts` (unchanged strictness: unauthenticated foreign rows still → `foreign_receipt`), then only CURRENT-identity rows take part in the
   CURRENT release qualification (`_dataset_receipts`: history kept verbatim, never counted, never deleted, plan_sha256 never rewritten). The historical
   origin plan sha is carried per allowlist entry (`_effective_allowlist` → `{(name, raw sha): origin plan sha}`), so an allowlisted file whose JSON
   `plan_sha256` differs from the authenticated origin is refused. Same dataset id, current root grant, complete authenticated origin chain, complete
   full key / batch / chunk-SHA coverage, single dataset, final release authority and the "truncated full beside a complete record" refusal are unchanged.
2. **Fixtures that really change what the row intends (tests only; no assertion relaxed)** — `_synth` builds a valid BASELINE first and mutates only the
   intended layer (record / F6 facts / review / disposition / one selected origin receipt); the receipt selector is `(kind, ordinal within kind)`, in-place
   and returned mutations are both honoured, the mutated file is written with canonical JSON, every row asserts its intended hits (> 0) and that every
   other origin file is byte-identical to the real one before the production loader runs; `receipts_12` really drops one of 13 → 12 (asserted) first.
   All 105 negative rows + the full-13 positive + legacy @1/@2 strictness are kept under `subTest` with every row recorded; `map_keys_2` and
   `upload_doc_foreign` are real controls now (list field / the first real upload record).
3. **Bound-release controls (testOP)** — `_production_resumed` runs the production CLI + production OP over the production RfPort against a fake HTTP
   server with the real `FileReceiptStore` (13 origin receipts byte-identical), binds the frozen complete batches with `bind_entries`, asserts the
   current plan / CV / IV / dataset id / authenticated chain / full coverage, and the UNPATCHED production release publishes under the SYNTH root
   authority (created receipts 0); copies of the valid record are then tampered (origin == current, adoption link / allowlist removed, created true,
   foreign attempt, docs 1, unverified, foreign dataset, half pair, legacy @2, unrooted, truncated full) and each is refused by the real release path.
4. **Builder / execute CLI (metadata only)** — new r24 plan `m6_execution_plan@27` (receipt `@27`): revision 27 / source_revision 27 /
   candidate_revision 5 / producer session-c9452ba9… actual 4 / code_producer_actual_turn 4, witnesses = the CURRENT 31 r5 files (6 owned at their
   code27 bytes, 25 copy at their frozen bytes). CV / IV / index_identity / accepted 42687 / 22 batches (2000-row bound, last 687) / owned RF dataset id
   are the same as r21 / r22 / r23. Four identities kept apart: private credential creation (r9, factory-internal, never read), RF physical creation
   (r14), three-document + map origin (r21, 13 origin receipts byte-identical), NEW current plan (r24). The r21 / r22 / r23 plans / reports / all
   failed-run evidence stay read-only; the typed @3 proposal + machine schema remain root-unsigned (validated in-child by the production AUTH loader
   against the real public chain + a SYNTH record); no real typed@3 / compat / full grant is self-issued.

## revision28 / source28 / code28 (release integrity R2–R5 + portable real-public-chain positive R1; same author session-c9452ba9, actual5, code_producer_actual_turn 5, layout 5 unchanged)

Scope `M6-B3_source28_author5_scope.json` (root adopted the independent F10 review of source27: verdict PASS on the 157/228 run with findings N1–N6; this
revision fixes exactly R1–R5 of that assessment — `M6-B3_source27_technical_review10_root_assessment.json`). 7 owned files evolve (README, builder,
execute CLI, production operator, production authority (R5 only), testAUTH, testOP); the other 24 files are byte-identical copies (EXEC / testEXEC /
every other production module untouched). Root is not the implementer: the result is reviewed by a different native Pro in the next actual; nothing
here is self-signed (no root signature, no live grant, no real SQL / RF / release / pointer).

1. **R1 / N5 — portable real-public-chain positive (testAUTH).** The source27 test hard-coded the author live dir `s27_a4`, so the independent
   reviewer's run failed under its new live. Now the unit scratch is a fresh `tempfile.mkdtemp` (routed by the logged child into the CURRENT allowed
   output dir; no author live literal; no old scratch tree written), and part B loads THIS round's unsigned typed@3 proposal record (from
   `M6_B3_TYPED_V3_PROPOSAL_PATH`, set by the harness; default `execution_implementation_r25/typed_v3_root_signature_proposal.json`) together with the
   current r25 `plan_state` (built by the real builder), `repo = <repository root>`, through the production `load_owned_partial_probe` with the
   existing `owned_partial_probe_adoption_path/sha256` registry-tuple pair against the real public F6 / review / disposition / 13 origin receipts / r21
   plan — and succeeds (`owned_three_v3`, 13-entry allowlist). The documentary RootF6 facts record is NOT an adoption pair (F10's real-repo positive
   mis-selected it): it is refused (`owned_partial_probe_invalid`), as are a wrong sha (`owned_partial_probe_sha_mismatch`) and a tampered copy of the
   record (`owned_partial_probe_origin_receipt_mismatch`) before any factory. The proposal is clearly unsigned (`not_a_signature`, never written to a
   root-owned runtime path); the real root signature + the real typed@3 grant stay pending root.
2. **R2 / N2 — release config drift (production operator).** `_dataset_receipts` still validates foreign receipts first (every `dataset_resumed_verified`
   row that is not current-plan and not raw-bound by the authenticated allowlist → `foreign_receipt`), then the CURRENT resumed receipt's lineage, and now
   binds a CURRENT @3-lineage resumed receipt's `full_config_sha256` / `dataset_id` / `name` / `embedding_model` / `parser_config_applied_observed` /
   `parser_expected_critical` to the **raw-bound ORIGIN resumed receipt** (plan_sha256 == the receipt's own `origin_execution_plan_sha256`, raw file sha in
   the allowlist — an already-authenticated source, never derived from the possibly tampered receipt itself): missing origin row →
   `resumed_config_unverified`, any difference → `resumed_config_drift` (no release pointer written). The trusted source for @2-lineage (legacy) current
   resumed receipts stays the lineage shape (no authenticated config source is reachable from release for @2 without a new repo-file contract; the
   legacy same-current-plan behaviour is unchanged by contract).
3. **R3 / N3 — forged `dataset_created` (production operator).** On the authenticated owned3 continuation (created 0) a current `dataset_created`
   receipt can only be fabricated (the @3 path never writes one): in `release` (`_dataset_receipts`) and in `index` step 1 (v3 context) it is refused with
   `created_receipt_conflict` instead of replacing / polluting the resume eligibility (previously the appended created receipt stood in for the live
   verification). Fresh-create, legacy @1 / @2 behaviour is unchanged (no created receipt → unchanged; a created receipt WITHOUT any resumed receipt →
   unchanged). Tests: fake create calls 0 + injected created receipt → refused on the real `FileReceiptStore`; the complete current records stay visible.
4. **R4 / N1 — corrupt receipt JSON (production operator).** `FileReceiptStore.list` and the operator's store reads converge the uncontrolled
   `JSONDecodeError` into `OperatorRefused("receipt_store_unreadable", "<kind>/<file name>: receipt file is not valid JSON; nothing is adopted from the
   store")` — fail-closed (the bad receipt is never skipped), no receipt body / credential in the message, no release pointer written.
5. **R5 / N4 — historical origin `origin_attempt_id` (production authority).** The origin resumed receipt's `origin_attempt_id` (`M6-B3-probe-v5`) is the
   dataset's initialisation attempt — neither the probe attempt (v7 = RootF6 `attempt_id`) nor the current attempt; forcing it equal to either would
   rewrite the real 13 receipts. The independent review pins the on-disk value verbatim
   (`static.dataset_resumed_verified.origin_attempt_id`), which IS an authenticated relationship: the loader now binds the receipt to that pin
   (`owned_partial_probe_chain_mismatch` on mismatch, 1 new negative row → 106 rows) while F6-internal cross-links stay as before.
6. **Builder / execute CLI (metadata only)** — new r25 plan `m6_execution_plan@28` (receipt `@28`): revision 28 / source_revision 28 / candidate_revision
   5 / producer session-c9452ba9… actual 5 / code_producer_actual_turn 5, witnesses = the CURRENT 31 r5 files (7 owned at their code28 bytes, 24 copy
   at their frozen bytes). CV / IV / index_identity / accepted 42687 / 22 batches (2000-row bound, last 687) / owned RF dataset id are the same as
   r21 / r22 / r23 / r24 (same six subplan digests). Four identities kept apart: private credential creation (r9, factory-internal, never read), RF
   physical creation (r14), three-document + map origin (r21, 13 origin receipts byte-identical), NEW current plan (r25). The r21 / r22 / r23 / r24
   plans / reports / all failed-run evidence stay read-only; the typed @3 proposal + machine schema remain root-unsigned (validated in-child by the
   production AUTH loader against the real public chain); no real typed@3 / compat / full grant is self-issued. Still unverified: the real full SQL /
   operator package (0 actual calls in every round).

## revision30 / source30 / code30 (windowed execution + recoverable failure + receipt-store single-writer + read-only full proof; same author session-c9452ba9, actual7, code_producer_actual_turn 7, layout 5 unchanged)

Scope `M6-B3_source30_author7_scope.json` (source29 was reviewed and signed off independently; root's task draft `M6_B3_R2_window_implementation_task_draft.txt`
and R2 pages 5–7 define this round). 9 owned files evolve (README, builder, execute CLI, authority, operator, execution module, testAUTH, testOP, testEXEC); the
other 22 files are byte-identical copies. Every scenario below runs on simulated adapters only (0 real SQL / RAGFlow / HTTP / model / private file / service /
release / default switch); the full 42,687-key scale is simulated data. No sub-agent was used; the result is reviewed by a different DSH-Flash (not self-signed).

1. **Frozen window plan (builder + execution module).** `build_windows(batches)` freezes `windows` in the plan (`m6-index-window@1`): the ordered unique union of
   all batch keys (42,687 == the signed total) cut into 22 windows (21 x 2000 + 687; `window_keys_max` 2000 may only shrink a window), each bound to `window_id`
   (`w000`…`w021`), `offset`, `n_keys`, `key_first` / `key_last`, `keys_sha256` and the `cumulative_keys_sha256` of every key up to its end; plus the plan caps
   `max_attempts_per_window` 3, `reparse_budget_max` 1, `window_deadline_s_max` 2700. `window_slice()` is the only resolver (CLI and operator call the same
   function): the requested slice must lie inside ONE frozen window (shrinking allowed, never leaving), the batch union must equal the frozen union, a whole-window
   request must carry the frozen digest (`window_plan_missing` / `window_unknown` / `window_slice_invalid` / `window_plan_mismatch`).
2. **Window authority (authority + CLI + operator).** New `execution_scope` `window`: the permit carries the nine `scope_window_*` keys (window_id, offset, n_keys,
   keys_sha256, attempt, max_attempts, reparse_budget, deadline_s, predecessor_id), all bound in the anchored registry tuple; the window scope admits ONLY the
   window stage, and probe / full / initialize records never carry window keys (`scope_allows` fails closed for both directions). The CLI resolves the slice and
   gates the scope before any adapter; `Operator._window_control` repeats the whole control before the first write: slice == permit binding, every predecessor
   window complete (cumulative proven set == each window key set), no later window started, no other in-flight attempt, `attempt == 1 + opened attempts` of the
   slice, `deadline_s <= window_deadline_s_max`, `reparse_budget <= reparse_budget_max`. Old @1 / @2 / @3 records, probe / full permits and the 13 real origin
   receipts keep their signed semantics: a probe / full record cannot run a window, a window record cannot run probe / full / initialize.
3. **Window run (operator `_index_window`).** Dataset precheck as for probe / full (same dataset / CV / IV / created-or-resumed receipts) → read-only
   reconciliation of the window's upload receipts against the enumerated documents → quarantine: a remote document without an upload receipt is adopted only
   when its display name is a planned name AND the proven content digest equals the planned content (ONE `quarantined_document` receipt per remote document — `adopted_content_proven`, or `quarantined` with the reason; otherwise never claimed by name, never
   re-uploaded, never deleted) → upload of the missing keys in groups of 40 (`upload_count_mismatch` / `upload_id_invalid` / `upload_response_unverified` when
   the returned display-name set differs from the sent one — never trusted by position) → parse of the uploaded-not-requested keys (`parse_requested` is never a
   success; a CANCEL never re-submitted; a confirmed FAIL is re-parsed only inside the permit's `reparse_budget`, else `parse_failed`) → poll inside the
   whole-window deadline (`_DeadlineRf` checks the deadline before every RF call → `deadline_exceeded`; `run_state` now reports FAIL / CANCEL with `progress >= 1`
   as `failed`; 429 → `rate_limited_429`; `parse_timeout` after the frozen per-window poll cap `poll_cap_s` = 900 s, with `unknowns`) → slice subset + cumulative counts → index map in sub-batches <= 2000 with per-key readback (no IN-less
   total: a window never proves the full set) → ONE `window_progress` receipt (`completed` only when the cumulative proven set == the window key set; otherwise
   `failed` / `unknown` / `deadline_exceeded` / `rate_limited_429` / `parse_timeout` with `unknown_requests`). A window never writes a full-stage receipt, never
   marks a partial original batch `load_batch` complete, never extends its deadline and never resumes writes after it (read-only reconciliation only).
4. **Full proof and release (operator `prove_full` + release rule).** `prove-full` (read-only; needs a record whose approved scope admits the full stage with the
   `load_index_map` action — a window permit reads its slice only and is refused `execution_scope_stage_forbidden`) runs only after every window is
   `completed`: all 42,687 keys re-read per sub-batch (`verify_index_map_full`) + an IN-less exact `COUNT` / `COUNT(DISTINCT)` == n_rows → ONE `full_index_proof`
   receipt (`proved_unpublished`, bound to plan file / CV / IV / dataset / window map). For a window plan `release` requires exactly that proof and re-checks that
   every window is still complete (`release_incomplete` otherwise: missing, inconsistent, truncated or forged proof, a full-stage receipt beside the window
   plan, changed coverage); window receipts never count and readiness is never replaced by `spot_check`. Legacy plans without `windows` keep the r28 rule.
5. **Receipt store (operator `FileReceiptStore`).** The per-append directory glob is replaced by a single-writer design: the first append to a category (and `verify_restart()`) scans that category once
   (regular files only, `NNNNNN-<12hex>.json` names, sequences unique and gap-free from 0, body digest == name digest, pending `*.tmp` files recorded and never
   adopted; the lock file `.writer.lock` holds the single writer → `receipt_store_locked`), keeps the in-memory per-category next sequence, `append()` refuses an existing final name
   (`receipt_store_duplicate_sequence`), writes + fsyncs the tmp file and `os.replace`s it onto the final name (existing bytes, names and `list()` order are unchanged;
   old receipts are read exactly as before); `verify_restart()` re-validates the store before any command in the CLI; `close()` releases the lock.
6. **Metadata.** Builder: new r27 plan `m6_execution_plan@30` (receipt `@30`), revision 30 / source_revision 30 / candidate_revision 5 / actual 7 /
   code_producer_actual_turn 7, witnesses = the CURRENT 31 r5 files (9 owned at their code30 bytes, 22 copy at their frozen bytes); CV / IV / index_identity /
   42687 / 22 batches / dataset identical to r21–r26; new plan sections `windows` + `window_execution_contract`, commands `window_index` + `prove_full`. The
   r21–r26 plans / reports / all failed-run evidence stay read-only; the typed @3 proposal stays root-unsigned.
7. **Tests (157 legacy + 106 authority negatives kept).** Window plan at the simulated 42,687 scale (22 windows, 21 x 2000 + 687, cumulative digests), slice
   shrink / overshoot / unknown / plan mismatch, `run_state` FAIL+progress=1, window scope in / out / expired / wrong dataset / plan / predecessor / attempt,
   cross-window in-flight, out-of-order upload responses, rerun of a completed window (`window_already_complete`: nothing is re-written), interruption after the remote write before the receipt (quarantine and
   content-proven adoption), persistent parse failure + bounded re-parse, deadline and 429, prove-full missing / extra / truncated / forged, receipt-store restart
   (pending tmp, duplicate, gap, digest mismatch, lock), CLI window + prove-full through the anchored registry. Still unverified: real SQL / RAGFlow / operator
   package (0 actual calls).

## revision31 / source31 / code30 (three residual test fixtures + plan binding; production OP / AUTH / EXEC byte-identical to source30; same author session-c9452ba9, actual8, code_producer_actual_turn 8, layout 5 unchanged)
Scope `M6-B3_source31_author8_scope.json` (source30 CLOSED7, archived at its final bytes: 175 tests, 2 fail + 1 error, no technical sign-off). Owned here: this
README (source label only), the two CLIs (metadata only) and the two test files; the 26 copy files include every production module.
1. **prove-full / release fixture (R-C).** The window test now takes the normal positive first (every window complete → exactly one proof → exactly one release,
   one published version dir) and then proves each refusal on its own: proof removed, ONE forged / truncated / unverified / foreign proof, a full-stage receipt
   beside the window plan, one missing chunk receipt (the stored proof untouched), a window permit on the full proof — nothing beyond the one positive release is
   ever published. `StagedReleaseTests._refuse` installs a fresh registry view that holds only the plain full permit; the operator's own view (with the three
   window permits of this test) is restored after every refusal, so the next window run stays approved by the same legitimate anchor. No registry widening, no
   guard patch, no relaxed check.
2. **unreceipted remote documents (R-B).** The fake map is a dict: the empty mapping is asserted as `{}`; the `unreceipted_document` refusal, zero new
   upload / parse / map calls and zero publish are unchanged.
3. **tampered origin receipt (R-A).** Two independent scenarios. Old file name + new body: refused by the CLI restart validation
   (`receipt_store_digest_mismatch`) with a strict zero GET / POST on the fake server, the file left as tampered. Store-consistent rewrite: the public chain is
   intact, the grant is valid, and the operator performs exactly its read-only physical verification of the declared owned dataset (datasets p1 → datasets
   readback p1 → one raw
   config readback of the declared dataset id → owned documents p1 → one chunk page per owned document = 7 GETs, every call asserted in
   order with its scope, zero POST), writes ONE current `dataset_resumed_verified` for that live verification and then refuses the tampered origin copy
   (`foreign_receipt`); the 12 untouched origin files are byte-identical and no create / upload / parse / map row of the current plan exists. Recorded for root,
   NOT changed here (the Operator is copy in source31): the store-copy digest is refused at step 2, after those 7 GETs and the resumed receipt.
4. **Metadata.** Builder: new r28 plan `m6_execution_plan@31` (receipt `@31`), revision 31 / source_revision 31 / candidate_revision 5 / actual 8 /
   code_producer_actual_turn 8, witnesses = the CURRENT 31 r5 files (5 owned at their source31 bytes, 26 copy at their frozen bytes); CV / IV / index_identity /
   42687 / 22 batches / dataset / `windows` identical to r27. The r21–r27 plans / reports / all failed-run evidence stay read-only; the typed @3 proposal stays
   root-unsigned.

## revision32 / source32 / code31 (two candidate safety repairs W-PROOF-01 / W-PARSE-02 in the Operator + one residual fixture; same author session-c9452ba9, actual9, code_producer_actual_turn 9, layout 5 unchanged)
Scope `M6-B3_source32_author9_scope.json` (source31 CLOSED8 at its final bytes: 175 tests, 1 fail — the residual was the R-A store assertion; no technical
sign-off; root static findings `M6-B3_source31_window_static_root_findings.json` are analysis, not a Flash verdict). Owned here: 7 files (this README label,
both CLI metadata, `m6_review_operator_v2.py`, `test_m6_review_operator_v2.py`, `test_m6_authority_v2.py` version binding); 24 files stay byte-identical
(AUTH, EXEC, the remaining services / ops / tests). The frozen `windows` section, CV / IV / index_identity / 42687 / 22 batches / dataset / the 13 origin
receipts and the r21–r28 plans are untouched.
1. **W-PROOF-01 — release trusts a physical full readback, never a self-consistent proof receipt.** With every window complete but no `prove-full`, a
   forged `full_index_proof` carrying every current identity field used to pass the receipt filter (the release CLI had no physical verification). For a
   window plan the release now re-approves the authority, then reads the index map back completely BEFORE any version / pointer write — every key exactly
   once with its order / doc / chunk / dataset, plus the no-IN total count / distinct — and refuses `release_physical_proof_failed` on a missing key, a
   plan-external row, a tampered mapping row or a count mismatch; the published binding carries the measured proof (`physical_full_proof`, source
   `release_time_full_readback`) and the `published` receipt records the readback totals. A second proof with the same identity that contradicts the plan
   beside a consistent one is refused (`release_incomplete`, the contradictory rows are reported, never hidden). No legitimate / expired authority is
   refused before any factory or IO; the genuine proof plus a later storage drift is still refused; legacy (non-window) plans keep the r28 release rule.
   The release is not disabled: the complete physical state still publishes through the normal CLI (proved by the positive case in the same test).
2. **W-PARSE-02 — a parse request is an intent whose outcome is unknown until the remote confirms it.** The window stage now writes a `doc_parse_intent`
   receipt BEFORE `async_parse` and the `doc_parse_requested` confirmation only AFTER it returns; a timeout / crash in between leaves the attempt
   closed as `unknown` with the unconfirmed keys recorded. The next valid attempt of the SAME window / journal / remote reads the remote run state of
   every uploaded-but-unconfirmed document first: RUNNING / WAITING / DONE / unknown are never re-requested (one `awaiting_remote` intent each, bounded
   read-only wait, then the unique-chunk content proof + map readback); only a confirmed remote FAIL may be re-submitted inside the permit's explicit
   re-parse budget (`doc_parse_retried`, same document, one bounded request); CANCEL is never re-submitted; a fresh upload of the current attempt (or an
   idle UNSTART document of an earlier attempt with no intent behind it) still takes the normal path. RPC counts and the byte-identical attempt-1
   receipts are asserted for every scenario (accepted + timeout, restart with an expired permit, budget 0 / 1, RUNNING → DONE / FAIL / CANCEL).
3. **Residual fixture (actual8 last failure).** The R-A method compared the WHOLE store (the 3 seeded origin receipts among them) against the current
   plan identity; it now checks the current-plan events by `plan_sha256` identity (0 create / upload / parse / map rows of the current plan) and the
   seeded origin receipts byte for byte by their own `plan_sha256` (= the typed @3 document's `origin_execution_plan_sha256`); the tampered-file
   scenario still proves the digest refusal under the new name with the 12 untouched files unchanged.
4. **Metadata.** Builder: new r29 plan `m6_execution_plan@32` (receipt `@32`), revision 32 / source_revision 32 / candidate_revision 5 / actual 9 /
   code_producer_actual_turn 9, witnesses = the CURRENT 31 r5 files (7 owned at their source32 bytes, 24 copy at their frozen bytes); CV / IV /
   index_identity / 42687 / 22 batches / dataset / `windows` identical to r28. The r21–r28 plans / reports / all failed-run evidence stay read-only;
   the typed @3 proposal stays root-unsigned.
