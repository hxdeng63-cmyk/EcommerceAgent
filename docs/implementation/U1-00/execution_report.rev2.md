# U1-00 执行报告 rev2（实施者 A）—— B1 角色分桶预算 + CLARIFY-PERMIT 执行收口 修复回合

- 执行者：实施 A（原生 DSH-pro，唯一生产代码写入者）；会话 `session-68b51077-…`（job `hub-33-mxbvbfo1`）
- 回合：**第 2 实际执行回合**（root 已核第 1 回合 CLOSED；flash C 预审 `U1-00-pre-review-C-1` 第 3 回合 CLOSED 后派发本修复）
- 输入：[reviews/U1-00_pre_review-1.json](../../reviews/U1-00_pre_review-1.json)（blocking `U1-00-PRE-B1` + N1..N6）、[runtime/U1-00_execution_settled_contract_supplement.json](../runtime/U1-00_execution_settled_contract_supplement.json)、[Temp/u1_root_findings/clarification_repro/result.json](../../Temp/u1_root_findings/clarification_repro/result.json)
- 写入停止：2026-12-06T22:30:16+08:00；结构化数据见 [execution_report.rev2.json](execution_report.rev2.json)

**rev1 全部 17 文件字节已由 root 封存**（[archive 索引](../runtime/U1-00_pre_review_source_archive.json)）；本轮仅修订 4 个计划内文件（实测 same-path 对比恰为该 4 个），turn1 报告与全部 rev1 证据原字节保留，C/root 证据零触碰。

## 必修1 · U1-00-PRE-B1：角色分桶预算（已修复并实测）

`agent/unified/contract.TurnBudget`（**唯一权威实现**，P11 断言模块内具备 `charge_chat` 的类恰 1 个；U1-02 必须复用、禁止第二套）：

- 分桶：`supervisor=4`、`business_knowledge=2`、`web_research=2`、`commerce_analysis=2/子任务`（复合键 `commerce_analysis:<真实child_task_id>`，nonce/大小写/空白变体被 ID 正则拒绝）；每 turn 最多 **2** 个 Commerce 子任务（首次扣账自动登记或 `register_commerce_child` 预登记）；全 turn 总额 12。
- 同锁原子顺序：①分桶 →②总额 →③子任务登记 →④扣账+台账；**任何拒绝零副作用**（余额/分桶/台账不变、不触发传输）。未知 role / commerce 缺 child / 坏 ID → `ValueError`；超限 → `BudgetExhausted`。失败已扣不退（无退款 API）。

P6 rev2 断言（[seams_probe_result.rev2.json](probes/evidence/seams_probe_result.rev2.json)，71 checks 全过）：
第5次 supervisor 在全局尚余 8 时被拒；两个真实子任务各 2、各第 3 被拒；第 3 个子任务被拒；真实角色分布 **4+2+2+2+2=12** 恰用尽；24 线程×3 竞争恰 4 过无负余额；扣账后传输失败仍计数；API 误用 4/4 拒绝。**rev1『同 key 连调 12』口径废弃**（原因=PRE-B1，旧证据原样保留，未靠删断言变绿）。P7 同步更新：planner 侧扣复合桶。

## 必修2 · ROOT-U1-00-CLARIFY-PERMIT：执行收口（已修复并实测）

- `TaskState.TERMINAL` 四状态与状态机**逐项不变**（P6/P11 机械比对仍过）；新增 `EXECUTION_SETTLED = 四终态 ∪ awaiting_clarification`。
- `PermitReleaseRule.may_release = runner真实退出 ∧ 持久状态∈EXECUTION_SETTLED`（单一权威 predicate；观测点=持久行状态 store 实读 ∧ runner 收口信号；事件/限频仅兜底）。
- `TurnFifoRule`：活跃执行 = runner未收口 ∧ state∈{queued,running,awaiting_clarification}；澄清挂起（已收口）不持执行许可/FIFO 槽、`may_admit_next_reply=True`——下一条用户补充可进入，不锁死会话。不自动取消、不改写悬挂状态。

P12 真实冻结 Worker 生命周期证据（[worker_lifecycle_permit_result.json](probes/evidence/worker_lifecycle_permit_result.json)，20 checks 全过；真实 CommerceWorker/TaskStore/EventStore/AtomicStore + fixture runner）：

| 用例 | 结果 |
|---|---|
| A counterexample：clarify decision → 持久 awaiting_clarification + future 完成 | **加载 root 封存 rev1 契约实测 may_release=False（bug 复现）**；rev2 规则=True，台账释放 |
| B awaiting + runner 未退出（真实观察者路径发 plan_clarify、runner 阻塞收尾） | held / is_execution_active=True；退出后释放 |
| C queued/running/cancelled+未退出 | 全部拒绝；cancelled+退出释放；running+cancel 标志 held |
| D 挂起不锁会话 | 状态原样保留（非终态如实、无伪成功）；may_admit_next_reply=True；容量承接下一提交 |

真实调度与澄清续接端到端归 U1-01/U1-03（本阶段 fixture 边界已明确标注）。

## C 预审 N1..N6 结转（已登记 [ownership_and_budget_seams.md §6](ownership_and_budget_seams.md)）

N1 生产 ToolPolicy 类+重跑断言、N2 子层拒绝扩散断言、N3 显式 StateBackend 不落盘、N4 真实 planner/runner+生产传输四断言 → **U1-02**；N5 `TaskStore.create_or_reuse` 为去重唯一权威、契约键仅辅助 → **U1-01**；N6 180s 截止复用同一预算实现 → **U1-02**。

## 命令与退出码

P6-P10 rev2（exit 0 / 71）、P11 rev2（exit 0 / 44）、P12（第 1 次 exit1=动态加载 rev1 契约缺 sys.modules 注册，修正后 exit0 / 20；字段命名歧义修正后复跑 exit0）、P0 冻结终验（exit 0 / 205）。

## 状态（如实）

- **ready_for_review = false**；阻断 = **awaiting_root_case_adoption**：B 正在 `Temp/u1_support/` 冻结前修订（A 零触碰、不读作正式）；root 待 B 刷新对最终契约 SHA 的引用后采用落盘；届时 A 只补采用引用，不改正式 48 例/判据。
- 契约当前 SHA：`agent/unified/contract.py` = `7e4b807816d8…fbc8a8`（34532B）；B 以此为准刷新。
- 下一审批：回**同一 C 复审上下文**（U1-00-pre-review-C-1）复核两项必修；A 不自批、不推进 U1-01。
- 约束：未 commit/push、未清数据、未重启服务、未升级依赖、未读密钥/思维链、零业务 LLM/SQL/RAG/外网、未派 subagent、未动 root 台账与 C/root 证据、未撤销他人修改。
