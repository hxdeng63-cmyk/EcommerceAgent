# 受控经营问答：2018年8月的环比为什么不可比？金额是多少？

- question_key：`why_2018_08_not_comparable`；intent：`month_pair_compare`；model_invoked：`False`（固定模板，无模型参与；调用链：MonthlyAnalyzer.load_registries(doris_client.load_registries) → doris_client.execute_approved(sql_guard.validate_sql→app账户执行) → doris_client.snapshot_versions(before/after)）
- 数据版本：`b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37`；物理库：`commerce_dw_cand_gb1bc516f5a49_r01`；gate：`open`/journal：`released`（查询前后快照一致）
- Schema 注册表：`147213afc352bb84…`；Metrics 注册表：`17ba7a05348a3fa2…`；指标契约 sha：`e869e9d567ffe377…`；解析器：sqlglot 30.37.0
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
SELECT category, translated_flag, amount, month_total, share FROM commerce_dw.ads_v_category_monthly_d07 WHERE ym = '2018-07' ORDER BY amount DESC LIMIT 100
```

| category | translated_flag | amount | month_total | share |
|---|---|---|---|---|
| health_beauty | 1 | 103524.22000000 | 867953.46000000 | 0.1192739297 |
| watches_gifts | 1 | 95164.79000000 | 867953.46000000 | 0.1096427336 |
| housewares | 1 | 62583.30000000 | 867953.46000000 | 0.0721044420 |
| bed_bath_table | 1 | 54405.23000000 | 867953.46000000 | 0.0626821972 |
| sports_leisure | 1 | 54015.89000000 | 867953.46000000 | 0.0622336248 |
| furniture_decor | 1 | 45393.59000000 | 867953.46000000 | 0.0522995668 |
| auto | 1 | 43466.79000000 | 867953.46000000 | 0.0500796321 |
| computers_accessories | 1 | 41063.31000000 | 867953.46000000 | 0.0473104975 |
| telephony | 1 | 26492.68000000 | 867953.46000000 | 0.0305231573 |
| garden_tools | 1 | 25639.88000000 | 867953.46000000 | 0.0295406161 |
| baby | 1 | 21834.12000000 | 867953.46000000 | 0.0251558649 |
| cool_stuff | 1 | 21152.01000000 | 867953.46000000 | 0.0243699817 |
| perfumery | 1 | 20645.97000000 | 867953.46000000 | 0.0237869551 |
| pet_shop | 1 | 19343.85000000 | 867953.46000000 | 0.0222867364 |
| stationery | 1 | 17217.19000000 | 867953.46000000 | 0.0198365359 |
| toys | 1 | 17022.00000000 | 867953.46000000 | 0.0196116506 |
| construction_tools_construction | 1 | 15237.47000000 | 867953.46000000 | 0.0175556302 |
| office_furniture | 1 | 13225.28000000 | 867953.46000000 | 0.0152373146 |
| home_appliances_2 | 1 | 12597.32000000 | 867953.46000000 | 0.0145138196 |
| computers | 1 | 11239.00000000 | 867953.46000000 | 0.0129488509 |
| fixed_telephony | 1 | 9319.39000000 | 867953.46000000 | 0.0107372001 |
| electronics | 1 | 9270.95000000 | 867953.46000000 | 0.0106813906 |
| consoles_games | 1 | 8519.11000000 | 867953.46000000 | 0.0098151691 |
| small_appliances | 1 | 8161.35000000 | 867953.46000000 | 0.0094029811 |
| musical_instruments | 1 | 7871.93000000 | 867953.46000000 | 0.0090695300 |
| construction_tools_lights | 1 | 7249.61000000 | 867953.46000000 | 0.0083525330 |
| furniture_living_room | 1 | 6706.64000000 | 867953.46000000 | 0.0077269580 |
| home_construction | 1 | 6700.25000000 | 867953.46000000 | 0.0077195959 |
| agro_industry_and_commerce | 1 | 6669.82000000 | 867953.46000000 | 0.0076845364 |
| fashion_bags_accessories | 1 | 6071.07000000 | 867953.46000000 | 0.0069946953 |
| luggage_accessories | 1 | 5821.72000000 | 867953.46000000 | 0.0067074103 |
| costruction_tools_tools | 1 | 5501.20000000 | 867953.46000000 | 0.0063381278 |
| home_appliances | 1 | 5173.03000000 | 867953.46000000 | 0.0059600315 |
| small_appliances_home_oven_and_coffee | 1 | 4699.67000000 | 867953.46000000 | 0.0054146566 |
| industry_commerce_and_business | 1 | 4697.21000000 | 867953.46000000 | 0.0054118224 |
| UNKNOWN | -1 | 4612.00000000 | 867953.46000000 | 0.0053136489 |
| books_general_interest | 1 | 4077.45000000 | 867953.46000000 | 0.0046977749 |
| signaling_and_security | 1 | 3785.19000000 | 867953.46000000 | 0.0043610518 |
| kitchen_dining_laundry_garden_furniture | 1 | 3736.95000000 | 867953.46000000 | 0.0043054727 |
| food | 1 | 3378.17000000 | 867953.46000000 | 0.0038921096 |
| home_confort | 1 | 2906.48000000 | 867953.46000000 | 0.0033486588 |
| air_conditioning | 1 | 2657.86000000 | 867953.46000000 | 0.0030622148 |
| audio | 1 | 2062.64000000 | 867953.46000000 | 0.0023764407 |
| books_technical | 1 | 1994.93000000 | 867953.46000000 | 0.0022984296 |
| costruction_tools_garden | 1 | 1922.66000000 | 867953.46000000 | 0.0022151648 |
| construction_tools_safety | 1 | 1888.95000000 | 867953.46000000 | 0.0021763263 |
| art | 1 | 1843.20000000 | 867953.46000000 | 0.0021236161 |
| furniture_bedroom | 1 | 1386.90000000 | 867953.46000000 | 0.0015978967 |
| drinks | 1 | 1260.17000000 | 867953.46000000 | 0.0014518866 |
| cine_photo | 1 | 1178.54000000 | 867953.46000000 | 0.0013578377 |
| music | 1 | 849.30000000 | 867953.46000000 | 0.0009785086 |
| fashion_shoes | 1 | 820.19000000 | 867953.46000000 | 0.0009449700 |
| food_drink | 1 | 778.73000000 | 867953.46000000 | 0.0008972024 |
| arts_and_craftmanship | 1 | 654.57000000 | 867953.46000000 | 0.0007541533 |
| christmas_supplies | 1 | 509.56000000 | 867953.46000000 | 0.0005870821 |
| pc_gamer | 0 | 438.00000000 | 867953.46000000 | 0.0005046353 |
| books_imported | 1 | 357.79000000 | 867953.46000000 | 0.0004122225 |
| fashion_male_clothing | 1 | 208.70000000 | 867953.46000000 | 0.0002404506 |
| market_place | 1 | 186.78000000 | 867953.46000000 | 0.0002151958 |
| portateis_cozinha_e_preparadores_de_alimentos | 0 | 172.03000000 | 867953.46000000 | 0.0001982018 |
| furniture_mattress_and_upholstery | 1 | 129.90000000 | 867953.46000000 | 0.0001496624 |
| diapers_and_hygiene | 1 | 121.00000000 | 867953.46000000 | 0.0001394083 |
| fashion_underwear_beach | 1 | 109.80000000 | 867953.46000000 | 0.0001265044 |
| dvds_blu_ray | 1 | 83.99000000 | 867953.46000000 | 0.0000967678 |
| party_supplies | 1 | 57.50000000 | 867953.46000000 | 0.0000662477 |
| flowers | 1 | 47.99000000 | 867953.46000000 | 0.0000552909 |
| home_comfort_2 | 1 | 38.70000000 | 867953.46000000 | 0.0000445876 |

```sql
SELECT category, translated_flag, amount, month_total, share FROM commerce_dw.ads_v_category_monthly_d07 WHERE ym = '2018-08' ORDER BY amount DESC LIMIT 100
```

| category | translated_flag | amount | month_total | share |
|---|---|---|---|---|
| health_beauty | 1 | 119391.01000000 | 838576.64000000 | 0.1423734031 |
| watches_gifts | 1 | 69767.06000000 | 838576.64000000 | 0.0831969991 |
| bed_bath_table | 1 | 60891.09000000 | 838576.64000000 | 0.0726124328 |
| housewares | 1 | 58763.36000000 | 838576.64000000 | 0.0700751215 |
| sports_leisure | 1 | 50860.18000000 | 838576.64000000 | 0.0606506043 |
| auto | 1 | 45032.58000000 | 838576.64000000 | 0.0537012097 |
| furniture_decor | 1 | 41168.55000000 | 838576.64000000 | 0.0490933661 |
| computers_accessories | 1 | 40052.64000000 | 838576.64000000 | 0.0477626469 |
| telephony | 1 | 36572.91000000 | 838576.64000000 | 0.0436130798 |
| perfumery | 1 | 24839.74000000 | 838576.64000000 | 0.0296213116 |
| pet_shop | 1 | 24608.07000000 | 838576.64000000 | 0.0293450459 |
| construction_tools_construction | 1 | 22917.16000000 | 838576.64000000 | 0.0273286410 |
| baby | 1 | 21266.57000000 | 838576.64000000 | 0.0253603176 |
| toys | 1 | 16923.75000000 | 838576.64000000 | 0.0201815185 |
| garden_tools | 1 | 16314.70000000 | 838576.64000000 | 0.0194552283 |
| cool_stuff | 1 | 15794.89000000 | 838576.64000000 | 0.0188353565 |
| stationery | 1 | 15445.65000000 | 838576.64000000 | 0.0184188889 |
| electronics | 1 | 10739.57000000 | 838576.64000000 | 0.0128069033 |
| musical_instruments | 1 | 10519.34000000 | 838576.64000000 | 0.0125442797 |
| computers | 1 | 8711.50000000 | 838576.64000000 | 0.0103884362 |
| construction_tools_lights | 1 | 8212.53000000 | 838576.64000000 | 0.0097934161 |
| food | 1 | 8174.18000000 | 838576.64000000 | 0.0097476838 |
| fashion_bags_accessories | 1 | 8127.53000000 | 838576.64000000 | 0.0096920539 |
| home_appliances_2 | 1 | 7532.76000000 | 838576.64000000 | 0.0089827925 |
| office_furniture | 1 | 6758.87000000 | 838576.64000000 | 0.0080599311 |
| luggage_accessories | 1 | 6599.75000000 | 838576.64000000 | 0.0078701810 |
| home_appliances | 1 | 6443.85000000 | 838576.64000000 | 0.0076842708 |
| home_construction | 1 | 6286.16000000 | 838576.64000000 | 0.0074962259 |
| small_appliances | 1 | 6168.06000000 | 838576.64000000 | 0.0073553921 |
| furniture_living_room | 1 | 5223.34000000 | 838576.64000000 | 0.0062288164 |
| agro_industry_and_commerce | 1 | 5021.09000000 | 838576.64000000 | 0.0059876339 |
| consoles_games | 1 | 4381.31000000 | 838576.64000000 | 0.0052246983 |
| construction_tools_safety | 1 | 3970.22000000 | 838576.64000000 | 0.0047344748 |
| costruction_tools_garden | 1 | 3688.76000000 | 838576.64000000 | 0.0043988346 |
| air_conditioning | 1 | 3556.90000000 | 838576.64000000 | 0.0042415920 |
| small_appliances_home_oven_and_coffee | 1 | 2996.72000000 | 838576.64000000 | 0.0035735791 |
| fixed_telephony | 1 | 2724.17000000 | 838576.64000000 | 0.0032485641 |
| industry_commerce_and_business | 1 | 2364.69000000 | 838576.64000000 | 0.0028198853 |
| home_confort | 1 | 2241.28000000 | 838576.64000000 | 0.0026727193 |
| UNKNOWN | -1 | 2199.05000000 | 838576.64000000 | 0.0026223601 |
| furniture_bedroom | 1 | 2197.00000000 | 838576.64000000 | 0.0026199155 |
| audio | 1 | 2069.40000000 | 838576.64000000 | 0.0024677529 |
| kitchen_dining_laundry_garden_furniture | 1 | 2011.47000000 | 838576.64000000 | 0.0023986716 |
| signaling_and_security | 1 | 1825.59000000 | 838576.64000000 | 0.0021770103 |
| portateis_cozinha_e_preparadores_de_alimentos | 0 | 1803.60000000 | 838576.64000000 | 0.0021507873 |
| books_general_interest | 1 | 1564.78000000 | 838576.64000000 | 0.0018659952 |
| books_technical | 1 | 1483.79000000 | 838576.64000000 | 0.0017694148 |
| art | 1 | 1481.39000000 | 838576.64000000 | 0.0017665529 |
| drinks | 1 | 1423.26000000 | 838576.64000000 | 0.0016972330 |
| party_supplies | 1 | 1285.29000000 | 838576.64000000 | 0.0015327042 |
| costruction_tools_tools | 1 | 1255.77000000 | 838576.64000000 | 0.0014975017 |
| food_drink | 1 | 1028.61000000 | 838576.64000000 | 0.0012266141 |
| market_place | 1 | 949.27000000 | 838576.64000000 | 0.0011320014 |
| arts_and_craftmanship | 1 | 901.76000000 | 838576.64000000 | 0.0010753459 |
| books_imported | 1 | 749.00000000 | 838576.64000000 | 0.0008931801 |
| cine_photo | 1 | 595.29000000 | 838576.64000000 | 0.0007098814 |
| christmas_supplies | 1 | 529.37000000 | 838576.64000000 | 0.0006312720 |
| music | 1 | 497.81000000 | 838576.64000000 | 0.0005936368 |
| fashion_shoes | 1 | 471.30000000 | 838576.64000000 | 0.0005620237 |
| fashion_male_clothing | 1 | 381.69000000 | 838576.64000000 | 0.0004551641 |
| diapers_and_hygiene | 1 | 231.89000000 | 838576.64000000 | 0.0002765280 |
| pc_gamer | 0 | 219.00000000 | 838576.64000000 | 0.0002611568 |
| fashion_underwear_beach | 1 | 160.00000000 | 838576.64000000 | 0.0001907994 |
| fashio_female_clothing | 1 | 129.97000000 | 838576.64000000 | 0.0001549888 |
| fashion_sport | 1 | 69.90000000 | 838576.64000000 | 0.0000833555 |
| dvds_blu_ray | 1 | 8.90000000 | 838576.64000000 | 0.0000106132 |

### 品类占比变化 Δshare（百分点；display-only，由两月查询结果计算）

| category | Δshare_pp |
|---|---|
| watches_gifts | -2.6446 |
| health_beauty | 2.3099 |
| telephony | 1.3090 |
| garden_tools | -1.0085 |
| bed_bath_table | 0.9930 |
| construction_tools_construction | 0.9773 |
| fixed_telephony | -0.7489 |
| office_furniture | -0.7177 |
| pet_shop | 0.7058 |
| food | 0.5856 |

## 口径与排除说明

- 环比口径=comparability-policy-v2-conservative-tail：可比=日历相邻两侧均有 delivered 月行且两侧有效订单≥30 且两侧 coverage_status=full_in_sample（样本量条件非完整性证明）；非可比月金额原样保留、mom_pct=NULL。
- 逐月/delivered 品类贡献由 D07 自有投影 ads_v_category_monthly_d07 提供（已批 M11 口径：delivered+price_valid 经去重 category 桥，按购买月聚合；UNKNOWN/未译 PT 保留）；该视图映射当前 D06 active 物理库，数据版本变化即 fail-closed 需重新生成映射。
- 端点=当前发布态 5 个批准稳定视图 + D07 自有只读投影 ads_v_category_monthly_d07（root 授权唯一新增，delivered 口径 M11）；候选物理库/主库基表/历史库不可见也不可查。
- pc_gamer / portateis_cozinha_e_preparadores_de_alimentos 为未翻译葡语原名（translated_flag=0，保留原名参与统计，不并入 UNKNOWN、不虚构译名）；UNKNOWN flag=-1 仅含空品类。
- ads_v_category_ranking 为全期×全状态聚合（合计=DQ03 full 13591643.70）：仅独立诊断指标，不得借用 m11 ID；delivered 全期品类合计=13221498.11（M01 口径）。

> 本报告由固定模板真实执行 Doris 生成；数字以当前 active 数据版本为准；期望值对账见 tests/monthly_analysis（金标源=已批工件，非模板自产）。
