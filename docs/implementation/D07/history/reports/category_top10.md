# 受控经营问答：全期品类销售贡献Top10

- question_key：`category_top10`；intent：`category_top`；model_invoked：`False`（固定模板，无模型参与；调用链：MonthlyAnalyzer.load_registries(doris_client.load_registries) → doris_client.execute_approved(sql_guard.validate_sql→app账户执行) → doris_client.snapshot_versions(before/after)）
- 数据版本：`b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37`；物理库：`commerce_dw_cand_gb1bc516f5a49_r01`；gate：`open`/journal：`released`（查询前后快照一致）
- Schema 注册表：`cf74b0a8b3665b3e…`；Metrics 注册表：`5c51082de117f601…`；指标契约 sha：`e869e9d567ffe377…`；解析器：sqlglot 30.37.0
- 使用指标：`m11_category_sales_contribution`

## SQL 与结果

```sql
SELECT category, amount, share, rnk FROM commerce_dw.ads_v_category_ranking ORDER BY rnk LIMIT 10
```

| category | amount | share | rnk |
|---|---|---|---|
| health_beauty | 1258681.34000000 | 0.0926069994 | 1 |
| watches_gifts | 1205005.68000000 | 0.0886578331 | 2 |
| bed_bath_table | 1036988.68000000 | 0.0762960465 | 3 |
| sports_leisure | 988048.97000000 | 0.0726953260 | 4 |
| computers_accessories | 911954.32000000 | 0.0670966911 | 5 |
| furniture_decor | 729762.49000000 | 0.0536919967 | 6 |
| cool_stuff | 635290.85000000 | 0.0467412819 | 7 |
| housewares | 632248.66000000 | 0.0465174539 | 8 |
| auto | 592720.11000000 | 0.0436091559 | 9 |
| garden_tools | 485256.46000000 | 0.0357025589 | 10 |

## 口径与排除说明

- ads_v_category_ranking 为全期聚合（category/amount/share/rnk 无月份维）：逐月品类贡献需未来批准的新 ADS 视图，当前如实列为未支持边界。
- pc_gamer / portateis_cozinha_e_preparadores_de_alimentos 为未翻译葡语原名（保留原名参与统计，不并入 UNKNOWN、不虚构译名）；UNKNOWN 仅含空品类。
- 端点仅当前发布态 5 个批准稳定 ADS/DWS 视图（commerce_dw.*）；候选物理库/主库基表/历史库不可见也不可查。

> 本报告由固定模板真实执行 Doris 生成；数字以当前 active 数据版本为准；期望值对账见 tests/monthly_analysis（金标源=已批工件，非模板自产）。
