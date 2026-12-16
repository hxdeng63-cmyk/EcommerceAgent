# 商务分析报告（task_id=ct_m504finalkb0001，chain=monthly_ops）

- generated_at_utc=2026-12-05T07:52:09+00:00；status=**complete_verified**
- 版本：{"kb_version": "commerce-m5-kb-v1", "corpus_version": "9b660bc6b0aaac22e0c532d2acc8e2077842c4d235c8469fa204d35e43f90b9f", "index_version": "b80e9cc017a539b45734acf30163d13e4d8b812d4ec2e9da2fdb76eda8341cbe", "d6_data_version": "b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37", "kb_release_seq": 4, "kb_manifest_sha256": "6fc93719e881b5d137a0ecf840ad28d2fd0afd3cb72c51e505914312bad50ab7"}

## 月度受控执行（D07 catalog 键；金额 BRL/数量 count/比例 ratio）

- sql_sha256=f5d5d222acc7c8ac… 列=['ym', 'revenue', 'orders', 'coverage_status', 'comparable', 'mom_pct', 'policy_version'] 行数=2
  - ["2018-05", "977544.69000000", "6749", "full_in_sample", "1", "0.0041196298", "comparability-policy-v2-conservative-tail"]
  - ["2018-06", "856077.86000000", "6099", "full_in_sample", "1", "-0.1242570608", "comparability-policy-v2-conservative-tail"]
- sql_sha256=85d233e90c94945c… 列=['category', 'translated_flag', 'amount', 'month_total', 'share'] 行数=65
  - ["watches_gifts", "1", "119364.98000000", "977544.69000000", "0.1221069289"]
  - ["health_beauty", "1", "94534.38000000", "977544.69000000", "0.0967059419"]
  - ["bed_bath_table", "1", "71265.07000000", "977544.69000000", "0.0729021094"]
  - ["housewares", "1", "62824.57000000", "977544.69000000", "0.0642677216"]
  - ["sports_leisure", "1", "59209.92000000", "977544.69000000", "0.0605700390"]
  - ["furniture_decor", "1", "53706.45000000", "977544.69000000", "0.0549401480"]
  - …共 65 行（完整见同源 JSON）
- sql_sha256=cda962c1632b8604… 列=['category', 'translated_flag', 'amount', 'month_total', 'share'] 行数=65
  - ["health_beauty", "1", "106745.72000000", "856077.86000000", "0.1246916022"]
  - ["watches_gifts", "1", "85027.57000000", "856077.86000000", "0.0993222392"]
  - ["bed_bath_table", "1", "70857.08000000", "856077.86000000", "0.0827694340"]
  - ["housewares", "1", "55912.61000000", "856077.86000000", "0.0653125289"]
  - ["auto", "1", "44962.59000000", "856077.86000000", "0.0525216129"]
  - ["sports_leisure", "1", "44916.01000000", "856077.86000000", "0.0524672019"]
  - …共 65 行（完整见同源 JSON）
- metrics_used=['m01_monthly_goods_revenue_delivered_brl', 'm10_sales_mom_pct_goods_revenue', 'm11_category_sales_contribution']；fixed_params={"a": "2018-05", "b": "2018-06"}

## 图表数据（同源数字）

- bar：《查询1（金额 BRL/数值，见 SQL 引用）》 2018-05 | 977544.69000000 | 6749=977544.69；2018-06 | 856077.86000000 | 6099=856077.86
- bar：《查询2（金额 BRL/数值，见 SQL 引用）》 watches_gifts | 1 | 119364.98000000=119364.98；health_beauty | 1 | 94534.38000000=94534.38；bed_bath_table | 1 | 71265.07000000=71265.07；housewares | 1 | 62824.57000000=62824.57；sports_leisure | 1 | 59209.92000000=59209.92；furniture_decor | 1 | 53706.45000000=53706.45；computers_accessor | 1 | 50631.83000000=50631.83；auto | 1 | 40851.44000000=40851.44
- bar：《查询3（金额 BRL/数值，见 SQL 引用）》 health_beauty | 1 | 106745.72000000=106745.72；watches_gifts | 1 | 85027.57000000=85027.57；bed_bath_table | 1 | 70857.08000000=70857.08；housewares | 1 | 55912.61000000=55912.61；auto | 1 | 44962.59000000=44962.59；sports_leisure | 1 | 44916.01000000=44916.01；furniture_decor | 1 | 42042.22000000=42042.22；computers_accessor | 1 | 41806.37000000=41806.37

## SQL/版本/局限

- SQL sha=f5d5d222acc7c8ac…（ref=f5d5d222acc7c8ac3a947e81feac8002f52e7e5b9eccde47109613680070…）
- SQL sha=85d233e90c94945c…（ref=85d233e90c94945cbccb3ab6390fb40f018ce5b55e22410b254d9d1e4cd9…）
- SQL sha=cda962c1632b8604…（ref=cda962c1632b860407964ad35e3b8369f5ec39a7ed930ee9c3636cf37e36…）
- 月度链为 D07 受控目录键执行（question_key 固有范围）；用户附加州/品类/window 条件不被支持（已显式拒绝）
- 金额单位 BRL；订单数 count；比例 ratio；环比 percentage_points
