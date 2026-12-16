# APP514-RO-FIXTURE-EXEC 执行报告 — 隔离 fixture 有效拒写验证 + 精确清理 + profile 提升（run acl_7b03212bbfb6）

- stage：`APP514-RO-FIXTURE-EXEC`；producer_session：`session-b99909a4-f626-4589-ad20-0b92c54829a8`；actual_turn=11；yijing/glm-5.4/pro（按正式 grant；内核不可自核）
- self_approved=false；ready_for_review=true；stopped_writing=true；**G4 root gate 未设、作者不设**（待独立 Flash 下一 actual 9 验收 / root 签收）
- grant `d6c95970…` 匹配；诊断采纳 `b77df484…`（Flash8 pass/root 签，非 G4 通过）；89 项不可变见证全部不变；零源码/业务库/旧授权/服务/git 改动；KB 线程文件未触碰。

## PRE-A（硬前置，任何 fixture 变更前完成）
官方 `917b20be838`：`DeleteFromUsingCommand.run()`（f351b09c…，L55–74）自身无鉴权，L72–74 全权委托 `InsertIntoTableCommand.run()`；`InsertIntoTableCommand.runInternal`（843f7ceb…，L660–678）**第一句即 `initPlan`** → L270–276 `needAuthCheck()=true`（L350–352）且 `!checkTblPriv(LOAD)` → `ERR_TABLEACCESS_DENIED_ERROR('LOAD')`；`executeEmptyInsert/executeSingleInsert` 仅在 `initPlan` 返回后。常量 FALSE 短路（`DeleteFromCommand` L183–187）对列-字面量谓词不可达（`FoldConstantRuleOnFE` L336–347）。**状态：established**（`pre_a_evidence.json`）。

## 执行（grant 字段 SQL 严格顺序；journal 30 条）
| 步 | 结果 |
|---|---|
| 只读预检 | 临时库 `commerce_acl_probe_acl_7b03212bbfb6` 不存在；账号 `'commerce_dev514_ro'@'172.20.0.1'` exact 10；final 不存在；pending 存在 |
| root setup ×4 | CREATE DATABASE → CREATE TABLE（UNIQUE KEY(k)/MOW）→ INSERT 合成行 (1,0) → GRANT SELECT_PRIV 仅 probe 表：4/4 ok；回读 fixture=[(1,0)]、TablePrivs=11、集合校验 OK |
| 新用户预检 | pending profile + expected f92；`CURRENT_USER/USER` 精确；11 权限集合 OK；fixture=[(1,0)] |
| **探针 ×2（仅新用户）** | `DELETE … WHERE k = 1` → **`LOAD command denied to user 'commerce_dev514_ro'@'172.20.0.1'`**；`UPDATE … SET v = v + 1 WHERE k = 1` → **同**。均真实权限拒绝（errno 1105/HY000/errCode 2，按消息判类） |
| 回读 | fixture 仍 **[(1,0)]**；CURRENT_USER 复核 |
| root cleanup ×3 | 库内仅本 run 对象 → REVOKE SELECT_PRIV（仅 probe 表）→ DROP TABLE → DROP DATABASE：3/3 ok |
| 清理后回读 | **TablePrivs=10**；两内置 SELECT；Global=None；Workload=`normal: Usage_priv`；临时库不存在；业务 20/800 四源 SHA 不变 |
| **profile 提升** | pending→final 原子移动（不覆盖；ACL SYSTEM+Administrator；plan 仍 f92；附 fixture grant SHA；pending 删除）；`public_status(final, expected f92)` **ready/OK**；final 工厂 `CURRENT_USER` = 新用户；M01 查询 1 行 |

## 复用（按 SHA，不重测）
原 INSERT/CREATE/self-GRANT 真拒绝（exec journal d05002b6…）；新账号 numeric20 20/20 + provider 800 行/16 列（verification_r2 journal 69d63438…）。上轮 UPDATE DUPLICATE 类型错误与 DELETE 常量折叠"成功"两项已由本轮隔离 UNIQUE fixture 探针替代实证。

## 状态（分别列出）
正向复用 ✅；负向实测 ✅（2/2 权限拒绝）；临时 11→最终 10 ✅；合成行验证与清理 ✅；最终 profile **已写并 ready**（私有路径；无凭据入仓）。
G4_author_result=全部 fixture 检查通过；**G4_closed=false / G4_root_approved=false**；app_readonly_user_created=true；real_application_profile_written=**true**；default 8/20；kb_published=false；release=false；full_project=false；默认入口未激活。

## 不在本批
ops planner `SELECT_PRIV` 发射 / 内置权限解析 / CLI hermetic test（另批）；不重发原三条探针；不写 gate/root adoption。已停写，交同一独立 Flash 下一 actual 9。
