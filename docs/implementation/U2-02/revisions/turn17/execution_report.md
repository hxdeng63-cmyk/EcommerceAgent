# U2-02 执行报告 rev5：记录修复第二轮（turn17）

- 执行者：session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf，**actual_execution_turn=17**（前次 CLOSED16；C21 turn21 技术pass 02b1a264…被root机械门拒后 rev4 记录修复再经 root 语义预检指出两处元数据缺陷）；非自审批。

## 勘误（逐条版本化）
- **E1**：B13报告与B15报告均声称B13-era为『三套件/18条turn-record』——漏计 output/unified/u2_ce03_20261210T164500（独立真实套件，77文件，6条turn-record） → B13-era实为四套件24条；全历史分母=38（非32）
- **E2**：B15 evidence_tree.retained_attempt_trees 五项路径含解释后缀→非真实路径（root机械门拒绝） → 本rev4六项均为真实仓内目录字符串；注记移annotation独立字段
- **E3**：B15分母表『T162806=4/T163300=3』实为失败run-record数而非失败检查数（原始检查失败数：162806=10[3×3+1]、163300=3、164500=3、165200/r2/r3=0） → 两种口径分列留档，不再混用
- **E4**：rev4报告 distinct_conversation_ids=18 仅计顶层 ce03_run1/2/3 的ID；MT05/RT01/MT01回归会话ID嵌于 $.turns[*].response.conversation_id，被audit记null漏算 → 31为全部query会话计数；18单列为ce03_conversations子计数；rev4审计与报告字节已归档revisions/turn16/
- **E5**：rev4及更早报告 business_retries_to_green=0 为无证断言——六套件经历失败后重跑且中间代码未全部快照（164500与163300同代），无法证明累计零重试 → 撤回该断言改 unknown+局限声明；另列『rev3最终套件8条接口一次执行、测试脚本期望映射更正一次』；所有实际失败与迭代记录保留

## 六棵树真实分母（逐根raw核算，38条turn / 31个独立会话）
- `output/unified/u2_ce03_20261210T162806`：6条 turn-record、5个会话、失败run-record=4（B13套件1（首轮真实；guard_response被router剥除+数值面过宽时代））
- `output/unified/u2_ce03_20261210T163300`：6条 turn-record、5个会话、失败run-record=3（B13套件2（数值面收窄+guard.core_numbers后；HTTP行缺category时代））
- `output/unified/u2_ce03_20261210T164500`：6条 turn-record、5个会话、失败run-record=3（B13套件3（B15曾漏计的独立真实套件；与163300同代同3失败run-record））
- `output/unified/u2_ce03_20261210T165200`：6条 turn-record、5个会话、失败run-record=0（B13最终套件（category身份修复后6/6绿））
- `output/unified/u2_ce03_r2_20261210T170600`：6条 turn-record、5个会话、失败run-record=0（B14 rev2套件（B1四负控修复后6/6绿））
- `output/unified/u2_ce03_r3_20261210T172700`：8条 turn-record、6个会话、失败run-record=0（B15 rev3套件（期间绑定/root四缺陷修复后8/8绿，含MT01两轮））

**合计38 turn-record / 31独立会话**（18 ce03顶层 + 13回归嵌套）；B13曾报18、B15曾报32——均漏计164500；rev4曾报18会话——漏算嵌套回归ID；失败检查总数 10/3/3/0/0/0。

**business_retries_to_green = unknown**（撤回rev4零重试断言：六套件经历失败后重跑且中间代码未全部快照）；rev3最终套件8条接口一次执行、测试脚本期望映射更正一次；所有实际失败与迭代记录保留。

## 记录修复面
- 六真实目录串入 retained_attempt_trees；注记移 `annotations` 独立字段；合并 manifest 511 文件逐件 SHA（raw 零写入）；B16(rev4) 报告+审计原字节归档 `revisions/turn16/`（7548f3d7…）；review1/review2 原件未覆写。
- **源字节零变**：六授权路径+adapter+conversation 与 B15 指纹逐一比对零漂移；零 SQL/零 LLM 重跑（C21 技术证据按 SHA 复用）。

## Checks（全部 pass）
- **six_tree_raw_audit**：逐根读取6棵树真实query turn记录（38条；31个独立conversation_id=ce03顶层18+回归嵌套13，locator级复算与root观察一致；HTTP 200逐条留证；task状态留证）——164500确认为独立真实套件非重复拷贝
- **source6_zero_drift**：六授权路径+adapter+conversation当前字节与B15指纹逐一比对=零漂移
- **b15_archive**：B15报告对字节原样归档revisions/turn15/（sha=4d92dd28…）；review1/review2原件未覆写
- **rev4_manifest**：六树合并manifest 511文件逐件SHA+bytes（纯审计新增；raw零写入）
- **u2_report_preflight**：python -X utf8 ops/dsh/u2_report_preflight.py U2-02 → exit 0（stdout留盘probes/evidence/u2_report_preflight_stdout_rev4.txt；内含本报告SHA故不入changed_files防自指循环；B15缺陷期失败输出留u2_report_preflight_B15_defects_evidence.txt）
- **u2_gate_baseline**：python -X utf8 ops/dsh/u2_gate.py baseline → exit 0（stdout留盘probes/evidence/u2_gate_baseline_stdout_rev4.txt；同理不入changed_files）

25/32+16/16=41/48、acceptance_pass=false历史不改；非正式48成绩；本轮零新业务测试；不伪称新测试成功；修正均为追溯勘误。
- mt05/rt01记录早期树未存顶层conversation_id字段（rev5审计已按 $.turns[*].response.conversation_id 嵌套提取，31全量）
- business_retries_to_green=unknown：六套件经历失败后重跑且中间代码未全部快照（164500与163300同代），累计重试次数无法无证断言；rev3最终套件8条一次执行+1次测试脚本期望映射更正如实单列
- 本轮未重跑任何SQL/LLM；C21技术结论按SHA复用，其审查表对32的结论不当权威（以raw原件为准）
