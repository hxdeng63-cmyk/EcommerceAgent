# APP514-RO-PLAN/revision2 执行报告 — 网络端点与账号 host 分离 + 计划身份强制

- stage：`APP514-RO-PLAN/revision2`；producer_session：`session-b99909a4-f626-4589-ad20-0b92c54829a8`；actual_turn：7；yijing / glm-5.4 / pro（按正式任务声明；内核不可自核）
- self_approved=false；ready_for_review=true；stopped_writing=true
- 范围：scope `908fb747…` / 有限采纳 `4590b444…` / 旧源归档 `94ae67f8…`（归档字节==改前 live）匹配；57 项不可变见证全部未变；只改 4 个获准文件；只另写两个 revision2 目录；**零 DB 写、零账号创建、零 profile 写入**；fixture 进程内重定向 revision2（原 Temp 未写入）。

## 1. PRE1 闭合（本轮只读实证）
经已批准 root 工厂：`USER()`=`'root'@'172.20.0.1'`（FE 观察来源）、`CURRENT_USER()`=`'root'@'%'`（账号匹配身份）；两次复现 `observation_sha256=b3fbf419…`。新账号 `commerce_dev514_ro` 仍不存在。原 plan `f8647a54…`（账号 host 127.0.0.1）与有限采纳原件保留不改。

## 2. 修复合并（同一 revision2）
1. **网络 endpoint vs 账号 identity**：profile.host 仍仅 loopback（连接 kwargs 只传此值；测试断言不含 account_host）；profile.account_host 必须 `172.20.0.1`（`ACCOUNT_HOST_MISMATCH` 拒 127.0.0.1/%/其它）；planner `ACCOUNT_HOST=172.20.0.1`，拒 `%`/网段/127.0.0.1；`newplan.target.host_verified=b3fbf419…`。新用户名**固定** `commerce_dev514_ro`——若已出现，`inspect`/`build_plan` 停报 `NEW_USER_ALREADY_EXISTS`，不自动换名/覆写。CREATE/GRANT 语法仍未执行验证（不得假称）。
2. **plan v2**：`app514_ro_plan@2`，**plan_sha256 `f92a556224572d7b9e685c35faeceb706ec8596bba3a8ff894431359bc35ab33`**（与调用方元数据无关：首版曾随 doris_version 变化，已修正重算；proof 实证 disk==recomputed）；statement sha256 四条重算（seq1 `9182eaf6…`、seq2 `8ae1a8d4…`、seq3 `46b7d6c6…`、seq4 `08eb95ec…`）；`check_grant_shape` 必传 `expected_host`，`UserIdentity` 精确相等（去 `startswith` 放行：同 username@`'%'`/`@'127.0.0.1'`/`_v1`/root 全拒）；VERIFY_READBACK 为 `rule_check_not_sql`，sha 取 canonical rule 文本（NB2 空串 hash 已改正，不发无意义 SQL）；10 对象不扩不缩。
3. **计划身份强制**：`load_profile`/`make_connection_factory`/`public_status` 必须传 caller 已签 `expected_plan_sha256`（缺失→`EXPECTED_PLAN_SHA_REQUIRED`，非法→`EXPECTED_PLAN_SHA_INVALID`，连接前拒绝）；profile 自称须相等（`PLAN_SHA_MISMATCH`），无回退；默认无 expected 时 `public_status` 永不 ready；实测反例：随机自称 plan SHA 被拒；正确隔离 profile 匹配重算 newplan_sha；profile schema `@2`（旧 `@1` 拒）。
4. **apply**：无条件 `APPLY_DISABLED_THIS_BATCH`、零连接（测试实证）；授权要求增 plan/statement sha 与 account host 精确匹配。

## 3. 测试 20/20 OK
原 15 受影响用例 + 新 host / expected-mandatory / grant-identity 用例（详见 JSON）。未跑旧 metrics 75/48。

## 4. 真实状态
`real_runtime_positives=0`：新账号不存在、profile 未写。**PRE1 已闭合；PRE2（新账号真实 20 查询 + 800 provider）/PRE3（写 SQL 被拒）/PRE4（SHOW GRANTS==计划、profile ready）仍 pending**，须待 root grant 创建后。

## 5. root 最小执行步骤（本轮不执行）
① 复核 plan_sha==`f92a5562…`、四条 statement sha、account_host==172.20.0.1、host_verified==`b3fbf419…`；② `python -B ops/doris/prepare_readonly_514.py inspect` → objects_all_exist / account_host_matches_observation 为 true 且 existing_matches=[]；③ 按 planned_statements.sql 顺序 seq1（密码本机随机注入 `:password`）→ seq2 十条 GRANT，前提不满足即停、不重放；④ seq3 SHOW GRANTS（白名单列）→ seq4 `check_grant_shape(rows, expected_user='commerce_dev514_ro', expected_host='172.20.0.1')`；⑤ 另授权写本机 profile（schema @2，account_host=172.20.0.1，plan.sha256=`f92a5562…`）；⑥ PRE2/3/4。精确命令见 JSON。

## 6. 如实披露
FE 来源 172.20.0.1 为本机 Docker bridge 地址，网络变化时 inspect 将拒绝（需新 revision）；Doris 不支持 `@@hostname`（不猜测）；新账号 `@'172.20.0.1'` 的 SHOW GRANTS 精确回显待 PRE4 实测（check 按精确字面校验）。

## 7. 状态
blocking_findings 无。app_readonly_user_created=false；real_application_profile_written=false；G4_closed=false；local 8/20；local_release_approved=false；full_project_complete=false。待 root 交同 Flash6 定点审；之后才能 root 本机执行 grant。已停写。
