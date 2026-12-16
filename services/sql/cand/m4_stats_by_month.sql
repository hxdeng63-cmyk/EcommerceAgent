-- DV-02 候选模板副本：仅将主库视图引用改为 {CAND_DB}.（1 处）；主库 M4 元数据表（m4_review_index_map / m4_review_sanitized_text）引用保留；其余与 services/sql/m4_stats_by_month.sql 逐字相同。
-- M4 受控统计模板：delivered_valid 逐月 cohort（C04 族 + C10 低 rated 月清单）。
SELECT o.purchase_ym,
       COUNT(*) AS eligible_orders,
       SUM(o.score_rated) AS rated_orders,
       SUM(1 - o.score_rated) AS unrated_orders,
       SUM(CASE WHEN o.rep_review_score_d04 BETWEEN 1 AND 2 THEN 1 ELSE 0 END) AS bad_1_2_orders,
       AVG(o.rep_review_score_d04) AS avg_rep_score_raw,
       SUM(o.m13_eligible) AS m13_eligible_orders,
       SUM(CASE WHEN o.late_group = 'late' THEN 1 ELSE 0 END) AS late_orders_full,
       SUM(CASE WHEN o.late_group = 'on_time' THEN 1 ELSE 0 END) AS on_time_orders_full,
       SUM(CASE WHEN o.late_group = 'late' AND o.score_rated = 1 THEN 1 ELSE 0 END) AS late_rated,
       SUM(CASE WHEN o.late_group = 'on_time' AND o.score_rated = 1 THEN 1 ELSE 0 END) AS on_time_rated,
       SUM(CASE WHEN o.late_group = 'late' AND o.rep_review_score_d04 BETWEEN 1 AND 2 THEN 1 ELSE 0 END) AS late_bad,
       SUM(CASE WHEN o.late_group = 'on_time' AND o.rep_review_score_d04 BETWEEN 1 AND 2 THEN 1 ELSE 0 END) AS on_time_bad
FROM {CAND_DB}.m4_v_order_scope o
WHERE o.is_delivered = 1
GROUP BY o.purchase_ym
ORDER BY o.purchase_ym;
