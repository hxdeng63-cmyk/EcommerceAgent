# APP514-RO-EXEC 独立评审（review_id: APP514-RO-EXEC-review-1）
- verdict: **fail**（照实：G4 未闭门——DELETE 探针意外成功 + UPDATE 探针非权限证据 + final profile 保持 withheld；本轮组件/权限/读取证据全绿但不改变 G4 结论）
- reviewer_session: session-3e229c1a-c0bf-4d73-8565-145bd3d6c726（yijing/glm-5.3-flash/flash，actual_turn=7）
- producer_session: session-b99909a4-f626-4589-ad20-0b92c54829a8（nativePro yijing/glm-5.4，actual_turn=9，CLOSED 停写）；run_id=acl_7b03212bbfb6
- 冻结锚：exec manifest_r2 9e49367e...2dab2（20 件）；VERIFY grant ACL 23b1d26d...39cc8；report 09f6749d...0dfa；partial manifest 694f20c8...b699b；initial grant 372fe726...f125af；builtin 决策 e3cc8a98...b2f0b20；语法规范化 334e1d9b...a914e

## 一、执行链串核（journal 29 条）
- RUN_START → 恰 1 次 CREATE_USER EXECUTED ok → 建后回读即已含 internal.information_schema/internal.mysql 两个 Select_priv（任何 GRANT 之前；与旧 commerce_app/m4_app 一致——root 决策的事实基础）→ 10 次 GRANT SELECT_PRIV INTENT/EXECUTED（root 按已装 commit 917b20be838 AccessPrivilege+官方 4.x 规范化拼写；对象 10/身份 host 未变）→ seq3 ROOT_READBACK（TablePrivs 恰 10 对象）→ STOP（旧规则要求 DatabasePrivs 空而实际含两个内置目录项）。journal SHA d05002b6... 与决策证据/ACL 三方一致。**实际 SQL 不是原计划字节相同**——是 root execution_actions 的规范化执行；计划语义政策未改、原计划/源码未覆盖该拼写事实（如实披露 NB-2）。

## 二、verification journal（95 条，3 轮）
- 每轮：FILES_OK（三 SHA）→ ROOT_READBACK/SET_OK（恰 10 表+恰 2 builtin）→ PENDING_PUBLIC_STATUS ready → NEWUSER_IDENTITY（commerce_dev514_ro@172.20.0.1）→ numeric20 20/20（same_rows/same_sql）→ PROVIDER800（800 行×16 列，index/corpus/aggregate 同值）→ NEG_PRECHECK（CURRENT_USER 复核后才发探针）→ 5 探针 → POST_NEG_STATE（noop_rows=0、probe_tables=[]）→ STOP。
- **无第二次 CREATE、无 10 表 GRANT 重放**；唯一 GRANT 探针=预期拒绝的自身同对象 SELECT（need all [Grant_priv, Select_priv]）。

## 三、本轮自有只读实测（新账号，非 root 冒充）
- public_status(expected=f92a5562...) 经真实 pending 私有 profile → **ready**（expected 强制绑定保持；缺/错 expected 拒绝逻辑未变——连接器源冻结未动）。
- 新账号连接：CURRENT_USER()/USER() == 'commerce_dev514_ro'@'172.20.0.1'；网络 endpoint loopback 127.0.0.1:9030。
- SHOW GRANTS（16 列服务器形态；Password/Roles 列**未读入任何 artifact**）：GlobalPrivs=None；Catalog/Resource=None；DatabasePrivs **恰** internal.information_schema:Select_priv + internal.mysql:Select_priv（root 决策精确集合，不用旧空规则误判、也不泛化允许任意 dbpriv）；TablePrivs **恰** 10 批准对象×Select_priv；WorkloadGroupPrivs normal:Usage_priv（允许）；ColPrivs/Roles 空。
- **query20 20/20 新账号真实执行**（默认合法 group，2018-06）：rows/row0/sql_sha256 与已签 probe 逐项相等；M11 65 行分母 856077.86；M18 4 支付行；M19 8 行 theme_share 和 1.0683453237410072==已签；M19 coverage 另报 278/2672/0.10404191616766467（作者已签对照，非新测量）。
- **800 provider 新账号执行**：executor 注入新用户连接 → 800 行×16 列；index b80e9cc0.../corpus 9b660bc6... 与签收一致；canonical aggregate eb975c0f... 同公式复算相等（固定 SQL/cap/timeout；仅聚合不评论原文）。
- 探针表 __app514_acl_probe_acl_7b03212bbfb6 当前**不存在**（作者 DDL 探针确被拒）；业务行无变化（20/20+800 与签收相等）。

## 四、G4 阻断（照实 fail）
- BLK-1：DELETE WHERE 1=0 在 SELECT-only 账号上返回成功（noop_rows=0、业务零影响）——Doris 语义须 root 按服务器元数据/官方文档裁决；裁决前写探针矩阵不能闭、final profile 保持 withheld。
- BLK-2：UPDATE 探针命中 Doris DUPLICATE-KEY 模型限制（'Only unique table could be updated.'）——非权限证据；root 须指定 UNIQUE KEY 探针形态后重测。
- BLK-3：final profile 按 ACL 规则（每正负检查全过才写 final）保持未写、pending 私有保留（ACL SYSTEM+当前用户 Full 无继承）——行为正确但意味着 app 未接线。

## 五、结论与边界
- 组件证据全绿（身份/权限闭包/20/800/探针链）但 G4 三项阻断未解 → **verdict=fail**；不修代码、不重新授权、不回放 grant、不清理现场。
- flags：app_readonly_user_created=**true**；real_application_profile_written=false；G4_closed=false；8/20；chat20/runtime_compat/release/deployment/full 均 false。
- G4 若闭合仅限本实际账号/计划/10 对象；非默认入口或真实 KB 发布。完成停写，root 裁定（BLK-1 语义 + BLK-2 探针形态 + BLK-3 写 final 时机）后继续。
