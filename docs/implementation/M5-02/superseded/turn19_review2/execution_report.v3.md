# M5-02 执行报告（M5-02 双业务适配层）

- 报告版本：**3**（由 JSON report_version 渲染；权威=execution_report.json，本 MD 同源机械生成）；generated_at_utc=2026-12-04T20:24:21+00:00
- ready_for_review=**True**；awaiting root 派新会话 flash 独立审批 M5-02；NOT self-approved；未开始 M5-03；结构化入口成功 ≠ NL 准确率（NL 规划属 M5-03）
- 执行者：origin `hub-2-mx8hm9eq` / session `session-da2c37a1-8b36-4e57-91d3-f82b45f0edfc` / pro/glm-5.3-flash/yijing（主 pro A 续办）

## 前置（已核验）

- M5-00-review-3 pass；M5-01-review-3 pass（知识接口只读复用）
- development cases 采纳绑定（sha `734546961765a714…`，20 题）；**acceptance/24 题未读**（禁令遵守）
- 保护基线：五件既有修改/D01-D07/M4 输入输出/V1 原件零改动

## 分步协议（Graph 可复用；observer/cancel 经 runtime context 注入）

- resolve_capabilities(plan) → ready|clarify|unsupported（契约 v1.2 语义 + key↔intent 只读 catalog 实映射）
- monthly_execute(plan, runtime, ctx)（catalog 键精确路由；用户附加 states/categories/window/metrics 与键固有范围不一致 → 显式拒绝）
- logistics_stats/candidates/retrieve/analysis/validate（M4 公共面组合；真实用户参数；越界/审计失败 fail-closed）
- build_report/chart（00 report_chart 契约；图表只消费同一已核数字源；单位 BRL/count/ratio/percentage_points）
- runtime：CommerceRuntime.create()（analyzer/retriever/corpus/key_map/kb_state）；FacadeContext(observer, cancel_check) 每步边…
- frozen 隔离：facade 全源码 AST 断言：无 load_frozen_cases/run_case/run_boundaries/run_report/oracles…（AST 断言测试）

## 显式拒绝语义（不静默忽略）

- monthly_user_states_categories_window：CHAIN_PARAM_MISMATCH（显式拒绝，不静默全量冒充过滤结果）
- monthly_metrics_subset：METRICS_SUBSET_UNSUPPORTED（键产出固定指标集，不支持子集裁剪）
- monthly_key_intent_mismatch：KEY_INTENT_MISMATCH（只读 catalog 实映射，非仅 enum）
- logistics_needs_reviews：必须 true（00 R2/N9 冻结语义；缺失/false 均拒）——纯统计诉求非本批合法 ready 物流链；true 下零候选/短路=事实性 partial
- logistics_months：缺省=全期（确定性支持）；>1 月 → COHORT_MONTHS_ARRAY_UNSUPPORTED
- key_and_months_mutex：CONFLICT_KEY_AND_MONTHS

## 真实运行（隔离目录；独立源/已批数值对照）

- 隔离目录：`C:\Users\Administrator\AppData\Local\Temp\m5_02_runs\official_20261204T200856Z`
| case | status | 关键结果 |
|---|---|---|
| L1_sp_2018_07_compare | **complete_verified** | {"report_sha256": "88c5cb09be5adc5a493f0c39ad7ddacb6507abbab0b02d20fcfb74fb50d48716", "stats_head": {"late_rate_4dp": "0 |
| L2_zero_2016_11 | **partial_with_limitations** | {"report_sha256": "5009e6f8088598f64de10cc569d7600ea658d1d1e2efc5116ef3ad1d0f6e26c3", "stats_head": {"late_rate_4dp": nu |
| L3_lown_2016_09 | **partial_with_limitations** | {"report_sha256": "eccf60a4f2c1e58868c928ac62760afc321e986efa500e04662565dfce6dfc7d", "stats_head": {"late_rate_4dp": "1 |
| L4_multicat_full | **complete_verified** | {"report_sha256": "c3f2756c68ca92b8f245ca833fc4d08390de52410526b2eed801b88c4d7817d7", "stats_head": {"late_rate_4dp": "0 |
| M1_monthly_compare | **complete_verified** | {"report_sha256": "44b2be4d28f270dab1fe3e34114b64d4111da8849a94f43a09a27fd19230d112", "stats_head": null, "limitations_n |
| M2_monthly_overview | **complete_verified** | {"report_sha256": "899d570bec6bc67d4dbe191e717456d040beb82ccd31cf759ab7d9e8a3ffd8fb", "stats_head": null, "limitations_n |
| NEG_states_on_monthly | **unsupported** | {"rejected_reason": "OUT_OF_SCOPE_FIELD", "clarifications": []} |
| NEG_wrong_intent_key | **unsupported** | {"rejected_reason": "PARAM_OUT_OF_WHITELIST", "clarifications": []} |
| NEG_unsupported_metric | **unsupported** | {"rejected_reason": "METRIC_NOT_AVAILABLE", "clarifications": []} |

- 对照：L1 子群（SP×2018-07）分母与全量 R1 不同属正确过滤；L2 零月=合法零/C05 同语义；L3 低 n exploratory；L4 union≈C08 14139−2 例 M13 排除；负例 3 例全部显式拒绝
- LLM：not_invoked_by_design=true；结构化入口成功 ≠ NL 准确率（NL 规划属 M5-03）

## 测试与复用

- tests：m4 147（源码未变按 SHA 复用）+ commerce 26（新增 alias 子集/revenue-only/month_overview 子集/未知 alias/内部 ID/category_top-orders 六例） → **commerce 26/26 OK（本轮实跑）；m4 147/147 OK（前轮实跑，源码未变复用）**
- 复用按 SHA：preflight（`8de61601…`）、M4-05 业务报告 R1 数值、M4-06 18 case 证据（本轮未重跑）

## 边界与残留风险

- 不做 NL 规划（M5-03）；结构化入口成功 ≠ NL 准确率
- 未读 evaluation/commerce/cases/acceptance 与 24 题期望（禁令遵守）
- 不改 D07/M4 已批代码/五件/旧 Agent/API/已有 view 注册表/数据库数据权限
- 不重跑 ETL；旧 KB/评论索引零改动
- Graph/Web 本阶段未做（04/05/06）
- 纯统计物流诉求当前=非合法 ready（needs_reviews 必须 true）；如产品需要，须走 00 契约升级单列变更（不在 02 自行放宽）
- monthly 链仅覆盖 12 catalog 键（参数月份枚举映射）；目录外月份明确拒绝
- logistics 多月多 cohort 聚合未做（>1 月显式拒绝）；全期=确定性支持
- 检索证据面 top_k=8 相似度阈值默认（0.2/0.3）——调参属 07 验收范围

## pinned 当前值（生成期实算）

- dev_cases=734546961765a714… preflight=8de616010e0c84a1… runs_dir 见 artifact_index（每 run report/decision sha 绑定）

