# KB514A 执行报告（候选 514 评论证据 provider + 离线知识条目构建器）

- 身份：`producer_session=session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869`；`actual_turn=3`；nativePro `yijing/glm-5.4/pro`（root 授权 prompt 所给，非自证）。
- 状态：`planning_only=false`；`self_approved=false`；`ready_for_review=true`；`stopped_writing=true`；`product_files_changed=true`（仅 scope 4 个新文件 + draft 前缀 + 本批 docs/Temp）；`runtime_compatibility_approved=false`；`local_release=false`；`full_project=false`；`default_chat20=8/20`。
- 未发布、未 embedding、未写 DB、未改旧指针/会话/645；draft 不开放 current/gate。机器可读原件：`execution_report.json`、`evidence_manifest.json`。

## 交付

| 文件 | 内容 |
|---|---|
| `services/review_evidence_514.py` | 候选 514 评论证据只读 provider：`load_verified_corpus_514(*, cand, corpus, release_dir=None, row_cap=2000, timeout_s=300)` / `index_mapping_514(...)` |
| `scripts/knowledge/kb514_build_entries.py` | 确定性离线构建器；输出 draft bundle（entry_manifest/entries/chunks/entry_decisions/provenance） |
| `tests/test_review_evidence_514.py` | 28 项，隔离 fixture（签名字节 release 副本 + 合成行集） |
| `tests/test_kb514_build_entries.py` | 14 项，隔离仓副本；不触碰真实 draft |
| `knowledge/generated/commerce_kb_514/bundles/commerce-kb-514-v1/draft/**` | draft bundle：20 metric + 26 schema + 3 method = 49 条 |

## Provider（真实只读实测，800 键）

以已批准接口为基础，提供 `review_index` 两个真实消费者所需完整 16 列：候选视图 13 列（514 基表身份/评分 + 索引映射 + 脱敏文本）+ legacy v2 的 3 个版本列（`text_data_version`/`sanitized_version`/`index_dataset_id`）。调用前校验候选 db/DV/父 manifest（registry20 已签常量）、corpus/index 指针与归档字节 SHA、D6 一致；键集/评分/脱敏 sha/版本列任一不符即 `EvidenceRefused`；超 cap、字段缺失、任意 SQL 回显不符、执行面连错库一律拒绝，不截断后声称完整。

实测（`Temp/kb514_author/KB514A/probe_514.py`，固定 SELECT，经 sql_guard 同款守卫）：

- 800/800 行；`sha256(sanitized_text)` 与 manifest 记录 800/800 相等；`index_ready`/`text_ready` 各 800；index_version、dataset、两个版本列均单一。
- index_version `b80e9cc0…`、corpus `9b660bc6…`、dataset `162c16d3…`；行集 SHA `ce2b8b47…`；`index_mapping_514` active，800 映射。
- 与已签独立 800 证据同口径；结论仅这 800 键，不外推未索引全量。

显式披露：候选 v1 视图的索引/文本列在 DB 内解析到主库 `commerce_dw.m4_review_index_map` + `m4_review_sanitized_text`（候选库内无 `m4_review_*` 表），**非候选库原生**；3 个版本列来自 legacy v2（LEGACY_ONLY），provider 不伪称其原生 514。

## 构建器（draft）

- 20 项 metric doc 唯一 M01..M20，由已签 registry20/query20 与真实合同派生：backend、已签 SHA、可调用签名、facade、默认/合法 group、窗口、参数、单位、NULL 约定、row_keys、母体/分子分母。不照抄目标 514 不存在的 ADS，不制造已部署端点。
- M19：规则机器信号、rules_v2 only（rules_v1/human_gold 不可用）、coverage 非投诉率、多标签非互斥、无人工 gold。M10 raw ratio/基期尾月/min_orders=30；M11 不缩分母；M18 scalar 多行。M07=取消率，MC-07A 错误行声明保留。
- 原 28 条全部有去向（按已签 compatibility_matrix 逐 ID）：REUSE_EXACT 11（正文按 content_sha256 原字节，metadata 重绑）、REGENERATE 14、LEGACY_ONLY 3。20 新集合与旧 metric doc 的合并按 code 逐条决定（M01/M13 各替换 2 条旧 doc；12 个 code 无旧 doc），不假设净增 12 或固定 37。
- 复用正文约定与已签构建器逐字相同（`sha256("\n".join(body_lines))`，无尾换行）；3 条 method 复用正文 sha 与字节均等于已签原值。
- schema doc 基于 DDL sidecar（父 manifest `ddl_plan_sha256` 绑定）+ 本批 DESCRIBE 快照；缺失对象明确“无”，不建视图/DDL。
- 确定性：三次构建 `entries_sha256=9e46fab9…` 全等，四个内容文件字节相同；墙钟只在 `entry_manifest.generation`。
- 拒绝实测：重复 ID、依赖 SHA 漂移、依赖缺失、写域外路径、路径穿越（含 `--check`）。`publish_ready=false`、`released=false`。

## 测试

`tests.test_review_evidence_514` 28/28；`tests.test_kb514_build_entries` 14/14；均隔离 fixture，未复跑旧 42/87/48 或全 CSV。

## 完整性

scope witness 49/49、protected645 645/645 字节一致；旧 live slot / M4 指针 / legacy v2 未动；E 内无新字节码。同窗 E 内其它新文件（`commerce_metric_bridge`、`unified_metric_*`、`metric_*` 等）属并行 MC-07D 工作者，非本会话创建。

## 仍开

G4 应用只读凭据（本轮用 root 验证凭据做只读实测，不当作应用权限）；真实 embedding/检索；managed 会话接线与 reader/publisher/selector；恢复/回退演练；schema/method 的 11 条 REGENERATE 条目留后续批。

## 交 root

由 root 派独立 Flash 审本批源码、draft 与实测；本产出者不自行审批、不派任务。
