# M6-B3 preparation revision2 实施报告（修复 6 阻塞 + NB-1/2/3）

- producer_session `session-c77b0dfa-e892-458b-9dc0-ae5e717486b6` · actual_turn 6 · revision 2 · phase preparation · 同作者（DSH-pro / yijing glm-5.4）
- candidate_source_implemented **true** · ready_for_review **true** · stopped_writing **true** · self_approved false
- execution_approved / metadata_execution_approved / ragflow_execution_approved / metadata_applied / ragflow_published / full_b3_complete / default_integration / default_activation / local_release_approved / full_project_complete **全部 false**
- 前序失败：独审 verdict=**fail**（阻塞 ['B-1', 'B-2', 'B-3', 'B-4', 'B-5', 'B-6']；NB ['NB-1', 'NB-2', 'NB-3']）；root disposition **fail**；原件只读保留。
- 范围：11 existing 演进 + 2 new（helper/test）= 候选树 24 个授权文件（exact=True）；不可变见证 2573/2573 未变；范围外写入 0；无 pycache/BOM。

## 修复条件逐项映射

- **RC1/B-1**：ddl_map key = UNIQUE KEY(index_version, corpus_version, review_key) — a leading column prefix (column order index_version, corpus_version, review_key, …); text identity stays (corpus_version, review_key); code (DDL_MAP), plan (planned_statements.sql), README, tests assert prefix + column order
- **RC2/B-2**：Doris canonical *_PRIV: reader GRANT SELECT_PRIV on both tables; writer GRANT LOAD_PRIV on both tables; verification through the reader identity (writer_readback_policy) so writer needs no SELECT_PRIV; CREATE/DROP/ALTER/GRANT/ADMIN/NODE/EXPORT/* never granted; SHOW ALL GRANTS readback statements in plan + phase 'verify_privileges'; the old test forbidding Load_priv removed (LOAD_PRIV asserted legitimate); TEXT kept (Doris STRING alias, not 'fixed')
- **RC3/B-3**：services/m6_authority_v2.py: production trust = root's immutable policy file pinned by constant SHA (approvals EMPTY → approves nothing); authority/grant accepted only if record byte-sha ∈ anchored list + tuple match; 'authority==root' label, caller-supplied registry path/hash, self-computed hashes are never trust; production CLI read requires --authority and always resolves production_trust(); FixtureTrust is in-memory, origin-labelled, never built by the CLI; tests: root-labelled self-consistent forged authority/grant refused (production), record mutation, wrong tuple/plan/action, forged policy path/hash
- **RC4/B-4**：expires_at parsed as timezone-aware ISO-8601 (naive/malformed/missing → controlled codes); compared as UTC instants; now >= expiry → 'expired' (exact boundary tested); checked BEFORE connection/mutation/read acceptance in Grant.require, apply_load, verify_authority, write_version, read_version_with_authority, move_current, CLI; execution grants always finite; legacy non-expiring read only when explicitly listed in the anchored policy (production: none); injectable clock only via explicit parameter (no CLI bypass)
- **RC5/B-5**：map reader (_page_sql/read_version_rows) filters index_version AND corpus_version equality BEFORE review_key keyset paging; rows keyed (index_version, review_key); IV1/IV2 on the same corpus/keys read back fully and separately across pages; cross-version rows and duplicate keys refused (no silent overwrite/post-filtering); review_evidence_514.load_corpus_v2_pinned propagates index_version through adapters and refuses MAP_ROW_DUPLICATE/CROSS_VERSION_ROW
- **RC6/B-6**：explicit parser_config + 'm6r_<review_key>.txt' naming are part of the deterministic index identity (m6-index-identity-v2; new prospective index_version 8a31199b… — r1's 1c903846… superseded honestly); ragflow_sdk 0.26 list-only APIs (signatures read from installed source): short-page completion + stable-identity dedup, unstable pagination refuses; per-batch doc-name subset counts == n_keys and cumulative == Σ completed batches; one-chunk-per-review PROVEN by enumerating chunk ids + content sha per doc; server behaviour marked unverified; first bounded parser probe (<=3 docs) is a FUTURE conditional grant gate before batch 0; no RF write/upload/parse/retrieve/embedding performed
- **RC7/NB-1**：INITIALIZATION_PHASES: preflight_existence (account/table/database/RF-name; foreign object without exact owned durable receipt → refuse foreign_existing_object; never adopt/alter/drop), create_owned (writes an owned-initialization receipt binding DDL/parser hashes + identity tuple; resume only with exact receipt + schema/hash/identity checks), verify_privileges (SHOW ALL GRANTS exact identity/host/table privilege validation before load), rollback_bounds (cleanup limited to newly owned objects; never old objects)
- **RC8/NB-2/3**：execution_plan_sha256 = exact sha256 of execution_plan.json file bytes, written to a separate execution_plan_receipt.json (no self-reference inside the plan); README sys.path claims corrected — two copies (knowledge_bundle_selector, commerce_knowledge_v2) DID insert paths and now load the live contract module by file path from an explicit repo (LIVE_REPO_NOT_BOUND / REPO_REQUIRED); legacy/kb514 sections keep live semantics (own process, explicit params, candidate root never on sys.path — asserted in tests); producer source snapshot vs consumer binding distinct (B5 needs its own grant)
- **RC9**：r1 review/freeze/process incidents preserved verbatim (below); exactly 11 existing evolved + 2 new helper/test files, no other candidate edits (24 authorized files = r1's 22 + 2); r1 corpus/accepted manifest/batches reused byte-identically (independently verified); sanitizer m4san1_*, corpus_version 8da92c53…, accepted keys 7979c295… unchanged; parser_config change → new prospective index hash (explained)
- **RC10**：no DDL/DML/GRANT/admin/profile/RF write/embedding/model/server/network/global change; only existing f92 SELECT path reused (no DB needed this revision); exactly 2 test child processes (authority+metadata in one, release in the other), -B + PYTHONDONTWRITEBYTECODE, no caches; refusal probes call guards/injected fake writers only — no probe against a live output path (the live release dir is only passed as an argument to the path guard, which refuses before any IO)

## 信任模型
- 锚定策略 `docs/implementation/runtime/M6-B3_preparation_trust_policy_r2.json`（sha `468d2409e56878a8…`，**批准列表为空**）；生产解析只读该文件并核字节 SHA，caller 不能替换路径/hash；'authority==root' 标签不是信任；FixtureTrust 仅测试内存对象，CLI 永不构造。
- expiry：带时区 ISO；`now >= expiry` 拒绝（精确边界已测）；naive/畸形/缺失受控码；在任何连接/写入/读取接受之前检查；执行 grant 恒有限；legacy 非过期读仅策略显式列出（当前无）。

## 真实数据复用与前瞻 index 身份
- 复用已独核语料：manifest `917e43535634ef06…`，corpus_version `8da92c5398564fcf…`，accepted keys `7979c295b5fc0faa…`（42,687），字节相同、未重建；sanitizer `m4san1_7548f8a6328430b99ff05fe5` 不变。
- 前瞻 index_version：r1 `1c903846d8e8f3fd…` → r2 `8a31199bb3ef87d9…`（parser_config + 命名进入确定性 identity，RC6；corpus 身份不变）。

## 执行计划（未执行）
- `execution_plan.json` 文件 SHA `2d6d98c2e06ef72e…`（receipt 另存，无自引用）；新库 `commerce_kb514_reviews_m6v1`；表 `['m6_review_text_v2', 'm6_review_index_map_v2']`；reader SELECT_PRIV / writer LOAD_PRIV；RF dataset `kb514_reviews_m6v2`（parser_config 显式）；136 步；初始化阶段 [{'phase': 0, 'name': 'preflight_existence', 'actor': 'root/admin (later grant)', 'mutations': False, 'checks': ["SHOW DATABASES LIKE 'commerce_kb514_reviews_m6v1' → must be absent OR owned via exact durable receipt", 'SHOW TABLES FROM `commerce_kb514_reviews_m6v1` → both tables absent or owned', "SELECT user, host FROM mysql.user WHERE user IN ('commerce_kb514_m6ro','commerce_kb514_m6rw') → absent or owned", "rf.list_datasets paginated → 'kb514_reviews_m6v2' absent"], 'foreign_object_rule': 'any existing account/schema/table/dataset with the planned name but WITHOUT our exact durable receipt (receipt = owned-initialization record with schema hash, table DDL sha, identity tuple, created_at) → refuse foreign_existing_object; never adopt, never alter, never drop'}, {'phase': 1, 'name': 'create_owned', 'actor': 'root/admin (later grant)', 'mutations': True, 'creates': ['database', 'text table', 'map table', 'reader account', 'writer account', 'GRANT SELECT_PRIV (reader)', 'GRANT LOAD_PRIV (writer)', 'RF dataset (explicit parser_config)'], 'receipt': 'write an owned-initialization receipt (not in candidate/output write domains) binding each created object to its DDL/parser hash + identity tuple; resume of a partially completed phase requires the exact receipt + schema/hash/identity checks'}, {'phase': 2, 'name': 'verify_privileges', 'actor': 'root/admin then reader/writer identities', 'mutations': False, 'checks': ["SHOW ALL GRANTS FOR 'commerce_kb514_m6ro'@'172.20.0.1'; → exactly SELECT_PRIV on the two tables", "SHOW ALL GRANTS FOR 'commerce_kb514_m6rw'@'172.20.0.1'; → exactly LOAD_PRIV on the two tables", 'writer must NOT hold CREATE/DROP/ALTER/GRANT/ADMIN/NODE; no wildcard; f92 untouched']}, {'phase': 3, 'name': 'rollback_bounds', 'actor': 'root/admin (later grant)', 'mutations': True, 'rule': 'cleanup/rollback limited to the newly owned objects listed in the receipt (new db, two tables, two accounts, new dataset); never old objects (commerce_dw.*, m4_review_*, legacy dataset, KB53, pins)'}]。
- dry-run 证明（全部 connections_opened=0）：refusal_apply_forged_grant → grant_not_trusted；refusal_apply_no_grant → grant_required；refusal_build_index → grant_required；refusal_index_forged_grant → grant_not_trusted；refusal_index_no_grant → grant_required；refusal_load_forged_grant → grant_plan_mismatch；refusal_read_forged_authority → authority_not_trusted；refusal_read_live_release_dir → PATH_FORBIDDEN；refusal_read_no_authority → pin_or_authority_required

## 测试
- 恰 2 子进程：45 tests OK（child1 39：authority 15 + metadata 24；child2 6：release），0 skip；SYNTHETIC / production 标注。

## r1 过程偏差（逐字保留，不追认）

- knowledge/generated/m4/release/x stray output (created+removed in-step)
- candidate_source/services/m6_release_v2.py extra 23rd file (merged into m4_release.py, deleted)
- pycache under candidate_source/services (removed)
- 3 test child processes in r1 (r2 uses exactly 2)

## r2 运行中真实失败与修复

- tests loaded candidate modules under fresh names → TrustRefused class identity differed across module instances (escaped as ERROR) → refusals mapped by class name (controlled code preserved)
- FixtureTrust keyed approval records by 'sha256' but stored 'record_sha256' (KeyError) → accepts either
- test fixtures: map-table fake cursor described text columns (cross_version_row) → DDL column order; pagination dup fixture lacked a short page (cap) → fixed; IV1/CV were the same hex string so an f-string assertion always matched → assert per executed SQL
- selector _bind_live_repo executed agent/unified/contract.py without registering the module (dataclass NoneType.__dict__) → registered under its name before exec
- test typo: Path(str)/str; assertion assertNotIsInstance(fx, TrustPolicy) wrong by design (FixtureTrust subclasses TrustPolicy) → assert production never builds the fixture class
- CLI phase gate fired before the trust check (forged root-labelled grant showed phase_refused) → trust check first; now reports grant_not_trusted
- CLI banner still said actual_turn 5 → 6/revision 2
- first r2 scope checker reused r1 string-patching (syntax error) and wrong authorized-set (24 ≠ 11+2) → standalone checker; authorized set = r1 22 + r2 2; reviewer-owned snapshot BOM excluded
- read probe with forged authority only reached pointer_missing (empty fixture dir) → built a self-consistent forged fixture version dir so production trust is actually exercised (authority_not_trusted)

## 未完成 / 不声称

- no real authority/registry/grant created; production policy is empty by design
- metadata tables/profiles/accounts not created; RF dataset/docs/chunks not created/uploaded/parsed; server one-chunk behaviour unverified (future bounded probe gate)
- no RF public GET preflight executed (optional); SDK signatures read from installed 0.26.0 source only
- B5 integration/consumer binding not done; KB53/current20/legacy800/pins untouched
- r1 corpus not rebuilt (reused byte-identically)

## 副作用
- 真库写入 0；DDL/DML/GRANT 0；RF 写 0；profile 创建 0；模型/HTTP 0；安装 0；git 0；私有 profile 未读；8774/8772 未触碰；KB53/current20/legacy800/pin 未动；测试子进程恰 2。
