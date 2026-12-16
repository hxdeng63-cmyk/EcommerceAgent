# APP514-RO-FIXTURE-EXEC 独立评审（review_id: APP514-RO-FIXTURE-EXEC-review-1）
- verdict: **pass**（真实写探针矩阵闭合 + final profile 就绪 + 精确清理；**G4_closed=true 仅限**：实际账号 commerce_dev514_ro@172.20.0.1 + 计划 f92a5562 + 恰 10 对象 SELECT + 本连接器可用——不是默认入口/知识服务/真实 KB 发布/V1 完成）
- reviewer_session: session-3e229c1a-c0bf-4d73-8565-145bd3d6c726（yijing/glm-5.3-flash/flash，actual_turn=9）
- producer_session: session-b99909a4-f626-4589-ad20-0b92c54829a8（nativePro yijing/glm-5.4，actual_turn=11，停写）；root 签收后才继续 MC07E 接线
- 冻结锚：FIXTURE_EXEC manifest 7b7819e4...1aa（17 件+89 见证）；grant d6c95970...ea26；report f7263b73...33333

## 一、PRE-A 独立逐行核验（本评审核心）
- DeleteFromUsingCommand.java 于 commit 917b20be838 实抓（113 行，SHA f351b09c...fe94 与 pre_a_sources 声明一致）。**独立行读**：该类 extends DeleteFromCommand 且 **重写 run()（L54-75）——无 setSkipAuth**；L72-74 'delete from using command is executed as insert command' → **委托 InsertIntoTableCommand(completeQueryPlan(...)).run()**；其 initPlan **L269-277 即 LOAD 鉴权（checkTblPriv PrivPredicate.LOAD → ERR_TABLEACCESS_DENIED 'LOAD'）位于 BuildInsertExecutorResult 执行之前**；checkTargetTable 重写要求 UNIQUE_KEYS。结论：**MOW 路径的 LOAD 鉴权先于执行——PRE-A 闭合**。completeQueryPlan（DeleteFromCommand L527-…）仅做表检查/DELETE→INSERT 计划改写，无 skipAuth。

## 二、执行 journal（29 条）与精确授权对账
- grant d6c95970...：plan_sha f92a5562 钉定 + one_execution_only + identity commerce_dev514_ro@172.20.0.1 + 临时库/表 + application_probe_sql 恰为 DELETE k=1 / UPDATE v=v+1 WHERE k=1 + root setup/cleanup SQL 清单 + final_allowed_select_objects=原 10；business warehouse mutation=false、replay/user-creation=false。
- 执行序：PRECHECK_DB（临时库 absent + grants 基线=原10+内置2）→ root 建 CREATE DATABASE/TABLE（UNIQUE MOW）→ root INSERT 合成行 **(1,0)** → root GRANT SELECT_PRIV 仅探针表 → SETUP_READBACK（rows (1,0)、grants_during 11）→ 新账号 PRE_PROBE（身份+rows）→ **DELETE k=1 → LOAD command denied**；**UPDATE v=v+1 WHERE k=1 → LOAD command denied**（消息明确，非语法/不支持/成功0行——种子行使谓词消除 constant-false 歧义）→ POST_PROBE rows 仍 **(1,0)** → root REVOKE/DROP TABLE/DROP DATABASE → POST_CLEANUP grants 恢复恰原 10+内置 2 → PROFILE_PROMOTED → FINAL_CHECK M01 856077.86 → RUN_COMPLETE。无越 scope/无遗留/无第 11 授权残留。

## 三、本轮独立只读实测（非 root 冒充）
- 磁盘 profile：final 存在、pending 已删（原子同密提升）。
- public_status(final 默认路径, expected=f92a5562) → **ready**；无 expected → not ready（运行时字节未变，拒绝行为按 SHA 复用）。
- 真实 final 工厂连接：CURRENT_USER()/USER() == 'commerce_dev514_ro'@'172.20.0.1'；SHOW GRANTS：TablePrivs **恰 10**×Select_priv、DatabasePrivs **恰** information_schema+mysql×Select_priv、GlobalPrivs None、ColPrivs/Roles 空；无 LOAD/CREATE/Admin/Grant/Node/global。
- 批准查询 M01 2018-06（final 工厂）：**revenue 856077.86 / orders 6099 / value 856077.86** ✓。
- 临时库 commerce_acl_probe_acl_7b03212bbfb6 当前 **absent**（SHOW DATABASES）。
- ACL 只读（icacls）：final profile SYSTEM(F)+Administrator(F)、无继承 ACE（仅 2 条）。

## 四、复用与保持
- numeric20 20/20 + provider800 800×16 按 Flash7 实测复用（同账号/原 10 权限/SQL 源/DW 版本字节不变，witnesses 证明）；9CSV/5391/48 未重扫；旧 INSERT/CREATE/self-GRANT 真拒绝与 DELETE 折叠成功按 SHA 复用（本轮 fixture 探针用真实种子行重新实证 DELETE 路径）。
- 前序失败原件保持：exec r2 冻结/partial manifest/两份失败 journal/我的 APP514-RO-EXEC review-1（c5dd353a...）字节未动。

## 五、结论与边界
- blocking=[]；NB：NB-1 ops SELECT_PRIV 发射/测试修复为独立源码演进批次；NB-2 账号已存在世界状态使作者 CLI-plan 测试需 fixture 级处理（延续 NB-4）。
- flags：app_readonly_user_created=true；real_application_profile_written=**true**；real_application_profile_ready=**true**；**G4_closed=true**（仅限本账号/计划/10 对象连接器可用）；8/20；chat20/runtime_compat/release/deployment/full 均 false；kb_published=false。
- 停写；root 签收后进入 MC07E 接线；KB 真发布失败不由本评审改写。
