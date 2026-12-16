# U1-00 逐阶段文件所有权与预算计数接缝（A 交付；所有权：docs/implementation/U1-00/）

阶段：U1-00（契约、工具探针与验收基线）。本文为 U1-00 执行报告的组成部分（R2-N5 职责分列）。
性质：实施者 A 的交付声明，非独立审批。

> **rev2（第2执行回合，2026-12-06）**：按 C 预审 U1-00-PRE-B1 与 root
> ROOT-U1-00-CLARIFY-PERMIT 澄清令修订预算接缝与许可观测（§2/§5 为 rev2 内容）；
> rev1 全部 17 文件字节已由 root 封存于
> `docs/implementation/runtime/u1_source_revisions/U1-00/technical_pre_review_turn1/`。

## 1. 逐阶段文件所有权

| 阶段 | A（唯一生产代码写入者） | root（采用/放行） | B（仅支持草案） | C（独立审批） |
|---|---|---|---|---|
| U1-00 | `agent/unified/contract*.py`、`docs/implementation/U1-00/`（probes/evidence/selected_binding/报告） | 采用正式48例落 `evaluation/unified/cases/` + `runtime/U1_case_freeze_adoption.json`；复核 executor 回合结束与当前 SHA | `Temp/u1_support/`（48例/oracle 草案；冻结前按最终契约 SHA 定点修订中） | `reviews/U1-00_review.json/.md`（未发生；pre-review-1 已 conditional_pass+1 blocking） |
| U1-01 | `agent/unified/bridge*.py`、dispatcher/permit 新模块、`docs/implementation/U1-01/` | 阶段放行、CLOSED 核验 | 故障清单支持（Temp） | 同上模式 |
| U1-02 | Supervisor/三能力/预算接线（新模块）、`docs/implementation/U1-02/` | 同上 | — | 同上 |
| U1-03 | 条件继承/澄清/持久化新模块、`docs/implementation/U1-03/` | 同上 | — | 同上 |
| U1-04 | 数字/引用守卫新模块、`docs/implementation/U1-04/` | 同上 | — | 同上 |
| U1-05 | 统一 API/WS 兼容新模块、启动器、`docs/implementation/U1-05/`（按 selected_binding.json SHA 绑定） | 同上 | — | 同上 |
| U1-06 | 统一页面前端新文件、`docs/implementation/U1-06/` | 同上 | — | 同上 |
| U1-07 | 48例执行、启动交付、`docs/implementation/U1-07/` | 封账、默认入口声明 | — | 终审 |

不可改件（全阶段有效）：旧5dirty（agent/llm.py、api/server.py、prompt/prompts.yml、
tools/db_tools.py、tools/ragflow_tools.py）+ agent/main_agent.py + 冻结179（源 manifest
=evaluation/commerce/round4/freeze_manifest.json，SHA=b2eb80f3…）+ 既有8阶段审批绑定件
+ 原V1技术方案 + 全局模型/依赖/密钥配置 + 共享 Doris/RAGFlow + 旧服务8772。
rev1 P0 探针曾三次实核 205 项零漂移；rev2 收口前再跑一次留证（见 rev2 报告）。

## 2. 预算计数接缝（rev2；谁在哪扣账；全部为发起前原子预扣）

统一预算对象：`agent/unified/contract.TurnBudget`（每 turn 单一共享、进程内注册
`TurnBudget.register/for_turn`、RLock 跨线程安全、台账逐笔落 `ledger`）。
**权威性（U1-00-PRE-B1）：TurnBudget 是 per-role/per-child/chat 总额预算的唯一权威实现；
U1-02 生产接线必须复用本实现，禁止另建平行第二套预算/截止实现（含 C-N6 的 180s 截止）。**

角色分桶（`CHAT_BUDGET_BY_ROLE` + `COMMERCE_CHILDREN_PER_TURN=2`）：

| 角色/桶 | 上限 | 分桶键 |
|---|---|---|
| supervisor | 4 | `supervisor` |
| business_knowledge | 2 | `business_knowledge` |
| web_research | 2 | `web_research` |
| commerce_analysis（每子任务） | 2 | `commerce_analysis:<真实child_task_id>`（ct_+16hex；nonce/换名被 ID 正则拒绝） |
| Commerce 子任务登记数 | 2/turn | 首次扣账即登记或 `register_commerce_child` 预登记 |
| 全 turn chat 总额 | 12 | —— |

`charge_chat(key, *, child_task_id=None, n=1)` 同锁原子顺序：①查分桶余量 → ②查全 turn
余量 → ③（commerce）子任务登记校验 → ④扣账+台账。任何拒绝零副作用（余额/分桶/台账不变、
不触发传输）。未知 role / commerce 缺 child_task_id / ID 格式非法 → ValueError（不创建
无限桶）；分桶超限 / 第 3 个子任务 / 总额不足 → `BudgetExhausted`（对应
CapabilityCallState.REJECTED_BUDGET）。失败已扣不退（无退款 API）。

| 接缝位置 | 调用 | 时机判定 |
|---|---|---|
| Supervisor/BaseChatModel 适配层（U1-02 生产接线） | `charge_chat("supervisor")` | 每次 chat HTTP 发起前 |
| knowledge / research 能力模型路径（U1-02） | `charge_chat("business_knowledge"/"web_research")` | 同上 |
| Commerce 注入适配（经 build_v3_planner(model=…) 注入的新有界模型） | `charge_chat("commerce_analysis", child_task_id=<真实id>)` | Planner draft/repair 每次传输前（P7 已证接缝存在；单子任务<=2 受桶约束） |
| 工具调用（ToolPolicy/框架工具） | `charge_tool_call(<tool>)` | 工具执行前（P4 已证 wrap_tool_call 在 handler 前拦截） |
| 能力分派（新 Dispatcher → worker.submit） | `charge_capability_submit(<capability>)` | submit 前拒绝超配额 |

**发起前拦截（非结果后统计）的机械证据（rev2 重跑，71 checks 全过）**：
- P6：真实角色分布 4+2+2+2+2=12；第5次 supervisor 在全局尚有余额 8 时因分桶被拒；
  两个真实子任务各2、各第3被拒；第3个不同子任务被拒；24 线程竞争恰 4 过；
  拒绝零副作用；未知 role/缺 child/nonce 变体 4/4 显式拒绝；无退款 API；
- P7：planner 侧扣 `commerce_analysis:<child_task_id>` 复合桶（真实接缝）；
- P9：成功=先扣账后 HTTP；probe 级真实 ReadTimeout→MODEL_UNAVAILABLE 不重标成功、
  预算按发起前口径已扣；无全局 monkeypatch。
- rev1 旧口径（同 key 连调 12）已废弃：原因=PRE-B1（角色上限不可强制）；rev1 证据
  `seams_probe_result.json` 原样保留未覆盖，rev2 断言在 `seams_probe_result.rev2.json`。

## 3. R2-N1..N5 在 U1-00 的落实点

| id | 落实 |
|---|---|
| R2-N1 | 契约固定每会话 `_system` 下 tasks+events 两库成对；P8 实测同库 dedup/跨库隔离/AtomicStore 配对 |
| R2-N2 | P9：自持传输边界（connect=5.0/read=30.0、trust_env=False）+ 无全局 monkeypatch；旧 CommerceModel/m4_llm_client 零改动 |
| R2-N3 | rev2 细化：`PermitReleaseRule` 执行收口 predicate（runner 真实退出 ∧ 持久状态∈EXECUTION_SETTLED=四终态∪awaiting_clarification）；单一权威观测点=持久行状态∧runner收口信号；P12 真实冻结 Worker 生命周期 counterexample（rev1 规则 False）+修复后正负证据 |
| R2-N4 | 契约错误码区分 + P9 失败不重标成功机制演示；U1-02 生产区分按本契约执行 |
| R2-N5 | 本文件与执行报告职责四列分列；根门禁未放宽（48例冻结未完成 → ready_for_review=false） |

## 4. 兼容边界（U1-05 依此执行）

`agent/unified/contract_legacy_compat.py` 冻结旧 `/api/task`（query/thread_id、
`{status:"started", thread_id}` 即时回执、fire-and-forget）与 `/ws/{thread_id}`
（pong 应答 + monitor_event 五键信封、五事件类型）的实读契约；`/api/upload`、
`/api/download`、`/api/files` 与旧静态挂载明确不在本批兼容范围。

## 5. 许可观测与 turn FIFO（rev2；ROOT-U1-00-CLARIFY-PERMIT）

- **单一权威 predicate**：`PermitReleaseRule.may_release(task_state, runner_exited)
  = runner_exited ∧ task_state ∈ EXECUTION_SETTLED`；观测点=持久 TaskStore 行状态
  （store 实读）∧ runner 真实收口信号（future/线程收口）；事件/限频状态仅兜底，
  不得单独作为释放依据。
- **逻辑终态 vs 执行收口**：TERMINAL 四状态与状态机不变；awaiting_clarification
  不是逻辑终态（仍可 cancelled/interrupted），但 runner 退出后属执行收口、许可必须
  释放。不自动取消/不改写悬挂状态（P12-D 实测状态原样保留、非终态如实）。
- **turn FIFO 只针对活跃执行**：`TurnFifoRule.is_execution_active = runner未收口 ∧
  state∈{queued,running,awaiting_clarification}`；澄清挂起（已收口）不持执行许可/
  FIFO 槽，`may_admit_next_reply=True`——下一条用户补充可进入，不锁死会话。
- **P12 真实 Worker 生命周期证据**（[worker_lifecycle_permit_result.json](probes/evidence/worker_lifecycle_permit_result.json)）：
  counterexample（加载 root 封存 rev1 契约实测 awaiting+已退出=False）→ 修复后 True；
  awaiting+未退出（真实观察者路径置挂起、runner 阻塞收尾）不释放；queued/running/
  cancelled+未退出拒绝；cancelled+退出释放；挂起不改写+容量承接下一提交。
  真实调度/补充追问端到端归 U1-01/U1-03（本阶段 fixture 边界明确标注）。

## 6. C 预审非阻断结转（U1-00-PRE-N1..N6 → 未来强制阶段）

| id | 结转要求 | 承接阶段 |
|---|---|---|
| N1 | ToolPolicyMiddleware 提升为 `agent/unified/tool_policy.py` 生产类，对生产类重跑同一组断言（sync+async、GP 金丝、父子隔离） | U1-02 |
| N2 | 子层『拒绝再次 task 扩散』断言须进 U1-02 用例（生产实现上留证据） | U1-02 |
| N3 | 显式传 backend=StateBackend（或等价断言）并证明虚拟文件工具不落盘 | U1-02 |
| N4 | 以真实 build_v3_planner(model=…)/production_runner_v3(planner=…) 与生产有界传输执行；断言 connect<=5/read<=30 自持、无全局 monkeypatch、失败记 MODEL_UNAVAILABLE 且预算已扣 | U1-02 |
| N5 | TaskStore.create_or_reuse 为去重唯一权威判定；契约 conversation_dedup_key 仅作辅助索引（防『契约说新键、存储说复用』） | U1-01 |
| N6 | 180s 回合截止复用同一 TurnBudget/预算实现（含 deadline 判定原语），禁止第二套实现 | U1-02 |
