# KB514 最小实施方案（planning_only，未实施，未自批）

- `producer_session=session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869`；`actual_turn=1`；`provider/model/tier=null`。
- `planning_only=true`、`self_approved=false`、`implementation_started=false`、`local_release_approved=false`、`full_project_complete=false`。所有决定权在 root。
- 机器可读原件：`implementation_plan.json`（接口签名、文件 scope 与 64 位 SHA、命令、验收、切换与恢复的完整字段）；本 MD 是其人读摘要。`evidence_manifest.json`（`inventory.py` 实算）核对本文件所引每个路径的 SHA。

## 0. 建议

正式版本化再生成优于口头兼容：新 `kb_version`（建议 `commerce-kb-514-v1`）+ 新 RAGFlow dataset（建议 `commerce_kb_514_v1`）+ 真实 embedding/检索验收 + 指针切换与回滚。DV-04 的 KB 派生（改标签复用正文）不作为 514 KB 的交付物。

## 1. 需 root 裁定（D1–D9）

| id | 决定 | 事实 | 建议 |
|---|---|---|---|
| D1 | 是否采纳本矩阵作为 MC-07A deferred 的“精确 KB 新旧兼容图” | “可兼容”仅 11/28 | 采纳矩阵；不批 `kb_dw_pairing` 原文 |
| D2 | DV-04 激活是否继续写 KB 三件派生文件 | 演练派生=正文/dataset 不变、仅改标签，24/28 条 source_sha256 自相矛盾 | a：DV-04 不写 KB 派生文件（需 DV 阶段授权改 `dv04_binding.py`/`release_ext.py` 并复审） |
| D3 | live slot 9 个受保护文件的放行 | `u1_gate.baseline` 逐件断言字节，无演进通道 | 发布前出具放行授权 + 旧字节归档；此前发布 BLOCKED |
| D4 | 承载拓扑 | reader 路径常量受 645 保护 | hybrid：不可变 bundle 目录 + 现 live slot 指针 |
| D5 | 发布器复用边界 | `classify_chunks/ensure_chunk` 绑定模块常量 `KB_VERSION` | 不改受保护发布器；新增 `services/commerce_knowledge_release_v2.py` |
| D6 | `knowledge_explain` 进程缓存是否本批修 | `specialists.py` 属 U3 受管 12 路径 | 本批不动，登记 U3 后续演进 |
| D7 | 是否批准 12 个新指标 doc 的来源清单 | expansion 合同 v1–v4 + M19 绑定均已签 | 批准来源；core8 八指标的“514 执行”表述待 core8 采纳 |
| D8 | `m4_v_review_evidence_v2` 不在 DV-04 切换集 | 模板注明“数据版本变化须重装” | a：激活前扩切换集；否则与 v1 混版 |
| D9 | KB 文本是否允许内嵌时点/指针事实 | 2 条内嵌 pointer seq/version/观测时间，派生后失真 | 改引用式，静态 KB 不内嵌 |

## 2. 接口级阻断与最小修法

| id | 级别 | 事实 | 最小修法 |
|---|---|---|---|
| KB514-B1 | BLOCKED | `commerce_knowledge_release.py`：`publish(rf=None, *, allow_create=True, force_new_seq=False)` 无 bundle 参数；`classify_chunks` 用模块常量 `KB_VERSION='commerce-m5-kb-v1'`，`ensure_chunk` 会把新版本 chunk 当 stray 删除；`DATASET_NAME/HEADER_TAG/路径` 均为常量 | 新增参数化发布模块；只 import 复用 `make_client/list_*/ensure_dataset/ensure_doc/sha256_text/atomic_write_json` |
| KB514-B2 | BLOCKED | live slot 9 文件 + reader/发布器/构建器/CLI/测试 + 消费者 + 源注册表都在受保护基线 645 内；`publish/verify-views/smoke/构建` 都会改写它们 | root 放行授权 + 归档；新工具证据写非保护目录 |
| KB514-B3 | BLOCKED | `commerce_knowledge.py`：`load_state()`/`CommerceKnowledge.__init__` 只读单一硬编码路径；`KTYPES` 固定三类；`parse_chunk_header` 只认 `[commerce_m5_kb]` | 沿用同路径、同头标签与四字段格式（仅换 `kb_version` 串）；会话钉住由新增 `services/commerce_knowledge_bundle.py` 供给新代码 |
| KB514-B4 | OPEN | `specialists._knowledge()` 进程级缓存无失效 | 缓存按指针身份键控；需 U3 演进授权 |
| KB514-B5 | BLOCKED | `release_ext.VIEWS_ALL` 不含 `m4_v_review_evidence_v2` | 见 D8 |
| KB514-B6 | BLOCKED | DV-04 `candidate_activated=false`、`activation_approved=false`；本机 active DV 仍为 b1bc | KB514 排在 DV-04 激活与 DEV-INTEGRATION-01 之后 |
| KB514-B7 | BLOCKED | 真实 embedding/检索验收需要服务通道（DEV-DNS-01 pending） | 实施阶段按验收条目实测，不得预称 |
| KB514-B8 | OPEN | core8 候选适配器未冻结（未读） | core8 采纳前不写“514 执行已等价” |
| KB514-B9 | INCOMPATIBLE | DV-04 的 KB 派生是改标签复用正文 | 见 D2 |
| KB514-B10 | OPEN | `m5_build_entries.py` 构建期连库并写受保护路径 | 新构建器离线构建 |

## 3. 实际接口（详见 JSON `actual_interfaces`）

- reader：`load_state() -> dict`（L32）；`CommerceKnowledge.__init__(self, rf=None)`（L63）；`query(self, knowledge_type: str, question: str, *, top_k: int = 5, similarity_threshold: float = 0.2) -> dict`（L88）；`KTYPES = ("schema","metric","method")`（L17）。
- 发布器：`format_chunk_content(entry)`（L76）、`parse_chunk_header(content)`（L84）、`classify_chunks(chunks, entry)`（L101）、`ensure_dataset(rf, name)`（L192）、`ensure_doc(rf, dataset_id, doc_name, blob, stats)`（L228）、`ensure_chunk(rf, dataset_id, doc_id, entry, stats)`（L264）、`publish(...)`（L374）、`rollback_drill(rf=None)`（L449，仅同内容回指）。
- 旧 CLI：`python -X utf8 scripts/knowledge/m5_publish_kb.py {verify-views|precheck|publish|rebind|status|rollback-drill|smoke|postcheck} [--force-new-seq]`。
- DV-04：`rebind_kb_manifest(old_manifest, new_dv, new_m4_index_observed)`（L170）、`rebind_kb_current(...)`（L191）、`derive_m4_kb_artifacts(...)`（L257）；`release_ext`：`VIEWS_*`（L47-51）、`DERIVED_FILES`（L57）、`verify_bindings`（L600）、`verify_metrics`（L666）。
- 消费者：`CommercePlanner._kb_block` → `query("method", question, top_k=3)`；`nodes.kb_reload_check` 比 `kb_version/release_seq/manifest_sha256`；`specialists.knowledge_explain(query, knowledge_type="all", top_k=3)`；`CommerceRuntime.create()` → `load_state()`。

## 4. 文件 scope（当前 64 位 SHA 与保护依据）

| 路径 | 动作 | 当前 SHA256 | 保护依据 |
|---|---|---|---|
| `services/commerce_knowledge.py` | 不改 | 58a8c674bdd28919… | 受保护基线 645 |
| `services/commerce_knowledge_release.py` | 不改 | 5b2a5379e2f42284… | 受保护基线 645 |
| `scripts/knowledge/m5_build_entries.py` | 不改 | 9dfe41dc84b5106a… | 受保护基线 645 |
| `scripts/knowledge/m5_publish_kb.py` | 不改 | e2750414c5f38e25… | 受保护基线 645 |
| `tests/commerce/test_knowledge_release.py` | 不改 | be7093ba911c021c… | 受保护基线 645 |
| `agent/commerce/planner.py` | 不改 | 795e39612738c06f… | 受保护基线 645 |
| `agent/commerce/nodes.py` | 不改 | 65a38b4b432a37a2… | 受保护基线 645 |
| `agent/commerce/graph.py` | 不改 | 6565899fe6191786… | 受保护基线 645 |
| `services/commerce_facade.py` | 不改 | 1257ccbacd39f3c6… | 受保护基线 645 |
| `services/commerce_production_v3.py` | 不改 | 7c91e4d1eac8ea96… | 受保护基线 645 |
| `services/commerce_report_surface_v2.py` | 不改 | 61dc3d489a86968c… | 受保护基线 645 |
| `agent/unified/specialists.py` | 仅阶段授权后演进 | 2836066fe9524192… | legacy 绑定 + U3 受管 12 |
| `services/unified_commerce_adapter.py` | 不改 | aef17efc910debbf… | legacy 绑定 + U3 受管 12 |
| `services/unified_runtime.py` | 不改 | d001f0faa897c537… | legacy 绑定 + U3 受管 12 |
| `etl/dwd_rep_d04/dv04_binding.py` | 仅阶段授权后演进 | d9fd8ca25e048bf3… | 三表外（受阶段采纳记录约束） |
| `etl/dwd_rep_d04/release_ext.py` | 仅阶段授权后演进 | 4850ee9b2185a165… | 三表外（受阶段采纳记录约束） |
| `etl/dwd_rep_d04/dv04_cli.py` | 不改 | dce9bdb87bc59d24… | 三表外（受阶段采纳记录约束） |
| `etl/dwd_rep_d04/dv04_read_adapter.py` | 不改 | ff671e985c6c9b9f… | 三表外（受阶段采纳记录约束） |
| `tests/etl/test_dv04_binding.py` | 不改 | 035e0e2044259085… | 三表外（受阶段采纳记录约束） |
| `tests/test_u3_04_rt09_knowledge.py` | 不改 | 4927df1a49d0412e… | 三表外（受阶段采纳记录约束） |
| `services/m4_ragflow_transport.py` | 不改 | 966c7387f6e6b05f… | 三表外（受阶段采纳记录约束） |
| `services/m4_corpus_client.py` | 不改 | e9a523697bd3b8bb… | 三表外（受阶段采纳记录约束） |
| `services/m4_doris_client_cand.py` | 不改 | a586e43cb0cf7cc2… | 三表外（受阶段采纳记录约束） |
| `services/monthly_analysis.py` | 不改 | a54b93a6b4dc2722… | 受保护基线 645 |
| `services/m4_query_filters.py` | 不改 | a62bf718f409d3c0… | 受保护基线 645 |
| `config/metrics/commerce_metrics_v1.json` | 不改 | e869e9d567ffe377… | 受保护基线 645 |
| `config/metrics/commerce_metrics_m4_v1.json` | 不改 | 0615401ab2a37145… | 三表外（受阶段采纳记录约束） |
| `knowledge/generated/commerce_m5/kb_manifest.json` | 发布时覆盖（须放行授权） | 6fc93719e881b5d1… | 受保护基线 645 |
| `knowledge/generated/commerce_m5/release/current.json` | 发布时覆盖（须放行授权） | 4bd5f1e1603aec96… | 受保护基线 645 |
| `knowledge/generated/commerce_m5/release/gate.json` | 发布时覆盖（须放行授权） | 373dc611d28667f4… | 受保护基线 645 |
| `knowledge/generated/commerce_m5/release/journal.jsonl` | 发布时覆盖（须放行授权） | a17089d01efd7b4b… | 受保护基线 645 |
| `knowledge/generated/commerce_m5/staging/entries_staged.json` | 不改 | 60a1a4d22ad1007a… | 受保护基线 645 |
| `knowledge/generated/commerce_m5/release/pre_publish_datasets.json` | 不改 | bbecce57593ea66c… | 受保护基线 645 |
| `knowledge/generated/commerce_m5/release/post_publish_datasets.json` | 不改 | 109a001600e02446… | 受保护基线 645 |
| `knowledge/generated/commerce_m5/release/retrieval_smoke_result.json` | 不改 | 2d99d83d9e839b49… | 受保护基线 645 |
| `knowledge/generated/commerce_m5/release/verify_views_result.json` | 不改 | b40bfde046333e66… | 受保护基线 645 |
| `knowledge/generated/d07/d07_schema_registry.json` | 不改 | 147213afc352bb84… | 受保护基线 645 |
| `knowledge/generated/d07/d07_metrics_registry.json` | 不改 | 17ba7a05348a3fa2… | 受保护基线 645 |
| `knowledge/generated/m4/v2/m4_schema_registry_v2.json` | 不改 | 70f6318b8e52350e… | 三表外（受阶段采纳记录约束） |
| `knowledge/generated/m4/v2/m4_metrics_registry_v2.json` | 不改 | ca51c08989a32c07… | 三表外（受阶段采纳记录约束） |
| `knowledge/generated/m4/release/index_pointer.json` | 不改 | 1dd2efcd2bcba472… | 受保护基线 645 |
| `config/metrics/commerce_metric_expansion_v1.json` | 不改 | ee4251e0ced7fb65… | 三表外（受阶段采纳记录约束） |
| `config/metrics/commerce_metric_expansion_v2.json` | 不改 | cbca73348b28c060… | 三表外（受阶段采纳记录约束） |
| `config/metrics/commerce_metric_expansion_v3.json` | 不改 | 7c9d8a5b649da697… | 三表外（受阶段采纳记录约束） |
| `config/metrics/commerce_metric_expansion_v4.json` | 不改 | 51694667dd54eefd… | 三表外（受阶段采纳记录约束） |
| `config/metrics/m19_implementation_contract_v1.json` | 不改 | 2729b705bdfc0668… | 三表外（受阶段采纳记录约束） |
| `config/metrics/m19_complaint_rules_v2.json` | 不改 | 2127d8d5a6d0a989… | 三表外（受阶段采纳记录约束） |
| `services/commerce_metric_expansion/catalog.py` | 不改 | 3e7fd7b5f56c183e… | 三表外（受阶段采纳记录约束） |
| `services/commerce_metric_expansion/m19_query.py` | 不改 | 3b13988d0d6861e2… | 三表外（受阶段采纳记录约束） |
| `services/sql/d07_category_monthly.sql` | 不改 | c424b0f005c165fd… | 受保护基线 645 |
| `scripts/knowledge/kb514_build_entries.py` | 新增（E 中不存在） | — | 新文件 |
| `services/commerce_knowledge_release_v2.py` | 新增（E 中不存在） | — | 新文件 |
| `scripts/knowledge/kb514_publish.py` | 新增（E 中不存在） | — | 新文件 |
| `services/commerce_knowledge_bundle.py` | 新增（E 中不存在） | — | 新文件 |
| `tests/commerce/test_knowledge_release_v2.py` | 新增（E 中不存在） | — | 新文件 |
| `tests/commerce/test_knowledge_bundle.py` | 新增（E 中不存在） | — | 新文件 |
| `knowledge/generated/commerce_kb_514/bundles/commerce-kb-514-v1/kb_manifest.json` | 新增（E 中不存在） | — | 新文件 |
| `knowledge/generated/commerce_kb_514/bundles/commerce-kb-514-v1/entries_staged.json` | 新增（E 中不存在） | — | 新文件 |
| `knowledge/generated/commerce_kb_514/bundles/commerce-kb-514-v1/build_report.json` | 新增（E 中不存在） | — | 新文件 |

## 5. bundle 设计（拟增，未实施）

- 不可变 bundle：`knowledge/generated/commerce_kb_514/bundles/<kb_version>/{kb_manifest.json,entries_staged.json,build_report.json,publish_receipt.json}`。
- 证据与回滚：`knowledge/generated/commerce_kb_514/evidence/<kb_version>/…`、`knowledge/generated/commerce_kb_514/backups/<release_seq>/…`（不写 `commerce_m5/release/`）。
- live slot：`knowledge/generated/commerce_m5/{kb_manifest.json,release/current.json,release/gate.json,release/journal.jsonl}`（路径由受保护 reader 常量决定）。
- 条目集建议：REUSE_EXACT 11 + REGENERATE 14 + LEGACY_ONLY 3（带 `legacy_pin` 标注）+ 拟增 12 指标 doc = 40（名义值，未发布）。
- 顺序约束：DV-04 激活（视图重指、M4 index pointer→seq 3）先于 KB514 构建/发布。

## 6. 构建、验收、切换、恢复（要点）

1. S1 离线构建：源=激活后的合同/注册表 + 父 manifest（sha 必须等于 `bba39105…`）+ 对账行 + `index_pointer`（仅引用）+ 本盘点决定；零 DB/HTTP，不写受保护路径。
2. S2 只读预检：active DV=514、index pointer released、8 个 REGENERATE schema 条目的 live 定义 SHA（`SHOW CREATE VIEW` 回显）与演练 plan 预核对、放行授权存在、旧 dataset 28/28 与 800/800 仍在。
3. S3 真实发布：新 dataset；逐条 ensure；未知 outcome 只读 reconcile。
4. S4 检索验收（本轮未执行）：title 查询 top-1 自身 N/N 且 provenance 为新版本；旧 4 问 smoke 仍命中；负向（旧头 chunk / 改一字节 / gate closed / manifest 漂移）全部 fail-closed；旧 dataset 未改；切换前实例继续按旧指针检索、validate 阶段报 `KB_VERSION_DRIFT`。
5. S5 指针切换：写 `kb_manifest.json` → 原子写 `current.json`（seq 4→5、kb_version、manifest sha、dataset、bindings、`m4_index_observed`、`data_version=514…`）→ 原子写 `gate.json`（seq 5）→ 追加 `journal.jsonl`。两写之间 reader fail-closed（`KNOWLEDGE_GATE_CLOSED`），统计链不受阻。`index_pointer.json` 不由 KB 发布器改写。
6. S7 恢复：先在隔离命名空间演练真实回滚（恢复 `backups/4/` 四件并复核 `load_state`）；失败恢复矩阵见 JSON。

## 7. 命令：现有与拟增

- 现有（会改受保护文件，勿对 live slot 运行）：`verify-views`、`smoke`、`publish`/`rebind`、`rollback-drill`、`m5_build_entries.py`。
- 现有（只读可用）：`status`、`precheck`、`postcheck`；`dv04_cli.py preflight|status --mode production`；`ops/dsh/u3_gate.py`。
- 拟增（未实现）：`scripts/knowledge/kb514_build_entries.py`、`scripts/knowledge/kb514_publish.py {precheck|publish|smoke|verify-views|status|rollback}`、`tests/commerce/test_knowledge_release_v2.py`、`tests/commerce/test_knowledge_bundle.py`。完整命令行见 JSON `commands`。

## 8. 覆盖缺口：12 个拟增 doc（未发布）

M03 `m03_goods_unit_sales_delivered`、M05 `m05_payment_value_sum`、M06 `m06_freight_amount_delivered`（合同 v1）；M07 `m07_order_cancel_rate`、M08 `m08_observed_distinct_customers`、M09 `m09_observed_repeat_purchase_rate`（v2）；M12 `m12_avg_delivery_duration`、M14 `m14_ontime_delivery_rate`、M17 `m17_review_record_bad_rate`、M20 `m20_review_comment_coverage`（v3）；M18 `m18_payment_type_value_share`（v4）；M19（`m19_implementation_contract_v1.json` + `M19_ADOPTED_FACT_BINDING_V1.json`，规则分类，非人工金标）。各合同的 `warehouse_binding` 已显式绑定 514 父 manifest `bba39105…`。旧 KB 的 11 条 metric 条目只覆盖 8 个 core 规格。

## 9. 不声称

未生成新正文/embedding、未构建代码、未改 E；未做 DB/HTTP/git；未读 core8 未冻结代码；未产人工 gold；六类知识覆盖、评论扩容、M6/M7 未完成；真实检索验收与本机版本恢复未执行且要求不取消。
