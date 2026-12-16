# U1-00 并行技术预审（审查者 C）· 非阶段审批

| 项 | 值 |
|---|---|
| pre_review_only | **true** |
| **technical_verdict** | **conditional_pass** — A 的 U1-00 交付在其自身责任范围（契约 / 真实框架探针 / 旧兼容边界 / 端口绑定 / 基线无漂移）经独立复现核对**成立且可接线**；存在 **1 项必须修复的契约缺口**（B1）与 6 项结转项。**本结论不是 U1-00 的正式审批**。 |
| reviewer_session / 实际 turn | `session-c9f00221-a892-4dc0-9c4c-2a682e7aa76b` / **3**（公开 turnBoundary `openTurnStartSeq=478, lastTurn=3`） |
| executor_closed_turn | **1**（A `session-68b51077-d8a0-4481-8e25-6f7715e7ea3e` 已 CLOSED 第1回合并停写） |
| report_sha256 | `b92a069945a874b53f05d8f4fa71dce419fc75a6109e5094a17361bbb778d0e5`（`docs/implementation/U1-00/execution_report.json`，实算复现一致） |

> 范围声明：本轮**只做 U1-00 的并行技术预审**。我未写 `docs/implementation/reviews/U1-00_review.*`、未写 stage pass 指针、未改 A 的报告/源码/探针结果/原件/旧 645 保护件/任务包/root 台账，未启动业务服务、未调用业务 LLM/SQL/RAG/外网。唯一写入 = 本目录 `Temp/u1_pre_review/U1-00/`。**A 的 `ready_for_review=false` 仅因 root 案例采用未完成，按授权口径这既不是漏做也不是整体 fail**，我未据此判负。

## 1. 阻断发现（1 项）

### B1｜`CHAT_BUDGET_BY_ROLE` 只声明、不可强制：契约自带的 `TurnBudget` 缺按 role 的上限原语

- **定位**：`agent/unified/contract.py:466`（`CHAT_BUDGET_BY_ROLE = {supervisor:4, business_knowledge:2, web_research:2, commerce_analysis:2}`）与 `:544-552`（`charge_chat` 只减全局 `_chat_remaining`，**不查按 key 上限**）。对照 `:563-574`：`charge_capability_submit` **有**按能力分桶上限（commerce2/knowledge1/research1）——契约内已存在正确范式，chat 侧缺失。
- **方案要求**：§3.4「实际 chat 请求总<=12：**Supervisor最多4、knowledge2、research2、每Commerce子任务2**」。总数可强制（我实测），**四个 per-role 上限在契约提供的 API 下无法被强制**。
- **为何阻断后续接线**：U1-02 若按 contract.py 直接接线，`charge_chat("supervisor")` 可连吃 12 次而 knowledge/research/commerce 被饿死；届时"预算有效"只能拿出总量证据，per-role 上限形同虚设，而零容忍项与 §3.4 的分角色上限正是 U1-02 门禁要验的东西。
- **A 的证据未覆盖**：P6 只测"两路径共享同一 TurnBudget + 耗尽在传输前抛"；P11 的 26 项自检**未断言任何 per-role 上限**（`probe_contract_selfcheck.py` 全文无 `CHAT_BUDGET_BY_ROLE`）。
- **最小修复（建议 A 落在 contract.py，避免两套预算实现）**：`TurnBudget` 增加按 key 的 chat 计数与 `CHAT_BUDGET_BY_ROLE` 上限判定；`commerce_analysis` 为**每子任务**上限 2，须以 `commerce_analysis:<child_task_id>` 之类的复合键分桶；`charge_chat` 先查分桶上限再扣全局，超限抛 `BudgetExhausted` 并对应 `CapabilityCallState.REJECTED_BUDGET`。若 U1-02 的 `budget.py` 承担该原语，则必须在 contract.py 注明**权威实现位置**，禁止两套并存。

## 2. 结转项（非阻断，不阻断 U1-00，但必须在 U1-01/U1-02 落地）

| ID | 结转要求 | 依据 |
|---|---|---|
| N1 | **`ToolPolicyMiddleware` 只存在于 A 的探针脚本**（`probes/probe_deepagents_mechanics.py:116`），仓库内无任何可被 U1-02 导入的生产模块。我用**自写实现**与**A 的实现**双向复现机制成立，但"被证明的机制"与"将上线的实现"尚非同一物。U1-02 须把它提升为 `agent/unified/tool_policy.py`，并对**生产类**重跑同一组断言（sync+async、GP 零执行金丝、父子隔离）。 |
| N2 | **子层「拒绝再次 task 扩散」被配置但未行使**：A 的 P4 在子 spec 挂了 `denied_tools=("task",)`，但 P4 脚本只触发父层 GP/execute，未让子层发起 task。**我已独立补测通过**：子层拦截 `task(general-purpose)`（`where=sync`、`handler_called=false`），GP 金丝 0 命中，父层未误拦允许目标 → 机制成立。U1-02 须把该断言写进自己的用例（否则该要求在生产实现上仍无证据）。 |
| N3 | **虚拟文件"只落图内"依赖默认 backend 而未被断言**：`deepagents/graph.py:193` `backend = backend if backend is not None else (StateBackend)`、`:112-113` 非 sandbox backend 的 `execute` 只返回错误。A 的探针全文**未出现 backend/StateBackend**，其策略只 deny 了 `execute`。U1-02 须显式传 `backend=StateBackend`（或等价断言）并证明文件工具不落盘——否则 §3.1「仅允许 StateBackend 图内虚拟数据」是假设不是事实。 |
| N4 | **P7/P9 是源级/fixture 级**：`production_runner_v3(planner=…)` 只做源级核验（A 自述 `not_executed_reason`=不越阶段）；传输用的是 fixture 适配器 `BoundedFixtureAdapter`，非生产有界适配器。U1-02 须以真实 `build_v3_planner(model=…)` / `production_runner_v3(planner=…)` 与生产有界传输执行，并按 R2-N2 断言 connect≤5/read≤30 自持、无全局 monkeypatch、失败记 MODEL_UNAVAILABLE 且预算已扣。 |
| N5 | **两套去重哈希需定权威**：`conversation_dedup_key`（namespace+问句 sha256）与 `TaskStore.create_or_reuse` 内部的 `norm_hash`（仅问句 sha256）是两套。行为上同库内一致（我实测同库同题→`dedup_existing`、跨库→各自新建），但 U1-01 必须明确 **`create_or_reuse` 为权威判定**，契约键仅作辅助索引，避免"契约说新键、存储说复用"。 |
| N6 | **180s 回合截止只有常量与状态、无判定原语**（`Turn.deadline_s` / `TurnState.DEADLINE_CUTOFF` / `CapabilityCallState.DEADLINE_EXCEEDED`）——属运行时职责（U1-02），但须避免再造第二套预算/截止实现。 |

## 3. 独立核实结论（A 的 P0..P11 与 5 项复审补充）

我的独立探针 `probe_c_independent.py`（自写实现 + 只读导入 A 的探针模块调用其类，**未调用其 main()**）共 **70 项检查、0 失败**；运行前后 A 的 `probes/evidence/` 6 个文件 SHA 逐一致（`a_evidence_unchanged=true`）。

| 重点项 | 独立结论 |
|---|---|
| GP 硬拒（sync/async） | **通过**（我的实现 + A 的实现各两次）：`task(general-purpose)` 在执行前被拒，回执 ToolMessage `status=error` 且内容含 `POLICY_REJECTED`；**GP 金丝 0 命中**（GP 恒驻注册表但零执行）；`handler_called=False`（确为执行前拦截） |
| 父子 middleware 隔离 | **通过**：父标记进父 system prompt，子 agent **零泄漏**（P3 机制成立，故父子必须各自挂 policy） |
| 子层拒绝再扩散 | **通过**（我补测，见 N2） |
| 两路预算发送前扣账 | **通过**：总数 12；12 次真实"传输"计数；耗尽时抛 `BudgetExhausted` 且**传输计数不增**（零扣除）；同 turn 同对象，**跨线程同一对象**；台账 12 条。per-role 上限缺失 → 见 B1 |
| model/planner 注入接缝 | **真实存在**：`build_v3_planner(*, model=None, knowledge=None)`、`CommercePlanner.__init__(model=…)`（鸭子面仅 `identity()`/`draft_with_repair()`）、`production_runner_v3(**kw)`→`kw.pop('planner')`；planner 的模型鸭子面仅 2 个方法 ⇒ 新有界适配可实现 |
| 固定双库 namespace + 真 TaskStore/AtomicStore | **通过**：两库同落 `_system`；同库同题→`dedup_existing`；跨库同题→各自 `created` 且 **task_id 不同**；**跨库互查均为 None**（无跨会话可见性）；AtomicStore 终态+事件同事务（seq 1→2 配对，`progress_last_seq=2`）；终态不可倒退 |
| 去重键作用域 | **通过**：同 namespace 同规范化问句同键；跨 namespace 异键 |
| 超时身份 | 契约常量 `CONNECT_TIMEOUT_S=5.0 / READ_TIMEOUT_S=30.0 / TURN_DEADLINE_S=180.0 / GLOBAL_GRAPH_CAPACITY=2 / TOOL_CALL=12 / CHAT_REQUEST=12` 与方案 §3.4 逐项一致；A 的 P9 证明自持 httpx 客户端、无全局 monkeypatch、失败记 MODEL_UNAVAILABLE 且已扣账 |
| 许可双条件 | **通过**（真值表全对）：仅 `running` 不释放；仅终态不释放；**终态 + runner 已退出才释放**；cancel 标志单独不释放；终态不可倒退 |
| 旧 task/WS 五事件字段 | **通过**（我直读冻结源码核对，不采信 A 的声明）：`api/monitor.py` 信封 5 键（type/event/message/data/timestamp）、事件 4 类（tool_start/assistant_call/task_result/session_created）+ error（`agent/main_agent.py` 发射）；`api/server.py` `/api/task` 字段 query/thread_id、响应 `{status:started, thread_id}`；WS `type:"pong"` |
| 端口占用记录 | **通过**：A 记录 8772(pid 6624)/8773(pid 34780) 占用且零触碰——与我在方案预审轮的**独立观测完全一致**（8773 = DSH Web GUI，不可抢占）；8774 选空闲，**当前实测 8774 仍空闲** |
| 基线无漂移 | **通过**：独立运行 `python -X utf8 ops/dsh/u1_gate.py baseline` → `{"baseline":"pass","protected_files":645}`；A 的冻结 179 验证器复跑证据 `ok=true, checks=1795, failures=[]` |
| 契约/状态机与旧件一致 | **通过**：`contract.TaskState.TRANSITIONS` 与 `commerce_tasks._TRANSITIONS` 逐项相同；`TaskState.TERMINAL` 与 `_TERMINAL` 相同；`FactRef` 强制 64hex 且绑定 metric_id/filters/period/unit/value/source_field/child_task_id/report_sha（合 §3.3）；`conversation_id` 路径注入（`../x`）被拒 |
| 案例冻结状态 | A 明确 `awaiting_root_case_adoption=true`、`ready_for_review=false` 唯一原因=root 未采用；`evaluation/unified/cases/` 与 `U1_case_freeze_adoption.json` **实查不存在**（Test-Path=False）⇒ A 未代替 root 采用、未把 B 草案当审批，**报告口径诚实**。B 草案我**未审、未绑定**，A 报告里对 B 草案的观察哈希只作观察，不得当冻结锚点 |

## 4. 局限与未知

1. 本预审**不是** U1-00 的正式审批；正式审批须待 **root 案例采用落盘 + A 续接绑定后的新报告**，再由 root 派发独立审批上下文（我不写 review 指针、不写 stage pass）。
2. 未审 B 的 `Temp/u1_support/` 草案（正被另一会话修改）；未把 A 对 B 旧快照的观察哈希当当前冻结依据。
3. 我的探针**全部为 FIXTURE**（脚本化模型、临时目录、本机回环），零业务 LLM/SQL/RAG/外网；**不冒充真实业务链路**。
4. A 的四个探针脚本**无 argparse/无 out_dir 且硬写自身 `evidence/` 目录**，重跑会覆盖 A 原始证据，故**未重跑**；我改为在自己目录写独立小探针复现真实边界，并前后比对 A 的 evidence 目录 SHA。
5. 未重跑 M5 旧测试；旧基线只以 `u1_gate.py baseline`（645 保护件）与 A 的 179 验证器复跑证据核对。
6. 我的探针在本回合内有两处**自检断言**初版写错（`system_message` 用法、跨子层拒绝的计数口径），已修正后重跑通过；修正只发生在我的脚本，未触碰 A 的代码或证据。
7. 未核 48 例内容质量（尚未采用）；未核 A 未改动旧件以外的历史审批绑定件（由 root 台账/门禁负责）。
8. 未读取或输出任何 env 值、密钥、私有思维链；仅读公开源码/产物与公开 turnBoundary。