# U2-02 执行报告 rev2：R1-B1 阻断修复（turn14）

- 执行者：session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf，**actual_execution_turn=14**（前次 CLOSED13；审查 U2-02-review-1=fail/C turn20，reviewSHA 64f7c651…）；非自审批，交同一原 flash C 新回合独立复审。

## Blocking U2-02-R1-B1 关闭
verify_fact两段新绑定（在已授权unified_fact_guard.py内）：①单位↔定位列类型绑定——amount/revenue→BRL、orders→count、avg_order_value→BRL/订单、share/rate/mom_pct/late_rate→share|ratio|%，且%仅接受已×100形态（分数直接贴%拒绝）；②category身份绑定——source_field定位行含category列时m11必须携带且与定位行一致（缺/乱均CATEGORY_TAMPERED）、其它metric声明即须一致、非品类行贴category拒绝

**关闭证据（15/15）**：
- X1 category换名(health_beauty→health_care)→CATEGORY_TAMPERED（复现审查反例1）
- X2 amount声明ratio→UNIT_TAMPERED（反例2）
- X3 share声明BRL→UNIT_TAMPERED（反例3）
- X4 share分数贴%无×100→UNIT_TAMPERED（反例4）
- X5 m11缺category→CATEGORY_TAMPERED；X6非品类行贴category→CATEGORY_TAMPERED；X7错列→WRONG_SOURCE_FIELD/VALUE_TAMPERED
- L1-L4合法形态全过：amount+BRL、share+share、share+ratio、share×100+%
- P投影产物全部verify_fact通过+Decimal守恒exact
- 真实回归：CE03原题×3+MT05+RT01全绿（rev2树）

## NF 处置
- **NF1**：分母按原始树重述——三套件各 6 条 POST turn-record 共 18；run 检查失败 T162806=4/T163300=3/T165200=6·6全绿；本轮 r2 套件 6 条全绿；中间代码态 unknown（不补造旧SHA）。
- **NF2**：router 不需要动——本轮零授予、零改动。
- **NF3**：RT01 显示形态断言注记非产品缺陷——不改原 Report/算法；回归 pass。
- **NF4**：两条不可满足冻结式保持 failed（算术已独立证实），业务语义结果另列；未从分母删除。

## Checks（全部 pass）
- **rev2_counterexamples**：15/15：C四反例全转拒+缺category/乱category/非品类行贴category/错列全拒+合法amount-BRL/share-share/share-ratio/share×100-%全过+投影refs全验真+守恒exact
- **old_projection_probe_regression**：B13原20项探针在rev2代码下仍20/20（合法面零退化）
- **real_ce03_x3_rev2**：原题3独立conversation：plan键category_month_2018_06 3/3；报告月份={2018-06}；guard published 133行全verification_ok；HTTP核心行含m01/health_beauty金额/share dp4/category身份；Decimal全量和==856077.86
- **mt05_rt01_regressions**：MT05澄清门+合并+succeeded；RT01概览三列published≥3行
- **u2_gate_baseline**：exit 0：{baseline: pass, protected_original_files: 645, u2_archived_files: 9}（stdout存u2_gate_baseline_stdout_rev2.txt）
- **persistence**：rev2树77文件持久保留output/unified/u2_ce03_r2_20261210T170600/（逐件SHA入rev2_tree_manifest.json）；B13三树与全部原件零删改

## 演进（B13→rev2）
- 仅 `services/unified_fact_guard.py`：`8a5b6608…→7958e609dd1bf23f…`（两段新绑定，详见 JSON blocking_closure）；其余四路径/adapter/conversation 保持 B13 字节（指纹见 JSON）。

## 语义边界
四表达式原样判定；两不可满足式保持failed并已由审查NF4独立证实；HTTP guard.core_numbers真实核心行（含category身份）+Decimal守恒exact为本阶段业务验收面；25/32+16/16=41/48、acceptance_pass=false历史不改；本阶段非正式48成绩。

- 单位列型绑定表覆盖monthly已知数值列尾；未列名尾段走原metric宽集合（logistics显式unit面不受影响）
- %纪律按×100+4dp容差判定；其它形态如实拒绝
- category绑定仅作用于定位行含category列的引用（m11强制携带；其它metric声明即须一致；空category于非品类行允许——旧面兼容）
- 中间代码态unknown如上


## 证据树
rev2 持久根 `output/unified/u2_ce03_r2_20261210T170600/`（77 文件逐件 SHA 见 rev2_tree_manifest.json）；B13 三树+全部原件零删改保留。gate baseline exit 0（645+9）。
