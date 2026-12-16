# MC-06B revision2 执行报告（人读版）——INSERT 方言修复+新计划（零数据库写入）

- 身份：session-5cb03aa6-a334-4544-8668-8f3db16b5a6b（lead，pro，yijing/glm-5.3）。actual_turn=22。
- 门：Flash31 fail（`a764949b…`）+ root 拒收（`294478c4…`）+ 两源演进授权（`8927cd51…`）复验一致；**旧 grant 已用尽，本轮零真实写入**；成功变体取自修复生成器的实际新 plan（非手改示例）。

## 方言修复（仅 [build_plan 的 insert_sql](../../../services/commerce_metric_expansion/m19_rules_build.py)）

`) x(rk, theme)` → `) x` + 外层 `SELECT x.review_key AS rk, x.theme AS theme, …`（列名承自 UNION 首支）——闭合 attempt1 `Do not implemented(line 22)` 根因。守卫/状态机/grant/READY/verify 零改动；规则谓词/资格/多标签/source 语义不变；INSERT 列位同原合同。归一化差异仅 literal（新 run/table/label+方言列引用；create_database SHA 不变）。

## 真实只读验证（[assembly_and_validation.json](../../../Temp/mc_author/MC-06B/revision2/assembly_and_validation.json)）

从**修复生成器的草稿计划**提取新 SELECT 体（非手改）→ 实测：**5391 对/5079 键/rowset hash `17979475…`=Flash29 独立行集原件** ✓；EXPLAIN ok（227 行）；full 40968/June 1428（最小计数——未重扫正文）；**旧失败表 0 行/旧 label 无事务/无 READY 保持**（未 DROP）。

## 新计划（run `0b5eedc0ffee`）

物理 `1b18deb8…`/canonical `a63e6fd1…`；目标 `…_m19v1.dwd_rt_rc2_0b5eedc0ffee`；三模块当前代码 map+逐条语句 SHA+expected（40968/5079/5391；June 1428/139/147；rowset 不变量）；execution_output_dir=canonical 公式（**本轮未创建**——实测 absent）；不自授写权限（grant 需求清单内嵌待 root 签）。

## 测试与隔离

32/32 一次通过（未跑旧 67；无源码字符串镜像测试）；测试前后冻结字节不变（两 mock/旧 canonical journal/attempt1 记录实测 True）；草稿在 revision2/scratch——FakeDb/grant/journal 零写入 future namespace。过程缺陷 1 处如实（11 列解包）。

## 状态

m19_facts_materialized=false；recovery_tested=false；m19_implemented=false；prior_attempt_ddl_executed=true 但 **this_revision_db_writes=0**；new_execution_grant_issued=false（旧 true 已用尽）；候选 11；local/legacy 8/20；blocking_findings=[]。清单逐项实算后停写：同 Flash32 差异审（只读 SQL 与代码/计划差异，不运行新 run execute 模拟）；root 签新 grant 后 Pro23 真建+故障恢复，Flash33 验事实。旧 grant 与失败对象永不冒充新成功。
