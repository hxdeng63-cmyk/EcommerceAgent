-- v1.1: 扩展 x01 全评价记录均值（非 ch7 M15/M16/M17）
SELECT AVG(review_score) AS avg_score_all_records, COUNT(*) AS review_rows,
       COUNT(DISTINCT order_id) AS distinct_orders
FROM `olist_order_reviews`;
