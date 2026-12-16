# U1 方案独立审查 · U1-PLAN-review-1

## 0. 结论与身份

| 项 | 值 |
|---|---|
| review_id | `U1-PLAN-review-1` |
| **verdict** | **fail**（方案文本须定点修订后方可实施） |
| 审查者身份 | 原生 DSH-flash 独立审查者 **C**；非实施者 A、非支持 B、非 48 例作者 |
| reviewer_session | `session-c9f00221-a892-4dc0-9c4c-2a682e7aa76b` |
| reviewer_tier / model / provider | `flash` / `MiniMax-M3.1-Flash` / `yijing`（依 `Temp/u1_plan_review/dispatch.json` 真实派发收据，job `hub-31-mxbhv085`） |
| actual_review_turn | **1**（DSH 公开 turnBoundary：`openTurnStartSeq=5, lastTurn=1`） |
| plan_sha256 | `59b5c6f5ac19df11d5fff0ba45d4fe183b3cb068c079f4e8d808d1ba0f70c056`（本轮实算复现，与派发给定值一致；计划文件 18544 字节） |
| 审查对象 | 《CommerceAgent_U1_统一主Agent与多轮编排推进方案_V1.0.md》+ `技术文档/DSH执行任务/U1/` 全部 11 个文件 + `ops/dsh/call.mjs` + `Temp/u1_unified_plan_feasibility/audit/{feasibility.md,addendum.md}` + 定点只读源码 |

> **范围声明（重要）**
> 1. 这**只是方案审查**，**不是** U1 八阶段的实施或通过结论。U1 实施进度仍为 **0/8**；八个编号是施工阶段，不是八个产品 Agent。
> 2. 本轮**未实施 U1**、**未启动任何服务**、**未调用业务 LLM / SQL / RAG / 网络**、**未改生产/旧件/任务包**；未提交 git，未回滚他人修改。唯一写入是本目录 `Temp/u1_plan_review/audit/`。
> 3. 本轮**未重跑**任何 M5 旧测试/旧评测。M5 8/8 与 r4 成绩是按已有台账与产物**核对**（不是重测），故本审查不主张"本轮重测"。
> 4. **我没有修改计划原文，也不会自修自批。** 下列修订建议须由 root 落到原文后，**回到同一审查上下文由本审查者复审**；先前 fail 记录保留不删。
> 5. 本轮未核的一律写 unknown，不以推断充事实。

---

## 1. 总体判断

方案对"现有已交付 M5 与旧骨架差异"的描述**大体准确且经得起定点源码核对**；DSH 分工（root / 实施A / 支持B / 审查C）、阶段门禁（执行→停写结束回合→独立审批→root 核 CLOSED 与当前 SHA→下一阶段）、48 例门槛（正常 32 ≥30、治理 16 = 16/16，另设"每能力至少一次真实端到端成功"与五项零容忍）**方向正确且防伪造机制充分**；`ops/dsh/call.mjs` 的调用契约与方案 §6 的命令**匹配且当前可执行**。

但存在 **2 项阻断**：二者都属"方案文本未把已交付实现的真实语义写死"，会让实施者在 U1-01 就选错实现并被自己的门禁打回，且都落在用户点名的重点项上（**去重**、**跨会话隔离**、**48 例门槛取证**）。

---

## 2. 已核实事实（重点项逐条）

### 2.1 方案是否准确反映已交付 M5 与旧骨架差异 —— 准确

| 方案表述 | 核实结论 | 证据 |
|---|---|---|
| M3 核心知识 + M5 双场景 Web MVP **独立通过 8/8**；不得扩大为全项目完成 | 成立 | `docs/implementation/runtime/m5_status.json`：`M5_complete=true`、`full_project_complete=false`，M5-00…07 八阶段 `status=pass`；`技术文档/CommerceAgent_M3-M5_实际交付与技术同步_V1.0.md:3` |
| r4 业务 **23/24**、负向 **8/8**、故障 **8/8**、**错误成功 0**；L-12 模型不可用**仍计入失败分母** | 逐字成立 | `docs/implementation/M5-07/formal_round4_results_and_ops.md` §2（唯一 incorrect = ACC-V-L-12，`model_attempts=2/llm_responses=0`，"如实保留不重跑"）；同文件 §5 保留 r1…r4 原字节 |
| 入口 `http://127.0.0.1:8772/static/commerce/index.html` | 端口实测在听（pid 6624）；入口路径与同步文档一致 | `技术文档/CommerceAgent_M3-M5_实际交付与技术同步_V1.0.md:42` |
| 旧骨架 = `create_deep_agent` 主 Agent + 库/知识/网络三子 Agent + SQLite checkpoint；`api/server.py` 仍走 `run_deep_agent` | 成立 | `agent/main_agent.py:47-56`（`create_deep_agent(model=model, tools=[generate_markdown, convert_md_to_pdf, read_file_content], checkpointer=AsyncSqliteSaver, subagents=[database_query_agent, network_search_agent, knowledge_base_agent])`）；`api/server.py:29,85`（`from agent.main_agent import run_deep_agent` / `asyncio.create_task(run_deep_agent(...))`）；`api/server.py:69-72`（`class TaskRequest: query; thread_id`） |
| 当前产品 = 独立 Commerce Graph：planner→sql→(retrieve)→analysis→validate→report；只有 planner 用聊天模型，其余统计/校验/报告是确定性程序 | 成立 | `agent/commerce/graph.py` `add_node`/`add_conditional_edges` 六节点；`agent/commerce/nodes.py:187` 唯一 LLM 调用 `planner.plan_question(state["question_raw"])`；analysis/validate/report 无模型调用 |
| 不改冻结 **179** 个旧源文件 | 成立 | `evaluation/commerce/round4/freeze_manifest.json`（179 files；含 `services/commerce_tasks.py` sha `8b1c326e…`、`services/commerce_worker.py` sha `7fcc463e…`、`api/commerce_app.py`、`agent/commerce/graph.py` 等） |
| 旧 5 dirty = `agent/llm.py`、`api/server.py`、`prompt/prompts.yml`、`tools/db_tools.py`、`tools/ragflow_tools.py`；`agent/main_agent.py` 不在 5 件内但本批也不改 | 成立 | 五文件均存在；`agent/main_agent.py` 在 addendum 校正 1 实算为"93 基线 / round3 冻结 159 / grader_v3 冻结 130 三份封存清单均命中 0"——方案按"不改动"设计的保守取向正确 |
| `CommerceModel` 是 JSON Planner 连接器、**不具备 `bind_tools`**，不能当 Supervisor 模型 | 成立 | `services/commerce_model.py:50` `class CommerceModel:`（普通类，非 `BaseChatModel`），方法仅 `identity/_call_once/draft_with_repair`，**无 `bind_tools`** |
| 不复用旧 600 秒 / 多层重试实例 | 成立 | `agent/llm.py:12-26`：`httpx.Timeout(600.0, connect=15.0)` + `HTTPTransport(retries=8)` + `init_chat_model(max_retries=5)` |
| 现有 `m5_gate.py` 只适配 M5，不拿它伪称支持 U1 | 成立 | `ops/dsh/m5_gate.py:13-14`：`LEDGER = RUNTIME/'m5_status.json'`、`PACK = ROOT/'技术文档/DSH执行任务/M5'` |
| 原 feasibility 三处不准确建议已由 addendum 更正，冲突以补遗及本方案为准 | 成立 | `feasibility.md` A.3（"system prompt 规则 + interrupt_on"）、B.5/B.6（把每实例 max_workers=2 当全局 2）、E.14（误称 main_agent.py 属 5 dirty）三处被 `addendum.md` 校正 1/2/3 覆盖；方案 §3.1 **未**沿用 feasibility 的弱口径（改为机械 ToolPolicy），方向比原稿更严 |

### 2.2 父子 policy 与 general-purpose 参数硬拒 —— 方案成立且技术路径真实可行

| 方案表述 | 核实结论 | 证据 |
|---|---|---|
| `create_deep_agent` 签名含 `middleware` | 成立 | `.venv/.../deepagents/graph.py:87` `middleware: Sequence[AgentMiddleware] = ()` |
| 主 middleware **不会自动继承**到子 Agent | 成立 | `deepagents/graph.py:253` 唯一继承点 `subagent_middleware.extend(spec.get("middleware", []))`；用户 middleware 只进主链（`graph.py:295` 附近 `deepagent_middleware.extend(middleware)`） |
| 默认 general-purpose 子代理恒在注册表内 | 成立 | `deepagents/graph.py:215-220` 固定 `gp_middleware` 栈 + `:264` `all_subagents = [general_purpose_spec, *processed_subagents]`；GP 栈**无法**经参数注入自定义 policy |
| 父层 `task` 参数运行前硬拒 `general-purpose` | **可行** | `deepagents/middleware/subagents.py:430-441`：内置 `task` 工具的 `subagent_type` 是普通 `str` 参数；不存在类型时工具自身报错，但 **GP 恰好存在**，故必须另设策略。`langchain/agents/middleware/types.py:649 wrap_tool_call` / `:731 awrap_tool_call` 存在，可在执行前机械裁决 → 方案 §3.1 的做法正确且比 addendum 的"显式声明残留面"更强 |
| 保留文件工具时只允许 StateBackend 虚拟数据、禁 `execute` | 成立 | 默认 backend 为 `StateBackend`（`deepagents/graph.py` 装配段），无 sandbox 时 `execute` 只返回错误；方案 §3.1 与 U1-02 均已写明 |

### 2.3 全局并发 —— 方案口径准确

- `services/commerce_worker.py:85` `max_workers: int = 2`、`:99` `ThreadPoolExecutor(max_workers=self.max_workers)`：**每实例**线程池，无跨实例限流参数 → 方案 §3.2 与 U1-01"不能用多实例 max_workers=2 冒充全局 2"**准确**。
- 现有 Worker **无 per-thread_id FIFO**（`submit` → `submit_created` + `_pool_submit`），同会话串行确属**新增**职责，落点应在新 adapter / 新 dispatcher，不改 worker 本体 → 方案与 addendum 校正 2 一致。

### 2.4 多轮条件与原图 `question_raw` 的关系 —— 方案成立

- `question_raw` 是既有图的**真实**入参名：`agent/commerce/graph.py:134 initial_state(question_raw, task_id)`、`:167 run_commerce_graph(question_raw, task_id, ...)`、`agent/commerce/graph_state.py:24 question_raw: str`（注释：原始问句）、`nodes.py:187 planner.plan_question(state["question_raw"])`。
- 方案 §3.2"把补齐后的 `resolved_question` 作为旧 Graph 实际 `question_raw` 传入，原话保存在父层"——**准确可执行**，且不动 planner/prompt 一字（符合冻结 179）。
- 既有图自带澄清降级（`services/commerce_tasks.py:10-11` 状态机含 `awaiting_clarification`），方案"缺条件就澄清、不静默猜"与之一致。

### 2.5 实际预算与 180 秒边界 —— 数值自洽，边界余量充足（口径缺口见 N2）

- 预算加总自洽：Supervisor 4 + knowledge 2 + research 2 + Commerce（2 子任务 × 2）= **12**，与"实际 chat 请求总 ≤12"一致；框架 tool call ≤12 亦有余量。
- 与已交付 M5 实测参数吻合：r4 每例 `model_identity.timeout_s=30.0, max_attempts=2`、正常例 `model_attempts=1 / llm_responses=1` → 与方案"read ≤30s""每 Commerce 子任务 2"一致。
- 180 秒余量充足：r4 run_manifest 每例 created→finished 实测 **M-01 10s / M-02 11s / M-03 6s / M-04 12s**（单次 Commerce 图全链墙钟），远低于 180s。

### 2.6 数字引用守恒 —— 方案口径足够严

- §3.3 要求 FactRef 绑定 `metric_id/filters/period/unit/value/source_field/child_task_id/report_sha`，并明确"**不是**'答案中的数字在某结果里出现过'就算通过"；U1-04 要求"验证具体字段关系，不能只判断某数字出现在结果里"，并要求真实 Report + 实际 search/KB 结果集成检查 + 针对性故障注入（换数/错引用/错口径/缺来源）。
- 零容忍项含"数字/引用篡改漏检"、"数据库失败不能用网页或模型猜数填补"、"混合请求部分失败须显示部分失败"。**达标**。
- 一处可加固：既有 validate 节点本身已执行"已批准 SQL 统计/报告与引用一致性检查"（同步文档 line 11），U1-04 的 FactRef 守卫应声明与既有 validate 的**职责边界**（不重复实现、不放宽），避免两套口径互相放行。

### 2.7 48 例门槛与"每能力实际成功" —— 算术与防掩盖机制达标

- 12+12+8+8+8 = **48**；正常 32（路由12+多轮12+跨能力证据8）**≥30/32**；治理 16（故障生命周期8+兼容逻辑隔离8）**16/16**；与 §6.3 给 B 的起草口径逐项一致。
- "每个能力至少一次真实端到端成功""混合请求与完成上下文跨重启必须真通过，不能靠总体分数掩盖某能力始终不可用" → **达标**。
- "模型不可用等失败仍计原分母""fixture 只证明对应机制，旧证据 SHA 复用不算本轮新 SQL/模型/搜索成功" → 与 r4 的 L-12 处理一致，**达标**。

### 2.8 DSH 调用命令 / 分工 / 逐项独立审批 —— 命令当前可执行，无循环门禁

- `ops/dsh/call.mjs` 真实支持并消费：`task_file`（覆写 `arguments.task`）、`receipt_file`（仅当 payload 含 `id`+`sessionId` 才落盘）、`output_fields`、`timeout_ms`（默认 180000）、`previous_approval_record`（`verdict !== 'pass'` 即拒发）。
- `U1-00_spawn_pro.json` / `stages.json` 实测**无 BOM**（首字节 123）；其 `task_file` 存在、`receipt_file` 目录存在；`node --check ops/dsh/call.mjs` 通过；`@modelcontextprotocol/sdk` 从 `createRequire` 锚点**实际解析成功**（`Client`、`StdioClientTransport` 均为 function）。
- 依赖在位：`node` v24.14.1；DSH hub `127.0.0.1:3080` **实测可达**；`python` = miniconda3 且**已装 zstandard**，`watch_session.py` 存在；`docs/implementation/runtime/`、`docs/implementation/runtime/u1_requests/`、`docs/implementation/reviews/` 均已存在（后者已有 D01…D0x、M5-00…07 先例，命名与 `U1_common_review.txt` 约定一致）。
- **无循环门禁**：U1-00 spawn 不带 `previous_approval_record`（首阶段，正确）；U1-01..07 的请求带上一阶段 review 路径，桥接脚本只做"基础 pass 检查"，方案 §6.2 明确"实际作者/审查者回合结束、身份独立、报告绑定与当前 SHA 门禁由 root 额外复核，不能仅信文件内一个 pass 字段" → **诚实且正确**。C 的审查任务文件由 root 在派发前生成（含 stage/作者 session/已结束 turn/报告 SHA/原始证据 SHA/本阶段门槛/旧 fail），方案未伪称未来文件已存在 ✓。
- 分工与独立性：root/实施A/支持B/审查C 四角色上限、B 仅写 Temp、A 为唯一生产写入者、C 不得代 A 改代码、"A/B/用例作者不能审批自身成果"、"C 审冻结产物时 A 停止写这些文件"、flash 不可用才切不同 pro 并携带负面发现 → **达标**。

---

## 3. 阻断发现（blocking）

### U1-PLAN-B1 —— 去重键 / 命名空间作用域未定义；与已交付 M5 语义冲突，两种读法必有一种直接违反 §7 零容忍

**位置**
- 方案 §3.2 第 1–2 句：「每conversation固定持久namespace。同题所有状态沿用已有去重语义，不能按turn改库/加nonce逃避失败或重做。」
- `技术文档/DSH执行任务/U1/U1-01_execute.txt` 任务段：「每conversation固定持久namespace，所有状态同题复用；失败/取消/重启中断同样不得换namespace重试。跨会话隔离…」
- `技术文档/DSH执行任务/U1/U1-03_execute.txt` 任务段：「旧任务只能与resolved_question匹配复用，不能把上轮旧数当新结果。」
- `技术文档/DSH执行任务/U1/stages.json` → U1-01.gate：「全局并发/FIFO/同题去重与隔离经实际调度验证」

**证据（定点只读）**
- `services/commerce_tasks.py:68-75`：`normalize_question` = `strip`；`norm_hash` = `sha256(normalize(question_raw))`。
- `services/commerce_tasks.py:95-114`：`commerce_tasks` 表**无 namespace / thread_id / conversation 列**；索引 `ix_tasks_norm_active(question_norm_hash, state)`。
- `services/commerce_tasks.py` `create_or_reuse` 第 3 步（约 `:186`）：`SELECT * FROM commerce_tasks WHERE question_norm_hash=? ORDER BY created_at_utc LIMIT 1` —— **任意状态**（含 failed / cancelled / interrupted）命中即复用，作用域是**整个 store**，与会话无关。
- `api/commerce_app.py:60-64`：已交付 8772 服务用**单一** `TaskStore(data/"commerce_tasks.sqlite")`，全服务一个 store —— 当前**不存在任何 per-conversation namespace**。
- `services/commerce_worker.py:85,99`：`CommerceWorker` 在**构造期**绑定 `self.tasks`，无法在同一 worker 内按会话切 store。
- `evaluation/commerce/round4/freeze_manifest.json`：`services/commerce_tasks.py` 与 `services/commerce_worker.py` **均在冻结 179 内**；方案 §2 禁止改这两个文件 ⇒ **无法靠改既有去重实现来消歧**。

**为什么阻断** —— 同一句话有两种互斥读法，落到代码上产生相反的隔离语义：
- **读法 A（共享一个 store，保留 M5 全局去重）**：两个会话用**同一规范化问句**会拿到**同一个 `task_id`、同一个 `report_sha`** → 直接违反 §7 行 8「同时开两会话 → 条件/报告不混用」、§3.2「跨会话逻辑隔离」，并命中 §7 零容忍项「跨会话逻辑污染」；治理 16 例中「兼容逻辑隔离 8」必失。
- **读法 B（每会话独立 store，符合 `feasibility.md` B.5「namespace=构造期选定 SQLite 路径」）**：同题复用只在**会话内**成立，M5 的全局去重作用域**不继承**；又因 worker 与 store 构造期绑定，必须每会话一个 worker 实例，再由新 dispatcher 的**进程级信号量**兜住全局 2（正是 `addendum.md` 校正 2 的选项 ①b）。此读法可实现，但方案正文**没有写出来**。
- 另：U1-03「旧任务只能与resolved_question匹配复用」在读法 B 下对 M5 遗留任务行不成立，在读法 A 下恰是跨会话串号来源；「旧任务」必须限定为"同一会话内先前 turn 的任务"。

**必须修订（具体到文件与句子）**
1. 方案 §3.2，把上引第 1–2 句替换为：
   > 「**去重键 = (conversation_namespace, normalize(resolved_question))**。namespace 在会话创建时固定为**该会话专属的持久任务存储**（沿用 `feasibility.md` B.5『namespace=构造期选定 SQLite 路径』模式），在整个会话生命周期内不变；**不得按 turn 换库或加 nonce**。因此 M5 现有『按 `question_norm_hash` 全局去重』的作用域**不适用于统一服务**：同题复用**只在同一 conversation 内**成立；跨会话同题必须各自新建任务、各自产生 `report_sha`，任何一方不得取用对方的 `task_id` / `result_ref`。同一会话内跨 turn 的复用判定沿用既有 `create_or_reuse` 三步语义（crid 回放 → 旧列 → 规范化问句）不变。」
2. `U1-01_execute.txt` 任务段追加：
   > 「实测并留证：(a) 两个 conversation 用同一规范化问句各得**不同** `task_id`、各自**不同** `report_sha`；(b) 同 conversation 重复提交同一 `resolved_question` 复用同一 `task_id` 且不产生新 SQL；(c) 若采用每会话独立 store，登记 store 路径与 M5 原库的关系（并存 / 只读 / 迁移）及 namespace 生命周期证据；(d) 进程级活跃业务执行计数在并发下始终 ≤2。」
3. `U1-03_execute.txt`：把「旧任务只能与resolved_question匹配复用」改为「**同一 conversation 内**先前的 turn 任务只能与本轮 `resolved_question` 匹配复用；不得跨 conversation 复用，也不得取用 M5 遗留任务行的结果」。
4. `stages.json` U1-01.gate 追加：「同题去重作用域=会话内；跨会话同题不复用（有实测）」。

**理由**：不改则 U1-01 门禁无法客观判定（读法 A 必被自己的隔离用例打回），B 起草的 8 例治理 oracle 也失去唯一真值定义；且最可能的实现（共享 store）会静默产生跨会话污染。

---

### U1-PLAN-B2 —— 48 例冻结件没有持久落盘与 SHA 锚点，U1-07 的「冻结用例不改」在本批不可核（伪造成交缺口）

**位置**
- 方案 §5 表 U1-00 行（「pro B独立拟48例；flash C核验」）与 U1-07 行；§7 末段（「用例/oracle在调prompt前冻结，开发集分开」）
- `stages.json` → U1-00.owner：仅 `agent/unified/contract*.py`、`docs/implementation/U1-00/`
- `U1-00_execute.txt`：「B独立起草48验收用例/oracle绑定在Temp，root复核后冻结，再调prompt」
- `U1-07_execute.txt`：「新增 evaluation/unified/ 实际runner/评分与原始输出（冻结用例不改）」

**证据**
- U1-00 的所有权清单**不含任何 evaluation/ 路径**；48 例唯一落点是 `Temp/u1_support/`（**当前不存在**，待 B 派发时创建），而 `ops/dsh/README.md` 明确"临时目录易失"。
- U1-02 起就要按冻结用例调 prompt（§7「在调prompt前冻结」），但 U1-02…U1-06 所有权清单里**没有任何一处**持有该冻结件的 SHA 锚。
- 到 U1-07 才出现 `evaluation/unified/`，而 U1-07.gate 只说"冻结用例不改"，**未说明冻结件的原始位置与冻结 SHA**。

**为什么阻断**：若冻结点只在 Temp，则 U1-02…U1-06 任一阶段都无法把"本轮跑的用例"绑定到"U1-00 冻结的那批用例"；U1-07 再把用例放进 `evaluation/unified/`，等于**允许在看到结果之后才确定用例文件位置与内容** —— 直接削弱 §7「不换题/nonce 挑最好轮」与「用例/oracle 在调 prompt 前冻结」的取证基础，也使 C 在中间五个阶段**无 SHA 可核**。这正是 `U1_common_review.txt` 禁止的"字面含 pass / 手写 dict"式批准的同类缺口。

**必须修订（具体到文件与句子）**
1. `stages.json` → U1-00.owner 追加 `evaluation/unified/cases/`（`cases.json`、`oracle`、`freeze_manifest.json`）；U1-00.gate 追加：「48 例已落到 `evaluation/unified/cases/` 并生成 `freeze_manifest.json`（含每例 SHA、冻结时刻、冻结责任方、正常 32 / 治理 16 的分母与阈值 30/32 与 16/16、正式集与开发集分离登记、每例覆盖的能力标注）」。
2. `U1-00_execute.txt` 任务段把「B独立起草48验收用例/oracle绑定在Temp，root复核后冻结，再调prompt」改为：「B 的草案写在 `Temp/u1_support/`；**root 复核后必须落盘到 `evaluation/unified/cases/` 并生成含 SHA 的 `freeze_manifest.json`**；此后任何阶段只读该 manifest，不得改写用例内容与阈值。」
3. `U1-07_execute.txt` 交付段补：「交付时逐例回填与 `freeze_manifest.json` 的用例 SHA 比对，证明本轮 48 例与 U1-00 冻结件逐字节一致。」
4. 方案 §7 末段补：「冻结锚点 = `evaluation/unified/cases/freeze_manifest.json`；U1-02…U1-07 的执行报告必须回填该锚点的 SHA 比对。」

**理由**：这是"冻结"从声明变成可核事实的最小成本改动；也是 48 例门槛与"不换题"能被独立审查者证伪的前提。

---

## 4. 非阻断发现（non-blocking）

| ID | 发现 | 位置 / 证据 | 建议 |
|---|---|---|---|
| **N1** | §6.1 的"参数摘要"与 `U1-00_spawn_pro.json` 不一致：方案写 `"cwd": "E:/python/code/MultiAgent"` 且**省略** `output_fields`；文件实为 `"cwd": "E:\\python\\code\\MultiAgent"` 且含 `output_fields`（id,sessionId,tier,model,provider,status,error）。两种 cwd 在 Windows 下都可用，**不阻断执行**，但照抄摘要会漏 output_fields，导致 §6.1 的"保存 job/session/tier/provider/model/status"落不到 `receipt_file` | 方案 §6.1 vs `U1-00_spawn_pro.json` | §6.1 直接贴该文件**逐字**内容，或注明"摘要省略 `output_fields`，实际以文件为准" |
| **N2** | 预算的**计入边界**未写明：`services/commerce_model.py` 走 `m4_llm_client`（r4 实测 `timeout_s=30.0, max_attempts=2`），与统一层 Supervisor 的 BaseChatModel 是两条独立 HTTP 路径。若 CommerceModel 的尝试不扣共享计数，"实际 chat 请求总 ≤12"会被系统性低估（典型 12+N）；且 L-12 式失败下单个 Commerce 子任务就可能吃满其 2 次配额 | 方案 §3.4；U1-02；`services/commerce_model.py`；r4 `run_manifest.json` `model_identity`/`counters` | U1-02 增写：「共享计数在**真正发起 HTTP 前**扣减；统一层与既有 commerce 栈的模型调用**都**从同一进程级计数器扣；扣减点、计数口径（尝试 vs 响应）、失败计入规则写进 contract」，验收证据给出"统一层计数 = 实际发出请求数"对照 |
| **N3** | "全局并发 ≤2"只写了"**单进程**"，未绑定部署形态。进程级信号量只约束一个进程；若 U1-05 统一服务以 uvicorn 多 worker 启动，实际并发 = 2×N —— 正是方案 §3.2 自己点名的失败形态 | 方案 §3.2；U1-05；`services/commerce_worker.py:99` | U1-05 增写「统一服务必须**单进程**启动（单 worker），启动器与交付文档写明；若将来多进程化，全局上限改为存储层租约，不得依赖进程内存计数」，U1-05/U1-07 证据给出进程数 + 活跃计数日志 |
| **N4** | §3.4 的"回合 180s 截止"与 §7 用户可见效果表之间缺少"**回合已截止但已提交 child 仍在跑**"这一态的显式用户表达。实测单次 Commerce 图 6–12s，180s 余量充足，故非可行性问题，而是**表达缺口**（方案已声明截止是协作取消、不能强停远端在途请求） | 方案 §3.4 / §7；r4 `run_manifest.json` created→finished（M-01 10s、M-02 11s、M-03 6s、M-04 12s） | §7 增一行该用户态；U1-07 统计每 turn 实测时延分布以锚定 180s 常量 |
| **N5** | 48 例里"每能力至少一次真实端到端成功"没有**强制占位**要求（§7 有原则，冻结件无占位） | 方案 §7；`stages.json` U1-00 | `freeze_manifest.json` 逐例标注能力归属，并至少各保留 1 例 commerce / knowledge / research 端到端成功例 + 1 例"该能力失败但不得报整体成功"治理例，防止 30/32 容差掩盖某能力整体不可用 |
| **N6** | §6.4 的 `watch_session.py` 依赖 `C:\Users\Administrator\.dsh\storages\session_projcache\sessions\<sid>.json`，脚本内**无存在性检查**：会话刚 spawn、缓存未落盘时会直接 FileNotFoundError。脚本本身存在、PATH 上的 `python` 已装 `zstandard`（已核），故只是边界健壮性问题 | 方案 §6.4；`watch_session.py` 第 8–9 行 | §6.4 注明"缓存未落盘视为无 turnBoundary，**不得据此判失败**"，并把 §6.1/§6.2 的 `receipt_file` + `dsh_worker_result` 作为主路径 |
| **N7** | 最终推荐入口端口未固定：实测 **8773 已被占用**（LISTENING，pid 34780；8772 pid 6624）。方案 §2/§5 已写"暂定 8773，U1-00 实查占用后绑定"，方向正确，但 U1-00/U1-05/U1-07 之间无固定记录载体 | 方案 §2、§5；实测端口 | U1-00 交付物固定"端口实查记录（时间、端口、占用进程名、选定新端口）"，避免后续阶段端口漂移 |

---

## 5. 对用户所需五项的逐项判定

| 用户所需 | 判定 | 依据 |
|---|---|---|
| **DSH 调用命令** | **达标**（N1/N6 为可加固项） | §6.1/§6.2/§6.4 命令与 `ops/dsh/call.mjs` 实际契约匹配；node/hub/python/依赖/目录/JSON 编码均已实查可执行；未发现无法执行的命令 |
| **分工** | **达标** | §4 四角色上限、唯一写入者、只读支持、审查独立、flash 不可用降级与负面发现继承、失败由原审查者复审 —— 与 `m5_status.json` 记载的 M5 实际做法一致 |
| **做什么** | **达标**（B1 需定点澄清后更清晰） | §1–§3 的现状差异、实现方式、编排三问题（权限/多轮/数字与背景）与 §5 八阶段职责划分；B1 澄清去重作用域后即可执行 |
| **效果** | **达标**（N4 需补一行用户态） | §7 场景表与 §5 放行要求给出可验证效果与证明方式；"每能力至少一次真实端到端成功"防掩盖 |
| **逐项独立审批** | **达标** | §5「执行→停写并结束回合→独立审批→root 核 CLOSED 与当前 SHA→下一阶段」+ `U1_common_review.txt` 的字段/证据/不可自批/负面发现不删/同一上下文复审；桥接脚本只做基础 pass 检查且方案已声明 root 额外复核 —— **无循环门禁、无伪造完成通道** |

---

## 6. 指纹（本次实算 SHA256）

| 文件 | SHA256 | bytes |
|---|---|---|
| 技术文档/CommerceAgent_U1_统一主Agent与多轮编排推进方案_V1.0.md | `59b5c6f5ac19df11d5fff0ba45d4fe183b3cb068c079f4e8d808d1ba0f70c056` | 18544 |
| 技术文档/DSH执行任务/U1/stages.json | `67049e178077b082ca93977b1175d1a26e2ff21782fe3a9775dba9f6b9b5c430` | 4355 |
| 技术文档/DSH执行任务/U1/U1_common_review.txt | `8fada8198df25981e68317e0d2b0038e6b21f67c0fc7a4e2b54e1d22c00c6813` | 1761 |
| 技术文档/DSH执行任务/U1/U1-00_execute.txt | `27c0618b96e353eb6b23c1d7be8f4cdab0ea7345ccee90ff4a2fcf87917da404` | 2937 |
| 技术文档/DSH执行任务/U1/U1-00_spawn_pro.json | `256a05a165335c4993cc675388777ef9bd9db11caf984c8e4fc45b01c4e5971b` | 503 |
| 技术文档/DSH执行任务/U1/U1-01_execute.txt | `4f8f952e0f79b62f2c69b83318217bafdedffe56f795f85f7fa125a69c89052e` | 2977 |
| 技术文档/DSH执行任务/U1/U1-02_execute.txt | `ef70564aec8997b571b37c5d012f1e61da97bd605c26ca378e93347b268d0a89` | 3537 |
| 技术文档/DSH执行任务/U1/U1-03_execute.txt | `4e87c6ce6f0945e091d9440a6ffcdc36407e02cc43fa3735d88c57a5aaa9e6f4` | 2916 |
| 技术文档/DSH执行任务/U1/U1-04_execute.txt | `b585d89b29a4e3ba2d98b16117e0b675965770ba376f856d102e801224040997` | 2883 |
| 技术文档/DSH执行任务/U1/U1-05_execute.txt | `5ad37d6ccf4753dfde77a91033695e066fa6f0c21336a5f763cc12018ccaaa2e` | 2834 |
| 技术文档/DSH执行任务/U1/U1-06_execute.txt | `b0969c7c2d04f603c8873771cab70983e17ffd177ecff7e82971d97653f477b4` | 2747 |
| 技术文档/DSH执行任务/U1/U1-07_execute.txt | `5245e9a49d6aba02ffa870c59498daa669e795c0f3d96bc65b37b81bd2c2f15a` | 3351 |
| ops/dsh/call.mjs | `098489113133f0873e6079e2fb016ab246eaef7d286198bf1b47c7fbb2753521` | 2741 |
| ops/dsh/README.md | `c31557f5653b610863c09c182d8ac78c9cacbeb18e7006e0324e994221454bf4` | 2428 |
| Temp/u1_unified_plan_feasibility/audit/feasibility.md | `7ce3e6faad7ad668f40e95b5c863c45366a30c24b2216e175e58fae878a72dff` | 6570 |
| Temp/u1_unified_plan_feasibility/audit/addendum.md | `ad7bd0b9eed7d707751e48fa1635dc0fea9f9e6fb7f2d8ded443a0f2322646c6` | 4699 |
| services/commerce_tasks.py | `8b1c326e47b6e9e6d50bc59d26b8a2858eae1b1516d794fd6efd8e4e2a300aaf` | 17075 |
| services/commerce_worker.py | `7fcc463ecdf9d43dd6294dc0cef6e6ca8c6619986bc2d07ebfbb7ba36de854a1` | 13644 |
| services/commerce_model.py | `24b5dd73d57b3cd2d033cb0adf3db0681607510dc122228e8dab180be92dd43e` | 8872 |
| services/m4_llm_client.py | `f259eb13335950bb291758a257d65ed312abdd8d092d4e414d006eabf14e4b51` | 15101 |
| api/commerce_app.py | `c716ef6b64300f975354ef8ab99e5dca173e0093409198ba7a92a5cab8204ec3` | 5230 |
| api/server.py | `7e2167aaa6f32f3620b5780750339a1e23472e1712cf05139f6c8bcc79da6a3b` | 10025 |
| agent/main_agent.py | `4dd3003d2dfb02e5c9cf28ccae77531950c6e4b55576abcc76a717e4ffdbfdb4` | 10101 |
| agent/llm.py | `6cc9523cb883f7a5abafb10a0dbf12d72ffd77ec27cf727066ae5108187303fa` | 823 |
| agent/commerce/graph.py | `6565899fe6191786395d00ae6c46b5f50dd4f97104d536570cd3d18d7156305d` | 17965 |
| docs/implementation/runtime/m5_status.json | `aad7ea04ef6180060e405527a3a64147108ce0a40d26b05fc6efc837b260a40b` | 31839 |
| evaluation/commerce/round4/freeze_manifest.json | `b2eb80f3a654aaddf4e29f2fe326905439aa5fb44f8d2a05e2ba25a849be96f3` | 34201 |
| .venv/Lib/site-packages/deepagents/graph.py | `9491b3a8b9393c98a153776cc764b6e2be53a1b7a1dce15e742c4ab2a2bafc1b` | 14508 |
| .venv/Lib/site-packages/deepagents/middleware/subagents.py | `cb0ba531414830e4a333899432c12a488f3fc879c7f13c804b5e1a9e848ed237` | 32531 |
| .venv/Lib/site-packages/langchain/agents/middleware/types.py | `5d7626c39879687b6e23ace7693f4e64a9cffe4256960bd2ac986b61f24e1985` | 72083 |

---

## 7. 局限与未知（未核写 unknown）

1. **本审查不是** U1 八阶段的实施或通过结论；U1 进度仍为 0/8。方案 §5 的八个编号是施工阶段，不是八个产品 Agent。
2. 本轮**未运行** §6.1/§6.2/§6.4 的任何派发命令（只做只读依赖与契约核对）。因此 §6 的**真实** job/session/tier/status 未核；若 root 修改方案后派发，失败回执应按 §4 规则处理。
3. 未核 **flash 此刻的额度可用性**（m5_status.json 记载 M5-00/01/03/04/05/06 各阶段 flash 曾 `quota_exhausted`，M5-02/07 成功）—— 本会话 tier=flash 已被真实收据确认，但后续阶段额度仍可能波动。
4. 未核 `Temp/u1_support/` 的 48 例草案（**当前不存在**），故 B2 只能就"落盘与锚定机制缺失"判定，不能就"用例质量"判定。
5. 未核 8773 占用进程的**业务身份**（仅确认端口 LISTENING 与 pid），未对其做任何操作。
6. 未重跑 M5 任何旧测试/评测；M5 与 r4 成绩均为**核对既有台账与产物**（见 §2.1），不主张本轮重测。
7. 未核既有 validate 节点引用一致性检查与 U1-04 新 FactRef 守卫的职责重叠细节（§2.6 加固建议属未实测建议）。
8. 本轮**未输出**任何 env 值、密钥、私有思维链；仅读取 DSH **公开**元数据（派发收据 tier/model/provider、公开 turnBoundary、公开会话标题）与公开源码/产物。

---

## 8. 放行条件（给 root）

1. 按 **B1**（4 处定点修订：方案 §3.2、U1-01_execute.txt、U1-03_execute.txt、stages.json U1-01.gate）与 **B2**（4 处定点修订：stages.json U1-00.owner/gate、U1-00_execute.txt、U1-07_execute.txt、方案 §7）修改原文；**N1–N7** 建议在同一轮一并吸收（其中 N1/N2/N3 建议在 U1-02/U1-05 派发前落地）。
2. 修改后**回到本审查上下文**（同一 `session-c9f00221-a892-4dc0-9c4c-2a682e7aa76b`）由本审查者**复审**；本 fail 记录保留不删，不得删除或以新 review 覆盖。
3. 复审只需复核 B1/B2 修订点与新引入的 SHA/端口/部署约束，无需重跑本轮已核事实。
4. 复审 pass 后方可按 §6.1 派发 U1-00；**本审查不构成 U1-00 的放行**。

**独立审查者 C · `session-c9f00221-a892-4dc0-9c4c-2a682e7aa76b` · turn 1 · 结束回合**