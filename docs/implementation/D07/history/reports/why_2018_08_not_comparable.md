# 受控经营问答：2018年8月的环比为什么不可比？金额是多少？

- question_key：`why_2018_08_not_comparable`；intent：`month_pair_compare`；model_invoked：`False`（固定模板，无模型参与；调用链：MonthlyAnalyzer.load_registries(doris_client.load_registries) → doris_client.execute_approved(sql_guard.validate_sql→app账户执行) → doris_client.snapshot_versions(before/after)）
- 数据版本：`b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37`；物理库：`commerce_dw_cand_gb1bc516f5a49_r01`；gate：`open`/journal：`released`（查询前后快照一致）
- Schema 注册表：`cf74b0a8b3665b3e…`；Metrics 注册表：`5c51082de117f601…`；指标契约 sha：`e869e9d567ffe377…`；解析器：sqlglot 30.37.0
- 使用指标：`m01_monthly_goods_revenue_delivered_brl`, `m10_sales_mom_pct_goods_revenue`, `m11_category_sales_contribution`

## SQL 与结果

```sql
SELECT ym, revenue, orders, coverage_status, comparable, mom_pct, policy_version FROM commerce_dw.dws_sales_monthly WHERE ym IN ('2018-07', '2018-08') ORDER BY ym LIMIT 10
```

| ym | revenue | orders | coverage_status | comparable | mom_pct | policy_version |
|---|---|---|---|---|---|---|
| 2018-07 | 867953.46000000 | 6159 | full_in_sample | 1 | 0.0138721027 | comparability-policy-v2-conservative-tail |
| 2018-08 | 838576.64000000 | 6351 | tail_coverage_unverified | 0 | NULL | comparability-policy-v2-conservative-tail |

```sql
SELECT category, amount, share, rnk FROM commerce_dw.ads_v_category_ranking ORDER BY rnk LIMIT 5
```

| category | amount | share | rnk |
|---|---|---|---|
| health_beauty | 1258681.34000000 | 0.0926069994 | 1 |
| watches_gifts | 1205005.68000000 | 0.0886578331 | 2 |
| bed_bath_table | 1036988.68000000 | 0.0762960465 | 3 |
| sports_leisure | 988048.97000000 | 0.0726953260 | 4 |
| computers_accessories | 911954.32000000 | 0.0670966911 | 5 |

## 口径与排除说明

- 环比口径=comparability-policy-v2-conservative-tail：可比=日历相邻两侧均有 delivered 月行且两侧有效订单≥30 且两侧 coverage_status=full_in_sample（样本量条件非完整性证明）；非可比月金额原样保留、mom_pct=NULL。
- ads_v_category_ranking 为全期聚合（category/amount/share/rnk 无月份维）：逐月品类贡献需未来批准的新 ADS 视图，当前如实列为未支持边界。
- 端点仅当前发布态 5 个批准稳定 ADS/DWS 视图（commerce_dw.*）；候选物理库/主库基表/历史库不可见也不可查。
- pc_gamer / portateis_cozinha_e_preparadores_de_alimentos 为未翻译葡语原名（保留原名参与统计，不并入 UNKNOWN、不虚构译名）；UNKNOWN 仅含空品类。

> 本报告由固定模板真实执行 Doris 生成；数字以当前 active 数据版本为准；期望值对账见 tests/monthly_analysis（金标源=已批工件，非模板自产）。
