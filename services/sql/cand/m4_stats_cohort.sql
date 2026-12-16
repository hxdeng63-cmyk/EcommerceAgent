-- DV-02 候选模板副本：仅将主库视图引用改为 {CAND_DB}.（1 处）；主库 M4 元数据表（m4_review_index_map / m4_review_sanitized_text）引用保留；其余与 services/sql/m4_stats_cohort.sql 逐字相同。
-- M4 受控统计模板：delivered_valid cohort + 受验证过滤器槽（月/州/类别 EXISTS/窗口）。
-- {CATEGORY_EXISTS_CLAUSE} 与 {EXTRA_CLAUSE} 由 m4_doris_client 渲染器以严格白名单参数填充：
--   类别经 m4_v_category_member EXISTS（多品类天然集合去重，无 fanout）；窗口半开 [start,end)。
-- 最终 SQL 必须过 sql_guard.validate_sql(allowed_views=M4 白名单) 后才执行。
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
FROM {CAND_DB}.m4_v_order_scope o
WHERE o.is_delivered = 1
{CATEGORY_EXISTS_CLAUSE}
{EXTRA_CLAUSE};
