# M5-07 grader_v1（正式判分绑定层；v2 严格修订）

状态：**draft v2——root 纠偏后 pre-formal 修正，尚未封存获准**（非成绩/非审批/不含任何逐例实际结论）。
round1 草案的『pinned 降级 oracle_context + 同记录 split 代替』策略被 root 拒绝，原字节留史：
`docs/implementation/M5-07/superseded/prefreeze1/`（各文件精确 sha256/bytes 见 superseded_index.json）。
核验入口：`evaluation/commerce/bindings/grader_v1/validate_grader.py`（exit 0=结构全过）。

## v2 严格判据（root 纠偏 2026-12-05/06 后冻结，formal 前生效）

1. **所有冻结 numeric_refs 都是适用必验集合**：逐字段解析 `pinned_refs` 绑定位并精确核对；
   不得降级、不得省略、不得以其它字段集合（如同记录 split）代替。
2. **绑定位缺失 → ref_not_exposed → 该例不判 correct**（不计分子；非硬阻断——无错误数字在案）。
   L-01/L-10 结构差异在报告面补齐并获 root 审批前保留不判 correct。
3. **绑定位存在但数值错误 → fail；succeeded 报告任何核心错误 = 硬阻断**（R10 原样，
   不为预期容错重定义 wrong-success）。
4. 现存面 split 检查继续必验（额外必验位，失败=fail，不挽救 ref 缺位）。
5. 判定优先级：fail > ref_not_exposed > pass（后续 pass 不得洗掉 ref 缺位标记）。

## pinned 绑定位（补齐方案预定义；详见 prefreeze_cohort_plan）

| 冻结 ref 类 | 报告面绑定位 | 现存面状态 | 数据来源（全部已批模板） |
|---|---|---|---|
| C04/C06/C07 orders/rated/bad | `stats.cohort.delivered_valid_orders/rated_orders/bad_1_2_orders` | 缺（投影丢失） | m4_stats_cohort.sql（cohort_stats 已算，未投影） |
| C03 splits | `stats.late/on_time.*` | **已有** | 同上 |
| C03 exclusions 8/0/0 | `stats.m13_global.{missing_delivered,missing_estimated,time_anomaly}` | 缺（链上未调用） | m4_m13_global.sql（已批模板） |
| C01 总体 99441/98673/14494 | `stats.all_orders_global.*` | 缺（链上未调用） | m4_stats_global_all.sql（已批模板） |
| C05 零月 | `stats.cohort.delivered_valid_orders / m16_overall.rate_raw` | 缺 | m4_stats_cohort.sql（空 cohort） |
| C08 union 14139 | `stats.cohort.delivered_valid_orders`（EXISTS 去重） | 缺 | m4_stats_cohort.sql（双品类） |

## 本目录文件

| 文件 | 说明 |
|---|---|
| `binding.json` | v2 严格映射（40 项逐例策略 + pinned_refs 绑定位 + R1-R11） |
| `grader.py` | 严格判分器（pinned-mandatory 解析器；ref_not_exposed 状态机） |
| `validate_grader.py` | 机械校验器（映射完整性/证据覆盖/pin 一致/manifest 全量 SHA） |
| `column_probe.py` / `column_shapes_evidence.json` | 12 intent 真实引擎列形状（冻结证据，未变） |
| `resolution.json` | v2：记录 root 拒绝与修正轨迹 |
| `harness_resolution.json` | 8 个故障/边界案例冻结问句/flavor/编排（未变） |
| `freeze_manifest.json` | draft2 封存索引（v2 字节；root 未接受前仅为草稿） |
| `freeze_manifest_gen.py` / `README.md` | 生成器 / 本文件 |

## 判分器用法（不变）

```powershell
.venv\Scripts\python.exe -X utf8 evaluation/commerce/bindings/grader_v1/grader.py --run-dir <run_dir>
.venv\Scripts\python.exe -X utf8 evaluation/commerce/bindings/grader_v1/validate_grader.py
```

在**现存已批报告面**上：全部 L 业务例与 F-05/F-06 = `not_correct_ref_gap`（诚实记录缺位）；
补齐面落地并获 root 审批后同判据自动变全可核——判据不因面变化而改，只是位开始存在。
