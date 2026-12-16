# D05 执行报告（round 4）— D05-review-3（B-06）定点退修：人读文档机器重生成

> 状态：`ready_for_review`（停等同一独立审查者复审；不自批、不自行派审、不启动 D06）。
> 本轮范围：B-06 纯文档订正：execution_report.md 与 model_dictionary.md 由 scripts/docs/generate_d05_model_docs.py 从 d05_model_results.json（counts_db_actual/verify）+ show_create_actual.json（实际 Schema）机器重生成（round3 退修前旧件归档 review3_superseded/ 并标 superseded，sha/bytes 在案）；d05_verify.sql 仅同步期望值注释并追加 round3 两条断言（review_key oracle、item 源追踪），业务 SQL 零改动；字典去重（N-08）与版本分列标注（N-10，仅限本文档；DDL/导出/执行日志三件不在所有权内）。模型/装载/DDL/库零改动、零重跑
> 模型字面命令：`python -X utf8 scripts/smoke/doris_model_smoke.py（真实字面命令；两轮幂等；认证仅从 deploy/doris/.env.local 读取，不入 argv/产物）`
> 文档字面命令：`python -X utf8 scripts/docs/generate_d05_model_docs.py`（生成）与 `python -X utf8 scripts/docs/generate_d05_model_docs.py --check`（复查零差异）。**本轮零模型重跑、零 DDL/库改动。**

## 机器事实（rounds[-1] = 装载第 2 轮；两轮幂等逐项相等）

- 小样计数：订单 8 / 明细 13 / 支付 11 / 评价 10；geo 2698 行 / 译名 71；桥 9/10；DWS 销售 7 / 物流 7。
- 六维 total==distinct：791/73/10/8/10/18（d / category_pt / product_id / customer_id / seller_id / (zip_prefix,state)）；dim_geo 18 组、样本跨州 zip 0；源重复保留：geo 301 完全重复组、review_id 重复组 0。
- review_key=已批 0 基 source_ordinal（oracle：dwd 10 行、ods 10 行对已批 map 全匹配、mismatch 0）。
- 明细源追踪：13 行 source_row_no 非空且互异、与源位置全匹配（source_file=big_data/olist_order_items_dataset.csv，batch_id=d05_sample_round）。
- 金额守恒：m01 按分复核 1828.98 = dwd 明细合计；LEFT JOIN 守卫 13 行全保留、Σprice=1828.98000000 精确一致；UNKNOWN 仅空品类（7.79000000 BRL，rnk 9）；未译 2 类保留原名（translated_flag 1/0/-1）。
- M13 排除真实计数：missing_date=0 / time_anomaly=0、late=1 / base=8；late_lag=actual−estimated 负=合法提前（保留不排除）；delivery_duration_days=actual−purchase 负=异常标记（N-04 已批口径，未改）。
- M10 policy-v2（`comparability-policy-v2-conservative-tail`）：2018-08=tail_coverage_unverified → comparable=0、m10_mom_pct=NULL、原额 83.90000000 保留；样本各月 delivered 1-2 单 < 阈值 30 ⇒ mom_pct 全 NULL（保守；D06 全量自然解除）。
- ADS 实际字段（ads_v_sales_overview）：ym, revenue, orders, coverage_status, comparable, m10_mom_pct, policy_version, avg_order_value —— **无 mom_rate 列**（round2 旧字典笔误，已归档 superseded）。
- ads_v_category_ranking：9 类别、Σshare=0.9999999996（按分守恒）。

## B-06 修复对照（左列旧值均已归档，仅作历史）

| 项 | 旧值（已归档 review3_superseded/，仅历史） | 现值（机器工件） |
|---|---|---|
| 六维行数 | 791/73/9/7/9/16 | 791/73/10/8/10/18 |
| geo 分组 | 16 组 (zip,state)、重复组 274 | 18 组、重复组 301 |
| 三类 DWD（item/payment/review） | 13/10/9 | 13/11/10 |
| 小样叙述 | 7 单/12 明细/10 支付/9 评价/geo 2,525 | 8/13/11/10/2,698 |
| ADS 字段 | 含不存在的 mom_rate | ym, revenue, orders, coverage_status, comparable, m10_mom_pct, policy_version, avg_order_value |
| 文件状态 | 现役文件=round2 归档副本（字节相同） | 由生成器重生成；旧件归档并标 superseded |

## 审批边界

- 本报告为**执行自测 + 机器工件核对**；等待同一独立审查者复审；未自行派审、未修改 reviews、未启动 D06。
- 本轮（文档订正）未执行：重跑装载/清空/重建/全量测试；修改 d05_model_results.json、装载脚本、DDL/实际结构工件、数据库、deploy 配置、DS02/D03/D04、reviews、全局 HANDOFF/catalog。

## 边界

仅 D02 建立的 Doris 目标与 commerce_dw/staging 命名空间操作；未动根 Compose/RAGFlow/Dify/MySQL；未开始 D06；reviews/全局文档未动；凭据零打印零落盘

> 交付与归档的 hash/bytes 证据见 `execution_report.json` 的 `deliverables_files` 与 `doc_regen_b06_round4` 段（本 MD 不载 hash，避免自引用循环）。
