# KB514 实施计划 revision2（planning_only，未实施，未自批）

- `producer_session=session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869`；`actual_turn=2`；`provider/model/tier=null`。
- `planning_only=true`、`self_approved=false`、`ready_for_review=true`、`stopped_writing=true`、`product_files_changed=false`、`runtime_compatibility_approved=false`、`local_release=false`、`full_project=false`。
- 机器可读原件：`implementation_plan.json`（SHA、类别、ledger 由 `plan_verify.py` 实算填入并复核）；`wiring_matrix20.json`；`index800_check.json`；`evidence_manifest.json` 最后生成。上一版 `../implementation_plan.json`（独立审 fail）原件不可变，本版取代其结论但不改写它。

## 1. 路线（root 已裁定，不再询问）

- 新版本目录 `knowledge/generated/commerce_kb_514/`（versioned bundles + 独立 manifest/current/gate/journal）。
- 新增 reader / publisher / selector 模块；受管入口（U3 受管 12 路径）在 exact-source 归档与批准后演进。
- 原 645 不释放；不写旧 `commerce_m5` live-slot 三文件；不全局切旧 9 视图；不改 legacy `m4_v_review_evidence_v2`。
- 原 645 内的消费者不改，经新模块与新入口适配，不列入可修改范围。

## 2. 五个阻断的修复

| 阻断 | 修复 |
|---|---|
| 11 条 REUSE_EXACT 被当成可运行 | 只代表正文 chunk 可按原字节复用。其中 5 条的全部目标对象在候选 514 库不存在（`ads_v_sales_overview`、`m01`×2、`m04`、`m10`；`m11` 的 d07 投影同样不在），今天只能读 active DV=b1bc，在 514 下不可运行。 |
| 新 doc 端点 | 每条 doc 必须写实际 514 数值后端与受控只读面，禁止照抄旧 ADS/DWS 端点行。core8 未签前，8 个 core 指标在 514 没有已签可运行面，文档只能写“口径 + 等价证据 + 待签后端”。 |
| M07 真值 | `wiring_matrix20.json`：M07=取消率（`order_status='canceled'` / 全部下单），来源=已签 MC-01 `metric_contracts_v2` + expansion v2。MC-07A/revision3 的 M07 行是错误原件，保持不可变、不作来源。 |
| v2 视图混版 | `m4_v_review_evidence_v2` 明确 LEGACY_ONLY；514 证据 provider 见第 4 节。 |
| 800 行级缺证 | 已实测，见 `index800_check.json`：12/12 通过。 |

## 3. 会话 bundle 持久钉住（真实路径）

现有链（实际签名）：`POST /api/unified/ask` → `unified_ask(payload)` → `UnifiedRuntime.ask(query, thread_id=None, *, capability="auto", mode="conversation", deadline_seconds=None)` → `resolve_conversation(thread_id)`（sqlite `unified_thread_alias.sqlite`，重启后恢复）→ `ConversationSession.ask(user_text, *, budget, deadline, force_action=None)` → `_persist(ctx, *, task_id=None, state=None)` 写 `<conversation>/…/unified_turns.sqlite` 的 `unified_turns`（含 `detail_json`）。

计划（全部 PLANNED，仓库中不存在；现有源码没有 bundle 参数）：

- pin 记录：同一 `unified_turns.sqlite` 新增 `conversation_bundle`（会话级）与追加表 `conversation_bundle_history`；每 Turn 在 `detail_json["bundle"]` 记当轮 pin。pin 含 DW（库、data_version、父 manifest sha）、KB（namespace、kb_version、release_seq、manifest sha）、index（index_version、corpus_version、pointer sha、dataset）。
- 无记录的旧会话 = LEGACY pin（b1bc + `commerce-m5-kb-v1`/seq 4 + 索引 b80e9cc0），行为与今天逐字相同；只有新 thread_id 首次出现时 `payload.bundle="kb514"` 才写新 pin；已有 pin 的会话忽略 requested，不静默切换。
- 每个 Turn 开始从 sqlite 重读 pin；`resolve_turn` 的意图路由不变——bundle 是会话属性。
- knowledge 路径：`knowledge_factory(budget, deadline, bundle_pin=pin)` → `knowledge_compiled_subagent(..., bundle_pin=pin)` → 新 reader。commerce 路径：`submit(..., bundle_pin=pin)` → `_build_planner(bundle_pin=pin)` → 新 reader 与 514 数值后端。
- 切换/回退：显式 CAS（`switch_bundle_pin(..., expected_pin_sha256, reason)`、`rollback_bundle_pin(..., to_seq, expected_current_seq)`），下一 Turn 生效，在途 Turn 沿用其 detail 里的 pin。

## 4. 514 证据 provider（只读 projection，不建视图）

消费者必需 16 列。候选 `m4_v_review_evidence`（13 列，DESCRIBE 已核）提供身份/评分与索引映射；legacy v2 视图按 `review_key` 连接补 3 个版本列（`text_data_version`、`sanitized_version`、`index_dataset_id`）。计划模块 `services/review_evidence_514.py` 复刻 `review_index` 判据①–⑥，缺任一列即 fail-closed，不声称少字段足够。

缺口：候选库应用只读凭据面未签（`CandClient` 现用 root 配置）；3 个版本列依赖已钉索引，将来重建索引须重发 bundle。

## 5. 命名空间 reader / publisher

- `services/commerce_knowledge_v2.py`：`load_bundle(namespace_dir)`、`CommerceKnowledgeV2.query(...)`，并复核 `manifest.index_reference == 现 M4 index_pointer`，不符即 `KB_INDEX_POINTER_DRIFT`。
- `services/commerce_knowledge_release_v2.py`：只写 `commerce_kb_514/**`；只新建唯一名 dataset；发布前后断言旧 dataset 28/28 与 800/800 不变；回退只回退命名空间指针。
- 不复用旧发布器的 `classify_chunks`/`ensure_chunk`（绑定模块常量，会把新版本 chunk 当 stray 删除）；只 import 复用已参数化函数。
- 真实 embedding/检索验收、本机重启恢复与回滚演练保留为执行门，本轮不执行。

## 6. 20 docs 门槛

`wiring_matrix20.json`：11 条 engine 查询实现已签、M19 查询已签、core8 适配在最后 ISO 复审（未读）。registry20 / query facade 未签收；新 20 docs 的生成以二者签收与数值 facade 通过为依赖门槛。现状默认入口 8/20。

## 7. 执行门

G1 core8 签收；G2 registry20/query facade + 数值 facade；G3 受管入口 source_evolution_authorization；G4 候选库应用只读凭据面；G5 真实检索验收与恢复演练；G6 DEV-INTEGRATION-01。

## 8. 源文件 scope

逐路径的 64 位 SHA、保护类别（PROTECTED645 / LEGACY_BINDING / U3_MANAGED / 三表外）与 ledger 摘要见 `implementation_plan.json` 的 `source_scope`（由 `plan_verify.py` 实算并复核）。原 645 文件全部标为不改；计划新增文件在 E 中不存在、不带 SHA。

## 9. 不声称

未发布、未 embedding、未写 E、未执行 DDL/DML；未读 core8 未冻结代码；未生成新 doc；不称 20 运行时完成；DV-04 未激活；真实检索与本机恢复未执行且要求保留。
