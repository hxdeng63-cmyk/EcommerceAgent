# U1-05 执行报告：统一 API 与旧任务协议兼容

- 阶段：`U1-05`　`ready_for_review: true`
- 权威验收证据：`probes/evidence/api_e2e_20261209T231342.json`（20/20 全通过，exit 0）
- 结构化报告：[execution_report.json](execution_report.json)（字段级事实以它为单一权威）
- 日期：2026-12-09（本地）；报告生成 UTC 2026-12-09T15:20:00Z

## 1. 所有权与改动面

本阶段新增所有权（4 个生产文件 + `docs/implementation/U1-05/`），其余一律未动：

| 文件 | SHA256 | 状态 |
|---|---|---|
| `services/unified_runtime.py` | `d316461427fb74bf03dc816de1a1ead28fcc97efc94b64dcfdaf99ebd51d9278` | 新文件；本会话审查修订 |
| `api/unified_events.py` | `fdc8cd63cfb95205f8701356cd8858c2973e8b7b6a3f0e88cf4fa72a9e58f83c` | 新文件；小修 |
| `api/unified_router.py` | `55ed9d42b9524697d5d26eef8a1a4220dddcd55d42babc224ead42f78a4a2907` | 新文件；审查修订 |
| `api/unified_app.py` | `c8434c72518f3683e7a0ee267de1dd04dff9e964429f2867906b5cfd176c3b7e` | 新文件；改 lifespan |
| `docs/implementation/U1-05/probes/probe_u1_05_api_e2e.py` | `aa6d839efd9d2c89c67ca84ba25f435999f7adddd9122b06184848a428a9a08e` | 探针；本会话重写收口 |

红线遵守：645 保护文件 / 旧 5 dirty / `agent/main_agent.py` / `.env` / 冻结48例 / U1-00..U1-04 已批源码 / 旧 8772 / Doris / RAGFlow / DSH 全部未动；零 `git commit`/`push`；临时 8774 服务测试后干净退出（无孤儿进程）。

## 2. 本会话修复的关键缺陷（接续前序会话）

1. **`unified_runtime.task_status`/`cancel_task` 泄露内部对象**：`dispatcher.observation()` 原样进 API 响应，内含 `space`（UnifiedTaskSpace 对象）→ FastAPI 序列化 500 且违反「不公开 SDK 对象」。改为白名单投影 `_observation_view`。
2. **健康接口活跃计数恒 0**：原读 `stats()["active"/"running"]`（dispatcher 无此键）。改为 `inflight+queues` 真实求和，另暴露 `pid/process_count=1/workers=1/dispatcher_capacity`。
3. **API 无限悬挂风险（前序会话卡死根因之一）**：knowledge/research/supervisor 同步调用无墙钟硬界。新增 daemon 线程 + join 界（截止+45s 宽限），超界返回诚实超时回执；未预期异常一律转诚实错误回执（错误码+脱敏详情），不以 500 包装。
4. **前序探针孤儿进程红线违规**：`finally` 只杀首个进程，S 阶段重启的 `proc2` 不收口。改为进程列表全量收口 + `F_unified_port_8774_released_no_orphan` 终检。
5. **探针 pong 竞态**：W 段只读一条消息即断言 pong，会先收到 monitor_event。改为循环扫到 pong 为止。
6. **探针超时竞态**：httpx 超时(180s) 与 turn 截止(180s) 相等，服务端在 ~180s 收口必然撞线。统一 ask 超时改为 300s（>截止+宽限）。
7. **`stdout=PIPE` 无人读**：改为落盘 server 日志文件（兼作证据）。
8. **T 检查字段路径 bug**：会话模式 `cutoff` 在响应顶层，探针误读 `commerce_summary.cutoff`（supervisor 形态）——首轮假阴性根因。
9. **瞬时错误韧性**：knowledge/research 增加「瞬时失败新 turn 一次重试」（与 supervisor 已批 U1-02 turn3 模式同构；`BudgetExhausted`/`DeadlineExceeded` 确定性拒绝不重试）。
10. 其他：`_store_for` sqlite 连接泄漏、WS 已关闭连接的 `RuntimeError` 面、deprecation 噪音（lifespan 化）、web 证据 URL 从答案真实提取、会话面 commerce 结果接入 FactRef 核心区。

## 3. 执行命令与退出码

| 命令（实际解释器见 §6 偏差） | 退出码 | 说明 |
|---|---|---|
| `.venv\Scripts\python.exe -X utf8 docs/implementation/U1-05/probes/probe_u1_05_api_e2e.py` | 1 | 首轮 20261209T230805：18/20（失败分母保留） |
| `.venv\Scripts\python.exe -X utf8 docs/implementation/U1-05/probes/debug_repro_u105.py` | 0 | 隔离复现：research/timeout 单跑均真实成功 → 诊断（非验收证据） |
| `.venv\Scripts\python.exe -X utf8 docs/implementation/U1-05/probes/probe_u1_05_api_e2e.py` | **0** | 修订后全量 20261209T231342：**20/20**（最终验收） |
| `.venv\Scripts\python.exe -X utf8 ops/dsh/u1_gate.py baseline` | **0** | 输出 `{"baseline": "pass", "protected_files": 645}`（修复后、报告前各一次均通过） |

## 4. E2E 覆盖（20/20；真实子进程 127.0.0.1:8774，glm-5.4 用户授权透传）

- **H** 健康：真实 `pid`、`process_count=1`、`workers=1`、`dispatcher_capacity=2`、全局活跃业务计数。
- **L1/L1b** 旧 `/api/task`：`status=started`；缺省 thread_id 生成带连字符 uuid4 回显；自带 thread_id 原样回显；后台线程真实任务并行收口。
- **W** WS：任务运行期任意文本回 `pong`；`monitor_event` 五键信封；五事件名（`session_created/assistant_call/tool_start/task_result`，`error` 仅失败出现）全部来自真实运行节点。
- **D** 同会话幂等去重：同 task 行（`ct_bda373f446a84ae0`）、行数不增、`updated_at` 不变（零新 SQL 复用）。
- **I** 两客户端隔离：跨会话同题各自 `created`（`ct_2f83f470ca8d4324` ≠ W task）。
- **U** 三能力真实可达：knowledge（真实 KB 检索，guard=published）、web_research（真实 Tavily+SSRF 守卫抓取、真实 URL、检索时间字段分离，guard=published）、supervisor（真实 `build_supervisor_for_turn` 路由→真实 Graph→report；**探针侧独立复算报告 SHA 一致**；guard=published 且核心 3 行 FactRef 数字区全验证）。
- **P** 非法输入 4xx：空 query / 非法 capability / 超界 timeout_s / 非法 thread_id 类型。
- **R** 断连重连续传：8 事件 seq 全量重放一致；`after_seq=last` 续传零重复（真实 EventStore 游标）。
- **C** 取消与许可释放：`running` 置取消标志→Worker 节点边界生效→`cancelled`；`in_flight.released=true`（真实收口释放）。
- **T** 超时：3s 真实截止→等待超时→合作取消置标志；在途如实（不可强制瞬停）。
- **S** 子进程重启：真实进程终止（pid 52696→28508）→重启构造期 recover `queued/running→interrupted`；零自动重放（同 task 行、行数=1）；NF2 `error_message_masked` 透出真实原因（`code=INTERRUPTED_ON_STARTUP | detail=unified restart…`）。
- **O** 旧 8772 全程在位（pid 6624），只读探测不触碰。
- **F** 8774 干净释放，无孤儿进程。

## 5. 失败与偏差（如实）

1. **首轮 20261209T230805 失败 2 项**（18/20）：`T_timeout` 为探针字段路径 bug（§2.8，已修复复验）；`U_research` 为服务端真实瞬时错误回执（诚实错误面生效、未伪装成功）——隔离复现单跑成功，定性为顺序负载下的瞬时传输类失败；加入 §2.9 重试后全量复跑通过且 `retried=false`。失败分母 JSON 原样保留（SHA 见 JSON 报告）。
2. **解释器偏差**：交付指令指定 `.venv-commerce`，实测该环境无任何依赖（httpx/fastapi/langchain_core/deepagents/tavily/openai/uvicorn/websockets 全部 `ModuleNotFoundError`）；实际运行于 `.venv`（依赖齐全，版本见 JSON 报告）。未伪造 `.venv-commerce` 运行。
3. **收口残迹**：8774 仅剩无进程归属（OwningProcess=0）的 TIME_WAIT 连接残迹——无监听者、无孤儿进程，满足红线；probe-main 会话中 T 任务 Worker 于截止后拒绝新 HTTP 如实 `failed`，一个 cancel-* 任务随进程退出保持 `running` 行（下次构造期 recover 将转 interrupted，与 S 检查同语义）——均如实记录。

## 6. 兼容范围声明

兼容面严格圈定于 `agent/unified/contract_legacy_compat.py`（`commerce_u1/legacy_compat@1`）：`/api/task` 请求/响应字段语义、`/ws/{thread_id}` 路由与 pong、五键信封与五事件名（data 允许追加不删键）。`thread_id↔conversation_id` 持久别名（sqlite，重启恢复）。**不宣称旧 `api/server.py` 已迁移**；PDF/上传等 `OUT_OF_COMPAT_SCOPE` 项不纳入本批；旧 8772 保留回退。

## 7. 证据清单

| 证据 | SHA256 | 角色 |
|---|---|---|
| `probes/evidence/api_e2e_20261209T231342.json` | `3c16dc185744311ec313a399263e25ffe92eaf3397504da78b207464647eed65` | 最终验收（20/20） |
| `probes/evidence/20261209T231342/` | （目录） | 7 会话 / 9 任务行 / 事件库 / 别名库 / server 日志 |
| `probes/evidence/api_e2e_20261209T230805.json` | `67e53ca0103973d39a2fbb30142f61b9b2645a8c99966dc4f5a34a2173f730cc` | 首轮失败分母（18/20） |
| `probes/evidence/repro_20261209T231114/` | （目录） | 隔离复现诊断（非验收证据） |
| `probes/evidence/probe_console_latest.log` | （日志） | 最终运行控制台原始输出 |

## 8. 下一步

停止写入，结束实际回合，等不同会话独立审批；如需修改仅按原审查者发现定点修复。
