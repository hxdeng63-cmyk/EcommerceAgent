-- =====================================================================================
-- M6-B2  services/sql/analysis_anomaly_scan.sql  —  anomaly_scan (new file)
-- stage=M6-B2  producer_session=session-c77b0dfa-e892-458b-9dc0-ae5e717486b6  actual_turn=3
-- rule_version = analysis_rules_v1 (project rule; not an industry standard)
--
-- Format: "-- @stmt: <name>" starts a statement; one SELECT/WITH per statement; every rendered
-- statement passes services/sql_guard.validate_sql BEFORE execution (allowed_views ⊆ f92 ten:
-- dwd_fact_order, dwd_fact_order_item, dwd_fact_payment, dwd_fact_review, m4_v_order_scope,
-- bridge_order_category; app_db = parent db).
--
-- Semantics: monthly observable series over [start, as_of) — observation cutoff
-- dwd_fact_order.order_delivered_customer_date < :as_of_ts (actual TIMESTAMP, half-open) AND
-- purchase_ts < :as_of_ts (no future leakage). Each family is aggregated INDEPENDENTLY by month in
-- its own statement (orders / items / payments / reviews / states / categories); the service joins
-- them by month key only (no fanout). Only OBSERVED variables are described; candidate explanations
-- may reference these covariates only (orders / unit price / region / product structure). No causal
-- claim, no invented costs/refunds/exposure (payment_value is reported as an observed aggregate).
-- Baseline: complete calendar months inside [start, as_of) strictly before the target month
-- (an_control re-derives the target month independently); rule robust_z_mad_v1 is versioned.
-- =====================================================================================

-- @stmt: an_orders
-- Orders family (via the signed one-row-per-order view for late/eligible/D04 score) per purchase month.
SELECT DATE_FORMAT(s.purchase_ts, '%Y-%m') AS ym,
       COUNT(DISTINCT s.order_id) AS delivered_orders,
       SUM(CASE WHEN s.m13_eligible = 1 THEN 1 ELSE 0 END) AS m13_eligible_orders,
       SUM(CASE WHEN s.late_group = 'late' THEN 1 ELSE 0 END) AS late_orders,
       SUM(CASE WHEN s.score_rated = 1 THEN 1 ELSE 0 END) AS rated_orders,
       SUM(CASE WHEN s.score_rated = 1 AND s.rep_review_score_d04 BETWEEN 1 AND 2 THEN 1 ELSE 0 END) AS bad_1_2_orders,
       SUM(CASE WHEN s.rep_review_score_d04 IS NOT NULL THEN s.rep_review_score_d04 ELSE 0 END) AS rep_score_sum
FROM {CAND_DB}.m4_v_order_scope s
JOIN {CAND_DB}.dwd_fact_order o ON o.order_id = s.order_id
WHERE s.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_delivered_customer_date < :as_of_ts
  AND s.purchase_ts >= :start_ts
  AND s.purchase_ts < :as_of_ts
GROUP BY DATE_FORMAT(s.purchase_ts, '%Y-%m')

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

-- @stmt: an_reviews
-- Reviews family aggregated directly from review rows per purchase month (separately from orders).
SELECT DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m') AS ym,
       SUM(CASE WHEN r.score_valid = 1 THEN 1 ELSE 0 END) AS review_rows_valid,
       COUNT(DISTINCT o.order_id) AS orders_with_review
FROM {CAND_DB}.dwd_fact_order o
JOIN {CAND_DB}.dwd_fact_review r ON r.order_id = o.order_id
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
-- Independent control for the TARGET month only (same predicates; different formulation from the
-- series statements): orders / amount / item rows + observable max purchase timestamp.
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
-- Observable purchase range of the whole window (leakage witness: max purchase < as_of).
SELECT MIN(o.order_purchase_timestamp) AS min_purchase_ts,
       MAX(o.order_purchase_timestamp) AS max_purchase_ts
FROM {CAND_DB}.dwd_fact_order o
WHERE o.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_delivered_customer_date < :as_of_ts
  AND o.order_purchase_timestamp >= :start_ts
  AND o.order_purchase_timestamp < :as_of_ts

-- @stmt: an_time_travel
SELECT COUNT(DISTINCT CASE WHEN o.order_delivered_customer_date IS NULL THEN o.order_id END) AS n_delivered_missing_ts,
       COUNT(DISTINCT CASE WHEN o.order_delivered_customer_date >= :as_of_ts THEN o.order_id END) AS n_delivered_on_or_after_asof,
       MIN(CASE WHEN o.order_delivered_customer_date >= :as_of_ts THEN o.order_delivered_customer_date END) AS first_delivered_on_or_after_asof
FROM {CAND_DB}.dwd_fact_order o
WHERE o.order_status = 'delivered'
  AND o.order_purchase_timestamp >= :start_ts
  AND o.order_purchase_timestamp < :as_of_ts
