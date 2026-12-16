# M6-PLAN 只读盘点 — 『已经实际有的』与『尚缺的』（planning_only；未实现）

- stage：`M6-PLAN`；producer_session：`session-b99909a4-f626-4589-ad20-0b92c54829a8`；actual_turn=13；self_approved=false；ready_for_review=true；stopped_writing=true；**planning_only=true / implemented=false**
- scope `565b605d…`、冻结 `aca92b46…` 匹配。依据：技术方案 §8.2 / §11.1–11.6 / §15–16。零 DB 写/HTTP/账号/profile/KB 发布/网络/git；只读 SELECT + 文件读。
- **接口校准声明**：所引 MC-07E 接口以最终签收版为准（MC-07E 可能被审批修订）。

## A. 分析工具（§11.1 十项）— 仓内实况
**先说清楚**：已签 registry20（M01–M20）是数值指标面，**不等于**十项分析工具。

| 工具 | 实况 | G4 原 10 SELECT 可用？ |
|---|---|---|
| `rfm_segment` | **缺** | ✅（dwd_fact_order + dim_customer） |
| `cohort_repeat`（客户留存） | **缺**。仓内 `cohort_stats`/`cohort_fns_v2` 是**订单级 delivered/rated/late 分组**（M04 代表评分口径），**不是**客户同期群留存，不得当作已实现 | ✅ |
| `abc_analysis` | **缺** | ❌ 需额外 SELECT：`dim_category`、`dim_seller`、`bridge_order_seller` → 新计划版本（f92 不改） |
| `sales_trend` / `sales_contribution` | 部分：M01/M10/M11 数值已有；§11.2 顺序分解守恒/残差未作工具 | 金额面 ✅；品类名需 `dim_category` ❌ |
| `logistics_compare` | 部分：`logistics_stats`/`build_logistics_report` + M13 已有；§11.5 差评率差值/Wilson/n≥30 未作独立工具 | ✅ |
| `review_topic_stats` | 部分：M19 `complaint_theme_share`（m19 derived）为主题计数；§11.6 七类多标签/label_version/人工 P-R-F1 **未实现** | ✅ |
| `review_evidence` | **已有**：`review_evidence_514.load_verified_corpus_514`（800，①-⑥，binding 全链，G4 通过） | ✅（仅 800） |
| `anomaly_scan` | **缺** | ✅ |
| `build_chart` | 已有（surface_v1/v2 `build_charts`） | n/a |

**Schema 真相 vs 规格示例 SQL**（§11.3 示例不能照抄）：`customer_unique_id` 仅在 `dim_customer`（经 `customer_id`）；日期列 `order_purchase_timestamp`；签收 `order_delivered_customer_date`；订单级 `item_amount_sum`，明细级 `price/freight_value/price_valid`。
可行性事实：99,441 订单 / 96,096 distinct customer_unique_id（0 NULL）/ 96,478 delivered / 2016-09→2018-10；明细 112,650；品类 73；卖家 3,095；桥表 99,470。

**RFM 实现约束**：as_of 排他、仅 as_of 前已知；时间穿越须 `order_delivered_customer_date < as_of`（或显式事后回溯口径）；R/F/M 去重与窗口；分位同值同档 / F 用 1,2,≥3 / M 稳健分位；输出 `as_of_date, lookback_days, segment_version, population_count`。
**客户 Cohort**：首次观测有效购买月；分母=初始 cohort；右截尾 NULL≠0；首月 100% 非真实注册留存。**ABC**：entity 枚举；非负金额；80/95 阈值跨阈值规则固定版本化；未知分类单独展示、金额守恒。

## B. 知识（六类逻辑 KB vs 实际）
KTYPES 实际 = `schema/metric/method`。

| 逻辑 KB | 规格 | 实际 | 状态 |
|---|---|---|---|
| Schema_KB | 12–15 | legacy 12（seq4，gate open）；kb514 candidate 27 | legacy 已发布可检索；扩容未发布 |
| Metrics_KB | 25–40 | legacy 11；candidate 21 | 同上 |
| Business_KB | 40–70 | 无；DS-03..07 资料已采集+审批 pass | **资料已收集/许可版本已核；未转知识；未发布** |
| Analysis_KB | 15–25 | legacy method 5；candidate 5；RFM/Cohort/ABC/异常/拆解方法文档缺 | 部分 |
| Reviews_KB | ~4 万 | 800 已脱敏索引（800/800 ready；old==new 514 一致） | 800 可检索，非全量 |
| Reports_KB | 21–65 | 无实现；仓内历史报告可作 internal_historical | 缺 |

kb514 新 namespace：draft 49（未 ready）/ candidate 53（publish_ready 但 `released=false`，无 current.json）→ **未发布**。

**评论扩容分母**：99,224 条评论（0 NULL 评分）；**42,697 条有文本**（title 或 message）= 候选分母（最终以实际脱敏有效文本为准）。**800 不是全量；M19 的 40,968 资格数不直接作索引分母。**
去重/脱敏/ID 映射：`review_key` 去重（raw rowset SHA 已一致）；sanitize 版本化（m4san1_…）；`review_key→order_id→doc_id/chunk_id/dataset_id`（沿用 `m4_review_index_map` 列契约）；三元组随 bundle 发布，KB514B 判据①-⑥ 适用。可恢复分批（建议 2,000/批，失败批保留不覆盖）；独立抽核（每批 ≥2% 且 ≥40 条）。

**原十项资料**（`docs/data_sources/catalog.json`，10/10 独立审批 pass）：DS-01 Marketing Funnel 已采集（**本批排除**）；DS-02 评论（CC BY-NC-SA，800 已转）；DS-03 帮助中心（许可未明确，**不得当 2018 规则**）；DS-04 卡车罢工；DS-05 Webshoppers；DS-06 消费者法（现行版本）；DS-07 TIC 2018；DS-08 Schema/指标（已覆盖）；DS-09 州投诉（未入库，历史截断保留）；DS-10 三案例（Analysis_KB 候选）。诚实缺口：外部法规不补造；无商品正文处标缺；Business/Reports 条目转换未执行。

## C. 支持面与接口
真实列与粒度见 inventory.json A1；接口：`commerce_metric_entry.readonly_factory()`（final profile，f92 固定）、`metric_graph.metric_fns()`、`unified_metric_projection.project_metric_facts`、`unified_metric_fact_guard.verify_metric_fact` + managed 窄路由、MC-07E 接缝（classify/build_entry_planner/entry_runner；resolve_turn_snapshot/pin_kb514/switch/knowledge_for_snapshot/metrics_status/TURN_SNAPSHOT）。候选 514 / M19 derived / legacy index3 边界保持。

## D. 集成方案（proposed ownership；不改原 645/已签后端）
- 新 `analysis_surface_v1` 契约（tool/params/rule_version/population_count/data_version/sql_sha256/rows/conservation）+ 专用 `verify_analysis_fact` + managed `verify_fact` 窄路由 `analysis_surface_v1.*`；compose_guard 对分析数字同样 fail-closed。**不借旧 metric 字段混装**。
- 同一 execution-owner（capability.submit→dispatcher→adapter runner）；工具作为 commerce runner 的 app/fns 分支；取消/持久/observer/out_dir/result_ref 全经 `run_commerce_graph`；结果 `data_version == pin.dw.data_version` 校验。
- 需演进（归档后）：`commerce_metric_entry.py`、`commerce_bundle_runtime.py`（辅助）、`unified_runtime.py`（_with_guard 分支）、`unified_fact_guard.py`（窄路由）。可隔离新增：`commerce_analysis_tools.py`、`analysis_graph.py`、`unified_analysis_projection.py`、`unified_analysis_fact_guard.py`、两测试文件。

## 状态
planning_only；未实现；默认未激活；KB 未发布；release=false。批次与退出条件见 `proposed_batches.json`。
