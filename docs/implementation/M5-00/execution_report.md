# M5-00 执行报告（M5-00 契约与基线）

- 报告版本：**4**（由 JSON report_version 渲染；权威=execution_report.json，本 MD 同源机械生成）；generated_at_utc=2026-12-04T19:14:33+00:00
- ready_for_review=**True**；awaiting root 交原独立 pro 复审（绑定本轮新报告 SHA）；NOT self-approved；未开始 M5-01；v2 原字节归档 superseded/review1_fix2/（16 件，root snapshot 另有 review1），历史 SHA 指归档路径
- 执行者：origin `hub-2-mx8hm9eq` / session `session-da2c37a1-8b36-4e57-91d3-f82b45f0edfc` / pro/glm-5.3-flash/yijing（主 pro A 续办）
- 所有权核验：{"docs/implementation/M5-00": "本批创建前不存在（无占用）", "config/contracts/commerce_m5": "本批创建前不存在（无占用）", "production_code_changed": false}

## 前置（已核验）

- M4 六阶段全 pass；delivery summary authorized_scope_complete=true（full_project_complete=false 如实）
- D01-D07 保护基线 64 项零漂移；**原 V1 完整性：当前 SHA == delivery summary 声明原件 SHA（未动）**；第 9 章/16.2-16.3 为设计与 G5 依据

## 能力清单（本批范围）

- **月度经营链**：D07 catalog 实际 12 键（compare_2018_06_07 … compare_2018_05_06，含 8 intent）+ MonthlyAnalyzer.answer；受控目录 ≠ 任意 NL SQL
- **物流差评链**：M4 可参数化接口（EvidenceFilterSpec/cohort_stats/evidence_counts/candidate_keys/ReviewRetriever/六重引用审计/global_crosschecks=全局10字段·3条SQL；全18 case=既有 m4_oracle_crosscheck 证据）；统计全量 D04 口径，证据 ≤800 索引切片，覆盖分列
- **frozen labels 不作路由**：M4 frozen cases/relevant labels 仅评测回归，不参与用户路由或期望匹配（契约 x-cros…

## 契约（可解析 + 样例一致）

- query_plan / task_event / report_chart 三契约 + **7 样例**（status 术语 **ready/clarify/unsupported**，含 queued chain=null 诚实 envelope）；验证器 **exit 0**：**7 正例全过 + 10 负例全捕获**（files_ok=10：3 契约 + 7 样例）——计数由本 JSON contracts.validation_result 同源
- intent 语义 v1.2：{"status": "ready/clarify/unsupported", "ready": "intent=已识别链意图（monthly 8/logistics 唯一），禁哨兵；执行链严格规则强制", "clarify": "intent=已识别【同链】意图或哨兵 clarify；跨链意图任何 status 拒绝（两条反例 N3/N4 已入验证器）",…
- R5 目录边界（去虚构）：支持面=现有 D07 catalog 实际 12 键；参数月份仅能映射到目录已覆盖真实能力；确定性月份↔目录映射由 M5-02/03 实现并如实报错；不暗示任意月份执行能力…（design note，验证器不执行）
- NB02 能力更正：全局 10 字段/3 条 SQL 源（logistics_review_analysis.global_crosschecks）；18 case=既有 m4_oracle_crosscheck 证据（本轮未重跑）
- queued envelope：API 接收自然问句时 Planner 未运行——queued 任务 chain=null 诚实 envelope；plan_ok 后 chain 冻结…；幂等=同规范化输入/计划指纹不重复执行（client_request_id 同键异 body 冲突）
- 连接器冻结（设计决议，M5-03 验收）：M5 新调用边界：可观测的有限 connect/read 超时与有界重试（次数/预算入日志可核）；不沿用旧 600s/8 次重试；00 未实测模型
- 白名单/缺参澄清/超范围拒绝/cohort 与 raw 证据分离固化为 evidence_policy 常量

## 基线与入口方案（矛盾表述明令禁止）

- 五件既有修改文件当前 SHA 快照入 baseline_manifest；**本批零生产代码改动**
- 入口方案：M5-05 新增独立 api/commerce_app.py（五件不动）；若将来挂入旧 server.py → 单列 include_router 补丁+前后字节+diff，届时不得再称五件 SHA 不变
- 原技术方案 V1.0 当前 SHA == 原件声明（true）

## LangGraph 现装探针（真实运行）

- 版本：LangGraph 1.0.9 / checkpoint 4.0.0 / checkpoint-sqlite 3.0.3 / DeepAgents 0.4.3 / FastAPI 0.129.2 / Pydantic 2.12.5（**不升级整环境**）
- 三实验实测：a 闭包+模块级注解 invoke ok（n=11）；b 无注解闭包 invoke ok；c 函数局部注解 build NameError @ _branch.py:70——决定性因素=注解全局可见性；模块级为安全适配之一非唯一做法
- AsyncSqliteSaver 生命周期：ok（v1 实测沿用，源码未变）
- 1.0.9 适配决议：按现装 API（astream stream_mode updates/values）；astream_events 到 M5-04 按需再探
## 后续阶段接口/所有权/依赖/验收

| 阶段 | Owner | 接口/文件所有权 | 依赖 | 验收要点 |
|---|---|---|---|---|
| M5-01 | pro B | `services/commerce_knowledge.py + knowledge/generated/commerce_m5/（Schema/Metrics/方法知识；新 KB 命名空间）` | M5-00 契约 | KB 与实际 Schema/Metric/DataVersion 一致；检索引用回源；错版拒绝；旧 KB/评论索引不混入 |
| M5-02 | pro A | `services/commerce_facade.py/commerce_reports.py + tests/commerce/` | M5-01 | 结构化请求出真实经营/物流报告；金额不因 join 放大；全量/索引覆盖分列；零月/低n/错版/越界拒绝正确 |
| M5-03 | pro A | `agent/commerce/planner.py/schemas.py + 独立连接器/prompt + CLI` | M5-02 | 真模型尝试/响应/有效计划分列；无效 JSON/超时不假成功；无任意 SQL；规则快捷不算模型成绩 |
| M5-04 | pro A | `agent/commerce/graph.py/nodes.py + services/commerce_evidence.py + 图表契约` | M5-03 | 真实节点事件可追踪；数字/引用 100% 可核；失败不出完整报告 |
| M5-05 | pro A | `api/commerce_app.py/commerce_router.py + services/commerce_tasks.py/commerce_events.py（独立 SQLite）` | M5-04 | 幂等提交/事件回放/取消/重启恢复语义按契约；五件若动须单列补丁+前后字节 |
| M5-06 | pro B | `api/static/commerce/（不重构旧 index.html）` | M5-05 | 真实状态/失败/澄清/覆盖率可见；图表与报告同源；断线恢复不重发 |
| M5-07 | A 执行 + 独立 flash 验收 | `evaluation/commerce/ + tests/commerce/ + 证据/README` | M5-06 | 24 业务题 ≥90% 目标（计划值）+ 8 澄清/超范围 + 8 故障生命周期；G5 退出条件有证据；每指标标来源/分母/新跑复用 |

## 边界与残留风险

- 本批零生产代码改动（五件/17 服务/服务启动/依赖版本全未动）；未开始 M5-01
- Planner 连接器冻结项=本阶段设计决议（NB04）：现 provider/model 不改配置/读既有配置隐藏凭据/新调用可观测有限超时重试/不沿用旧 600s·8 次重试——真实模型 M5-03 验收，00 未实测模型
- 不重跑 ETL/不改 activeB/pointer/权限；frozen cases/labels 未作路由
- astream_events API 未探测（M5-04 按需）；旧模型 600s/8 重试未动（Planner 独立连接器 M5-03 冻结）
- 认证配置未读取（本任务不需要）；无凭据输出
- 1.0.9 与官方最新示例存在 API 差异（astream_events 未探）；条件边路径函数：模块级为安全适配之一（非必要条件——闭包+模块级注解/无注解闭包实测均可用）
- D07 catalog 能力有限（12 键）+ 物流链指标白名单有限——超范围问题按契约拒绝
- D6 MAX 字段隔离维持；base 修复需另一数仓版本（不变更）

