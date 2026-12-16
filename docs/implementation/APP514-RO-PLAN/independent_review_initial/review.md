# APP514-RO-PLAN 独立评审（review_id: APP514-RO-PLAN-review-1）
- verdict: **pass**（组件与计划结构可审通过；**plan 不批准直接执行**——host 不匹配已实证，见执行前置条件 PRE-1..4，全部机器可判）
- reviewer_session: session-3e229c1a-c0bf-4d73-8565-145bd3d6c726（yijing/glm-5.3-flash/flash，actual_turn=5）
- producer_session: session-b99909a4-f626-4589-ad20-0b92c54829a8（nativePro yijing/glm-5.4，actual_turn=6，CLOSED 停写）
- 冻结锚：stopped_manifest b5a941f7...aa1f5（27 件）；scope 7fab67b7...3795a；execution_report a2fa7397...4fbbcf；plan_sha f8647a54...9e5ca

## 一、冻结核验
- 3 冻结文件 + 27 件 manifest + 32 immutable witnesses 全字节匹配；4 新源声明 SHA 与实际字节一致。

## 二、对象闭包与授权计划（10 对象）
- numeric20 闭包（作者冻结 sql_object_closure 证据）：8 对象 = 候选 7（dwd_fact_order/item/payment/review、dim_customer、bridge_order_category、m4_v_order_scope）+ M19 run 表 dwd_rt_rc2_0b5eedc0ffee（父514 dwd_fact_review 供 m19 lineage join，均在列）；M11 用候选 bridge 视图（非 legacy ads 视图——正则噪声已排除）；M13/15/16 走 m4_v_order_scope。
- review provider 两视图被 live services 实际消费（m4_doris_client_cand/m4_corpus_client/review_evidence_514/review_index/review_retrieval）；legacy-v2 列为候选超集（含 review_evidence_514 取用的 3 版本列）。
- 10 条 GRANT 全部 SELECT-only 逐对象，无 ALL/库级/全局/角色、无 mysql.*/information_schema 变相扩权、无历史失败 run 表；用户名确定性选择（primary→_v1/_v2，绝不覆写既有账号）；自由 identifier/非 loopback host/root 用户被 planner 拒绝。
- plan_sha256 自洽复算一致且与报告一致；planned_statements.sql 与 plan 逐条一致；CREATE USER 为 :password 注入模板（无明文）；语句 SHA 全部复算匹配（seq4 空文本 SHA 为披露项 NB-2）。

## 三、运行时连接器（合成 mysql 替身，45 例）
- 正向：惰性（调用前零连接）、逐调用新连接且参数精确（loopback/9030/用户/密码/超时/字符集）、逐调用复核 profile（漂移即拒）；public_status 无密钥；repr 安全；连接异常掩码（password/DSN 打码、保留失败非空成功）。
- 拒绝矩阵 factory0（连接前）：root/admin/etl/admin*/loader/grant/自由串/大写/_v0/_v01/坏后缀用户；短/含空白密码；172.20.0.2/example.com/% 主机；错/串/布尔端口；坏 db/m19/DV/父manifest SHA；plan authority/SHA 非法；**绑定 expected 后随机自称 plan_sha 被拒（PLAN_SHA_MISMATCH）**；父 manifest 越 DV-02 路径/漂移/内容不符。
- 无 .env/root 回退（静态证实：os.environ 仅 LOCALAPPDATA、'root' 字面量仅在禁用正则与 PLAN_AUTHORITY 常量）；模块无 CREATE/GRANT/服务能力。

## 四、计划器/骨架
- apply() 无条件 APPLY_DISABLED_THIS_BATCH（合法或垃圾输入皆然），计数工厂零连接；CLI 仅 inspect/plan（无 --apply）；inspect 全程 SELECT/SHOW 元数据（mysql.user 仅 user/host 两列；information_schema 存在性/definer；version_comment），零写。
- check_grant_shape 矩阵：恰 10 对象 Select_priv 才过；GlobalPrivs 仅 'normal: Usage_priv'（或空）正常区分；Catalog/Database/Resource 非空拒；空 TablePrivs/多余/缺失拒；身份不符/行数不符/禁止权限串拒。
- SHOW GRANTS 列形状有服务器实证：既有账号（commerce_app/etl/m4_app）回读列恰为 UserIdentity/GlobalPrivs/CatalogPrivs/DatabasePrivs/TablePrivs/ResourcePrivs（无 Password/认证串列保留）。

## 五、执行前实证与机器可判前置条件（本评审核心增量）
- **PRE-1 已实证 FAILED**：经已签 root 工厂只读 SELECT USER()——FE 眼中本机连接来源为 **172.20.0.1**（docker 网桥），≠ 计划 host 127.0.0.1。按原样执行会建出本机无法连接的账号。plan **不批准直接执行**：root 须重新推导 host（如 172.20.0.1 或显式 '%'）→ 重新生成 plan（plan_sha 变化）→ profile 以新 plan_sha 重写，方可进入授权。
- PRE-2 待闭门：CREATE/GRANT 语法本轮禁执行未验证（SHOW GRANTS 列形状有实证）；PRE-3 待闭门：definer 视图仅视图授权需新账号实测（先例 commerce_m4_app 仅视图授权可用，但非新账号证明）；PRE-4 设计在案（apply 骨架禁用 + grant 文件 SHA==plan_sha + one-shot 日志 + 不盲重放 + 不 drop 回滚）。

## 六、测试与终态
- 作者 15 测试（runtime 8 + planner 7）FIXTURE/REPO 进程内重定向到本 cwd 后 15/15 通过（含 --apply/假 grant 也不能执行、模块无执行动词、CLI 只写两文件无密钥）。
- 终态完整性 62 项（3+27+32）全部未变；MC07C/MC07D/800 数值按 SHA 复用，未重扫。

## 七、结论与边界
- blocking_findings：无（组件与结构无代码级错误；host 不匹配转化为 PRE-1 机器可判阻断，未替作者改代码）。
- non_blocking：NB-1 连接器 plan-sha 绑定需调用方传入 expected（建议常量化）；NB-2 seq4 空文本 SHA；NB-3 M19 仅绑定当前 run 表（设计使然）。
- flags：app_readonly_user_created=false；real_application_profile_written=false；G4_closed=false；local_default_metric_coverage=8/20；local_release_approved=false；full_project_complete=false（runtime_compatibility_approved=false、production_deployment_required=false）。
- 完成停写；root 裁定后才进入下一步（G4 闭门须先解 PRE-1..3 并按 PRE-4 受控执行）。
