# M6-B3 candidate_source_r4 — contracts (execution_implementation, revision 4)

producer_session `session-97d04c99-5270-4a8a-b1b7-a1de45995953` · actual_turn 3 (report revision 5; candidate r4) · all approval flags false · machine-readable form: `contracts.json`

**Canonical names (one table, asserted by a test).** permit `m6-execution-grant` · authority `m6-release-authority` · registries `m6-execution-registry@1` / `m6-release-registry@1`
· anchor schema `m6-root-trust-anchor@1` at `docs/implementation/runtime/M6-B3_ROOT_TRUST_ANCHOR.json` · actions `initialize, probe, load_text, create_dataset, upload,
parse, load_index_map, publish` · record hash = sha256(canonical JSON, sort_keys, separators `(',',':')`, ensure_ascii=False) excluding `sha256`/`record_sha256`.

**Permit (pre-index).** Binds the exact file-byte SHA of `execution_plan.json`; expected CV/IV/dataset/target come from the approved plan, never from the permit. Approved
only as an anchored execution-registry record (canonical SHA + tuple + finite tz-aware expiry); re-checked with the real clock before every mutation.

**Authority (post-GET release).** Separate release registry; its tuple **must** bind `release_payload_sha256` (actual dataset/doc/chunk IDs + metadata/source binding +
parent/CV/IV; auth envelope excluded). The reader recomputes the payload from manifest+binding: a substituted dataset or binding is refused even when local hashes are
self-consistent. Missing binding → `binding_required`.

**Plan.** Required sections: corpus_version, index_version, dataset_name, new_db, tables, load, index_actions, index_identity, planned_statements, **inputs**, **probe**;
six subplans are recomputed on load and compared (`plan_subplan_drift`); input witnesses (manifest / accepted_keys / sanitized_reviews / each batch file) are recomputed
before any connection (`input_drift`).

**SQL adapters.** mysql.connector `%s` only, count == args, no `?`, no quoted `'%s'`, one statement per action; `CREATE USER … IDENTIFIED BY %s`; readers use
dictionary rows; Doris `SHOW ALL GRANTS` parsed from its table shape (wildcard / role-like unknown privilege / grant option / forbidden → refuse).

**RF port (SDK 0.26).** `create_dataset(parser_config=DataSet.ParserConfig(rag, dict))`, `upload_documents([{display_name, blob}]) → [Document]` (returned `.name`),
`list_documents(page, page_size)` list-only, `async_parse_documents(ids)`, `Document.list_chunks → [Chunk]`; unique actual IDs, same name under two IDs = collision;
one chunk per review proven by enumeration + content SHA; `run`/`progress` per the live builder's semantics (server values unverified until the probe).

**Adapters protocol / receipts / refusal codes / public API.** See `contracts.json`. Receipt kinds: load_plan, load_batch, dataset_created, doc_uploaded,
doc_parse_requested, doc_parse_failed, doc_chunked, index_map_loaded, index_map_attempt_failed, published, owned_initialization, provisioning_attempt_failed.

**CLI reachability seam.** `main(argv, *, _anchor=None, _adapters_factory=None)` are keyword-only TEST seams (never settable from argv/env); the positive valid-permit scenario (provision/load/index/release through the production code path on fakes) is executed green, and the same CLI still refuses `registry_not_anchored` / `expired`.

**No bypass.** `grant=None`, `trust=None`, `batch_guard=None` refuse; no FixtureTrust / injected clock / caller policy-sha in production; `--repo` redirection refused;
legacy and old-author output paths refused for write targets.

**Disposition of findings.** `execution_report.json.review8_dispositions`: B-1..B-5 all fixed **and executed** (75/75 green on the final tree); root holds r2 and NB-R2-1..6 preserved; NB-1..NB-4 confirmed.
