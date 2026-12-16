-- M4 受控统计模板：M13 合格群 late/on_time 两行拆分（C03；全组订单与 rated/unrated 分列）。
SELECT o.late_group,
       COUNT(*) AS eligible_orders,
       SUM(o.score_rated) AS rated_orders,
       SUM(1 - o.score_rated) AS unrated_orders,
       SUM(CASE WHEN o.rep_review_score_d04 BETWEEN 1 AND 2 THEN 1 ELSE 0 END) AS bad_1_2_orders,
       AVG(o.rep_review_score_d04) AS avg_rep_score_raw
FROM commerce_dw.m4_v_order_scope o
WHERE o.m13_eligible = 1
GROUP BY o.late_group
ORDER BY o.late_group;
