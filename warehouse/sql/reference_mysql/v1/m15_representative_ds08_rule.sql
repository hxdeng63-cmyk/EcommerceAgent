-- v1.1: M15 对照（DS08 旧排序规则版：answer DESC→review_id DESC；review_id 有重复非全序）
-- V1.0/source 规则（answer 非空优先→answer DESC→review_key DESC）在源侧以 DS02 review_key 全序计算
SELECT AVG(review_score) AS avg_representative_ds08_rule, COUNT(*) AS orders_with_representative
FROM `olist_order_reviews` r
JOIN (
    SELECT order_id,
           SUBSTRING_INDEX(GROUP_CONCAT(review_id ORDER BY review_answer_timestamp DESC, review_id DESC), ',', 1) AS rep_review_id
    FROM `olist_order_reviews`
    GROUP BY order_id
) pick ON pick.order_id = r.order_id AND pick.rep_review_id = r.review_id;
