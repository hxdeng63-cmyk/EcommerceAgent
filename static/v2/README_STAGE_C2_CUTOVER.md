# Answer V2 前端产物与阶段 C2 同壳开关操作说明

## 1. 单一特性开关（Stage C2 定案）

`api/unified_ui_app.py` 仅使用单一环境变量 `COMMERCE_ENABLE_V2`（默认 `0`；仅接受 `0` 或 `1`，其他非空值 fail-closed 拒绝启动），单进程单 worker（`workers=1`），完整保留 `selected_binding.json` SHA 校验与端口空闲检查。

| 开关状态 | `/unified` 入口 | V2 路由与静态资源 | V1 原静态文件与 API | V2 状态与依赖 |
| --- | --- | --- | --- | --- |
| `COMMERCE_ENABLE_V2=0`（默认） | 307 → `/static/unified/index.html`（V1 原页面） | `/v2`、`/static/v2/*`、`/api/v2/*` 均 404；根路径 `/` 404 | `/static/unified/*`、`/healthz`、`/api/unified/*`、`/api/task`、`/ws/*` 100% 保持原行为 | 零导入、零初始化、不创建 `v2_state/` |
| `COMMERCE_ENABLE_V2=1` | 307 → `/static/v2/index.html`（新版工作台） | 挂载 `/v2`、`/static/v2` 及 `/api/v2/ask`、`/api/v2/ask/async`、`/api/v2/result/{submission_id}`、`/api/v2/runtime/info`；不挂根路径 `/` | 保留 `/static/unified/*`；V1 原 API（`/api/unified/*`、`/api/task`、`/ws/*`、`/healthz`）保持默认兼容、不重写、不额外强制登录 | 在 lifespan 中先起 V1 `app.state.runtime`，再以 `InProcessV1Delegate(app.state.runtime)` 初始化独立 `<runtime_dir>/v2_state/`（`v2_sessions.sqlite`、`v2_async_submissions.sqlite`、`v2_audit.jsonl`）；关闭时先取消并排空 V2，再停 V1 runtime |

## 2. 保留的 C1 安全边界与已知限制

- **V2 安全边界不变（含 R2/R3/R4 补强）**：
  - 全部 4 个 `/api/v2/*` 接口（含 `GET /api/v2/runtime/info`）统一先执行身份校验再处理或解析请求体，未认证/越界来源一律返回 HTTP 403 且零下游调用；`/api/v2/runtime/info` 授权后仅返回前端运行栏必需字段及调用方自身角色范围（`ops` 仅返回该主体获准的 `allowed_categories`），不暴露 `state_dir`、Doris 账号/诊断标记或全局 `ops_allowed_categories`，并附带 `Cache-Control: no-store` 与 `Vary: Authorization, X-Demo-Role`；
  - 同步与异步请求纳入统一生命周期控制：异步提交遵循“先登记再获执行许可”状态机（未登记完成或补偿后工作线程绝不进入引擎或发起查数/检索/委托），取消补偿绝不阻塞事件循环，关闭阶段在统一截止时间内同步协同取消/等待同步与异步真实工作线程；结果库与会话库通过短分片锁等待与 SQLite `authorizer` 事务级中止保护，确保关闭后迟到线程绝不写入成功结果、会话或成功审计，已封存 `503` 不被覆盖；写锁超时失主任务支持运行期按归属和解收口，无永久 `pending`；重叠实例启动恢复在 `BEGIN IMMEDIATE` 写锁内动态读取存活实例集合，避免误杀并发新建实例的活动任务；关闭统计如实汇报 `still_running`（含 `sync_still_running`）、`inflight_submits_remaining`、`remaining_pending_db`（锁冲突时取真实可读计数或 `None`）、`db_cleanup_ok` 与 `clean_drain`；启动阶段若某状态库初始化失败则清理本轮新建的半成品状态文件；
  - 异步结果读取 `/api/v2/result/{submission_id}` 强制校验 `(subject_id, role, owner_scope)`；取消或提交异常触发补偿后工作线程绝不再发起下游查询或写会话；
  - 管理层 `M11` 权限（已定案）：允许查看纯 `M11` 定义与计算公式（含“请给出/请说明/请列出”等自然变体与同线程纯定义指代追问，零业务行、零实值）；品类实值、混合请求（定义+同期/实际占比/百分比/全站指标）及上下文追问实际值一律在任何检索/查数/委托前明确返回 `denied` 且零外部调用（不借用旧 `M01` 指标、不静默降级为澄清），同时保留显式切回授权全站指标 `M01`/`M02`，同步与异步完全一致；运营角色保留配置授权品类 `M11` 权限（无全站额占比），管理层保留全站指标权限；
  - 默认 `COMMERCE_V2_AUTH_MODE=dev_demo_header`（仅限本机 loopback `X-Demo-Role`，支持切换 `hmac_token`）；
  - 可配置 `COMMERCE_V2_OPS_ALLOWED_CATEGORIES`（默认 `bed_bath_table,housewares`；显式配置非法项时 fail-closed 拒绝启动）；
  - 真实模式硬禁用合成公开语料（`COMMERCE_V2_PUBLIC_SOURCE` 默认 `disabled`，禁止 `synthetic`）；显式启用 `v1_web_research` 时仅允许 `analyst` 委托，`ops`/`manager` 在委托前直接拒绝且零下游调用；
  - `InProcessV1Delegate` 默认 `qualitative_capability=False`，定性评论在委托前诚实降级，无 HTTP 回调与自循环。
- **已知限制与切流前置（必须明确）**：
  - `dev_demo_header` 仅适用于内网单人本机 loopback 演示，角色头可被本机调用方自行指定；
  - 为保持 V1 向后兼容，`/api/unified/*`、`/api/task`、`/ws/*` 默认不额外强制登录，本机直调 V1 原接口不受 V2 角色限制；
  - 锁定文件 `services/unified_runtime.py` 的 `/healthz` `active_business` 仅统计 V1 dispatcher，不包含 V2 在途异步工作线程；现网切流前需单独核验停服排空与重启恢复流程，不可仅凭 `ops/unified/stop_unified.ps1` 的强制终止保证 V2 优雅排空；
  - 11 个 V1.0.0 字节锁定文件、36 项签根 / witness、`selected_binding.json` 与 `static/unified/*` 保持零改动。

## 3. 启用与一键回滚步骤（仅在获得现网切流授权后执行）

> 注意：C2 本地开发分支仅完成代码与隔离验证，**尚未对现网 8774 执行切换或重启**。

### 启用（V1 → V2）

```powershell
# 1. 干净停止现网 8774（确认 active_business=0）
powershell -File ops\unified\stop_unified.ps1

# 2. 显式设置血统策略与单一开关（可按需配置 COMMERCE_V2_OPS_ALLOWED_CATEGORIES）
$env:COMMERCE_DEFAULT_BUNDLE_POLICY = "D:\dsh-work\01_PROJECTS\commerce-agent\output\unified\_runtime\default_bundle_policy_v1.runtime.json"
$env:COMMERCE_ENABLE_V2 = "1"

# 3. 通过既有单 worker 启动器启动并核验 /healthz、/unified、/api/v2/runtime/info
powershell -File ops\unified\start_unified.ps1 -Model glm-5.4
```

### 一键回滚（V2 → V1）

```powershell
# 1. 干净停止 8774
powershell -File ops\unified\stop_unified.ps1

# 2. 关闭开关（或 Remove-Item Env:COMMERCE_ENABLE_V2）
$env:COMMERCE_ENABLE_V2 = "0"
$env:COMMERCE_DEFAULT_BUNDLE_POLICY = "D:\dsh-work\01_PROJECTS\commerce-agent\output\unified\_runtime\default_bundle_policy_v1.runtime.json"

# 3. 重启 8774 并核验回滚结果：
#    - GET /healthz -> 200
#    - GET /unified -> 307 /static/unified/index.html
#    - GET /v2、/static/v2/index.html、/api/v2/runtime/info -> 404
#    - 原 conversations/ 与 default_bundle_cutover*.json 均未改动；独立 v2_state/ 可保留审计或按需移除
powershell -File ops\unified\start_unified.ps1 -Model glm-5.4
```

如需代码级彻底回退，可直接回退本分支新增的 C2 增量提交（因 11 个锁定文件与 36 项签根零改动，回退无冲突）。
