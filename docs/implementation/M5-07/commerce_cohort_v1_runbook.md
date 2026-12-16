# commerce cohort_v1 运行说明（M5 投影生产变体；版本化架构文档 v1）

适用范围：报告面投影生产变体 `commerce_api_cohort_v1`（root 授权
`runtime/M5-07_projection_v2_authorization.json`）。与已批 05 入口（默认 8765）并存；
本文为其独立运行说明。共享 Doris/RAGFlow/ETL 文档不在此列。

## 1. 架构（实际接线）

```
POST /api/commerce/tasks
  → api/commerce_app.create_app(runner=production_runner)     [05 已批入口接缝]
    → CommerceWorker._run_task → production_runner(question, task_id, **kw)
      → CommerceWorker._default_runner(question, task_id, fns=cohort_fns(), **kw)
        → run_commerce_graph(question, task_id, fns=…, **kw)   [04 已批公开入口，真实全链]
          planner(真实 LLM) → sql(logistics_stats 包装) → retrieve(真实 RAG)
          → analysis → validate(ORACLE_CROSSCHECK 原样 fail-closed) → report(包装投影)
```

- override 仅 4 键：`logistics_stats`（已批同过滤 cohort + 两个已批全局模板 extras +
  wrapper 内 fail-closed 恒等式/版本校验）、`build_logistics_report`（原面零改动 +
  `stats.cohort/all_orders_global/m13_global` 增量投影 + sql_refs 追加）、
  `build_charts`（原图表 + 3 张受控表图，dataset_ref 逐块精确）、`render_markdown`
  （原 MD + 「统计口径对照」业务节）。**monthly 链不 override**。
- 全部数字来自实时受控 Doris（execute_m4：guard→注册表→前后版本快照→M4 app 账户）；
  无 oracle/eval 文件参与 DUT；无硬编码预期。

## 2. 启动/停止

```powershell
Start-Process -WindowStyle Hidden -PassThru -FilePath "E:\python\code\MultiAgent\.venv\Scripts\python.exe" `
  -ArgumentList "-X","utf8","E:\python\code\MultiAgent\scripts\smoke\commerce_api_serve_cohort_v1.py"
# 默认：--port 8770 --data-dir output/commerce_cohort_v1/_system --output-dir output/commerce_cohort_v1
# 启动 JSON {serve:"commerce_api_cohort_v1",host,port,pid,started_at_utc,stop,...}
# pid=监听进程实际 PID（.venv redirector 父 PID 与其不同属正常；核验：
# Get-NetTCPConnection -LocalPort 8770 -State Listen | Select OwningProcess）
# 停止：Stop-Process -Id <pid>（仅本变体进程；不停 8765/共享 Doris/RAGFlow）
```

页面：`http://127.0.0.1:8770/static/commerce/index.html`（复用 06 原资产；
新上下文表图经权威 chart_datasets 自动渲染，MD 下载含「统计口径对照」节）。
刷新恢复语义与 05 一致（localStorage 状态恢复；遗留 running→interrupted 不自动重放）。

## 3. 正式 40（root 解除禁止后）

```powershell
.venv\Scripts\python.exe -X utf8 evaluation\commerce\runner\run_formal40.py --round 1 `
  --serve-entry cohort_v1 --port-main 8801 --port-boundary 8802 --port-fault 8803 `
  --port-f07 8804 --port-f08 8805
# 主/边界实例经 cohort_v1 生产入口（fresh 命名空间 formalrun40/<run_id>；
# 不命中本变体默认目录与旧版 dedup）；故障/生命周期实例仍走隔离 harness。
```

判分：`evaluation/commerce/grader_v2/grader.py --run-dir <run_dir>`；
判据基线=`evaluation/commerce/grader_v2/freeze_manifest.json`（root 核验后生效）。

## 4. 与已批 05 入口的关系

| | approved05（已批，8765） | cohort_v1（本变体，8770） |
|---|---|---|
| Planner/Graph/SQL/RAG | 真实 | 真实（同一已批链） |
| 报告面 | m13 split（原面） | 原面 + cohort/all_orders_global/m13_global |
| 数据 | 同一受控 Doris/语料 | 同一受控 Doris/语料 |
| 状态存储 | output/commerce | output/commerce_cohort_v1（独立） |
| 契约 | 00 三契约 + envelope | 同左（stats 开放对象内增量，无顶层新字段） |

兼容性：helper 未被已批路径导入；全量 commerce 回归 220/220；
真实链预检显示原面字段逐值不变、新块纯增量（implementation_preflight.json）。
