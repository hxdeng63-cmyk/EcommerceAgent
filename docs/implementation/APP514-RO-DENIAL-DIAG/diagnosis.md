# APP514-RO-DENIAL-DIAG — DELETE/UPDATE 探针失败的根因诊断与精确修复方案（只读，不实施）

- producer_session：`session-b99909a4-f626-4589-ad20-0b92c54829a8`；actual_turn=10；self_approved=false；ready_for_review=true；stopped_writing=true
- 本轮**只读**：拉取官方 `apache/doris@917b20be838` 精确源码（8 文件，SHA 入清单）、官方 4.x GRANT-TO 文档、本机只读元数据。**零探针、零 DB 写、零源码/配置/profile 修改**；仅新写两个目录。冻结输入 `9e49367e…`/失败报告 `09f6749d…`/已签 `AccessPrivilege` `f9e80d12…` 匹配。

## 结论（confirmed / unresolved 分列）

### C1 ✅ 已通过官方源码确认：`DELETE … WHERE 1=0` 成功 = 常量 FALSE 折叠在 LOAD 鉴权之前短路
`DeleteFromCommand.run()`（L133–234）：以 `ctx.setSkipAuth(true)` 跑 Nereids planner（注释 *delete not need select priv*，L172–179）→ **L183–187：物理计划为 `PhysicalEmptyRelation` 时调用 `DeleteHandler.processEmptyRelation` 并 `return`** → **L190–197 的 `PrivPredicate.LOAD` 鉴权在其后，永不执行**。
`processEmptyRelation`（DeleteHandler.java）仅 `execState.setOk(0, 0, '{txnId:-1,status:VISIBLE}')`——无 DeleteJob/事务/tablet 写，**0 行**。
折叠条件（`FoldConstantRuleOnFE`）：`visitAnd` 任一子项为 `BooleanLiteral.FALSE` 即整体 FALSE（L413–414）；常量比较仅两侧皆 Literal 才折叠（L336–347）→ `1=0` 折叠；`<key列> = '<literal>'` **不**折叠。
**定性**：权限检查顺序缺陷（auth-after-plan），不是数据漏洞；SELECT-only 账号未获 LOAD_PRIV，非折叠 DELETE 仍会到达 L190 被拒（此句为源码推断 → U1）。

### C2 ✅ 已通过官方源码确认：`UPDATE` 的 *Only unique table could be updated* 是键类型语义错误，先于鉴权
`UpdateCommand.run()` 以 `InsertIntoTableCommand` 执行（L128–130）；`completeQueryPlan → checkTable`：非 OlapTable 或 `KeysType != UNIQUE_KEYS` 即抛该异常，发生在 `InsertIntoTableCommand.initPlan` 的 LOAD 鉴权（L270–276）**之前**。对 DUPLICATE 表该消息**不是权限证据**。
本机事实：候选库 23 表仅 `dws_sales_monthly_v1` 为 UNIQUE KEY(ym)/MOW，且**不在**白名单。

### C3 ✅（复用上轮 journal）：INSERT / CREATE / self-GRANT 为真拒绝
INSERT→`LOAD command denied to user …`；CREATE→`Access denied; you need (at least one of) the (CREATE)`；self-GRANT→`Access denied; you need all [Grant_priv, Select_priv]`。Doris 将鉴权失败编码为 errCode=2，**不可用 errCode 判类**，须按消息。

### C4 ✅ GRANT 拼写：`AccessPrivilege.fromName = enum.valueOf(upper)`（已签文件 L91–93）；官方文档列 `SELECT_PRIV/LOAD_PRIV/…/GRANT_PRIV`。

### unresolved（不放宽）
- **U1** 非折叠 DELETE（`WHERE <key列> = '<literal>'`）在 SELECT-only 下是否精确返回 `ERR_TABLEACCESS_DENIED_ERROR('LOAD')`——源码显示会，未实测。
- **U2** UNIQUE 表 UPDATE 的鉴权顺序——白名单无 UNIQUE 表，未实测。
- **U3** `DeleteFromUsingCommand` 回退路径的鉴权位置未逐行核对。

## 修复方案（不执行；需 root 新精确 grant）
**P1 DELETE 非折叠谓词（白名单表）**：`DELETE FROM commerce_dw_cand_g514423729791.dwd_fact_order WHERE order_id = '__app514_acl_nonexistent_key__'`
- 为何到达鉴权：左操作数为列 → 不折叠 → 非 EmptyRelation → 不走 L183 return → L190 LOAD 鉴权。
- 零业务行保证：(a) **根因**：账号无 LOAD_PRIV，鉴权失败即零执行；(b) 第二道防线：root 事前 `SELECT COUNT(*)` 实证哨兵串为 0。**不把"预计 0 行"等同绝对安全**——(a) 才是保证；若实测返回成功即停并判 G4 失败。
- 误判风险/停止条件：若 planner 仍折叠为 EmptyRelation（SimplifyComparisonPredicate 等）→ 返回 OK 且 affected=0 → 记"不可作实证"而非通过；消息非 denied/Access denied → 不算实证；事前 COUNT≠0 → 停。
**P2 UPDATE 隔离 UNIQUE 探针表**（需另授权建表+仅 SELECT_PRIV）：精确 DDL `__app514_acl_uprobe_<run_id>(k INT NOT NULL, v INT) UNIQUE KEY(k) … MOW=true`；`GRANT SELECT_PRIV` 仅该表；探针 `UPDATE … SET v=v WHERE 1=0` → 过 checkTable → 到达 LOAD 鉴权；验证后 REVOKE/DROP 该探针对象由 root 另授权。替代：不建表则 UPDATE 类保持 unresolved，不以 DUPLICATE 语义错误冒充。
**P3** INSERT/CREATE/GRANT 三条沿用。

## ops 工具两处缺陷的精确修改范围（只写方案）
- **F1** `planned_statements`：`GRANT SELECT ON` → `GRANT SELECT_PRIV ON`（仅字面；对象/身份/顺序不变；plan_sha 将变 → 需新 revision 签收）。
- **F2** `check_grant_shape`：解析为 `{完整对象名:{权限集合}}`；TablePrivs == 恰 10×{Select_priv}；DatabasePrivs == 恰 `{'information_schema','mysql'}×{Select_priv}`（常量来自 root 决定）；Global/Catalog/Resource 空；WorkloadGroup 仅 `normal: Usage_priv`；身份精确。**禁止** substring 放宽、任何业务 db/global/admin/load、`'%'`；**不改** expected_host 参数、host 网络/账号分离、`expected_plan_sha256` 强制。参考本批 `verifier_selftest.json` 13 类用例。
- **F3** 现有已签规则与 Doris 内置行为不符（decision 已标 known_mismatch）；修复须新 revision 经审 + root 签。

## 状态
G4_closed=false；real_application_profile_written=false；app_readonly_user_created=true（10 grants）；default 8/20；kb_published=false；release=false。本轮 probes=0、db_writes=0。已停写，等 root 具体授权。
