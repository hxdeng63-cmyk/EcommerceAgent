# U1-07 统一启动、健康检查、停止与回退操作手册（UNIFIED_LAUNCH_AND_ROLLBACK）

- 阶段：U1-07（48 例整体验收、统一启动与交接）
- 绑定权威：`docs/implementation/U1-00/selected_binding.json`
  （SHA256 `a8a6c578a1043165c86727c4ed9f995f31d5661c2df63d4e8e5c99e93b55e65b`，
  `final_binding = 127.0.0.1:8774`，`startup_form = single_process_single_worker`）。
- 入口：`api/unified_ui_app.py`（内部复刻 `verify_binding()` + `assert_port_free()`
  并以 `uvicorn workers=1` 单进程单 worker 启动；绑定 SHA 漂移或端口占用一律
  fail-closed 拒绝启动）。
- 本手册**不宣称所有历史启动命令已迁移**；旧 Commerce 生产服务
  `127.0.0.1:8772`（cohort_v3，M5 已批）保持原样并作为回退入口。

## 1. 启动

```powershell
# 默认（模型透传 None，.env 默认模型，100% 既有默认行为）
powershell -File ops\unified\start_unified.ps1

# 真实测试（用户已授权 glm-5.4 透传；仅作用于本服务进程，不改 .env/全局配置）
powershell -File ops\unified\start_unified.ps1 -Model glm-5.4

# 可选：自定义会话数据面（默认 output/unified/conversations 与 output/unified/_runtime；
# 统一服务独占该目录，绝不读写旧 output/commerce/_system）
powershell -File ops\unified\start_unified.ps1 -ConversationsRoot output/unified/conversations -RuntimeDir output/unified/_runtime
```

启动器行为（`ops/unified/start_unified.ps1`）：

1. `selected_binding.json` SHA256 实算比对（漂移即退出，不静默换端口/绑定）；
2. 核验 `final_binding=127.0.0.1:8774`、`startup_form=single_process_single_worker`；
3. 已运行检测（pid 文件 + `Get-NetTCPConnection 8774`），占用即 fail-closed；
4. 以 `.venv\Scripts\python.exe -X utf8 api/unified_ui_app.py --conversations-root …
   --runtime-dir … [--model …]` 启动（`Start-Process`，日志落
   `ops/unified/unified_8774.log(.err)`，pid 落 `ops/unified/.unified_8774.pid`）；
5. 轮询 `GET /healthz` 直到 `pid` 与启动进程一致（默认上限 150s）。

## 2. 健康检查

```powershell
Invoke-RestMethod http://127.0.0.1:8774/healthz
```

健康面字段（`services/unified_runtime.UnifiedRuntime.health`）：

- `pid`：服务进程号（应与 pid 文件一致）；
- `process_count=1`、`workers=1`：单进程/单 worker 实核（启动形态=绑定纪律）；
- `dispatcher_capacity=2`、`active_business`（全局活跃业务计数=inflight+queued）、
  `inflight_total`、`queued_total`：活跃计数可见（全局 Graph 执行并发 ≤2）；
- `model`：实际透传模型（`default`=None）。

静态资源与入口（U1-06 界面）：

- `GET /unified` → 307 重定向至 `/static/unified/index.html`；
- `GET /static/unified/index.html`、`app.js`、`styles.css` → 200。

## 3. 停止

```powershell
powershell -File ops\unified\stop_unified.ps1          # 干净停止（active_business 必须为 0）
powershell -File ops\unified\stop_unified.ps1 -Force   # 强制（有在途业务时；不推荐）
```

停止器行为（`ops/unified/stop_unified.ps1`）：

1. 目标=pid 文件或 8774 实际监听者；**显式守卫：目标 pid 若为 8772 属主即拒绝**；
2. 身份核验：进程命令行必须含 `unified_ui_app.py`，否则拒绝（防误杀）；
3. 干净停止前置：`GET /healthz` 的 `active_business` 必须为 0（无在途业务；
   dispatcher/worker 空闲），否则要求 `-Force`；
4. 终止进程 → 实核 8774 端口释放、pid 消失 → 清理 pid 文件；
5. 输出前后 8772 属主 pid 比对（`legacy_8772_untouched=true`）。

> 停止语义说明：stop 为「空闲核验后终止进程」。uvicorn/Dispatcher 的优雅收尾
> （lifespan `runtime.shutdown()`）在服务空闲时无在途任务，终止不影响任何持久
> 数据（任务/事件均为逐笔事务落库；未完成遗留行由下次启动 recover 显式标记
> interrupted，绝不自动重放）。

## 4. 回退（rollback）到旧 8772

- 旧入口 `http://127.0.0.1:8772`（`scripts/smoke/commerce_api_serve_cohort_v3.py`
  启动的 M5 已批生产组合）**全程未迁移、未重启、未触碰**；统一 8774 出现异常时，
  直接继续使用 8772 即为回退路径，无需任何切换操作。
- 回退核验：`Get-NetTCPConnection -LocalPort 8772 -State Listen` 属主 pid 不变；
  旧库 `output/commerce/_system/commerce_tasks.sqlite`/`commerce_events.sqlite`
  字节不变（U1-07 CI-04 已实测前后 SHA 一致）。
- 统一服务停止后，如需再启动严格回到本手册 §1 命令（同一绑定 SHA 复核）。

## 5. 边界与已知限制

- 本启动器仅接管 `127.0.0.1:8774` 统一入口；**所有历史启动命令（旧 8772、
  Doris、RAGFlow、DSH 等）不在本批迁移范围内，亦不在本手册宣称迁移**。
- 单进程/单 worker 为绑定纪律；未来多进程部署必须先改存储层租约
  （`selected_binding.json` startup_form_note），不得把进程内 2 冒充跨进程 2。
- pid 文件仅为本机运维辅助；权威占用判定以 `Get-NetTCPConnection` 实测为准。
