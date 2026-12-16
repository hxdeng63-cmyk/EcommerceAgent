# 商务分析报告（task_id=ct_m504finalmo0001，chain=monthly_ops）

- generated_at_utc=2026-12-05T07:50:53+00:00；status=**complete_verified**
- 版本：{"kb_version": "commerce-m5-kb-v1", "corpus_version": "9b660bc6b0aaac22e0c532d2acc8e2077842c4d235c8469fa204d35e43f90b9f", "index_version": "b80e9cc017a539b45734acf30163d13e4d8b812d4ec2e9da2fdb76eda8341cbe", "d6_data_version": "b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37", "kb_release_seq": 4, "kb_manifest_sha256": "6fc93719e881b5d137a0ecf840ad28d2fd0afd3cb72c51e505914312bad50ab7"}

## 月度受控执行（D07 catalog 键；金额 BRL/数量 count/比例 ratio）

- sql_sha256=5114eb39b40b40ac… 列=['ym', 'revenue', 'orders', 'coverage_status', 'comparable', 'm10_mom_pct', 'avg_order_value', 'policy_version'] 行数=1
  - ["2018-06", "856077.86000000", "6099", "full_in_sample", "1", "-0.1242570608", "140.3636432202", "comparability-policy-v2-conservative-tail"]
- metrics_used=['m01_monthly_goods_revenue_delivered_brl', 'm02_valid_delivered_orders', 'm04_avg_order_value_delivered_brl', 'm10_sales_mom_pct_goods_revenue']；fixed_params={"a": "2018-06"}

## 图表数据（同源数字）

- bar：《查询1（金额 BRL/数值，见 SQL 引用）》 2018-06 | 856077.86000000 | 6099=856077.86

## SQL/版本/局限

- SQL sha=5114eb39b40b40ac…（ref=5114eb39b40b40ac5f5d23c2041673f8a0edc88ccca1559a41d331199002…）
- 月度链为 D07 受控目录键执行（question_key 固有范围）；用户附加州/品类/window 条件不被支持（已显式拒绝）
- 金额单位 BRL；订单数 count；比例 ratio；环比 percentage_points
