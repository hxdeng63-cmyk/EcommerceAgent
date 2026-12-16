# 受控经营问答：订单数为什么和物流视图行数不一样？

- question_key：`grain_orders_vs_logistics_view`；intent：`grain_discipline`；model_invoked：`False`（固定模板，无模型参与；调用链：MonthlyAnalyzer.load_registries(doris_client.load_registries) → doris_client.execute_approved(sql_guard.validate_sql→app账户执行) → doris_client.snapshot_versions(before/after)）
- 数据版本：`b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37`；物理库：`commerce_dw_cand_gb1bc516f5a49_r01`；gate：`open`/journal：`released`（查询前后快照一致）
- Schema 注册表：`147213afc352bb84…`；Metrics 注册表：`17ba7a05348a3fa2…`；指标契约 sha：`e869e9d567ffe377…`；解析器：sqlglot 30.37.0
- 使用指标：`m02_valid_delivered_orders`, `m13_delivery_late_rate_naturaldays`

## SQL 与结果

```sql
SELECT COUNT(*) AS view_rows, COUNT(DISTINCT order_id) AS distinct_orders FROM commerce_dw.v_order_logistics LIMIT 2
```

| view_rows | distinct_orders |
|---|---|
| 96476 | 96476 |

```sql
SELECT ym, revenue, orders, coverage_status, comparable, mom_pct, policy_version FROM commerce_dw.dws_sales_monthly WHERE ym IN ('2018-06', '2018-07') ORDER BY ym LIMIT 10
```

| ym | revenue | orders | coverage_status | comparable | mom_pct | policy_version |
|---|---|---|---|---|---|---|
| 2018-06 | 856077.86000000 | 6099 | full_in_sample | 1 | -0.1242570608 | comparability-policy-v2-conservative-tail |
| 2018-07 | 867953.46000000 | 6159 | full_in_sample | 1 | 0.0138721027 | comparability-policy-v2-conservative-tail |

## 口径与排除说明

- 已交付有效订单数（m02=SUM(dws_sales_monthly.orders)，96478）与 v_order_logistics 行数（有实际+预计送达日期的订单，96476）与 m13 base（delivered+有效明细+双日期，96470）粒度不同：视图各自按其定义过滤，不互相冒充。
- m13 排除 8 单为实际签收日期缺失（order_delivered_customer_date NULL；预计日期缺失 0、时间异常 0）。
- 端点=当前发布态 5 个批准稳定视图 + D07 自有只读投影 ads_v_category_monthly_d07（root 授权唯一新增，delivered 口径 M11）；候选物理库/主库基表/历史库不可见也不可查。

> 本报告由固定模板真实执行 Doris 生成；数字以当前 active 数据版本为准；期望值对账见 tests/monthly_analysis（金标源=已批工件，非模板自产）。
