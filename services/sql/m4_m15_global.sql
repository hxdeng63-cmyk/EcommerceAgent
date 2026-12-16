-- M4 受控统计模板：M15 全局代表评分均值（C12 交叉校验；不是差评率）。
SELECT COUNT(*) AS orders_with_representative,
       AVG(o.rep_review_score_d04) AS avg_rep_score_raw
FROM commerce_dw.m4_v_order_scope o
WHERE o.score_rated = 1;
