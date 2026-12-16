# U1-03 执行报告 rev2（turn12：阻塞解除后全量验收）

- 会话 `session-0ff5c6be…` 第 **12** 实际回合。前置复核：TUN 已关（embedding 域名真实公网解析）+ root 已 adopt adapter 演进 → **gate baseline pass 645 exit 0**（本回合实跑）。非自我批准。

## 全量 12 例（真实 glm-5.4 Planner + 真实 Doris；91 checks，90 过）

**11/12 例全过**（全部数值真实 Doris 核验）：
- MT-01/02/03/04/06：覆盖/继承/并集链（0.6056338…、0.0938177…、0.1369636…、14139 并集、0.1656534954…）
- MT-05：T1 真实澄清不猜月份 + T2 跟进补齐 0.0999176954…（**CLARIFY-PERMIT 实证**）
- MT-07/09：coref 绑定（-0.1243），MT-09 为**真实子进程重启续接**（不同 pid 自持久上下文）
- MT-10：卖家州 unsupported 显式拒答（继承来源可审计）；MT-11：同题复用同 task 同 sha 零新 SQL
- 交错段（A/B 同题互不复用）+ 恢复段（fixture 分类如实：真实进程死亡→interrupted 零重放）+ 机制 17/17

## ⚠ MT-12 T2：冻结输入矛盾（三重真实实证，交 root/C 裁决）

1. T2「换成7月呢」→ planner `status=clarify`（AMBIGUOUS_METRIC）：**目录 month_overview 键仅覆盖 2018-06/2016-09，无 2018-07 单月概况键**；
2. 显式三指标问法探针 → 同样澄清（同因）；
3. 唯一 2018-07 相关键 compare_2018_06_07 → **succeeded** 但报告含 867953.46/6159 而**无 140.92（AOV）**。

结论：冻结 oracle（换成7月→867953.46/6159/140.92 succeeded）在当前冻结 planner+目录下**无可执行路径**——planner 行为是正确目录纪律（目录外问题显式澄清、不任意 SQL 充数），conversation 面正确透出 pending_clarification。本方无权改冻结判据/目录 → 如实 false，裁决后零代码或仅 resolver 微调即可补绿。

## 交付与 SHA

- rev1 原字节已归档：[rev1.json](docs/implementation/U1-03/execution_report.rev1.json)=`e0e0f40a…` / [rev1.md](docs/implementation/U1-03/execution_report.rev1.md)=`fa2071fb…`
- 本轮绑定证据：[20261209T152611](docs/implementation/U1-03/probes/evidence/multiturn/20261209T152611/multiturn_result.json)=`5a075ebd…`；scratch 探针 `7d2b3f8f…`/`1a6fa955…`（compare report=`3aebb0c0…`）
- 新报告：[execution_report.json](docs/implementation/U1-03/execution_report.json)（= rev2 副本等字节）/ [execution_report.md](docs/implementation/U1-03/execution_report.md)
- 生产代码零改动（context/conversation 与 rev1 字节一致）；全部历史运行目录持久保留。

**ready_for_review = false**（11/12 + 冻结输入矛盾实证）。停写，结束 turn 12。
