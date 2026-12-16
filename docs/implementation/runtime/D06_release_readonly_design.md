# D06 版本隔离/发布回退最小可实施设计（只读调研产物）

- 性质：**仅设计，未实测**。依据实际源：`warehouse/sql/doris/ddl_commerce_dw.sql`、`show_create_actual.json`（2026-12-03T19:01:50+08:00 导出，Doris 5.7.99 报告版本串）、`etl/d06_transform_dq.py`、`etl/d06_load_doris.py`（非传输部分）、`docs/implementation/D05/adr_001_staging_publish.md`、`docs/implementation/D06/{execution_report.md, adr_002_label_batch_identity.md}`。全文不涉 transport/凭据（D06 安全专项另有人管）。

## 0. 实际对象清单（事实基线）

- D05 对象 28 = **23 张 base table** + **5 张 view**；另有 **6 张 D02 探针表**（`d02_acceptance_probe`、`d02_review2_probe`、`d02_review2_run_probe`、`d02_review3_probe`、`d02_review3_runprobe`、`d02_review_probe`）非 D05 所有权、任何发布步骤不得触碰。
- **23 张 base table**（不能原地 CREATE OR REPLACE VIEW）：`ods_orders`、`ods_order_items`、`ods_order_payments`、`ods_order_reviews`、`ods_customers`、`ods_products`、`ods_sellers`、`ods_geolocation`、`ods_category_translation`、`dim_date`、`dim_category`、`dim_product`、`dim_customer`、`dim_seller`、`dim_geo_zip_state`、`dwd_fact_order`、`dwd_fact_order_item`、`dwd_fact_payment`、`dwd_fact_review`、`bridge_order_category`、`bridge_order_seller`、`dws_sales_monthly_v1`、`dws_logistics_monthly_v1`。
- **5 张既有 view**（本就可 CREATE OR REPLACE VIEW）：`dws_sales_monthly`→`dws_sales_monthly_v1`、`dws_logistics_monthly`→`dws_logistics_monthly_v1`、`ads_v_sales_overview`→`dws_sales_monthly`（视图套视图）、`ads_v_category_ranking`→`bridge_order_category`（现为 base）、`v_order_logistics`→`dwd_fact_order`（现为 base）。视图定义用三段名 `internal`.`commerce_dw`.`X`，查询期按名解析（切换后无需改 ads/v_order 定义）。
- **现状缺陷（事实）**：`d06_transform_dq.py` 对 6 维 + 4 DWD + 2 桥 + 2 DWS 共 **14 张表原地 TRUNCATE+INSERT**，DQ01-07/10 在重建后对 base 名执行——候选构建即毁旧快照，无隔离；约 40 条 SQL 硬编码 `commerce_dw.X`。loader 对 9 张 `ods_*` Stream Load，label=`{batch}_{table}_{chunk}`，幂等靠 Label Already Exists(FINISHED)，有 `--fail-at K` 注入点；`batch=b_{raw16}_{etl8}`，`etl8=sha256(loader脚本)[:8]`（ADR-002）。
- ADR-001 决策 3 已预埋本设计方向（`_v1` 物理+稳定视图+指针切换，"发布=D06 装载新 `_v2`→校验→切换；回滚=视图指回旧表"）——本文即其 D06 落地细化。

## 1. 版本隔离：候选物理表 + 稳定入口视图

**命名约定（后缀制）**：物理版本表 `X_v{n}`；`v_` 前缀已被视图命名占用（`v_order_logistics`），物理候选**只用 `_v{n}` 后缀**，与既有 `dws_*_v1` 先例一致。稳定入口名 = 现名不变（app 零改动契约）。

**版本对象范围 = 23 张 D05 物理表全部**（14 张被 transform 重建 + 9 张被 loader 重载；只版本化 14 张会让 ODS 重载仍毁旧快照，DQ01 行数守恒跨层比对也不自洽）。ODS 9 张只做版本物理、不建稳定视图（ADR-001：下游只读 ADS/DWS 稳定视图，DWD 需申报理由；ODS 由 transform/DQ 经版本参数化访问）。

**一次性转换（维护窗口内，逐对象 journal）**：23 张 base 表 `ALTER TABLE commerce_dw.X RENAME TO commerce_dw.X_v1`（元数据操作）→ 建 **14 张稳定视图**（12 张新：6 dim + 4 dwd + 2 bridge，显式列清单 `CREATE VIEW X (col1,...) AS SELECT col1,... FROM X_v1`；`dws_sales_monthly`/`dws_logistics_monthly` 既有视图保持原定义即已指向 `_v1`）。`ads_v_category_ranking`、`ads_v_sales_overview`、`v_order_logistics` **无需改动**（FROM 稳定名，查询期自动跟随）。转换后入口面 = **17 个稳定视图**。

**app 入口命名建议**：应用/Agent 只允许读 17 个稳定视图名；任何 `_v{n}` 物理名与 6 探针表不属于 app 面；`active_data_version` 以状态行向下游披露当前版本号。D05 历史小样 = `_v1` 物理集，保留；候选 `TRUNCATE/INSERT` 只发生在 `_v2`，结构上不可能影响旧活跃快照（窗口内最多并存 `_v1`+`_v2` 两代，窗口收敛后败者经 journal 记录后显式 DROP）。

**新增控制对象（不属于 28+6 指纹，需在执行产物显式登记防 D05 hash 基线漂移误判）**：`dw_publish_state`（单行：`state/active_version/previous_version/window_id/updated_at/note`）、`dw_publish_journal`（`(window_id,seq,ts,object,action,from_ver,to_ver,sql_sha256,status)` 追加表）。

## 2. 发布状态机与崩溃恢复

**状态机**：`IDLE → WINDOW_OPEN → CANDIDATE_BUILD → PUBLISHING → ACTIVE → IDLE`，失败分支 `PUBLISHING → ROLLING_BACK → IDLE`。

- **IDLE→WINDOW_OPEN**：置状态行；入口关闭 = 双保险——(a) loader/transform/发布器启动首查 `dw_publish_state`，非 IDLE 拒绝启动（与 loader 现有 root-hold 首查同型）；(b) app/Agent 查询前置检 `SELECT state FROM dw_publish_state`。隔离保障是结构性的（候选独立表）；门禁只防"混合版本读"，即使门禁泄漏旧快照也不受损。
- **WINDOW_OPEN→CANDIDATE_BUILD**：建 `_v2`（模板 DDL 渲染）→ loader 装载 9 ODS `_v2` → transform 参数化模式重建 14 张 `_v2` → DQ01-07/10 与对账全部跑 `_v2` 名。断言：全 PASS + `_v2` 行数==`_v1` 行数（同源）+ 逐对象 `SHOW CREATE TABLE` 与活跃版一致（仅后缀差，列清单钉死供视图使用）。
- **CANDIDATE_BUILD→PUBLISHING**：仅当上项全绿；journal 预记每步目标 `sql_sha256`。
- **PUBLISHING（逐视图切换顺序）**：12 张叶视图（dim×6→dwd×4→bridge×2）→ 2 张 dws 视图；ads×2 与 `v_order_logistics` 查询期自动跟随，不单独切。每步 `CREATE OR REPLACE VIEW`（幂等、单对象）后写 journal。**顺序更新 `active_data_version`：全部视图切换完成后再单条 UPDATE 状态行**（版本指针最后落，避免"指针新/视图旧"窗口）。
- **PUBLISHING→ACTIVE**：置 `active_version=v2`、关窗回 IDLE。**PUBLISHING→ROLLING_BACK**（任一步失败/中止）：逆序把已切视图指回 `previous_version`（幂等重放）→ `active_version=previous` → IDLE。
- **崩溃/半切换恢复（Doris 无跨对象原子）**：任何进程启动先读状态行；若 ∈ {WINDOW_OPEN, CANDIDATE_BUILD, PUBLISHING, ROLLING_BACK}：先保持/恢复入口关闭，再对 journal 逐条 `SHOW CREATE VIEW` 对账实际定义 vs 目标 `sql_sha256`：候选 DQ 全 PASS 有记录 → 幂等补完前向；无记录/存疑 → 逆序回退。`CREATE OR REPLACE VIEW` 幂等 + 逐对象元数据操作使重放收敛，不存在半状态残留无法对账的路径。
- **初次发布无旧 active**：转换步骤本身就是"创建 v1+视图"，其 journal 逐条幂等——转换中断 → 恢复**向前补完转换**（无更旧版本可回，入口保持关闭，按 ADR-002 决策 5 如实记录）；候选构建在切换前失败 → 什么都没切，`_v1` 仍是活跃，DROP `_v2` 收敛。
- **可验证回退演练**：同源数据重导为第二候选（`_v3` 或复用 `_v2`）+ 注入中断（loader 已有 `--fail-at`；发布中途可 kill 进程）验证状态机收敛。**必须在产物中标注为同源重导演练，不得宣称为两份不同业务源/第二数据源。**

## 3. transform/loader 的版本参数化（防失控替换）

- **唯一映射表**：运行时从 `dw_publish_state` 派生 `{逻辑名→物理名}`（23 项白名单），不散落内联字符串。
- **替换规则**：单一代码路径 `qualify(sql, mapping)`，仅对**带库限定形式** `commerce_dw\.(<23 白名单名>\b)` 做词边界替换 → `commerce_dw.<物理名>`。禁止：裸名替换、跨词任意 SQL 文本替换、对非白名单名的替换。替换后断言：残留 `commerce_dw.<白名单名>` 计数==0；替换次数==该 SQL 中白名单出现次数；映射值只允许 `^X_v\d+$`。本仓库事实：transform 内所有物理引用均为 `commerce_dw.X` 限定形式，故该规则完备、无歧义源。
- **loader 适配**：`TABLES` 目标改经同一映射（`ods_*_v{n}`）；**label 配方需加版本段** `{batch}_{ver}_{table}_{chunk}`——否则同 batch 重导到不同物理版会撞 Label Already Exists（幂等语义被破坏）。label 幂等跳过后的行数以 `SHOW STREAM LOAD`/表 COUNT 双验。
- **身份防自引用（对齐 ADR-002 决策 3）**：`etl8` 与 `ddl_template_sha256` 的输入保持**版本无关**——loader 脚本内不得硬编码版本号/映射（映射运行时注入）；DDL 模板以占位符 `{name}` 存静态文本，hash 对模板原文而非渲染结果；运行时仅做"候选 SHOW CREATE == 活跃 SHOW CREATE（除后缀）"的 journal 断言，不回流进身份 hash。`data_version=sha256(json{raw_snapshot_hash, metrics_contract_sha256, ddl_template_sha256, etl_semantic_sha256})` 不含时间/凭据/run_id/版本号，跨发布同语义不变。

## 4. 实施顺序（执行者用，8 步）与关键断言

1. **基线快照+控制表**：全量 `SHOW TABLES`/`SHOW CREATE` 存档并与 `show_create_actual.json` 对象数/DDL 指纹比对（34 对象）；建 `dw_publish_state`/`dw_publish_journal`。断言：对象数 34→36；状态行=IDLE。命令结构：`SHOW TABLES FROM commerce_dw;`、`SHOW CREATE TABLE commerce_dw.<t>;`。
2. **窗口内一次性转换**：入口关闭 → 23× `ALTER TABLE ... RENAME TO ..._v1`（journal）→ 12 张新稳定视图 + 2 张 dws 视图核对定义。断言（每对象）：`SHOW CREATE VIEW commerce_dw.<v>;` 文本含 `_v1`；`SELECT COUNT(*) FROM <view>` == 转换前 base COUNT 存档值；`SELECT COUNT(*) FROM d02_acceptance_probe` == 5 不变（六探针同法）。命令结构：逐对象 journal 记 `sql_sha256`。
3. **状态机初始化**：`UPDATE dw_publish_state SET state='ACTIVE', active_version='v1' ...`。断言：单行、state=ACTIVE。
4. **候选构建演练（同源 `_v2`，标注 rehearsal）**：参数化 loader/transform 跑 `_v2`（可用 `--fail-at` 先做装载中断演练再干净跑）。断言：DQ01-07/10 全 PASS；`SELECT COUNT(*) FROM commerce_dw.<ods>_v1` == `_v2`（9 张同源等行）；14 张 `_v2` 与 `_v1` 行数关系符合 DQ 断言；`_v1` 计数构建前后零变化；逐对象 DDL 一致（除后缀）。
5. **发布切换**：WINDOW_OPEN→PUBLISHING，按序 12 叶→2 dws 逐视图 `CREATE OR REPLACE VIEW ... SELECT ... FROM <X>_v2`（journal 先记后行）；完成后单条 UPDATE `active_version='v2'`→ACTIVE→IDLE。断言：14 张视图 `SHOW CREATE VIEW` 含 `_v2`；`SELECT active_version` = 'v2'；抽样 `SELECT COUNT(*) FROM ads_v_sales_overview` > 0 且与 `dws_sales_monthly_v2` 行数一致。
6. **回退演练**：再入窗口 ROLLING_BACK 逆序切回 `_v1`。断言：视图含 `_v1`、`active_version='v1'`、17 入口 SELECT 可用、`_v2` 保留至 journal 登记 DROP。
7. **崩溃恢复演练**：PUBLISHING 中途终止发布进程 → 重启恢复例程（读 state+journal → 逐视图 `SHOW CREATE VIEW` 对账 → 补完或逆序回退）。断言：收敛到 ACTIVE（任一版本）且 14 视图定义与 active_version 一致、journal 无未对账条目。
8. **收尾记录**（执行者落 docs/implementation/D06）：journal 导出、新增对象清单（2 控制表+23 `_v1`+候选）、D05 hash 基线漂移的 superseded 登记（对齐 ADR-001 指针纪律）。

**依赖与风险**：① 窗口内查询可见性逐对象变化（无跨对象原子）——靠入口关闭+切换仅元数据操作秒级完成缓解；② 直连物理名的既有消费者（D05 验证脚本/报告口径）在转换后失效，需同步参数化，属转换步骤的显式配套；③ Doris 视图列清单钉死，列演进需重建视图（切换断言里已含列清单一致性）；④ `dim_*`/`dwd_fact_order` 无 `batch_id` 列——版本归属只能靠物理名+状态行披露；⑤ **`CREATE OR REPLACE VIEW`/`ALTER TABLE RENAME` 在 4.1.5 的可用性未由我从官方文档验证**（ADR-001 已按此假设 Accepted 且 D05 视图经此路径存在）——执行者窗口前用 scratch 对象各做一次 smoke；⑥ label 配方加版本段会改变幂等键，重导演练与恢复代码必须同步；⑦ 同源演练≠双业务源，产物措辞受约束；⑧ 新增对象使 D05 34 对象指纹失效，必须按第 8 步显式登记而非隐瞒。

## 5. 不确定与边界（如实）

- 未连库、未跑任何 SQL/装载；`show_create_actual.json` 视为当前权威快照（导出时间 2026-12-03T19:01:50+08:00），若其后他人已改库则以新 SHOW CREATE 为准重对。
- 本文档所有"断言/命令"为**验收命令结构**，非已执行证据；方案为**设计未实测**。
- 范围外未动：transport/凭据（D06 安全专项）、DQ08/跨系统 DQ09（索引阶段）、D07、任何 reviews/全局文档。
