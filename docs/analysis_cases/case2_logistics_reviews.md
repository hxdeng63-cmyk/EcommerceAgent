# 案例2 — 物流履约与评价（观察性；MySQL 只读实测）

- 业务问题：按月配送超时率（自然日）与迟到/准时订单的代表评分差异。
- 数据版本与粒度：olist_orders×olist_order_reviews（代表评分规则：ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY review_answer_timestamp DESC, review_id DESC) = 1（确定性代表规则））；分母=状态 delivered 且双日期非空（对账 一致 ✓：按月合计=总数）。
- 罢工窗口观察（**观察性对比，非因果**）：2018-04 vs 2018-05（04 项已证罢工期）vs 2018-06：
  - 2018-04：{'ym': '2018-04', 'delivered_base': 6752, 'late_orders': Decimal('297'), 'avg_score_late': Decimal('2.232'), 'avg_score_ontime': Decimal('4.297')}
  - 2018-05：{'ym': '2018-05', 'delivered_base': 6722, 'late_orders': Decimal('437'), 'avg_score_late': Decimal('2.757'), 'avg_score_ontime': Decimal('4.339')}
  - 2018-06：{'ym': '2018-06', 'delivered_base': 6072, 'late_orders': Decimal('71'), 'avg_score_late': Decimal('2.310'), 'avg_score_ontime': Decimal('4.331')}
- 核心发现：迟到订单的代表评分低于准时订单（按月明细见 results 文件）；2018-05 窗口指标与前后月存在差异，但时间/地域/品类/订单结构差异未控制——**SQL 相关性不能推出某笔订单因罢工延迟，更不能推定 Olist 损失=行业损失**。
- 可执行建议：把迟到/准时评分差作为服务监控指标；对预计送达承诺做保守化校准。
- 局限：无成本/曝光/退款→不做相关衍生指标；代表评分与全记录评分口径分开（本轮用代表规则）。
