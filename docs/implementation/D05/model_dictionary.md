# D05 模型字典（commerce_dw·小样实测）

> 唯一权威数据：`docs/implementation/D05/d05_model_results.json`（generated_at 2026-12-03T19:01:24+08:00；rounds[-1]=装载第 2 轮，与第 1 轮 counts/金额/维度唯一性逐项相等）。
> Schema 来源：`warehouse/sql/doris/show_create_actual.json`（实库导出，与实库逐列 0 差异；23 基表 + 5 视图 = 28 个 D05 对象，另 6 张 D02 探针表单列排除、不属本阶段交付）。
> 本文件由 `scripts/docs/generate_d05_model_docs.py` 从上述机器工件生成——勿手改；复查命令：`python -X utf8 scripts/docs/generate_d05_model_docs.py --check`。
> 版本分列（N-10）：产品版本=Apache Doris fe/be **4.1.5**（`doris-4.1.5-release-917b20be838`，SHOW FRONTENDS/BACKENDS 实测，D02 锁定）；`SELECT VERSION()`=5.7.99 仅为 MySQL 协议兼容串（show_create_actual.json 的 doris_version 字段即此来源），**不是** Doris 产品版本。单 BE replication_num=1（开发配置，非生产承诺）。

## 计数总表（counts_db_actual = counts_expected 独立推导，逐项相等；装载两轮幂等）

| 层 | 表 | 小样行数 |
|---|---|---|
| ODS | `ods_orders` | 8 |
| ODS | `ods_order_items` | 13 |
| ODS | `ods_order_payments` | 11 |
| ODS | `ods_order_reviews` | 10 |
| ODS | `ods_customers` | 8 |
| ODS | `ods_products` | 10 |
| ODS | `ods_sellers` | 10 |
| ODS | `ods_geolocation` | 2698 |
| ODS | `ods_category_translation` | 71 |
| DIM | `dim_date` | 791 |
| DIM | `dim_category` | 73 |
| DIM | `dim_product` | 10 |
| DIM | `dim_customer` | 8 |
| DIM | `dim_seller` | 10 |
| DIM | `dim_geo_zip_state` | 18 |
| DWD | `dwd_fact_order` | 8 |
| DWD | `dwd_fact_order_item` | 13 |
| DWD | `dwd_fact_payment` | 11 |
| DWD | `dwd_fact_review` | 10 |
| 桥 | `bridge_order_category` | 9 |
| 桥 | `bridge_order_seller` | 10 |
| DWS | `dws_sales_monthly_v1` | 7 |
| DWS | `dws_logistics_monthly_v1` | 7 |

## 六维键唯一（total == distinct）

| 维度表 | 键 | distinct/total |
|---|---|---|
| `dim_date` | d | 791/791 |
| `dim_category` | category_pt | 73/73 |
| `dim_product` | product_id | 10/10 |
| `dim_customer` | customer_id | 8/8 |
| `dim_seller` | seller_id | 10/10 |
| `dim_geo_zip_state` | (zip_prefix, state) | 18/18 |

## ODS（9 张，全部 DUPLICATE KEY——源重复全行保留）

| 表 | 键模型 | 实际字段 | 小样行数 | 说明 |
|---|---|---|---|---|
| `ods_orders` | DUPLICATE KEY(order_id) | order_id, customer_id, order_status, order_purchase_timestamp, order_approved_at, order_delivered_carrier_date, order_delivered_customer_date, order_estimated_delivery_date | 8 | — |
| `ods_order_items` | DUPLICATE KEY(order_id, order_item_id) | order_id, order_item_id, product_id, seller_id, shipping_limit_date, price, freight_value | 13 | 13 明细 / 8 单（含一单多明细） |
| `ods_order_payments` | DUPLICATE KEY(order_id, payment_sequential) | order_id, payment_sequential, payment_type, payment_installments, payment_value | 11 | 11 支付行 / 8 单（行数>订单数 ⇒ 含一单多支付） |
| `ods_order_reviews` | DUPLICATE KEY(review_key) | review_key, review_id, order_id, review_score, review_comment_title, review_comment_message, review_creation_date, review_answer_timestamp | 10 | review_key=已批 0 基 ordinal（rk_{sha16}_{ordinal:06d}，DS02 规则）；review_id 重复组 0（不合并） |
| `ods_customers` | DUPLICATE KEY(customer_id) | customer_id, customer_unique_id, customer_zip_code_prefix, customer_city, customer_state | 8 | — |
| `ods_products` | DUPLICATE KEY(product_id) | product_id, product_category_name, product_name_lenght, product_description_lenght, product_photos_qty, product_weight_g, product_length_cm, product_height_cm, product_width_cm | 10 | 含空品类（dim_missing_flag 标志；空品类订单经 UNKNOWN 归集） |
| `ods_sellers` | DUPLICATE KEY(seller_id) | seller_id, seller_zip_code_prefix, seller_city, seller_state | 10 | — |
| `ods_geolocation` | DUPLICATE KEY(geolocation_zip_code_prefix) | geolocation_zip_code_prefix, geolocation_lat, geolocation_lng, geolocation_city, geolocation_state | 2698 | 源重复全保留：2698 行 / 301 个完全重复组 |
| `ods_category_translation` | DUPLICATE KEY(product_category_name) | product_category_name, product_category_name_english | 71 | 葡→英译名源 71 行 |

## DIM（6 张）

| 表 | 键模型 | 实际字段 | 小样行数 | 说明 |
|---|---|---|---|---|
| `dim_date` | DUPLICATE KEY(d) | d, ym, month_start | 791 | 唯一日键 d 关联（ym 非键） |
| `dim_category` | DUPLICATE KEY(category_pt) | category_pt, category_name, translated | 73 | category_pt 主键；translated=1 共 71（=ods 译名行）、translated=0 共 2（未译保留原名，不虚构译名） |
| `dim_product` | DUPLICATE KEY(product_id) | product_id, product_category_name, dim_missing_flag | 10 | 含空品类 dim_missing_flag 标志 |
| `dim_customer` | DUPLICATE KEY(customer_id) | customer_id, customer_unique_id, customer_zip_code_prefix, customer_city, customer_state | 8 | — |
| `dim_seller` | DUPLICATE KEY(seller_id) | seller_id, seller_zip_code_prefix, seller_city, seller_state | 10 | — |
| `dim_geo_zip_state` | DUPLICATE KEY(zip_prefix, state) | zip_prefix, state, lat_median, lng_median, city_mode, source_rows | 18 | (zip_prefix,state) 粒度；18=18 distinct zip；样本跨州 zip=0；源 2698 行/301 重复组全保留；先规范后关联 |

## DWD（4 类事实，键唯一、与订单关联无扇出）

| 表 | 键模型 | 实际字段 | 小样行数 | 说明 |
|---|---|---|---|---|
| `dwd_fact_order` | DUPLICATE KEY(order_id) | order_id, customer_id, order_status, order_purchase_timestamp, order_delivered_customer_date, order_estimated_delivery_date, item_amount_sum, freight_amount_sum, payment_amount_sum, item_rows, payment_rows, review_rows, rep_review_score, has_items, has_payments, has_reviews, quality_flags, late_flag, delivery_duration_days, m13_excluded_reason | 8 | 订单粒度预聚合（item/freight/payment SUM DECIMAL(38,8) 未舍入）+ rep_review_score（answer 非空优先→answer DESC→review_key DESC）+ has_* / quality_flags（缺失保留 NULL 不填充）+ late_flag / delivery_duration_days / m13_excluded_reason |
| `dwd_fact_order_item` | DUPLICATE KEY(order_id, order_item_id) | order_id, order_item_id, product_id, seller_id, shipping_limit_date, price, freight_value, price_valid, source_file, source_row_no, batch_id | 13 | 明细行粒度；source_file/source_row_no/batch_id NOT NULL 源追踪 |
| `dwd_fact_payment` | DUPLICATE KEY(order_id, payment_sequential) | order_id, payment_sequential, payment_type, payment_installments, payment_value, payment_value_valid, source_file, source_row_no, batch_id | 11 | 支付行粒度（order_id,payment_sequential）+ 源追踪列 |
| `dwd_fact_review` | DUPLICATE KEY(review_key) | review_key, review_id, order_id, review_score, review_comment_title, review_comment_message, review_creation_date, review_answer_timestamp, score_valid, source_file, source_row_no, batch_id | 10 | 评价行粒度；review_key=已批 0 基 source_ordinal（不重编）+ 源追踪列 |

## 桥接（2 张）

| 表 | 键模型 | 实际字段 | 小样行数 | 说明 |
|---|---|---|---|---|
| `bridge_order_category` | DUPLICATE KEY(order_id, category) | order_id, category, translated_flag, item_amount, item_rows | 9 | category=英文名/未译原名/UNKNOWN；translated_flag 1=译名 / 0=未译原名 / -1=空品类→UNKNOWN |
| `bridge_order_seller` | DUPLICATE KEY(order_id, seller_id) | order_id, seller_id, item_amount, item_rows | 10 | 订单×商家 金额/行数 |

**订单关联数不可跨类别/商家求和**（D04 契约；金额可加）。

## DWS（物理 _v1 + 稳定视图指针，V1.0 §7.3 未舍入原则）

| 表 | 键模型 | 实际字段 | 小样行数 | 说明 |
|---|---|---|---|---|
| `dws_sales_monthly_v1` | UNIQUE KEY(ym) | ym, revenue, orders, coverage_status, comparable, mom_pct, policy_version | 7 | revenue 未舍入 + orders（AOV 分母原值）+ policy-v2 门禁四字段；视图 `dws_sales_monthly` 指向它 |
| `dws_logistics_monthly_v1` | DUPLICATE KEY(ym) | ym, late_orders, base_orders, late_rate_raw | 7 | late_orders/base_orders/late_rate_raw DECIMAL(38,10)（分子分母+原值保留）；视图 `dws_logistics_monthly` 指向它 |

- dws_sales_monthly_v1 现载 7 个月：2016-09, 2017-09, 2017-10, 2018-01, 2018-02, 2018-07, 2018-08。
- M10 policy-v2（`comparability-policy-v2-conservative-tail`）：2018-08 = tail_coverage_unverified → comparable=0、mom_pct=NULL、原额 83.90000000 保留；样本各月 delivered 订单 1-2 < 阈值 30 ⇒ 全部不可比、mom_pct 全 NULL（保守，符合已批策略；D06 全量自然解除）。

## ADS（视图，非物化）

- `ads_v_category_ranking`：category, amount, share, rnk；现载 9 类别、Σshare=0.9999999996（按分守恒）。
- `ads_v_sales_overview`：ym, revenue, orders, coverage_status, comparable, m10_mom_pct, policy_version, avg_order_value —— **无 mom_rate 列**（round2 旧字典笔误，已归档 superseded）。
- UNKNOWN 仅空品类（本轮真实空品类订单在样：UNKNOWN，7.79000000 BRL，rnk 9）；未译 2 类保留原名、不并入 UNKNOWN（policy-b）。

## 机器断言（rounds[-1].verify，全部通过）

- 扇出 items_product：13/13
- 扇出 items_seller：13/13
- 扇出 items_category_via_product：12/12（非空品类行数 12（独立源推导）；空品类行 1 行不经 dim_category（UNKNOWN 经 bridge_order_category 覆盖）——dim_cat join 少 1 行非扇出）
- 扇出 order_customer：8/8
- 扇出 order_date_unique_day_key：8/8
- 扇出 order_geo_zip_state：8/8
- 扇出 payment_order：11/11
- 扇出 review_order：10/10
- review_key oracle：dwd 10 行 / ods 10 行全匹配已批 0 基 map（mismatch 0；map 边界 ordinal 0 在案）。规则：review_key=已批 0 基 source_ordinal（review_key_source_map.jsonl oracle）。
- 明细源追踪：13 行 source_row_no 非空且互异、与源位置全匹配（source_file=big_data/olist_order_items_dataset.csv，batch_id=d05_sample_round）。
- LEFT JOIN 全体明细守卫：13 行全保留、Σprice=1828.98000000 与源精确一致；UNKNOWN 仅空品类；未译原名 2 类保留。LEFT JOIN 全行保留；未译原名保留；UNKNOWN 仅空品类（policy-b）。
- 源重复不吞：geo 301 重复组全保留、review_id 重复组 0。Duplicate Key 全行保留；静默合并=0（表模型不掩盖源重复）。
- M13 排除真实计数：missing_date=0 / time_anomaly=0、late=1 / base=8。N-04 已批口径：delivery_duration_days=actual−purchase（负=异常标记）；late_lag=actual−estimated（负=合法提前，保留不排除不删除）。
- N-05：源 answer NULL=0（D04 实测）——本样本未覆盖该防御分支，仅保留规则
- UNKNOWN 语义：UNKNOWN 仅空品类（本轮真实空品类订单在样）；未译 2 类保留原名（policy b）

## 归档（仅历史，非 current）

- round2 旧字典与旧报告：`review2_superseded/`；round3 退修前现役副本（与 round2 字节相同，即 B-06 缺陷本体）：`review3_superseded/`（含 superseded_marker.json，sha/bytes 在案）。
- 旧值（274/16 组/mom_rate/13/10/9/7 单等）仅存在于上述归档与其 marker，不再出现于任何 current 文档。
