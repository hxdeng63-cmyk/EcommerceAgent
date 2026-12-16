# 受控经营问答：2018年6月经营概况：金额、订单数、客单价

- question_key：`month_overview_2018_06`；intent：`month_overview`；model_invoked：`False`（固定模板，无模型参与；调用链：MonthlyAnalyzer.load_registries(doris_client.load_registries) → doris_client.execute_approved(sql_guard.validate_sql→app账户执行) → doris_client.snapshot_versions(before/after)）
- 数据版本：`b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37`；物理库：`commerce_dw_cand_gb1bc516f5a49_r01`；gate：`open`/journal：`released`（查询前后快照一致）
- Schema 注册表：`147213afc352bb84…`；Metrics 注册表：`17ba7a05348a3fa2…`；指标契约 sha：`e869e9d567ffe377…`；解析器：sqlglot 30.37.0
- 使用指标：`m01_monthly_goods_revenue_delivered_brl`, `m02_valid_delivered_orders`, `m04_avg_order_value_delivered_brl`, `m10_sales_mom_pct_goods_revenue`

## SQL 与结果

```sql
SELECT o.ym, o.revenue, o.orders, o.coverage_status, o.comparable, o.m10_mom_pct, o.avg_order_value, o.policy_version FROM commerce_dw.ads_v_sales_overview o WHERE o.ym = '2018-06' LIMIT 2
```

| ym | revenue | orders | coverage_status | comparable | m10_mom_pct | avg_order_value | policy_version |
|---|---|---|---|---|---|---|---|
| 2018-06 | 856077.86000000 | 6099 | full_in_sample | 1 | -0.1242570608 | 140.3636432202 | comparability-policy-v2-conservative-tail |

## 口径与排除说明

- 环比口径=comparability-policy-v2-conservative-tail：可比=日历相邻两侧均有 delivered 月行且两侧有效订单≥30 且两侧 coverage_status=full_in_sample（样本量条件非完整性证明）；非可比月金额原样保留、mom_pct=NULL。
- ads_v_sales_overview.avg_order_value=revenue/orders 原始比值（未舍入）；m04 注册展示精度 2 位（137.04），对账 oracle 值 137.041586。
- 端点=当前发布态 5 个批准稳定视图 + D07 自有只读投影 ads_v_category_monthly_d07（root 授权唯一新增，delivered 口径 M11）；候选物理库/主库基表/历史库不可见也不可查。
- 已交付有效订单数（m02=SUM(dws_sales_monthly.orders)，96478）与 v_order_logistics 行数（有实际+预计送达日期的订单，96476）与 m13 base（delivered+有效明细+双日期，96470）粒度不同：视图各自按其定义过滤，不互相冒充。

> 本报告由固定模板真实执行 Doris 生成；数字以当前 active 数据版本为准；期望值对账见 tests/monthly_analysis（金标源=已批工件，非模板自产）。
