# U2-02 执行报告 rev6：缺plan期权威修复（turn18）

- 执行者：session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf，**actual_execution_turn=18**（前次 CLOSED17；C21 turn21 技术pass 02b1a264… 未采纳为本阶段最终pass；root实锤缺plan回退缺陷）；非自审批。

## Blocking 关闭：缺plan期权威（report自身参数）
verify_fact品类行时期改为SHA绑定report自身fixed_params排序月列表（含重复值）×品类执行块序号（report_params_exec_order，对应原冻结Graph/SQL先a后b固定顺序）；不再读未SHA绑定plan.json/目录key；不可derive→PERIOD_UNVERIFIABLE（绝不回退最大月）

**关闭证据**：
- A（root同fixture缺plan）：May声明May→OK（新basis）；May声明June→PERIOD_TAMPERED；June块双向正确
- B（坏plan.json字节）：May事实仍OK/冒标仍拒（plan不再参与period）
- C（plan key被改compare_2018_06_07）：May仍OK/June冒标仍拒——未知/被改目录key不影响report事实期
- D（合成fixture，标注）：fixed_params缺失/不完整（块数不对应）→PERIOD_UNVERIFIABLE
- 三形态投影逐月绑定守恒：a=b六月65行==856077.86、05/06（977544.69+856077.86）、06/07（856077.86+867953.46），全refs验真；无值匹配猜月
- B1四负控（15/15）+旧投影（20/20）+rev3（25/25）全保持；概览行ym绑定不变

## Checks（全部 pass）
- **missing_plan_authority_probe**：14/14：A缺plan（May OK新basis/冒标拒/June双向）/B坏plan/C错key/D合成unverifiable+三形态投影逐月守恒（a=b/05-06/06-07）
- **prior_probe_regressions**：rev2负控15/15+投影20/20+rev3配对25/25全保持（B1身份单位保护/行ym绑定/范围诚实未回退）
- **rev6_minimal_real**：CE03单月×1+MT01两轮（真实glm-5.4+Doris，自有8774）：逐条公开FactRef核对period与来源行/报告a/b执行序；两棵树如实保留——T181000首跑1项检查失败（projection审计面缺months_bound字段→runtime补字段）T181200复跑全过
- **six_tree_audit_extended**：8树44 turn-record/35独立会话（ce03顶层18+其余17含rev6新增4）；591文件逐件SHA合并manifest
- **u2_gate_baseline**：exit 0（stdout留盘u2_gate_baseline_stdout_rev6.txt，不入changed_files防自指）
- **u2_report_preflight**：exit 0（511→591 raw逐件SHA；留盘u2_report_preflight_stdout_rev6.txt）

## 分母（8树 raw 核算）
- `output/unified/u2_ce03_20261210T162806`：6条 turn-record、5会话、失败run-record=4（B13套件1（首轮真实；guard_response被router剥除+数值面过宽时代））
- `output/unified/u2_ce03_20261210T163300`：6条 turn-record、5会话、失败run-record=3（B13套件2（数值面收窄+guard.core_numbers后；HTTP行缺category时代））
- `output/unified/u2_ce03_20261210T164500`：6条 turn-record、5会话、失败run-record=3（B13套件3（B15曾漏计的独立真实套件；与163300同代同3失败run-record））
- `output/unified/u2_ce03_20261210T165200`：6条 turn-record、5会话、失败run-record=0（B13最终套件（category身份修复后6/6绿））
- `output/unified/u2_ce03_r2_20261210T170600`：6条 turn-record、5会话、失败run-record=0（B14 rev2套件（B1四负控修复后6/6绿））
- `output/unified/u2_ce03_r3_20261210T172700`：8条 turn-record、6会话、失败run-record=0（B15 rev3套件（期间绑定/root四缺陷修复后8/8绿，含MT01两轮））
- `output/unified/u2_ce03_r6_20261210T181000`：3条 turn-record、2会话、失败run-record=1（rev6首跑（3轮；projection元数据缺months_bound字段1项检查失败→runtime补字段））
- `output/unified/u2_ce03_r6_20261210T181200`：3条 turn-record、2会话、失败run-record=0（rev6复跑（3轮全过；最终代码态））

**合计 44 turn-record / 35 独立会话**（18 ce03顶层命名 + 其余17）；business_retries_to_green=unknown（维持撤回）；rev6轮内1次真实失败→修复→复跑如实计入。

## 演进（B17→rev6）
- `fact_guard` `df870757…→1c7de0e7570e5089…`（report_params_exec_order权威+PERIOD_UNVERIFIABLE）
- `projection` `69dab4be…→d27d8be6749842e3…`（列表含重复绑定+删值匹配猜月+冗余块注记）
- `runtime` `4468e22d…→b41ba7aea4d13377…`（审计字段months_bound）
- context/response/catalog_ext/adapter/conversation 字节零变。

## 语义边界
CE03四表达式原样判定；两已知假式继续failed；不改grader/不在runtime读gold；C21技术27/27针对B15代码版本按SHA保留；本次改后source由本rev6链路验证并交C22。

- PERIOD_UNVERIFIABLE为新增诚实拒绝码（参数缺失/不足/块数不对应时）；正常a=b/单月/05-06/06-07形态全部可derive
- 投影同参数冗余执行块按月取首块（a=b双块完全相同查询；首块完整代表当月贡献；冗余块计数入conservation_detail.duplicate_category_execs_skipped）
- rev6树record为rev6_minimal_real.json（3轮合并记录；conversation_id自turn.response提取）
- business_retries_to_green维持unknown（无证不断言）


## 证据树
8 棵树 591 文件逐件 SHA 入 rev6_all_trees_manifest.json（raw 零写入）；B17 原字节归档 `revisions/turn17/`（64560f56…）。
