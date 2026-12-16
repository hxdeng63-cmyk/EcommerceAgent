# commerce cohort_v2 技术运行说明（M5-07 整改回合 v2 生产栈；非成绩非审批）

授权：`docs/implementation/runtime/M5-07_repair_v2_authorization.json`
（SHA=60eacac378d13de7a299a08519bd8817469cb20fb62586f8df28aca4875e1afb）。
所有权：整改生产集成作者（`docs/implementation/runtime/M5-07_repair_pro_dispatch.json`，
session-c115d6a2 / hub-29-mxarvqq2）。本文为 v2 变体运行面说明；v1 runbook
（commerce_cohort_v1_runbook.md）原样保留。

## 1. v2 生产栈组成

| 面 | 文件 | 说明 |
|---|---|---|
| prompt | `prompt/commerce/planner_system_v2.md` | 复制旧 prompt 全部安全边界（规则1/2/4/6/7原样）+ 两项公开产品策略：logistics M16 差评率缺省比较组（late/on_time 成对统计参照）+ metrics_monthly per-intent 允许表（内嵌表由 policy 模块与实际注册映射 failclosed 自检） |
| policy | `services/commerce_planner_policy_v2.py` | `build_v2_planner()`=真实 `CommercePlanner(prompt_path=v2)`；构建前跑 `policy_metadata()`（内嵌表==`METRIC_BY_INTENT`×`ALIAS_TO_METRIC_ID` 现算表；核心统计集 canonical 核验；不一致 raise `PROMPT_REGISTRY_MISMATCH` fail-closed） |
| surface | `services/commerce_report_surface_v2.py` | logistics 链**逐函数复用已批 v1**（`enriched_logistics_stats`/`build_logistics_report_enriched`/`build_charts_enriched`/`render_markdown_enriched`，v1 bytes 零改动）；monthly 链：`stats.chart_display` 截断元数据（00 契约 chart/series 均 additionalProperties:false → 放 Report.stats 开放对象，chart_id 索引）+ 真实截断图标题追加「前N项/共M项」（points/metric_key/dataset_ref/sql_sha 零改动）+ MD 直走已批原渲染（无空 cohort 对照节/未知版本尾注） |
| launcher | `scripts/smoke/commerce_api_serve_cohort_v2.py` | 默认 `--port 8771`、`--data-dir output/commerce_cohort_v2/_system`、`--output-dir output/commerce_cohort_v2`；启动打印 `{serve:"commerce_api_cohort_v2",pid,...}` |

接缝（零已批源改动）：`04 run_commerce_graph(planner=, fns=)` + `05 create_app(runner=)`。
provider/model/HTTP 预算/读超时（READ_TIMEOUT_S=30s、max_attempts=1）全部沿用旧默认。

## 2. 启动/停止

```powershell
# 启动（默认命名空间 8771）
.venv/Scripts/python.exe -X utf8 scripts/smoke/commerce_api_serve_cohort_v2.py
# 自有端口/fresh 目录（formal 用）
.venv/Scripts/python.exe -X utf8 scripts/smoke/commerce_api_serve_cohort_v2.py `
    --port <owned> --data-dir <fresh>/_system --output-dir <fresh>
# 停止：Stop-Process -Id <打印的 pid>（只停自有进程；不动 8765 demo / 8770 v1 / 共享 Doris/RAGFlow）
```

## 3. 判据/运行/验证面（新命名空间）

- 判分器：`evaluation/commerce/grader_v3/`（候选 pro27 采纳 + 集成者唯一增改
  `_check_chart_display_meta`：被截断 dataset（rows_total>12）必备 chart_display 元数据且逐字段
  核真；缺失/假声明=fail；未截断 dataset 可选但声明必须真实）。
- 故障/生命周期 harness：`evaluation/commerce/harness_v2/` + `evaluation/commerce/runner_v2/run_harness_v2.py`
  （每 fault 独立 store、原 frozen 问句、真实 barrier+实际 child kill、F-08 A/B 独立实证、
  模型0 注入恒标记 `deterministic_test_injection_model0`）。
- 正式 40 v2 runner：`evaluation/commerce/runner_v2/run_formal40_v2.py`
  （命名空间 `output/commerce/formalrun40_v2/<run_id>`；默认端口 8841-8845；主/边界=cohort_v2，
  故障/生命周期=harness_v2；判分分离=grader_v3）。
- freeze manifest：`evaluation/commerce/grader_v3/freeze_manifest_gen.py` → `freeze_manifest.json`
  （一次性；再生成需归档+重审）；机械校验：`evaluation/commerce/grader_v3/validate_grader.py`（exit 0）。

## 4. 正式第二轮流程（root 机械采用新 freeze 后，由整改会话执行）

```powershell
# 1) dry-run 预检（本 freeze 回合已完成：r2_20261205T191411Z）
.venv/Scripts/python.exe -X utf8 evaluation/commerce/runner_v2/run_formal40_v2.py --round 2 ... --dry-run
# 2) 正式 run（全新 run_id/owned 端口；dedup 即停不重放）
.venv/Scripts/python.exe -X utf8 evaluation/commerce/runner_v2/run_formal40_v2.py `
    --round 2 --port-main 8841 --port-boundary 8842 --port-fault 8843 --port-f07 8844 --port-f08 8845
# 3) 独立判分
.venv/Scripts/python.exe -X utf8 evaluation/commerce/grader_v3/grader.py `
    --run-dir output/commerce/formalrun40_v2/<run_id> --out <判分输出>
# 4) 独立审批（同 review-1 审批者复审）
```

## 5. 纪律锚点

- 业务 24 例 100% 真实 LLM+真实 Doris；harness 故障/生命周期=模型0 注入（分列，不入模型成绩）；
  F-05/F-06 正式边界例仍走原 normal_transport 真实生产模型。
- r1（`output/commerce/formalrun40/r1_20261205T174402Z`）76 文件+旧 score 原路径原字节不动；
  grader_v3 重判输出仅诊断（`results/diagnostic_r1_regrade_v3strict.json`：9/24，
  M-02/03/04/09 无元数据保留灰区失败、L-11 真实偏差保持），不构成新成绩。
- 判据/expected/阈值/eligibility/24 分母/错误成功硬阻断零变更；候选 pending P1
  （M-02/M-03 binding↔code Δshare 表分歧）留 root/独立审批者裁决。
