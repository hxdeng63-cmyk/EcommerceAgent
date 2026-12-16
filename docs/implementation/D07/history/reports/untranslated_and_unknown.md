# 受控经营问答：未翻译品类和UNKNOWN怎么处理？

- question_key：`untranslated_and_unknown`；intent：`category_named`；model_invoked：`False`（固定模板，无模型参与；调用链：MonthlyAnalyzer.load_registries(doris_client.load_registries) → doris_client.execute_approved(sql_guard.validate_sql→app账户执行) → doris_client.snapshot_versions(before/after)）
- 数据版本：`b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37`；物理库：`commerce_dw_cand_gb1bc516f5a49_r01`；gate：`open`/journal：`released`（查询前后快照一致）
- Schema 注册表：`cf74b0a8b3665b3e…`；Metrics 注册表：`5c51082de117f601…`；指标契约 sha：`e869e9d567ffe377…`；解析器：sqlglot 30.37.0
- 使用指标：`m11_category_sales_contribution`

## SQL 与结果

```sql
SELECT category, amount, share FROM commerce_dw.ads_v_category_ranking WHERE category IN ('pc_gamer', 'portateis_cozinha_e_preparadores_de_alimentos', 'UNKNOWN') ORDER BY amount DESC LIMIT 10
```

| category | amount | share |
|---|---|---|
| UNKNOWN | 179535.28000000 | 0.0132092397 |
| portateis_cozinha_e_preparadores_de_alimentos | 3968.53000000 | 0.0002919830 |
| pc_gamer | 1545.95000000 | 0.0001137426 |

## 口径与排除说明

- pc_gamer / portateis_cozinha_e_preparadores_de_alimentos 为未翻译葡语原名（保留原名参与统计，不并入 UNKNOWN、不虚构译名）；UNKNOWN 仅含空品类。
- ads_v_category_ranking 为全期聚合（category/amount/share/rnk 无月份维）：逐月品类贡献需未来批准的新 ADS 视图，当前如实列为未支持边界。

> 本报告由固定模板真实执行 Doris 生成；数字以当前 active 数据版本为准；期望值对账见 tests/monthly_analysis（金标源=已批工件，非模板自产）。
