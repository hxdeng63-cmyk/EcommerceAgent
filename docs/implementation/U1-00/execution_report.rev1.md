# U1-00 执行报告（实施者 A）—— 契约、工具探针与验收基线

- 执行者：实施 A（原生 DSH-pro，唯一生产代码写入者）
- 会话：`session-68b51077-d8a0-4481-8e25-6f7715e7ea3e`（派发回执 `runtime/U1-00_pro_dispatch.json`，job `hub-33-mxbvbfo1`）；本报告写于该会话第 1 实际执行回合内；公开 turnBoundary 由 root 复核
- 写入停止时刻：2026-12-06T22:02:49+08:00（此后停写，结束回合等待独立审批）
- 性质：A 交付声明，**非独立审批**；`ready_for_review = false`（见 §7）

结构化数据见同目录 [execution_report.json](execution_report.json)；职责分列与预算接缝见 [ownership_and_budget_seams.md](ownership_and_budget_seams.md)。

## 1. 交付物（全部为新增；旧件零改动）

| 文件 | SHA256（前12） | 内容 |
|---|---|---|
| [agent/unified/contract.py](../../agent/unified/contract.py) | `6678f19c310c` | U1 核心契约：五类 ID、六实体（Conversation/Turn/CapabilityCall/FactRef/Response/Event）、三状态机、namespace/去重/并发/超时/预算/许可观测/错误码区分（commerce_u1/contract@1） |
| [agent/unified/contract_legacy_compat.py](../../agent/unified/contract_legacy_compat.py) | `abf325e8ba00` | 旧 `/api/task`+WebSocket 实读契约冻结（兼容范围+越界清单） |
| agent/unified/__init__.py | `624f054cd621` | 包出口 |
| [selected_binding.json](selected_binding.json) | `a8a6c578a104` | 端口绑定：8772(python/6624)、8773(node/34780) 占用未动；选定 **8774**；单进程单 worker 形态 |
| [ownership_and_budget_seams.md](ownership_and_budget_seams.md) | `cebccdba0617` | 逐阶段文件所有权（R2-N5 四列）+ 预算计数接缝 + 发起前拦截判定 |
| probes/（4 脚本 + 6 证据） | 见 json 报告 | P0/P1-P5/P6-P10/P11 探针与原始证据 |

冻结件核验：旧5dirty+main_agent.py 六件、源179（round4 manifest `b2eb80f3…`）、8阶段审批指纹（m5_status 16 件）、U1 方案/任务包锚——**写入前后双次实核 205 项零漂移**（P0 exit 0）；冻结验证器 `validate_round4.py` 只读复跑 **1795 checks exit 0**。

## 2. 契约要点（U1-05 起按此执行）

- **五类 ID**：`conv_`/`turn_`(32hex)、`ut_`/`ct_`(16hex，与 commerce_tasks 同构)、`cap_`(32hex)；格式校验即路径安全锚（P8/P11 实测拒绝注入）。
- **namespace**：`output/unified/conversations/<conversation_id>/_system/{commerce_tasks,commerce_events}.sqlite`，构造期定死、重启不变；AtomicStore 成对绑定（R2-N1）。
- **去重**：`(conversation_namespace, normalize(resolved_question))`，仅同会话；跨会话同题各自新建（P8 实测互不可见）；不按 turn 换 namespace/nonce。
- **预算**（§3.4 全量冻结）：Commerce<=2 / knowledge<=1 / research<=1；工具<=12；chat<=12（supervisor4/knowledge2/research2/commerce 每子任务2）；`TurnBudget` 每 turn 单一共享、进程内注册、RLock、**发起前预扣**+台账。
- **超时/并发**：connect=5.0s / read=30.0s / 回合 180s / 全局 Graph 并发 2 / 单进程单 worker。
- **许可观测**（R2-N3）：runner 真实退出 ∧ TaskStore 持久终态才释放；仅 cancel 标志不释放；未启动提交异常走独立安全释放（P10 实测）。
- **错误码**（R2-N4）：`MODEL_UNAVAILABLE`（真实失败保留原因）≠ `BUDGET_EXHAUSTED`（发起前阻止）；失败不重标成功（P9 实测）。
- **兼容边界**：`{query, thread_id?}`→`{status:"started", thread_id}` 即时回执 + fire-and-forget；WS pong + `monitor_event` 五键信封、五事件类型；`/api/upload`、`/api/download`、`/api/files`、旧静态挂载明确越界。

## 3. 真实框架机制结论（fixture 模型/工具，框架代码全真实）

| 探针 | 结论 | 证据 |
|---|---|---|
| P1 create_deep_agent | 默认工具（write_todos/ls/read_file/write_file/edit_file/glob/grep/task）随框架自动挂载——仅传 `tools=[...]` 不能声称删除默认工具（模型实际绑定清点） | deepagents_mechanics_result.json |
| P2 bind_tools | 最小 BaseChatModel 默认 `NotImplementedError`；`CommerceModel` 非 BaseChatModel 且无 bind_tools——**不能直接当 Supervisor 模型**（机械证实） | 同上 |
| P3 中间件继承 | 父 middleware 只进父栈、子 spec.middleware 只进子栈，父标记零泄漏——父子必须各自挂 ToolPolicy | 同上 |
| P4 GP 硬拒 | 注册表常驻 GP（graph.py L196-264）；ToolPolicyMiddleware 在 handler 前拦截 GP/越权 execute，结构化 POLICY_REJECTED；金丝证 GP 零执行 | 同上 |
| P5 同步/异步 | `.invoke()` 与 `.ainvoke()` 双路径均机械拒绝 | 同上 |
| P6 预算接缝 | 两 chat 路径扣同一 TurnBudget；耗尽在传输前拒绝（transport 计数不增） | seams_probe_result.json |
| P7 v3 接缝 | `build_v3_planner(model=…)` 真实注入生效（policy_v3 自检过，离线产出契约合法哨兵 plan）；`production_runner_v3(planner=…)` 源级四项核验在场（业务链未执行） | 同上 |
| P8 namespace 隔离 | 真实 TaskStore/EventStore/AtomicStore：同库 dedup、跨库隔离、终态+事件单事务配对 | 同上 |
| P9 传输边界 | 自持 httpx(trust_env=False, 5/30s)：先扣账后 HTTP；probe 级真实 ReadTimeout→MODEL_UNAVAILABLE 不重标成功；无全局 monkeypatch | 同上 |
| P10 许可观测 | 双条件释放、异常安全释放、终态不可倒退（真实存储拒绝倒退） | 同上 |
| P11 契约自检 | 26 项机械校验全过 | contract_selfcheck_result.json |

版本快照（零升级）：deepagents 0.4.3 / langgraph 1.0.9 / langchain 1.2.10 / langchain-core 1.2.14 / httpx 0.28.1 / pydantic 2.12.5 / fastapi 0.129.2 / uvicorn 0.41.0。

## 4. 命令与退出码（全量在 json 报告 commands 节）

核心命令均 `.venv\Scripts\python.exe -X utf8 …`：P0（0）、冻结验证器复跑（0）、P1-P5（迭代 1→1→0：ImportError 修正；400 字符截断假阴性改全量捕获）、P6-P10（迭代 1→1→0：占位行 AttributeError；P10 缺建 EventStore+测试计数逻辑修正）、P11（0）、端口实查（0）、`git status`（环境配置缺失 exit 1，非本批产物）。中间失败逐条见 json 报告 failures_and_repairs。

## 5. 真实/fixture/历史复用分类

- **真实**：指纹实算、冻结验证器复跑、create_deep_agent/AgentMiddleware 拦截链、commerce_tasks 常量比对、build_v3_planner→CommercePlanner→契约闸、TaskStore/EventStore/AtomicStore 行为、httpx 真实超时、端口实查、旧源实读契约。
- **fixture**：ScriptedModel/BareModel/fixture_echo、TurnBudget 模拟调用方、FixturePlannerModel（静态 draft）、临时目录会话、127.0.0.1 回环 HTTP 服务器、PermitLedger。
- **历史复用**：M5 绑定指纹引用、U1 pre-dispatch snapshot、冻结 validate_round4 只读复跑、M5 TaskStore/Worker 等类零修改复用。
- **未调用**：业务 LLM / SQL / RAG / 外网 / Supervisor 生产链路 / production_runner_v3 业务执行。

## 6. 约束遵守

未 git commit/push；未清数据；未重启旧服务；未升级依赖；未改全局模型配置；未读/输出密钥与思维链；未写 runtime/（root 台账面）；未派 subagent；未回滚他人修改；未执行业务链。

## 7. 未完成 / 待决（如实）

1. **awaiting_root_case_adoption**：48 例与判定规则冻结 = root 采用落盘 `evaluation/unified/cases/` + `runtime/U1_case_freeze_adoption.json`，当前不存在（Test-Path=False 实查）。B 草案已在 `Temp/u1_support/` 完备（B 自报 ready_for_root_adoption=true，A 仅记录其文件 SHA，**不背书、不当作独立审批**）。root 采用后由 A 续接回填真实 SHA 与文件/逐例比对。
2. **C 独立审批未发生**：无 `reviews/U1-00_review.json`。
3. `production_runner_v3(planner=…)` 仅源级接缝核验（U1-00 不做业务链执行）；真实链路属 U1-01+。
4. 本报告 **ready_for_review=false**，阻断项即第 1 条；其余验收门槛分项见 json 报告 acceptance_gate_status（契约完整/指纹无漂移/GP 机械拒绝/兼容边界/端口绑定均 pass）。

## 8. 下一步（root 裁量，A 本回合不推进）

root 复核本回合结束与当前 SHA → 采用正式 48 例 → 通知 A 续接 SHA 绑定回填 → 另会话 C 审批 U1-00 → 通过后按 U1-01 任务文件另行派发。
