# D07 首批 Schema/Metrics 文档（由实际注册表生成）

- Schema 注册表：`d07-schema-registry-v1`；data_version=`b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37`；捕获物理库=`commerce_dw_cand_gb1bc516f5a49_r01`；捕获时 gate=`open`；
- 指标契约：`config/metrics/commerce_metrics_v1.json` sha256=`e869e9d567ffe377…`（D04-review-5 通过、D06-review 复核一致）；
- 端点政策：5 个当前发布态稳定视图 + 本阶段自有只读投影 ads_v_category_monthly_d07（root 授权唯一新增；delivered 口径 M11）；不含候选物理库/主库基表/探针/历史库

## Schema 条目（实际 live 定义捕获）

| 视图 | 列数 | 定义 sha256（16） | 列 |
|---|---|---|---|
| `commerce_dw.ads_v_category_monthly_d07` | 6 | `0c9dbb78a6509ad2…` | ym:varchar(65533), category:varchar(64), translated_flag:tinyint, amount:decimal(38,8), month_total:decimal(38,8), share:decimal(38,10) |
| `commerce_dw.ads_v_category_ranking` | 4 | `6be584823777abaa…` | category:varchar(64), amount:decimal(38,8), share:decimal(38,10), rnk:bigint |
| `commerce_dw.ads_v_sales_overview` | 8 | `b51c9a51b0c5ebb1…` | ym:varchar(7), revenue:decimal(38,8), orders:int, coverage_status:varchar(32), comparable:tinyint, m10_mom_pct:decimal(38,10), policy_version:varchar(64), avg_order_value:decimal(38,10) |
| `commerce_dw.dws_logistics_monthly` | 4 | `0cd63fe754384931…` | ym:varchar(7), late_orders:int, base_orders:int, late_rate_raw:decimal(38,10) |
| `commerce_dw.dws_sales_monthly` | 7 | `058aa8cecced8522…` | ym:varchar(7), revenue:decimal(38,8), orders:int, coverage_status:varchar(32), comparable:tinyint, mom_pct:decimal(38,10), policy_version:varchar(64) |
| `commerce_dw.v_order_logistics` | 4 | `d747795da4d67ca1…` | order_id:varchar(64), actual_date:date, estimated_date:date, lag_days:int |

## Metrics 条目（原样提取+D07 端点映射）

| metric_id | spec_code | 单位 | 精度 | 端点 | 口径/边界 |
|---|---|---|---|---|---|
| `m01_goods_revenue_delivered_brl` | ch7-M01 | BRL | 存储未舍入；展示 2 位 | `dws_sales_monthly/ads_v_sales_overview` | — |
| `m01_monthly_goods_revenue_delivered_brl` | ch7-M01（月度聚合扩展） | BRL | 存储未舍入；展示 2 位 | `dws_sales_monthly` | — |
| `m02_valid_delivered_orders` | ch7-M02 | orders | 整数 | `dws_sales_monthly` | — |
| `m04_avg_order_value_delivered_brl` | ch7-M04 | BRL/订单 | 展示 2 位 | `ads_v_sales_overview` | — |
| `m10_sales_mom_pct_goods_revenue` | ch7-M10 | 比值（×100=%） | 4 位小数 | `dws_sales_monthly` | — |
| `m11_category_sales_contribution` | ch7-M11 | ratio（×100=%） | 4 位小数 | `ads_v_category_monthly_d07` | 已批 M11 delivered 口径真实投影（delivered 订单+price_valid 明细经去重 category 桥，按购买月聚合；UNKNOWN/未译 PT 保留）；定义=services/sql/d07_category_monthly.sql（D07 自有，root 授权唯一新增） |
| `m13_delivery_late_rate_naturaldays` | ch7-M13 | ratio | 4 位小数；分子分母与排除分列报告 | `dws_logistics_monthly` | — |

## 边界（如实）

- 逐月/delivered 口径品类贡献、C16 源行级防放大核对不在批准端点集可表达范围（见 tests/monthly_analysis X10）。
