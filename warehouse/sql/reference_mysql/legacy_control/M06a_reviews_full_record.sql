-- legacy control SQL（原文提取自 DS08 query_results/M06a_reviews_full_record.json；executed_at=2026-12-03T00:03:35+08:00）
-- 用途：D04 旧基线重跑控制；不覆写 DS08 旧快照
SELECT AVG(review_score) AS avg_score_all_records, COUNT(*) AS review_rows, COUNT(DISTINCT order_id) AS distinct_orders_with_reviews FROM `olist_order_reviews` WHERE review_score BETWEEN 1 AND 5
