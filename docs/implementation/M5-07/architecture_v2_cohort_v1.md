# M5-07 commerce cohort_v1 实际架构与运行说明（v2；版本化；最终说明文件）

状态：正式 40 首轮已执行后的**实际架构记录**（root 采用 v2 freeze 框架内；本文件独立新版本，
不改动已冻结 runbook `commerce_cohort_v1_runbook.md`/原 V1 文档）。作者 session-4316ebee（07 作者）。

## 1. 当前实际栈（全部已批源 + 授权内新增三文件）

| 层 | 事实 |
|---|---|
| Doris | commerce_dw（m4_* 视图族；只读 M4 app 账户；视图白名单 guard；查询前后发布快照护栏） |
| KB | commerce-m5-kb-v1（3 类 28 条文档：报表口径/规则边界/业务背景；RAGFlow 检索） |
| Graph | agent/commerce/graph.py run_commerce_graph（planner→sql→retrieve→analysis→validate→report；ORACLE_CROSSCHECK fail-closed 原样） |
| API | api/commerce_app.py create_app(runner=...)（00 三契约 + envelope 不变） |
| 报告投影 | services/commerce_report_surface_v1.py（4 键 fns 包装：同过滤 cohort + 全平台参照 extras + 总体率 m16_overall；恒等式/版本 wrapper 内 fail-closed） |
| 入口 | scripts/smoke/commerce_api_serve_cohort_v1.py（默认 8770/output/commerce_cohort_v1；正式 40 经 runner --serve-entry cohort_v1 用 fresh 命名空间/独立端口） |
| UI | 复用 06 原资产（BF-1 权威 chart_datasets 渲染；探索性徽标/MD 下载原逻辑） |
| 判据 | evaluation/commerce/grader_v2/（active freeze 76 文件；C01 读 DUT 率字段+恒等式） |

## 2. 数据命名空间

- 开发/预检：`output/commerce`（05 原始）、`output/commerce_cohort_v1`（变体默认）
- 正式 40 首轮：`output/commerce/formalrun40/r1_20261205T174402Z/`（data_main/data_boundary/
  data_fault*/… 与 output_* 全新；不与开发库共享；created 断言通过）
- 共享：Doris 发布快照/KB/pointer 零触碰（run_manifest shared_unchanged=true）

## 3. 可复现命令

```powershell
# 首次正式 40（root 授权后）
.venv\Scripts\python.exe -B -X utf8 evaluation\commerce\runner\run_formal40.py --round 1 `
  --serve-entry cohort_v1 --phase all --port-main 8801 --port-boundary 8802 `
  --port-fault 8803 --port-f07 8804 --port-f08 8805
# 判分（冻结判据；40 ID 全集）
.venv\Scripts\python.exe -X utf8 docs\implementation\M5-07\tools\gen_e2e_evaluation_v1.py `
  --run-dir output\commerce\formalrun40\r1_20261205T174402Z
# 机械校验（freeze 309 项）
.venv\Scripts\python.exe -X utf8 evaluation\commerce\grader_v2\validate_grader.py
```

进程纪律：Start-Process hidden；.venv redirector 父 PID ≠ 监听 child PID（核验
Get-NetTCPConnection OwningProcess + 命令行归属）；只停自有实例；不触 8765/共享栈。

## 4. 首轮正式结果与证据（2026-12-05T17:44Z..17:58Z）

- 34 例 + 6 harness 全落盘；24 业务 correct=4、clarify=8（真实 Planner 月度限域差评率问句簇）、
  DUT 真实失败 2（GATE_REJECTED METRIC_NOT_AVAILABLE，fail-closed 正确）、判据实现缺陷误判 9、
  planner 意图偏差 1（L-11）；8 负例 pass 5（O-05 真实 clarify 按期望）；故障/生命周期 pass 1、
  编排缺陷 3（F-02/F-04 dedup、F-07 kill 时序晚于完成）、F-08 interrupted 子断言未独立实证。
- **target_achieved=false（4/24<22）；wrong-success hard block=7（其中 8 例为判据缺陷类，
  证据指向已批契约行为，修复与重跑处置权在 root）**。逐例归因：
  `Temp/m5_07_formal_round1/diagnosis.json`；判分原文：run 目录 `grader_verdicts.json`。
- UI 联验（同源重启自有实例）：月度链 M-01 图表/SQL sha/版本抽屉同源；物流链 L-05 cohort/
  all_orders_global 分明、全平台率 0.1469（14494/98673）可见、MD「统计口径对照」节可下载；
  dedup 恢复（同问句 POST→原任务，无新模型调用）；截图
  `Temp/m5_07_formal_round1/ui_formal_M01_monthly.png`、`ui_formal_L05_logistics_rate.png`。
- F-06 探索性徽标/F-07 中断横幅本轮未实际触发（真实 clarify/时序），如实不宣称。

## 5. 首轮运行暴露的基础设施事实

- runner/harness subprocess 日志句柄 binary+encoding 冲突 → 首个 POST 前真实 abort
  （r1_20261205T174046Z，零污染；已修+冒烟+留史 superseded/runner_logopen_fix/）
- 00 全局同问句 dedup 使 F-01/02/04（同问句簇）在单实例上互斥——harness 编排需 per-case
  问句区分或独立实例（root 裁决）
- grader_v2 九处检查实现对已批契约行为误判（chart 12-cap/grain 图 None/oracle 嵌套键/
  C03 .row/KeyError×2 等）——修复须走 root 版本化授权，不得正式后改判据计分

## 6. 剩余范围（如实）

原 V1 完整 G5 未达（人工金标未做、原件指标 8/20、六类全覆盖/生产集群/MarketingFunnel 入仓等
未做）；十项采集清单 10/10=采集与审批非全部入仓；正式 40 首轮 target 未达（判据缺陷修复+重跑
处置待 root）。MVP 验收与原 V1 完整 G5 是不同门槛，本文件不混淆二者。
