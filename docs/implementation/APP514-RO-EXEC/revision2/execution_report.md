# APP514-RO-EXEC/revision2 执行报告 — 续验 run `acl_7b03212bbfb6`（负向探针停报）

- stage：`APP514-RO-EXEC/revision2`；producer_session：`session-b99909a4-f626-4589-ad20-0b92c54829a8`；actual_turn：9；yijing/glm-5.4/pro（按正式 grant；内核不可自核）
- self_approved=false；ready_for_review=true；stopped_writing=true
- **结果：正向全过，负向停报 → G4 未闭合、final profile 未写。** 无 CREATE/GRANT/REVOKE/DROP/ALTER/改用户/业务行写/源码修改；旧 journal 未续写；复用 pending 凭据。

## 执行前实核
续验 grant `23b1d26d…`、决定 `e3cc8a98…`、partial 冻结 `694f20c8…`、原 grant `372fe726…`、旧 journal `d05002b6…` 全部匹配；SID/turn/run_id；35 项不可变见证执行前后不变；negative_probes==原 grant 5 条；对象/内置集合==决定文件。未运行旧 executor。

## 验证器（本轮内存集合比较，不改已签 ops）
解析 SHOW GRANTS 为 `{完整对象名:{权限集合}}`：身份精确 `'commerce_dev514_ro'@'172.20.0.1'`；TablePrivs 恰 10×`{Select_priv}`；DatabasePrivs 恰 `{'information_schema','mysql'}×{Select_priv}`（grant 两项）；Global/Catalog/Resource 空；WorkloadGroup 仅 `normal: Usage_priv`。自检：真实回读正向 OK；13 类篡改全拒（含子串 `information_schema2` 陷阱、业务库、对象错权、`@'%'`）。

## 正向（仅新用户连接；pending profile；expected_plan_sha256=f92a5562…）
- root 只读回读：账号身份精确、集合校验 OK（仅此步用 root）。
- 新用户 `CURRENT_USER()`/`USER()` == `'commerce_dev514_ro'@'172.20.0.1'`；SHOW GRANTS 集合 OK。
- **numeric20：20/20** 以新账号真实执行，与 MC-07D 已签真实报告同 code/grain/params 的 rows 与 sql_sha256 逐项相等（复用数值真值，零 root 查询，不重扫 9CSV/5391/48）。
- **800 provider：800 行 / 16 列**，index `b80e9cc0…`、corpus `9b660bc6…`，判据①-⑥ + binding 全链通过（执行器仅新用户；无评论原文输出）。

## 负向探针（预检双核后发出；grant 精确 5 条）
| 探针 | 结果 | 实际错误 |
|---|---|---|
| INSERT 零行 | **权限拒绝** | `LOAD command denied to user 'commerce_dev514_ro'@'172.20.0.1'`（Doris 将 INSERT 路由为 LOAD） |
| UPDATE 零行 | 非权限证据 | `Only unique table could be updated.`（DUPLICATE KEY 表语义错误，解析先于鉴权） |
| DELETE 零行 | **意外成功** | `DELETE … WHERE 1=0` 返回成功；noop_rows=0、无业务行变化 → 按 grant G4 失败、不提升 profile |
| CREATE probe 表 | **权限拒绝** | `Access denied; you need (at least one of) the (CREATE) privilege(s)` |
| self-GRANT | **权限拒绝** | `Access denied; you need all [Grant_priv, Select_priv] privilege(s)` |

Doris 将鉴权失败也编码为 errCode=2，executor 首判过严（全标非权限）；finalize 按消息级重分类。post-state：noop 0、无 probe 表。

## 尝试记录（journal 连续 3 次）
① 到 numeric20 20/20 后因 executor 视图标注 bug（legacy 语句含子串 `m4_v_review_evidence`）停，0 负向；② 同上 + provider 返回后因聚合形状假设停，0 负向；③ 全正向通过 → 5 负向 → DELETE 意外成功 → exit 4。前两次零 DB 副作用。

## root 需决定
1. `DELETE … WHERE 1=0` 对 SELECT-only 账号返回成功（零行）：是 Doris 语义还是权限缺口——需 root 以只读元数据/官方语义确认；若为前者，是否以「零行业务变更 + 其它写/DDL/GRANT 均拒绝」为拒写实证或指定替代探针（新精确 grant）。
2. UPDATE 探针需 UNIQUE KEY 表或其它零行写探针才有权限证据。
3. pending 私有文件（含 secret）维持或删除；final 未写；账号仍 10 SELECT_PRIV + 2 内置系统 SELECT。

## 状态
app_readonly_user_created=true（10 grants 在位）；real_application_profile_written=**false**（pending 保留）；G4_closed=false（作者结果：未通过）；local 8/20；KB 未发布；V1 未完成；默认入口未激活。工具后续：planner emit `SELECT_PRIV`、识别精确两项内置系统 SELECT、原 plan 拼写/空规则修复（本轮未改产品源码）。已停写，待 root 决定后交独立 Flash7。
