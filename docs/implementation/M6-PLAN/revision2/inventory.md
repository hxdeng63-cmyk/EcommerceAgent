# M6-PLAN revision2 — 修订盘点（只读方案，非实现）

`producer_session=session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869`；`actual_turn=11`；`planning_only=true`；`implemented=false`；`self_approved=false`；`ready_for_review=true`；`stopped_writing=true`。
静态核对原 `M6-PLAN/inventory.json` / `proposed_batches.json` 与 root 三条预审 notes；无 SQL/HTTP/凭据访问；已签数字只引用为已观测，不重算。另一主作者 14 已停写；MC-07E r2 由独立 Pro c817 在审，**不视为已通过**。

## root 三条 notes 的闭合

### N1 `M6-POLICY-EXTENSION-BINDING` — 已闭合（方案层）

f92 的真实授权面是 `ops/doris/prepare_readonly_514.py` L49–57 的 **10 个逐对象 SELECT**（`final_select_object_count=10`，`plan_sha256=f92a5562…`，`G4_closed=true`）。拿已签 DESCRIBE 快照逐列核对原 M6 必做：

| 工具 | 所需真实列 | 在 10 对象内？ |
|---|---|---|
| RFM | `dwd_fact_order`(status, purchase_ts, 金额) + `dim_customer`(`customer_unique_id`) | ✓ |
| 客户留存 Cohort | 同上；首购须全历史 `customer_unique_id` | ✓ |
| ABC-product | `dwd_fact_order_item`(product_id, price) | ✓ |
| ABC-category | `bridge_order_category`(category 键, item_amount) | ✓（**原 plan 误判需要 dim_category**） |
| ABC-seller | `dwd_fact_order_item`(seller_id, price) | ✓（**原 plan 误判需要 bridge_order_seller/dim_seller**） |
| 物流比较/异常/拆解 | `dwd_fact_order`/`_item`/`_payment`/`_review` + `bridge_order_category` | ✓ |

真正缺的只是**展示名装饰**：`dim_category`(PT→EN 名)、`dim_seller`(地理)、`bridge_order_seller`(订单级卖家归因)。结论：B1/B2 数据面**零扩权**；装饰名单独成可选批 B2b，走**新建独立 analytics 最小权限身份/profile**（首选）或独立审批的新 exact policy + profile + 消费者迁移。f92 批准件与原 profile 字节不变；本批不 GRANT。

### N2 `M6-REVIEW-CORPUS-VERSION-MIGRATION` — 已闭合（设计层，未实现）

53 知识 doc 与 800 评论索引是两套发布合同。真实流水线：`02_reviews.py`（DS02：`normalize_text` L240–247，`mask_pii_row` L250–262，同源装载于 `m4_corpus_common.load_ds02_rules` L71–74）→ `m4_corpus_sample/common`（corpus，`m4san1_<sha24>` L39，`REVIEW_KEY_RE` L41）→ `m4_corpus_load`（写 `m4_review_sanitized_text` / `m4_review_index_map`）→ `m4_build_index`（`_freeze` L76–103、新 dataset、`_load_index_map` L319–362）→ `m4_release` 指针/binding/gate。**不能用 KB publisher 发评论。**

全局单指针被 **3 处**耦合读取：
1. `review_evidence_514._pin_release` L114–122 → `assert_index_readable(全局)`；L218 `index_data_version==corpus_version`。
2. `m4_build_index._load_index_map` L351 **`DELETE FROM m4_review_index_map WHERE review_key IS NOT NULL`** — 换版本会清空旧 800 映射。
3. `commerce_knowledge_v2.load_authority` L120–128 从全局 `index_pointer` 推 index tuple — 换指针使所有已 pin 旧会话逐 Turn 重验失败或串数据。

多版本 authority 设计：新 corpus_version + 新 index_version + 新 dataset + **独立版本化元数据表**（绝不复用/清空旧表）；pointer 带版本（`release/indexes/<corpus_version>/pointer.json`，全局指针仅默认兜底）；provider/reader/selector 改为**按 pin/bundle 内 index tuple 直证归档字节**，旧 pin（b80e9cc0/162c16d3）继续通过。需演进 6 源 + 4 测试（见 proposed_batches M6-B3）。**gap：现无多版本 pointer API、无版本化表、无 corpus_version 维度 authority 校验。未实现。**

### N3 `M6-DENOMINATOR-AND-BATCH-EVIDENCE` — 已闭合（定义层）

五个已签观测各归其位：

| 数 | 口径 | 来源 |
|---|---|---|
| 99,224 | 全量 | `corpus__9b660bc6.json` population |
| 56,537 | empty_text 排除 | 同上 exclusions |
| **42,687** | `pool_eligible`（builder 资格池） | 同上 |
| **42,697** | M20 `any_text`（body 或非空 title） | MC-01 `metric_contracts_v2` |
| **40,968** | M20 `body_text` = M19 资格 | 同上 |

原 plan 把 42,697 当"候选分母"且与 42,687 混用——差 10、来源不同。最终索引分母 = 按精确定义跑出的 **accepted_keys**（DS02 normalize → 按 `review_key` 去重（02 L9：不预设 review_id 全局唯一）→ order 关联 → mask_pii 后非空 → 空白排除），**由真实运行产出，本批不编**。排除计数计划：n_total/empty_text/title_only/body_only/both/dedup_dropped/order_unlinked/pii_only/whitespace_only/accepted + 清单 SHA，逐批。

## N4 归属与契约

- **`cohort_v3` 不是客户留存**：M16 的 eligible cohort = delivered ∧ 三日期有效 ∧ 无 m13 排除 ∧ 有代表评分（`commerce_metrics_m4_v1.json cohort_rules`；`services/sql/m4_stats_cohort.sql`），是**订单群**用于差评率。M6 客户留存 Cohort 必须新建。
- 全部必做有归属：RFM/Cohort/ABC×3 → B1；物流/异常/拆解 → B2；展示名 → B2b（可选）；六类 KB + 扩容 → B4/B3；集成 → B5。不扩 MarketingFunnel/HA/复杂前端/持续补采。
- 可验收契约：as_of + observation_window；首购全历史（窗口内首购单列）；Cohort 右截尾 NULL；`distinct customer_unique_id`；ABC 阈值跨界 + 金额守恒（未舍入）+ 未知维度不丢账；送达时点可观测性；analysis_surface_v1 + FactRef + guard + owner DW 完整绑定随每 turn snapshot；检索只引用实际 indexed 计数。

## 批次（最少可落地，见 proposed_batches.json）

B1 客户分析三工具+契约（10 内）→ B2 运营比较（10 内）→ B2b 装饰名（可选，新身份）→ B3 评论扩容（多版本 authority，最重）→ B4 六类 KB → B5 集成（依赖 MC07E）。完整 48 集中 RC 只在 B5；B1–B4 跑受影响 + 小回归。所有 public API 标注"需演进/需新增"，现不存在的写 gap。

## 未实现声明

analysis_surface 工具、多版本 corpus/index authority、扩容 builder、独立 analytics 身份、六类条目化——**全部未实现**。实施依赖 MC-07E 最终签收 + 默认入口组合激活（另批），源码接口变更后再核准。

`default_chat20=8/20`；`full_V1=false`；M7 人工评审未标；`local_release_approved=false`；`full_project_complete=false`。
