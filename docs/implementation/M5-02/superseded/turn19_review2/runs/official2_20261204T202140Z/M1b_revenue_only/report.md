# 商务分析报告（task_id=ct_709cde480c90cdef，chain=monthly_ops）

- generated_at_utc=2026-12-04T20:21:42+00:00；status=**complete_verified**
- 版本：{"kb_version": null, "corpus_version": "9b660bc6b0aaac22e0c532d2acc8e2077842c4d235c8469fa204d35e43f90b9f", "index_version": "b80e9cc017a539b45734acf30163d13e4d8b812d4ec2e9da2fdb76eda8341cbe", "d6_data_version": null}

## 月度受控执行（D07 catalog 键；金额 BRL/数量 count/比例 ratio）

- sql_sha256=1e7ba7c262f6aea6… 列=['ym', 'revenue', 'orders', 'coverage_status', 'comparable', 'mom_pct', 'policy_version'] 行数=2
  - ["2018-06", "856077.86000000", "6099", "full_in_sample", "1", "-0.1242570608", "comparability-policy-v2-conservative-tail"]
  - ["2018-07", "867953.46000000", "6159", "full_in_sample", "1", "0.0138721027", "comparability-policy-v2-conservative-tail"]
- sql_sha256=cda962c1632b8604… 列=['category', 'translated_flag', 'amount', 'month_total', 'share'] 行数=65
  - ["health_beauty", "1", "106745.72000000", "856077.86000000", "0.1246916022"]
  - ["watches_gifts", "1", "85027.57000000", "856077.86000000", "0.0993222392"]
  - ["bed_bath_table", "1", "70857.08000000", "856077.86000000", "0.0827694340"]
  - ["housewares", "1", "55912.61000000", "856077.86000000", "0.0653125289"]
  - ["auto", "1", "44962.59000000", "856077.86000000", "0.0525216129"]
  - ["sports_leisure", "1", "44916.01000000", "856077.86000000", "0.0524672019"]
  - …共 65 行（完整见同源 JSON）
- sql_sha256=da7726b72e05509a… 列=['category', 'translated_flag', 'amount', 'month_total', 'share'] 行数=67
  - ["health_beauty", "1", "103524.22000000", "867953.46000000", "0.1192739297"]
  - ["watches_gifts", "1", "95164.79000000", "867953.46000000", "0.1096427336"]
  - ["housewares", "1", "62583.30000000", "867953.46000000", "0.0721044420"]
  - ["bed_bath_table", "1", "54405.23000000", "867953.46000000", "0.0626821972"]
  - ["sports_leisure", "1", "54015.89000000", "867953.46000000", "0.0622336248"]
  - ["furniture_decor", "1", "45393.59000000", "867953.46000000", "0.0522995668"]
  - …共 67 行（完整见同源 JSON）
- metrics_used=['m01_monthly_goods_revenue_delivered_brl', 'm10_sales_mom_pct_goods_revenue', 'm11_category_sales_contribution']；fixed_params={"a": "2018-06", "b": "2018-07"}

## 图表数据（同源数字）

- bar：《查询1（金额 BRL/数值，见 SQL 引用）》 2018-06 | 856077.86000000 | 6099=856077.86；2018-07 | 867953.46000000 | 6159=867953.46
- bar：《查询2（金额 BRL/数值，见 SQL 引用）》 health_beauty | 1 | 106745.72000000=106745.72；watches_gifts | 1 | 85027.57000000=85027.57；bed_bath_table | 1 | 70857.08000000=70857.08；housewares | 1 | 55912.61000000=55912.61；auto | 1 | 44962.59000000=44962.59；sports_leisure | 1 | 44916.01000000=44916.01；furniture_decor | 1 | 42042.22000000=42042.22；computers_accessor | 1 | 41806.37000000=41806.37
- bar：《查询3（金额 BRL/数值，见 SQL 引用）》 health_beauty | 1 | 103524.22000000=103524.22；watches_gifts | 1 | 95164.79000000=95164.79；housewares | 1 | 62583.30000000=62583.3；bed_bath_table | 1 | 54405.23000000=54405.23；sports_leisure | 1 | 54015.89000000=54015.89；furniture_decor | 1 | 45393.59000000=45393.59；auto | 1 | 43466.79000000=43466.79；computers_accessor | 1 | 41063.31000000=41063.31

## SQL/版本/局限

- SQL sha=1e7ba7c262f6aea6…（ref=1e7ba7c262f6aea6d06340db9a90ef03db5fd1b5d6c75add4f99704804cf…）
- SQL sha=cda962c1632b8604…（ref=cda962c1632b860407964ad35e3b8369f5ec39a7ed930ee9c3636cf37e36…）
- SQL sha=da7726b72e05509a…（ref=da7726b72e05509a537e9a0187a8b80731a09a20642e2e5e6631e064aa25…）
- 月度链为 D07 受控目录键执行（question_key 固有范围）；用户附加州/品类/window 条件不被支持（已显式拒绝）
- 金额单位 BRL；订单数 count；比例 ratio；环比 percentage_points
