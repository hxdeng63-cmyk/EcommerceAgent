# MC-06B 执行报告（人读版）——首次真实建设 attempt1 真实失败（已停写）

- 身份：session-5cb03aa6-a334-4544-8668-8f3db16b5a6b（lead，pro，yijing/glm-5.3）。actual_turn=21。**verdict=FAIL_HONEST_STOPPED**。
- 门：MC-06A root 签收（`0f8b5eac…`）+ 精确执行 grant（`5e0e3808…`，max_insert_invocations=1）+ scope（`a1fc4693…`）+ 计划双 SHA + 三模块代码 SHA + 污染 incident（`a9ae550e…`）全部复验一致；预检 first_time_clean=true。

## attempt1（原 cmd_execute+真实连接+唯一允许的注入包装）

- **第 1/2 条成功**：CREATE DATABASE（派生库实测存在）+ CREATE TABLE（`dwd_rt_rc2_0dd06a6c0f0f` 存在）。
- **第 3 条真实失败**：INSERT SELECT → Doris `1105 Do not implemented(line 22, pos 2)`；表实测 **0 行**。
- **注入未发生**（如实）：注入点设计在三条语句全部成功后的第二次事务观测——实际失败先于注入（observation_calls=1=precheck）；包装函数 finally 已恢复。
- journal 事件链：grant_accepted → derived_db_confirmed_absent → txn_precheck → execute_start → statement_executed×2 → execute_error（停写冻结 SHA `df32a067…`）。

## 根因（只读诊断闭环）

已批 SQL 的派生表列别名 **`) x(rk, theme)`** 为 Doris 4.1.5 不支持构造（SELECT 体同位复现；去别名则 Unknown column 'rk'）。**工作变体已只读验证**：`) x` + 外层 `SELECT x.review_key AS rk, x.theme AS theme, …` → **5391 行 ✓**（未执行任何 INSERT）。首版探针切片事故（误含列清单残行）已修并如实保留。

## 未执行（如实）

恢复 verify（无数据可恢复）、post-READY 拒绝检查（无 READY）、事实实测、materialized_fact_binding——全部因 INSERT 失败不适用。

## 纪律与状态

按指令**停写**：不自改已批代码/SQL、不自签 grant/新 run、不盲重试；空表/库存留（本轮禁 DROP）待 root 处置。**m19_ddl_executed=true（2 条 DDL 真实执行）**；insert 尝试 1/成功 0/载入 0 行（max=1 尊重）；m19_facts_materialized=false；recovery_tested=false；候选 11；local/legacy 8/20。blocking_findings=[MC06B-BLOCK-1：root 修订 insert_select（工作变体验证在案）→重签 grant→另批执行]。证据：attempt1 全套（record/双 journal 快照/statement log）+preflight+诊断 JSON；清单逐项实算。交 root 修订；同 Flash31 只读复核本失败报告。
