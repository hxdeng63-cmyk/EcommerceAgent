# KB514B 执行报告（新命名空间 reader / publisher / 持久会话 bundle selector）

- 身份：`producer_session=session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869`；`actual_turn=4`；nativePro `yijing/glm-5.4/pro`（root 授权 prompt 所给）。
- 状态：`planning_only=false`；`self_approved=false`；`ready_for_review=true`；`stopped_writing=true`；`product_files_changed=true`（仅 scope 7 个新文件 + 本批 docs/Temp）；`runtime_compatibility_approved=false`；`default_chat20_implemented=false`；`local_default_metric_coverage=8/20`；`local_release_approved=false`；`full_project_complete=false`。
- 未发布 current/gate、未向 RAGFlow/embedding 发任何请求、未打开 live conversation DB、未写 DB；旧 645 与 commerce_m5/M4 原件未动。机器可读原件：`execution_report.json`、`evidence_manifest.json`。

## 交付（7 个新文件）

| 文件 | 行数 | 内容 |
|---|---|---|
| `services/commerce_knowledge_v2.py` | 271 | 新 namespace reader：`load_bundle`、`CommerceKnowledgeV2.query` |
| `services/commerce_knowledge_release_v2.py` | 489 | publisher：`BundleSpec`、`KnowledgeReleaseV2`（preflight/publish/status/rollback/smoke） |
| `services/knowledge_bundle_selector.py` | 277 | 持久会话 bundle pin（sqlite；legacy/kb514；CAS switch/rollback） |
| `scripts/knowledge/kb514_publish.py` | 142 | CLI（status/preflight/publish/rollback/smoke/pin-*） |
| `tests/test_commerce_knowledge_v2.py` | 257 | 17 项 |
| `tests/test_commerce_knowledge_release_v2.py` | 380 | 19 项 |
| `tests/test_knowledge_bundle_selector.py` | 212 | 15 项 |

## 最终真实签名（与计划的差异如实列出）

- **reader**：`load_bundle(namespace_dir)`；`CommerceKnowledgeV2(namespace_dir, rf=None).query(knowledge_type, question, *, top_k=5, similarity_threshold=0.2)`；`capabilities()`。
- **publisher**：`BundleSpec(namespace_dir, kb_version, dataset_name=None, header_tag='[commerce_kb]', pointer_version='commerce-kb-pointer-v2')`；`KnowledgeReleaseV2(spec, rf=None).preflight() / publish(*, allow_create=True, crash_after=None) / status() / rollback(*, to_release_seq, expected_current_seq) / smoke(questions)`。
- **selector**：`resolve_bundle_pin(conversation_id, conversations_root, *, requested=None, legacy=None)`；`pin_kb514(conversation_id, conversations_root, *, pin, verify)`；`switch_bundle_pin(…, new_pin, *, expected_pin_sha256, reason, verify=None)`；`rollback_bundle_pin(…, *, to_seq, expected_current_seq, verify=None)`；`read_pin` / `history` / `legacy_pin` / `pin_sha256`。
- **与计划差异**：`resolve_bundle_pin` 去掉了计划里未使用的 `verify` 形参；首 pin 单列为 `pin_kb514(..., pin, verify)`（计划未单列）。理由：首 pin 需要完整 pin + verify，不应藏在 resolve 里。`crash_after` 仅为测试注入参数。其余与计划一致。现有受管源码没有任何 bundle 参数，本批未改它们。
- **RF 真实公开面**（取自既有 `commerce_knowledge.py` / `commerce_knowledge_release.py`）：`rf.get/post/delete`、`rf.retrieve(dataset_ids, question, document_ids, top_k, page, page_size, similarity_threshold, vector_similarity_weight)`、chunk `.id/.document_id/.content/.similarity`。mock 只模拟这些。
- **只 import 的旧底层**：`list_datasets_public / list_documents / list_chunks / ensure_dataset / ensure_doc / sha256_text / atomic_write_json / make_client`。**绝不复用**：`classify_chunks / ensure_chunk / format_chunk_content / parse_chunk_header / publish / rollback_drill`（绑定旧 `KB_VERSION`，会把新 chunk 当 stray 删）。

## Reader

只读已 released 的不可变 bundle：current released ∧ gate open ∧ seq 相等 ∧ manifest 字节 sha 相等 ∧ kb_version 相等 ∧ `publish_ready=true` ∧ dataset 绑定 ∧ entries/chunks 规范 sha 复算 ∧ index_reference 一致 ∧ 逐条 body sha 与 chunk 头四重。query 仅本 dataset + ktype 绑定 docs；拒旧头 `[commerce_m5_kb]`、跨版本、body 漂移、unknown doc、chunk-entry-doc 不符；query 后重校验，中途漂移即丢弃；网络错误保留失败。空类型本地空条件不发请求；top_k 1..30、threshold 0..1。

## Publisher

- **preflight 零网络**：源字节（scope/registry20/后端）、条目/body/metadata、旧 28 去向、dataset/index 绑定、publish_ready。
- **真实 49 draft**（复制到 Temp 作 candidate）：`preflight` 与 `publish` 都在任何 RF 调用前以 `DRAFT_NOT_PUBLISH_READY` 拒绝，原因是 11 条旧 schema/method 待再生成；原件 `publish_ready=false` 未改，无 `--force` 旁路。
- **candidate→released 的输入**：`bundles/<kb_version>/candidate/` 下完整五文件，且 manifest `publish_ready=true`、decisions 无 `REGENERATE_PENDING`、`dataset_id` 已绑、index_reference 完整。
- **远端**：唯一名 `commerce_kb_514_<kb_version>`；doc 名内容寻址；只操作本版本自有 docs/chunks；旧/跨版本 chunk → 拒绝，绝不 delete；scope 外 dataset 拒绝；未知 outcome 只读回查不盲重放；发布前后核对旧 28 篇 28/28 与 800 评论 index 800/800。
- **写入**：staging 每条目落盘 + journal → gate closed → 提升后 bundle + 不可变历史 `releases/<seq>__<sha8>.*` → current → gate open。
- **崩溃恢复（注入实验）**：五个步骤各注入中断，新实例续跑；已完成条目不重复创建；未完成 release gate 不 open；current 已写而 gate closed 走恢复而非 `already_current`。
- **rollback**：只回指 journal activated + 不可变历史字节（路径穿越、字节漂移均拒）；`expected_current_seq` 防 ABA/并发；不删除数据。

## Selector

存储在与 `UnifiedTaskSpace` 相同的会话库 `<root>/<conv_id>/_system/unified_turns.sqlite`（conv_id 既有规则为路径安全锚），新增独立表 `conversation_bundle` / `conversation_bundle_history`，不改既有表。无记录会话返回 LEGACY（不落库，零写盘）；kb514 首 pin 必须 `verify=reader.load_bundle` 通过；并发首 pin 恰一成功；已 pin 会话忽略 `requested`；switch CAS；rollback 回指历史且目标为 kb514 须 verify（index 漂移 fail-closed，不悄悄换数据）。实测：持久重开、8 线程并发首 pin、CAS、ABA、非法 conv id 零副作用、draft 不许 pin。

## CLI

`--help` exit 0；`status` exit 0（真实 namespace：current=null, gate=null）；`preflight` 拒 `CANDIDATE_DIR_MISSING` exit 2；`publish` 拒 `PUBLISH_NOT_AUTHORIZED_IN_THIS_BATCH` exit 3。import 与 `--help` 不连网；无自由 SQL/任意库表参数。

## 测试

51/51：selector 15、reader 17、publisher 19。隔离 Temp / mock RF；未复跑旧 42/800/9CSV。Temp 内端到端：publish(mock) → `pin_kb514(verify=reader)` → 经 pinned namespace 查询 ok。

## 完整性

scope witness 65/65、protected645 645/645 字节一致；真实 namespace 无 current/gate；真实 draft 未动；live conversation sqlite 最新 mtime 为 2026-12-10；E 内无新字节码。同窗 E 内 `metric_graph/validate` 等主线改动属并行 Pro，非本会话创建。

## 仍开

G4 运行期应用只读凭据；真实 RAGFlow/embedding/retrieval 未测；managed 会话接线（未改 conversation/adapter/specialists/router）；11 条旧 REGEN 与缺失 ADS 正文重绑 pending；6 类覆盖与评论扩容仍在总计划。本地恢复为注入实验，非真实断电/网络实验。

## 交 root

由 root 派独立 Flash 审本批 7 文件与协议；本产出者不自行审批、不派任务。
