# CommerceAgent 下一批推进方案：M3 核心知识接入 + M5 双场景 Web MVP

方案日期：2026-12-05，Asia/Shanghai。状态：计划，尚未开始本批业务实现。本轮已做原生 DSH pro 只读核查，事实在 `Temp/m5_plan_inspection/facts.json/.md`；该核查不是 M5 实施或验收。

## 1. 本批要交付什么

交付一个新的 CommerceAgent 商务入口：用户在页面输入自然语言，系统选择受控业务链，显示真实任务进度，输出可核数字、图表、原文引用和 Markdown 报告。

首批两条链路：

1. 月度经营：例如“比较 2018 年 6 月与 7 月的销售额和品类贡献”。先覆盖现有 D07 catalog 的受控能力，不承诺任意指标/任意月份已经可用。
2. 物流差评：例如“分析 2018 年 7 月 SP 州延迟订单与准时订单的差评率差异，并给出评论证据”。统计用全量 Doris，文本证据只在已核 800 条评论索引中检索，覆盖率分列。

业务流程：自然语言 → 核心 Schema/指标知识 → 受控 QueryPlan → 参数与能力校验 → Doris 统计/候选 → 范围内评论检索 → 确定性分析 → 数字、引用、版本验证 → 报告/图表/任务页面。

本批完成后可验收 M5 双场景 MVP/G5。六库全量扩展、剩余 12 个原件指标、Marketing Funnel 导入、人工金标、生产集群部署分别留后续；这不是全项目完工声明。

## 2. 已有基础与必须处理的接线问题

- M4 六步已独立通过；18/18 SQL 对照、147 测试、9 项 G4 技术门禁已核。基线见 `docs/implementation/M4_delivery_summary.json`。
- 默认 `api/server.py → agent/main_agent.py → create_deep_agent` 仍走遗留通用 Agent；数据库工具默认 MySQL。商务链不导入旧 `tools/db_tools.py`，不静默回退 MySQL 或 root 连接。
- D07 可复用 `MonthlyAnalyzer.answer(question_key)` 和 `catalog()`。当前受控目录不等于任意自然语言 SQL 能力。
- M4 可复用 `cohort_stats`、`evidence_counts`、`candidate_keys`、`EvidenceFilterSpec`、`ReviewRetriever` 和已核版本/原文校验模块。生产用户请求不得以 `load_frozen_cases/run_case/run_boundaries` 的冻结答案作为路由器。
- 已装版本：LangGraph 1.0.9、DeepAgents 0.4.3、FastAPI 0.129.2、Pydantic 2.12.5、checkpoint 4.0.0、checkpoint-sqlite 3.0.3。先做当前版本探针，不按最新网页样例直接升级环境。
- 旧模型包装存在 600 秒超时/8 次重试设置。商务 Planner 使用独立、明确边界的连接器，优先复用 M4 已验证路径；不全局改旧模型设置。请求连接/读取超时和有界重试在 M5-00 冻结。
- 已有 SQLite checkpoint 能复用，但它不等于完整任务表和事件日志。新商务任务/事件/checkpoint 使用独立命名空间与文件，不混入遗留聊天记录。

五个已有修改文件：`agent/llm.py`、`api/server.py`、`prompt/prompts.yml`、`tools/db_tools.py`、`tools/ragflow_tools.py`。本批默认新增 `api/commerce_app.py` 独立商务入口，五件保持原字节。将来若选择挂入旧 `server.py`，必须单列 include_router 补丁，保存修改前后字节及原有 diff；该合法改动一定改变 SHA，不能同时宣称“五件 SHA 不变”。

## 3. DSH 分工

| 角色 | 使用方式 | 责任 | 不承担的职责 |
|---|---|---|---|
| root（我） | 本会话 | 冻结范围、任务书、所有权、来源版本；收真实回执；校验审批与指纹；更新全局文档 | 不用执行者自检代替独立审批 |
| 主 pro A | 首选续用 session-da2c37a1-8b36-4e57-91d3-f82b45f0edfc；现 closed11 | 契约、业务 facade、Planner、业务图、任务/API 集成 | 不写 reviews、不自批、不并行改别人的模块 |
| 专题 pro B | 首选 session-598c98bb-ded3-4fde-81e2-4d35d616ba7a；本次只读核查后 closed18 | 核心知识接入、独立用例/源算、前端；具体阶段明确文件所有权 | 不审批自己写的实现/期望；辅助建议不是通过结论 |
| 独立 flash | 每阶段真实新派发；退修由原审批会话复审 | 实际复跑、核源、核 API/状态/引用/数字，发布 pass 或 changes_requested | 不修业务代码、不改 expected、不代 root 开下一阶段 |
| flash 后备 | 实际不可用后新派不同 pro | 承担同一独立审批任务 | 不能用 A/B 自审或修改全局模型绑定冒充恢复 |
| 原协调会话 | session-d2823714-8344-4ff4-8905-0c45b63cb328 | 每批完成后仅同步已核事实与后续边界 | 不恢复为第二个生产代码 writer |

同时最多一名生产代码 writer。辅助 pro 可并行做官方资料、只读审计、独立用例，产物写自己的 Temp/目录。DSH 如拒绝同 cwd 并发，按正常门禁串行，不更换假 cwd 绕过。

## 4. 八个阶段：指令、产物、效果与放行

以下路径是目标所有权，开始前检查是否已存在；需要调整时先更新契约。每阶段都保留 `docs/implementation/M5-xx/execution_report.json/.md`，通过后才进入依赖阶段。

| 阶段/责任人 | 我指挥他做什么 | 目标产物/所有权 | 完成后的可见效果 | 独立放行条件 |
|---|---|---|---|---|
| M5-00 / A | 读取当前接口，冻结本批能力、QueryPlan/Task/Event/Report 契约；基线归档；探测现有版本 StateGraph、流式事件、SQLite 生命周期 | `docs/implementation/M5-00/`、`config/contracts/commerce_m5/` | 明确哪些问题能答、哪些需澄清、哪些拒绝；后续模块按同一接口协作 | 契约可解析；API/事件例子一致；不凭网页声明能力；旧文件基线可核 |
| M5-01 / B | 从实际受控视图/注册表生成 Schema、Metrics 和最小物流分析方法知识；新专用 KB 命名空间、索引清单、版本发布/回退 | `knowledge/generated/commerce_m5/`、新 `services/commerce_knowledge.py`、本阶段证据 | Planner 查到真实表/字段/指标口径与工具能力 | KB 与实际 Schema/Metric/DataVersion 一致；检索引用回源；旧 MySQL 文档、评测题/答案不混入；错版拒绝；不改旧 KB/评论索引 |
| M5-02 / A | 新增双场景 facade；月度接 D07 catalog，物流接现有统计/候选/检索核心；用户参数与评测 labels 脱钩 | 新 `services/commerce_facade.py`、`services/commerce_reports.py`、`tests/commerce/` | 无页面也能用结构化请求生成真实经营/物流报告 | 金额/订单不因多品类 join 放大；M16 用 D04 评分；全量/索引覆盖分列；零月/低n/错版/越界拒绝正确 |
| M5-03 / A | 真实模型生成严格 QueryPlan；校验 intent、catalog 键、指标、月份/州/品类；缺参澄清、超范围明确说明 | `agent/commerce/planner.py`、`schemas.py`、独立商务 prompt/连接器、CLI | 中文业务问题转换为可执行受控计划 | 真模型尝试/响应/有效计划分列；无效 JSON/超时不假成功；无任意 SQL 字段；规则快捷入口不算模型成功 |
| M5-04 / A | 实现显式 StateGraph：Planner→SQL/RAG→Analysis→Evidence Validator→Report；真实节点事件；图表只消费已核数据集 | `agent/commerce/graph.py`、`nodes.py`、`services/commerce_evidence.py`、图表契约 | 两条业务链有可解释执行路径，报告带数字/SQL/版本/评论证据 | 真实调用可追踪；关键数字与引用 100% 可核；失败不输出“已核完整报告”；输出有报告、表格/图表数据和来源 |
| M5-05 / A | 独立 Commerce FastAPI、SQLite 任务/事件、checkpoint、幂等提交、查询/取消/报告下载、WebSocket 回放 | `api/commerce_app.py`、`api/commerce_router.py`、`services/commerce_tasks.py`、`commerce_events.py` | API 创建任务后能查询状态、断线重连查看进度与结果 | 重复请求不重复执行；事件序号有序可回放；服务重启保留已完成结果、处理中明确 interrupted；不承诺未经验证的自动 exactly-once 续跑 |
| M5-06 / B | 新商务分析页，接已通过 API；问题输入、任务时间线、数字卡片、两类图表、SQL/引文抽屉、Markdown 下载 | `api/static/commerce/`；不重构旧 index.html | 用户在浏览器完成两条链，无需命令行 | 显示真实状态；失败/澄清/覆盖率可见；图表与报告同源；断线恢复不重发任务；原文以文本安全显示 |
| M5-07 / A执行、独立flash验收 | 冻结新端到端用例，实跑模型→图→API→页面→报告；故障/重启/取消/幂等；验证旧基线、统一交接 | `evaluation/commerce/`、`tests/commerce/`、当前阶段证据/README补充 | 双场景 Web MVP 可演示、可复现，G5 退出条件有证据 | 达到第6节验收条件；每个指标标清来源/分母/新跑或复用；真实独立 pass 后 root 收口 |

顺序：00→01→02→03→04→05→06→07。辅助独立用例可在契约冻结后并行准备；生产模块按门禁串行。前端只读原型可以提前做在 Temp，正式接入以 API 契约通过为前提。

## 5. 实际 DSH 调用与调度规则

现有可用桥接器：`ops/dsh/call.mjs`。它转发原生 DSH 工具，不把聊天文字冒充执行。下面是计划调用，尚未派发 M5 业务实施；真实 job/session/model/provider 只取回执。

### 5.1 首先派 M5-00 给主 pro

本方案已准备实际任务书与请求文件：

```powershell
Set-Location -LiteralPath 'E:/python/code/MultiAgent'
node ops/dsh/call.mjs 技术文档/DSH执行任务/M5/M5-00_execute_request.json
```

该文件将调用：

```json
{
  "name": "dsh_session_prompt",
  "arguments": {
    "session": "session-da2c37a1-8b36-4e57-91d3-f82b45f0edfc",
    "task": "由 task_file 读取 M5-00_execute.txt 的完整任务",
    "wait_seconds": 120,
    "handoff": false
  }
}
```

现在主会话 closed11，首次执行预计进入 turn12；真正派发前仍重新确认空闲。若冷恢复后工具缺失，正常新建 pro 并转移所有权，不改第三方配置或同时恢复旧 writer。

### 5.2 主作者结束后派独立审批

root先核：本阶段 report ready、当前 writer closed、源文件/报告 SHA、依赖阶段已经 pass。然后构造请求：

```json
{
  "name": "dsh_spawn_worker",
  "arguments": {
    "tier": "flash",
    "cwd": "E:/python/code/MultiAgent",
    "task": "只审 M5-00 当前报告；绑定 root 刚计算的报告 SHA；实际核查契约和探针；不改生产物。输出 reviews/M5-00_review.json/.md，pass 或 changes_requested，fingerprints 为实际路径到实算 SHA 的平铺字典。"
  }
}
```

实际命令仍为 `node ops/dsh/call.mjs <root生成的本轮审查请求文件>`。审查文件要在成果存在后现场填当前 SHA，不预造报告/回执。真实返回的 `id`/`sessionId`进入本批台账。

### 5.3 查询真正的审批作业结果

```json
{
  "name": "dsh_worker_result",
  "arguments": {"job_id": "<本次真实 spawn 返回的 id>", "wait_seconds": 0}
}
```

续会话任务没有新 job：不能拿 M4 原始 spawn 的 done 当作本次任务完成。续办必须看本轮公开回合已经 closed、实际完成产物和新报告 SHA；审批 spawn 还要核真实 worker_result。

### 5.4 退修与复审

```json
{
  "name": "dsh_session_prompt",
  "arguments": {
    "session": "<本阶段真实执行者会话>",
    "task": "按 M5-xx-review-1 的真实阻断定点修复；先归档旧报告/源码/结果，再跑受影响验证，生成新版本；不写reviews、不开始下一阶段。",
    "wait_seconds": 120,
    "handoff": false
  }
}
```

修复完成后，对原审批会话调用同一 `dsh_session_prompt`，给出新报告 SHA，要求保留前轮原字节并复审。必须是当前源码的真实 pass，不能把前轮结论自动带到修改后的版本。

### 5.5 flash 不可用

记录真实失败回执与原因，确认无仍运行的审批后，把同一审查任务以 `dsh_spawn_worker(tier="pro")` 交给全新的独立 pro。作者不能改身份自审，不改 provider/model 全局绑定来掩盖错误。

### 5.6 root 的放行检查

必须同时成立：当前独立 review=pass、blocking=0、执行与审批不是同一会话且均结束、所有当前指纹匹配、真实 job/turn 证明齐、依赖阶段通过、必要真实外部调用有证据。

超时不等于未投递。`session_prompt` 外层超时后先查公开会话是否进入预期新回合，禁止直接重发造成重复工作。每段输出到新目录；冻结报告/源码归档后才升级，不能再次丢旧 execution JSON。

## 6. 预定验收与“效果怎么样”

### 可直接看到的效果

- 当前：需要命令行和受控问题键。完成后：在新商务页面输入中文问题，看到真实任务节点进度与报告。
- 月度页：SQL数字、比较图/品类贡献图、统计口径、数据期间、来源SQL/版本、Markdown下载。
- 物流页：全量延迟/准时订单差评率、未评分数量、样本覆盖率、葡语原文与review_key/order/doc/chunk引用；不能将小样主题比例替代全量统计。
- 缺少月份、问题超出指标能力、服务不可用时，页面明确澄清/失败；没有经过验证的内容不标成成功报告。
- 断线重连能查看已有任务事件和结果；取消在节点边界/有界外部调用后生效。服务重启后已有结果可读，运行中任务有明确恢复/中断状态。

### 新验收集与目标（计划值，不是现有成绩）

独立 pro 准备开发20题与验收40项，契约冻结时记录输入/expected SHA；开发与验收分开，不向知识库/Prompt写验收答案。验收暂定24条真实业务自然问句（两链各12）、8条歧义/超范围、8条故障与生命周期。无真人确认仍标agent_assisted；旧M4二十题只作回归，不冒称新盲测。

- 24条业务题端到端正确完成率目标≥90%（至少22条正确报告）；未达标不宣称本批目标达成，保留失败案例。
- 任何被标成成功的报告，问题意图/条件、SQL数字、图表数字、核心引用必须全部可核；错误内容不能靠总成功率掩盖。
- 歧义/超范围8项按契约澄清或拒绝，不能编利润、库存、营销ROI、退款率等缺数据指标。
- 故障/生命周期8项必须按期望工作。应用层故障注入与真实服务试验分别标记；重启只动本轮自有商务服务，不停共享Doris/RAGFlow栈。
- 任务幂等、事件回放、报告下载、版本漂移拒绝、无MySQL/root静默回退均是硬条件。
- 模型尝试、响应、合法计划、业务执行、报告成功分别计数；手工规则/快捷按钮成功不得充当自然语言模型成绩。
- M4旧回归在相关改动后验证；原始CSV、D01—D07、已批M4来源、V1原件与五个既有修改文件按预定保护/升级规则核对。只跑与变更相称的检查，不重复ETL。

## 7. 明确的实施边界

本批优先新增商务模块与独立应用，单机开发MVP，沿用现有Python环境。没有真实必要不升级整套依赖、不引入新队列/多BE/复杂前端框架。M5-00先验证当前StateGraph/astream/checkpoint调用形状，官方最新示例不等于已装1.0.9已支持所有新参数。

Schema/Metrics KB只提供可追溯定义与能力描述，最终执行仍过实际注册表/参数白名单/SQLGuard/只读客户端。D6基础MAX评分字段继续隔离，商务统计用已核D04代表评分；基础修复需要另一数仓版本。整个原系统、全部六库和人工金标不因本批MVP通过而自动完成。

## 8. 参考与当前核查

- 当前项目：`HANDOFF.md`、`docs/implementation/M4_delivery_summary.*`、原V1第9章/16.2–16.3；只读fact在`Temp/m5_plan_inspection/`。
- 官方 [Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api)、[Streaming](https://docs.langchain.com/oss/python/langgraph/streaming)、[Persistence](https://docs.langchain.com/oss/python/langgraph/persistence)：节点/边/状态、流式更新、checkpoint与store职责；实施仍做当前安装版本探针。
- 官方 [FastAPI Background Tasks](https://fastapi.tiangolo.com/tutorial/background-tasks/)：后台执行能力；任务持久化/事件/重启状态由本项目显式实现和验收，不把单个create_task当作完整任务系统。

本轮只提交此方案与首阶段任务书，实施阶段尚未派发。下一次实际推进从M5-00开始，沿用pro执行、独立flash审批、root逐段放行的流程。
