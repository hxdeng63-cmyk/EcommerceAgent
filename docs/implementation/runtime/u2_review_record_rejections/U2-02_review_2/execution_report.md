# U2-02 执行报告 rev3：期间绑定/root配对回归修复（turn15）

- 执行者：session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf，**actual_execution_turn=15**（前次 CLOSED14；C20 review1 fail 后 rev2 未复审，本轮按 root 配对回归观察修复）；非自审批。

## root 四缺陷关闭（全部独立复现验证）
- **defect_1_mt01_t1_period_misbinding**：观察=T1旧ctx explicit=05、report实际05/06；旧guard以报告整体口径(末月06)拒全部131条正确05引用 → 修法=verify_fact行级期绑定：概览行走自身ym、品类行走plan key→目录params排序月×执行块序（catalog_exec_order）；05事实标05通过、05/06互贴拒绝（证据：rev3探针M1（131 refs全过+period basis=catalog_exec_order）、P_may_ref_passes、N1/N2互贴拒绝）
- **defect_2_overview_rows0_wrong_period_label**：观察=overview仍取rows[0]（05行）却贴fixed_params末月06期标签 → 修法=runtime概览FactRef逐行绑定自身ym（证据：rev3探针N3（05行贴06拒绝）+P_overview_row_correct_period_passes+MT01真实T1/T2 m01_per_row_ym逐行对）
- **defect_3_scope_expanded_still_published**：观察=用户只要06而报告执行06/07时scope_expanded仅为审计flag仍published → 修法=runtime：scope_expanded→guard诚实降级partial_failure+SCOPE_EXPANDED可用性条目解释范围不符；请求月已验证事实保留可见、不事后滤行、不绕同会话去重重建task（证据：rev3探针M1（回放T1→partial_failure+SCOPE_EXPANDED+05行可见）；真实T1现按新解析[05,06]请求→范围恰合→published（scope不扩））
- **defect_4_bare_month_second_month**：观察=『2018年5月与6月』旧解析只提05（第二月裸月无年份） → 修法=context.py第六授权路径rule9最小补全（年锚段内裸月→YYYY-MM并集去重；无锚/未知年不猜）（证据：rev3探针C1-C5（含2019锚年/无锚不猜/单月不变/MT05澄清不受影响）；真实MT01 T1 ctx显式[05,06]→plan compare_2018_05_06）

## C20 B1 保持
C20四负控修复全部保持：rev2探针15/15（X1换category/X2amount+ratio/X3share+BRL/X4分数+%全拒；L1-L4合法形态全过）+旧投影探针20/20+rev3探针P1/P2（category换名/amount+ratio仍拒）；category/source-unit保护未因新缺陷回退

## Checks（全部 pass）
- **rev3_pair_mechanism**：25/25：M1回放MT01 T1（131 refs行级绑定全过+scope_expanded诚实partial_failure+SCOPE_EXPANDED可见+05行不滤）；M2回放T2（[06,07]→published、期={06,07}、overview逐行ym=06/07、品类块目录序106745.72@06/103524.22@07、全verified）；N1/N2互贴拒；N3概览行ym绑定拒旧缺陷；C1-C5 context六路径；P1/P2 B14反例仍拒
- **rev2_negatives_regression**：15/15全绿（B1四反例修复保持）
- **projection_probe_regression**：20/20（P1更新为rev3行级语义：6月行真实通过+期篡改纪律不变；原'pair全部拒'断言随行级绑定演进，演进理由在rev3探针M1覆盖范围诚实面）
- **real_ce03_x3**：单月原题3独立会话全绿（plan键/仅6月/published 133行全verified/HTTP核心行/Decimal全量守恒==856077.86）
- **real_mt01_pair**：原题T1+T2两轮真实统一API：T1新ctx[05,06]→plan compare_2018_05_06→report 05/06→published（scope恰合）；T2 rule5继承→[06,07]→compare_2018_06_07→report 06/07→published；两轮guard.core_numbers全verified、m01逐行ym对（05=977544.69/06=856077.86/07=867953.46）、品类top按期序（119364.98@05/106745.72@06/103524.22@07）
- **real_mt05_rt01_regressions**：MT05澄清门+合并+succeeded；RT01概览三列published（逐行ym绑定不退化）
- **u2_gate_baseline**：exit 0：{baseline: pass, protected_original_files: 645, u2_archived_files: 9}（stdout存u2_gate_baseline_stdout_rev3.txt）
- **persistence**：rev3树126文件持久保留（逐件SHA入rev3_tree_manifest.json）；B13三树+B14树零删改保留；rev1/rev2报告对归档revisions/turn13、turn14；原review1未覆写

## 分母（raw 计数）
- B13 三套件：各 6 条 turn-record 共 18（run 检查失败 4/3/0）；B14 rev2：6 条（0）；本轮 rev3：8 条（CE03×3+MT05 2+RT01 1+MT01 2，0）——**合计 32 条**；HTTP200=8/本轮、task.succeeded=6、预期澄清=1，分列不混用；探针断言迭代 1 次（产品零改动）如实计入。

## 演进（B14→rev3）
- `context.py` `370d8db0…(冻结归档)→5c4a53d061829a57…`（**第六授权路径**，rule9 最小补全）
- `fact_guard` `7958e609…→1462005ad4a5e81c…`（行级期绑定+locator 括号段解析）
- `projection` `36ae73c2…→e0ccec5a6acb31bb…`（多月逐月绑定/目录序月份源）
- `runtime` `09a4888d…→4468e22da21b6675…`（概览逐行 ym+scope 诚实降级）
- response/catalog_ext/adapter/conversation 保持 B14 字节。

## 语义边界
四表达式原样判定；两不可满足式（parts_equal_total walker算术/top share×100叶子）保持failed（C20 NF4独立证实）；业务语义结果另列；运行时不读gold/oracle；不改规则求绿。

- context补全仅rule9(new_baseline)路径；『换成6月和7月呢』类覆盖沿用rule5既有继承语义（原样通过真实T2验证）
- catalog_exec_order basis依赖plan.json存在与目录键可读；不可得时退回报告整体口径并如实记录basis
- scope_expanded降级仅作用于品类投影面请求集合；概览三列面无请求集合概念（全月面）不受影响
- MT01真实T2的[06,07]解析来自rule5既有路径（未改动），非本轮新补全面
- rev3探针首轮1次断言笔误迭代如实计入（产品零改动）


## 证据树
rev3 持久根 `output/unified/u2_ce03_r3_20261210T172700/`（126 文件逐件 SHA）；5 棵树全部保留；gate baseline exit 0（645+9）。
