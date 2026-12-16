-- M4 受控统计模板：delivered_valid 全局 cohort（C02 族；late/on_time 全组+rated/unrated 分列，不混分母）
-- 比率一律由客户端按原始计数高精度 Decimal 计算，SQL 只出原始计数。
SELECT COUNT(*) AS eligible_orders,
       SUM(o.score_rated) AS rated_orders,
       SUM(1 - o.score_rated) AS unrated_orders,
       SUM(CASE WHEN o.rep_review_score_d04 BETWEEN 1 AND 2 THEN 1 ELSE 0 END) AS bad_1_2_orders,
       AVG(o.rep_review_score_d04) AS avg_rep_score_raw,
       SUM(o.m13_eligible) AS m13_eligible_orders,
       SUM(CASE WHEN o.late_group = 'late' THEN 1 ELSE 0 END) AS late_orders_full,
       SUM(CASE WHEN o.late_group = 'on_time' THEN 1 ELSE 0 END) AS on_time_orders_full,
       SUM(CASE WHEN o.late_group = 'late' THEN 1 ELSE 0 END)
         - SUM(CASE WHEN o.late_group = 'late' AND o.score_rated = 1 THEN 1 ELSE 0 END) AS late_unrated,
       SUM(CASE WHEN o.late_group = 'on_time' THEN 1 ELSE 0 END)
         - SUM(CASE WHEN o.late_group = 'on_time' AND o.score_rated = 1 THEN 1 ELSE 0 END) AS on_time_unrated,
       SUM(CASE WHEN o.late_group = 'late' AND o.score_rated = 1 THEN 1 ELSE 0 END) AS late_rated,
       SUM(CASE WHEN o.late_group = 'on_time' AND o.score_rated = 1 THEN 1 ELSE 0 END) AS on_time_rated,
       SUM(CASE WHEN o.late_group = 'late' AND o.rep_review_score_d04 BETWEEN 1 AND 2 THEN 1 ELSE 0 END) AS late_bad,
       SUM(CASE WHEN o.late_group = 'on_time' AND o.rep_review_score_d04 BETWEEN 1 AND 2 THEN 1 ELSE 0 END) AS on_time_bad
FROM commerce_dw.m4_v_order_scope o
WHERE o.is_delivered = 1;
