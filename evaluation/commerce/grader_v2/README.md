# M5-07 grader_v2（活动正式判据层；cohort_v1 生产变体配套）

状态：**候选封存待 root 机械核验**（root 机械核验后作为首次正式 40 判据基线；非成绩非审批）。
前身 `evaluation/commerce/bindings/grader_v1/` 为 root 未接受候选（完整留史，不可用于 formal）。

## 判据（承袭 turn2 严格内容 + 生产面激活）

- 所有冻结 numeric_refs 必验：pinned_refs → 唯一绑定位，缺位=ref_not_exposed 不判 correct；
  错值=fail（succeeded 即硬阻断）；L-01/L-10 结构差异经补齐面解除——绑定位已在生产变体实际存在
  （真实链预检任务逐位锚核，见 binding.production_surface.live_evidence）。
- 40 项逐例策略/fault codes/partial 策略见 binding.json（40 ID 三方一致由 validate 保证）。
- 判定优先级 fail > ref_not_exposed > pass；判据 formal 后禁改。

## 生产变体（判据绑定的报告面）

| 文件 | 角色 |
|---|---|
| `services/commerce_report_surface_v1.py` | helper：4 键 fns 包装已批原函数；extras=已批全局模板真实执行；恒等式/版本 fail-closed |
| `scripts/smoke/commerce_api_serve_cohort_v1.py` | 生产入口（默认 8770；output/commerce_cohort_v1；create_app(runner=production_runner)） |
| 所用 SQL | 全部已批模板（m4_stats_cohort/m4_stats_global_all/m4_m13_global）；新模板 0 个 |

## 用法

```powershell
# 机械校验（映射/证据/pin/manifest 全量 SHA）：
.venv\Scripts\python.exe -X utf8 evaluation/commerce/grader_v2/validate_grader.py
# 正式 40 证据束判分：
.venv\Scripts\python.exe -X utf8 evaluation/commerce/grader_v2/grader.py --run-dir output/commerce/formalrun40/<run_id>
```

对已批 05 原入口的旧报告跑本判据 → ref_not_exposed（预期如实：旧面无新位）。
运行说明见 `docs/implementation/M5-07/commerce_cohort_v1_runbook.md`。
