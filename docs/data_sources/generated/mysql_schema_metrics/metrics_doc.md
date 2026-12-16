# MySQL 临时验证 Schema 与核心指标文档（基线）

> 生成 2026-12-03T00:03:36+08:00；server 8.0.40；db deep_search；状态：MySQL 临时验证已据实文档化，**Doris ODS/DWD/DIM/DWS/ADS 待实施**（设计目标非实库）

## 业务表（实库实测）

| 实体 | 表名 | 精确行数 COUNT(*) | 列数 | DDL |
|---|---|---:|---:|---|
| product_category_name_translation | `olist_category_translation` | 71 | 2 | ddl/olist_category_translation.sql |
| customers | `olist_customers` | 99441 | 5 | ddl/olist_customers.sql |
| order_items | `olist_order_items` | 112650 | 7 | ddl/olist_order_items.sql |
| order_payments | `olist_order_payments` | 103886 | 5 | ddl/olist_order_payments.sql |
| order_reviews | `olist_order_reviews` | 99224 | 7 | ddl/olist_order_reviews.sql |
| orders | `olist_orders` | 99441 | 8 | ddl/olist_orders.sql |
| products | `olist_products` | 32951 | 9 | ddl/olist_products.sql |
| sellers | `olist_sellers` | 3095 | 4 | ddl/olist_sellers.sql |

- 临时/备份表（排除在业务口径外）：demo_orders_backup
- 其他表：—
- geolocation：缺失：geolocation 未建表（源 CSV big_data/olist_geolocation_dataset.csv 存在但未导入）

外键：实库实际声明的外键见 validation_report.tables[t].foreign_keys_declared；orders↔items 等业务关系为基于键名/数值的推断关系（未声明 FK），文档不混淆二者。

## 核心指标注册表（只读 SQL 实测）

### M01_delivered_orders — 交付订单数
- 粒度：订单；过滤：order_status='delivered'
- 分子：COUNT(*)；分母：—；单位：orders
- 实测：[{"delivered_orders": 96478}]
- 对账：一致 ✓（SELECT COUNT(order_id) AS delivered_orders FROM `olist_order…）
- 局限：无日期缺失问题；状态枚举以实库为准

### M02_revenue_items_delivered_brl — 商品金额（BRL 不含运费）
- 粒度：订单明细聚合→订单；过滤：order_status='delivered'；金额取 items.price（不含 freight_value）
- 分子：SUM(oi.price)；分母：—；单位：BRL
- 实测：[{"revenue_brl_ex_freight": "13221498.11"}]
- 对账：一致 ✓（SELECT SUM(t.rev) AS revenue_brl_ex_freight FROM (SELECT o.o…）
- 局限：无 items 的 delivered 订单不计入金额（无明细行）

### M03_avg_ticket_delivered — 客单价（BRL 不含运费）
- 粒度：订单；过滤：同 M02
- 分子：SUM(oi.price)/COUNT(DISTINCT order_id)；分母：—；单位：BRL
- 实测：[{"avg_ticket_brl_ex_freight": "137.041586"}]
- 局限：无 items 订单不在分母

### M04_monthly_revenue_delivered — 月度销售（BRL 不含运费）
- 粒度：订单×月；过滤：order_status='delivered'
- 分子：SUM(oi.price) 按月；分母：—；单位：BRL/月
- 实测：[{"ym": "2016-09", "revenue_brl_ex_freight": "134.97", "delivered_orders": 1, "item_rows": "3"}, {"ym": "2016-10", "revenue_brl_ex_freight": "40325.11", "delivered_orders": 265, "item_rows": "313"}, {
- 局限：空月份（无销售）不产出行，属排除并已声明

### M05_delivery_late_rate_naturaldays — 配送超时率（自然日）
- 粒度：订单；过滤：order_status='delivered' AND 两日期均非空
- 分子：DATE(实际送达)>DATE(预计送达) 的订单数；分母：两日期均非空的 delivered 订单数；单位：ratio
- 实测：[{"late_orders": "6534", "base_orders": "96470", "late_rate": "0.0677"}]
- 对账：一致 ✓（SELECT SUM(DATE(o.order_delivered_customer_date) > DATE(o.or…）
- 局限：时分秒差异被 DATE() 忽略，属口径定义

### M06a_reviews_full_record — 全记录评分（评价行粒度）
- 粒度：评价行；过滤：review_score BETWEEN 1 AND 5
- 分子：AVG(review_score)；分母：—；单位：score 1..5
- 实测：[{"avg_score_all_records": "4.0864", "review_rows": 99224, "distinct_orders_with_reviews": 98673}]
- 局限：与代表口径数值不同，二者不可混用

### M06b_reviews_representative_per_order — 代表订单评分（订单粒度）
- 粒度：订单；过滤：review_score BETWEEN 1 AND 5
- 分子：AVG(代表评分)；代表=每 order_id 取 review_answer_timestamp 最新，并列取 review_id 最大（确定性规则）；分母：—；单位：score 1..5
- 实测：[{"avg_score_representative": "4.0864", "orders_with_representative_review": 98673}]
- 对账：一致 ✓（SELECT COUNT(DISTINCT order_id) AS distinct_orders_with_revi…）
- 局限：并列规则确定性已声明；不代表全记录口径

## 未实施/不可得

- Doris 分层（ODS/DWD/DIM/DWS/ADS）设计目标表名未建：ods_/dwd_/dim_/dws_/ads_ 前缀目标仅列于此作为设计参照
- 成本/库存/曝光点击/退款明细等字段实库不存在，相关指标不编造
- 本注册表非 Agent 执行接入证明，非 Doris 语义层
