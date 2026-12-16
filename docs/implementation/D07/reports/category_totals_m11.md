# 受控经营问答：delivered口径全期品类总数与UNKNOWN金额

- question_key：`category_totals_m11`；intent：`category_share_sum`；model_invoked：`False`（固定模板，无模型参与；调用链：MonthlyAnalyzer.load_registries(doris_client.load_registries) → doris_client.execute_approved(sql_guard.validate_sql→app账户执行) → doris_client.snapshot_versions(before/after)）
- 数据版本：`b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37`；物理库：`commerce_dw_cand_gb1bc516f5a49_r01`；gate：`open`/journal：`released`（查询前后快照一致）
- Schema 注册表：`147213afc352bb84…`；Metrics 注册表：`17ba7a05348a3fa2…`；指标契约 sha：`e869e9d567ffe377…`；解析器：sqlglot 30.37.0
- 使用指标：`m11_category_sales_contribution`

## SQL 与结果

```sql
SELECT COUNT(DISTINCT category) n_categories, ROUND(SUM(amount), 2) total, ROUND(SUM(CASE WHEN category = 'UNKNOWN' THEN amount ELSE 0 END), 2) unknown_amount FROM commerce_dw.ads_v_category_monthly_d07 LIMIT 2
```

| n_categories | total | unknown_amount |
|---|---|---|
| 74 | 13221498.11 | 170726.63 |

## 口径与排除说明

- 逐月/delivered 品类贡献由 D07 自有投影 ads_v_category_monthly_d07 提供（已批 M11 口径：delivered+price_valid 经去重 category 桥，按购买月聚合；UNKNOWN/未译 PT 保留）；该视图映射当前 D06 active 物理库，数据版本变化即 fail-closed 需重新生成映射。
- ads_v_category_ranking 为全期×全状态聚合（合计=DQ03 full 13591643.70）：仅独立诊断指标，不得借用 m11 ID；delivered 全期品类合计=13221498.11（M01 口径）。

> 本报告由固定模板真实执行 Doris 生成；数字以当前 active 数据版本为准；期望值对账见 tests/monthly_analysis（金标源=已批工件，非模板自产）。
