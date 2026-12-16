# D05 独立审批记录 — 建立并实测最小 Doris 模型（round 4 增量复审）

> **判定：`pass`**（review_id=`D05-review-4`，round=4，reviewed_at=2026-12-03T19:35:23+08:00）
> 审批者：独立DSH审批子Agent（未参与执行，非主root，不修改执行产物）· tier=`flash` · provider=`yijing` · model=`MiniMax-M3.1-Flash` · job=`hub-17-mx7dqjon`
> 身份收据：`docs/implementation/runtime/D05_flash_review_dispatch.json`（sha256 `6de9b077ba06c9923fd3817992d315df2939de0b2d7b5b4039ebb501fe4684fb`，四轮同一收据未变）· `D05_pro_review_dispatch.json` 不存在 → 非 pro 通道
> 本轮文档重建由另一执行 pro 完成（aux：job=`hub-19-mx7gpho4` / session=`8b4a7f4b-…` / tier=pro / model=glm-5.3-flash / provider=yijing，收据 `D05_aux_pro_dispatch.json` + `D05_aux_pro_completion.json`，status=done），该 pro 未参与本审批。
> 结论与 `D05_review.json` 同步；本判定与所列指纹绑定，被审文件变更后不自动沿用。

## 1. 结论

上轮唯一阻断 B-06 已闭环并经本轮独立复核：生成器 scripts/docs/generate_d05_model_docs.py 以 --check 非破坏模式实跑 exit 0、三件产物再生成结果与工作区逐字节一致（零漂移）；生成器输入断言全部成立；独立于生成器输入、直接对实库复核——字典 23 张基表行数 0 不符、字段清单 0 不符，live ADS 八列与文档逐项相同且明写『无 mom_rate 列』；新 d05_verify.sql 经 SELECT-only 安全闸后只读实跑 25/25 通过、期望值全部吻合（含 round3 两条新断言）；执行报告 counts 与机器结果 0 不符、13 项 deliverables hash/bytes 全部对上；round3 旧件已归档 review3_superseded/ 且三份 sha256 与声称的重生成前字节逐一相符，现役文档中旧值只出现在明确标注『仅作历史 / 非 current』的段落。本轮为纯文档订正：模型工件、装载脚本、实际 DDL、实际表结构导出、机器结果与归档件共 10 项与 review-3 逐字节一致（已核对指纹），故 B-01..B-05、B-07..B-10、N-01/N-02/N-04/N-06 按 root 指示复用 review-3 已通过的证据。本轮 13 项检查全部通过；无实质阻断，判定 pass。残留 8 项非阻断（N-03/N-05/N-07/N-10/N-11/N-12/N-13/N-14）已如实登记，不影响本阶段通过。

| 阶段验收 | 结果 | 依据 |
|---|---|---|
| DDL在固定版本执行成功 | **pass** | fe/be=doris-4.1.5-release-917b20be838（实测）；DDL/实际表结构交付物与实库逐列 0 差异（本轮未变，复用 review-3） |
| 粒度与D04一致 | **pass** | 四类事实齐备；review_key=已批 0 基 ordinal（20/20 匹配）；品类译名/标志回 D04 M11 口径（ADS 9 类别与 m11 独立重算逐项相同） |
| 小样关联无扇出 | **pass** | 九路守恒（13/13、13/13、12/12、13/13 LEFT JOIN、8/8、8/8、8/8、11/11、10/10、13/13）；date 用唯一日键 d |
| 原始重复不被表模型静默吞掉 | **pass** | geo 2698 行/301 重复组、review_id 重复组 0，全量保留；现役文档已载 301 |
| 实际表与文档一致 | **pass** | B-06 闭环：生成器 --check 零漂移；字典行数/字段清单对实库 0 不符；验证 SQL 期望值 25/25 与实际吻合；旧件已归档并标 superseded |

检查合计 **13**：pass **13** / fail **0**。阻断 **0** 项；非阻断 **8** 项（N-03, N-05, N-07, N-10, N-11, N-12, N-13, N-14）；累计闭环 **16** 项（B-06, N-08, N-09, B-01, B-02, B-03, B-04, B-05, B-07, B-08, B-09, B-10, N-01, N-02, N-04, N-06）。

## 2. 阻断项

无。

## 3. 闭环项

| ID | 事项 | 闭环证据 | 残留 caveat |
|---|---|---|---|
| B-06 | 人读文档与实际表不一致（现役 MD/字典 = 已归档 round2 副本） | ① 生成器可复现：scripts/docs/generate_d05_model_docs.py（sha 8213da4d…，31,625 B）以 --check 模式实跑 exit 0，三件产物（model_dictionary.md 11428B / execution_report.md 4532B / d05_verify.sql 5517B）内存再生成结果与工作区逐字节一致，零漂移；② 生成器输入断言全部成立（counts_expected==counts_db_actual、counts_match 全 true、幂等三标记、六维 distinct==total、八路扇出、LEFT JOIN 守卫、review_key oracle、明细源追踪、23 基表+5 视图、ADS 无 mom_rate、含 2018-08）；③ 独立于生成器输入、直接对实库复核：字典 23 张基表行数 0 不符、字段清单 0 不符，live ADS 八列与文档逐项相同且明写无 mom_rate；④ 新 d05_verify.sql 25 条语句经 SELECT-only 安全闸后只读实跑 25/25 通过，期望值全部与实际吻合（含 round3 两条新断言：review_key oracle 10/10/10/10/0/0/0、明细源追踪 13/0/13/…）；⑤ execution_report.json 的 counts_db_actual 与机器结果 0 不符，13 项 deliverables_files 的 hash/bytes 全部对上，b06_b07_regen 所引 DDL/导出 sha 与实际一致；⑥ round3 旧件已归档 review3_superseded/ 且三份 sha256 与其声称的重生成前字节逐一相符，marker 明写 superseded 原因与旧值清单；现役 MD/字典中旧值只出现在明确标注『B-06 修复对照（仅作历史）』『归档（仅历史，非 current）』的段落，mom_rate 仅以『无 mom_rate 列』的否定形式出现 | — |
| N-08 | 模型字典结构瑕疵（round2 段落重复两次） | 字典由生成器重生成，重复段落消失；全文按层（ODS/DIM/DWD/桥/DWS/ADS）+ 六维键唯一 + 机器断言 + 归档 四段组织，节次唯一 | — |
| N-09 | d05_verify.sql 期望值未随模型同步 | 期望值注释已随机器结果同步（payments 11、reviews 10、dim_product 10/10、dim_customer 8/8、dim_seller 10/10、dim_geo 18/18 等全部改正），并追加 review_key oracle 与明细源追踪两条断言；25 条语句只读实跑全部通过 | — |
| B-01 | 订单/明细/支付/评价 4 类 DWD 事实齐备 | 复用 review-3（d05_model_results.json / ddl_commerce_dw.sql / 装载脚本本轮逐字节未变）：dwd_fact_order(8)/dwd_fact_order_item(13)/dwd_fact_payment(11)/dwd_fact_review(10)，键唯一，关联 13/11/10 无扇出 | — |
| B-02 | 六维 3 倍重复 | 复用 review-3：六维 total==distinct（791/73/10/8/10/18），真实键 d / category_pt / product_id / customer_id / seller_id / (zip_prefix,state)；本轮由生成器断言与字典表再次确认 | — |
| B-03 | 小样关联无扇出 | 复用 review-3：九路关联守恒（13/13、13/13、12/12、13/13 LEFT JOIN、8/8、8/8、8/8、11/11、10/10、13/13），date 用唯一日键 d；本轮 d05_verify.sql 八路断言复跑一致 | — |
| B-04 | dim_geo 粒度失实与假跨州事实 | 复用 review-3：dim_geo 18 行 = 18 distinct(zip) = 18 distinct(zip,state)，样本跨州 zip=0；源 2698 行/301 重复组全保留；现役文档写『18 组、样本跨州 0』 | — |
| B-05 | M10 policy-v2 门禁未进 ADS | 复用 review-3 + 本轮复跑：dws_sales_monthly_v1 UNIQUE KEY(ym)+coverage_status/comparable/mom_pct/policy_version；ADS 输出 comparable/m10_mom_pct/policy_version；2018-08 tail→comparable=0、mom_pct=NULL、原额 83.90000000 保留 | 样本各月 delivered 1-2 < 阈值 30 → mom_pct 全 NULL（保守，符合已批策略），D06 全量自然解除 |
| B-07 | DDL/实际表结构/执行记录交付物停在 round-1 | 复用 review-3：ddl_commerce_dw.sql（25,364 B）与 show_create_actual.json（26,554 B）与实库逐列 0 差异、键/分桶 0 差异；本轮两文件 hash 未变，且执行报告所引 sha 与实际相符 | — |
| B-08 | review_key 相对已批 DS02/DS03 映射整体偏移 +1 | 复用 review-3：20/20 行（ods_order_reviews + dwd_fact_review）对已批 0 基 source_ordinal map 的 review_id/order_id 全匹配、mismatch 0；本轮 d05_verify.sql 的 review_key oracle 断言复跑一致（dwd 10/10 distinct 10、ods 10/10 distinct 10、mismatch 0） | 样本未触及 ordinal 0 与 99223 边界键，D06 全量需覆盖 |
| B-09 | 品类译名死代码 / translated_flag 恒 0 | 复用 review-3：bridge translated_flag 分布 6/2/1，ADS 9 类别与按 D04 m11 SQL 独立重算逐项相同，bridge↔契约 9/9；现役字典写明『category=英文名/未译原名/UNKNOWN；translated_flag 1=译名 / 0=未译原名 / -1=空品类→UNKNOWN』 | — |
| B-10 | 明细事实 source_row_no 全 NULL | 复用 review-3：13 行 source_row_no 非空且互异、source_file=big_data/olist_order_items_dataset.csv、batch_id=d05_sample_round；本轮 d05_verify.sql 断言复跑一致（13 行 / null 0 / distinct 13） | — |
| N-01 | DDL 执行日志条数自相矛盾/缺审计要素 | ddl_execution_log.json 已重写为 round/时间/语句清单；旧的 statement_count=18 与 26 条矛盾消除（本轮未再改动） | 仍无逐条字面 SQL 与时间戳 → N-11 |
| N-02 | DDL 文件残留生成器模板片段 | 旧文件已被 SHOW CREATE 导出重建替代，模板残留消失 | — |
| N-04 | 负配送时长与 late_lag 口径 | 复用 review-3 + 本轮复跑：8 行全保留；m13 计数 (missing=0, anomaly=0, late=1, 未排除=8) 与 D04 严格 SQL 独立重算一致；delivery_duration_days=actual−purchase（负=异常标记）、late_lag=actual−estimated（负=合法提前，保留不排除不删除） | — |
| N-06 | 小样 UNKNOWN 真实覆盖 | 复用 review-3 + 本轮复跑：全体明细 LEFT JOIN 守卫 13 行全保留、Σprice=1828.98000000、UNKNOWN 仅空品类（7.79000000，rnk 9）、未译 2 类保留原名不并 UNKNOWN；本轮 d05_verify.sql 守卫断言复跑一致（13 / 1828.98 / UNKNOWN / 2） | — |

## 4. 非阻断项（不影响本阶段通过）

| ID | 事项 | 说明 | 证据 | 建议 |
|---|---|---|---|---|
| N-03 | dws_logistics_monthly_v1 无月度排除计数列，且与兄弟表键模型不一致 | 该表仍为 (ym, late_orders, base_orders, late_rate_raw) 且键模型仍为 DUPLICATE KEY(ym)，而兄弟表 dws_sales_monthly_v1 已为 UNIQUE KEY(ym)；D04 m13 要求分列的三类排除计数在 DWD 层有 m13_excluded_reason 可推导，月度汇总层仍无该列（本样本均为 0，无数值影响） | `warehouse/sql/doris/ddl_commerce_dw.sql（本轮未变）；config/metrics/commerce_metrics_v1.json m13.exclusions` | D06 全量前补三类排除计数列并统一兄弟表键模型 |
| N-05 | 代表评分「answer IS NULL 显式最后」分支未被样本覆盖 | 样本 10 条评价 answer_timestamp 无 NULL（0/10），该防御分支无实测证据；执行者已在字典『机器断言』段如实标注『源 answer NULL=0——本样本未覆盖该防御分支，仅保留规则』 | `docs/implementation/D05/model_dictionary.md 机器断言段；docs/implementation/D05/d05_model_results.json rounds[-1].verify.n05_answer_null_note` | D06 全量装载时覆盖该分支并保留断言 |
| N-07 | commerce_dw 仍残留 6 张 D02 验收探针表 | d02_* 6 张探针表行数 5/3/5/3/5/3，四轮均未触碰；重建后的 DDL 文件已将其分区标注列出 | `本轮 SHOW TABLES + 行数（r4_db_out.json live_counts）；warehouse/sql/doris/ddl_commerce_dw.sql 头部说明` | D06 决定隔离命名空间或登记入字典 |
| N-10 | 版本标注：文档已分列，DDL/导出/执行日志三件仍写 5.7.99 | 本轮字典与报告已明确分列：产品版本=Apache Doris fe/be 4.1.5（doris-4.1.5-release-917b20be838，SHOW FRONTENDS/BACKENDS 实测），SELECT VERSION()=5.7.99 仅为 MySQL 协议兼容串、不是 Doris 产品版本；但 warehouse/sql/doris/ddl_commerce_dw.sql、show_create_actual.json 的 doris_version、ddl_execution_log.json 的 doris_version 三处仍写 5.7.99（aux 执行 pro 明示不在其所有权内，本轮有意保留待 root/后续处置） | `本轮版本字符串扫描（r4_dict.py: DDL/show_create/exec log 各 1 处 5.7.99；exec_report.json 与字典写 4.1.5）；docs/implementation/D05/execution_report.json doc_regen_b06_round4.scope` | root 授权后由相应工件所有者统一改为产品版本 4.1.5-release |
| N-11 | DDL 执行日志为语句摘要，缺逐条字面 SQL 与时间戳 | statements_this_round 以「sql 摘要 + count」记录，无逐条语句原文、无单条耗时/时间戳；字面 DDL 可从 ddl_commerce_dw.sql 取得（本轮未改） | `docs/implementation/D05/ddl_execution_log.json` | 补逐条 tag/语句/耗时/时间戳字段 |
| N-12 | 重建的 DDL 文件含 SHOW CREATE 导出痕迹 | 由 SHOW CREATE 逐对象导出，每条语句结尾为 `);;`（双分号）；并把 6 张 D02 探针表一并列出（头部已声明单独分区） | `warehouse/sql/doris/ddl_commerce_dw.sql（25,364 B，本轮未变）` | 清理双分号；非 D05 对象建议以注释形式列出 |
| N-13 | er_model.md 未纳入本轮重生成，粒度声明未涵盖三类新事实粒度 | 该文件自 round-2 起未变（本轮冻结范围外，aux 执行 pro 的声明范围亦未含它）：粒度声明仍写「DWD=订单粒度（预聚合无扇出，已实测）」，未涵盖明细（订单×order_item）/支付（订单×payment_sequential）/评价（评价行）三类事实粒度；且 ODS_ORDER_PAYMENTS→DWD_FACT_ORDER 与 ODS_ORDER_REVIEWS→DWD_FACT_ORDER 各出现两条关系边。文件内无任何旧数值残留（791/73/9/7/9/16、274、2,525、16 组、mom_rate 命中均为 0） | `docs/implementation/D05/er_model.md（本轮 hash 未变）；本轮关系行重复与残留扫描` | D06 前把粒度声明补全为四类事实粒度并去重关系边 |
| N-14 | execution_report.json 的 failures_and_iterations 未追加 round3/round4 条目 | 该历史列表仍止于 round2 条目；round3/round4 的迭代过程记录在 prior_review.this_round、b_fixes_summary 与 doc_regen_b06_round4 三段中，信息未丢失，但历史列表本身未同步续写 | `docs/implementation/D05/execution_report.json failures_and_iterations（6 条，末条为 round2）` | 后续轮次把每轮迭代追加进该列表，保持与其它段一致 |

## 5. 逐项检查（期望 / 实际 / 结果 / 证据）

**D05R4-C-01** · 身份收据（同一独立审批会话，第 4 轮） → **PASS**

- 期望：沿用 round-1..3 原生收据；真实 job/session/tier/provider/model 不变
- 实际：`{"receipt_sha256": "6de9b077ba06c9923fd3817992d315df2939de0b2d7b5b4039ebb501fe4684fb", "id": "hub-17-mx7dqjon", "sessionId": "session-4b7bbe09-87e6-4347-a710-9943d7aabf20", "tier": "flash", "provider": "yijing", "model": "MiniMax-M3.1-Flash", "D05_pro_review_dispatch_exists": false, "unchanged": true}`
- 证据：docs/implementation/runtime/D05_flash_review_dispatch.json

**D05R4-C-02** · 本轮执行者身份分离（aux 文档 pro 非审批者） → **PASS**

- 期望：文档重建由另一执行 pro 完成，身份收据在案且与审批会话分离
- 实际：`{"aux_pro_dispatch": {"path": "docs/implementation/runtime/D05_aux_pro_dispatch.json", "sha256": "39b80a4e8d6123b597a9c38a143cce6153ba8e309e391f9bf8ad558d30e474a8", "job_id": "hub-19-mx7gpho4", "session_id": "session-8b4a7f4b-934f-4cfe-be79-40555b4c15b7", "tier": "pro", "model": "glm-5.3-flash", "provider": "yijing"}, "aux_pro_completion": {"path": "docs/implementation/runtime/D05_aux_pro_completion.json", "sha256": "7aab300164b40eec5150c144136a0a534ea95cf4eb93852779a0b1636c6f0fed", "status": "done", "error": null, "stopReason": "completed"}, "reported_in_report": "doc_contributor 段如实记录 role/收据/job/session/tier/model/provider/派发时刻", "separation_ok": true, "reviewer_is_not_aux_pro": true}`
- 证据：docs/implementation/runtime/D05_aux_pro_dispatch.json; docs/implementation/runtime/D05_aux_pro_completion.json; docs/implementation/D05/execution_report.json doc_contributor

**D05R4-C-03** · 冻结范围核对：模型/脚本/数据/实际 DDL 是否确未改动（可复用 review-3 已通过证据） → **PASS**

- 期望：模型工件、装载脚本、实际 DDL、实际表结构导出、机器结果、归档件与 review-3 指纹逐字节一致
- 实际：`{"unchanged_vs_round3": ["docs/implementation/D05/d05_model_results.json", "docs/implementation/D05/ddl_execution_log.json", "docs/implementation/D05/er_model.md", "docs/implementation/D05/adr_001_staging_publish.md", "docs/implementation/D05/precondition_d04_gate.json", "warehouse/sql/doris/ddl_commerce_dw.sql", "warehouse/sql/doris/show_create_actual.json", "warehouse/sql/doris/d05_sample_load.sql", "scripts/smoke/doris_model_smoke.py", "docs/implementation/runtime/D05_flash_review_dispatch.json"], "changed": ["docs/implementation/D05/execution_report.json", "docs/implementation/D05/execution_report.md", "docs/implementation/D05/model_dictionary.md", "warehouse/sql/doris/d05_verify.sql"], "changed_scope": "仅 B-06 目标三件 + 报告 JSON；装载脚本/DDL/实际结构/机器结果零改动、零重跑", "reuse_conclusion": "B-01..B-05、B-07..B-10、N-01/N-02/N-04/N-06 的功能/来源稳定键/幂等证据按 root 指示复用 review-3（工件逐字节未变）"}`
- 证据：本轮逐文件 sha256 比对（r4_hashes.json）; docs/implementation/D05/execution_report.json doc_regen_b06_round4.scope

**D05R4-C-04** · ★B-06 闭环①：生成器可复现（--check 零漂移） → **PASS**  ⟵闭环 B-06

- 期望：scripts/docs/generate_d05_model_docs.py 从机器工件再生成的三件产物与工作区逐字节一致（--check 非破坏性）
- 实际：`{"generator": {"path": "scripts/docs/generate_d05_model_docs.py", "sha256": "8213da4d4c7445a986c5b156c81438cc1fd22d9c052e2656d9a44b0809dc7bb6", "bytes": 31625}, "mode": "--check（内存生成后比对磁盘，不写入）", "exit_code": 0, "outputs": {"model_dictionary.md": "OK 11428B", "execution_report.md": "OK 4532B", "d05_verify.sql": "OK 5517B"}, "drift": "0（工作区与再生成结果零差异）"}`
- 证据：本轮实跑 python -X utf8 scripts/docs/generate_d05_model_docs.py --check（输出 3×OK + 零差异，exit 0）

**D05R4-C-05** · ★B-06 闭环②：生成器输入断言成立（不自证） → **PASS**  ⟵闭环 B-06

- 期望：counts_expected==counts_db_actual、counts_match 全 true、幂等三标记、六维 distinct==total、八路扇出、LEFT JOIN 守卫、review_key oracle、明细源追踪、23 基表+5 视图、ADS 无 mom_rate、含 2018-08 —— 任一失败即不产出
- 实际：`{"assertion": "全部通过（生成器 assert_inputs 未触发退出，产物正常产出）", "cross_check": "生成器所依赖的机器结果工件与本轮实测一致：六维 791/73/10/8/10/18 total==distinct（r3_db1 实测）、八路扇出 13/13/12/8/8/8/11/10（r3_final 实测）、守卫 13/1828.98（r3_db1）、review_key oracle 20/20 匹配已批 map（r3_db1）、明细源追踪 13 行非空互异（r3_db1）"}`
- 证据：scripts/docs/generate_d05_model_docs.py assert_inputs; 本轮 --check 实跑 exit 0; review-3 实测证据（工件未变，复用）

**D05R4-C-06** · ★B-06 闭环③：字典与实库逐项一致（独立于生成器输入） → **PASS**  ⟵闭环 B-06

- 期望：模型字典所载行数与字段清单 = 实际库
- 实际：`{"claimed_base_table_counts": 23, "count_mismatches_vs_live": 0, "claimed_column_lists_vs_live": {"tables_compared": 23, "mismatches": 0}, "ads_columns_live": ["ym", "revenue", "orders", "coverage_status", "comparable", "m10_mom_pct", "policy_version", "avg_order_value"], "ads_columns_doc": "逐项相同，且明写「无 mom_rate 列」", "ads_cat_columns_live": ["category", "amount", "share", "rnk"], "views_described_in_prose": "5 视图在 ADS/DWS 段落逐列列出"}`
- 证据：本轮独立 DESC + COUNT 对照（r4_db_out.json dict_vs_live_count_mismatches={} / dict_vs_live_column_mismatches={}）

**D05R4-C-07** · ★B-06 闭环④：新 d05_verify.sql 期望值与实际一致且可跑 → **PASS**  ⟵闭环 B-06

- 期望：验证 SQL 期望值 = 实际值；仅含只读语句；含 round3 两条新断言
- 实际：`{"statement_count": 25, "leading_keywords": ["SELECT"], "non_select": 0, "executed_ok": "25/25", "counts": {"ods_orders": 8, "ods_order_items": 13, "ods_order_payments": 11, "ods_order_reviews": 10, "dim_date": 791, "dim_category": "73/73", "dim_product": "10/10", "dim_customer": "8/8", "dim_seller": "10/10", "dim_geo_zip_state": "18/18", "dwd_fact_order_item": 13, "dwd_fact_payment": 11, "dwd_fact_review": 10}, "fanout": {"items_product": 13, "items_seller": 13, "items_category_via_product": 12, "order_customer": 8, "order_date_daykey": 8}, "m13_flags": {"excluded_missing_date": 0, "excluded_time_anomaly": 0, "late": 1, "not_excluded": 8}, "dws_sales_rows": 7, "row_2018_08": {"coverage_status": "tail_coverage_unverified", "comparable": 0, "mom_pct": null, "revenue": "83.90000000"}, "ads_category_ranking_rows": 9, "ads_overview_cols": "含 m10_mom_pct（无 mom_rate）", "guard": {"n": 13, "sum_price": "1828.98", "has_unknown": "UNKNOWN", "untranslated_names": 2}, "new_assertion_review_key_oracle": "dwd 10/10 distinct 10、ods 10/10 distinct 10、mismatch 0/0/0", "new_assertion_item_source_trace": "13 行、null 0、distinct 13、source_file=big_data/olist_order_items_dataset.csv、batch_id=d05_sample_round"}`
- 证据：本轮只读执行 d05_verify.sql（r4_verify_sql_out.json，25/25 OK；先做 SELECT-only 安全闸）

**D05R4-C-08** · ★B-06 闭环⑤：报告 JSON 关键值与机器结果一致、声明 hash 全部对得上 → **PASS**  ⟵闭环 B-06

- 期望：execution_report.json 的 counts_db_actual 等关键值 = d05_model_results.json；deliverables_files 的 hash/bytes = 实际文件
- 实际：`{"rep_vs_machine_counts_mismatches": 0, "deliverables_checked": 13, "deliverable_hash_or_bytes_mismatches": 0, "b06_b07_regen_ddl_sha_matches_actual": true, "b06_b07_regen_show_create_sha_matches_actual": true, "geo_dup_groups_in_sample": 301, "full_left_join_guard": "13/1828.98/sum_exact/unknown_mapped/untranslated=2", "acceptance_doc_matches_actual_tables": "已声明由生成器 + --check 复查零差异"}`
- 证据：本轮逐项 sha256/bytes 复核（r4_db_out.json; r4_hashes.json）; docs/implementation/D05/execution_report.json deliverables_files/doc_regen_b06_round4/b06_b07_regen

**D05R4-C-09** · ★B-06 闭环⑥：旧值已显式 superseded，现役文档不再自称 current → **PASS**  ⟵闭环 B-06

- 期望：被取代的 round2/round3 文本仅存于归档并标 superseded；现役 MD/字典不再以旧值自称 current
- 实际：`{"archived_files_sha256_match_claim": {"execution_report.round3.md": "8a199b96…（=review-3 记录的现役旧字节）", "model_dictionary.round3.md": "8c4d6745…（同）", "superseded_marker.json": "f5e6bf7f…"}, "archive_marker_present": "docs/implementation/D05/review3_superseded/superseded_marker.json（含 superseded_by/reason/pre_regen_files/verify_sql_pre_state）", "live_md_old_values": "仅出现在明确标注『B-06 修复对照（左列旧值均已归档，仅作历史）』的对照表左列", "live_dict_old_values": "仅出现在『归档（仅历史，非 current）』段，并明写『旧值…不再出现于任何 current 文档』", "mom_rate_mentions": "仅以『无 mom_rate 列（round2 旧字典笔误，已归档 superseded）』的否定形式出现", "live_docs_vs_archived_round3": "不再字节相同（MD 4532B≠2508B；字典 11428B≠4381B）"}`
- 证据：本轮字节与内容扫描（r4_db_out.json archive_actual/archive_claimed; r4_dict.py 命中上下文）; docs/implementation/D05/review3_superseded/

**D05R4-C-10** · 六维真实 COUNT / 键唯一（复用 review-3，工件未变） → **PASS**

- 期望：六维 total==distinct（真实键 d / category_pt / product_id / customer_id / seller_id / (zip_prefix,state)）
- 实际：`{"dim_date": "791/791", "dim_category": "73/73", "dim_product": "10/10", "dim_customer": "8/8", "dim_seller": "10/10", "dim_geo_zip_state": "18/18", "geo_cross_state_zips": 0}`
- 证据：review-3 实测（r3_db1_out.json）；本轮工件逐字节未变，复用

**D05R4-C-11** · 正确粒度日键 JOIN 无扇出 / 源推预期 / 两次装载不叠加（复用 review-3） → **PASS**

- 期望：九路关联无扇出（date 用唯一日键 d）；expected 由源独立推导；两轮幂等
- 实际：`{"fanout": "13/13、13/13、12/12、13/13(LEFT JOIN)、8/8、8/8、8/8、11/11、10/10、13/13", "expected_vs_actual": "counts_expected==counts_db_actual（生成器断言亦强制）", "idempotency": "rounds[0] vs rounds[-1] 的 counts/distinct/amounts/fanout/dims_unique 全等；当前库无键重复"}`
- 证据：review-3 实测（r3_final_out.json / r3_db1_out.json）；本轮由生成器 assert_inputs 与 d05_verify.sql 再次确认

**D05R4-C-12** · 四类事实齐备 / M10 policy-v2 进 ADS / 小样 UNKNOWN 真实覆盖 / N-04 口径（复用 review-3） → **PASS**

- 期望：订单/明细/支付/评价 4 类事实齐备；policy-v2 门禁进 ADS；空品类真实订单→UNKNOWN；负 late_lag 保留不删
- 实际：`{"four_facts": "dwd_fact_order(8)/dwd_fact_order_item(13)/dwd_fact_payment(11)/dwd_fact_review(10)，键唯一，关联无扇出", "m10_gate": "DWS UNIQUE KEY(ym)+coverage_status/comparable/mom_pct/policy_version；2018-08 tail→comparable=0、mom_pct=NULL、原额 83.90000000 保留", "unknown": "真实空品类订单 0046e1d5…→UNKNOWN 7.79000000（rnk 9）；全体明细 LEFT JOIN 守卫 13 行/1828.98", "n04": "8 行全保留、m13 计数 0/0/1/8 与 D04 严格 SQL 重算一致"}`
- 证据：review-3 实测；本轮 d05_verify.sql 25/25 复跑一致（工件未变）

**D05R4-C-13** · 非虚构样本与审批边界 → **PASS**

- 期望：样本行来自源真实行；审批不改库、不改执行产物
- 实际：`{"sample_counts": "8 订单 / 13 明细 / 11 支付 / 10 评价 / 8 客户 / 10 商品 / 10 商家 / 2698 地理 / 71 译名", "empty_cat_order_real": "源 CSV 中存在且 delivered", "reviewer_writes": "仅 docs/implementation/reviews/D05_review.json/.md", "doris_writes": "无（本轮仅 SELECT / SHOW / DESC；verify.sql 执行前先做 SELECT-only 安全闸）", "loader_rerun": "未重跑（本轮零模型重跑、零 DDL/库改动）"}`
- 证据：本轮只读查询集与 r4_verify_sql.py 的 SELECT-only 闸；docs/implementation/D05/execution_report.json doc_regen_b06_round4.scope

## 6. 指纹（与本轮判定绑定；末列对比 round-3）

| 文件 | sha256 | 与 round-3 |
|---|---|---|
| `docs/implementation/D05/adr_001_staging_publish.md` | `41c68322a3cff5a056d7b969d0a6f4c088c014c432f92cb5e431e0be92467227` | 未变 |
| `docs/implementation/D05/d05_model_results.json` | `41db8244892f2d6fc3cc4d0cdd15bc34993da9e97b561887e4a4a7443d31b396` | 未变 |
| `docs/implementation/D05/ddl_execution_log.json` | `a931ea6275e19d60ab9d0f7136aaa1f0e356df6a9a1c743b0d8afe6295930d6e` | 未变 |
| `docs/implementation/D05/er_model.md` | `4ec1278c428919f911e12e646a2d881ede110ba51862866aeaffa1385c4d8180` | 未变 |
| `docs/implementation/D05/execution_report.json` | `a7d8a3246f9f7f3839111ecdb4931577ee193f6f5e4283125021e22a471bc0e3` | 已变更（本轮退修） |
| `docs/implementation/D05/execution_report.md` | `30c098711887da1dd2956f839efef139c01a8d15f2f571011ea47f6553ed808d` | 已变更（本轮退修） |
| `docs/implementation/D05/model_dictionary.md` | `affc9e68a9cbbd22ad4cb0d223f32763276bd379331083b4b47428db013b8e0f` | 已变更（本轮退修） |
| `docs/implementation/D05/precondition_d04_gate.json` | `8371377b2b2d9cf31ab9e2799d5360f6fe15e6dfd44d6aa805c28a8ee7775613` | 未变 |
| `docs/implementation/runtime/D05_flash_review_dispatch.json` | `6de9b077ba06c9923fd3817992d315df2939de0b2d7b5b4039ebb501fe4684fb` | 未变 |
| `scripts/smoke/doris_model_smoke.py` | `b353109ba0159d01f090f4f9eb8dc36ee5cbd1e3eb36156fddc0fe89b92a468e` | 未变 |
| `warehouse/sql/doris/d05_sample_load.sql` | `3dd8e44b7dfce7fdae9ce0549ede08197aff700bdde7765beb9e2e9a079eee44` | 未变 |
| `warehouse/sql/doris/d05_verify.sql` | `577a2e4422d5b23c3e1f798ea30509cd280ec15d899431615e959f99d4d18220` | 已变更（本轮退修） |
| `warehouse/sql/doris/ddl_commerce_dw.sql` | `c450a8906f4992d3675bb93b319b223bfc23ce1abd2b5eaaea0cd147e9277074` | 未变 |
| `warehouse/sql/doris/show_create_actual.json` | `cbba601d31ae1a62c553415679e0b7bbe0fad141077e1b453b885539c4da6abe` | 未变 |

## 7. 证据与边界

- 原始核验证据包：`C:/Users/Administrator/AppData/Local/Temp/d05_review/r4_bundle.json`（sha256 `8b6e5f9c0f4ea0c9763d04de1416d009cc2af37d68ac3ed3234c72d8299bb2d5`，18600 bytes）
- 核验脚本：C:/Users/Administrator/AppData/Local/Temp/d05_review/r4_hash.py；C:/Users/Administrator/AppData/Local/Temp/d05_review/r4_db.py；C:/Users/Administrator/AppData/Local/Temp/d05_review/r4_verify_sql.py；C:/Users/Administrator/AppData/Local/Temp/d05_review/r4_dict.py
- Doris 访问：只读账户 commerce_app @ 127.0.0.1:9030（deploy/doris/.env.local 取值，密码未打印未落盘）
- 本轮未执行：装载器未重跑（未执行 scripts/smoke/doris_model_smoke.py）；未重做模型测试（仅只读复核交付物一致性与生成器可复现）；未改库/未改 DDL/未改执行产物
- 边界：无（仅 SELECT / SHOW TABLES / SHOW CREATE TABLE / SHOW FRONTENDS / SHOW BACKENDS / DESC；verify.sql 执行前经 SELECT-only 安全闸）；未修改执行产物；未开始下一阶段；仅写 reviews/D05_review.json 与 .md

## 8. 历史

- **round 1 · D05-review-1 · fail** — 7 项阻断（B-01..B-07）；15 项独立复算通过
  - 阻断 B-01, B-02, B-03, B-04, B-05, B-06, B-07；非阻断 N-01, N-02, N-03, N-04, N-05, N-06, N-07；检查 15/26 通过
  - 绑定 execution_report.json sha256 `1c8d0d597a06620764bb7c2549eb873bc11e675e805fd9222d8cb1d1d81cf52e`
  - 本轮为 D05 首轮独立审批，无历史 fail/pass 可继承；7 项阻断待执行者定向退修后由同一独立审查者复审。
- **round 2 · D05-review-2 · fail** — 5 项阻断（B-06/B-07/B-08/B-09/B-10）；上轮 B-01..B-05 与 N-04/N-06 共 7 项闭环；15 项独立复算通过
  - 阻断 B-06, B-07, B-08, B-09, B-10；非阻断 N-01, N-02, N-03, N-05, N-07, N-08, N-09；检查 15/20 通过
  - 闭环：B-01, B-02, B-03, B-04, B-05, N-04, N-06
  - 绑定 execution_report.json sha256 `24bf9f3669e3e6feffe21070b3da9a4be0277850d62f86839b3cc499cad3d63f`
  - 闭环：B-01（三类 DWD 事实齐备，键唯一、关联无扇出）、B-02（六维 total==distinct，TRUNCATE 重建、两轮相等）、B-03（八路关联无扇出，date 用唯一日键 d）、B-04（dim_geo 18 组、样本 0 跨州、假跨州表述已删）、B-05（policy-v2 门禁进入 DWS/ADS，2018-08→mom_pct NULL 原额保留）、N-04（负 late_lag 保留不删，8/8 行留存且与 D04 m13 重算一致）、N-06（空品类真实订单 0046e1d5→UNKNOWN 7.79，LEFT JOIN 守卫 13 行/1828.98）。未闭环：B-06（报告/字典/验证SQL/DDL交付物数值与语义未同步）、B-07（DDL/执行记录/实际表结构三项交付物仍为 round-1）。新增阻断：B-08（review_key 相对已批 DS02/DS03 映射整体 +1）、B-09（品类译名死代码，标签/标志偏离 D04 M11）、B-10（dwd_fact_order_item.source_row_no 全 NULL）。待退修后由同一独立审查者复审；文件 hash 变更后旧结论不自动沿用。
- **round 3 · D05-review-3 · fail** — 1 项阻断（B-06）；上轮 B-07/B-08/B-09/B-10 四项闭环；19 项独立复算通过
  - 阻断 B-06；非阻断 N-03, N-05, N-07, N-08, N-09, N-10, N-11, N-12；检查 19/20 通过
  - 闭环：B-08, B-09, B-10, B-07, B-01, B-02, B-03, B-04, B-05, N-02, N-01, N-04, N-06
  - 绑定 execution_report.json sha256 `0db476e0a2e08f7e9775a78c5b743a25192976751bc36d92ba7ba203df30fbb2`
  - 闭环：B-08（review_key=已批 0 基 ordinal，20/20 行匹配）、B-09（flag 6/2/1，ADS 9 类别与 m11 独立重算逐项相同）、B-10（明细 source_row_no 13 行非空互异）、B-07（DDL/实际表结构重建后与实库逐列 0 差异、执行日志重写、round2 归档标 superseded）；N-01/N-02 闭环，N-04/N-06 复测成立。未闭环：B-06——execution_report.md 与 model_dictionary.md 与归档副本字节相同，仍载旧数值与不存在的 ADS 列 mom_rate 自称 current；d05_verify.sql 期望值 5 处陈旧。需以机器结果重生成两份人读文档与验证 SQL 期望值后，由同一独立审查者复审。
- **round 4 · D05-review-4 · pass** — 无实质阻断；上轮唯一阻断 B-06 闭环（生成器 --check 零漂移 + 对实库行数/字段 0 不符 + 验证 SQL 25/25 与实际吻合 + 旧件归档标 superseded）；13 项检查全过
  - 阻断 无；非阻断 N-03, N-05, N-07, N-10, N-11, N-12, N-13, N-14；检查 13/13 通过
  - 闭环：B-06, N-08, N-09, B-01, B-02, B-03, B-04, B-05, B-07, B-08, B-09, B-10, N-01, N-02, N-04, N-06
  - 绑定 execution_report.json sha256 `a7d8a3246f9f7f3839111ecdb4931577ee193f6f5e4283125021e22a471bc0e3`
  - B-06 闭环：生成器 --check 非破坏实跑 exit 0、三件产物零漂移；生成器输入断言全成立；独立对实库复核字典行数/字段清单 0 不符、live ADS 八列与文档一致且明写无 mom_rate；新 d05_verify.sql 经 SELECT-only 闸后只读实跑 25/25 通过（期望值全部吻合，含 review_key oracle 与明细源追踪两条新断言）；执行报告 counts 与机器结果 0 不符、13 项 deliverables hash/bytes 全部对上；round3 旧件归档三份 sha256 与声称的重生成前字节逐一相符，现役文档旧值仅存于标注『仅作历史/非 current』的段落。N-08/N-09 同轮闭环。模型/脚本/DDL/机器结果 10 项与 review-3 逐字节一致 → B-01..B-05、B-07..B-10、N-01/N-02/N-04/N-06 复用 review-3 已通过证据。残留 8 项非阻断已如实登记。文件 hash 变更后本结论不自动沿用。
