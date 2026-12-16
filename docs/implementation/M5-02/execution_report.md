# M5-02 执行报告（M5-02 双业务适配层（fresh-pro 剩余定点修复：B1/B2/B6/B7））

- 报告版本：**5**（由 JSON report_version 渲染；权威=execution_report.json，本 MD 同源机械生成）；generated_at_utc=2026-12-05T05:22:35+00:00
- ready_for_review=**True**；ready 仅表示提交；awaiting 原 flash 审批会话 review-4；NOT self-approved；未开始 M5-03；结构化入口成功 ≠ NL 准确率（NL 规划属 M5-03）
- 执行者：origin `hub-13-mx9yc6c2` / session `session-b280f3f9-eb9b-4e60-b32b-7862c486beda` / pro/glm-5.3-flash/yijing（fresh pro；接替 session-da2c37a1…CLOSED20）
- 修复对象：M5-02-review-3（CLOSED3，changes_requested）B1/B2/B6/B7；已确认关闭 B3/B4/B5；v4 报告 sha `d3d1ca1f…` 已精确归档

## 前置（已核验）

- M5-00-review-3 pass；M5-01-review-3 pass（知识接口只读复用；本轮未重跑 01 面）
- development cases 采纳绑定（sha `734546961765a714…`）；**acceptance/40 题未读**（禁令遵守；输入全部来自公开原 plan/00 官方样例）
- 保护基线：00/01 已批源/契约原件（24bd0c91… 保持）/旧 M4/D07/五件/KB/数据/权限/冻结 cases/根台账零改动
- 修复前归档：v4 源码/报告/生成器/测试/扫描/绑定结果 74 件 → superseded/turn20/（逐件 sha 复核 74/74）

## B6（规范化输出合法性；代码最小修）

- 移除 params 注入：QueryPlan 本体只保留 00 契约字段
- 新增 commerce_contracts.resolve_monthly_metrics(mm_aliases, intent)：validate 子集校验与 facade 报告三列（requested_metrics_aliases / requested_metrics_resolved_ids / actual_metric_ids_produced）共用同一可信映射；解析元数据只进 analysis step payload / 报告 stats 层，不塞回 Plan
- 未知 alias/内部 ID → BAD_METRICS_MONTHLY；映射后超出 intent 实际产出 → METRIC_NOT_AVAILABLE（错误码与消息与修复前逐字一致）
- 不变量：不变量1：normalize(valid) 经 00 已批验证器全量复核无误（_check + x-if-then + 链-意图 + 跨字段）；不变量2：normalize(normalize(valid)) 成功且业务字段（contract/plan_id/chain/intent/question_raw/status/params/evidence_policy）等价（回灌自洽）；覆盖 00 monthly_compare 原样例（含 metrics 字段双次接受）、revenue-only 子集、alias 对、logistics 官方样例；输入零改写断言
- 探针实证：monthly_compare 官方样例/revenue-only/logistics 官方样例 normalized_legal=True/True/True，回灌自洽且业务字段等价，输入零改写
- 契约原件未改：sha `24bd0c91f3a64fb9…`

## B7（测试真实执行）

- `.venv/Scripts/python.exe -X utf8 -m unittest discover -s tests/commerce -p "test_facade*.py" -v` → exit 0，Ran 48 tests OK（Temp/m5_02_fresh_repair/tests_discover.log）
- `.venv/Scripts/python.exe -X utf8 tests/commerce/test_facade_contracts.py` → exit 0，Ran 48 tests OK（Temp/m5_02_fresh_repair/tests_script.log）
- 类构成：{"test_facade_contracts.TestFacadeStepsOffline": 5, "test_facade_contracts.TestFingerprintIdempotency": 2, "test_facade_contracts.TestNoFrozenRouterImports": 1, "test_facade_contracts.TestNormalizedPlanInvariants": 6, "test_facade_contracts.TestSchemaGateVariants": 14, "test_facade_contracts.TestValidateReadyLogistics": 20}
- TestSchemaGateVariants 12 类结构变体 + X1 共 14 例全部在两种方式下真实执行并逐条真拒（SCHEMA_CONFORMANCE 且与 00 validator 判定一致断言）
- m4 147：本轮未重跑；m4 相关源码 SHA 与 v4 artifact_index 绑定逐一比对一致（见 pinned_byte_identity.m4_sources_unchanged）

## 分步协议（Graph 可复用；observer/cancel 经 runtime context 注入）

- resolve_capabilities(plan) → ready|clarify|unsupported（入口统一 schema 闸：00 冻结契约 + 00 已批验证器同语义，违例 SCHEMA_CONFORMANCE 结构化拒绝）
- monthly_execute(plan, runtime, ctx)（catalog 键精确路由；states/categories/window 与键固有范围不一致 → CHAIN_PARAM_MISMATCH 显式拒绝；metrics 别名映射经 resolve_monthly_metrics 同一可信映射，元数据只进 analysis step/报告层）
- logistics_stats/candidates/retrieve/analysis/validate（合法半开窗 window 已接线 spec/统计 SQL/候选检索；M4 公共面组合；审计失败 fail-closed）
- build_report/chart（00 report_chart 契约；stats._filters 分列 requested vs applied；窗口未接线即拒绝自检；单位 BRL/count/ratio/percentage_points）
- runtime：CommerceRuntime.create()（analyzer/retriever/corpus/key_map/kb_state）；FacadeContext(observer, cancel_check) 每步边界调用；StepResult/Report 全 JSON 可序列化
- frozen 隔离：facade 全源码 AST 断言无 load_frozen_cases/run_case/run_boundaries/run_report 引用（测试在 tests/commerce/test_facade_contracts.py）

## 显式拒绝语义（当前真实口径；不静默忽略）

- entry_schema_gate：入口统一 schema 闸：00 冻结契约结构（additionalProperties:false 全层）+ 00 已批验证器同语义；违例 SCHEMA_CONFORMANCE 结构化拒绝（NEG_bad_schema_window_extra 实证：window.inclusive → 拒）
- monthly_metrics_subset：当前真实语义：合法 alias 子集按映射后 ⊆ 该 intent 实际产出放行（M1b revenue-only 实证通过）；已知 alias 超出 intent → 业务层 CommerceRefused.code=METRIC_NOT_AVAILABLE（decision 层 rejected_reason 按现行映射落 PARAM_OUT_OF_WHITELIST，两层如实分列，NEG_alias_beyond_intent 实证）；未知 alias/内部 ID → 入口 schema 闸优先拒绝（SCHEMA_CONFORMANCE → decision PARAM_OUT_OF_WHITELIST，NEG_unknown_alias/NEG_internal_id 实证）。【历史更正】v2 期曾误记为『metrics 子集被拒/固定集不支持子集裁剪』，已于 v3 撤销；旧字面错误码与原文仅存于 history 区与本仓 superseded/turn19 归档
- monthly_user_states_categories_window：CHAIN_PARAM_MISMATCH（显式拒绝，不静默全量冒充过滤结果；NEG_states_on_monthly 实证 → decision OUT_OF_SCOPE_FIELD）
- monthly_key_intent_mismatch：KEY_INTENT_MISMATCH（只读 catalog 实映射，非仅 enum；NEG_wrong_intent_key 实证）
- logistics_needs_reviews：必须 true（00 R2/N9 冻结语义；缺失/false 均拒 → CommerceRefused NEEDS_REVIEWS_REQUIRED）；true 下零候选/短路=事实性 partial（L2/L3 实证）
- logistics_window：合法半开窗（start<end_exclusive）接线 spec/统计 SQL/候选检索；报告 stats._filters 分列 requested vs applied；L5 实证窗口应用且与 L1 同月等价口径；window 未接线即拒绝（report_filters.rejected 自检恒空）
- logistics_months：缺省=全期（确定性支持）；>1 月 → COHORT_MONTHS_ARRAY_UNSUPPORTED
- key_and_months_mutex：CONFLICT_KEY_AND_MONTHS

## 真实运行（全新目录；冻结源码实跑）

- 隔离目录：`Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z`；源版本 contracts=`832f7103…` facade=`1257ccba…` reports=`6aca80a9…` CLI=`c3810878…`
| case | status | 关键结果 |
|---|---|---|
| L1_sp_2018_07_compare | **complete_verified** | late 0.4742（46/97）on_time 0.0801（208/2597）pp 39.4134；引用 8；filters requested/applied 分列 |
| L2_zero_2016_11 | **partial_with_limitations** | late None（0/0）on_time None（0/0）pp None；引用 0；filters requested/applied 分列 |
| L3_lown_2016_09 | **partial_with_limitations** | late 1.0000（1/1）on_time None（0/0）pp None；引用 0；filters requested/applied 分列 |
| L4_multicat_full | **complete_verified** | late 0.6148（632/1028）on_time 0.0843（1098/13022）pp 53.0467；引用 8；filters requested/applied 分列 |
| L5_window_sp | **complete_verified** | late 0.4742（46/97）on_time 0.0801（208/2597）pp 39.4134；引用 8；filters requested/applied 分列 |
| M1a_monthly_compare_00_example | **complete_verified** | 三列 aliases=['revenue_month', 'category_share'] resolved=['m01_monthly_goods_revenue_delivered_brl', 'm11_category_sales_contribution'] actual=3 个 ID |
| M1b_revenue_only | **complete_verified** | 三列 aliases=['revenue_month'] resolved=['m01_monthly_goods_revenue_delivered_brl'] actual=3 个 ID |
| NEG_false_reviews | **unsupported** | validate=NEEDS_REVIEWS_REQUIRED → decision=PARAM_OUT_OF_WHITELIST |
| NEG_missing_reviews | **unsupported** | validate=NEEDS_REVIEWS_REQUIRED → decision=PARAM_OUT_OF_WHITELIST |
| NEG_bad_schema_window_extra | **unsupported** | validate=SCHEMA_CONFORMANCE → decision=PARAM_OUT_OF_WHITELIST |
| NEG_unknown_alias | **unsupported** | validate=SCHEMA_CONFORMANCE → decision=PARAM_OUT_OF_WHITELIST |
| NEG_internal_id | **unsupported** | validate=SCHEMA_CONFORMANCE → decision=PARAM_OUT_OF_WHITELIST |
| NEG_alias_beyond_intent | **unsupported** | validate=METRIC_NOT_AVAILABLE → decision=PARAM_OUT_OF_WHITELIST |
| NEG_states_on_monthly | **unsupported** | validate=CHAIN_PARAM_MISMATCH → decision=OUT_OF_SCOPE_FIELD |
| NEG_wrong_intent_key | **unsupported** | validate=KEY_INTENT_MISMATCH → decision=PARAM_OUT_OF_WHITELIST |

- 对照：L1 子群分母与全量 R1 不同属正确过滤（数值与 v4 期已独立实核一致）；L2 零月=合法零/C05 同语义；L3 低 n exploratory；L4 union≈C08 14139−2 例 M13 排除；L5 窗口接线与 L1 同月等价；负例 8/8 显式拒绝且两层错误码如实分列
- LLM：planning_not_invoked=true；结构化入口成功 ≠ NL 准确率（NL 规划属 M5-03）；RAG 语义检索可能产生 query embedding 调用（不断言 embedding 为 0）

## 测试与复用

- commerce **48/48 OK**（本轮实跑，discover 与脚本直跑两种方式一致；计数为真实 runner 输出）
- m4 147：本轮未重跑；m4 相关源码 SHA 与 v4 期绑定逐一一致（复用前提成立）
- 复用按 SHA：preflight（`8de61601…`）、M4-05 业务报告 R1 数值、M4-06 18 case 证据（本轮未重跑）

## 历史区（旧报告/旧目录仅历史，不计入当前跑）

- official_20261204T200856Z=turn17 期（R2 修正前）；official2_20261204T202140Z=turn19 期；official3_20261205T045037Z=turn20 期（review-3 审阅对象）
- 旧报告 v1（turn17）/v2（turn18）/v3（turn19_review2）/v4（turn20，sha `d3d1ca1f…`）原字节与 old→new 索引见 superseded/（turn20_v4_archive 74 件）
- 当前轮唯一运行面 = `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z`（15 例，冻结源码绑定）

## 边界与残留风险

- 不做 NL 规划（M5-03）；未开始 03
- 未读 evaluation/commerce/cases/acceptance 与 40 题期望（禁令遵守；本轮输入全部来自公开原 plan/00 官方样例）
- 不改 00/01 已批源/契约原件（24bd0c91… 保持）/旧 M4/D07/原 V1/五件 userdirty/KB/指针/数据/权限/冻结 cases/reviews/HANDOFF/根台账
- 不重跑 ETL/147；不重载索引；旧 KB/评论索引零改动
- Graph/Web 未做（04/05/06）；结构化入口成功 ≠ NL 准确率
- 未自行放宽任何约束（schema 闸/R2/白名单/拒绝语义保持）
- 纯统计物流诉求当前=非合法 ready（needs_reviews 必须 true）；如产品需要须走 00 契约升级单列变更（不在 02 自行放宽）
- monthly 链仅覆盖 12 catalog 键（参数月份枚举映射）；目录外月份明确拒绝
- logistics 多月多 cohort 聚合未做（>1 月显式拒绝）；全期=确定性支持
- 检索证据面 top_k=8 相似度阈值默认（0.2/0.3）——调参属 07 验收范围
- decision 层 rejected_reason 对 METRIC_NOT_AVAILABLE/NEEDS_REVIEWS_REQUIRED 等业务码现行统一映射为 PARAM_OUT_OF_WHITELIST（_reject_code_of 现行实现）；两层错误码已如实分列，如需决策层细分属 03/05 消费面设计，不在本轮改码

## pinned 当前值（生成期实算）

- dev_cases=734546961765a714… contract=24bd0c91f3a64fb9… runs_dir 见 artifact_index（逐件 path/sha/bytes + 源版本/UTC 绑定）

