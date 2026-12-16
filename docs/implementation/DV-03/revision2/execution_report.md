# DV-03 修订 2：闭合 DV-03-BLOCK-1 与 root 纯函数复现

- stage：DV-03（revision 2）　producer_session：session-417bdda1-37df-4c0c-a0fb-7da141c99185（glm-5.4 / pro）
- actual_turn：21（DV-03 首轮 CLOSED20；会话公开采样「preparing turn 21」；以 root 公开 CLOSED 回合核验为准）。
- ready_for_review：true（未自批）。已停写。机器可读版：[execution_report.json](execution_report.json)；指纹清单：[evidence_manifest.json](evidence_manifest.json)（最后生成，逐项字节比对见 `evidence_manifest_post_check.json`；**不含** root 动态 `DV_ROOT_NEXT.json`）。
- 依据：独立否决 `2e568308…`、停写旧源归档 `f75e9ba9…`、root 控制复现 `5f5fd7c0…`。原 DV-03 交付（除 revision2）、旧 Temp 驱动与运行快照、DV-02 源/已签仓字节不变。

## 结论

**两项阻断在源冻结后的一次真实重演练中闭合（epoch 19→20，构建前后源 SHA 相同）。** F1 发布、F2 中断恢复、F3 回退全部通过；生产主库/活动文件/DV-02 候选前后一致（10/10）。

**同时如实记录一次生产视图误写事故**（见下文"事故"）：本回合一个演练探针曾改写生产 `commerce_dw.m4_v_order_scope`，已按备份字节精确还原并加守卫。

## 修复一：诊断别名误绑 D04 列（DV-03-BLOCK-1）

候选 DWD 的 `rep_review_score` 已是 D04、旧 MAX 在 `rep_review_score_max`。原逻辑只按库名改写，诊断别名 `rep_review_score_dwd_max` 读到 D04 列 → 自比较恒 0。

- `candidate_has_rep_max`：`DESCRIBE` 目标 `dwd_fact_order` 核对实际 schema。
- `transform_diagnostic_alias`：只精确匹配 `` `internal`.`db`.`alias`.`rep_review_score` AS `rep_review_score_dwd_max` `` 一处——候选有 `rep_review_score_max` 时改读该列；旧库无该列时保持 `rep_review_score`；其它 `rep_review_score` 引用不动；多于一处拒绝。
- `assert_published_def_diag_alias`：发布态定义文本断言（库==目标；列==`rep_review_score_max` 当且仅当目标有该列）。计划生成、门关核验、回退后三处断言。

**经视图真实核验**（发布态 `m4_v_order_scope`）：

| 态 | 代表评分 vs 旧 MAX 差异 | 方向（D04 差评/ MAX 好，反） | 候选 DWD rep vs D04 |
|---|---|---|---|
| 发布后（F1 epoch 19） | **113** | 57 / 0 | **0** |
| 恢复后（F2 epoch 20） | 113 | 57 / 0 | 0 |
| 回退后（F3，旧库无新列） | 113 | 57 / 0 | — |

计划统计 `diag_alias.rewritten_to=rep_review_score_max`；`diag_alias_bound_correctly=true`；回退后 `alias_restored_to_old_column=true`。

## 修复二：分类器接受 WHERE 1=0（root 探针）

"列清单 + 物理引用集合"接受错误筛选。改为 **AST 规范化严格比较**（`sqlglot` doris 方言，`sql_guard` 已 pin）：去视图头库名（单独比较）、去冗余自别名、去回显补的表/伪 catalog 限定（仅"回显 vs 书写计划"比较时）、标识符去引号。`new` ⇔ 引用集合==计划 ∧ 含目标库 ∧ AST 相等；`old` ⇔ 引用集合==备份 ∧ 不含目标库 ∧ AST 相等；否则 `unknown`。

- 9 个视图的合法计划 ↔ 回显全部判 `new`。
- 10 类变异全部判 `unknown`：**WHERE 1=0（root 探针形态）**、WHERE 1=1、HAVING、DISTINCT、LEFT→INNER JOIN、MAX→MIN、MAX→SUM、GROUP BY 丢弃/改列、聚合表达式 +1、目标库改为其它候选。
- **真实演练库**：把 `m4_v_order_scope` 替换为语法合法的 `+ WHERE 1=0` 定义（0 行）→ 分类 `unknown`；**rollback 拒绝覆盖**；recover 对 released journal **显式报告漂移**（`live_drift_unknown=['m4_v_order_scope']`，无写入）；门保持 closed；读被拒；恢复已核定义后 recover 前进，最终回退到旧态。

## 事故披露：生产视图误写与还原

**发生了什么**：一次演练探针用**未限定库**的 `CREATE OR REPLACE VIEW`，而连接无默认库 → 落到 `commerce_dw`，把生产 `m4_v_order_scope` 改成指向候选且含 `WHERE 1=0`（U3 runtime 读该视图会得 0 行）。

**发现**：重置演练库时生产定义含候选引用与 `WHERE 1=0`；随后与 DV-03 前 `prod_state_before` SHA 比对确认。

**还原**：从 `epoch_0001` 备份（sha `7b1a62dd…` == DV-03 前生产 sha）取原文，显式 `` CREATE OR REPLACE VIEW `commerce_dw`.`m4_v_order_scope` `` 还原；live sha == 前值；99,441 行。之后全量核对：9 视图 sha == DV-03 前、7 派生文件 == 前、active 不变、DV-02 签收源/manifest 不变、无 GRANT 变化。

**暴露窗口**：约 22:39–22:45（本回合内）；无数据写入；未观察到业务请求。

**根因修复**（均在 `release_ext.py`，有测试）：`retarget_view_ddl` 任何模式都输出**库限定**头；`assert_ddl_targets_namespace` 执行前守卫（DDL 视图库 ≠ 命名空间即拒）；演练连接 `database=演练库`；重发布守卫（pointer 已指向目标即拒，否则"旧"备份实为新态）。`TestDdlNamespaceGuard` 4 项锁定。

## 其它修复

- 分类器 old 分支曾错误要求"含目标库"→ 修正为"不含目标库"。
- 重发布守卫（见上）。
- recover 对 released/rolled_back journal 仍分类 live 并报告漂移。

## 真实 vs 受控

- **真实**：演练库 DDL/DML（仅 `commerce_dw_dv03_rehearsal`）、发布态/回退态经视图诊断 SQL、WHERE 1=0 篡改真实应用并拒绝、生产状态前后实算。
- **受控**：`fail_after` 注入；分类器变异矩阵（纯函数）。
- **按 SHA 复用**：M4 corpus/index 内容与 ID 映射证据（DV-03 首轮），无重嵌入。

## 测试与门禁

DV-03 30 项（新增 18）+ DV-02 回归 50 项 = **80/80**；历史完整性门禁 PASS。完整 48 例按约定集中到集成发布候选节点。

## 激活前仍待完成（未闭合）

生产 M4/KB 发布器 gate/journal 联调；生产 D06 目录 journal 兼容（`doris_client.snapshot_versions`）；生产 CLI 包装与 `--state-dir` 守卫；完整 48 例。**本次是局部修复 + 隔离演练，不是生产切换完成。**

## 局限

- 演练库 `m4_v_review_evidence` 的主库元数据表在演练库不存在 → index_ready=0。
- 回显规范化依赖 sqlglot doris 方言；新 SQL 形态须扩展规范化并保持变异仍被判 unknown。
- skip_reload 伪 `ROW_COUNT_MISMATCH` 为 DV-02 已披露旧局限，保留。

## 收尾

写完即停，交原 Flash 复审。未切换、未激活、未提交 git；旧库与所有尝试保留。
