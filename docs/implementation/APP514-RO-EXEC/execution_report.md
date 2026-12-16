# APP514-RO-EXEC 执行报告 — run `acl_7b03212bbfb6`（停报于 seq3 回读形状规则）

- stage：`APP514-RO-EXEC`；producer_session：`session-b99909a4-f626-4589-ad20-0b92c54829a8`；actual_turn：8；yijing/glm-5.4/pro（按正式 grant；内核不可自核）
- self_approved=false；ready_for_review=true；stopped_writing=true
- **结果：部分执行后停报。** CREATE USER 成功；10 条 `GRANT SELECT_PRIV` 全部成功并逐条回读；seq3 `SHOW GRANTS` 身份精确、TablePrivs 恰 10 对象、无 Load/Admin/Create/Drop/Grant；但 `DatabasePrivs` 回显 Doris **内置**的 `information_schema/mysql: Select_priv`（CREATE 后首次回读即存在、既有 `commerce_app`/`commerce_m4_app` 同样具备、非本 run 授予），触发本 run 校验规则 `DATABASEPRIVS_NOT_ALLOWED` → 按 grant 规则停报：不自行放宽、不 DROP、不重放。后续步骤（新账号身份核验、numeric20、800 provider、负向探针、profile 提升）**未执行**；final profile 未写；pending 私有文件保留。

## 执行前实核（全部通过）
grant `372fe726…`、语法规范化 `334e1d9b…`、最终采纳 `133d33a6…`（pass）、plan 文件 `eefb9682…`/planSHA `f92a5562…`、`execution_actions_sha256=33ac5696…`（规范化方式复现：`json.dumps(sort_keys, separators=(',',':'))`）、4 code pins、SID/turn/run_id、20 项不可变见证（执行前后均不变）；DB：`USER()` 来源 `172.20.0.1`==目标、新用户不存在、10 对象存在、commit `917b20be838`、profile/pending 路径不存在。先零写干跑，再 one-shot。

## 秘密处理
密码 `secrets` 40 字符进程内生成（仅 `[A-Za-z0-9]`），严格内部安全插值；仅存私有 pending 文件（ACL=SYSTEM+Administrator，去继承）；journal 只记模板 `:password`；无 SHOW CREATE USER/authentication_string；journal/报告/清单实测无密钥；不记录 secret 文件指纹。

## 执行序列（journal 29 条）
| 步 | 结果 |
|---|---|
| seq1 CREATE USER | ok；回读 `['commerce_dev514_ro','172.20.0.1']`；**首读（任何 GRANT 前）已含 DatabasePrivs 内置两项**，TablePrivs=None |
| seq2 GRANT×10（`SELECT_PRIV`） | 10/10 ok，逐条回读已授集合递增；无 ALL/库级/额外对象 |
| seq3 SHOW GRANTS | 身份精确 `'commerce_dev514_ro'@'172.20.0.1'`；TablePrivs 恰 10 Select_priv；Global/Catalog/Resource=None；**DatabasePrivs=内置两项 → 规则 STOP** |
| seq4 及后续 | 未执行 |

负向探针 0 条执行（无 probe 表、零 noop 行）。停报后只读核账：账号现状同上；`real_runtime_positives=0`。

## 停报分析
这是**校验规则与 Doris 平台内置行为的冲突**，不是越权：两项均为系统目录只读内置项，CREATE 后即有，既有应用账号完全一致，本次 GRANT 未产生。按 grant 不能自行放宽规则继续，也不能 DROP 回滚；账号保留实际状态（10 SELECT_PRIV，无业务写权限）。

## root 需决定
- **A**：认可内置两项为允许项 → 新精确 grant（校验规则文本：DatabasePrivs 仅允许 `internal.information_schema: Select_priv; internal.mysql: Select_priv`，不得含任何业务库；负向探针清单不变）→ 续做 seq4 及后续。
- **B**：不认可 → 账号处置（保留/撤销/删除）与 pending 私有文件删除须 root 另行精确授权。

## 状态
app_readonly_user_created=**true**（10 grants applied）；real_application_profile_written=**false**（pending 存在、非 ready）；G4_closed=false；local 8/20；local_release_approved=false；full_project_complete=false；未激活默认入口、无 git/服务/网络变更。既有源码（含 apply disabled）零改动。原 plan 的 `GRANT SELECT` 未执行（实际按 root 规范化 `SELECT_PRIV`；原工具 SQL 生成器后续须修）。已停写，待 root 决定后派独立 Flash。
