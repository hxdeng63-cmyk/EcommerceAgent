# APP514-RO-DENIAL-DIAG 独立评审（review_id: APP514-RO-DENIAL-DIAG-review-1）
- verdict: **pass**（approval_scope='diagnosis and proposed repair/probe plan only'——仅批准诊断与拟议修复/探针计划；**不批准任何实施、不闭门 G4、root 另发精确实施 grant**）
- reviewer_session: session-3e229c1a-c0bf-4d73-8565-145bd3d6c726（yijing/glm-5.3-flash/flash，actual_turn=8）
- producer_session: session-b99909a4-f626-4589-ad20-0b92c54829a8（nativePro yijing/glm-5.4，actual_turn=10，停写）
- 冻结锚：DENIAL_DIAG manifest f994bdce...39aec（31 件+35 见证）；diagnosis 5dd0bcd9...02ce7；root options 5fd97ed2...7975e4（附加提案，非执行授权）

## 一、官方源码独立验证（我按冻结副本逐行核对，非转述）
- **C1 DELETE（confirmed）**：DeleteFromCommand L173-174 `ctx.setSkipAuth(true)`（注释 'delete not need select priv'）→ L182-187 注释明示 fold-constant 全表无操作直接返回：`PhysicalEmptyRelation → getDeleteHandler().processEmptyRelation(ctx.getState()); return;`——**LOAD 检查（L190 起）在此 return 之后不可达**；DeleteHandler L97-102 processEmptyRelation=setOk(0,0,label txnId:-1 VISIBLE) 纯 noop（无 DeleteJob、无 tablet 写、0 行）。FoldConstantRuleOnFE L413-414 visitAnd 折叠 FALSE。结论：'WHERE 1=0' 折叠为空关系→未达鉴权→0 行 OK；**不产生写事务/不可能影响真实行**；零行成功**不能**证明真实行可写（仅覆盖折叠路径）。
- **C2 UPDATE（confirmed）**：UpdateCommand L276-282 先查 OlapTable/KeysType!=UNIQUE_KEYS → 'Only unique table could be updated.' 在 UpdateCommand 内抛出，**先于** L128-130 委托 InsertIntoTableCommand；其 initPlan L269-277 才是 LOAD 鉴权（ERR_TABLEACCESS_DENIED 'LOAD'）。故 DUPLICATE 表 UPDATE=模型限制的结构性拒绝（非权限证据）；UNIQUE 表 UPDATE 鉴权顺序=U2 未实测。
- **C3**：INSERT('LOAD command denied')/CREATE(CREATE priv)/self-GRANT(need all [Grant_priv, Select_priv]) 三者为真实权限拒绝；UPDATE 单列非权限——**不是 4 个权限拒绝**。
- **C4**：AccessPrivilege.fromName L91-96=enum.valueOf(大写)；SELECT_PRIV 为枚举名；原计划 'GRANT SELECT' 拼写不可执行，root 规范化（334e1d9b...）成立。
- 13 个实际抓取的官方文件 SHA 全部与声明的 commit 917b20be838 raw.githubusercontent 副本一致；6 个 legacy 路径 404 透明记录（NB-2）。

## 二、拟议范围评审
- **作者 P1**（白名单 dwd_fact_order + 非折叠谓词 order_id='__app514_acl_nonexistent_key__'）：按已核行序可达 L190 LOAD 鉴权；零业务行论证=(a)无 LOAD_PRIV 鉴权先败+(b)键不存在 root 已实证+(c)DUPLICATE 表无光删路径；**明确不把预计 0 行当绝对安全**；停止条件齐备；误判风险（比较式可能折叠→OK/affected=0 必须停止而非记成功）如实列出。结论：记录为备选，**非首选**（root fixture 取代）。
- **P2/P3**：候选库内 UNIQUE 探针表需 root 额外对象——被 root 独立库 fixture 取代；INSERT/CREATE/GRANT 三个真实拒绝维持复用不重放。
- **ops F1/F2（未实施）**：发射 SELECT_PRIV + check_grant_shape 改为精确内置目录集合校验（{information_schema,mysql}×{Select_priv} + 恰 10 对象 + 身份 user@172.20.0.1 + Global/Catalog/Resource 空 + Workload normal:Usage_priv；禁止 substring 放开任何业务 db/global/admin/load/grant/其他 host/'%'）；不改 SELECT_OBJECTS/ACCOUNT_HOST/loopback/expected_plan_sha256 强制绑定；statement 文本变化→plan_sha 变化→需新 revision 签收。**接受为独立源码演进批次（旧字节见证+独立签收），不与 fixture 执行捆绑**。

## 三、root 附加提案：**ACCEPTED**（计划级）
- 隔离合成 fixture：临时库 commerce_acl_probe_acl_7b03212bbfb6.readonly_privilege_probe（UNIQUE KEY(k) MOW、建库前查absent、仅 1 行由 root INSERT 的合成数据）+ 临时第 11 个 SELECT（仅探针、test-only）+ 新账号 DELETE k=1 / UPDATE v=v+1 WHERE k=1 **种子行使谓词真实到达鉴权**（消除 constant-false/noop 歧义）→ 预期**真实 LOAD 权限拒绝**而非 no-op/不支持错误。
- 零业务行：探针只点名专属新库/新表，不触碰已签仓；任何意外成功只可能影响显式合成行并立即 fail G4。临时权限=原 10 SELECT + 该 1 个临时 SELECT，无 LOAD/admin/global/业务库权限；成功后清理（REVOKE 临时 SELECT→DROP 表→DROP 库→核验恰原 10 SELECT）后才允许 profile 提升；意外成功/未知结果→立即停止、保留现场、不盲重放/不大清理。
- **我的附加条件（PRE-A）**：DeleteFromCommand L218/227/230 表明 MOW 表可能走 DeleteFromUsingCommand（该类**不在冻结源码集**，鉴权位置未核）——fixture DELETE 探针执行前必须抓取并核验该类在 commit 917b20be838 的鉴权位置，否则可能经未核路径再现 no-op 成功（与 U3 同类）。

## 四、诚实分离与未证实项
- 确认=官方源码逐行；推断=U1（非折叠 DELETE 的精确错误消息）/U2（UNIQUE 表 UPDATE 鉴权顺序）/U3（并发行+光删回退路径鉴权位置）——全部标注 inference_from_source，未被当作 confirmed。
- 结构性拒绝（DUPLICATE 表 UPDATE）单列 structural，不并入 permission_denied；结构性证据的业务阈值采纳由 root 决定，不在本批准内。

## 五、结论与边界
- blocking=[]；NB×3（DeleteFromUsingCommand 缺源=PRE-A 必补；legacy 404 透明记录；结构性/权限拒绝分类共识）。诊断证据充分、两提案范围克制→pass（仅诊断+计划批准）。
- flags：G4_closed=false；real_application_profile_written=false；default_chat20_implemented=false；8/20；local_release_approved=false；full_project_complete=false。
- root 签收本评审后另发精确实施 grant；实施仍受 PRE-A（源码补证）/PRE-B（精确 grant/SHA 钉）/PRE-C（停止条件）约束。
