# MC-06A revision4 执行报告（人读版）——BLOCK-4 首次建库 bootstrap 修复

- 身份：session-5cb03aa6-a334-4544-8668-8f3db16b5a6b（lead，pro，yijing/glm-5.3）。actual_turn=20。
- 门：review-2 fail（`2c516849…`，BLOCK-1/2/3 已确认关闭+独立 rowset 相等）+ root 拒收（`7c9069df…`）+ 演进授权（`f0f97dde…`）+ 冷探针（`369706e5…`）+ 独立行集（`4b0efa58…`）复验一致。

## BLOCK-4 根因与修复（严格判别，不再让 FakeDb 跳过真实接口）

根因：派生库不存在时 `SHOW TRANSACTION` 抛 1105 `Unknown database <derived>`，旧码一律当观测失败→CREATE 永不可达。修复五级判别（[m19_bootstrap.py](../../../services/commerce_metric_expansion/m19_bootstrap.py)）：

| 观测结果 | 判定 | 动作 |
|---|---|---|
| SHOW DATABASES 自身失败 | 观测失败 | 零写 NOT_READY |
| 库确认不存在 ∧ 异常文本**绑定本库名** Unknown database | 确认不存在 | fresh 候选（仍须无既往尝试） |
| 库存在 ∧ `transaction with label … does not exist` | 服务端明确 label 无事务 | NONE（暖实测语义） |
| 网络/权限/语法/任意未绑定 1105 | 观测失败 | 零写 NOT_READY |
| 既往写尝试（journal）/表存在无事务 | 不确定/非首次 | 零写（NONE_WITH_PRIOR/NONE_TABLE_PRESENT） |

既有边界全保留（PREPARE/COMMITTED/UNKNOWN 零写、ABORTED 不自动重导、VISIBLE 只读恢复、READY 不可重写、canonical 目录、grant 全绑定、verify 无收据不发布）。

## 实际冷/暖只读接口（本轮新实测，零写入）

[coldwarm_probe.json](../../../Temp/mc_author/MC-06A/revision4/coldwarm_probe.json)：**冷**——`SHOW DATABASES LIKE <derived>`=0 行；SHOW TRANSACTION→1105 绑定库名。**暖**——父库 1 行；同 label 查询→1105 `transaction with label … does not exist`（**关键发现**：该 Doris 对 label 不存在抛特定错误文本而非空行集——产品第③类分类据此实现）。安全摘要（类型/errno/token），无凭据/评论输出。

## 测试 32/32（单模块，未跑旧 67）

BLOCK-4 新 5 例：库不存在→**CREATE DB+TABLE+INSERT 各一次→READY**；库存在新 label→fresh；表存在无事务→零写；既往尝试+库缺失→非首次零写；未 READY 既往→NONE_WITH_PRIOR。观测矩阵：SHOW DATABASES 网络错/SHOW TRANSACTION 超时/不相关 1105→零写。FakeDb 对齐实测接口语义（不再静默跳过）；双跑冻结 mock 不变；过程失败如实保留（fixture 语义修正+类头事故补回）。

## 真实只读 dry-run（run `0dd06a6c0f0f`）

权威基线全中（40968/5079/**5391**；June 1428/139/**147**）；rowset `17979475…` 四轮+独立复算一致；**复用声明**：规则/父 DV 未变，未重扫语料——业务值复用 root 基线+Flash29 独立行集（`4b0efa58…`）。新计划 canonical `103888d7…`（含 bootstrap 模块完整代码 map）；verify=NOT_BUILT；execute 无 grant exit2 零触库。

## 状态

m19_implemented=false；m19_ddl_executed=false；database_write_grant_issued=false；候选 11；local/legacy 8/20；blocking_findings=[]。清单逐项实算后停写；同 Flash actual30 仅复核 BLOCK-4 与受影响路径；通过后 root 再签 MC-06B 真执行 grant。
