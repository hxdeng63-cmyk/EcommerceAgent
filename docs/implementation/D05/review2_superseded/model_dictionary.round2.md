# D05 模型字典（commerce_dw·小样实测）

> 唯一权威结果：`d05_model_results.json`（单一 current 指针）。Doris=fe/be-4.1.5（D02 锁定）；单 BE replication_num=1（开发配置）。

## ODS（9，全部 DUPLICATE KEY——源重复全行保留）

| 表 | 粒度/键 | 小样行数 | 说明 |
|---|---|---|---|
| ods_orders | order_id | 8 | 原样（含无支付/前导零 zip 客户单） |
| ods_order_items | (order_id, order_item_id) | 13 | 含一单多明细 |
| ods_order_payments | (order_id, payment_sequential) | 11 | 含多支付单 |
| ods_order_reviews | review_key（rk_{sha16}_{ordinal:06d}，DS02 规则） | 10 | 含多评价单；review_id 重复不合并 |
| ods_customers | customer_id | 8 | 含前导零 zip（03149/09195 字符串保留） |
| ods_products | product_id | 10 | 含未译 2 类原名；尺寸缺失 dim 标志 |
| ods_sellers | seller_id | 10 | — |
| ods_geolocation | 无唯一键 | 2698 | **含 274 个完全重复组（源事实保留）** |
| ods_category_translation | product_category_name | 71 | — |

## DWD

- `dwd_fact_order`（order_id）：预聚合 item_amount_sum/freight/payment_sum（DECIMAL(38,8) 未舍入）、行数、**rep_review_score**（代表=answer 非空优先→answer DESC→review_key DESC，V1.0/D04 规则）、has_items/payments/reviews、**quality_flags**（no_payments 等——缺失保留 NULL 不填充）。
- `v_order_logistics`（视图）：actual/estimated 自然日 lag_days（M13/M12/M14 基础）。

## DIM（6）

dim_date（791 日历日；**唯一日键 d 关联**——ym 非键）、dim_category（73：category_pt 主键；71 葡→英 translated=1 + 未译 2 原名 translated=0——不虚构译名）、dim_product（10 行；含 dim_missing_flag）、dim_customer、dim_seller、**dim_geo_zip_state**（(zip,state) 粒度；median 坐标/city 众数；18 组（样本 16 zip、0 跨州——全源 8 跨州事实不适用于小样本）；先规范后关联）。

## 桥（2）

bridge_order_category（order×category，category=英文名/未译原名/UNKNOWN；translated_flag 1/0/-1）、bridge_order_seller（order×seller，金额/行数）。**订单关联数不可跨类别/商家求和**（D04 契约）。

## DWS（物理 _v1 + 稳定视图指针，§7.3）

- `dws_sales_monthly_v1`→视图 `dws_sales_monthly`：revenue DECIMAL(38,8)（未舍入）/orders（分母原值）——客单价由下游计算，不存舍入值。
- `dws_logistics_monthly_v1`→视图 `dws_logistics_monthly`：late_orders/base_orders/late_rate_raw DECIMAL(38,10)（分子分母+原值）。

## ADS（视图）

- `ads_v_category_ranking`：category/amount/share/rnk（含 UNKNOWN 与未译原名；**Σshare=1 按分守恒**）。
- `ads_v_sales_overview`：ym/revenue/orders/avg_order_value/mom_rate（精确上月关联，非 LAG）。

## 小样实测（d05_model_results.json）

7 单（多明细/支付/评价×2、未译品类×2、无支付×1、前导零 zip×2）真实存在订单；12 明细/10 支付/9 评价/geo 2,525 行；**全部 verify match**（行数/金额/无扇出/NULL 保留/重复不吞/占比守恒）；DWS/ADS 由 INSERT SELECT+视图生成并被查询验证。


## round2 三类 DWD（DB 实测 13/11/10）

- dwd_fact_order_item（订单×item；price_valid；source_file/source_row_no/batch_id）
- dwd_fact_payment（订单×payment_sequential；value_valid）
- dwd_fact_review（评价行；**review_key 源 ordinal 不重编**；score_valid）
- dwd_fact_order 增列 late_flag/delivery_duration_days/m13_excluded_reason（真实计数）
- dws_sales_monthly_v1 **UNIQUE KEY(ym)** + coverage_status/comparable/mom_pct/policy_version（不可比→NULL 原额保留）
- 幂等两轮实测：COUNT/DISTINCT/金额逐项相等


## round2 三类 DWD（DB 实测 13/11/10）

- dwd_fact_order_item（订单×item；price_valid；source_file/source_row_no/batch_id）
- dwd_fact_payment（订单×payment_sequential；value_valid）
- dwd_fact_review（评价行；**review_key 源 ordinal 不重编**；score_valid）
- dwd_fact_order 增列 late_flag/delivery_duration_days/m13_excluded_reason（真实计数）
- dws_sales_monthly_v1 **UNIQUE KEY(ym)** + coverage_status/comparable/mom_pct/policy_version
- 幂等两轮实测：COUNT/DISTINCT/金额逐项相等
