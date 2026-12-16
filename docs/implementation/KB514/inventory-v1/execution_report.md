# KB514 兼容盘点执行报告（只规划，未实施）

- 身份：`producer_session=session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869`（本次真实 `DSH_SESSION_ID`）；`actual_turn=1`；`provider/model/tier=null`（无法自核，待 root job 补证。root 指针文件 `KB514_INVENTORY_NEXT.json` 转录的 spawn 声明 yijing / glm-5.4 / pro 属“声明非结果”，本报告不采信为身份）。
- 状态：`ready_for_review=true`、`stopped_writing=true`、`self_approved=false`、`planning_only=true`、`local_release=false`、`full_project=false`。
- 合规：只写本隔离目录；`E:/python/code/MultiAgent` 只读、零修改；未执行 DB/SQL、HTTP、模型 API 探测、服务网络、KB 发布重嵌、git；未读 secret/`.env`/凭据；core8 未冻结代码（`core8_cand_adapter.py` 及其测试）完全未读；未产人工 gold。
- 机器可读原件：`execution_report.json`；逐条映射：`compatibility_matrix.json`；现网快照：`current_snapshot.json`；方案：`implementation_plan.json`。`evidence_manifest.json` 由 `inventory.py` 最后实算生成，`all_pass`/`checks` 以它为准（本报告不内嵌核对结果，避免循环哈希）。

## 结论

现 commerce_m5 KB（`commerce-m5-kb-v1` / `release_seq=4` / `data_version=b1bc516f…` / 28 条 / manifest `6fc93719…`）对目标 DW 514（库 `commerce_dw_cand_g514423729791`，dv_ext `514423729791…`，父 manifest `bba39105…` 已核对等于 root 采纳值）：

| 处置 | 条数 | 含义 |
|---|---|---|
| REUSE_EXACT | 11 | 正文在 514 下仍为真且有已批等价证据，可按原字节复用（带条件） |
| REGENERATE | 14 | 正文失真/有缺陷/含未核验事实，必须从 514 实际源重建 |
| LEGACY_ONLY | 3 | 只对旧 b1bc / 已钉索引版成立，只能作遗留标注 |
| BLOCKED（条目级） | 0 | — |

1. **“KB 仅方法论参考可兼容”不成立为通则**：只对 11/28 成立。按 ktype（REUSE/REGENERATE/LEGACY/BLOCKED）：schema 1/8/3/0，metric 7/4/0/0，method 3/2/0/0。建议 root 不批准 MC-07A 的 `kb_dw_pairing` 配对规则原文。
2. **DV-04 对 KB 的处理是改标签复用正文**：`rebind_kb_manifest` 只改 `data_version`、`entries[].versions.data_version`、`source_bindings`、`m4_index_observed`，正文、dataset、chunk 全不变，seq 4→5。演练 journal 的派生结果里 24/28 条 `entry.source_sha256` 与其自身重绑后的 `source_bindings` 不一致，注册表 `definition_sha256` 未变而 8/9 个视图定义将改。属混版，不能作为 514 KB 交付物。
3. **D07 schema doc 指向 commerce_dw 视图**：切换后 5/6 条的定义 SHA 失真；候选库内没有这些 ADS/DWS 视图，514 语义只在 DV-04 激活后存在，而激活未获批（RB-1 DNS、RB-2 发布器联调未闭合）。不能改标签继续提示旧定义。
4. **统计 DV 变更与检索 index 兼容是两条轴**：统计侧有 DV-02 修订 2 十项对账与 DV-04 演练 `verify.metrics` 的等价证据（`v_order_logistics`、`m4_v_category_member` EXISTS 路径、775/0 除外）；检索侧的 800 是已钉索引版（`index_version b80e9cc0…`，d6=b1bc）的分母，与 28 条知识条目是不同分母，也不是任何指标的统计分母。`m4_v_review_evidence_v2` 不在 DV-04 切换集，切换后与其 v1 视图混版。
5. **113 代表评分修复**：rep<D04 代表评分><raw MAX 的订单数=113，active/候选一致，逐单差异 0；只影响诊断列，不影响 M13/M15/M16 的 D04 口径值。
6. **接口级 BLOCKED**（见 `implementation_plan.json`）：现发布器绑定模块常量 `KB_VERSION`；KB live slot 9 文件及 reader/发布器/构建器/消费者/源注册表均在受保护基线 645 内，任何发布都会触发 `u1_gate`；现 reader 无 bundle 选择/会话钉住接口；真实 embedding/检索验收本轮不可做也不应声称。
7. **覆盖缺口**：旧 KB 不含 M03/M05/M06/M07/M08/M09/M12/M14/M17/M18/M20/M19 共 12 指标；已签来源为 expansion 合同 v1–v4 与 M19 采纳绑定；新 doc 清单是拟增，未发布。六类知识、评论扩容、M6/M7 均未完成，本盘点不代表其完成。

## 逐条结果（28 条）

| # | entry_id | ktype | 处置 | 理由码 | 已批 514 等价证据（reconciliation.json） | 依赖视图定义是否随 DV-04 变更 | 检索索引 | 复用条件/再生成要求（首条） |
|---|---|---|---|---|---|---|---|---|
| 1 | `schema:d07:ads_v_category_monthly_d07` | schema | REGENERATE | DEF_SHA_STALE, VIEW_REGENERATED_ON_SWITCH | M11 月表 1,273 行相等 | 是 | — | 激活后以 SHOW CREATE VIEW 实算定义 SHA 重建；激活前只有未执行的 … |
| 2 | `schema:d07:ads_v_category_ranking` | schema | REGENERATE | DEF_SHA_STALE, VIEW_REPOINTED | M11 排名 74 行相等 | 是 | — | 激活后实算定义 SHA… |
| 3 | `schema:d07:ads_v_sales_overview` | schema | REUSE_EXACT | FOLLOW_VIEW_DEFINITION_UNCHANGED, ROWS_EQUAL | M04 复算相等；dws 23 行逐行相等 | 部分 | — | 发布前实算：切换后 SHOW CREATE VIEW 原文(LF) sha 仍= 4cf… |
| 4 | `schema:d07:dws_logistics_monthly` | schema | REGENERATE | DEF_SHA_STALE, VIEW_REPOINTED | logistics 23 行逐行相等 | 是 | — | 激活后实算定义 SHA… |
| 5 | `schema:d07:dws_sales_monthly` | schema | REGENERATE | DEF_SHA_STALE, VIEW_REPOINTED | dws 23 行逐行相等 | 是 | — | 激活后实算定义 SHA… |
| 6 | `schema:d07:v_order_logistics` | schema | REGENERATE | DEF_SHA_STALE, VIEW_REPOINTED, EQUIVALENCE_NOT_EVIDENCED | 无（未纳入十项对账或不适用） | 是 | — | 先补只读行级对账（行数+逐行）再写等价声明… |
| 7 | `schema:m4:m4_v_category_member` | schema | REGENERATE | DEF_SHA_STALE, VIEW_REPOINTED, EQUIVALENCE_NOT_EVIDENCED | 无（未纳入十项对账或不适用） | 是 | — | 激活后实算定义 SHA… |
| 8 | `schema:m4:m4_v_order_scope` | schema | REGENERATE | DEF_SHA_STALE, VIEW_REPOINTED, DIAG_ALIAS_REBOUND | M13 合格群拆分；M16 全局；M16 逐月；M16 delivered_valid；M15 全局 | 是 | — | 激活后实算定义 SHA 与列清单… |
| 9 | `schema:m4:m4_v_review_evidence` | schema | REGENERATE | DEF_SHA_STALE, VIEW_REPOINTED, INDEX_PIN_B1BC | 无（未纳入十项对账或不适用） | 是 | 钉 b80e9cc0… | 激活后实算定义 SHA；就绪事实走切换后主库视图只读观测… |
| 10 | `schema:m4:m4_v_review_evidence_v2` | schema | LEGACY_ONLY | NOT_IN_CANDIDATE_DB, NOT_IN_DV04_SWITCH_SET, TEMPLATE_REQUIRES_REINSTALL, INDEX_PIN_B1BC | 无（未纳入十项对账或不适用） | —（对象不在切换集） | 钉 b80e9cc0… | 若 514 知识面要求 514 一致的 v2 证据视图→该对象不存在=BLOCKED，需… |
| 11 | `schema:m4:m4_review_index_map` | schema | LEGACY_ONLY | OPERATOR_META_MAIN_DB, NOT_IN_CANDIDATE_DB, INDEX_PIN_B1BC, DEFECT_LITERAL_NONE | 无（未纳入十项对账或不适用） | —（对象不在切换集） | 钉 b80e9cc0… | 只可带 index_version 钉住标注复用；建议重建以修 None 缺陷… |
| 12 | `schema:m4:m4_review_sanitized_text` | schema | LEGACY_ONLY | OPERATOR_META_MAIN_DB, NOT_IN_CANDIDATE_DB, INDEX_PIN_B1BC, DEFECT_LITERAL_NONE | 无（未纳入十项对账或不适用） | —（对象不在切换集） | 钉 b80e9cc0… | 只可带 index_version 钉住标注复用；建议重建以修 None 缺陷… |
| 13 | `metric:d07:m01_goods_revenue_delivered_brl` | metric | REUSE_EXACT | CALIBER_TEXT_ONLY, ROWS_EQUAL | dws 23 行逐行相等；M04 复算相等 | 部分 | — | 端点视图激活后才对 514 生效；激活前仍读 b1bc… |
| 14 | `metric:d07:m01_monthly_goods_revenue_delivered_brl` | metric | REUSE_EXACT | CALIBER_TEXT_ONLY, ROWS_EQUAL | dws 23 行逐行相等 | 是 | — | 端点视图激活后才对 514 生效… |
| 15 | `metric:d07:m02_valid_delivered_orders` | metric | REGENERATE | EMBEDDED_COUNTS_UNVERIFIED_514 | dws 23 行逐行相等 | 是 | — | 514 只读复核 775/0 后保留，否则删数值只留口径… |
| 16 | `metric:d07:m04_avg_order_value_delivered_brl` | metric | REUSE_EXACT | CALIBER_TEXT_ONLY, ROWS_EQUAL | M04 复算相等 | 否 | — | 端点视图激活后才对 514 生效… |
| 17 | `metric:d07:m10_sales_mom_pct_goods_revenue` | metric | REUSE_EXACT | CALIBER_TEXT_ONLY, ROWS_EQUAL | dws 23 行逐行相等 | 是 | — | 端点视图激活后才对 514 生效… |
| 18 | `metric:d07:m11_category_sales_contribution` | metric | REUSE_EXACT | CALIBER_TEXT_ONLY, ROWS_EQUAL, EMBEDDED_FACTS_VERIFIED | M11 月表 1,273 行相等 | 是 | — | 端点为 regenerate 类视图，激活后才具 514 语义… |
| 19 | `metric:d07:m13_delivery_late_rate_naturaldays` | metric | REUSE_EXACT | CALIBER_TEXT_ONLY, ROWS_EQUAL | logistics 23 行逐行相等；M13 合格群拆分 | 是 | — | 端点视图激活后才对 514 生效… |
| 20 | `metric:m4:m16_order_bad_review_rate` | metric | REUSE_EXACT | RULES_TEXT_ONLY, ROWS_EQUAL | M16 全局；M16 逐月；M16 delivered_valid | 是 | — | 端点视图激活后才对 514 生效… |
| 21 | `metric:m4:m13_delivery_late_rate_naturaldays` | metric | REGENERATE | DEFECT_LITERAL_NONE | M13 合格群拆分；logistics 23 行逐行相等 | 是 | — | 重建时按 base 合同继承定义… |
| 22 | `metric:m4:m15_avg_representative_review_score` | metric | REGENERATE | DEFECT_LITERAL_NONE | M15 全局 | 是 | — | 重建时按 base 合同继承定义… |
| 23 | `metric:m4:m4_review_evidence_readiness` | metric | REGENERATE | EMBEDDED_POINTER_FACTS_STALE, INDEX_PIN_B1BC, OBSERVATION_TIME_BOUND | 无（未纳入十项对账或不适用） | 是 | 钉 b80e9cc0… | 改引用式（按 index_version 钉住）或每次 index 发布重建；构建期须真… |
| 24 | `method:m16_cohort_caliber` | method | REUSE_EXACT | RULES_TEXT_ONLY, EMBEDDED_FACTS_VERIFIED | M16 delivered_valid；M13 合格群拆分 | 是 | — | 源文件被 DV-04 重绑 data_version 时 source SHA 会变，须… |
| 25 | `method:m15_representative_rule` | method | REUSE_EXACT | RULES_TEXT_ONLY | 无（未纳入十项对账或不适用） | 是 | — | 无… |
| 26 | `method:candidate_indexed_scope` | method | REUSE_EXACT | RULES_TEXT_ONLY, INDEX_PIN | 无（未纳入十项对账或不适用） | 是 | 钉 b80e9cc0… | 800 必须继续从 pointer 读取而非内嵌… |
| 27 | `method:monthly_catalog_boundary` | method | REGENERATE | EMBEDDED_COUNTS_PARTLY_UNVERIFIED | dws 23 行逐行相等；logistics 23 行逐行相等；M13 合格群拆分 | 是 | — | 只读复核 COUNT(v_order_logistics) 或移除该数值… |
| 28 | `method:kb_scope_and_limits` | method | REGENERATE | SCOPE_STATEMENT_STALE, EMBEDDED_POINTER_FACTS_STALE | 无（未纳入十项对账或不适用） | —（对象不在切换集） | 钉 b80e9cc0… | 计数由 manifest 构建期派生；index 事实改引用式… |

## 交 root

1. 由不同 nativeFlash 对本目录只读独立审（本产出者未派审）；通过后由 root 按证据清单归档精确源并复制入 E。
2. 裁定 `implementation_plan.json` 的 D1–D9。
3. 裁定后另派实施；顺序：DV-04 激活与 DEV-INTEGRATION-01 → live slot 受保护放行 → 离线构建 → 真实 embedding/检索验收 → 指针切换 → 回滚演练。真实检索与本机版本恢复要求不取消。
4. `provider/model/tier` 由 root job 补证。
