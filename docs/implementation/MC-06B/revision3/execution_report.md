# MC-06B revision3 执行报告（人读版）——二次真建**成功**（已停写送审）

- 身份：session-5cb03aa6-a334-4544-8668-8f3db16b5a6b（lead，pro，yijing/glm-5.3）。actual_turn=23。**verdict=SUCCESS_STOPPED_FOR_REVIEW**。
- 门：代码签收（`27779fb2…`）+ 唯一新 grant r2（`683e6513…`）+ scope（`c7735d70…`）+ 计划双 SHA + 三模块代码 SHA 复验一致；预检暖库全净（新表/label/READY/canonical 均 absent）。

## attempt1（注入执行）——三语句各一次+注入如期触发

journal：grant_accepted → **label_txn_confirmed_not_found（暖 bootstrap 实战生效）** → txn_precheck → execute_start → **statement_executed×3** → execute_error（注入：第 2 次事务观测抛 `MC06B_INJECTED_POST_INSERT_OBSERVATION_INTERRUPTION`，observation_calls=2，包装 finally 恢复）。注入后状态：表已建、**5391 行/5079 键**、事务 **VISIBLE**（txnId 23487）、**无 READY**（正确——表存在/行数正确不发布）。声明：本地观测中断，非实际网络/崩溃/原子性实测。

## 恢复——未改 CLI verify → **READY**

同 grant r2+同 canonical 目录：实际 SHOW TRANSACTION **VISIBLE**+5391+8 主题精确+绑定 distinct=1+**rowset hash `17979475…`**+June 139/147 全绿 → READY（rc0）。verify/READY manifest 逐字节保全（`43664934…`/`f2a872cc…`；唯一一次 verify 无覆盖）。**post-READY 拒绝**：再次 execute→`ready_immutable_no_rewrite` rc2 零写（journal 追加 grant_accepted 一条如实记录）。

## 构建后新实测（[post_build_measurements.json](../../../Temp/mc_author/MC-06B/revision3/post_build_measurements.json)）

实际 SELECT 完整行集（key,theme,source）：**5391/5079/独立重算 hash=`17979475…`**（=Flash29 独立=预期）；8 主题 **3279/1196/344/149/114/42/199/68** 精确；行级绑定六列每列 DISTINCT=1 值精确+invalid/null=0；**孤儿键 0**；父库资格 **40968**/June **1428**（计数未重扫正文）；June labelled/pairs **139/147** 实际 JOIN。

## 真实写账本与边界

**DDL 2 条+INSERT 1 条**（max=1 尊重）各一次；载入 5391 行；无其它任何写。journal 停写冻结 `0ae8a9a7…`（12 事件全链）。[materialized_fact_binding.json](materialized_fact_binding.json)=READY_AWAITING_INDEPENDENT_REVIEW（独立于旧 PLANNED 合同）。诚实边界：rules_v2 非人工 gold/无 precision；恢复=本地注入非真实故障；**m19_implemented=false**（查询接口未交付）/入口未切换；代码 32 审批不当事实通过。

**状态**：m19_facts_materialized=**true**、recovery_tested=**true**（本地注入恢复）、候选 11、local/legacy 8/20、blocking_findings=[]。清单逐项实算后停写，交同 Flash actual33 独立只读审批；root 签收后下一批 M19 查询+默认入口 20/20 组合联调。
