# APP514-RO-PLAN 执行报告 — G4 开发机应用只读凭据面（可审代码 + 精确计划）

- stage：`APP514-RO-PLAN`；producer_session：`session-b99909a4-f626-4589-ad20-0b92c54829a8`；actual_turn：6；yijing / glm-5.4 / pro（按正式任务声明；内核不可自核）
- self_approved=false；ready_for_review=true；stopped_writing=true
- 范围：scope `7fab67b9…` / MC-07D root adoption `0d40a9b5…` 匹配；32 项不可变见证全部未变；只新增 4 个源/测试；只另写两个目录。**未创建用户、未写真实 profile、未执行任何 CREATE/GRANT/DDL/DML**；DB 访问仅只读元数据。

## 1. 实际元数据（真 Doris，经已批准 root 工厂；不读密码/认证串）
- `doris-4.1.5-release-917b20be838`（`version()` 为 MySQL 兼容串 5.7.99）；1 FE 172.20.0.2:9030；mysql-connector-python 9.6.0。
- 账号：admin/commerce_app/commerce_etl/commerce_m4_app/root，host 全 `'%'`；**`commerce_dev514_ro` 不存在**。`mysql.role` 不存在；`SHOW CREATE USER 'u'@'%'` 可解析（内容含认证串，已抑制）。
- 授权形态（SHOW GRANTS 回显）：应用账号为逐对象 `internal.<db>.<obj>: Select_priv` + `GlobalPrivs='normal: Usage_priv'`；`commerce_etl` 含库级 Load/Alter/Create/Drop（反例，不采用）。
- 对象：候选库 23 表 + 3 视图；M19 派生库 2 张 `dwd_rt_rc2_*`（当前绑定 `0b5eedc0ffee`，11 列含 7 个 lineage 绑定列）。
- 视图语义：四视图均 `DEFINER=root@%`（SECURITY_TYPE=DEFINER）——应用用户只需视图 SELECT；**跨库依赖如实披露**：候选 `m4_v_review_evidence` → 主库 `m4_review_index_map/m4_review_sanitized_text`；legacy `m4_v_review_evidence_v2` → 旧候选库 `_r01.dwd_fact_review`（800 provider 仅取 3 版本列）。低权账号实测待新账号创建后进行。
- numeric20 闭包：6 表 + `m4_v_order_scope` 视图 + M19 当前 run 表（M19 SQL 24 条均带 source/rules_version/rules_sha256/build_run_id/upstream_data_version/upstream_manifest_sha256/valid=1 绑定）；M19 lineage 3 条校验（rules_sha / 父 manifest SHA+db+DV / READY+journal+builder）全为仓内文件与表内绑定列，无需额外元数据表权限。800 provider `index_version` 钉住来源 = 仓内 `m4_release` pointer + `binding/index__<v8>.binding.json`。

## 2. 交付
| 文件 | 作用 |
|---|---|
| services/commerce_runtime_readonly.py | 应用只读连接器：profile 固定 `%LOCALAPPDATA%/CommerceAgent/doris514-readonly.json`；缺 profile / root·admin·etl·自由 user / 非 loopback host / port≠9030 / 库·DV·父 manifest 漂移 / plan authority·SHA 错 → **连接前拒绝**；惰性逐调用 mysql.connector 工厂（timeout 20, utf8mb4）；无 root/.env 回退；异常与 repr 脱敏；`public_status` 无密钥摘要 |
| ops/doris/prepare_readonly_514.py | 计划器：`inspect`（只读元数据，零写）/ `plan`（plan.json + planned_statements.sql）；固定白名单，拒绝自由 identifier/host/越权对象；用户名确定性选择不覆写已存在；`apply` 本批显式拒绝（apply flag 非授权；须 root grant 文件 SHA + 计划身份 + one-shot 日志 + 存在性核对） |
| docs/…/plan.json / planned_statements.sql | plan_sha `f8647a54…`：`CREATE USER 'commerce_dev514_ro'@'127.0.0.1' IDENTIFIED BY :password`（参数模板）→ 10×`GRANT SELECT ON db.obj` → `SHOW GRANTS` → 回读校验（恰 10 对象 Select_priv；GlobalPrivs 仅 `normal: Usage_priv`；Catalog/Database/Resource 为空）；每条 sha256、顺序、前提、失败恢复、不盲目重放 |
| docs/…/metadata_evidence.json | 元数据证据（白名单列；零密钥） |
| tests（2 文件） | 15 测试 |

**10 个 SELECT 对象**：候选库 dwd_fact_order / dwd_fact_order_item / dwd_fact_payment / dwd_fact_review / dim_customer / bridge_order_category / m4_v_order_scope（视图）/ m4_v_review_evidence（视图）；`…_m19v1.dwd_rt_rc2_0b5eedc0ffee`；`commerce_dw.m4_v_review_evidence_v2`（视图）。**不授权**：主库 index_map/sanitized_text（definer 访问）、历史 run 表、其余 dim/ods/视图、任何 mysql.*/库级 ALL/LOAD/CREATE/EXPORT/GRANT/ADMIN/角色。

## 3. 测试 15/15 OK（零真实 DB/HTTP/profile）
缺 profile 工厂不连接；正确隔离 profile 连接参数实测 + public_status 无密钥；26 类拒绝码；连接异常脱敏；repr 安全；无 root 回退；计划 10 条逐对象、无越权、参数模板、确定性 plan_sha；用户名不覆写；自由 identifier 拒绝；inspect 零写；apply 拒绝零连接；check_grant_shape 6 类；CLI 只写 out_dir。

## 4. 真实状态（如实）
`real_runtime_positives=0`：新账号不存在、真实 profile 未写（`public_status` → `PROFILE_MISSING`）；不用 root 查询伪作应用只读实测。待 root grant 创建后：新账号真实执行 numeric20 + 800 provider、写 SQL 被拒实测、SHOW GRANTS==计划、profile ready。

## 5. 如实披露
host 取 `127.0.0.1` 并标 `host_requires_verification`（现有账号 host 全 `%`，容器网络 172.20.0.0/16，FE 侧观察源 IP 待核；若不同仅 host 字面变化重算 plan_sha）；CREATE USER/GRANT 语法本轮未执行验证；legacy v2 视图依赖旧候选库；M19 新 run_id 需新计划版本；manifest 路径/字节漂移即拒。

## 6. 状态
blocking_findings 无。app_readonly_user_created=false；real_application_profile_written=false；G4_closed=false；local 8/20；local_release_approved=false；full_project_complete=false。待 root 交独立 Flash（不同会话）审；审批通过后 root 才能另授权精确 local 执行。KB514B 未签字节不作依赖。已停写。
