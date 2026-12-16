# M6-B3 候选架构（old → candidate 映射）

- 原则：Isolate candidate source; new corpus/index namespaces and exact new metadata identity/objects. Preserve all live source/default grants/pins/global pointer/legacy800. B5 alone integrates independently approved candidate code.

## 文件映射
- **scripts/data_collection/m4_corpus_sample.py → candidate (evolved)**：live: admin probe + execute_m4 Q_CAND sample → 800; candidate: --build-full-corpus offline from DS02 + readonly DW514 (m6_corpus_v2.build_corpus); admin/.env → refusal
- **scripts/data_collection/m4_corpus_load.py → candidate (evolved)**：live: gate close → DELETE FROM commerce_dw.m4_review_sanitized_text (full replace) → INSERT; candidate: no DELETE; dry-run → m6_review_metadata_v2.apply_load (new db, version-keyed, batch INSERT, failed batch unpublished); live body kept as uncalled reference
- **scripts/indexing/m4_build_index.py → candidate (evolved)**：live: _rf_parts reads .env → ensure dataset m4_review_corpus_v1 → upload/parse → backup→DELETE+INSERT commerce_dw.m4_review_index_map → pointer/gate publish; candidate: .env refused, _load_index_map replaced by planned version-keyed m6_review_index_map_v2 under grant, CLI writes the action plan only
- **services/m4_release.py → candidate (evolved)**：live: implicit RELEASE_DIR knowledge/generated/m4/release, global pointer/gate/journal; candidate: explicit non-live release_dir required; + version-specific versions/<kind>__<v8>/ with root authority chain, no mutable global pointer
- **services/review_evidence_514.py → candidate (evolved)**：existing 514 readers unchanged; + load_corpus_v2_pinned (keyset paging beyond row_cap, version-pinned, pending IDs honest)
- **services/knowledge_bundle_selector.py → candidate (evolved)**：PIN_NAMESPACES += kb514_reviews with own shape (auth_sha256, dataset_name, release_dir); legacy/kb514 path byte-identical
- **services/commerce_knowledge_v2.py → candidate (byte-identical)**：KB53 reader/authority; reference dependency only (KB53 untouched)

## 数据流

- DS02 reviews_context.jsonl (sha-verified) + review_key_source_map.jsonl + raw CSV (hashes only) → m6-accept-v1 → accepted records (sanitized text + raw/pt/sanitized hashes + flags)
- readonly_factory() + sql_guard(f92 ten) → m4_v_review_evidence keyset pages → association → counts
- content-addressed identity → corpus_version/manifest → batches (2000) with entries (header/body/content sha; doc/chunk/dataset None)
- plan: new db/table DDL + accounts/GRANT (placeholders) + profiles (not created) + load plan (no DELETE) + RF action plan (dataset kb514_reviews_m6v2)
- release: versions/<kind>__<v8>/{manifest,pointer,binding} + root authority; current_<kind>.json only via move_current under authority

## 隔离
- {"live_app_imports_candidate": false, "candidate_inserts_sys_path": false, "live_modules_loaded_by": "importlib file path with explicit --repo", "writes": "only candidate_source (22 files) + preparation + scratch"}

## 旧 800 / KB53 保护
- {"dataset_must_not_touch": ["m4_review_corpus_v1", "m4_01_capability_probe*", "KB53 dataset 92dbbfeae0744c30a1b65faed1b192e6"], "tables_never_written": ["commerce_dw.m4_review_sanitized_text", "commerce_dw.m4_review_index_map"], "pointers_never_written": ["knowledge/generated/m4/release/corpus_pointer.json", "knowledge/generated/m4/release/index_pointer.json", "knowledge/generated/m4/release/corpus_gate.json", "knowledge/generated/m4/release/index_gate.json", "knowledge/generated/commerce_kb_514/release/current.json", "knowledge/generated/commerce_kb_514/release/gate.json"]}
