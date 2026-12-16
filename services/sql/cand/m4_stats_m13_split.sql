-- DV-02 候选模板副本：仅将主库视图引用改为 {CAND_DB}.（1 处）；主库 M4 元数据表（m4_review_index_map / m4_review_sanitized_text）引用保留；其余与 services/sql/m4_stats_m13_split.sql 逐字相同。
-- M4 受控统计模板：M13 合格群 late/on_time 两行拆分（C03；全组订单与 rated/unrated 分列）。
SELECT o.late_group,
       COUNT(*) AS eligible_orders,
       SUM(o.score_rated) AS rated_orders,
       SUM(1 - o.score_rated) AS unrated_orders,
       SUM(CASE WHEN o.rep_review_score_d04 BETWEEN 1 AND 2 THEN 1 ELSE 0 END) AS bad_1_2_orders,
       AVG(o.rep_review_score_d04) AS avg_rep_score_raw
FROM {CAND_DB}.m4_v_order_scope o
WHERE o.m13_eligible = 1
GROUP BY o.late_group
ORDER BY o.late_group;
