# M4-02 独立审批 — 第 2 轮复审（口径契约与受控读视图）

> 机器可读权威：`M4-02_review.json`（SHA256 `7744acc7bed3b1a101659a982a8490e68e30a4ec4b00fd1873c500c0733439ee`，45903 bytes）——本 MD 由该 JSON 机械渲染，数值/结论/指纹逐项对应。
> 审批者：独立原生 DSH 审批者（flash；fallback 未触发）｜job `hub-27-mx8dcr2g` / session `session-32617817-6343-4fac-837c-3f0baae03a91` / tier=flash / model=MiniMax-M3.1-Flash / provider=yijing
> 身份收据：`docs/implementation/runtime/M4-02_flash_review_dispatch.json`（sha `0eb42b0ad5f8126e260d42603fdde7214eca0008ed853e622640cd2e57deade1`）；完成收据：`docs/implementation/runtime/M4-02_review_completion.json`（sha `03d878c5e8db24056e2ae584d3fe1c06e3294cdc492d21958387080d5fe9c773`）
> 执行者身份：`docs/implementation/runtime/M4-01_pro_dispatch.json`（job `hub-25-mx8a2531` / session `session-c84bced9-ff45-408c-9e1b-6e0cfebc419c` / pro / glm-5.3-flash / yijing）——M4-01 起的同会话延续；root 台账记 executor_turn=5（minimum 5）、executor_prior_turn=4，非新 spawn。

## 结论：`pass`

pass = M4-02 当前版本（execution_report.json SHA256=bbf46af106c2138bc41d1b3e6aa13194503fef713158c316b04aa472b0d440ec，report_version=2）在其阶段范围内（口径契约、受控只读投影、只读权限、空 schema/元数据空间、读客户端）通过。第 1 轮唯一阻断 B-01 已由审批者独立以真实 M4 账户复算证实修复：当前 m4_m13_global.sql 实测 base=96470、delivered_total=96478、missing_delivered=8、missing_estimated=0、time_anomaly=0，与冻结独立源 C03 exclusions 完全一致，且 96478=96470+8+0+0 自洽；crosscheck 的 C11 已把三列与自洽式升级为硬断言，18/18 全通过（oracle 未改、仍为冻结三件）。第 1 轮 NB-01 已用生产者保留的非空 fixture（m4_probe_dml_dup / m4_probe_dml_uniq，各 1 行唯一 nonce sentinel；不入应用白名单、非业务数据）由审批者独立复验：应用层 sql_guard 全拒、DB 仅授 3 视图 SELECT_PRIV、引擎层对非空行 DELETE/INSERT/UPDATE 均 denied（errno 1105 LOAD command denied），仅 WHERE 1=0 no-op 被接受且 rows_affected=0，operator 前后快照逐行一致（0 真实行变化）——三层语义已按实测分列，不再称引擎 DML 全拒。本 pass 不表示：G4/索引/Recall/综合评论结论已完成（未实施、未冒称）；不表示 DW-REP-SCORE-001（D6 事实列 rep_review_score=MAX(review_score)）仓内已修复——仓内 MAX 字段仍在原处，M4 仅为口径正确绕过；不表示 96476/96478 诊断粒度或全评价均值可作分母；不表示 M4-03 装载已获授权。环境说明：本轮数据库侧实测由本审批会话在中断前完成（11:43-11:45，真实 M4 账户 + operator 只读快照；产物在隔离 Temp 并逐件计哈希）；主机重启后 Doris 当前不可用（9030/8030 均 ECONNREFUSED，MCP DB 工具同样拒绝），故恢复后未重复数据库探针，文件侧全部改为字节级实算复验。

---

## 被审版本绑定

| 项 | 值 |
|---|---|
| 执行报告 JSON SHA256 | `bbf46af106c2138bc41d1b3e6aa13194503fef713158c316b04aa472b0d440ec`（21559 bytes）|
| 与 root 交付值一致 | `true` |
| 执行报告 MD SHA256 | `4f35314600b35093927c2916226196798dc43c9d82aa69fbda04f95f8cce4bc7`（3812 bytes）|
| report_version | 2 |
| 取代 | M4-02-review-1 |
| 评审时间 | 2026-12-04T12:20:00+08:00 |

## 前轮发现闭合情况

### B-01 — m4_m13_global.sql 排除数恒 0 同义反复 → `closed`

模板现按 excluded_reason 直接计数并新增 delivered_total；审批者以真实 M4 账户实测 base=96470、delivered_total=96478、missing_delivered=8、missing_estimated=0、time_anomaly=0，与冻结独立源 C03 exclusions {8,0,0} 完全一致，自洽式 96478=96470+8+0+0 成立；crosscheck C11 已把三列、delivered_total==C02 orders、自洽等式升级为硬断言；18/18 全通过。模板 SHA 由 c2dcda0b… 变为 bacc59b0…。

### NB-01 — 引擎层未拦截对 M4 自有 operator 写表的 DELETE → `closed_as_classified`

审批者以生产者保留的非空 fixture 独立复验：应用层 sql_guard 6/6 全拒；DB 仅授 3 视图 SELECT_PRIV（fixture 上无任何授权）；引擎层匹配 sentinel 的 DELETE（dup/uniq）、INSERT、UPDATE 均 denied errno=1105，仅 WHERE 1=0 no-op 被接受且 rows_affected=0；operator 前后快照逐行一致（0 真实行变化）。契约与 MD 已按三层分列，不再称引擎 DML 全拒。装载后的回归义务见 NB-09。

### NB-02 — MD 生成器溯源不可核 → `closed`

MD 末句引用生成器实存路径与 sha 1706d6f69e102a5e…，本轮字节级实算一致（23547 bytes）；JSON artifacts 内同值；v1 生成器 90a081c1… 亦一致。

### NB-03 — DDL/DML 全拒表述过宽 → `partially_closed`

契约与 MD 已分层；安装实录 m4_view_install.json 字节未变、仍为宽表述 → 记为 NB-07（表述准确性，非阻断）。

### NB-04 — 新账户可见 mysql.user 元数据面 → `closed_as_documented`

契约 account_policy.default_metadata_face 已记录默认授予面、SHOW GRANTS 不对称、authentication_string 与 history_passwords 全空（无口令哈希外泄）；本轮不盲撤默认权、不改已批 grants。

### NB-05 — 保护指纹 64 项计数口径 → `closed`

保护校验与报告均写 64 条目 / 62 唯一路径并注明 d07 两个注册表重复登记；本轮独立实算 62/62 一致。

### NB-06 — D6 事实列 MAX 口径缺陷（DW-REP-SCORE-001） → `open_as_tracked_governance`

仓内 etl/d06_transform_dq.py 字节哈希 12ac80ee… 未变，MAX(review_score) 存储仍在 → 明确未修复、仅由 M4 按 D04 规则正确绕过；契约 known_exception 与 root 台账一致；M4 全部模板/视图用 rep_review_score_d04，12 模板无 MAX( 聚合；D07 六视图 DDL 未变且不含评分字段。修正须新数仓版本，root 统筹。

## 本轮阻断项

无（0 项）。第 1 轮唯一阻断 B-01 经独立复验已实际解决，未发现新的阻断缺陷。

## 本轮非阻断项

### NB-07 — 安装实录仍为宽表述，与 v2 报告的 NB-03 闭合声明不完全相符

- **说明**：契约 schema_whitelist.denied_for_app 与报告 MD 已按应用层/引擎层两层（及三层）表述；但安装实录 docs/implementation/M4-02/m4_view_install.json 字节与 v1 完全相同（ddef65a3afc81cbd383bd17307596a1a08fbbe23db365eed4f910c8d045f1644，1734 bytes），其 grants.policy 仍写 仅批准 m4 投影 SELECT；基表/候选库/DDL/DML/管理权拒绝；原 commerce_app 不动。v2 报告 nb03_two_layer_wording 行称安装证据与 MD 均按两层表述，与该文件实际字节不符（NB-03 仅部分闭合）。
- **影响**：表述准确性层面，不影响任何权限、数据或口径实证：契约（权威措辞）与 MD 已分层，NB-01 的三层实测结论亦已独立复验；安装实录是 10:24:52 的历史安装事实记录，不应被追改以免篡改历史。
- **后续要求**：
  - 下一版报告更正 NB-03 行的范围表述（明确安装实录保留原始宽表述，且以契约分层措辞为准），或在不改动历史安装实录字节的前提下加注说明；不要求改写历史安装实录。

### NB-08 — 数据库当前不可用，本轮数据库侧断言的可复现性依赖中断前证据

- **说明**：主机重启后 Doris 未随进程恢复：127.0.0.1:9030 与 8030 均 ECONNREFUSED，MCP db_connect 同样 ECONNREFUSED。本轮数据库侧实测（B-01 三排除数与自洽式、NB-01 非空 fixture 前后对照、三视图与 D7 六视图 DDL 哈希、两账户授权枚举、两张空元数据表行数）全部来自本审批会话中断前的同会话实测（11:43-11:45），产物在隔离 Temp 并逐件计哈希，可核；文件侧全部改为字节级实算复验。
- **影响**：不影响本轮结论的成立（证据链完整且可核），但环境侧无法在本轮二次确认数据库实时状态。
- **后续要求**：
  - root 在 Doris 恢复后复跑一次 m4_install_views.py --verify 与 m4_oracle_crosscheck.py（或等价只读探针），确认 16/16 与 18/18 仍成立；结果并入阶段推进记录即可，无需再出评审。

### NB-09 — M4-03 装载前后必须各复跑一次隔离 fixture 写权限回归（本阶段不放行 corpus 写入）

- **说明**：NB-01 的结论限定在当前两表为空或仅 sentinel 的状态：应用层 sql_guard 全拒、DB 仅授 3 视图 SELECT_PRIV、引擎层对非空行 DELETE/INSERT/UPDATE 均 denied（errno 1105），仅 WHERE 1=0 no-op 被接受。M4-03 装载真实小样后，m4_review_index_map / m4_review_sanitized_text 将不再为空，该结论必须重新验证。
- **影响**：若装载后出现任何真实行变化，说明应用账户存在有效写路径，必须立即阻断并通知 root，不得放行后续 corpus 写入。
- **后续要求**：
  - M4-03 装载前：以真实 commerce_m4_app 对 m4_probe_dml_dup / m4_probe_dml_uniq 各 1 行 sentinel 复跑匹配 sentinel 的 DELETE、INSERT、UPDATE 与 WHERE 1=0，并记录 errno/rows_affected；operator 前后逐行快照。
  - M4-03 装载后：对同两表以相同语句集复跑一次（尤其装载后的非空表 DELETE），并把前后快照与结论写入该轮报告。
  - 任一次出现真实行变化 → 立即阻断该阶段、通知 root，不得放行 corpus 写入。
  - 同时评估把 operator 写表移出应用账户可达 schema 的可行性（可选，root 统筹）。

## 核验项（本轮独立复算）

| # | 核验项 | 方法 | 结果 |
|---|---|---|---|
| R2-01 | 本轮绑定当前执行报告 v2（实际读取，非沿用前轮） | 字节级实算 execution_report.json SHA256 与长度 | **pass** |
| R2-02 | 报告 v2 内部 path→sha256 声明逐条复核 | 解析报告 JSON 内 42 条 path/hash 声明并逐条字节级复算 | **pass** |
| R2-03 | 上游保护基线零漂移（双口径） | 自 M4_pre_dispatch_protected_hashes.json 取全部条目逐条字节级复算 | **pass** |
| R2-04 | 执行报告 MD 与 JSON 一致 + 生成器溯源可核（NB-02） | 读 MD 全文并核对 JSON 关键数字；实算生成器文件哈希 | **pass** |
| R2-05 | B-01 修复独立复验（真实 M4 账户跑当前模板） | 以真实 commerce_m4_app 经 M4 客户端 run_template 跑当前 m4_m13_global.sql，与冻结独立源 C03 exclusions 对照 | **pass** |
| R2-06 | B-01 覆盖缺口已闭合（代码断言真正覆盖三列与自洽式） | 逐行审读当前 m4_oracle_crosscheck.py 的 C11 块 | **pass** |
| R2-07 | 18 case 当前复跑（本轮实际，非前轮证据） | 本轮实跑审批者自有 18-case 对照脚本（真实 M4 账户 + 冻结 oracle） | **pass** |
| R2-08 | NB-01 应用层：sql_guard 全拒 | 以 M4 白名单参数直接调用 validate_sql 覆盖 6 条语句 | **pass** |
| R2-09 | NB-01 引擎层：非空行 DELETE/INSERT/UPDATE 实测 | 以真实 commerce_m4_app 对 m4_probe_dml_dup / m4_probe_dml_uniq 各 1 行 sentinel 执行匹配 sentinel 的 DELETE、INSERT、UPDATE 与 WHERE 1=0 | **pass** |
| R2-10 | NB-01 实际数据前后对照（零真实行变化） | operator 只读快照 before/after 逐行比对 | **pass** |
| R2-11 | NB-01 三层语义分列且不再称引擎 DML 全拒 | 审读契约 schema_whitelist.denied_for_app 与报告 MD NB01 行 | **pass** |
| R2-12 | NB-01 fixture 边界不外溢 | 在 12 个模板 + 客户端 + 契约 + 2 个注册表中检索 fixture 名 | **pass** |
| R2-13 | NB-03 分层表述落地范围核对 | 逐字节比对 m4_view_install.json 与 v1 归档 | **partial** |
| R2-14 | NB-04 默认元数据面如实记录 | 审读契约 account_policy.default_metadata_face 与 v2 报告 | **pass** |
| R2-15 | NB-05 保护计数双口径 | 审读 protection_verification.json 与报告 MD/JSON | **pass** |
| R2-16 | NB-06 / DW-REP-SCORE-001 边界（仓内 MAX 字段仍未修） | 审读契约 source_of_truth.known_exception、root 字段例外台账与报告措辞 | **pass** |
| R2-17 | 三个 M4 视图 live 定义未变 | operator 只读取 SHOW CREATE VIEW 并计哈希 | **pass** |
| R2-18 | 两张 operator 元数据表仍空 | operator 只读计数 + 审读注册表 entries | **pass** |
| R2-19 | 授权未变（最小面） | 以两账户自视角读 information_schema.table_privileges | **pass** |
| R2-20 | 旧 D7 六视图 live DDL 未变 | operator 只读取 SHOW CREATE VIEW 并计哈希 | **pass** |
| R2-21 | 安全扫描链无自指/无循环 | 审读 security_scan.json（pre）与 publication_scan.json（post）并实算 | **pass** |
| R2-22 | 新 M4 私有配置 secret 仅内存注册、零外泄 | 审读扫描方法声明 + 本轮复扫公开工件与自有 Temp 工具 | **pass** |
| R2-23 | M4-01 安全 hold 历史字节不变，以 release marker 判已释放 | 实算 hold 与 marker 哈希并核对 marker 绑定项 | **pass** |
| R2-24 | 报告 v1 不可变历史保留 | 实算 superseded 三件哈希 | **pass** |
| R2-25 | 第 1 轮评审历史归档不可变 | 本轮实算归档两件哈希并与第 1 轮交付比对 | **pass** |
| R2-26 | 离线回归（本轮实跑） | 本轮实跑 tests/m4 | **pass** |
| R2-27 | 环境：数据库当前不可用（如实） | 本轮恢复后探测 Doris 与 MCP DB 工具 | **pass_with_note** |
| R2-28 | 范围纪律 | 审读本轮动作清单 | **pass** |

### 关键证据

- **R2-01** — 实算 bbf46af106c2138bc41d1b3e6aa13194503fef713158c316b04aa472b0d440ec / 21559 bytes，与 root 交付值一致；report_version=2
- **R2-02** — 42/42 一致（含 12 个 M4 SQL 模板、4 个测试文件、2 个注册表、契约、客户端、两个脚本、4 件 M4-02 产物、superseded 三件、oracle 三件）
- **R2-03** — 64 条目 / 62 唯一路径 → 62/62 一致，mismatch=0、missing=0；requirements-d07.lock.txt 因 UTF-8 BOM+CRLF 一度疑似不符，经原始字节复算确认仍为基线值 c3994e5f…（非漂移）
- **R2-04** — MD 末句引用生成器 C:\Users\Administrator\AppData\Local\Temp\m4_02_gen_report_v2.py sha 1706d6f69e102a5e…，该文件实存且字节级哈希一致（23547 bytes）；JSON artifacts 内同值；v1 生成器 90a081c1…（18808 bytes）亦一致；关键数字（96478=96470+8+0+0、6534/96470、98673/4.0864、14494/98673、14139、18/18、16/16、22/22、64 条目/62 唯一路径）逐项一致
- **R2-05** — 实测 base_orders=96470、delivered_total=96478、missing_delivered=8、missing_estimated=0、time_anomaly=0、late_orders=6534；三排除数与冻结源 {8,0,0} 完全一致；自洽式 96478=96470+8+0+0 成立；guard 仅放行 commerce_dw.m4_v_order_scope；查询前后 gate/pointer/dv 一致；base/late 与 C11 一致、rate4dp=0.0677
- **R2-06** — C11 现断言 base==96470、late==6534、rate4dp==0.0677、exclusions 三列 == C03 exclusions、delivered_total == C02 orders(96478)、identity_ok（base+三排除==delivered_total）；前轮三列无断言的缺口已消除
- **R2-07** — cases_run=18 / cases_ok=18 / all_ok=true / failed=[]；oracle 未改（oracles.json 仍为 178957a7…）；冻结三件本轮字节级复核一致，未在冻结目录原地执行
- **R2-09** — 匹配 sentinel 的 DELETE（dup 与 uniq 各试）、INSERT、UPDATE 全部 denied errno=1105（LOAD command denied to user commerce_m4_app）；仅 DELETE ... WHERE 1=0 被接受且 rows_affected=0（no-op，未触权限评估）；SELECT fixture 被拒（Access denied）
- **R2-10** — before 与 after 完全一致：dup=[1|sentinel|20261204112023|2026-12-04 03:20:23]、uniq=[1|sentinel|20261204112030|2026-12-04 03:20:31]，各 1 行；fixture_rows_unchanged 两项均 true；未出现审批者探针行；业务表 m4_review_index_map/m4_review_sanitized_text 仍 0 行；dwd_fact_order 仍 99441 行；fixture 上应用账户无任何授权（grants=[]）
- **R2-16** — 契约 known_exception 明示 D6 事实列 rep_review_score=MAX(review_score)（d06_transform L630）为真实口径缺陷、单列治理跟踪、不得称仓内已修复；root 台账 M4_warehouse_field_exceptions.json（DW-REP-SCORE-001，status=independently_confirmed_by_M4-02_review-1）所载 blocked_uses/required_future_fix 与之相符；本轮复核 etl/d06_transform_dq.py 字节哈希 12ac80ee… 未变，即仓内 MAX 存储仍在；M4 全部模板/视图仍用 rep_review_score_d04，12 个 M4 模板无任何 MAX( 聚合
- **R2-19** — commerce_m4_app 恰 3 条 SELECT（m4_v_order_scope / m4_v_category_member / m4_v_review_evidence）；commerce_app 恰 6 条 SELECT（D07 原六视图），两集合不相交；未新增、未回收、未扩大
- **R2-21** — pre：固定集 22 文件、findings=0、诚实声明 covers_final_report=false；post：2 文件、findings=0、binding 内含当前报告两件真实 sha（json bbf46af… / md 4f353146…，本轮实算一致）；post 自身哈希 9bbb374a… 未反写报告；报告仅出现 post 文件路径 → 链无循环、报告与扫描件互不自指
- **R2-23** — M4_security_hold.json 实算 514520e8…（504 bytes，与 marker 内 hold_sha256 相同 → 字节保留）；权威为 runtime/M4_security_release.json（a78ef14b…），其绑定的 M4-01 评审 json 哈希 9c50bca2… 与本轮实算的 reviews/M4-01_review.json 一致 → 已释放判定成立，hold 文件存在不判 active
- **R2-27** — 127.0.0.1:9030（FE 查询口）与 8030（HTTP 口）均 ECONNREFUSED，MCP db_connect 亦 ECONNREFUSED；DSH GUI 3080 存活（401=存活需鉴权）。故恢复后未重复数据库探针；本轮数据库侧断言全部来自中断前同会话实测（11:43-11:45，真实 M4 账户 + operator 只读快照），产物在隔离 Temp 并逐件计哈希

## 治理跟踪（不冒称已修复）

- **G-01｜DW-REP-SCORE-001（D6 事实列 rep_review_score=MAX）**（open（root 统筹，须新数仓版本））：M4 全部视图与模板按 D04 规则重算，MAX 仅作诊断列；仓内 MAX 字段仍在，不得表述为已修复；修正须新数仓版本与兼容性发布，不改 activeB、不追溯改写既有评审事实。（见 NB-06 与 R2-16）
- **G-02｜NB-01 引擎层 DELETE 例外**（open（随 M4-03 装载前后回归））：不得表述为物理不可写；M4-03 装载前后各复跑一次隔离 fixture 写权限回归，出现任何真实行变化即阻断并通知 root。（见 NB-01 与 NB-09）
- **G-03｜G4 / 索引 / Recall / 综合评论结论**（未实施（不冒称））：m4_v_review_evidence 的 text/index 本阶段仍 NOT READY（两表 0 行、index_ready/text_ready=0、index_version=NULL、m4-index-not-loaded）；G4 未放行，不输出带评论证据的综合结论。（见 R2-18）
- **G-04｜环境恢复后复跑**（open（root，Doris 恢复后））：Doris 恢复后复跑 verify-only 与 oracle 对照，确认 16/16 与 18/18 仍成立。（见 NB-08 与 R2-27）

## 未测 / 不在本阶段范围（如实）

- G4 放行、索引构建、Recall 评测、综合评论结论：本阶段未实施、未冒称。
- D6 事实列 rep_review_score 的实际修正（须新数仓版本，root 统筹）：本阶段未做；仓内 MAX 字段仍在。
- 非空业务表上的 DELETE 实际删除效果：当前不可测（应用账户无 INSERT 权限、装载前两表为空），须 M4-03 装载后复测（NB-09）。
- base 契约 config/metrics/commerce_metrics_v1.json 中 M1–M12 逐条口径的重新推导：本阶段未做，仅核绑定哈希零漂移 + M13/M15 与已批 lineage 及独立 oracle 一致。
- D7 六端点的业务数值重新推导：本阶段未做，仅核原权未变、live DDL 未变且不含评分字段。
- M4-01 检索小样覆盖与 KB/probe 产物：非本阶段范围，仅核其报告哈希与 release marker 链。
- 本轮恢复后未重跑数据库探针（Doris 不可用）：数据库侧结论均引自本会话中断前实测并逐件计哈希（见 R2-27、NB-08）。

## 本轮新跑 vs 复用

**审批者本轮新跑**：
- 执行报告 v2 及其 MD/4 件 M4-02 产物/契约/注册表/12 模板/两脚本/4 测试/superseded 三件/oracle 三件/runtime 收据的字节级 SHA256 实算
- 执行报告 v2 内 42 条 path→sha256 声明逐条复算（42/42）
- 上游保护基线 64 条目 / 62 唯一路径逐条字节级复算（62/62）
- 恢复后 Doris 与 MCP DB 可用性探测（9030/8030/ECONNREFUSED）
- B-01：真实 M4 账户跑当前 m4_m13_global.sql，与冻结源 C03 exclusions 及自洽式对照
- NB-01：真实 M4 账户对两个非空 fixture 执行匹配 sentinel 的 DELETE/INSERT/UPDATE 与 WHERE 1=0（引擎层）+ M4 白名单 sql_guard 同语句集（应用层）
- NB-01：operator 只读前后快照（fixture 行/计数/授权、两张业务元数据表行数、dwd_fact_order 行数）
- 三 M4 视图与旧 D7 六视图 live DDL 哈希复核（与第 1 轮逐条比对）
- 两应用账户自视角授权枚举（table_privileges）
- 18-case 独立对照复跑（真实 M4 账户 + 冻结 oracle）
- tests/m4 离线回归复跑（22/22）
- 16 个应用面文件的 fixture 名泄漏检索（0 命中）
- 生成器三件（v2/v1/扫描脚本）字节级哈希复核
- 报告 MD 全文阅读与 JSON/MD 关键数字一致性核对
- 第 1 轮归档两件、superseded 三件、hold/marker、root 台账与字段例外台账的字节级复核
- 公开工件与自有 Temp 工具的 secret 复扫（0 命中）

**复用未重跑**：
- 第 1 轮已完成的 oracle 隔离复算（副本在 Temp/oracle_copy，本轮只复核冻结三件字节未变）
- 第 1 轮的 fail-closed 七路实证（out_failclosed.json）与 D7 保护套件（sql_guard 36/36、monthly_analysis golden 37/37）——文件与受保护文件哈希本轮已复算确认未变
- D6 发布状态/pointer/gate：本轮只读复用（active_data_version.json 与 release_gate.json 字节未变）

- **执行者自报**：执行者自报本轮新跑 9 条命令 + 复用 3 项（见 execution_report.json.executed_real_commands）；审批者未复核其执行过程本身，仅独立复算其结论。executor_turn=5（root 台账）。
- **执行者历史**：hub-25-mx8a2531 / session-c84bced9-ff45-408c-9e1b-6e0cfebc419c（pro，glm-5.3-flash，yijing）——M4-01 起同会话延续，第 5 回合，非新 spawn。
- **评审回合历史**：hub-27-mx8dcr2g / session-32617817-6343-4fac-837c-3f0baae03a91（flash，MiniMax-M3.1-Flash，yijing）——turn1 完成并落盘真收据（status=done）；review-2 的 turn2 在进程中断前已产出数据库侧证据（保留于隔离 Temp）；恢复后 turn3 闭合本轮评审，未产生新 spawn job。

## 审批者边界

- 未修改任何执行物/代码/数据/服务/权限/KB/global；未重放 installer、未改密码、未改授权、未改 D6 事实列或发布指针/gate、未改 M4-02 任何产物。
- 仅写入 docs/implementation/reviews/M4-02_review.json 与 M4-02_review.md 两个评审文件；第 1 轮评审件已按字节归档至 reviews/history/ 后不再改动。
- 未派发任何任务、未自开后续阶段；是否放行 M4-03 由 root 依收据确认后决定。
- 未读取任何 agent 私有 analysis；仅消费公开证据（执行报告、任务书相关产物、冻结 oracle、上游保护清单、dispatch/完成收据、root 协调台账与字段例外台账）。
- 未自批、未修改执行者报告；不代 root 关闭 dispatch 收据、不代 root 推进阶段。
- 唯一越出纯只读的语句：针对本阶段自有、无业务数据的 fixture 表执行匹配 sentinel 的 DELETE/INSERT/UPDATE 与 WHERE 1=0（题设明确允许的面）；实测 0 行影响，前后快照已记录。
- Doris 不可用期间未以任何方式绕过服务限制：数据库侧结论一律引自本会话中断前实测并逐件计哈希，未以推断冒充实测。

## 退修历史

- 第 1 轮 `M4-02-review-1` → `changes_requested`（blocking 1 / non-blocking 6），审的版本 `01f4769254530ac264a3d4ff2b3351f14de789bfa53e831071edca1cd1d068a5`，2026-12-04T10:47:38+08:00
  - 阻断 B-01（M13 排除数恒 0 同义反复）；非阻断 NB-01…NB-06。
  - 归档：docs/implementation/reviews/history/M4-02_review_1.json（ad376861…）+ .md（bada6de9…），字节原样保留
- 第 2 轮 `M4-02-review-2` → `pass`（blocking 0 / non-blocking 3），审的版本 `bbf46af106c2138bc41d1b3e6aa13194503fef713158c316b04aa472b0d440ec`，2026-12-04T12:20:00+08:00
  - B-01 独立复验通过并闭合；NB-01 按三层语义闭合；NB-02/04/05 闭合；NB-03 部分闭合（转 NB-07）；NB-06 仍为仓外治理跟踪；新增 NB-08（环境）与 NB-09（M4-03 装载前后写权限回归义务）。同会话续审：turn1 真收据已落盘，中断的 turn2 证据保留，恢复后 turn3 闭合，未虚构新 spawn job。
  - 归档：本文件与 M4-02_review.md（下一轮若再评审，须先按字节归档为 history/M4-02_review_2.*）

- 第 1 轮评审件已按字节原样归档至 reviews/history/（json 42709 bytes / md 27298 bytes；本轮实算哈希与第 1 轮交付一致），归档件不再改动。第 1 轮的 B-01 与 NB-01 至 NB-06 结论保留在归档件中，未被本轮覆盖或抹除。

## 能力范围纪律

**已核验**：
- 口径契约：M16/M13/M15 冻结定义与数值经独立复算成立；B-01 所述排除数展示缺陷已由生产者修复并经审批者以真实 M4 账户复验
- 受控只读投影：3 视图 live DDL 指向当前 active B、分粒度正确、无 fanout（本轮 DDL 哈希与第 1 轮一致）
- 只读权限：M4 账户恰 3 视图 SELECT；commerce_app 恰原 6 视图 SELECT，集合不相交；基表/D7 视图/候选库/DDL/INSERT/UPDATE 拒；仅 DELETE no-op 为引擎接受且 0 行变化
- 空 schema/元数据空间：两 operator 表 0 行、就绪标志 0、index_version NULL
- 读客户端：注册表/契约/base 装载与版本校验、fail-closed、查询前后 gate/pointer 一致、白名单参数化复用、无 root/D7 fallback
- 证据可核性：报告 42 条声明、保护 62 唯一路径、oracle 三件、生成器三件、扫描链两件、评审归档两件，全部字节级实算一致

**未实施 / 未冒称**：
- G4 放行、索引与 Recall、综合评论结论（未实施）
- D6 事实列 rep_review_score 的修正（仅治理跟踪；仓内 MAX 字段仍在）
- 非空业务表上 DELETE 的实际删除效果（不可测，M4-03 装载后复测）
- 96476/96478 诊断粒度或全评价均值作分母（口径禁止，未采用）
- M4-03 装载与其后的任何业务结论（本阶段不涉及）

---

- 权威件：`docs/implementation/reviews/M4-02_review.json`（SHA256 `7744acc7bed3b1a101659a982a8490e68e30a4ec4b00fd1873c500c0733439ee`）
- 本 MD 不含自身哈希；JSON 亦不含自身或本 MD 的哈希（禁止自指）。
- 以上为本轮在当前机器实算的 SHA256（字节级；BOM/CRLF 规范化已校准），唯一权威。执行报告 v2 内 42 条 path→sha256 声明本轮逐条实算复核：42/42 一致；上游保护基线 64 条目 / 62 唯一路径逐条实算：62/62 一致（mismatch=0、missing=0）。本 JSON 不含自身哈希，也不含 M4-02_review.md 的哈希（禁止自指）；MD 携带本 JSON 的实算哈希以供对账。
