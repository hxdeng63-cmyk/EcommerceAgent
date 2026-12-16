# U1 冻结用例/采纳 预核报告（接替审查者 C-prime · 实际 turn 2）

- **会话**: session-39801f0a-6649-41a9-829c-9761c8871f5c（同一 live 会话，CLOSED1 保留）· **实际回合**: 2
- **性质**: 仅预核已冻结不再写入的 case/adoption（为与A报告整合并行）；**不是 U1-00 正式审批**；未写 U1-00_review 指针/stage pass；未读/绑定 A 活跃报告；A 代码/探针 7e4 终稿实测未变
- **自有目录**: Temp/u1_review_recovery/U1-00/case_freeze/（本轮全部写入仅此）
- **verdict**: **pass**（仅限冻结用例集/采纳字节及其内部一致性与 validator 行为；阻断发现 0，非阻断观察 3）

## 1. 采纳与作者链（全部实测重算）

| 件 | SHA256（本轮实测） | 结果 |
|---|---|---|
| evaluation/unified/cases/freeze_manifest.json | 55def0f67d34be1d596fc33af032d860885cd0892e215cf2e446eea4861b22d3 | 与派发值一致 |
| Temp/u1_support/support_report.json（B CLOSED2） | 25553ee23782d6cc3109af85bf024103556248f05d8d9dfaed1f617c3e89c0ae | 与派发值/采纳绑定一致 |
| docs/implementation/runtime/U1_case_freeze_adoption.json | 1e506be26f64fc320baddb7453988226012e67c9619a8dd508a0cedba1a0603b | business_results=not_run、self_reference=false |
| pre_review-3 / adoption_validation / command_record | fe9ce868… / 805a7c06… / c47d1f5b… | 采纳绑定三件全部实SHA一致 |

B新会话 session-a7d460d9（CLOSED2）：candidate_author_turn=1、元数据修订 turn=2；原B旧会话 turns1-4 CLOSED / turns5-6 中断未累计为 turn7，修正在原字节留档（process_failures_preserved）。

## 2. 结构核验（我的独立脚本，exit 0，41 checks）

- files[] 11/11 当前磁盘字节 == manifest 绑定 SHA（含 cases.json=8fa0cede…、schema=9972a2ca…、design=5a10580d…、oracle 三件、两快照、validator=89aef7ef…）
- 48 例 canonical SHA（sort_keys / ensure_ascii=False / 紧凑分隔符）逐例复算 == freeze_manifest.case_fingerprints
- **两份逐例 SHA 集完全相同**：freeze_manifest.case_fingerprints 与 manifest_draft.cases_sha256 逐例相等（48/48）；validator 冻结模式读 case_root 内 manifest_draft（input_root 实证为正式树），未落回 Temp 候选
- 分组实际分布 routing12+multi_turn12+cross8=**正常32**；fault8+compat8=**治理16**；阈值 30/32、16/16（失败固定留在分母内）
- 5 硬项在场：RT-01/RT-04/RT-07/MT-09/CE-01；三能力真成功路由 = commerce_analysis/knowledge/research，期望状态均 [succeeded]；CE-01 混合 [succeeded]；MT-09 跨重启完成上下文占位绑真实 m10 比率 (-0.1243) + api 锚
- 两快照字节 == live 源（contract 7e4b… / legacy abf325e8…）；manifest_draft 映射恰两条新契约源且 frozen_sha256==快照实测；旧保护源保持原路径原SHA
- 正式树与 B Temp 原件 **10/10 逐字节一致**（含 validator 与 root 复制版本同字节）

## 3. validator 真实运行（命令与退出码）

1. **正控**：validate_cases.py --case-root evaluation/unified/cases --source-map evaluation/unified/cases/freeze_manifest.json --result-out <自有> → **exit 0，0 errors，15 checks**，input_root=正式目录
2. **47例负控**：完整复制正式树到自有目录 → 仅在副本 cases.json 删除 U1B-RT-02（48 改为 47）→ 对副本运行 → **exit 1，5 errors**（cases!=48 / 组计数错 / oracle绑定集错 / 逐例哈希错 / cases.json 文件SHA错），input_root 明确=我的副本；负面断言零删改，结果原样保留
3. 运行前后正式树+Temp输入 15/15 字节不变

## 4. root findings 映射审计（抽样实核，不只信 helper/validator）

- **MT10**：月份继承支持(2turn) + seller_state 真实不支持——锚定 planner.py 实字节符号（用户明示州 / logistics cohort 仅单月，实测在文件内）+ QUESTION_CATALOG，非「无oracle=不支持」复活
- **CI07**：旧 /api/task 仅 {status, thread_id}，绑 contract_legacy_compat abf325e8 符号；8772 不受影响
- **CE04**：官方现行帮助文档，判据「运行期实际取得版本/日期须>2018、不得认定为2018制度」（不伪同期）；staging 卡片 d31ed556… 指针实测命中
- **CE07**：双分支判据冻结前固定（insufficient 3 required+2 forbidden、verified_with_source 3 forbidden、语义核验须 agent-assisted 标注）；**cases.json 全文唯一「运行期…改题」命中是禁止性表述**——无运行期改题许可；strike manifest f119940e… slug/status 实测命中
- **CI06**：失败/取消/复用不泄漏许可——绑 7e4b 的 EXECUTION_SETTLED+TurnFifoRule（与我 CLOSED1 运行时闭合一致）+ PLAN_review-2 子串实测命中
- **数值gold**：绑定真实 m5_source_oracles（baa0a7fc…，绑定内全值）指针（2018-06：856077.86 / 6099 / 140.36 / full_in_sample），单位在 fact_bindings（BRL / orders / BRL每单 / 比值% / date）

## 5. 非阻断观察（交 root 知悉，不改题）

1. **CF-N1**：CE-07 JSON 枚举 required+forbidden 共 8 条，B 文档措辞「七项举证」——计数口径差异；冻结 JSON 字节为准，无行为缺口
2. **CF-N2**：manifest_draft files[] 保留 Temp 路径身份（作者 manifest 身份），root manifest 以 case-root 路径重绑——设计如此，validator 冻结模式实证不落回 Temp
3. **CF-N3**：B 报告 default 模式 14 checks 与冻结模式 15 checks 并存——模式差异已由 B 文档化，本轮冻结复跑 15/0 与其一致

## 6. 范围限制（如实）

- 采纳声明 business_cases_executed_by_adoption=0，本预核也未运行任何业务链：**32 正常场景仍需后续真实统一能力链路**；机制 fixture/快照 oracle 不是业务成绩、不是人工金标
- 非 U1-00 正式审批；A 活跃报告未读未绑定；旧C负面发现与我 CLOSED1 复核原样保留，107 项机制检查未无理由重跑
- 零 LLM/SQL/RAG/外网；写入仅限自有目录；正式 cases 树与 B 输入字节全程未动

—— 审查者 C-prime（同一 live 会话）· flash · actual_turn=2 · 完成停写，结束实际回合
