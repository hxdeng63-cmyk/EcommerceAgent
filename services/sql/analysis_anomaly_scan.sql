-- =====================================================================================
-- M6-B2  services/sql/analysis_anomaly_scan.sql  —  anomaly_scan
-- stage=M6-B2  revision=2  producer_session=session-c77b0dfa-e892-458b-9dc0-ae5e717486b6  actual_turn=4
-- rule_version = analysis_rules_v2 (review-event observability policy + robust_z_mad_v2; supersedes r1 for this tool)
--
-- Format: "-- @stmt: <name>" starts a statement; one SELECT/WITH per statement; every rendered
-- statement passes services/sql_guard.validate_sql BEFORE execution (allowed_views ⊆ f92 ten:
-- dwd_fact_order, dwd_fact_order_item, dwd_fact_payment, dwd_fact_review, m4_v_order_scope,
-- bridge_order_category; app_db = parent db).
--
-- REVISION 2 (repairs independent review B-1 / root temporal hold):
--  * Monthly observable series over [start, as_of): order/delivery cutoff order_delivered_customer_date
--    < :as_of_ts (actual TIMESTAMP, half-open) AND purchase_ts < :as_of_ts. Nothing after as_of is read —
--    INCLUDING REVIEWS.
--  * Review EVENT policy (same rule as logistics_compare): a review is observed at as_of iff creation
--    and answer timestamps are both known, creation <= answer and both are strictly < as_of 00:00:00.
--    Eligibility is applied BEFORE the signed D04 representative ordering (score_valid = 1, nonnull-answer
--    priority, answer DESC, review_key DESC); a later future answer never shadows an earlier eligible one.
--    Unknown / contradictory / future events are excluded and counted (an_review_exclusions).
--  * The signed view m4_v_order_scope is used ONLY for order dimensions (late_group, m13_eligible,
--    customer_state, purchase_ts); its whole-history score fields are not read.
--  * Distinct definitions: rated_orders = orders with an observed valid-score representative;
--    bad_1_2_orders = representative score 1-2; review_rows_valid = observed events with score_valid = 1;
--    review_rows_any = observed events regardless of score validity; orders_with_review = orders with
--    >= 1 observed event. Zero rated is not a zero bad rate (rate NULL).
--  * Each family is aggregated independently by month in its own statement; the service joins on the
--    month key only (no fanout). Only OBSERVED variables are described; candidate explanations may
--    reference these covariates only (co-movement, NOT causal); no invented costs/refunds/exposure.
-- =====================================================================================

-- @stmt: an_orders
-- Orders family (order dimensions only — no score fields from the view) per purchase month.
SELECT DATE_FORMAT(s.purchase_ts, '%Y-%m') AS ym,
       COUNT(DISTINCT s.order_id) AS delivered_orders,
       SUM(CASE WHEN s.m13_eligible = 1 THEN 1 ELSE 0 END) AS m13_eligible_orders,
       SUM(CASE WHEN s.late_group = 'late' THEN 1 ELSE 0 END) AS late_orders
FROM {CAND_DB}.m4_v_order_scope s
JOIN {CAND_DB}.dwd_fact_order o ON o.order_id = s.order_id
WHERE s.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_delivered_customer_date < :as_of_ts
  AND s.purchase_ts >= :start_ts
  AND s.purchase_ts < :as_of_ts
GROUP BY DATE_FORMAT(s.purchase_ts, '%Y-%m')

-- @stmt: an_rep
-- Representative-score family per purchase month: D04 ordering among ELIGIBLE valid-score events only.
WITH rep AS (
  SELECT t.order_id, t.review_score
  FROM (SELECT r.order_id, r.review_score,
               ROW_NUMBER() OVER (PARTITION BY r.order_id ORDER BY
                 CASE WHEN r.review_answer_timestamp IS NULL THEN 1 ELSE 0 END ASC,
                 r.review_answer_timestamp DESC, r.review_key DESC) AS rn
        FROM {CAND_DB}.dwd_fact_review r
        WHERE r.score_valid = 1
          AND r.review_creation_date IS NOT NULL
          AND r.review_answer_timestamp IS NOT NULL
          AND r.review_creation_date <= r.review_answer_timestamp
          AND r.review_creation_date < :as_of_ts
          AND r.review_answer_timestamp < :as_of_ts) t
  WHERE t.rn = 1
)
SELECT DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m') AS ym,
       COUNT(DISTINCT rep.order_id) AS rated_orders,
       SUM(CASE WHEN rep.review_score BETWEEN 1 AND 2 THEN 1 ELSE 0 END) AS bad_1_2_orders,
       SUM(CASE WHEN rep.review_score IS NOT NULL THEN rep.review_score ELSE 0 END) AS rep_score_sum
FROM {CAND_DB}.dwd_fact_order o
JOIN {CAND_DB}.m4_v_order_scope s ON s.order_id = o.order_id
LEFT JOIN rep ON rep.order_id = o.order_id
WHERE s.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_delivered_customer_date < :as_of_ts
  AND o.order_purchase_timestamp >= :start_ts
  AND o.order_purchase_timestamp < :as_of_ts
GROUP BY DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m')

-- @stmt: an_reviews
-- Review family per purchase month: OBSERVED review events only (both timestamps known, consistent,
-- both < as_of), regardless of score validity; valid-score events counted separately.
SELECT DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m') AS ym,
       COUNT(*) AS review_rows_any,
       SUM(CASE WHEN r.score_valid = 1 THEN 1 ELSE 0 END) AS review_rows_valid,
       COUNT(DISTINCT o.order_id) AS orders_with_review
FROM {CAND_DB}.dwd_fact_order o
JOIN {CAND_DB}.dwd_fact_review r ON r.order_id = o.order_id
WHERE o.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_delivered_customer_date < :as_of_ts
  AND o.order_purchase_timestamp >= :start_ts
  AND o.order_purchase_timestamp < :as_of_ts
  AND r.review_creation_date IS NOT NULL
  AND r.review_answer_timestamp IS NOT NULL
  AND r.review_creation_date <= r.review_answer_timestamp
  AND r.review_creation_date < :as_of_ts
  AND r.review_answer_timestamp < :as_of_ts
GROUP BY DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m')

-- @stmt: an_review_exclusions
-- Every review row attached to an observable delivered order in the window, classified by the event
-- policy and score validity (window-level; explicit counts, no silent drop).
SELECT CASE WHEN r.review_creation_date IS NULL OR r.review_answer_timestamp IS NULL THEN 'unknown_timestamp'
            WHEN r.review_creation_date > r.review_answer_timestamp THEN 'date_contradiction'
            WHEN r.review_creation_date >= :as_of_ts OR r.review_answer_timestamp >= :as_of_ts THEN 'future_event'
            ELSE 'observed' END AS event_status,
       CASE WHEN r.score_valid = 1 THEN 'valid_score' ELSE 'invalid_score' END AS score_class,
       COUNT(*) AS n_review_rows,
       COUNT(DISTINCT r.order_id) AS n_orders
FROM {CAND_DB}.dwd_fact_order o
JOIN {CAND_DB}.dwd_fact_review r ON r.order_id = o.order_id
WHERE o.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_delivered_customer_date < :as_of_ts
  AND o.order_purchase_timestamp >= :start_ts
  AND o.order_purchase_timestamp < :as_of_ts
GROUP BY CASE WHEN r.review_creation_date IS NULL OR r.review_answer_timestamp IS NULL THEN 'unknown_timestamp'
            WHEN r.review_creation_date > r.review_answer_timestamp THEN 'date_contradiction'
            WHEN r.review_creation_date >= :as_of_ts OR r.review_answer_timestamp >= :as_of_ts THEN 'future_event'
            ELSE 'observed' END,
         CASE WHEN r.score_valid = 1 THEN 'valid_score' ELSE 'invalid_score' END

-- @stmt: an_items
-- Items family per purchase month (valid items only): quantity = item rows, amount = SUM(price).
SELECT DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m') AS ym,
       COUNT(i.order_item_id) AS item_rows,
       COALESCE(SUM(i.price), 0) AS amount,
       COUNT(DISTINCT i.product_id) AS n_products
FROM {CAND_DB}.dwd_fact_order o
JOIN {CAND_DB}.dwd_fact_order_item i ON i.order_id = o.order_id AND i.price_valid = 1
WHERE o.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_delivered_customer_date < :as_of_ts
  AND o.order_purchase_timestamp >= :start_ts
  AND o.order_purchase_timestamp < :as_of_ts
GROUP BY DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m')

-- @stmt: an_payments
-- Payments family per purchase month (observed aggregate; NOT cost/refund/exposure).
SELECT DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m') AS ym,
       COUNT(p.payment_sequential) AS payment_rows,
       COALESCE(SUM(p.payment_value), 0) AS payment_value_sum,
       COUNT(DISTINCT o.order_id) AS orders_with_payment
FROM {CAND_DB}.dwd_fact_order o
JOIN {CAND_DB}.dwd_fact_payment p ON p.order_id = o.order_id AND p.payment_value_valid = 1
WHERE o.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_delivered_customer_date < :as_of_ts
  AND o.order_purchase_timestamp >= :start_ts
  AND o.order_purchase_timestamp < :as_of_ts
GROUP BY DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m')

-- @stmt: an_states
-- Region structure (observable): orders per purchase month × customer_state (NULL/'' → '(unknown)').
SELECT DATE_FORMAT(s.purchase_ts, '%Y-%m') AS ym,
       CASE WHEN s.customer_state IS NULL OR s.customer_state = '' THEN '(unknown)' ELSE s.customer_state END AS state,
       COUNT(DISTINCT s.order_id) AS orders
FROM {CAND_DB}.m4_v_order_scope s
JOIN {CAND_DB}.dwd_fact_order o ON o.order_id = s.order_id
WHERE s.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_delivered_customer_date < :as_of_ts
  AND s.purchase_ts >= :start_ts
  AND s.purchase_ts < :as_of_ts
GROUP BY DATE_FORMAT(s.purchase_ts, '%Y-%m'), CASE WHEN s.customer_state IS NULL OR s.customer_state = '' THEN '(unknown)' ELSE s.customer_state END

-- @stmt: an_categories
-- Product-category structure (observable; key as stored in the bridge): amount per purchase month × category.
SELECT DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m') AS ym,
       b.category AS category,
       COALESCE(SUM(b.item_amount), 0) AS amount
FROM {CAND_DB}.dwd_fact_order o
JOIN {CAND_DB}.bridge_order_category b ON b.order_id = o.order_id
WHERE o.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_delivered_customer_date < :as_of_ts
  AND o.order_purchase_timestamp >= :start_ts
  AND o.order_purchase_timestamp < :as_of_ts
GROUP BY DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m'), b.category

-- @stmt: an_control
-- Independent control for the TARGET month only (same predicates; different formulation from the series
-- statements): orders / amount / item rows / observed valid-score events.
SELECT COUNT(DISTINCT o.order_id) AS delivered_orders,
       COALESCE(SUM(i.price), 0) AS amount,
       COUNT(i.order_item_id) AS item_rows
FROM {CAND_DB}.dwd_fact_order o
JOIN {CAND_DB}.dwd_fact_order_item i ON i.order_id = o.order_id AND i.price_valid = 1
WHERE o.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_delivered_customer_date < :as_of_ts
  AND o.order_purchase_timestamp >= :target_start_ts
  AND o.order_purchase_timestamp < :target_end_ts

-- @stmt: an_obs_range
-- Observable purchase range of the whole window (leakage witness: max purchase < as_of) and review
-- boundary witness at this as_of (exact-midnight events, latest observable answer, earliest future answer).
SELECT MIN(o.order_purchase_timestamp) AS min_purchase_ts,
       MAX(o.order_purchase_timestamp) AS max_purchase_ts
FROM {CAND_DB}.dwd_fact_order o
WHERE o.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_delivered_customer_date < :as_of_ts
  AND o.order_purchase_timestamp >= :start_ts
  AND o.order_purchase_timestamp < :as_of_ts

-- @stmt: an_review_boundary
-- Review boundary witness at this as_of: creation/answer exactly at as_of 00:00:00 (excluded by strict '<'),
-- date-granular creation share, latest observable answer, earliest future answer.
SELECT SUM(CASE WHEN r.review_creation_date = :as_of_ts THEN 1 ELSE 0 END) AS n_creation_eq_asof,
       SUM(CASE WHEN r.review_answer_timestamp = :as_of_ts THEN 1 ELSE 0 END) AS n_answer_eq_asof,
       SUM(CASE WHEN r.review_creation_date = CAST(r.review_creation_date AS DATE) THEN 1 ELSE 0 END) AS n_creation_date_granular,
       COUNT(*) AS n_review_rows_known,
       MAX(CASE WHEN r.review_answer_timestamp < :as_of_ts THEN r.review_answer_timestamp END) AS max_observable_answer,
       MIN(CASE WHEN r.review_answer_timestamp >= :as_of_ts THEN r.review_answer_timestamp END) AS min_future_answer
FROM {CAND_DB}.dwd_fact_review r
WHERE r.review_answer_timestamp IS NOT NULL AND r.review_creation_date IS NOT NULL

-- @stmt: an_time_travel
SELECT COUNT(DISTINCT CASE WHEN o.order_delivered_customer_date IS NULL THEN o.order_id END) AS n_delivered_missing_ts,
       COUNT(DISTINCT CASE WHEN o.order_delivered_customer_date >= :as_of_ts THEN o.order_id END) AS n_delivered_on_or_after_asof,
       MIN(CASE WHEN o.order_delivered_customer_date >= :as_of_ts THEN o.order_delivered_customer_date END) AS first_delivered_on_or_after_asof
FROM {CAND_DB}.dwd_fact_order o
WHERE o.order_status = 'delivered'
  AND o.order_purchase_timestamp >= :start_ts
  AND o.order_purchase_timestamp < :as_of_ts
