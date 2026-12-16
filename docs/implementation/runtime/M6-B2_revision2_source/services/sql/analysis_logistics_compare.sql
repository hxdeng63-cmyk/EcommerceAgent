-- =====================================================================================
-- M6-B2  services/sql/analysis_logistics_compare.sql  —  logistics_compare (new file)
-- stage=M6-B2  producer_session=session-c77b0dfa-e892-458b-9dc0-ae5e717486b6  actual_turn=3
-- rule_version = analysis_rules_v1 (project rule; not an industry standard)
--
-- Format: "-- @stmt: <name>" starts a statement; one SELECT/WITH per statement; every rendered
-- statement passes services/sql_guard.validate_sql BEFORE execution (allowed_views ⊆ f92 ten
-- objects: here m4_v_order_scope + dwd_fact_order + dwd_fact_review; app_db = parent db).
--
-- Semantics (V1 §11.5 delivery_group × score association; config/metrics/commerce_metrics_m4_v1.json):
--  * observation cutoff: dwd_fact_order.order_delivered_customer_date < :as_of_ts (actual TIMESTAMP,
--    half-open — same B1 contract); purchase window [start, as_of); nothing after as_of is read.
--  * groups: the SIGNED view m4_v_order_scope.late_group ('late' / 'on_time') restricted to
--    m13_eligible = 1 (delivered AND delivered/estimated/purchase valid AND delivered >= purchase;
--    late = DATE(delivered) > DATE(estimated), natural-day comparison). The view is one row per order
--    (no fanout on the order_id join). Excluded orders are counted by m13_excluded_reason, not dropped.
--  * score: the view's rep_review_score_d04 (D04 approved ordering: (answer IS NULL) ASC → answer DESC
--    → review_key DESC, score_valid = 1). NOT dwd_fact_order.rep_review_score (that is the MAX caliber,
--    diagnostic only). rated = score_rated = 1; bad = rep_review_score_d04 BETWEEN 1 AND 2.
--  * log_control is an INDEPENDENT formulation from base tables (same predicates; D04 ordering
--    re-stated) and must reconcile per group with the view (orders / rated / bad).
--  * Wilson 95% single-group intervals, pp difference and the rated<30 exploratory flag are computed
--    in the service (pure function). Observational association only — no causal claim.
-- =====================================================================================

-- @stmt: log_groups
-- Per late_group among m13-eligible observable orders in the window: full-group orders, rated, bad.
SELECT s.late_group AS late_group,
       COUNT(DISTINCT s.order_id) AS orders_total,
       SUM(CASE WHEN s.score_rated = 1 THEN 1 ELSE 0 END) AS rated_orders,
       SUM(CASE WHEN s.score_rated = 1 AND s.rep_review_score_d04 BETWEEN 1 AND 2 THEN 1 ELSE 0 END) AS bad_1_2_orders
FROM {CAND_DB}.m4_v_order_scope s
JOIN {CAND_DB}.dwd_fact_order o ON o.order_id = s.order_id
WHERE s.m13_eligible = 1
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_delivered_customer_date < :as_of_ts
  AND s.purchase_ts >= :start_ts
  AND s.purchase_ts < :as_of_ts
GROUP BY s.late_group

-- @stmt: log_control
-- Independent control: same population rebuilt from base tables (no view), D04 representative
-- review re-stated, late group re-derived. Must equal log_groups per group.
WITH delivered AS (
  SELECT o.order_id,
         DATE(o.order_delivered_customer_date) AS ddate,
         DATE(o.order_estimated_delivery_date) AS edate
  FROM {CAND_DB}.dwd_fact_order o
  WHERE o.order_status = 'delivered'
    AND o.order_delivered_customer_date IS NOT NULL
    AND o.order_delivered_customer_date < :as_of_ts
    AND o.order_purchase_timestamp >= :start_ts
    AND o.order_purchase_timestamp < :as_of_ts
    AND o.order_estimated_delivery_date IS NOT NULL
    AND o.order_purchase_timestamp IS NOT NULL
    AND o.order_delivered_customer_date >= o.order_purchase_timestamp
),
rep AS (
  SELECT order_id, review_score
  FROM (SELECT r.order_id, r.review_score,
               ROW_NUMBER() OVER (PARTITION BY r.order_id ORDER BY
                 CASE WHEN r.review_answer_timestamp IS NULL THEN 1 ELSE 0 END ASC,
                 r.review_answer_timestamp DESC, r.review_key DESC) AS rn
        FROM {CAND_DB}.dwd_fact_review r WHERE r.score_valid = 1) t
  WHERE rn = 1
)
SELECT CASE WHEN d.ddate > d.edate THEN 'late' ELSE 'on_time' END AS late_group,
       COUNT(DISTINCT d.order_id) AS orders_total,
       COUNT(DISTINCT r.order_id) AS rated_orders,
       COUNT(DISTINCT CASE WHEN r.review_score BETWEEN 1 AND 2 THEN d.order_id END) AS bad_1_2_orders
FROM delivered d
LEFT JOIN rep r ON r.order_id = d.order_id
GROUP BY CASE WHEN d.ddate > d.edate THEN 'late' ELSE 'on_time' END

-- @stmt: log_exclusions
-- Delivered observable orders in the window by (m13_excluded_reason or 'eligible') × is_delivered:
-- every exclusion is explicit (missing_estimated_date / missing_delivered_date / time_anomaly).
SELECT CASE WHEN s.m13_excluded_reason IS NULL THEN 'eligible' ELSE s.m13_excluded_reason END AS reason,
       s.is_delivered AS is_delivered,
       COUNT(DISTINCT s.order_id) AS n
FROM {CAND_DB}.m4_v_order_scope s
JOIN {CAND_DB}.dwd_fact_order o ON o.order_id = s.order_id
WHERE o.order_delivered_customer_date IS NOT NULL
  AND o.order_delivered_customer_date < :as_of_ts
  AND s.purchase_ts >= :start_ts
  AND s.purchase_ts < :as_of_ts
  AND s.order_status = 'delivered'
GROUP BY CASE WHEN s.m13_excluded_reason IS NULL THEN 'eligible' ELSE s.m13_excluded_reason END, s.is_delivered

-- @stmt: log_time_travel
-- Delivered-status orders purchased in the window that are NOT observable at as_of (NULL delivery ts,
-- or delivered on/after as_of_ts). Excluded from every group and counted here.
SELECT COUNT(DISTINCT CASE WHEN o.order_delivered_customer_date IS NULL THEN o.order_id END) AS n_delivered_missing_ts,
       COUNT(DISTINCT CASE WHEN o.order_delivered_customer_date >= :as_of_ts THEN o.order_id END) AS n_delivered_on_or_after_asof,
       MIN(CASE WHEN o.order_delivered_customer_date >= :as_of_ts THEN o.order_delivered_customer_date END) AS first_delivered_on_or_after_asof
FROM {CAND_DB}.dwd_fact_order o
WHERE o.order_status = 'delivered'
  AND o.order_purchase_timestamp >= :start_ts
  AND o.order_purchase_timestamp < :as_of_ts
