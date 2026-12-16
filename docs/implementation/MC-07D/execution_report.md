# MC-07D 执行报告 — 20 指标计划→图执行→报告→严格数字证据链（可装配组件）

- stage：`MC-07D`；producer_session：`session-b99909a4-f626-4589-ad20-0b92c54829a8`；actual_turn：4
- provider/model/tier：yijing / glm-5.4 / pro（按正式任务声明；内核不可自核，待 root native 证据）
- self_approved=false；ready_for_review=true；stopped_writing=true
- 只签本批新链与投影/verifier 为可装配组件；**不称已集成默认入口**（default_chat20_implemented=false，local 8/20）；不称 KB 兼容/全 V1
- 范围：MC-07D scope 3e6b12a6… / MC-07C adoption 9e099678… 匹配；95 项不可变见证全部未变；仅新增 9 文件；无 DB 写/服务/hosts/外部搜索/KB/git；无模型 HTTP 权限（未发任何 HTTP）

## 1. 装配前核真实接缝
`run_commerce_graph(app=…, planner=…, fns=…)` 公开注入；旧 `planner_node` 消费 `plan_question` outcome（trace.counters/kb）；产物写盘依赖 `final.report+charts`，decision 读 plan.chain/intent 与 report.status；`CommerceWorker._finish` 按 TERMINAL_BY_DECISION 取 result_ref=report.json；`BoundedChargedCommerceModel(budget, child_task_id)` 继承冻结 `draft_with_repair`（至多一轮 repair，HTTP 前扣账，单 child ≤2）；`FactRef` 13 字段 + `verify_fact` 旧域白名单；旧 `route_sql` 不认 `metric_registry20`（实测→failed），故新链必须新编译 app。

## 2. 新文件（SHA 见 execution_report.json）
| 文件 | 作用 |
|---|---|
| agent/commerce/metric_contracts.py | MetricPlanDraft（extra=forbid）、确定性解析、以已签 query20._pre_validate 同源校验组装 plan（月对齐规划期澄清；M19 有效参数与 facade 同规则） |
| agent/commerce/metric_planner.py | MetricPlannerRouter：消费外部注入 owner 模型（不自建）；显式请求零模型；窗口缺失走真实 draft_with_repair；旧链可委托；拒绝码清晰；BUDGET_EXHAUSTED/DEADLINE 显式 failed 零传输 |
| agent/commerce/metric_graph.py | 真实 StateGraph compile(checkpointer)：planner(旧节点复用)→sql→analysis→validate→report；run_metric_graph 经旧入口透传 runtime/checkpointer/thread_id/observer/cancel_check/out_dir/task_id；metric_surface_v1 |
| services/commerce_metric_bridge.py | MC-07C adoption source_sha256_map 逐字节绑定（漂移→BINDING_DRIFT 于连接前）；snapshot/require_same；execute_metric_plan→已签 query20 |
| services/unified_metric_projection.py | 逐行逐组件创建旧类 FactRef 真实对象（value/ratio、numerator(_amount)、denominator(_amount)、M19 coverage 另报）；source_field=metric_surface_v1.*；NULL→'null'；ratio 非 percent |
| services/unified_metric_fact_guard.py | verify_fact_dispatch 纯函数接缝：新命名空间→专用校验；其余→旧 verify_fact 原样（旧来源不可绕开）；校验 task/report SHA/DV+registry+来源合同/metric code+id/component/精确 locator/行身份/单位/时期/filters/NULL/display/provenance |
| tests/…（2） | 22 测试（15 链集成 + 7 守卫） |
| prompt/commerce/metric_planner_system_v1.md | 指标参数抽取系统提示（显式 20 项、结构化参数、禁 SQL/库/表/路径） |

## 3. 测试（零 HTTP/零真实 DB/零 live 写）
静态检查：fixture 仅 `Temp/mc_author/MC-07D/testfixture_*`；真实 `BoundedChargedCommerceModel` 仅替换 httpx 传输层（扣账路径真实）。**22/22 OK**：确定性零模型零扣账；窗口缺失走同一注入模型（identity 相等、扣账 1、trace 无 content）；repair 有界→第 3 次 BudgetExhausted 零传输显式 failed；两次无效→clarify；拒绝码；SQL 痕迹只记录不入参；委托/取消/模型必填；桥隔离副本三类篡改→BINDING_DRIFT factory0；图 M01 真实链 9 件产物+投影+checkpoint 重开；M18 多行/M19 coverage/M19 theme/M10；取消零连接无 report；共享 checkpoint 线程隔离；图中绑定漂移→failed；旧双链轻量回归；守卫正向 4 形状 + 负向 20+ 类。相邻旧套件 75/75 OK。

## 4. 本轮新实测（真 Doris 候选 514 只读；`real_metric_chain_probe.py` 162 行）
- **29/29** 真实 `run_commerce_graph`+新 app 运行 complete_verified（20 指标 June-2018 + 9 变体：M01 scalar/M05 all_status/M10/M11 category=UNKNOWN/M13 month/M18 month/M19 coverage/M19 theme/M12 natural_day）；每跑 5 节点、恰 1 连接。
- **29/29** surface.raw_query20_envelope == 同参 query20 直接调用（剥 elapsed/generated_at）。
- **304/304** 真实 report.json 投影事实经专用守卫通过；每跑 checkpoint 重开 has_report/report_id/surface 一致。
- 共享 checkpoint 两线程隔离；取消零连接无 report；真实模型 charged_attempts=0。
- 关键值：M01 856077.86 / M02 6099 / M04 140.3636… / M07 '0.002918…' ratio / M10 2018-06 mom −0.124257…（prev 2018-05 comparable）/ M11 65 行 / M13 71/6096 / M18 4 行 payment_type / M19 8 主题行 + coverage 278/2672=0.10404 / M20 '0.39791…'。

## 5. 复用
数值 oracle 按 SHA 复用：registry20/query20/注册表（MC-07C adoption map，本批逐字节绑定）、core8（MC-07B2）、m19_query（MC-07B1 + fact binding）、engine/catalog（旧 v4 已签）；未重扫 9CSV/5391 行或旧全套。

## 6. 如实披露（非阻断，自列）
query20 预校验不含月对齐（后端拒绝，规划期已澄清）；M18 组件事实沿用注册表 unit 'ratio'（后端行为 BRL 金额）；status 恒 complete_verified；按名匹配为启发式；守卫默认 check_live=True 对日后合法演进会拒绝；M19 2017-06 基线窗口未重跑（MC-07C 已比）。内部迭代修正 5 项均在送审前自测发现并修复（见 JSON）。

## 7. 状态
blocking_findings：无。待 root 派独立新 Flash 审；审后 root 才签。默认入口：local 8/20；旧 catalog 11；registry20 20（非默认）；default_chat20/KB 发布/full V1 均 false；managed 旧 guard 未改未猴补；compose_response 未接；KB28/index800 规划/检索状态与本批分开。后续批：managed 装配、metric 契约/独立 graph app、owner 预算包装、FactRef+guard 委托、会话钉住、KB 映射。
