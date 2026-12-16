# M4-02 独立审批 — 口径契约与受控读视图

> 机器可读权威：`M4-02_review.json`（SHA256 `ad37686103a7caa76a9efeeddd92a6282acdd16667b5bc9307d4070d13b3fc98`，42709 bytes）——本 MD 为其一致渲染，数值/结论/指纹逐项对应。
> 审批者：独立原生 DSH 审批者（tier=flash，model=MiniMax-M3.1-Flash，provider=yijing）
> 身份收据：`docs/implementation/runtime/M4-02_flash_review_dispatch.json`（job `hub-27-mx8dcr2g` / session `session-32617817-6343-4fac-837c-3f0baae03a91`）
> 执行者身份收据：`M4-01_pro_dispatch.json`（job `hub-25-mx8a2531` / session `session-c84bced9-ff45-408c-9e1b-6e0cfebc419c`，pro / glm-5.3-flash / yijing）——M4-01 起同会话延续，非新 spawn

## 结论：`changes_requested`（退修）

changes_requested = M4-02 当前版本（execution_report.json sha256=01f4769254530ac264a3d4ff2b3351f14de789bfa53e831071edca1cd1d068a5）在本阶段范围内（口径契约、受控只读投影、只读权限、空 schema/元数据空间、读客户端）存在 1 项阻断缺陷 B-01：受控模板 services/sql/m4_m13_global.sql 的 missing_delivered 排除数列为互斥谓词构成的恒 0 同义反复，与冻结契约 M13『missing_actual/missing_estimated/时间异常排除并显示排除数』及已批 lineage（冻结 oracle C03 exclusions missing_delivered=8）矛盾，且该列在 18-case 对照中从无断言，故 18/18 未暴露此缺陷。除 B-01 外，本阶段其余核验项全部由审批者独立复算通过：口径数字（rated 98673 / bad 14494 / avg 4.0864；M13 base 96470 / late 6534 / on_time 89936；M15 98673 / 4.0864；C08 并集去重 14139）、18-case 独立对照 18/18、oracle 隔离复算逐案全等、最小授权与拒绝面、分粒度无 fanout、空元数据空间、fail-closed 七路、私密配置 ACL 与 secret 扫描零命中、64 项保护基线零漂移，均为 pass。本 verdict 不表示 G4/索引/Recall/综合评论结论已完成（未实施、未冒称），不表示 D6 事实列 MAX 口径缺陷已修复（仅治理跟踪），亦不表示 96476/96478 诊断粒度或全评价均值可作分母。退修范围仅 B-01 所列模板谓词与对照断言，不需重装视图、不改数据/权限/契约/base。

---

## 被审版本绑定

| 项 | 值 |
|---|---|
| 执行报告 JSON SHA256 | `01f4769254530ac264a3d4ff2b3351f14de789bfa53e831071edca1cd1d068a5`（16425 bytes）|
| 与 root 交付值一致 | `True` |
| 执行报告 MD SHA256 | `75e4064e4f2bfdcb74421d9eaf16fd5d085b359f3a56eb0dc15a1fbf435f5382`（3837 bytes）|
| report_version | 1 |

## 阻断项

### B-01 — 受控模板 m4_m13_global.sql 的 missing_delivered 排除数列为互斥谓词构成的恒 0 同义反复，与冻结契约『排除并显示排除数』及已批 lineage（=8）矛盾

- **位置**：`services/sql/m4_m13_global.sql` L7（sha256 `c2dcda0b120fd9d7d64f366e8f3188b923a5142fe96f1d123c8825b08c9ab687`）
- **缺陷**：模板写作 SUM(CASE WHEN o.m13_eligible = 1 AND o.m13_excluded_reason = 'missing_delivered_date' THEN 1 ELSE 0 END) AS missing_delivered。在 m4_v_order_scope 中 m13_eligible=1 与 m13_excluded_reason 非空互斥（已批 lineage：m13_eligible=1 ⟺ m13_excluded_reason IS NULL；实测 eligible_with_exclusion_reason=0、ineligible_without_reason=0），故该表达式恒为 0，永远无法报告真实排除数。对照列 missing_estimated 亦无真实排除语义（以 estimated_date IS NULL 判定，恒 0 因当前无此类订单，但缺 m13_eligible 条件）。
- **独立证据**：
  - 模板原式输出 missing_delivered = 0（以 M4 账户跑 m4_m13_global.sql 实测）。
  - 修正式 SUM(CASE WHEN m13_eligible=0 AND m13_excluded_reason='missing_delivered_date' ...) 在同一 is_delivered=1 范围内 = 8。
  - m4_v_order_scope 上 is_delivered=1 的 m13_excluded_reason 分布 = {NULL: 96470, 'missing_delivered_date': 8}；delivered_total=96478；base=SUM(m13_eligible)=96470。
  - 冻结 oracle C03 exclusions = {missing_delivered: 8, missing_estimated: 0, time_anomaly: 0}（与审批者 DB 实测一致，与模板输出矛盾）。
  - 覆盖缺口：m4_oracle_crosscheck.py 的 C11 仅断言 base_orders / late_orders / rate，从未断言 missing_delivered 与 missing_estimated 两列 —— 故 18/18 不会暴露此缺陷。
- **影响**：M4 契约 M13 条目明文要求『missing_actual/missing_estimated/时间异常排除并显示排除数』，冻结契约不得改写；而 M4 侧唯一暴露排除数的受控模板恒报 0。后果：下游（M4-03+）若据 M4 模板公布 M13 cohort 分解，会公布『排除 0 笔』，而分母实际已排除 8 笔（delivered_total 96478 与 base 96470 相差 8），该口径解释在 M4 面上无法自证，并与已批 D04/D06 lineage（missing_actual=8）相矛盾。
- **不在本项范围**：M13 指标值本身正确且不需修改：base=96470、late=6534、late_rate=0.0677，与已批 D04 与冻结 oracle 一致（审批者独立复算）。本项只针对排除数展示列与其对照断言。
- **要求修复**：
  - 仅修改 services/sql/m4_m13_global.sql 的排除数谓词（模板级）：missing_delivered 应按 m13_eligible=0 AND m13_excluded_reason='missing_delivered_date' 计数，missing_estimated 应按 m13_excluded_reason='missing_estimated_date'（或等价的 excluded_reason 分布）计数，time_anomaly 同理；并确保三个排除数之和 + base = delivered_total（可在模板内加自洽校验列或在对照中断言）。
  - 把 C03 的 exclusions 三列纳入 m4_oracle_crosscheck.py 的断言（当前 C11 未断言），使 18-case 对照能真正覆盖该契约要求。
  - 修复后重跑 m4_oracle_crosscheck.py 与 m4_install_views.py --verify，并重发 M4-02 执行报告（本评审将据新版本复审）。
  - 修复不得改动：3 个 M4 视图定义、commerce_m4_app 授权、base 契约、64 项保护基线、D6 事实列与发布指针。
- **审批者动作**：不代为修改；退修交回执行者（root 统筹下一轮）。

## 非阻断项

### NB-01 — Doris 引擎层未拦截对 M4 自有 operator 写表的 DELETE（契约『DDL/DML/管理权拒』需限定表述）

- **说明**：以 commerce_m4_app（及既有 commerce_app）实测：INSERT INTO m4_review_index_map → denied（LOAD command denied）；UPDATE → 以表模型拒绝（Only unique table could be updated）；SELECT 两张 operator 表 → denied；但 DELETE FROM commerce_dw.m4_review_index_map / m4_review_sanitized_text → 被接受（FE __internal_schema.audit_log 记录 state=OK、error_code=0、stmt_type=DELETE）。现状影响为零：两表均 0 行，审批者探针前后行数实测均为 0（探针限定在本阶段自有、无业务数据的对象上，且这正是『应用应拒』要求验证的面）。M4-03 装载 index/text 小样后，该账户将获得对本可经 m4_v_review_evidence 读取的数据的有效写路径。该缺口不可通过收紧授权消除（账户本无 LOAD_priv），属 Doris 引擎行为；应用层 sql_guard 已独立实证拒绝 DELETE/UPDATE/INSERT 语句。
- **后续要求**：
  - M4 契约的 denied_for_app 应把『DDL/DML』限定为『应用层拒 + 引擎层对 M4 自有 operator 写表的 DELETE 未拦截』，避免下游误读为物理不可写。
  - M4-03 装载样本前后各跑一次 DELETE 回归探针（针对本阶段自有表、零业务数据），并把结论写进该轮报告。
  - 如后续 Doris 版本或表模型可收紧，评估把 operator 写表移出应用账户可达 schema。

### NB-02 — 执行报告 MD 的生成器溯源声明不可核

- **说明**：execution_report.md 末句称『本 MD 由其机械渲染；生成器 Temp/m4_02_gen_report.py，hash 见 JSON』；但 execution_report.json 内不含任何生成器字段或生成器哈希，且该生成器文件在本机不存在。公开记录的溯源声明按字面不可核，应更正为实际可核的渲染依据（或补齐生成器并把其哈希写入 JSON）。
- **后续要求**：
  - 下一版执行报告 MD 末句必须给出本机可核的渲染依据（生成器实存 + 哈希入 JSON），或删除该指向性声明。

### NB-03 — MD/JSON『基表/候选库/DDL/DML/管理全拒』在引擎层表述过宽

- **说明**：执行报告 MD 与 m4_view_install.json 的 grants.policy 均写『基表/候选库/DDL/DML/管理权拒绝』。就本阶段自有 operator 写表而言，引擎层 DELETE 未被拒（见 NB-01）；应用层拒与引擎层拒应分层表述（与 M4-01 的术语分层纪律一致）。
- **后续要求**：
  - 在安装证据与 MD 中按『应用层拒 / 引擎层拒』两层表述，与 NB-01 一并修订。

### NB-04 — 新 M4 应用账户可见 mysql.user 账号与权限清单（Doris 默认授予，非安装脚本显式授权）

- **说明**：commerce_m4_app 可读 internal.mysql.user（5 行：账号名 + 13 个权限标志）与 mysql.procs_priv；authentication_string 与 password_policy.history_passwords 全为空 —— 无口令哈希外泄。但 SHOW GRANTS 对 M4 账户可用、对既有 commerce_app 账户被拒（Access denied: GRANT privilege）→ 新旧应用账户的元数据面不对称。该 mysql Select_priv 来自 Doris 建号默认，非 m4_install_views.py 显式授权（脚本仅 GRANT SELECT_PRIV ON commerce_dw.<3 视图>）。
- **后续要求**：
  - 在 M4 契约的 account_policy 中记录该默认授予面与『无口令哈希』核验结论；若需最小化可评估回收 mysql 库的读权限。

### NB-05 — 保护指纹『64 项』为条目数口径（去重后 62 个唯一路径）

- **说明**：M4_pre_dispatch_protected_hashes.json 三张表为 files(9)+D06(28)+D07(27)=64 条目；其中 knowledge/generated/d07/d07_schema_registry.json 与 d07_metrics_registry.json 各出现两次（两次哈希值相同）→ 唯一路径 62。审批者独立复算：62/62 唯一路径 0 mismatch、0 missing，探针后复检仍全等；报告『64 项』的漂移结论为真，仅计数口径宜注明。
- **后续要求**：
  - 下一版保护校验记录同时写明『64 条目 / 62 唯一路径』两个口径。

### NB-06 — D6 事实列 rep_review_score=MAX(review_score) 口径缺陷：单列治理跟踪（不得因 M4 绕过而称已修复）

- **说明**：源级确认：etl/d06_transform_dq.py L630 以 MAX(review_score) rep 落 dwd_fact_order.rep_review_score，与已批 D04 代表规则（L240-244：score_valid=1 + NULL-last→answer DESC→review_key DESC）不同。DB 独立复算：score_valid=1 共 99224 行 / 98673 单（547 单为多评订单）；canon bad 14494 / avg 4.0864，MAX 口径 bad 14437 / avg 4.0889，57 单归类不同。结论：既非 oracle 误算、亦非列名映错，而是 D6 事实列的真实口径缺陷（审批者两套独立 SQL 分别命中 14494 与 14437，且与冻结 oracle 完全一致）。M4 侧处置正确：全部 M4 模板与 3 个 live 视图的 M16/M15 均用 rep_review_score_d04（canon），12 个 M4 模板中无任何 MAX( 聚合，MAX 口径仅以诊断列 rep_review_score_dwd_max 透传；契约明文禁止用 MAX 代替代表评分。D7 六端点复核：逐一核对 6 个 D7 应用视图的 live DDL，均不含任何评分字段 → 该缺陷未污染 D7 已发布端点；但『历史 D6 全字段正确』同样不可宣称（D6 事实列本身有缺陷，只是未被 D7 端点暴露）。
- **后续要求**：
  - 以独立数仓版本轮次修正 D6 事实列（root 统筹，M4 不得代改已发布 B/源码）；本项仅记录，不计入本阶段 blocking。

## 治理跟踪（非本阶段 blocking，不冒称已修复）

- **G-01｜D6 rep_review_score 口径缺陷**（open（root 统筹，需新数仓版本））：M4 以视图重算按 D04 口径，不修改已发布 B 与 D6 源码；源字段缺陷单列治理跟踪，禁止以『M4 已绕过』表述为『源字段已修复』。
- **G-02｜M4 契约『DML 拒』表述**（open（随 B-01 退修一并修订））：契约 denied_for_app 需区分应用层拒绝与引擎层拒绝（NB-01）。
- **G-03｜G4 / 索引 / Recall / 综合评论结论**（未实施（不冒称））：m4_v_review_evidence 的 text/index 本阶段 NOT READY（空表，index_ready/text_ready=0、index_version NULL）；G4 未放行，本阶段不输出带评论证据的综合结论。

## 核验项（审批者独立复算）

| # | 核验项 | 方法 | 结果 |
|---|---|---|---|
| C-01 | 审批者身份与独立性可核 | 读 root 保存的 dispatch 收据 M4-02_flash_review_dispatch.json（sha 0eb42b0a…） | **pass** |
| C-02 | 本轮绑定当前执行报告版本 | 本机实算 docs/implementation/M4-02/execution_report.json SHA256 | **pass** |
| C-03 | 交付物哈希逐条核对 | 实算 15 件报告/契约/注册表/脚本/报告件 + 12 个 SQL 模板 + 4 个测试文件 | **pass** |
| C-04 | 上游保护基线零漂移 | 独立复算 M4_pre_dispatch_protected_hashes.json 全部条目 | **pass** |
| C-05 | 冻结 oracle 三件与来源收据一致 | 实算三件 SHA 并比对 M4_oracle_support.json 声明 | **pass** |
| C-06 | oracle 隔离复算（不原地写冻结件） | 复制三件至 Temp/m4_02_review_flash/oracle_copy 后执行 source_oracles.py | **pass** |
| C-07 | expected 未从被测模板生成 | 审读 source_oracles.py 数据来源 + m4_oracle_crosscheck.py 取值路径 | **pass** |
| C-08 | 18-case 独立对照（审批者自有脚本） | Temp/m4_02_review_flash/p_crosscheck.py：M4 客户端模板 + 真实 M4 账户 + 冻结 oracle | **pass** |
| C-09 | M16 canon 独立 DB 复算 | 审批者自写 admin 只读 SQL：score_valid=1 + ROW_NUMBER(NULL-last→answer DESC→review_key DESC) 取 rn=1 | **pass** |
| C-10 | M16 MAX 诊断口径独立 DB 复算 | 直接读 dwd_fact_order.rep_review_score（非空行） | **pass** |
| C-11 | MAX≠canon 归因（排除 oracle 误算与列名映错） | 源码 etl/d06_transform_dq.py L630 与 L240-244 逐行核对 + DB 分布核对 | **pass** |
| C-12 | M13 独立 DB 复算 | 审批者自写 admin 只读 SQL 读 dwd_fact_order 的 late_flag/m13_excluded_reason | **pass** |
| C-13 | M15 独立 DB 复算 | 同 C-09 代表评分集合 | **pass** |
| C-14 | 单类/多类去重 | 桥表 (order,category) 去重与并集核对 + C07/C08 对照 | **pass** |
| C-15 | 0 月 / NULL / 低 n / 未评分独立核对 | 审批者自跑 m4_stats_by_month 与零月 cohort + DB 侧空值计数 | **pass** |
| C-16 | 分母纪律 | 核对模板/契约分母来源与 96476/96478 诊断粒度 | **pass** |
| C-17 | live DDL 确为当前 B | 审批者以 root 读 SHOW CREATE VIEW 三视图 | **pass** |
| C-18 | live DDL 指纹三方一致 | DDL sha256 vs 安装实录 vs 注册表 | **pass** |
| C-19 | M4 账户最小授权（独立取证） | 以 commerce_m4_app 自视角读 information_schema.table_privileges + SHOW GRANTS | **pass** |
| C-20 | 原 commerce_app 授权精确原 6 视图 | 以 commerce_app 自视角读 information_schema.table_privileges + 逐一 SELECT | **pass** |
| C-21 | 拒绝面（引擎行为实证） | 以真实账户发起基表/D7 视图/当前候选库/历史库/主库候选库/DDL/INSERT/UPDATE/多语句/commerce_app→m4 视图 | **pass_with_note** |
| C-22 | information_schema 按权限过滤 | 以 M4 账户读 information_schema.tables/columns | **pass** |
| C-23 | 分粒度与无 fanout | 以 M4 账户读三视图 COUNT(*) vs COUNT(DISTINCT …) | **pass** |
| C-24 | 空 schema/元数据空间 | root 读两表行数；M4 账户读证据视图就绪列 | **pass** |
| C-25 | 不暴露 D6 未脱敏原文 | root 读 dwd_fact_review 列清单 + 三视图 live DDL | **pass** |
| C-26 | 契约引用 base 且 base/D7 注册表零改动 | 实算 base 契约与 D07 注册表哈希 + 读 M4 契约 base 绑定 | **pass** |
| C-27 | wrapper 错版/错态 fail-closed（审批者自建 Temp fixture） | 复制注册表到 Temp 逐项篡改 + Temp 复制 D06 状态改 gate=closed | **pass** |
| C-28 | 查询前后 gate/pointer 一致 | 审批者 18-case 每条结果比对 versions.before/after | **pass** |
| C-29 | 复用 validate_sql 显式 allowed_views，不改 D7 默认集合 | 读 sql_guard 签名与常量 + 独立调用 | **pass** |
| C-30 | 调用日志/字段提取安全，无连接对象序列化 | 审读 m4_install_views.py 与 m4_doris_client.py 的写入路径 | **pass** |
| C-31 | 私密配置 repo 外 + ACL 收紧 + secret 零外泄 | icacls 检查目录/文件 + 7 个真实 secret 值跨 241 文件扫描 | **pass** |
| C-32 | M4-01 安全 hold/release 语义正确 | 比对 hold 文件字节与 release marker 内 hold_sha256 + marker 绑定项 | **pass** |
| C-33 | 离线回归复跑 | 本机复跑 tests/m4、tests.sql_guard、tests.monthly_analysis | **pass** |
| C-34 | 报告 JSON/MD 一致性与不自指 | 比对两文件关键数字 + 检索引 + 溯源声明核对 | **partial** |
| C-35 | M13 排除数展示列正确性 | 审批者以 M4 账户实测模板列与修正式 | **fail** |
| C-36 | 审批探针无副作用 | 探针后复测对象状态 | **pass** |

### 证据要点（摘自 checks）

- **C-06** — 18 case；source9_all_manifest_match=true；m13/m15 match=true；M16 rated=98673 bad=14494；与冻结 oracles.json 逐 case 内容全等（仅时间戳字段不同）；冻结 oracles.json 复算前后字节不变（178957a7…）
- **C-08** — cases_run=18 / cases_ok=18 / all_ok=true；每次查询 before/after gate+pointer+dv 一致（versions_consistent 全 true）
- **C-09** — rated=98673、bad(1-2)=14494、avg=4.0864 —— 与契约/oracle/报告一致
- **C-10** — rated=98673、bad=14437、avg=4.0889 —— 与报告诊断值一致
- **C-11** — L630 为 MAX(review_score) rep；L240-244 为 D04 批准代表规则；score_valid=1 共 99224 行/98673 单（547 单多评）；两口径差 57 单归类。审批者两套独立 SQL 分别命中 14494 与 14437 且与 oracle 一致 → 排除 oracle 误算、排除列名映错，确为源字段口径差异
- **C-12** — delivered_total=96478、base(m13_excluded_reason IS NULL)=96470、late=6534、on_time=89936；排除 missing_delivered=8 / missing_estimated=0 / time_anomaly=0
- **C-13** — orders_with_representative=98673、avg=4.0864
- **C-14** — watches_gifts=5495、health_beauty=8647、交集=3、并集去重=14139（=5495+8647−3，dedup_consistent）；m4_v_category_member 99470 行 = 99470 唯一 (order_id,category)
- **C-15** — 2016-11 真实零 delivered 月：查询 0 行 → 全零 + rate=None；DB rated<5 月 = {2016-09:1, 2016-12:1}，rated<30 集合相同（23 个月全表）；score_valid=1 行内 review_score IS NULL=0、review_answer_timestamp IS NULL=0；unrated 分列 768/646/493 与契约一致
- **C-16** — M16 分母=有有效代表评分订单数（98673）；96476=v_order_logistics 行数、96478=delivered 计数，二者均未作分母；全评价行均值未被用作差评率
- **C-19** — 恰 3 条 SELECT（m4_v_order_scope / m4_v_category_member / m4_v_review_evidence）；无基表、无 D7 视图、无候选库、无 LOAD/ALTER/CREATE/DROP/ADMIN
- **C-20** — 恰 6 条 SELECT，与 D07 注册表六视图集合完全一致；与 M4 三视图集合不相交；无新增/无回收（零扩大）
- **C-21** — 除 NB-01 所述引擎层 DELETE 外全部 Access denied / Permission denied；历史候选库因表不存在而返回不存在（无可见性）
- **C-23** — order_scope 99441/99441(order_id)；category_member 99470/99470(order_id,category)；review_evidence 99224/99224(review_key)；多类经 EXISTS 去重（C08 14139 独立成立）
- **C-24** — m4_review_index_map=0、m4_review_sanitized_text=0；SUM(index_ready)=0、SUM(text_ready)=0、sanitized_text 非空计数=0、index_version 全 NULL（m4-index-not-loaded）
- **C-27** — 7/7 拒绝：M4_SCHEMA_VERSION_MISMATCH、M4_SCHEMA_DB_MISMATCH、M4_VIEWSET_MISMATCH、BASE_CONTRACT_MISMATCH、M4_CONTRACT_MISMATCH、RELEASE_STATE_BLOCKED(gate closed)、M4_REGISTRY_MISSING；真实发布状态零改动
- **C-31** — C:\Users\Administrator\.m4_secrets（仓库外），icacls 仅 NT AUTHORITY\SYSTEM:(F) 与 DESK-XHKLALQBSZ\Administrator:(F)（继承已断）；扫描 M4-02/reviews/runtime/config-metrics/knowledge-m4/services/scripts-smoke/tests-m4 共 241 文件 → 0 命中；公开件无口令字面量；git status 证实其不在仓库树
- **C-35** — 模板列 missing_delivered=0（恒 0）；修正式=8；is_delivered=1 的 m13_excluded_reason 分布={NULL:96470,'missing_delivered_date':8}；delivered_total 96478 − base 96470 = 8 ≠ 展示 0 → B-01
- **C-36** — M4 两表仍 0 行；3 个 M4 视图与 6 个 D7 视图 DDL sha 未变；dwd_fact_order 仍 99441 行；64 项保护基线复检全等；未改任何代码/数据/服务/权限/KB/global

## 未测 / 不在本阶段范围（如实）

- G4 放行、索引构建、Recall 评测、综合评论结论：本阶段未实施、未冒称。
- D6 事实列 rep_review_score 的实际修正（须新数仓版本，root 统筹）：本阶段未做。
- operator 写表非空情形下 DELETE 的实际删除行为：本阶段不可测（两表为空，且应用账户无 INSERT 权限），须 M4-03 装载后复测（NB-01）。
- base 契约 config/metrics/commerce_metrics_v1.json 中 M1–M12 逐条口径的重新推导：本阶段未做，仅核绑定哈希零漂移 + M13/M15 与已批 lineage 及独立 oracle 一致。
- M4-01 的检索小样覆盖与 KB/probe 产物：非本阶段范围，仅核其报告哈希与 release marker 链。
- D7 六端点的业务数值重新推导：本阶段未做，仅核原权未变、live DDL 未变，且 D7 自有套件 sql_guard 36/36、monthly_analysis golden 37/37 通过。
- 历史候选库中不存在同名表的历史库（commerce_dw_cand_g4201bdc9b6ee 无 dwd_fact_order）：该库不可见性由『表不存在』体现，未构成额外可见面。
- 服务可用性：Doris 全程可用（FE/BE 在线，127.0.0.1:9030），本轮无因服务不可用而未测项。

## 本轮新跑 vs 复用

**审批者本轮新跑**：
- 64 条目保护基线独立复算（脚本 + 探针后复检各 1 次）
- admin 只读采集：SHOW DATABASES / SHOW CREATE VIEW×9 / information_schema 视图与表清单 / 对象类型
- M4 账户与 commerce_app 真实账户行为矩阵（31 项，含 information_schema、候选库、DDL/DML、账号互访）
- M4 自有表 DML 语义探针 + FE audit_log 取证
- mysql 库可见性 / authentication_string 空值核验
- M16 canon、MAX 口径、M13、M15、分粒度、排除分布的 admin 独立 SQL 复算
- oracle 隔离复算（Temp 副本）+ 冻结件逐案比对
- 审批者自有 18-case 对照（M4 客户端 + 真实 M4 账户 vs 冻结 oracle）
- 7 路 fail-closed fixture 实证（Temp）+ sql_guard 白名单行为矩阵 9 项
- 两账户自视角授权枚举 + M4/D7 live DDL 哈希复核
- tests/m4（21）+ tests.sql_guard（36）+ tests.monthly_analysis（37）复跑
- secret 值扫描（7 值 × 241 文件）、ACL 与仓库外位置核验
- 报告 JSON/MD 一致性与自指检查
- 探针后无副作用复测（表行数、9 视图 DDL 哈希、基线复检）

**复用未重跑**：
- D6 发布状态/pointer/gate：只读复用 assert_queryable/snapshot_versions，零改动
- sql_guard.validate_sql：D7 默认集合只读复核 + 参数化调用
- 冻结 oracle 三件：只读消费（复算在副本内进行）
- M4-01 全部产物：只读复核哈希与 release marker 链

- **执行者自报**：执行者自报本轮新跑 10 条命令 + 复用 4 项（见 execution_report.json.executed_real_commands）；审批者未复核其命令执行过程本身，仅独立复算其结论。
- **执行者历史**：hub-25-mx8a2531 / session-c84bced9-ff45-408c-9e1b-6e0cfebc419c（pro，glm-5.3-flash，yijing）—— M4-01 起的同会话延续，非新 spawn。

## 审批者边界

- 未修改任何执行产物/代码/数据/服务/权限/KB/global；未重放 installer、未改密码、未改授权、未改 D6 事实列或发布指针/gate。
- 未派发任何任务、未自开后续阶段；下一步由 root 依收据确认后决定。
- 未读取任何 agent 私有 analysis；仅消费公开证据（执行报告、任务书相关产物、冻结 oracle、上游保护清单、dispatch 收据、仓库源码与配置）。
- 未自批、未修改执行者报告；本评审不代 root 关闭 dispatch 收据，不代 root 做阶段推进。
- 全部 oracle/统计复算使用审批者自有脚本与隔离 Temp 目录，expected 一律取自冻结 oracle，未从被测模板生成。
- 唯一越出纯只读的语句：针对本阶段自有、无业务数据的两张 operator 表的 DELETE 探针（题设明确允许的面），实测 0 行影响且前后状态已复测记录。

## 退修历史

- 第 1 轮 `M4-02-review-1` → `changes_requested`（blocking 1 / non-blocking 6），审的版本 `01f4769254530ac264a3d4ff2b3351f14de789bfa53e831071edca1cd1d068a5`，2026-12-04T11:05:00+08:00

- 本轮为 M4-02 首轮审批，此前无 M4-02 review 产物，故无退修历史可归档。约定：下一轮若再次出具 M4-02 评审，须先将本文件字节原样归档为 docs/implementation/reviews/history/M4-02_review_1.json（及同名 .md），再写新的 M4-02_review.json/.md，并在 reviewed_artifact_version.supersedes_review 与 prior_round_review_archive 中指向归档件哈希；归档件一经写入不得再改字节（M4-01 已建立同款先例：reviews/history/M4-01_review_1.json）。

## 能力范围纪律

**已核验**：
- 口径契约：M16/M13/M15 冻结定义与数值经独立复算成立（除 B-01 所述排除数展示列）
- 受控只读投影：3 视图 live DDL 指向当前 active B，分粒度正确、无 fanout
- 只读权限：M4 账户恰 3 视图 SELECT；commerce_app 恰原 6 视图 SELECT，集合不相交；基表/D7 视图/候选库/DDL/INSERT/UPDATE 拒
- 空 schema/元数据空间：两 operator 表 0 行、就绪标志 0、index_version NULL
- 读客户端：注册表/契约/base 装载与版本校验、7 路 fail-closed、查询前后 gate/pointer 一致、白名单参数化复用、无 root/D7 fallback

**未实施 / 未冒称**：
- G4 放行、索引与 Recall、综合评论结论（未实施）
- D6 事实列 rep_review_score 的修正（仅治理跟踪）
- 非空 operator 表上 DELETE 的实际删除效果（不可测，M4-03 复测）
- 96476/96478 诊断粒度或全评价均值作分母（口径禁止，未采用）
- 任何面向业务方的综合结论或建议（本阶段不作业务判断）

---

- 权威件：`docs/implementation/reviews/M4-02_review.json`（SHA256 `ad37686103a7caa76a9efeeddd92a6282acdd16667b5bc9307d4070d13b3fc98`）
- 本 MD 不含自身哈希（禁止自指）；JSON 亦不含自身或本 MD 的哈希。
- 指纹一律以审批者本轮在当前机器实算的 SHA256 为准；与执行报告所声明值逐条一致。
