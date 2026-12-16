-- =====================================================================================
-- M6-B1  services/sql/analysis_customer_cohort.sql  —  customer_cohort_retention (new file)
-- stage=M6-B1  producer_session=session-c77b0dfa-e892-458b-9dc0-ae5e717486b6  actual_turn=2
-- rule_version = analysis_rules_v1 (project rule; not an industry standard)
--
-- Format: "-- @stmt: <name>" starts a statement; comment lines dropped; one SELECT/WITH per
-- statement; every rendered statement passes services/sql_guard.validate_sql BEFORE execution
-- (allowed_views ⊆ f92 objects, app_db=parent db). Objects: dwd_fact_order, dim_customer.
--
-- Semantics (financial rule "Cohort first purchase over full history ..."):
--  * observable delivered order = order_status='delivered' AND order_delivered_customer_date
--    IS NOT NULL AND order_delivered_customer_date < :as_of_ts  (actual TIMESTAMP, half-open;
--    B1-ASOF-TIMESTAMP) AND order_purchase_timestamp < :as_of_ts (no future leakage).
--  * first purchase = MIN(purchase_ts) over ALL observable delivered orders of the customer
--    (FULL history: no cohort window, no purchase window is applied here). The cohort month is
--    the calendar month of that first purchase. Non-delivered orders never count.
--  * relative month k = 12*(YEAR(active)-YEAR(first)) + (MONTH(active)-MONTH(first)) (integer
--    arithmetic; no dialect-specific PERIOD_DIFF).
--  * cohort_activity: per (cohort_month, k) distinct customers with >=1 observable delivered
--    order in month k  -> monthly_active numerator; k=0 count == cohort_size (definition).
--  * cohort_repeat_first: per customer the FIRST repeat month (min k >= 1); the service turns
--    this into cumulative_repeat[k] = |{c : first_repeat_k <= k}| (union over months, not a sum).
--  * Right censoring / month-0 definition / complete-month rule are applied in the service on
--    these rows (NULL, never 0, for unobservable cells).
-- This is a NEW customer-retention tool; it does not reuse services/sql/cand/m4_stats_cohort.sql
-- (cohort_v3 = order groups for bad-review rate).
-- =====================================================================================

-- @stmt: cohort_activity
-- Window-free: ALL cohorts (full history), so Σ cohort_size can be reconciled against the
-- independent control. The service applies the [cohort_start, cohort_end) filter afterwards.
WITH obs AS (
  SELECT c.customer_unique_id AS customer_unique_id, o.order_purchase_timestamp AS purchase_ts
  FROM {CAND_DB}.dwd_fact_order o
  JOIN {CAND_DB}.dim_customer c ON c.customer_id = o.customer_id
  WHERE o.order_status = 'delivered'
    AND o.order_delivered_customer_date IS NOT NULL
    AND o.order_delivered_customer_date < :as_of_ts
    AND o.order_purchase_timestamp < :as_of_ts
    AND c.customer_unique_id IS NOT NULL AND c.customer_unique_id <> ''
),
first_purchase AS (
  SELECT customer_unique_id, MIN(purchase_ts) AS first_ts
  FROM obs
  GROUP BY customer_unique_id
),
cohorted AS (
  SELECT f.customer_unique_id AS customer_unique_id,
         DATE_FORMAT(f.first_ts, '%Y-%m-01') AS cohort_month,
         ((YEAR(ob.purchase_ts) * 12) + MONTH(ob.purchase_ts))
           - ((YEAR(f.first_ts) * 12) + MONTH(f.first_ts)) AS k
  FROM first_purchase f
  JOIN obs ob ON ob.customer_unique_id = f.customer_unique_id
)
SELECT cohort_month, k, COUNT(DISTINCT customer_unique_id) AS n_active
FROM cohorted
WHERE k BETWEEN 0 AND :max_k
GROUP BY cohort_month, k
ORDER BY cohort_month, k

-- @stmt: cohort_repeat_first
-- First repeat month per customer (k >= 1), window-free over all cohorts.
WITH obs AS (
  SELECT c.customer_unique_id AS customer_unique_id, o.order_purchase_timestamp AS purchase_ts
  FROM {CAND_DB}.dwd_fact_order o
  JOIN {CAND_DB}.dim_customer c ON c.customer_id = o.customer_id
  WHERE o.order_status = 'delivered'
    AND o.order_delivered_customer_date IS NOT NULL
    AND o.order_delivered_customer_date < :as_of_ts
    AND o.order_purchase_timestamp < :as_of_ts
    AND c.customer_unique_id IS NOT NULL AND c.customer_unique_id <> ''
),
first_purchase AS (
  SELECT customer_unique_id, MIN(purchase_ts) AS first_ts
  FROM obs
  GROUP BY customer_unique_id
),
cohorted AS (
  SELECT f.customer_unique_id AS customer_unique_id,
         DATE_FORMAT(f.first_ts, '%Y-%m-01') AS cohort_month,
         ((YEAR(ob.purchase_ts) * 12) + MONTH(ob.purchase_ts))
           - ((YEAR(f.first_ts) * 12) + MONTH(f.first_ts)) AS k
  FROM first_purchase f
  JOIN obs ob ON ob.customer_unique_id = f.customer_unique_id
)
SELECT cohort_month, customer_unique_id, MIN(k) AS first_repeat_k
FROM cohorted
WHERE k >= 1
GROUP BY cohort_month, customer_unique_id
ORDER BY cohort_month, customer_unique_id

-- @stmt: cohort_control
-- Independent population control: distinct observable delivered customers over FULL history
-- (same predicates, no cohort logic). Must equal Σ cohort_size over all cohorts.
SELECT COUNT(DISTINCT c.customer_unique_id) AS n_customers_full_history,
       COUNT(DISTINCT o.order_id) AS n_orders_observable,
       COUNT(DISTINCT CASE WHEN c.customer_unique_id IS NULL OR c.customer_unique_id = '' THEN o.order_id END) AS n_orders_missing_customer,
       MIN(o.order_purchase_timestamp) AS min_purchase_ts,
       MAX(o.order_purchase_timestamp) AS max_purchase_ts
FROM {CAND_DB}.dwd_fact_order o
LEFT JOIN {CAND_DB}.dim_customer c ON c.customer_id = o.customer_id
WHERE o.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_delivered_customer_date < :as_of_ts
  AND o.order_purchase_timestamp < :as_of_ts

-- @stmt: cohort_time_travel
-- Not-observable exclusions at as_of (explicit): delivered-status orders purchased before
-- as_of but delivered on/after as_of_ts or with missing delivery ts; and orders purchased on/after
-- as_of (future relative to the observation cutoff).
SELECT COUNT(DISTINCT CASE WHEN o.order_delivered_customer_date IS NULL THEN o.order_id END) AS n_delivered_missing_ts,
       COUNT(DISTINCT CASE WHEN o.order_delivered_customer_date >= :as_of_ts THEN o.order_id END) AS n_delivered_on_or_after_asof,
       COUNT(DISTINCT o.order_id) AS n_orders_purchased_before_asof,
       MIN(CASE WHEN o.order_delivered_customer_date >= :as_of_ts THEN o.order_delivered_customer_date END) AS first_delivered_on_or_after_asof
FROM {CAND_DB}.dwd_fact_order o
WHERE o.order_status = 'delivered'
  AND o.order_purchase_timestamp < :as_of_ts
