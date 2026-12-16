# Commerce 新商务应用运行说明（M5 独立 runbook；07 阶段发布）

适用范围：M5 商务独立应用（`api/commerce_app.py` + `api/commerce_router.py`，05 已批；
前端 `api/static/commerce/`，06 已批）。本文是该应用的**独立运行说明**：启动、健康检查、
正式 40 执行、故障 harness、判分、安全停止。不替代共享 Doris/RAGFlow/ETL 文档。

## 1. 前置

- 项目根：`E:\python\code\MultiAgent`；Python 用项目虚拟环境 `.venv\Scripts\python.exe`。
- 依赖服务（共享栈，**不要停**）：受控 Doris（app 账户读 `deploy/doris/.env.local`，进程内读取，
  零打印）、RAGFlow（评论检索）、LLM provider（全局配置，不改动）。
- 冻结判据：`evaluation/commerce/bindings/grader_v1/`（binding + freeze_manifest，root 核验后生效）。
  **正式运行开始后 grader/映射/冻结 cases 禁止变。**

## 2. 启动单实例（demo/联调）

```powershell
# 默认 8765（demo 命名空间；数据落 output/commerce 与 output/commerce/_system）
Start-Process -WindowStyle Hidden -PassThru -FilePath "E:\python\code\MultiAgent\.venv\Scripts\python.exe" `
  -ArgumentList "-X","utf8","E:\python\code\MultiAgent\scripts\smoke\commerce_api_serve.py","--port","8765"
# 启动即打印 JSON {serve,host,port,pid,started_at_utc,stop}；安全停止：Stop-Process -Id <pid>
# 健康检查：GET http://127.0.0.1:8765/api/commerce/health → {"status":"ok"}
# 页面：http://127.0.0.1:8765/static/commerce/index.html（浏览器相对 API 地址联到本实例）
```

## 3. 正式 40（07 验收专用；全新命名空间）

正式执行**必须**用 runner（命名空间守卫+created 断言+harness 编排），不要手工 POST：

```powershell
.venv\Scripts\python.exe -X utf8 evaluation\commerce\runner\run_formal40.py --round 1 `
  --port-main 8801 --port-boundary 8802 --port-fault 8803 --port-f07 8804 --port-f08 8805
# 试运行（无任何 POST）：--dry-run
# 只跑某段：--phase A|B|C
```

- 命名空间：`output/commerce/formalrun40/<run_id>/`（data_main/boundary/fault/f07/f08 各自独立
  SQLite+输出目录）；run_id 形如 `r1_<UTC时间戳>`；run_dir 已存在即拒绝开跑。
- 实例拓扑（全部 127.0.0.1）：
  | 实例 | 端口 | 承载 | 说明 |
  |---|---|---|---|
  | normal_main | 8801 | 24 业务 + 8 澄清（32 例） | 生产入口零注入 |
  | boundary | 8802 | ACC-F-05/F-06（真实边界月） | 独立命名空间避免与 L-12 同问句 dedup |
  | fault | 8803 | ACC-F-01..04 | harness_serve_entry：副本目录注入（F-03 含 connect 窗口翻转） |
  | f07/f08 | 8804/8805 | ACC-F-07/F-08 | 各自独立实例；kill/重启仅本轮自有进程 |
- 每例 `client_request_id={case_id}-r{round}`；首轮必须 `outcome=created`
  （dedup_existing=污染信号，runner 立即停止不继续）。
- runner 全程记录 PID/端口/时刻/事件/产物 SHA/模型身份与 counters/共享文件前后 SHA。
- 中断续跑语义：无原问句强制重跑入口；首轮失败全样保留；任何修复须新 run_id+受影响面重新审批。

## 4. 判分

```powershell
.venv\Scripts\python.exe -X utf8 evaluation\commerce\bindings\grader_v1\grader.py `
  --run-dir output\commerce\formalrun40\<run_id>
# → <run_dir>\grader_verdicts.json；汇总含 ≥22/24 算术、硬阻断清单、8+8 分母
# 机械校验（判据封存完整性）：
.venv\Scripts\python.exe -X utf8 evaluation\commerce\bindings\grader_v1\validate_grader.py
```

判分只读 API 产物面；UI 链（真实浏览器两链/故障状态/刷新恢复/下载联验、图表与后端同源）
为正式运行的观测活动：把浏览器指向 `http://127.0.0.1:8801/static/commerce/index.html`。

## 5. 故障 harness 单独使用

```powershell
# 离线真实护栏自检（副本+真实 guard，零 DB 零 serve）：
.venv\Scripts\python.exe -X utf8 evaluation\commerce\harness\commerce_fault_harness.py `
  --workdir Temp\m5_07_harness\<run> --offline-guards --clean
```

注入仅写 Temp 副本；共享 D06/D07 文件前后 SHA 由 harness/runner 记录并比对。

## 6. 安全停止与恢复

- 停止：杀实例 PID（runner/harness 输出的 `stop` 字段）；**不要**停共享 Doris/RAGFlow。
- 重启恢复语义（00/05 已批）：启动时遗留 queued/running 显式标 `interrupted`（同事务落
  `task_interrupted` 事件），不自动重放业务；succeeded 结果与产物重启后可读可下载。
- 断线重连：WS `close(1000)` 不等于产物就绪；客户端按 `after_seq` 续传事件，产物经
  artifacts 白名单端点获取。

## 7. 边界（术语）

本轮任何“通过”仅指已授权的**核心知识+双场景 Web MVP 技术验收**；原 V1 的人工金标/完整项目
G5 条件未满足时 `original_v1_full_g5_complete=false`；旧 M4 二十题仅作回归；40 项为
agent_assisted（非人工金标、非全新盲测——暴露史见 `evaluation/commerce/cases/FREEZE.md` §5）。
