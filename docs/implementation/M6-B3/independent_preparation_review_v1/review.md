# M6-B3 preparation 独立审批（review_id=M6-B3-preparation-review-1）

- reviewer_session `session-cc8eb927-dd3c-4f36-b519-df74dcfee266`（actual_turn=5，native pro，yijing/glm-5.4）；producer `session-c77b0dfa-e892-458b-9dc0-ae5e717486b6` actual5 已停写
- scope `bb2cd1b3c5a19bb45ff78cb998837367814bb47482f97072dbb4ac18f193f163`；stopped_manifest `2e9684021dcc2f3989657c0c0eef95499ea7465b9d101210a58c7a724c857987`；report `3563ee4cf5991a07c204ff8771dbceadac29ccf7b1fa289fa3b4cabc1a6d9727`

## 结论：**FAIL**（仅准备阶段审批；未执行任何 DDL/DML/GRANT/RF 写/embedding）
candidate_implementation_approved=false · accepted_corpus_verified=**true** · execution_plan_reviewed=true（未通过）；metadata/ragflow/execution_approved=false、metadata_applied=false、ragflow_published=false、full_b3_complete=false；四个 default/release 标志均 false。**root 不应据本修订签发执行 grant。**

## 阻断发现
- **B-1（plan）ddl_map 违反 Doris 键列前缀规则**（独立确认 ROOT-P1）：`UNIQUE KEY(index_version, review_key)` 而列序为 `(index_version, corpus_version, review_key, …)`——官方 Data Model 页："Key columns must come before any value column in the column list"。作者测试把这条 DDL 当正确形态断言。
- **B-2（plan）GRANT 使用 Doris 不存在的权限名**（独立确认 ROOT-P2）：计划写 `GRANT INSERT, UPDATE, DELETE` / `GRANT SELECT`，官方 GRANT-TO 仅支持 `*_PRIV`（别名只有 ALL/READ_WRITE/READ_ONLY）；`Load_priv` 官方定义为"Write privilege … Includes Load, Insert, Delete"，却被 `GRANT_FORBIDDEN` 禁止——写账户根本无法写；计划无 SHOW GRANTS 校验步。TEXT 非问题（STRING/TEXT 同类型）。
- **B-3（architecture）授权链可伪造**：authority 只是 `authority=="root"` 的 JSON；用候选自带 `issue_authority()` 铸一个 root 标签对象 + 自洽版本目录，`read_version_with_authority` 放行（执行证实 ACCEPTED）；CLI `read` 更是完全不带 authority 对象。作者测试只测 `authority="self"`。
- **B-4（architecture）`expires_at` 不强制**：release authority 与执行 grant 都不与当前时间比较；过期 grant 通过全部门禁**到达 writer 连接点**（执行证实 connections=1）。
- **B-5（architecture）映射读写无 index_version 维度**：`read_version_rows`/`_page_sql` 只按 corpus_version 过滤，同语料两 index 的行合并覆盖（执行证实）；与 scope"同语料再嵌入到第二 index 不得覆盖第一 pin 映射"矛盾。
- **B-6（plan）RF 计划按 ragflow_sdk 0.26.0 不可照写实现**：`list_documents`/`list_chunks` 只返回对象列表、丢弃 total；计数步未说明按批子集还是累计；`create_dataset` 未给 `parser_config`，"一评一 chunk"依赖未实测服务端默认；`page_size=30` 无法发现 >30 chunk。

## 已核验
- 冻结：files 111/111、immutable 2383/2383、external 25/25、source_hashes 22/22、source_inputs 17/17；候选树精确 22 文件、无 pycache、三处残留路径均不存在；复跑期间仓库零写入；审批末 live 源 = 停止清单。
- 接受集合（独立重算，非作者 oracle）：42687 = 99224 − 56537（唯一排除类 empty_text），keys sha `7979c295…` 与产物一致；脱敏文本/SHA 逐条重算相等；raw（CSV）与 sanitized 哈希域分离；review_id 共享 624 行/同内容 6746 行保留并标记，未合并；旧 800 全在；22 批（21×2000+687）按序覆盖恰一次；无 PII 模式；ID 全部 None/pending。
- 候选代码：grant 门（缺失/自签/错 plan/错目标/越权动作）零连接拒绝；profile 缺失零连接无回退；旧目标与守卫拒绝；两处旧 `DELETE FROM` 仅在 `_LIVE_REFERENCE_*` 内，admin/`.env` 为抛错桩。
- 作者 31 测试（fixture 目录重定向到审阅者 scratch）全部通过；5 个 CLI 探针（apply/index 无 grant、read live 路径、build-corpus→release/x、plan→output/unified）全部 REFUSED，零残留。

## 非阻断
- **NB-1** IF NOT EXISTS on db/table DDL cannot refuse a foreign pre-existing object; the plan has no existence preflight for commerce_kb514_reviews_m6v1 / the two tables（low）
- **NB-2** execution_plan.json has no plan_sha256 field; the report and profile plan bind the file sha instead — fine, but the name 'execution_plan_sha256' must be defined as the file sha in the grant contract（low）
- **NB-3** README/architecture claim 'candidate_inserts_sys_path: false'; the evolved copies (m4_release live-compat section, commerce_knowledge_v2, knowledge_bundle_selector, review_evidence_514) still contain sys.path.insert for live imports — only reachable through legacy assert_*_readable D6 paths, not through the m6 section or the CLI（info）
- **NB-4** Author's process deviations in the same turn: stray live knowledge/generated/m4/release/x directory (created then removed), a 23rd candidate helper (merged then deleted), a candidate __pycache__ (removed); 31 tests ran in 3 sequential child processes (not 2). All three residual paths are absent now; 2383 immutable / 25 external / 22 candidate sources all match; not retroactively authorized, no product drift.（info）
- **NB-5** unknown_timestamp / date_contradiction-style edge categories do not arise here; DS02 has 0 same-key conflicts and 0 same-key duplicates on this corpus (recomputed)（info）
- **NB-6** Producer snapshot vs consumer binding: the candidate pins the DW parent and raw-source identity inside the manifest (correct); the live consumer/selector integration is explicitly left to B5 under a new source grant — no old grant is edited, no old data rebuilt. Index identity correctly excludes dataset/doc/chunk IDs.（info (B5)）

## 限制
- L-1 Nothing was executed against Doris or RAGFlow: DDL/GRANT correctness was established from the official Doris 4.x documentation and from the installed ragflow_sdk 0.26.0 source (signatures and return shapes), not from a live server. A parser that accepted the planned DDL/GRANT would not make them correct.
- L-2 The reviewer's accepted-set recomputation reused only the read-only originals m4_corpus_common (combine_sanitized / pii_scan / load_ds02_rules) and the raw DS02/CSV/DW inputs; the author's evaluate()/independent_rebuild() were not used as an oracle. 20 reviewer SQL statements (read-only, signed guard, f92 factory).
- L-3 Author tests were run in-process (unittest) with fixture dirs redirected; the author ran them in 3 child processes. The reviewer's child budget (2) was spent on the CLI probes (driven in-process through main()).
- L-4 The authority-forgery and expiry findings were demonstrated with synthetic fixture trees under the reviewer scratch; no live release directory, pin or pointer was touched.
- L-5 No credential profile or .env was read, hashed or copied; the profile path check only exercised the missing-file refusal. No network calls.
- L-6 Reviewer script iterations: several failed runs during development (wrong key names, DDL column regex, test-stub semantics, assertion direction, a here-string quoting issue). All corrected; the final run is 39/42 with the 3 failures being the genuine findings B-3/B-4 (two findings surface as three failed checks).
- L-7 Not re-run (unchanged tuples): B1/B2 tests, whole 20/48, KB53 publish, index800 retrieval.

## 官方参考
- data_model: https://doris.apache.org/docs/4.x/key-features/data-model/
- grant_to: https://doris.apache.org/docs/4.x/sql-manual/sql-statements/account-management/GRANT-TO/
- auth_internal: https://doris.apache.org/docs/4.x/admin-manual/auth/authorization/internal/
- string: https://doris.apache.org/docs/4.x/sql-manual/basic-element/sql-data-types/string-type/STRING/
- create_table: https://doris.apache.org/docs/4.x/sql-manual/sql-statements/table-and-view/table/CREATE-TABLE/

## 指纹
唯一 path→sha256 共 153 行（不含自身）；全部复跑在登记前完成，结果文件跨运行字节一致。
