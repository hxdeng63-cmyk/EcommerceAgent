# D07 视图最小只读权限前置调研（短摘要）

- 性质：**primary-source / read-only research，非 G2/D07 审批**。未改 GRANT/用户/配置/数据/源码/reviews/global；凭据仅四键进内存零打印。
- 前提（只读实测）：D06 `release_gate.json` **gate_state=open**（reason=released）；`active_data_version.json` pointer=`physical_db=commerce_dw_cand_gd6028d621936`、batch=`b_8f61fb4d2d721259_cb416a07`、released_at=2026-12-03T23:55:53+08:00。满足 gate=open 条件，live 探针以 app 身份执行。

## 核心答案（官方出处与实际观察分开标注）
1. **视图最小授权**：对 pinned 4.1.5 实例，app 只需 commerce_dw 批准视图的 SELECT——**无需**对 released 物理库 `commerce_dw_cand_g*`/物理表的任何额外 grant。【实测】同一 app 会话：`SELECT COUNT(*) FROM commerce_dw.dws_sales_monthly` **放行**、嵌套视图 `ads_v_sales_overview` **放行**，而直接查 released 物理库基表 `…cand_gd6028d621936.dwd_fact_order` **拒绝**（errno 1105 "Access denied"）。【注意】"视图定义指向 released 物理库"是发布生命周期推断（视图切换完成后才写 pointer；app 被拒无法直读 DDL），D07 正式收窄授权后必须复验。
2. **SHOW CREATE VIEW**：官方权限表独立列出 **Show_view_priv**（"Execute SHOW CREATE VIEW permission"），【官方】实探 app 被拒（P3，错误信息 "SHOW CREATE TABLE command denied"）——【实测】二者一致。**D07 不应向 app 授 Show_view_priv**；DDL/依赖核验归管理侧凭据。
3. **安全元数据**：`SHOW FULL COLUMNS` 视图（7 列）与基表（20 列）仅凭 SELECT 即可用【实测】；information_schema 自省/SHOW TABLES/SHOW VIEWS 未探（未验证项）。
4. **版本陷阱**：`SELECT VERSION()` 返回 `5.7.99` 是 MySQL 协议兼容串，**不是引擎版本**；引擎=pinned image `apache/doris:fe-4.1.5`。【官方+仓库事实】
5. **收窄现状（诚实）**：app 历史授权仍 `commerce_dw.*` **尚未收窄**；本轮"允许"均在宽授权下取得，不能声称最小授权已验证；`SHOW GRANTS` 内容本轮取得为 None（清单未取证，行为与 commerce_dw.* 前提一致）。

## 给 D07 的最小授权建议
- 仅 `GRANT Select_priv` 于 commerce_dw 的 17 个批准稳定视图；显式不含 `commerce_dw_cand_g*`；不授 Show_view_priv/Load/Alter/Create/Drop。
- 发布/回退切换视图指向新物理库时 app 无需新授权（视图边界收益）；验收断言应包含"candidate 物理库 app 访问=denied"（P2 形态）。
- 官方出处：[Built-in Authorization](https://doris.apache.org/docs/3.x/admin-manual/auth/authorization/internal/)（Show_view_priv/Select_priv 定义）、[Data Access Control](https://doris.apache.org/docs/3.x/admin-manual/auth/authorization/data/)（行/列权限，与视图无关）。视图 definer/invoker 语义官方页未显式陈述（4.1 FE 源路径已迁移未定位）——以 pinned 实例实测为准并限定复验条件。
- 详细探针记录（SQL/errno/计数/hash 级）见同目录 `D07_view_permissions_readonly.json`。
