# M6-PLAN revision2 独立审查 review-1 —— 只读修订方案（planning_only）

- stage `M6-PLAN/revision2` · review_id `M6-PLAN-review-1` · **verdict: `pass`**（`plan_approved=true`；仅允许 root 下一步按精确源/SQL/数据范围逐批授权，**不授权本批实现**）
- reviewer_session `session-5acea025-f364-45a7-a811-3fa812d4afc4`（同一真实独立 Pro 会话，CLOSED2 后 actual_turn `3`）· native_tier pro · yijing/glm-5.4 · 身份文件只读 SHA256 `70bdaa4b41205e53bfb2275d34b2eee37c17552e3bde229288a53f4704a9922e`
- producer_session `session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869` · producer_actual_turn `11`（已停写，与本人不同；另一 Pro 在审 MC 入口，未碰其产物）
- report_sha256 `10f9efb47c6e18863351decf254413533c36f5d727f2d306bdafb646fad7a573` · stopped_manifest_sha256 `b9d9ce5d95c4a8ac68e667a40f42ed64832c70fd32500cf9c75097a1a82f6bb0` · scope_sha256 `8e01311866655658f66af3390a42a444c49edb90174a0b17e3efe0d3e3f651a5`（三件均中）
- `planning_only=true` · `product_implemented=false` · `implementation_authorized=false` · `default_activation=false` · `local_release_approved=false` · `full_project_complete=false`
- 审查方式：**静态核对真实符号与已签件**（`static_audit.py` → `results.json`）；零 SQL / HTTP / RF / 模型 / 凭据访问；E 与旧 C 只读；唯一写域 `C:\...\m6_plan_pro_review_r2\**`。

## 1. 结论

方案在**事实层全部核实成立**，在**设计层**对 root 三条预审 notes 给出了闭合、可执行、未虚构接口的迁移与契约；无阻塞发现。pass 附 9 条非阻塞但**须在对应批次授权前绑定**的精确化条件（§4）。本 pass 不改变任何权限、不触发 GRANT、不激活任何入口。

## 2. root 三条 notes 的独立核验

| note | 方案闭合 | 本人核验 |
|---|---|---|
| **M6-POLICY-EXTENSION-BINDING** | B1/B2 数据面零扩权；装饰名（dim_category/dim_seller/bridge_order_seller）单独 B2b，走新建独立 analytics 身份/profile（首选）或独立审批新 exact policy；f92 与原 profile 不变；本批不 GRANT | `ops/doris/prepare_readonly_514.py` L49–57 `SELECT_OBJECTS` 解析常量后**恰为方案所列 10 对象**（NUMERIC20 8 + REVIEW_PROVIDER 2，含 `commerce_dw_cand_g514423729791_m19v1.dwd_rt_rc2_0b5eedc0ffee`、`commerce_dw.m4_v_review_evidence_v2`）；L93 `check_grant_shape` 要求 TablePrivs **恰为** `len(SELECT_OBJECTS)`；`APP514_RO_root_adoption.json`：`plan_sha256=f92a5562…`、`final_select_object_count=10`、`G4_closed=true`。**逐列核对已签 DESCRIBE 快照**：`dwd_fact_order` 含 item/freight/payment_amount_sum、rep_review_score、late_flag、delivery_duration_days、m13_excluded_reason，**无** customer_unique_id/seller_id/product_id；`dim_customer` 含 customer_unique_id/customer_state；`dwd_fact_order_item` 含 product_id/seller_id/price/freight_value；`bridge_order_category` 含 category/translated_flag/item_amount。装饰三表存在于快照但**不在 f92**。→ 方案"8 工具全在 10 对象内、仅展示名缺口"成立；原 revision1 "需额外 SELECT … f92 语义政策不变"已被取代 |
| **M6-REVIEW-CORPUS-VERSION-MIGRATION** | 两套发布合同（53 知识 doc publisher vs m4 评论索引）；真实流水线 02 DS02 → corpus → load → build_index → release；三处全局指针耦合；多版本 authority 设计（新 corpus/index/dataset + 独立版本化元数据表；`release/indexes/<corpus_version>/pointer.json`；provider/reader/selector 按 pin 直证；旧 800 与旧 pin 保全）；明确"现无多版本 API，未实现" | 符号逐行核实：`normalize_text` L240–247、`mask_pii_row` L250–263、review_key 规则 L9–10、`load_ds02_rules` importlib L71–77、`SAN_COMBINE_SPEC/SANITIZED_VERSION/REVIEW_KEY_RE` L35/39/41、`_freeze` L76、`_ensure_dataset` L106、`_load_index_map` L319、**`DELETE FROM m4_review_index_map WHERE review_key IS NOT NULL` L351**、`m4_release.assert_index_readable` L270（读全局 gate/journal/pointer）、`review_evidence_514._pin_release` L114–123（L120 调全局 assert_index_readable；L218 `index_data_version==corpus_version`）、`commerce_knowledge_v2.M4_INDEX_POINTER` L45 / `load_authority` L88 / `PIN_INDEX_KEYS` L270、selector `verify_pin_strong`。`pointer_for`、`indexes/` **不存在**（方案标注为"需新增"属实）；现有 `verify_archived_manifest`（按 `{kind}__{corpus_version[:8]}.json` 直证归档字节）可复用于按版本直证。原 revision1 "发布由既有 publisher" 已被"不能用 KB publisher 发评论"取代 |
| **M6-DENOMINATOR-AND-BATCH-EVIDENCE** | 五数各归其位；42,697 不是分母；与 42,687 差 10 来源不同；40,968=M19 资格分列；accepted_keys 由真实运行产出；排除计数计划逐项逐批 | `corpus__9b660bc6.json identity.population`：`doris_candidate_rows=ds02_rows=99224`、`exclusions.empty_text=56537`、`pool_eligible=42687`；MC-01 `metric_contracts_v2` M20：`"body_text 40968/99224；any_text 42697/99224"`（42697 **不在**语料 manifest 内，来源确不同）。原 revision1 "800 → 42,697 候选分母" 已被取代 |

## 3. 其它核验（26 项 checks 全 pass，见 `review.json` / `results.json`）
- **冻结**：manifest 5/5；immutable_inputs 23/23（manifest == scope 两集逐项相同）；evidence_manifest 28/28 条 SHA+bytes；inventory.md SHA 与 manifest 同。
- **cohort_v3 ≠ 客户留存**：`m4_stats_cohort.sql` 含 rep_review_score/m13_eligible/delivered，**不含 customer**；`commerce_metrics_m4_v1.json cohort_rules.eligible_base_m13` 为 delivered∧三日期∧无排除 → 订单群。
- **无虚构接口**：方案"files_new/public_api_proposed" 18 项全部**不存在**；"files_existing_readonly/to_evolve" 20 项全部**存在**；`commerce_metric_entry.readonly_factory` L44（final/f92）存在。
- **业务完整**：RFM / 客户留存 Cohort（新建）/ ABC-product·category-key·seller-key / 物流比较 / 异常 / 销售拆解 / 六类 KB / 评论扩容 全部有归属批次；不扩 Funnel/HA/复杂前端（explicitly_not_added 9 条）。
- **契约可负测**：as_of+observation_window、首购全历史、右截尾 NULL、distinct customer_unique_id、ABC 阈值+守恒+未知维度、送达可观测性、analysis_surface_v1 字段、FactRef/guard/owner DW 绑定、检索只引实际 indexed 计数；每批 positive/negative tests 与 exit conditions。
- **最少批次与门禁**：B1→B2→(B2b 可选)→B3→B4→B5；完整 48 集中 RC 只在 B5；B1–B4 受影响项+小回归；MC-07E **不视为已通过**；任何批次不自行激活；接口变更后再核准。
- **无假称**：inventory/proposed_batches 无 "105"、无"激活 20"；state `default_chat20=8/20`、`full_V1=false`。

## 4. 发现

**blocking_findings：无。**

**non_blocking_findings（须在对应批次授权前绑定）：**
- **N1 归属映射编号不一致**：`inventory.json N4.all_required_have_owner` 写 `six_types_kb→B3`、`integration→B4`；而 `inventory.md` L51 与 `proposed_batches.json` 为 B4（六类 KB）/ B5（集成）。以 `proposed_batches.json` + `inventory.md` 为权威；root 采纳件记录勘误（冻结件不改）。
- **N2 第 4 处破坏性全替换位点未列入耦合清单**：`m4_corpus_load.py` L167/L254 `DELETE FROM m4_review_sanitized_text WHERE review_key IS NOT NULL`（先删后插）。方案"3 处耦合"漏此；文件虽已在 B3 `sources_to_evolve`（"写版本化表"），B3 授权必须枚举**全部 4 处**并加"旧行零触碰"负测。
- **N3 流水线归属笔误**：`inventory.json N2.real_pipeline.metadata_load` 称 m4_corpus_load 写 `m4_review_index_map`；实际 m4_corpus_load **只写** sanitized_text、`index_map 不动=pending`（L7/L166），index_map 的 DELETE+INSERT 在 `m4_build_index._load_index_map`。B3 授权按真实写入者表述。
- **N4 按 review_key 去重是空操作**：review_key = 源文件 hash 前缀 + 逻辑序号（02 L9；`REVIEW_KEY_RE` L41），**按构造每源行唯一**；真实重复（同 review_id / 完全重复行）DS02 仅"计数与标记"（L10），会原样进入索引。B3 须定义 review_id/内容去重政策并计数（n_dup_review_id / n_exact_dup / n_conflict），明确"排除"或"保留并标记"，且 n_total = accepted + 全部排除 + 保留标记数。
- **N5 RFM 金额口径与近度基准未固定**：方案 M 取 `item_amount_sum/payment_amount_sum` 二选一未定；状态总体（delivered-only 或全部）未定；R 的 as_of_date 未定（方案 as_of 定义为数据版本 dv）。B1 契约须固定单一 M 口径 + 状态总体 + R 基准日（如 observation_window.end 或 DW 最大购买日），与已签 M01/M05 守恒对照，并记录跨工具金额口径（price / item_amount_sum / payment_amount_sum）差异。
- **N6 ABC 阈值规则未给定**：仅"边界值记录"。B1 须给定累计份额切点与并列规则。
- **N7 新版本 pointer/gate 写入时序**：方案隐含"全部批次完成并核验后才写新 pointer/gate；失败批不覆盖已发布"，B3 授权应显式写明。
- **N8 "完整 48 集中 RC"清单未在本方案产物内定位**：B5 授权须绑定其枚举清单与 SHA。
- **N9 B2b 路径 A**：新 analytics 身份除"恰 2–3 对象 SELECT"外，还须显式证明**不可触达**旧 m4 元数据表与 KB dataset（最小权限负测）。

## 5. 局限
- 纯静态：未执行 SQL/HTTP/RF/模型；已签计数只引用不重算；列核对基于已签 KB514A DESCRIBE 快照，非实时 DESCRIBE。
- 方案中的 analysis_surface_v1 / 多版本 authority / 扩容 builder 均未实现；本 pass 仅授权 root 下一步逐批精确授权，不授权实现、不触发 GRANT、不激活入口。
- RFM/Cohort/ABC 的 SQL 正确性在 B1 SQL 存在前不可评估；本审仅核契约可计算性与负测可构造性。
- MC-07E 由另一 Pro 在审，接口可能变化；方案已把"签收版校准"列为前置。

## 6. 产物（仅 C 写域）
`static_audit.py`（独立静态审计）· `results.json`（审计结果与 checks）· `review.json`（checks/findings/limitations/fingerprints）· `out/static_audit.json`（原始分段结果）· `review.md`（本文）。fingerprints 为纯绝对路径→64hex（冻结件 / immutable_inputs / 方案引用的源事实件 / 自有脚本与结果 / review.md），无 secret，不自引 review.json。

**完成停写。**
