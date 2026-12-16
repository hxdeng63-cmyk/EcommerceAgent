-- legacy control SQL（原文提取自 DS08 query_results/M06b_reviews_representative_per_order.json；executed_at=2026-12-03T00:03:36+08:00）
-- 用途：D04 旧基线重跑控制；不覆写 DS08 旧快照
SELECT AVG(review_score) AS avg_score_representative, COUNT(*) AS orders_with_representative_review FROM (SELECT order_id, review_score, ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY review_answer_timestamp DESC, review_id DESC) AS rn FROM `olist_order_reviews` WHERE review_score BETWEEN 1 AND 5) t WHERE rn = 1
