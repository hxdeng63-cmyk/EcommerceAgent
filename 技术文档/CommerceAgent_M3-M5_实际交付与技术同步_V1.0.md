# CommerceAgent M3–M5 实际交付与技术同步（V1.0）

更新于 **2026年12月06日（北京时间）**。本批 **M5-00…07 共 8/8 阶段独立通过**；最终回归为 r4_20261206T025107Z：业务 **23/24 ≥22**、负向 **8/8**、故障/恢复 **8/8**、错误成功 **0**；L-12 的模型传输失败（2 次尝试、0 响应）仍计入分母，未择优重跑。最终审批见 [M5-07-review-3](../docs/implementation/reviews/M5-07_review.md)（原生 DSH-flash，全部阻断关闭）。本地页面已在终审后激活：[打开 CommerceAgent](http://127.0.0.1:8772/static/commerce/index.html)；验证依据见 [本地激活记录](../docs/implementation/runtime/M5_demo_cohort_v3_activation.json)。这表示本批核心知识与双场景 Web MVP 完成，原 V1 的完整范围见下文。

## 1. 本批与原 V1 完整范围的关系

本批授权范围 = M3 核心知识接入 + 双场景 Web MVP（八阶段 M5-00…07，[推进方案](CommerceAgent_M3-M5_DSH推进方案_V1.0.md)）。它不等于原 [V1.0 技术方案](CommerceAgent_技术方案_V1.0.md)的全项目完工：人工金标、六类知识库全量、原件 20 指标全覆盖、MarketingFunnel 入仓、生产集群部署均未完成；root 采纳与冻结记录均明示 `original_v1_full_g5_complete=false`（[freeze_adoption_v4](../docs/implementation/runtime/M5-07_freeze_adoption_v4.json)、[round3 结果与运行实况](../docs/implementation/M5-07/formal_round3_results_and_ops.md)）。已核链路证据：D01–D07 七步独立通过（[实施清单](../docs/implementation/checklist.md)、[六月/七月对照报告](../docs/implementation/D07/reports/compare_2018_06_07.md)）；M4 六步独立通过（[交付汇总](../docs/implementation/M4_delivery_summary.md)）；M5-00…07 八阶段均已独立通过（[M5 清单](../docs/implementation/M5_checklist.md)；实时台账 [m5_status.json](../docs/implementation/runtime/m5_status.json) 以 updated_at 为准）。

## 2. 实际架构（当前源码 = cohort_v3 变体）

数据面为 Doris `commerce_dw`（m4_* 视图族）：只读 M4 应用账户、视图白名单 SQL Guard、查询前后发布快照护栏，数据版本 `b1bc516f…`。执行面为显式业务图 `run_commerce_graph` 六节点 planner→sql→retrieve→analysis→validate→report；validate 节点执行**已批准 SQL 统计/报告与引用一致性检查**（前后快照 + KB 版本；生产源 AST 已核无 eval/oracle 路由，运行时不读验收期望文件）。知识面为 `commerce-m5-kb-v1`（3 类 28 条口径/规则/背景文档，绑定 D07/M4 注册表族）；检索面为 M4 **800 条评论独立索引**（RAGFlow 通道）——SQL 候选全集来自受控 catalog 与候选约束、**可大于 800**，检索仅在候选交集内进行，覆盖率分列、不足如实披露；两者是不同索引，勿混同。报告面为 surface **v2** 投影（cohort vs 全平台对照、TopN 截断元信息、品类 Δshare 变化表）；服务面为 [commerce_app](../api/commerce_app.py)（00 三契约）+ SQLite 任务/事件/checkpoint 独立命名空间——服务重启保留已完成结果、处理中明确 interrupted，与共享 Doris/RAGFlow 栈分离；UI 复用 M5-06 页面资产（`/static/commerce` 挂载）。

```mermaid
flowchart LR
  U[用户问句] --> A["POST /api/commerce/tasks<br/>幂等 store + Worker"]
  A --> G["run_commerce_graph 六节点<br/>planner→sql→retrieve→analysis→validate→report"]
  G --> D[(Doris commerce_dw<br/>只读+白名单+快照护栏)]
  G --> R[(RAGFlow 800 条评论独立索引<br/>候选交集检索, 覆盖率分列)]
  G --> K[(commerce-m5-kb-v1<br/>3 类 28 条语义知识)]
  G --> S["surface v2 投影<br/>TopN 元数据 / Δshare / cohort 对照"]
  S --> T[任务/事件/报告<br/>SQLite 独立命名空间]
  T --> P[页面 index.html]
```

## 3. v3 设计要点（当前生产变体）

- **非执行哨兵信封（review-2 BF-04 修复）**：[prompt v3](../prompt/commerce/planner_system_v3.md) 规则 8 规定 unsupported/clarify 的合法 intent 哨兵与非 null chain，由真实模型自行输出，零代码路由；[policy_v3](../services/commerce_planner_policy_v3.py) 沿用 failclosed 注册自检（内嵌 per-intent 表与实际注册映射逐一比对，不一致拒绝构建）。
- **链字段反约束（BF-05 修复）**：monthly 禁 compare/needs_reviews/metrics_logistics，logistics 禁 metrics_monthly/d07 key，key/months 互斥，与 00 契约逐条对应。
- **报告面复用 surface v2**：真实统计 scope（本筛选 cohort 与全平台参照 `all_orders_global`、总体率分列）、chart_display TopN 元信息（`points==min(rows_total,TOP_N)` 漂移即 CommerceRefused）、M-02 Δshare 品类贡献变化表（双 SQL sha 溯源）。surface v2/v1 字节零改动；组合面 [commerce_production_v3.py](../services/commerce_production_v3.py) 仅注入 v3 planner——**不存在 surface v3**，零复制、零改数、零 override。
- **真实模型预算（完整表述）**：`MAX_MODEL_ATTEMPTS = 2`——首次 draft + **至多一轮**修复（发送前计量，[commerce_model.py](../services/commerce_model.py)）；单次传输 `chat_completion` `max_attempts=1`，传输层不自动重试；`READ_TIMEOUT_S = 30`。模型 glm-5.3-flash 不变。r3 实测 35 次有界调用/34 成功/1 例修复轮，规则快捷路径 0。
- **F-08 共享栈证据（BF-03）**：harness_v3 在故障注入前后做真实只读采样（Doris 批准视图 LIMIT 1 经 execute_approved、容器 identity/StartedAt、端口 owner；RAGFlow 容器 identity+只读元数据 API），checks 由证据推导、探针不可用记 None 不冒充；共享 pointer 五文件 SHA 前后等值才置布尔；填充走 `finalize_shared_evidence` 单一路径。单样本不证全时连续可用（sampling_limits 落盘），health 探针 SQL 与业务 SQL 分列、不计模型成绩。

## 4. 可运行入口与 API 语义

```powershell
# 生产 serve v3（launcher argparse 实录；默认独立命名空间，不命中 v1/v2 去重库）
.venv/Scripts/python.exe -X utf8 scripts/smoke/commerce_api_serve_cohort_v3.py
# 可选：--host(127.0.0.1) --port(8772) --data-dir --output-dir --max-workers(2)
# 停止：Stop-Process -Id <启动打印的 pid>（只停自有进程；8765/8770/8771/共享栈不动）
```

当前页面：[打开 CommerceAgent](http://127.0.0.1:8772/static/commerce/index.html)，接口 /api/commerce/health、HTML 及两份 CSS/JS 均已返回 200，资源字节与封存源码一致；激活验证见 [本地激活记录](../docs/implementation/runtime/M5_demo_cohort_v3_activation.json)。静态目录不自动返回首页，须使用完整的 index.html 地址。当前实例独立使用 output/commerce_cohort_v3，与正式回归目录分离，已经运行时不需重复启动。正式回归实际入口为 [run_formal40_v4.py](../evaluation/commerce/runner_v4/run_formal40_v4.py)，参数 --round 4 --serve-entry cohort_v3 --phase all；最终 [179 文件封存](../evaluation/commerce/round4/freeze_manifest.json)、[验证器](../evaluation/commerce/round4/validate_round4.py)、[root 采用记录 v5](../docs/implementation/runtime/M5-07_freeze_adoption_v5.json) 均在正式 40 项提交前生效。

API 最小请求体：`POST /api/commerce/tasks` + `{"question": "…", "client_request_id": "…"}`（question ≤500 字，client_request_id 1–128 字）→ 202 返回任务；同规范化问句按 00 幂等返回原任务（含 failed/interrupted 终态），**更换 client_request_id 不绕过去重**；冲突 409。取消：`POST /api/commerce/tasks/{id}/cancel` → 202，终态 409 TASK_TERMINAL。服务重启后已完成结果可读、处理中标注 interrupted。**无 force 重跑端点**。

## 5. 数据 / 指标 / 知识覆盖真实表

- **十项外部采集**（[数据源清单](../docs/data_sources/checklist.md)）：10/10 独立审批通过 ≠ 入仓/入 KB。除评论源表随 D06 九源全量入 Doris、08 语义由 D04/D07 注册表另行实现外，MarketingFunnel、政府投诉等未入仓，外部知识均未入 RAGFlow 六库。
- **指标**：原件编码 **8/20**（D04 注册表 7 编码 + M4 注册表 M16，[映射表](../config/metrics/commerce_metrics_v1.json)显式列 12 个 not_implemented）。KB 内 11 个 metric 条目为内部 metric_id 集（含月度变体/扩展），**不得计为 11 个原件指标**。
- **知识**：core KB 3 类 28 条 ≠ 六库全量；也 ≠ M4 800 条独立评论索引（前者口径/规则/背景知识，后者检索语料）。
- **剩余**：人工金标、六库全量、12 个原件编码、MarketingFunnel 入仓、生产集群（当前 1FE/1BE 开发环境）、LLM→PDF 全链路、v2 loader 实库回归。

**仓内字段边界**：DW-REP-SCORE-001 仍需在新仓版本治理：D6 基础事实列 rep_review_score=MAX(review_score) 不能作为已批代表评分；当前 M4/M5 使用按 D04 最新有效评价排序重算的视图。当前链路口径正确不表示基础 MAX 字段已经修复，见[字段例外记录](../docs/implementation/runtime/M4_warehouse_field_exceptions.json)。

## 6. 验收历史（透明链；已见回归非盲测、人工 gold=false）

- **r1**（run_id=r1_20261205T174402Z，ID 时间为 UTC）：业务 4/24，target 未达；判据实现缺陷误判 9 例，修复处置权在 root；原字节保留。新 grader 对旧 raw 重判 9/24 **仅诊断**，不构成成绩。
- **r2**（r2_20261206T010806Z）：业务 23/24 target_met、wrong-success 0；超范围/澄清 7/8（O-03 模型两次非法 intent）；故障/生命周期 7/8。其中 F-08 表述以独立审批为准：**pointer 文件 hash 虽在案，但共享栈健康与容器 identity 全程未采集——证据真实缺失，不能由文件 hash 反推"共享栈未停"，未证明不得当作已证明**；独立审批 M5-07-review-2 = changes_requested（BF-03/04/05）。
- **r3**（r3_20261206T020727Z，[结果与运行实况](../docs/implementation/M5-07/formal_round3_results_and_ops.md)）：业务 **24/24**（M-03 闭合）、negative **8/8**（O-03 哨兵信封合法拒绝）、wrong-success **0**；故障/生命周期 **4/8 → 总体 target_achieved=false**。F-01…F-04 唯一失败项为 **runner_v3 集成缺陷**（root finding [ROOT-M5-07-R3-SHARED-AFTER-MISSING](../docs/implementation/runtime/M5-07_round3_root_findings.json)：finally 未先采样 `shared_evidence_after` → `after={}` → `shared_unchanged=false` 传播误伤四例；F-08 自身 pre/post health 12 checks 全 true）；事后只读 getter 五文件与初始 manifest 逐条 MATCH **仅诊断、不回填 r3**。
- **修复边界（round4 授权）**：仅 NEW [runner_v4](../evaluation/commerce/runner_v4/run_formal40_v4.py) 补真实 ending 采样后走既有 finalizer（一个实质语句级修复）+ 新 round4 freeze/validator + 实际 phaseA 端到端验证；候选实证 `Temp/m5_runner_v4_candidate/actual_probe.json`（其 SHA 已登记于 [round4 授权文件](../docs/implementation/runtime/M5-07_runner_round4_authorization.json)）：原 runner_v3 复现缺陷（缺 after→false）/修复后 5 文件 hash=true，全程 **0 POST/0 model**，属探针证据、**不当正式 r4 成绩**。生产 DUT cohort_v3 完全未动；旧 159 冻结源与 r1/r2/r3 raw/score 不可变。
- **r4 实际成绩：r4_20261206T025107Z：业务 **23/24 ≥22**、负向 **8/8**、故障/恢复 **8/8**、错误成功 **0**；L-12 的模型传输失败（2 次尝试、0 响应）仍计入分母，未择优重跑；最终独立审批：[M5-07-review-3](../docs/implementation/reviews/M5-07_review.md)（原生 DSH-flash，全部阻断关闭）。**冻结 cases/expected/阈值不可变；已见回归非盲测，人工金标未做。

## 7. 运维接手与下一步

证据入口：[HANDOFF](../HANDOFF.md)、[动态台账](../docs/implementation/runtime/m5_status.json)、[M5 八阶段清单](../docs/implementation/M5_checklist.md)、[最终执行报告](../docs/implementation/M5-07/execution_report.json)、[r4 结果与运行说明](../docs/implementation/M5-07/formal_round4_results_and_ops.md)、[最终独立审批](../docs/implementation/reviews/M5-07_review.md)、[root 采用 v5](../docs/implementation/runtime/M5-07_freeze_adoption_v5.json)、[实例激活记录](../docs/implementation/runtime/M5_demo_cohort_v3_activation.json)。当前源码入口为 services/commerce_production_v3.py、commerce_planner_policy_v3.py、commerce_report_surface_v2.py、api/commerce_app.py、scripts/smoke/commerce_api_serve_cohort_v3.py、evaluation/commerce/{round4,runner_v4,harness_v3,grader_v3}/、prompt/commerce/planner_system_v3.md。历史 M4 汇总与旧版运行手册按原阶段时点保留，不作为当前 M5 进度权威。

下一阶段优先事项（**均需后续授权，不因本批自动完成**）：人工金标注集与盲测验收；知识入库（六库方向）与剩余 12 个原件指标编码；MarketingFunnel 两表入仓；生产集群化部署。

## 8. 本轮 DSH 分工与交接

原生 DSH-pro 代码作者 session-c115d6a2-84c6-463e-acc9-8391cbc32f7a 完成修复与封存后结束在 CLOSED6；全新执行者 session-4b6bddf2-4edc-48dd-b1a9-632110825941 只读接手后，于第二回合完成整轮 r4，职责转移见[真实交接记录](../docs/implementation/runtime/M5-07_executor_transfer_v3.json)。正式调用采用 dsh_session_prompt、wait_seconds=120，请求记录见[执行请求](../docs/implementation/runtime/m5_requests/M5-07_formal_round4.json)，属于已完成调用记录。

独立审批始终由原生 DSH-flash session-ba87a5ee-e52a-488c-bddb-b83192ea1b10 续审。前两次否定、退修及全部原始成绩保留，第三次才发布 pass；执行者与审批者分离，审批者未更换。root 负责授权、冻结采用、真实状态与指纹核验、最终登记和交接。已有请求不应作为新任务盲目重放，后续推进以最新 HANDOFF 和明确的新任务范围为准。
