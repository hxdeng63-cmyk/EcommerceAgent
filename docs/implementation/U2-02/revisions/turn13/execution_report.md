# U2-02 执行报告：CE-03品类贡献、用户月份范围与完整数字回复

- 执行者：session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf，**actual_execution_turn=13**（前次 CLOSED12）；非自审批，交原 native flash C 独立复审。授权：五路径精确授权+新增只读投影 helper。
- 生产演进（old→new 全在 u2_status 授权内）：runtime `b3ccb81d…→09a4888dc05fe5b6…`、response `3910c4d0…→83e3e8c99f1a8dbd…`、fact_guard `2b548827…→8a5b6608e35b758d…`、catalog_ext `a50e6274…→5ea0c8e1de13c578…`、新增投影 helper `36ae73c21aa29d1e…`；adapter `e8ffd892…` 与 conversation `f49213dd…` 本轮零改动。

## 实现
①用户单月品类问句在冻结目录无单月品类键→planner被迫选compare_2018_06_07双月执行；②_with_guard仅认executions[0]三总览列且元组急切求值avg_order_value→品类报告KeyError吞掉全部核心行→published+numbers_rows=0空数字

修法：目录受控扩展（同月参数收敛执行范围）+逐列FactRef构建修bug+品类投影helper（period/filter绑定/Decimal全量守恒/scope核对）+numeric_expected（数值面零核心行=verification_failed）+guard.core_numbers HTTP可见+FactRef.category身份字段

## Checks（全部 pass）
- **projection_mechanism_probe**：20/20：P1真实双月报告请求月绑定+scope_expanded如实+Decimal守恒exact+June行Σ=856077.86；pair报告June refs被PERIOD_TAMPERED正确拒（绑定纪律实证）；P2单月报告refs全过验真(131)；N1请求月缺失/N2改数VALUE_TAMPERED/N3错SHA/N4错child/N5错期/N6多报filter键拒/N7截断守恒fail/N8缺列部分投影；P3 numeric_expected语义（数值面零行=verification_failed；knowledge面不误伤）
- **real_ce03_x3**：原题经POST /api/unified/ask 3个独立conversation（glm-5.4+真实Doris）：plan d07_question_key=category_month_2018_06 3/3；报告月份={2018-06}无7月行；guard published numbers_rows=133；HTTP guard.core_numbers含m01=856077.86/health_beauty=106745.72/share dp4=0.1247且全部verification_ok；HTTP m11 BRL行65条Decimal全量和==856077.86；原冻结可满足判据status_succeeded/total_856077_86过
- **mt05_clarify_regression**：缺月T1 awaiting_clarification/task None；T2 clarify_followup合并真实succeeded；guard published（数值面收窄修正后不误伤）
- **rt01_overview_regression**：三总览列路径在逐列重构后保持published+rows>=3+succeeded
- **u2_gate_baseline**：python -X utf8 ops/dsh/u2_gate.py baseline → exit 0：{baseline: pass, protected_original_files: 645, u2_archived_files: 9}（stdout存probes/evidence/u2_gate_baseline_stdout.txt）
- **persistence_tree**：完整运行树持久保留output/unified/u2_ce03_20261210T165200/（77文件：plan/decision/report/SQLite/未来树逐件SHA入real_tree_manifest.json）；两次中间尝试树（T162806/T163300）原样保留为失败/修正历史，不删不择优

## 已知评分器缺口（交root，不改评分器，不调宽）
- **U1B-CE-03 parts_equal_total（money_sum_categories）**：walker对报告内所有含amount/total/revenue键的dict行求和：品类行携带month_total列（69行×856077.86）与pair delta表（amount_a/amount_b/month_total_a/b），任何含month_total的报告该口径Σ≠856077.86（原失败值120705943.60=69×(856077.86+867953.46)+2月amount和）——数学不可满足，非实现缺陷
  - 处置：不改评分器；本阶段以Decimal全量守恒（投影conservation exact）+HTTP真实核心行验收；评分口径修订由root裁决
- **U1B-CE-03 top_health_beauty（rate4=12.4692）**：报告share字段为小数形态0.1246916022；rate4比较无×100分支→报告不含12.4692叶子
  - 处置：同源值已在HTTP核心行share dp4=0.1247（HALF_EVEN同源量化）；评分口径修订由root裁决

## 失败与修复（三轮套件迭代如实保留）
- **R1**：首轮真实套件（T162806树，14行输出）：CE03 http_core_rows/conserved/top三项失败+MT05 t2_guard_rows失败——①guard_response被router剥除致HTTP无核心行；②数值面判定过宽（cohort/logistics面IndexError误标verification_failed） → 数值面收窄+guard.core_numbers授权面内HTTP可见；MT05/RT01复跑转绿（resolved（T162806树原样保留））
- **R2**：二轮套件（T163300树）：HTTP行缺category身份（FactRef无该字段） → FactRef.category字段（fact_guard/response/projection三处授权面内）+runtime行携带（resolved（T163300树原样保留））
- **R3**：三轮套件（T165200树）：全部通过 → —（final）

## root 申请（未获授权不改）
api/unified_router.py L96：现接口剥除guard_response键（U1-05载荷裁剪遗留），完整core_numbers结构化行（含category与逐行verification）已改由guard.core_numbers在本轮授权面内先行HTTP可见；若审查要求完整guard_response面（含sections/unavailable结构），需root追加该单行白名单授权

## 语义边界
既有25/32+16/16=41/48、acceptance_pass=false历史不改；本阶段非正式48成绩，不进入score_summary；fact_guard单位表增补为授权演进（BRL=品类贡献金额真实单位），period/filter/SHA/child拒绝语义零放宽；compose numeric_expected仅新增失败语义。

## 证据树
持久根 `output/unified/u2_ce03_20261210T165200/`（77 文件逐件 SHA 见 real_tree_manifest.json）；两次中间尝试树原样保留。gate baseline exit 0（645+9）。

