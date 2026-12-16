# 受控经营问答：2016年10月到11月的环比

- question_key：`missing_month_2016_11_mom`；intent：`month_pair_compare`；model_invoked：`False`（固定模板，无模型参与；调用链：MonthlyAnalyzer.load_registries(doris_client.load_registries) → doris_client.execute_approved(sql_guard.validate_sql→app账户执行) → doris_client.snapshot_versions(before/after)）
- 数据版本：`b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37`；物理库：`commerce_dw_cand_gb1bc516f5a49_r01`；gate：`open`/journal：`released`（查询前后快照一致）
- Schema 注册表：`147213afc352bb84…`；Metrics 注册表：`17ba7a05348a3fa2…`；指标契约 sha：`e869e9d567ffe377…`；解析器：sqlglot 30.37.0
- 使用指标：`m01_monthly_goods_revenue_delivered_brl`, `m10_sales_mom_pct_goods_revenue`, `m11_category_sales_contribution`

## SQL 与结果

```sql
SELECT ym, revenue, orders, coverage_status, comparable, mom_pct, policy_version FROM commerce_dw.dws_sales_monthly WHERE ym IN ('2016-10', '2016-11') ORDER BY ym LIMIT 10
```

| ym | revenue | orders | coverage_status | comparable | mom_pct | policy_version |
|---|---|---|---|---|---|---|
| 2016-10 | 40325.11000000 | 265 | tail_coverage_unverified | 0 | NULL | comparability-policy-v2-conservative-tail |

```sql
SELECT category, translated_flag, amount, month_total, share FROM commerce_dw.ads_v_category_monthly_d07 WHERE ym = '2016-10' ORDER BY amount DESC LIMIT 100
```

| category | translated_flag | amount | month_total | share |
|---|---|---|---|---|
| furniture_decor | 1 | 5690.52000000 | 40325.11000000 | 0.1411160440 |
| perfumery | 1 | 4829.10000000 | 40325.11000000 | 0.1197541680 |
| toys | 1 | 4106.50000000 | 40325.11000000 | 0.1018348121 |
| consoles_games | 1 | 3619.36000000 | 40325.11000000 | 0.0897544978 |
| health_beauty | 1 | 3439.25000000 | 40325.11000000 | 0.0852880500 |
| watches_gifts | 1 | 2711.07000000 | 40325.11000000 | 0.0672303187 |
| sports_leisure | 1 | 2012.15000000 | 40325.11000000 | 0.0498981899 |
| baby | 1 | 1371.17000000 | 40325.11000000 | 0.0340028830 |
| garden_tools | 1 | 1359.88000000 | 40325.11000000 | 0.0337229086 |
| air_conditioning | 1 | 1349.29000000 | 40325.11000000 | 0.0334602931 |
| office_furniture | 1 | 1300.88000000 | 40325.11000000 | 0.0322598004 |
| housewares | 1 | 1287.07000000 | 40325.11000000 | 0.0319173338 |
| auto | 1 | 1128.26000000 | 40325.11000000 | 0.0279790929 |
| cool_stuff | 1 | 1046.10000000 | 40325.11000000 | 0.0259416527 |
| market_place | 1 | 915.29000000 | 40325.11000000 | 0.0226977682 |
| fixed_telephony | 1 | 704.88000000 | 40325.11000000 | 0.0174799275 |
| pet_shop | 1 | 689.68000000 | 40325.11000000 | 0.0171029911 |
| computers_accessories | 1 | 669.02000000 | 40325.11000000 | 0.0165906553 |
| bed_bath_table | 1 | 478.99000000 | 40325.11000000 | 0.0118782069 |
| fashion_bags_accessories | 1 | 373.30000000 | 40325.11000000 | 0.0092572593 |
| industry_commerce_and_business | 1 | 359.60000000 | 40325.11000000 | 0.0089175206 |
| telephony | 1 | 228.29000000 | 40325.11000000 | 0.0056612368 |
| audio | 1 | 156.99000000 | 40325.11000000 | 0.0038931077 |
| diapers_and_hygiene | 1 | 134.90000000 | 40325.11000000 | 0.0033453101 |
| electronics | 1 | 107.99000000 | 40325.11000000 | 0.0026779840 |
| food | 1 | 79.90000000 | 40325.11000000 | 0.0019813957 |
| UNKNOWN | -1 | 65.89000000 | 40325.11000000 | 0.0016339695 |
| fashio_female_clothing | 1 | 54.90000000 | 40325.11000000 | 0.0013614345 |
| fashion_shoes | 1 | 29.99000000 | 40325.11000000 | 0.0007437053 |
| fashion_male_clothing | 1 | 24.90000000 | 40325.11000000 | 0.0006174812 |

```sql
SELECT category, translated_flag, amount, month_total, share FROM commerce_dw.ads_v_category_monthly_d07 WHERE ym = '2016-11' ORDER BY amount DESC LIMIT 100
```

| category | translated_flag | amount | month_total | share |
|---|---|---|---|---|

### 品类占比变化 Δshare（百分点；display-only，由两月查询结果计算）

| category | Δshare_pp |
|---|---|
| furniture_decor | -14.1116 |
| perfumery | -11.9754 |
| toys | -10.1835 |
| consoles_games | -8.9754 |
| health_beauty | -8.5288 |
| watches_gifts | -6.7230 |
| sports_leisure | -4.9898 |
| baby | -3.4003 |
| garden_tools | -3.3723 |
| air_conditioning | -3.3460 |

## 口径与排除说明

- 环比口径=comparability-policy-v2-conservative-tail：可比=日历相邻两侧均有 delivered 月行且两侧有效订单≥30 且两侧 coverage_status=full_in_sample（样本量条件非完整性证明）；非可比月金额原样保留、mom_pct=NULL。
- 逐月/delivered 品类贡献由 D07 自有投影 ads_v_category_monthly_d07 提供（已批 M11 口径：delivered+price_valid 经去重 category 桥，按购买月聚合；UNKNOWN/未译 PT 保留）；该视图映射当前 D06 active 物理库，数据版本变化即 fail-closed 需重新生成映射。
- 端点=当前发布态 5 个批准稳定视图 + D07 自有只读投影 ads_v_category_monthly_d07（root 授权唯一新增，delivered 口径 M11）；候选物理库/主库基表/历史库不可见也不可查。
- pc_gamer / portateis_cozinha_e_preparadores_de_alimentos 为未翻译葡语原名（translated_flag=0，保留原名参与统计，不并入 UNKNOWN、不虚构译名）；UNKNOWN flag=-1 仅含空品类。
- ads_v_category_ranking 为全期×全状态聚合（合计=DQ03 full 13591643.70）：仅独立诊断指标，不得借用 m11 ID；delivered 全期品类合计=13221498.11（M01 口径）。

> 本报告由固定模板真实执行 Doris 生成；数字以当前 active 数据版本为准；期望值对账见 tests/monthly_analysis（金标源=已批工件，非模板自产）。
