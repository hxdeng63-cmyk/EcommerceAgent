# APP514-RO-PLAN 修订2 独立评审（review_id: APP514-RO-PLAN-review-2）
- verdict: **pass**（最终连接器/计划器代码 + plan v2 可供 root 精确 grant 考虑；PRE-1 已由本轮自有只读实测闭合；PRE2/3/4 待后续；**不含 --apply 能力、不含 G4 闭门**）
- reviewer_session: session-3e229c1a-c0bf-4d73-8565-145bd3d6c726（yijing/glm-5.3-flash/flash，actual_turn=6）
- producer_session: session-b99909a4-f626-4589-ad20-0b92c54829a8（nativePro yijing/glm-5.4，actual_turn=7，CLOSED 停写）
- r2 冻结锚：manifest_r2 da674cf2...03964（20 件）；scope 908fb747...21cca；report 54e9f996...f7de；旧源 manifest 94ae67f8...8e06f
- original_business_evidence_reused_from：首审 review.json（f34f943f...77b9，reviewer_actual_turn=5）

## 一、冻结核验与保存性
- 4 冻结件精确字节匹配；20 件 r2 manifest + 57 immutable witnesses 全字节匹配；4 源声明 SHA=实际字节。
- 4 个 r1 旧源归档（同字节核验）且 live 已改；r1 27+32 冻结集仅这 4 处漂移（有归档）零意外漂移；首审 review.json（f34f943f...）字节未动，41 指纹中 37 仍现场验证、4 漂移项归档。

## 二、plan v2（account_host=172.20.0.1，不使用 '%'）
- plan_sha f92a5562... 按 v2 canonical 公式（排除 doris_version）复算一致且与报告一致；4 条语句 SHA 复算全对（seq4 改为 canonical rule 文本 hash——首审 NB-2 闭合，不再空串 hash）。
- CREATE USER 与全部 10 条逐对象 SELECT 都钉在 commerce_dev514_ro@172.20.0.1；network_hosts 保持 {127.0.0.1, localhost, ::1}（172.20.0.1 只是账号 identity，不是 socket 目标）；10 对象闭包与首审批准集相同；旧 plan（f8647a54）与 planned_statements.sql 原路径字节完好未被覆盖。
- host_verified 链：plan 常量 == host_observation.json 自记录 observation_sha256 == FE 观察源 host 172.20.0.1（canonical 串行化为 producer 定义，见 NB-5；根可依赖冻结观察文件字节）。

## 三、运行时连接器（19 例独立矩阵，直连产品）
- expected_plan_sha256 **强制**：缺失/空/abc/63hex/int 在工厂构造即拒（EXPECTED_PLAN_SHA_REQUIRED/INVALID，零连接）；public_status 无 expected 永不 ready；profile 自称 sha 与 expected 不符拒（首审 NB-1 闭合）；绑定真实冻结 plan sha 才 ready。
- **host 身份拆分**：profile.host 仍仅 loopback 且进 mysql kwargs（网络 endpoint=127.0.0.1:9030）；account_host 必须等于已观测 172.20.0.1——127.0.0.1/%/172.20.0.2/localhost/其他 IP/None/缺键全部 ACCOUNT_HOST_MISMATCH/SCHEMA 拒绝；kwargs 不含 account_host。
- 自由值不可绕过（root 用户/commerce_dw/3306 均拒）；异常脱敏延续（user/password/DSN 全打码、失败非空成功）。

## 四、计划器（31 例独立矩阵）
- build_plan 确定性再生冻结 plan_sha（doris_version 排除法实证：换版本号 SHA 不变）；primary 已存在 → NEW_USER_ALREADY_EXISTS 中止（不再静默 _vN）；planned_statements 仅接受 @172.20.0.1（'%'/127.0.0.1/其他全拒）。
- check_grant_shape 强制 expected_user+expected_host：恰 user@172.20.0.1+10 对象 Select_priv 才过；sameuser@'%'/other-host、otheruser@同 host、多余/缺失/空 TablePrivs、全局 Node、catalog/db 权限、禁止权限串全拒；Usage_priv 正常区分。
- inspect 观察守卫：FE 源 host != 172.20.0.1 时 account_host_matches_observation=false，main plan 拒绝 ACCOUNT_HOST_OBSERVATION_MISMATCH；匹配才写盘（仅 plan.json+planned_statements.sql、无密钥、sha==f92a5562）；inspect 零写全 SELECT/SHOW。
- apply 仍无条件禁用零连接。

## 五、PRE-1 本轮闭合（自有实测）
- 本轮只读 SELECT USER()/CURRENT_USER()：FE 看到 'root'@'172.20.0.1' == plan v2 account_host → 机器可判条件闭合；endpoint 仍 loopback:9030；无 '%' 通配。

## 六、测试与终态
- 作者 20 测试（runtime 12 + planner 8，含新 host/绑定/身份测试）进程内重定向后 20/20 通过；未跑旧大套件。
- 终态完整性 81 项（4+20+57）全部未变；继承项（MC-07C loader 缺口/坏引用）仍未改，如实披露。

## 七、结论与边界
- blocking=[]；non_blocking：NB-3-carried（M19 run 表绑定设计）、NB-4（plan hash 公式未内嵌版本号，建议纳入 PLAN_VERSION）、NB-5（host_verified canonical 串行化为 producer 定义，根可依赖冻结观察文件字节）。
- flags：app_readonly_user_created=false；real_application_profile_written=false；G4_closed=false；8/20；chat20/runtime_compat/release/deployment/full 均 false。
- 通过=最终代码+可供 root 精确 grant 考虑的 plan v2；PRE2/3/4 为后续机器可判条件；不假称本轮可凭 --apply 改权限。root 核身份/字节后推进。
