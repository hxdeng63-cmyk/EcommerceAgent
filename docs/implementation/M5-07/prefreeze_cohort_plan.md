# M5-07 预冻结 cohort 报告面最小补齐方案（prefreeze_cohort_plan.md；与 prefreeze_cohort_plan.json 同源）

状态：**root 指令交付物；本回合不实施生产改动，交 root 决定实施范围**。非成绩/非审批/不宣称 ready。
作者：session-4316ebee-7e21-4fd3-91b5-275620556914（hub-24-mxalr9xv）。

## 1. 回答 root 核心问题：投影丢失还是调用缺口？

- **cohort 级 = 纯投影丢失**：已批 `cohort_stats`（services/logistics_review_analysis.py L118-170）经已批
  `m4_stats_cohort.sql` **已经算出** delivered_valid_orders / m13_eligible_orders / m13_excluded_in_delivered /
  rated_orders / unrated_orders / bad_1_2_orders / m16_overall（客户端 high_precision_rate(prec=40) 高精度率，
  与冻结 oracle 同纪律）；但已批 `build_logistics_report`（services/commerce_facade.py L369-411）只把
  _filters/late/on_time/delta/orders(m13 split) 投进 report.stats——其余被丢弃，只存在于 graph state
  steps 载荷，非任何可下载 artifact。
- **总体/排除分列 = 调用缺口**：all_orders 总体（C01）与排除原因分列（C03）由**已批模板**
  `m4_stats_global_all.sql` / `m4_m13_global.sql` 直接可算，但商务链从未调用；
  `m4_doris_client.run_template(name)`（L286-287）经已批读路径即可执行。
- **结论**：全部缺失位都可用已批模板+已批读路径产出真实数字——**零新 SQL、零已批源码修改、
  零权限新增、零 oracle 注入**（数字全部来自实时受控 Doris；oracle 只由 grader 用于对账）。

## 2. 最小方案（纯扩展点：04 fns + 05 runner=）

新增三个文件（明确生产版本 namespace，非测试假 runner），已批文件零字节改动：

### 2.1 services/commerce_report_surface_v1.py（唯一新增业务 helper）

| 导出 | 签名（与已批函数同形） | 语义 |
|---|---|---|
| `cohort_fns()` | `-> dict` | fns 覆盖表 `{logistics_stats, build_logistics_report, build_charts, render_markdown}`；其余键由 `run_commerce_graph` 从 `default_fns()` 取已批原值 |
| `enriched_logistics_stats` | `(plan, runtime, ctx) -> StepResult` | 先调已批 `cf.logistics_stats`（同过滤全列+observer 事件不变），再经已批 `render_template`+`execute_m4` 增跑 `m4_stats_global_all.sql`、`m4_m13_global.sql`（row_cap≤5/timeout 60s 有界），结果+SQL 原文+sha256 存 `step.payload["extras"]` |
| `build_logistics_report_enriched` | `(task_id, plan, steps, runtime, versions, citations) -> Report` | 先调已批 `cf.build_logistics_report` 产出原面，再投影：`stats.cohort`（载荷七字段含 m16_overall）、`stats.all_orders_global`、`stats.m13_global`；`sql_refs` 追加两条 `{sha256, template}`；原字段零改动 |
| `build_charts_enriched` | `(rep) -> list[ChartDataset]` | 先调已批 `crpt.build_charts`，追加一张 table 型 chart（source.dataset_ref=`report.json#stats.cohort`）——UI 走 M5-06 BF-1 权威数组渲染，**无需改 JS** |
| `render_markdown_enriched` | `(rep, charts) -> str` | 先调已批 `crpt.render_markdown`，末尾追加「原件必验统计分列」节（同源数字+口径+自洽恒等式 base+三排除=delivered_total） |

### 2.2 scripts/smoke/commerce_api_serve_cohort_v1.py（生产入口 v1）

结构同 05 已批入口：`create_app(..., runner=cohort_runner)`，
`cohort_runner(q, tid, **kw) = run_commerce_graph(q, tid, fns=cohort_fns(), **kw)`。
启动打印 `{serve:"commerce_api_cohort_v1", host, port, pid, started_at_utc, stop}`；
建议端口 8770；仅 loopback。**真实 planner(LLM)+真实 SQL+真实 RAG 全链不变，仅增量投影。**

### 2.3 tests/commerce/test_report_surface_v1.py

helper 单测（stub steps 载荷，零 DB）：投影字段逐一断言、原面字段零改动断言、sql_refs/MD/chart 追加断言。

## 3. 一致性保持

| 面 | 影响 |
|---|---|
| state/checkpoint | 形状不变（steps 载荷多 extras；SqliteSaver JSON 兼容；reopen 不变） |
| events | 零新事件类型（在已批 sql 节点内执行，sql_ok 经已批 observer 投影） |
| decision / validate / data_versions | 不变 |
| SQL 溯源 | 新增两条 sql_refs 带 template 名+sha256；版本治理与已批路径完全相同 |
| 权限 | 零新增：两个全局模板只 SELECT 已批视图 m4_v_order_scope（M4 白名单内） |

## 4. 兼容性与验收（实施后）

1. **parity**：同一问句经 05 已批入口与 cohort_v1 入口各跑一次（独立命名空间）→ 原面字段数值逐一相等，新块纯增量。
2. **回归**：全量 tests/commerce（helper 不被已批路径导入→零影响）。
3. **判据零改动**：binding v2 不变——补齐面落地后 pinned 位开始存在，逐例自动变可核。
4. **故障注入完全分列**：harness 保持 harness；生产 cohort_v1 入口绝不做注入。

## 5. 交 root 决定的实施范围

1. 批准本方案（新增三文件；零已批源改动）→ 实现+parity 证据+全量回归+freeze draft3（root 核验）。
2. runner 加 `--serve-entry {approved05|cohort_v1}`（runner 属 07 所有权；harness 编排不变）。
3. 正式 40（root 明令解除禁止后）：24 业务全真实 LLM+SQL/RAG；binding v2 判据零改动。
   规模估计：helper ~150 行+入口 ~40 行+测试 ~120 行；风险低（纯增量包装，回滚=删文件）。

## 6. 本回合明确未做

未创建上述任何生产文件；未执行正式 40；未宣称 ready_for_review；未宣称 freeze 获准。
既有 harness 保留不推倒；其判据经 binding v2 自动按严格规则判定。
