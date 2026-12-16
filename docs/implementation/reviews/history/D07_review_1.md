# D07 独立审批记录 — D07-review-1

- 判定：**pass**（阻断项 0，非阻断发现 6）
- 审查时间：2026-12-04T04:15:00+08:00
- 阶段：D07 打通首条经营问答；被审报告版本：report_version=2（生成于 2026-12-04T04:08:30+08:00）
- 唯一 current 权威指针：docs/implementation/D07/execution_report.json（report_version=2）+ docs/implementation/D07/history/superseded_index.json

## 判定含义

D07「打通首条经营问答」阶段验收项全部经独立复算/实跑通过，阻断项 0。放行范围仅限受控 G3 范围（受控经营金标 12/12、安全边界真实被拒、真实最小只读 GRANT、Schema/Metrics 本地注册表接入、模板与模型理解分列）；不代表 M3 完整知识检索、自然语言 SQL、六库重建或 M4 项目，也不代表整个项目上线。

## 评审身份（原生收据为准）

| 项 | 值 |
|---|---|
| dispatch_receipt | `docs/implementation/runtime/D07_flash_review_dispatch.json` |
| job_id | `hub-24-mx7znpb4` |
| session_id | `session-5b81bc6f-fdbc-46d6-9fee-958fee4aeba7` |
| tier | `flash` |
| provider | `yijing` |
| model | `MiniMax-M3.1-Flash` |

- 身份以 root 保存的 D07_flash_review_dispatch.json 为准（已读取核实：status=running, startedAt=2026-12-03T20:09:42.880Z）。runtime/D07_pro_review_dispatch.json 不存在，未借用任何其他通道收据；未把原生 pro 通道名当作底层模型名。
- 被审执行者：session `session-d51472b8-38a8-4c2d-af53-d91cbf630cad`（tier=pro，D07 主执行者（执行报告 executor 字段自述为 native DSH pro）。）
- 独立 oracle 产出者 session `session-86b6899c-b980-44b9-a3c4-14d926e65792`（tier=pro）——仅为辅助产物提供方，不具审批权；本轮仅核验其文件 SHA、回合与语义，未采信其自述。

## 被审版本锚点

| 项 | 值 |
|---|---|
| active_data_version | `b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37` |
| physical_db | `commerce_dw_cand_gb1bc516f5a49_r01` |
| gate_state | `open` |
| schema_registry_version | `d07-schema-registry-v2` |
| metrics_registry_version | `d07-metrics-registry-v2` |
| metrics_config_sha256 | `e869e9d567ffe377fe5761fb99e9d7f60fbbf0d2a977713741585caec32b96a4` |
| parser_pin | `30.37.0` |
| owned_new_view | `commerce_dw.ads_v_category_monthly_d07` |
| owned_new_view_live_definition_sha256 | `0c9dbb78a6509ad2112e6ec6fe97ca9b9de9de7e9f63eff6e22f55266496ced0` |

- 本判定绑定上述 reviewed_artifact_version 与 fingerprints；任一被审文件变更后旧 pass 不自动沿用。

## 顶层 fingerprints（相对路径 → 实际 SHA256）

| 文件 | sha256 |
|---|---|
| `docs/implementation/D07/execution_report.json` | `505baed7832d7aa9b93b44ad5ced8bb4035142c557df2ad5f278813ea82a177f` |
| `docs/implementation/D07/execution_report.md` | `d318d7c58c376d254f4d0def6478e6dce1500a402f04cb18fe88b04d9d8f81db` |
| `docs/implementation/D07/d07_ads_view_install.json` | `a2d21fe1f8ae48ca4e1389f20951e381ff5e906e8764163d53b44f7902ce8f5f` |
| `docs/implementation/D07/d07_view_oracle_check.json` | `b7e2e1d448f83149b29a65ca5e4bf9d8399a7aeb3de5b341396eb164a34d4e79` |
| `docs/implementation/D07/nl_intent_eval.json` | `81b7c802cef4270e6962241e6b3f6101b112bcffa09384a65e595dd86315358a` |
| `docs/implementation/D07/history/superseded_index.json` | `ba2330e56c04b9094c841572718a9f90b048491ebd241beb844ac210f150f040` |
| `docs/implementation/D07/independent_oracles/source_oracles.py` | `34cad05c9542edfd4dec65253f3269cb8f76542361c565459f1d4a28f885a72e` |
| `docs/implementation/D07/independent_oracles/oracles.json` | `31b8d595e27f8bfeef3254d6dd332afb111694ad4b2420cb10df66aed184e77c` |
| `docs/implementation/D07/independent_oracles/brief.md` | `a35a0708a4b5d066d4a7e9c07e3d06c5cc31cd2c15eafbb11e23eb2d97b5941c` |
| `knowledge/generated/d07/d07_schema_registry.json` | `147213afc352bb84b5745b2ede72c2d69d5fe6ef69b845d6a686a511922277f3` |
| `knowledge/generated/d07/d07_metrics_registry.json` | `17ba7a05348a3fa26bfba20f5360cad151c0f6c9455196c2c26548aea1f30dfe` |
| `knowledge/generated/d07/schema_metrics_doc.md` | `63e43a659346cc70d208491612de916bd2168d81ad2bc338cc9fb291286e1d72` |
| `services/sql_guard.py` | `3a79955b3e470af86e6fd2996a1e6067365f3ee1ffa876b1c5cee7a6a1f67493` |
| `services/doris_client.py` | `019af48f30089c3796239bf1287edb1c905f205f5206c3a641f972f89438d9e0` |
| `services/monthly_analysis.py` | `a54b93a6b4dc27228304f46195736be58e291d125b7e8af30e32ce54c2d143a2` |
| `services/sql/d07_category_monthly.sql` | `c424b0f005c165fd19d14d41ae9bcd2a684bb5bef9550964d6177de1b54da14e` |
| `scripts/smoke/monthly_query.py` | `d104c99e40e5f414c0cb19c605dc05157e88a01086f9a86cefdd20dd6ba44cb3` |
| `scripts/smoke/d07_install_category_view.py` | `3a704beb821aa9ae7fa68835a6c685aab4e993fe916eb3a9106775f64f469a07` |
| `tests/sql_guard/test_sql_guard.py` | `69c38804fb5c8d47fb58a07957ec86e6766aa1591f7a6054fe931f0f93eef32c` |
| `tests/monthly_analysis/test_golden.py` | `adbb5a1d834d25e51f3e7a4018ebb4dc0996f475acfbe3966b20be6b6537a043` |
| `requirements-d07.lock.txt` | `c3994e5f99fa140dffd645404d1781c179f52f68f99d4b8fc7fca40ac87982e3` |

- 顶层 fingerprints 以相对路径 docs/implementation/D07/execution_report.json 为键，值为该文件当前实际 SHA256（505baed7832d7aa9b93b44ad5ced8bb4035142c557df2ad5f278813ea82a177f，16429 bytes），由本轮独立计算，非引用执行者自述。

## 逐条检查（期望 / 实际 / 判定 / 证据路径）

### C01 独立审批身份可核验且未冒用他人收据 → **pass**

- **期望**：评审身份收据 = docs/implementation/runtime/D07_flash_review_dispatch.json，记录真实 job/session/tier/provider/model
- **实际**：收据 hub-24-mx7znpb4 / session-5b81bc6f-fdbc-46d6-9fee-958fee4aeba7 / tier=flash / provider=yijing / model=MiniMax-M3.1-Flash，status=running、startedAt=2026-12-03T20:09:42.880Z，与本次派发一致；runtime/D07_pro_review_dispatch.json 经实测不存在，未借用任何其他通道收据，也未把原生 pro 通道名当作底层模型名
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/rd.py; docs/implementation/runtime/D07_flash_review_dispatch.json`

### C02 执行报告合法且自身指纹自洽（不被执行者自述替代） → **pass**

- **期望**：execution_report.json/.md 为合法 UTF-8 JSON/Markdown；报告声明的每个文件 sha256 与字节数可独立复现
- **实际**：报告 JSON 16429 bytes、sha256=505baed7832d7aa9b93b44ad5ced8bb4035142c557df2ad5f278813ea82a177f，严格 UTF-8 解码通过；deliverables 18 项（services4/cli2/knowledge3/tests2/lock1/evidence6）sha256 与 bytes 全部逐项一致，另核 final_state.install_evidence、schema_registry.sha256、metrics_registry.sha256、superseded_index 共 22 项哈希，全部一致（0 不符）
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/h1.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/h2.py`

### C03 当前阶段仅一个 current 权威指针，旧结果显式 superseded → **pass**

- **期望**：阶段迭代前旧报告/结果保留但不得继续自称 current；唯一 current_results/current_manifest 指针明确
- **实际**：history/superseded_index.json（sha ba2330e5…）逐条列出被取代的 v1 报告、5 视图探针与旧 20 件结果，并列出 current_authority 四项；execution_report.json 为唯一权威 current 机器结果（report_version=2，current_authority_note 明示）；docs/implementation/D07/history/reports/ 与 execution_report_v1_superseded.* 均在 history/ 下，正文与文件名不再自称 current
- **证据路径**：`docs/implementation/D07/history/superseded_index.json; docs/implementation/D07/execution_report.json`

### C04 受控经营金标 ≥10 且 100% 通过（独立复跑） → **pass**

- **期望**：至少 10 个受控经营金标，覆盖零分母/不完整月份/缺失与未知类别/连接放大等边界；本集合须 100% 通过
- **实际**：QUESTION_CATALOG 12 题（含 category_totals_m11 与 category_ranking_diagnostic 两个新增口径题），覆盖：缺月零分母（C05/2016-11、2016-12 mom=NULL）、尾月不完整（2018-08、2016-10 tail_coverage_unverified）、缺失/未知类别（UNKNOWN flag=-1、未译 PT flag=0）、连接放大（view_rows==distinct_orders 且 96476≠96478）、粒度分列（96476/96478/96470）。本轮用独立 out-dir 复跑 12/12 status=ok、exit 0；tests/monthly_analysis 独立复跑 36/36 PASS（12 G + 11 S + 13 X，与报告所述配比一致）
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/golden_rerun.txt; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/reports_rerun/`

### C05 金标期望来自独立源/参考计算，未调用被测模板生成 → **pass**

- **期望**：expected 不得由被测模板或被测 DB 产出；须可独立重算
- **实际**：independent_oracles/source_oracles.py 仅 import 标准库（csv/hashlib/json/decimal/pathlib/calendar/datetime），全文无 monthly_analysis/sql_guard/doris_client/services 引用，不连 DB、不联网、不 import D07 实现；本轮将脚本复制到 Temp 后独立重跑（避免覆写持久快照），输出 source9_ok=true、cases=16、crosscheck_diff_count=0
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r9.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r10.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/oracle_rerun/oracles.json`

### C06 oracle 持久快照与其重算仅时间戳差异（不得沿用历史交付 hash） → **pass**

- **期望**：当前权威以报告实际绑定的持久快照 hash 与语义比较为准；历史交付 hash 不得被当作当前 hash
- **实际**：持久快照 oracles.json 当前 sha=31b8d595e27f8bfeef3254d6dd332afb111694ad4b2420cb10df66aed184e77c（报告已正确绑定）；原始交付收据 D07_oracle_ready.json 记 b9eda11d…（时间戳重算后不同）。本人 Temp 独立重算得 b570b2e72cfd…，与持久快照逐字段深比较差异仅 /metadata/started_at 与 /metadata/finished_at 两项，16 个 case 全部语义相同（含 C11/C12 全部逐键金额与占比、C13/C07 全期标量、C16 防 fanout 基准）
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r11.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/oracle_rerun/oracles.json; docs/implementation/runtime/D07_oracle_recompute_note.json`

### C07 月度品类贡献逐键与独立 oracle 全等（完整键集合/金额/占比/Decimal/NULL/flag） → **pass**

- **期望**：month_compare 实际消费的 June/July 品类贡献须与独立 oracle 在完整键集合、金额、归一占比、UNKNOWN/未译 flag 上全等；不得只改负向断言掩盖
- **实际**：live 复跑 compare_2018_06_07：June ex1 = 65 行、July ex2 = 67 行，键集合与 oracle C11/C12 完全一致（missing=0 extra=0）；逐键金额差 0（Decimal 比较，health_beauty June 106745.72 / July 103524.22）；占比差 ≤4.98e-7（CLI 返回 decimal(38,10) 原值，oracle 为 6dp 舍入值，均在 6dp 契约内）；UNKNOWN June 2387.13 / July 4612.00；month_total June 856077.86 / July 867953.46 与 C01/C02 已批月度金额一致；flags：UNKNOWN=-1、PC gamer=0、portateis=0
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r13.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/reports_rerun/compare_2018_06_07.json`

### C08 M11 只映 delivered 口径新投影；旧全状态 ranking 不得冒称 M11 → **pass**

- **期望**：m11_category_sales_contribution 只能映射 delivered/price_valid 正价口径的真实投影；ads_v_category_ranking（全期×全状态）仅作独立诊断且不得借用 M11 ID
- **实际**：metrics 注册表 m11.d07_view_mapping.endpoint = ads_v_category_monthly_d07；schema 注册表 ads_v_category_monthly_d07.d07_role=m11_delivered_projection_d07_owned、ads_v_category_ranking.d07_role=diagnostic_allstatus_not_m11；代码 METRIC_BY_INTENT 中 category_diagnostic_allstatus 的 metrics_used=[]，其余 M11 intent 走新投影 SQL；live 实测全期 delivered 合计=13221498.11、UNKNOWN=170726.63、品类数 74，而旧 ranking 口径全期×全状态合计 13591643.70 仅作诊断事实保留；G12 回归断言 SQL 不得含 ads_v_category_ranking
- **证据路径**：`knowledge/generated/d07/d07_metrics_registry.json; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r22.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r26.py`

### C09 原例同口径「商品金额+环比+品类贡献」闭环可运行且证据完整 → **pass**

- **期望**：比较两个经 D04 判定可比较观察月的商品金额、环比和品类贡献；结果须含 SQL、数据版本、指标版本、排除说明与 Markdown 证据
- **实际**：compare_2018_06_07（2018-06 vs 2018-07，coverage_status=full_in_sample、comparable=1、policy=comparability-policy-v2-conservative-tail）3 条真实 SQL + 65/67 行品类明细 + Δshare 百分点表；MD 同时含数据版本 b1bc516f…、物理库、gate/journal 快照、Schema/Metrics/指标契约 sha 16 位前缀、sqlglot 30.37.0、metrics_used 三项、5 条口径与排除说明；不依赖任何模型
- **证据路径**：`docs/implementation/D07/reports/compare_2018_06_07.md; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r25.py`

### C10 安全边界场景真实被拒（非仅断言） → **pass**

- **期望**：多语句、写操作、系统/非白名单对象、CTE/子查询/UNION 递归等须真实拒绝；LIMIT 不充当完整只读保护
- **实际**：本人独立对抗 38 例：多语句/INSERT/UPDATE/DELETE/CREATE/DROP/SHOW/DESCRIBE/USE/SET/GRANT/INTO OUTFILE/UNION INSERT/基表/候选物理库/系统库/information_schema/三段名/大小写变体/裸表名/CTE 洞/递归 CTE 全部拒绝；CTE、派生表、UNION 两批准视图、注释注入等合法形态放行并正确解析来源视图。数据绕过专项 15 例：派生子查询/连接派生/隐式连接/标量子查询/IN/EXISTS 子查询/CTE/UNION/LATERAL 读基表——10/10 全部 NON_WHITELIST_OBJECT 拒绝，无任何读取业务数据的路径。shipped 套件独立复跑 tests/sql_guard 30/30 PASS、tests/monthly_analysis 36/36 PASS。guard 只读性由 AST 结构白名单+物理对象白名单+app 真实 GRANT 三重独立保证，LIMIT 仅作受控物化策略（execute_approved 走 validate_sql 而非 require_readonly_select，行数上限与超时另由客户端施加）
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/adv_guard.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/bypass.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/sqlguard_rerun.txt`

### C11 真实 GRANT 最小授权核验（app 仅限批准对象） → **pass**

- **期望**：真实 GRANT 与同库专用探针共同核验只读权限；不得授基表/全库/管理权；真实应用权限限制到批准对象
- **实际**：以 app 账户独立实测：6 个批准视图 SELECT 全部成功（dws_sales_monthly/dws_logistics_monthly/v_order_logistics/ads_v_sales_overview/ads_v_category_ranking/ads_v_category_monthly_d07）；commerce_dw.dwd_fact_order 与候选物理库 commerce_dw_cand_gb1bc516f5a49_r01.bridge_order_category 均 1105 Access denied；SHOW CREATE VIEW/TABLE 被拒。管理侧读 SHOW ALL GRANTS 与 information_schema.table_privileges：commerce_app@% 的表级权限恰为 6 条 commerce_dw 视图 SELECT，schema 级仅 mysql SELECT，无 Load/Alter/Create/Drop、无 Show_view_priv、无 Admin、无候选库权限。元数据面实测：SHOW DATABASES 仅 commerce_dw/information_schema/mysql；information_schema.tables 中非系统对象恰为 6 个批准视图，候选物理库与主库基表对象不可见——与 SCOPE_NOTES「候选物理库/主库基表/历史库不可见也不可查」一致
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/probe_grants.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/probe_privs.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/probe_disc.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/probe_disc2.py`

### C12 Schema/Metrics 注册表运行时真实加载并参与门禁（非只生成文档） → **pass**

- **期望**：CLI 必须真实加载/匹配注册表条目用于版本校验，条目缺失或版本不符应拒绝执行
- **实际**：execute_approved 每次均先 load_registries：schema.data_version==pointer.active_data_version、captured_physical_db==pointer.physical_db、注册表视图集==sql_guard.APPROVED_VIEWS、条目须含 columns+definition_sha256、metrics_config_sha256==config/metrics/commerce_metrics_v1.json 实际 sha(e869e9d5…)；本人 9 条负向注入全部拒绝：SCHEMA_REGISTRY_MISSING / METRICS_REGISTRY_MISSING / SCHEMA_VERSION_MISMATCH / SCHEMA_DB_MISMATCH / SCHEMA_VIEWSET_MISMATCH（删新视图条目与多加条目各一）/ SCHEMA_ENTRY_INCOMPLETE / METRICS_CONFIG_MISMATCH / METRICS_REGISTRY_EMPTY。注册表条目只含当前批准 ADS/DWS 对象 6 条，无 D02/审查探针/样本/历史版本
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/regneg.py; services/doris_client.py:129-169`

### C13 注册表与 live 视图同版本可追溯（DDL/列/哈希逐条一致） → **pass**

- **期望**：Schema/Metrics 版本映射须与实际视图一致，SQL/报告/文档同版本可追溯
- **实际**：管理侧对 6 个批准视图逐一 SHOW CREATE VIEW：definition_sha256 与 schema 注册表逐条一致（ads_v_category_monthly_d07 0c9dbb78…/1265B、ads_v_category_ranking 6be58482…/826B、ads_v_sales_overview 856B、dws_logistics_monthly 591B、dws_sales_monthly 899B、v_order_logistics 959B），SHOW FULL COLUMNS 与注册表 columns（名+类型）逐条相等；新视图 live 定义 sha256 与报告 final_state.owned_new_view.live_definition_sha256 一致
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/probe_defs.py`

### C14 SQL 解析器版本已固定并本机实测 → **pass**

- **期望**：固定并实测 SQL 解析器版本；不得照抄旧版内部 API 或把静态结论冒称本地测试
- **实际**：requirements-d07.lock.txt（sha c3994e5f…）精确钉住 sqlglot==30.37.0；本人实测 venv 内 import sqlglot 版本 = 30.37.0（与 PINNED_SQLGLOT_VERSION 一致）；guard 于 import/调用时校验版本，不符即 SQLGUOT_VERSION_MISMATCH 拒绝（30/30 中含该断言）
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r6.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/tf.py`

### C15 遵守 D06 下游证据政策 → **pass**

- **期望**：只消费已批 data identity/source hashes 与真实 active/gate/schema 版本；不得把 loader --rounds 2 合成轮当数据就绪依据
- **实际**：D07 代码仅读权威发布状态：docs/implementation/D06/release_gate.json + active_data_version.json + release_journal.json（经 d06_release.read_release_state 复用实现，不建镜像）；全文无 d06_progress.json / infra_conf_regen.json / label_state_queried / rounds2 引用，无 RAGFlow/Dify 引用；本轮亦未读 d06_progress 的 state_now 或 fe.conf after-hash 作为权威
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r32.py; docs/implementation/runtime/D06_downstream_evidence_policy.json`

### C16 D01–D06 冻结基线与 D06 发布证据零改动 → **pass**

- **期望**：核对原 D01-D06 被冻结工件/既有用户文件是否被本阶段改写
- **实际**：runtime/D07_pre_dispatch_protected_hashes.json 6 项逐项复核全部 UNCHANGED（agent/llm.py、api/server.py、prompt/prompts.yml、tools/db_tools.py、tools/ragflow_tools.py、技术文档/CommerceAgent_技术方案_V1.0.md）；docs/implementation/D06/ 递归扫描：03:16 之后无任何文件被修改；D06 三权威文件当前 sha 分别为 fb16b8d6…/60ac1c35…/577d10e7…
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r15.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r27.py`

### C17 D07 仅新增 1 个自有只读视图；原 5 view/23 物理表/发布证据不改 → **pass**

- **期望**：D07 唯一新增 commerce_dw.ads_v_category_monthly_d07；禁止基表/历史库访问；原 5 view 与 23 物理表、D06 源码与发布证据保持冻结
- **实际**：live 实测：候选物理库 commerce_dw_cand_gb1bc516f5a49_r01 仍为 23 张 BASE TABLE、0 视图（表名清单与 D06 已批一致）；commerce_dw 内 6 个对象全为 VIEW；DDL 拒绝探针用的专用探针对象 d07_probe2/d07_probe/d07_probe_x 实测 exists_count=0（全部被拒，未落地）；app 账户对候选物理库基表 SELECT 被拒 1105
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/probe_objs.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/probe_disc2.py`

### C18 报告不越界宣称（未执行项不得写成通过） → **pass**

- **期望**：RAGFlow 上传/向量检索、完整 M3 知识检索、任意自然语言 SQL、完整前端/任务系统、M4 物流差评与 500-1000 条评论硬过滤、六库全量重建，均须如实列为未执行/后续
- **实际**：execution_report.json not_executed_not_claimed 逐项列明 ragflow_upload_vector、natural_language_sql、full_agent_chain、m4_items、nl_eval、six_kb_rebuild 均未执行/未宣称；本轮未发现任何相反表述；old_ranking_view_status 明确旧 ranking 合计 13591643.70 是 DQ03 full 事实、非 M11；reports/ 中 12 份 MD 均标注「由固定模板真实执行 Doris 生成」
- **证据路径**：`docs/implementation/D07/execution_report.json (not_executed_not_claimed)`

### C19 模板测试与模型理解测试分列，是否实际调用模型如实记录 → **pass**

- **期望**：固定模板全过不等于模型理解全过；须分列并记录实际调用链
- **实际**：12 份冻结结果 model_invoked 全为 false，调用链唯一且显式（MonthlyAnalyzer.load_registries → doris_client.execute_approved(sql_guard.validate_sql→app 账户执行) → snapshot_versions(before/after)）；模型理解测试 nl_intent_eval.json 记录 status=failed、calls=0、model_ref=glm-5.3-flash、error=URLError（端点不可达），未并入门禁、未重复调用
- **证据路径**：`docs/implementation/D07/nl_intent_eval.json; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/consist2.py`

### C20 报告与 MD 关键值一致、且无凭据/主机泄露 → **pass**

- **期望**：JSON/MD 关键值与文件 hash 应来自同一机器结果；认证值不入报告
- **实际**：MD 含 data_version、physical_db、live 定义 sha 前缀、sqlglot 版本、13221498.11/170726.63/13591643.70，与 JSON 逐项一致；注册表 sha 等机器值只保留在 JSON（避免多处手工维护）；凭据模式扫描 0 命中，报告与 MD 均不含 commerce_app、DORIS_APP_USER 或任何 IP
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r35.py`

## 阻断项（blocking_findings）

- **无**。本轮 20 条检查全部 pass，未发现阻断项。

## 非阻断发现（non_blocking_findings）

### NB-01（medium-non_blocking）SQL Guard 拒绝节点名表未覆盖被 sqlglot 建模的表函数节点 exp.Unnest

- 详情：services/sql_guard.py 的 _REJECT_NODE_NAMES 含 Anonymous（未建模调用回退形态）但不含 Unnest。实测 `SELECT * FROM UNNEST(ARRAY(1,2)) LIMIT 1` 被 validate_sql 接受（statement_type=Select，referenced_views=[]）：外层 scope 的 selected_sources 为空，UNNEST 落在内层 scope，scope 分析不产生 exp.Table 来源，故既不触发 TABLE_FUNCTION 也不触发 UNKNOWN_SOURCE。
- **为何不阻断**：该语句零对象引用、零表来源，不构成任何业务数据读取路径，也不触发写操作：本人 15 例数据绕过专项显示所有读基表构造（派生子查询/连接派生/隐式连接/标量子查询/IN/EXISTS 子查询/CTE/UNION/LATERAL）10/10 被 NON_WHITELIST_OBJECT 拒绝；受控模板从不生成表函数；且 app 账户只有 6 条视图 SELECT 授权，DB 层为最终边界。已核 shipped 用例 `ods_orders()` 确实被拒（FORBIDDEN_NODE），报告『表函数被拒』在其所述用例上成立。
- 整改建议：建议将 Unnest 及同类被建模的表函数节点加入拒绝名表（或改为「语句必须至少引用一个批准视图」的白名单约束），并在下一版报告把『表函数被拒』限定为已实测的具体形态。
- 证据：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/adv_guard.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/bypass.py; services/sql_guard.py _REJECT_NODE_NAMES`

### NB-02（low-non_blocking）执行报告 provenance 一句措辞与 oracles.json 实际哈希不严格相符

- 详情：execution_report.json golden_gate.oracle_source.provenance 称『文件 SHA 与圈定本逐字节相符』。实测 source_oracles.py（34cad05c…）与 brief.md（a35a0708…）确与 runtime/D07_oracle_ready.json 收据逐字节相符，但 oracles.json 当前持久快照为 31b8d595…，与收据 b9eda11d… 不同（仅 metadata.started_at/finished_at 变动，已按 recompute note 口径核对）。同字段 reproducibility 段已如实说明『逐字节相同（仅 metadata 运行时间戳）』，二者措辞存在张力。
- **为何不阻断**：报告顶层绑定的指纹为当前持久快照的 31b8d595…（正确），语义 16 case 由本人独立重算复核全等；D07_oracle_recompute_note.json 已预先记录该时间戳差异规则。属表述精度问题，不影响任何数值权威或结论。
- 整改建议：provenance 句改为『source_oracles.py 与 brief.md 逐字节相符；oracles.json 因时间戳重算与收据不同，报告绑定当前持久快照 hash，语义经独立重算全等』。
- 证据：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r11.py; docs/implementation/runtime/D07_oracle_ready.json; docs/implementation/runtime/D07_oracle_recompute_note.json`

### NB-03（low-non_blocking）registry_used 记录的注册表 hash 取自默认目录而非实际被校验的文件

- 详情：services/doris_client.py execute_approved 返回的 registry_used.schema_registry_sha256 / metrics_registry_sha256 固定读取默认 knowledge/generated/d07/ 下文件并计算 sha256；当调用方注入 registry_dir（负向测试即如此）时，记录的并非该次实际被加载与校验的那份文件 hash。
- **为何不阻断**：生产路径（无注入）下两者为同一文件，记录值正确；本轮 12 份冻结结果与复跑结果的 registry_used sha 均与实际注册表文件一致（已逐份核对）。仅影响注入场景的可追溯性。
- 整改建议：registry_used 应按本次实际加载路径（registry_dir or D07_DIR）计算并同时记录所用条目列表。
- 证据：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/consist2.py; services/doris_client.py:236-245`

### NB-04（low-non_blocking）报告把两类不同套件的拒绝项混列于『11 项』表述

- 详情：golden_gate.governance_security 写作『11 项真实被拒：guard 非白名单（基表/候选物理库/系统对象/大小写/别名/CTE 空洞/UNION 注入/递归 CTE/表函数/占位符）、date closed、journal switching、注册表 DV 不符、指标契约异哈希、版本漂移结果、非法参数、未知问题』。其中 guard 子类（基表/候选库/系统对象/大小写/裸名/CTE 体非白名单/UNION 混合/递归 CTE/表函数/占位符）属 tests/sql_guard 的 30 例，而 date closed…未知问题属 tests/monthly_analysis 的 S1–S9+S7b+S8b 共 11 例。
- **为何不阻断**：两个套件独立复跑分别为 30/30 与 36/36 PASS，所列举的每一个拒绝类别本人都独立实测成立（38 例对抗 + 15 例绕过专项），无任何一类缺失或被虚假声称；仅计数口径表述易引起误读。
- 整改建议：下一版分列『guard 30 例拒绝矩阵』与『治理/安全 11 例』两个计数。
- 证据：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/adv_guard.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/bypass.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/sqlguard_rerun.txt; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/golden_rerun.txt`

### NB-05（low-non_blocking）app 账户保留 internal.information_schema / internal.mysql 的 Select_priv（元数据可枚举）

- 详情：SHOW ALL GRANTS 显示 commerce_app@% 持有 internal.information_schema: Select_priv 与 internal.mysql: Select_priv。报告 not_executed_not_claimed.minimum_grant_reverification 已如实标注『information_schema/SHOW TABLES/SHOW VIEWS 形态未逐项实测』。
- **为何不阻断**：本轮实测补齐该形态：app 可执行 SHOW DATABASES / SHOW FULL TABLES / SHOW VIEWS / information_schema.tables|views|columns，但可见的非系统对象恰为 6 个批准视图（information_schema.tables 共 63 行 = 55 个系统视图 + 2 个 mysql 系统视图 + 6 个批准视图），候选物理库、主库基表与历史库对象在 app 视角完全不可见，与 SCOPE_NOTES 与 schema 注册表 endpoint_policy 的声明一致；该权限为 Doris 默认元数据面，非 D07 引入，且 guard 本身拒绝 SHOW/信息架构查询。
- 整改建议：若后续要求最小化元数据面，可评估回收 internal.information_schema/internal.mysql 的 Select_priv；或在下版报告把该形态从『未逐项实测』改为已实测结论。
- 证据：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/probe_privs.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/probe_disc2.py`

### NB-06（low-non_blocking）运行时不做 live DDL 校验（受 app 权限约束的已接受边界）

- 详情：app 无 Show_view_priv，运行时无法取 live view 定义；schema 注册表的 definition_sha256 由管理侧捕获并写入，app 侧只做条目存在性/列存在性/版本比对。
- **为何不阻断**：属 root 预先授权并明确接受的边界（root：不为方便授 Show_view_priv，DDL/hash 生成与核验在管理侧做，app runtime 用 SHOW FULL COLUMNS 或白名单 SELECT LIMIT 0 metadata 校验字段/类型）。本轮管理侧已实测 6/6 条目 definition_sha256 与 live 逐字节一致，且 SHOW FULL COLUMNS 在 app 侧实测允许（rows=6）。
- 整改建议：无需整改；后续若引入视图变更流水线，应把『管理侧重算 definition_sha256 并 fail-closed』写成常规门禁步骤。
- 证据：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/probe_defs.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/probe_grants.py`

## 未核实 / 本阶段范围外（不得据此宣称完成）

- RAGFlow Schema/Metrics 上传与向量检索、完整 M3 知识检索：本阶段未做，报告已如实列未执行；本判定不得被解读为 M3 知识检索完成。
- 任意自然语言 SQL / 模型理解链路：未开放，模型理解测试 failed(calls=0) 且未并入门禁；模板 12/12 通过不等于模型理解通过。
- 完整前端 / 任务系统重构、既有数据库 Agent 三入口（执行/列表/预览）与仍写 MySQL 提示词的改造：未做（root 本阶段豁免，报告列未执行）。
- M4：物流差评、500-1000 条评论硬过滤：未做、未宣称。
- 六库全量重建与完整分层字典：未做。
- SQL Guard 的 exp.Unnest 拒绝缺口（NB-01）与 app 元数据面最小化（NB-05）为建议项，不在本阶段阻断范围。
- 本轮未重跑 D06 ETL/装载/发布，未重放 d07_install_category_view.py（会改 live 对象与证据哈希）；改为以只读探针直接核验 live 视图定义与真实授权。
- D06 非阻断 6 项与 runtime/D06_downstream_evidence_policy.json 所列边界属已接受依赖，未冒称已修复。

## 历次历史（保留各轮结论与阻断闭环摘要）

### 第 1 轮 — D07『打通首条经营问答』阶段独立审批第 1 轮

- 时间：2026-12-04T04:15:00+08:00
- 评审/执行方：/root 派发的独立 DSH flash 子 Agent（hub-24-mx7znpb4 / session-5b81bc6f-fdbc-46d6-9fee-958fee4aeba7 / tier=flash / provider=yijing / model=MiniMax-M3.1-Flash）
- 判定：**pass**（阻断 0，非阻断 6）
- 方法：逐条独立重算与实跑：报告 22 项指纹复现；oracle 脚本 Temp 副本独立重跑并与持久快照深比较；monthly_query --all 以独立 out-dir 复跑 12 题；tests/sql_guard 与 tests/monthly_analysis 独立复跑；本人自建 38 例对抗 SQL + 15 例数据绕过专项 + 9 例注册表负向注入；app 账户与 root 侧真实 GRANT/元数据/对象面探针；6 视图 live definition_sha256 与列逐条比对；受保护基线与 D06 目录 mtime 扫描；凭据泄露扫描。
- 受审对象：docs/implementation/D07/execution_report.json (report_version=2, sha 505baed7…)；docs/implementation/D07/execution_report.md；services/sql_guard.py；services/doris_client.py；services/monthly_analysis.py；services/sql/d07_category_monthly.sql；scripts/smoke/monthly_query.py；scripts/smoke/d07_install_category_view.py；knowledge/generated/d07/*（v2 三件）；tests/sql_guard/test_sql_guard.py；tests/monthly_analysis/test_golden.py；requirements-d07.lock.txt；docs/implementation/D07/reports/（12 份当前 + history/ 20 份已取代）；docs/implementation/D07/independent_oracles/*；Doris live：commerce_dw 6 视图、候选物理库 23 基表、commerce_app@% 真实授权；D06 权威发布状态三件与受保护基线 6 项
- 说明：本轮未修改任何执行产物；仅写入 docs/implementation/reviews/D07_review.json 与 .md；核验脚本与明细留在系统临时目录 C:/Users/Administrator/AppData/Local/Temp/d07_review_flash

### 第 0 轮 — D07 阶段内部迭代：首版报告（5 端点、M11 误映 ads_v_category_ranking 全期×全状态）→ 定位真实语义缺陷 → 新增自有只读投影 ads_v_category_monthly_d07 修复 M11 映射 → 出 v2 报告（6 端点）

- 时间：2026-12-04T03:56:58+08:00
- 评审/执行方：D07 主执行者（native DSH pro，会话 session-d51472b8…）
- 判定：**非审批（执行者自述 v2 ready_for_review=true，review_status=awaiting independent reviewer，未自批）**
- 已取代归档：docs/implementation/D07/history/execution_report_v1_superseded.json；.md；docs/implementation/D07/history/readonly_grant_probes_5view_superseded.json；docs/implementation/D07/history/reports/（旧 20 件）
- 说明：根因：UNKNOWN 差异 8808.65 非允许误差；修复＝新增 D07 自有 delivered 正价投影并把 M11 只映该投影，旧 ranking 保留为独立诊断且不借 M11 ID；回归 G12 断言 metrics_used 含 m11 的题目 SQL 必须命中新投影且不得引用 ads_v_category_ranking。归档索引见 docs/implementation/D07/history/superseded_index.json（sha ba2330e5…）。

## 核验工件位置

- 目录：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash`
- 索引：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/evidence/verification_index.json`（sha256 `cd71922e4e33b81bceb143415d47341ca23215d94970355b8975fe7de12bc487`）
- 全部核验脚本与明细留在系统临时目录；评审仅写入 docs/implementation/reviews/D07_review.json 与 .md，未写入/改动任何 D07 执行产物。
  - `oracle_rerun/source_oracles.py`：冻结脚本的 Temp 副本（避免覆写持久快照）
  - `oracle_rerun/oracles.json`：本轮独立重算产物（sha b570b2e72cfd1515578748b65a49791b6ba9c3e52b22d74357e41f2bd0d33874）
  - `reports_rerun/`：本轮 --all 独立复跑输出（12 题 + 12 MD），写入 Temp，未覆盖 docs/implementation/D07/reports/
  - `golden_rerun.txt`：tests/monthly_analysis 独立复跑日志（36/36 PASS）
  - `sqlguard_rerun.txt`：tests/sql_guard 独立复跑日志（30/30 PASS）
  - `selfcheck_rerun.txt`：doris_client --selfcheck 独立复跑输出（gate open / released / 6 视图）
  - `adv_guard.py / bypass.py / regneg.py / probe_*.py`：本人独立对抗 SQL、绕过专项、注册表负向注入与真实 GRANT/对象面探针

## 评审边界

- 未修改任何 D07/D01-D06 执行产物、报告、注册表、已发布 manifest、pointer、gate、源 CSV 或业务事实。
- 未重跑 D06 ETL/装载/发布；未重放 d07_install_category_view.py（该脚本会 CREATE VIEW/GRANT 并重写安装证据，改变指纹），改为以独立只读探针直接核验 live 视图定义与 app 真实授权。
- 运行 source_oracles.py 与 --all CLI 一律使用 Temp 副本/可配置 out-dir，未覆写冻结 oracles/results/report/生成时间。
- 写权限拒绝仅在项目自有专用探针对象与已批视图上进行；未触碰原 MySQL/RAGFlow/Dify，未建表、未改权限、未落任何探针对象。
- 本判定只覆盖 D07 当前阶段；不启动下一阶段，不宣告整个项目上线。

---

*本记录只覆盖 D07 当前阶段；root 接手后续阶段。旧 pass 在被审文件变更后不自动沿用。*
