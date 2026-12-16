# M6-B3 preparation revision2 独立复审（review_id=M6-B3-preparation-review-2）

- reviewer_session `session-cc8eb927-dd3c-4f36-b519-df74dcfee266`（actual_turn=6，native pro，yijing/glm-5.4；与 r1 首审同一审批者）；producer `session-c77b0dfa-e892-458b-9dc0-ae5e717486b6` actual6 已停写
- scope `a8bb103dbcd36d042e8400f3e4c65e4930b11f44869f91ad5c3854b6639047f2`；stopped_manifest `2de5fafaa3afb06640ccb2222551e41a0c8acf43ef4ac58eff039c2cc8f6295c`；report `5154f91a3ead006297801fdd396d2428b9e53ba5ba915f684a77c70c06b1d2f2`；trust_policy `468d2409e56878a8d4111898457313dbb3803e566c97f6df7447aa8aac7ce483`（批准列表为空）
- r1 FAIL（6 项）原件与其 153 指纹冻结不变（142 字节一致；变化的 11 条恰为 11 个授权演进源，r1 字节已归档）

## 结论：**PASS**（准备阶段候选与计划；**不是执行 grant**）
blocking_findings=0。candidate_implementation_approved=true · accepted_corpus_verified=true · execution_plan_reviewed=true · execution_plan_approved=true（仅指计划文本通过审查）。metadata/ragflow/execution_approved、metadata_applied、ragflow_published、full_b3_complete 及四个 default/release 标志均 false。root trust policy 批准零记录 → 所有生产 authority/grant/execute/read 路径一律拒绝；实际执行仍需 root 另签精确 grant（且需非 fixture 的 trust/consumer 绑定）。

## 原问题逐项处置
- **B-1 RESOLVED**：`UNIQUE KEY(index_version, corpus_version, review_key)` 为列序前缀（[Data Model](https://doris.apache.org/docs/4.x/key-features/data-model/)）；text 键不变；计划 SQL 与测试同串。
- **B-2 RESOLVED**：reader `SELECT_PRIV`×2、writer `LOAD_PRIV`×2，无 commerce_dw、无通配；`SHOW ALL GRANTS` 回读 + `verify_privileges` 阶段；writer 回读经 reader 身份（[GRANT-TO](https://doris.apache.org/docs/4.x/sql-manual/sql-statements/account-management/GRANT-TO/)、[Built-in Authorization](https://doris.apache.org/docs/4.x/admin-manual/auth/authorization/internal/)）；TEXT 仍为 STRING 别名不误报。
- **B-3 RESOLVED**：生产信任 = 钉死 SHA 的 root 策略文件（常量，替换路径/hash → `trust_policy_pinned`，缺失 → `trust_policy_missing`，作者可写替换 → `trust_policy_drift`）；记录 SHA 成员资格 + tuple + expiry；r1 的 root 标签自洽伪造在生产 → `authority_not_trusted`，`write_version` 在建目录前拒绝；CLI `read` 必带 `--authority` 且走 `production_trust`，永不构造 FixtureTrust；记录突变 → `authority_not_trusted`，同 sha 策略记录 tuple 不符 → `authority_tuple_mismatch`。
- **B-4 RESOLVED**：missing/empty → `expires_at_missing`；naive/malformed → `expires_at_malformed`；offset/Z 可解析；now==expiry → `expired`，now−1µs 通过、now+1µs 拒绝；naive 时钟 → `clock_naive`；grant 在 writer 连接前判定（过期 → `expired` 零连接）；release authority 在 write/read/move 均判定（过期 move → `expired`，无 pointer 写入）；legacy 非过期仅策略显式列出（生产为空）。
- **B-5 RESOLVED**：map 分页先 `index_version`+`corpus_version` 等值再 keyset；行键 `(index_version, review_key)`，重复键/跨版本拒绝；同 CV 下 IV1/IV2 各 4,500 同名 key 三页完整分离读回；漏过滤 adapter → `cross_version_row`；evidence adapter 显式传 iv、`MAP_ROW_DUPLICATE`。
- **B-6 RESOLVED（计划层）**：list-only 分页规则（短页完成 + 稳定身份去重 + 不稳定拒绝，fixture 验证）；批子集计数与累计计数分列；一评一 chunk 以枚举 `list_chunks` + `sha256(content)` 证明；显式 `parser_config` 与 `m6r_<key>.txt` 进 index identity（新 index_version，corpus 不变）；FUTURE ≤3 doc probe 为独立条件 grant；`server_behaviour_verified=false`。
- **NB-1 RESOLVED**（四阶段初始化 + 外来对象拒绝 + owned receipt + 回滚界限）；**NB-2 RESOLVED**（file sha 入 sidecar receipt，无自引用）。
- **NB-3 PARTIALLY RESOLVED**：selector/knowledge 已不插 sys.path；但 `review_evidence_514.py` 候选副本**模块顶层**仍插入 candidate_source/services、/etl 与 candidate 根，`m4_release.py` 保留 2 处 legacy 段插入；README r2 声称已修正并不完全属实。后果：作者自己的 selector 测试在组合进程下失败（顺序依赖）。
- **过程**：r1 三次越界/3 child 事件原样保留；r2 作者如实披露 ≥16 个子进程（2 unittest + plan×2 + 10 CLI 探针 + builder + scope check）超出 2 child 限制，非测试 child 无 argv/顺序/期限回执——记为过程偏差，不追认，无真实 DB/RF 写。

## 已核验
- 冻结：files 52/52、immutable 2573/2573、external 29/29、source_hashes 13/13；r1 文件减 11 演进源 100/100、r1 immutable 2383/2383 原样；授权集 = 11+2，候选树精确 24、无 pycache、四残留路径不存在；r1 语料原件与 identity 字段不变；复跑期间仓库零写入。
- 独立复跑 **62/63**（唯一 FAIL 为计划发现 NB-R2-1，刻意保留）：生产信任/伪造/漂移/过期/边界/分页/计划静态/SDK 0.26 签名/paginate_list 性质全部按上述处置。
- 作者 45 测试进程内重定向复跑：44 通过；1 失败为顺序依赖的 selector sys.path 断言（NB-R2-2，非 harness 缺陷）。2 个真实 OS 子进程（argv 数组、120 s 硬期限、无嵌套）：`apply` 伪造 grant → `grant_not_trusted`，`read` 伪造 authority → `authority_forged`，零残留。

## 非阻断
- **NB-R2-1** 22 parse steps (async_parse_documents, seq 12/112/…/2112) are mutation=True without a 'requires' grant action, unlike create_dataset/upload/probe/load_index_map; the CLI phase gate still blocks the whole index path in preparation（low (plan)）
- **NB-R2-2** review_evidence_514.py candidate copy inserts the candidate root (+ services/etl) into sys.path at import; m4_release.py keeps 2 legacy-compat inserts; README r2 overstates the fix; the author's own selector test is order-dependent (fails in a combined run)（low (isolation claim)）
- **NB-R2-3** apply_load passes grant.data.get('index_version') as both the request and the bound value, so the caller cannot constrain the index version of a load; the trust layer still only approves an anchored record (production anchors nothing)（info (design)）
- **NB-R2-4** the 'authority' string is no longer consulted anywhere (neither required nor compared): trust is purely anchored-record membership. Correct for B-3; record it so a future policy cannot rely on the label（info (design)）
- **NB-R2-5** author ran at least 16 child processes (2 unittest + plan ×2 + 10 CLI refusal probes + fixture builder + scope check) against a scope limit of 2 test children; disclosed honestly in side_effects; no argv/order/deadline receipts for the non-test children; not retro-authorised; no real DB/RF writes（low (process)）
- **NB-R2-6** r1 corpus artifacts reused byte-identically (manifest file fb536298…, inner manifest_sha256 917e4353…, accepted_keys 7979c295…, sanitized bf617797…); corpus/accepted keys/sanitizer unchanged; only the prospective index hash changed (parser_config + naming in identity) — honestly explained（info）

## 限制
- L-1 Static/fixture only: no admin connection, no DDL/DML/GRANT, no profile read/hash/creation, no RF/embedding/model/network. Doris DDL/GRANT correctness rests on the official 4.x documentation (same references as r1) and on the exact strings in planned_statements.sql; nothing was executed against a server.
- L-2 The r1 corpus (42,687 accepted / 99,224 raw / 56,537 empty / 22 batches / legacy 800 inside) was independently verified in actual5 and is reused here byte-identically; only the protected artifact SHAs and the identity fields were re-checked, no re-cleansing and no control SQL.
- L-3 Author tests were run in-process (unittest) with fixture dirs redirected; the author's 2 unittest children (39+6) could not be reproduced as separate OS children within the reviewer's 2-child budget, which was spent on the two CLI forgery probes. In the combined in-process run 44/45 pass; the one failure is the order-dependent selector assertion explained in NB-R2-2 (not a reviewer harness defect — the insert is real).
- L-4 The reviewer's script needed many iterations (fixture record identity, return-value conventions, page-size default binding, here-string quoting). All corrected; the final run is 62/63 with the one FAIL being the plan finding; result byte-identical across 3 runs.
- L-5 Trust/expiry findings were demonstrated with in-memory FixtureTrust objects and fixture release trees under the reviewer scratch; the production policy was read (empty) and never written; no authority/registry/grant was created.
- L-6 Not re-run (unchanged tuples): B1/B2 tests, whole 20/48, KB53 publish, index800 retrieval, r1 corpus rebuild.

## 官方参考
- data_model: https://doris.apache.org/docs/4.x/key-features/data-model/
- grant_to: https://doris.apache.org/docs/4.x/sql-manual/sql-statements/account-management/GRANT-TO/
- auth_internal: https://doris.apache.org/docs/4.x/admin-manual/auth/authorization/internal/
- string: https://doris.apache.org/docs/4.x/sql-manual/basic-element/sql-data-types/string-type/STRING/

## 指纹
唯一 path→sha256 共 107 行（不含自身）；全部复跑在登记前完成，结果文件跨运行字节一致。
