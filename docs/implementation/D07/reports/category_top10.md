# 受控经营问答：全期品类销售贡献Top10

- question_key：`category_top10`；intent：`category_top`；model_invoked：`False`（固定模板，无模型参与；调用链：MonthlyAnalyzer.load_registries(doris_client.load_registries) → doris_client.execute_approved(sql_guard.validate_sql→app账户执行) → doris_client.snapshot_versions(before/after)）
- 数据版本：`b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37`；物理库：`commerce_dw_cand_gb1bc516f5a49_r01`；gate：`open`/journal：`released`（查询前后快照一致）
- Schema 注册表：`147213afc352bb84…`；Metrics 注册表：`17ba7a05348a3fa2…`；指标契约 sha：`e869e9d567ffe377…`；解析器：sqlglot 30.37.0
- 使用指标：`m11_category_sales_contribution`

## SQL 与结果

```sql
SELECT category, MAX(translated_flag) flag, SUM(amount) amount, SUM(amount) / SUM(SUM(amount)) OVER () AS share FROM commerce_dw.ads_v_category_monthly_d07 GROUP BY category ORDER BY amount DESC LIMIT 10
```

| category | flag | amount | share |
|---|---|---|---|
| health_beauty | 1 | 1233131.72000000 | 0.0932671706 |
| watches_gifts | 1 | 1166176.98000000 | 0.0882030894 |
| bed_bath_table | 1 | 1023434.76000000 | 0.0774068680 |
| sports_leisure | 1 | 954852.55000000 | 0.0722196941 |
| computers_accessories | 1 | 888724.61000000 | 0.0672181474 |
| furniture_decor | 1 | 711927.69000000 | 0.0538462195 |
| housewares | 1 | 615628.69000000 | 0.0465627030 |
| cool_stuff | 1 | 610204.10000000 | 0.0461524174 |
| auto | 1 | 578966.65000000 | 0.0437897918 |
| toys | 1 | 471286.48000000 | 0.0356454674 |

## 口径与排除说明

- 逐月/delivered 品类贡献由 D07 自有投影 ads_v_category_monthly_d07 提供（已批 M11 口径：delivered+price_valid 经去重 category 桥，按购买月聚合；UNKNOWN/未译 PT 保留）；该视图映射当前 D06 active 物理库，数据版本变化即 fail-closed 需重新生成映射。
- pc_gamer / portateis_cozinha_e_preparadores_de_alimentos 为未翻译葡语原名（translated_flag=0，保留原名参与统计，不并入 UNKNOWN、不虚构译名）；UNKNOWN flag=-1 仅含空品类。
- 端点=当前发布态 5 个批准稳定视图 + D07 自有只读投影 ads_v_category_monthly_d07（root 授权唯一新增，delivered 口径 M11）；候选物理库/主库基表/历史库不可见也不可查。
- ads_v_category_ranking 为全期×全状态聚合（合计=DQ03 full 13591643.70）：仅独立诊断指标，不得借用 m11 ID；delivered 全期品类合计=13221498.11（M01 口径）。

> 本报告由固定模板真实执行 Doris 生成；数字以当前 active 数据版本为准；期望值对账见 tests/monthly_analysis（金标源=已批工件，非模板自产）。
