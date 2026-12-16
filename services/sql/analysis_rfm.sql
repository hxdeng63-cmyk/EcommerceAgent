-- =====================================================================================
-- M6-B1  services/sql/analysis_rfm.sql  —  rfm_segment fixed SQL templates (new file)
-- stage=M6-B1  producer_session=session-c77b0dfa-e892-458b-9dc0-ae5e717486b6  actual_turn=2
-- rule_version = analysis_rules_v1 (project rule; not an industry standard)
--
-- Format: each statement starts with a "-- @stmt: <name>" marker line. Comment lines are
-- dropped by the loader; one statement = one SELECT/WITH (no ";", no placeholders survive
-- rendering). The service renders {CAND_DB} and :params into strictly validated literals,
-- then EVERY rendered statement must pass services/sql_guard.validate_sql(allowed_views ⊆ f92
-- objects, app_db=parent db) BEFORE execution. No GRANT/DDL/DML. Objects: dwd_fact_order,
-- dwd_fact_order_item, dim_customer (all inside the f92 ten-object grant; nothing else).
--
-- Root contract corrections resolved here (M6-B1 revision2 scope):
--  B1-ASOF-TIMESTAMP : observation cutoff uses the actual TIMESTAMP column
--                     dwd_fact_order.order_delivered_customer_date with an explicit
--                     half-open convention  delivered_ts < :as_of_ts  (= as_of 00:00:00).
--                     The DATE-level m4_v_order_scope.delivered_date is NOT used. Deliveries
--                     on/after as_of 00:00:00 (including later the same day) are excluded.
--  B1-LOOKBACK-WINDOW: effective_start = MAX(start, as_of - lookback_days) is computed by the
--                     service and rendered as :eff_start_ts; :start_ts keeps the requested
--                     start so the control SQL can count what the intersection excluded.
--  B1-CONSERVATION-BASELINE: rfm_control is an INDEPENDENT formulation (no GROUP BY customer;
--                     conditional sums over the same predicates) and must reconcile with the
--                     per-customer rows exactly (Decimal). Zero-amount orders are retained by
--                     a non-multiplying LEFT JOIN on an order-level aggregate.
-- Amount caliber (financial rule): M = SUM(i.price) WHERE i.price_valid = 1 over delivered
-- orders — identical to the signed M01 caliber (core8_cand_adapter L185-189). Freight and
-- payment amounts are never used.
-- =====================================================================================

-- @stmt: rfm_rows
-- Per-customer R/F/M over the effective window [eff_start, as_of).
--   R = natural days from last purchase date to as_of (>= 0 because purchase_ts < as_of_ts)
--   F = COUNT(DISTINCT order_id)   (items never inflate F: order_amount is pre-aggregated)
--   M = SUM(valid item price); orders with no valid item stay in the population with M = 0
WITH delivered AS (
  SELECT o.order_id, o.customer_id, o.order_purchase_timestamp AS purchase_ts
  FROM {CAND_DB}.dwd_fact_order o
  WHERE o.order_status = 'delivered'
    AND o.order_delivered_customer_date IS NOT NULL
    AND o.order_delivered_customer_date < :as_of_ts
    AND o.order_purchase_timestamp >= :eff_start_ts
    AND o.order_purchase_timestamp < :as_of_ts
),
order_amount AS (
  SELECT d.order_id, SUM(i.price) AS order_amount
  FROM delivered d
  JOIN {CAND_DB}.dwd_fact_order_item i ON i.order_id = d.order_id AND i.price_valid = 1
  GROUP BY d.order_id
)
SELECT c.customer_unique_id AS customer_unique_id,
       DATEDIFF(:as_of_date, DATE(MAX(d.purchase_ts))) AS R_days,
       COUNT(DISTINCT d.order_id) AS F_orders,
       SUM(COALESCE(a.order_amount, 0)) AS M_amount
FROM delivered d
JOIN {CAND_DB}.dim_customer c ON c.customer_id = d.customer_id
LEFT JOIN order_amount a ON a.order_id = d.order_id
WHERE c.customer_unique_id IS NOT NULL AND c.customer_unique_id <> ''
GROUP BY c.customer_unique_id
ORDER BY c.customer_unique_id

-- @stmt: rfm_control
-- Independent control over the REQUESTED window [start, as_of): same observation + purchase
-- predicates, items joined directly (no order-level aggregate), no GROUP BY customer.
-- Buckets are disjoint by construction:
--   population_bucket          = mapped customer AND purchase_ts >= eff_start  (must == Σ M rows)
--   missing_customer           = customer_unique_id NULL/''                      (excluded, counted)
--   outside_effective_mapped   = mapped customer AND purchase_ts < eff_start     (excluded by lookback)
WITH delivered AS (
  SELECT o.order_id, o.customer_id, o.order_purchase_timestamp AS purchase_ts
  FROM {CAND_DB}.dwd_fact_order o
  WHERE o.order_status = 'delivered'
    AND o.order_delivered_customer_date IS NOT NULL
    AND o.order_delivered_customer_date < :as_of_ts
    AND o.order_purchase_timestamp >= :start_ts
    AND o.order_purchase_timestamp < :as_of_ts
)
SELECT COALESCE(SUM(i.price), 0) AS amount_window,
       COALESCE(SUM(CASE WHEN dc.mapped = 1 AND d.purchase_ts >= :eff_start_ts THEN i.price ELSE 0 END), 0) AS amount_population_bucket,
       COALESCE(SUM(CASE WHEN dc.mapped = 0 THEN i.price ELSE 0 END), 0) AS amount_missing_customer,
       COALESCE(SUM(CASE WHEN dc.mapped = 1 AND d.purchase_ts < :eff_start_ts THEN i.price ELSE 0 END), 0) AS amount_outside_effective_mapped,
       COUNT(DISTINCT d.order_id) AS n_orders_with_items_window,
       COUNT(DISTINCT CASE WHEN dc.mapped = 1 AND d.purchase_ts >= :eff_start_ts THEN d.order_id END) AS n_orders_population_bucket,
       COUNT(DISTINCT CASE WHEN dc.mapped = 0 THEN d.order_id END) AS n_orders_missing_customer,
       COUNT(DISTINCT CASE WHEN dc.mapped = 1 AND d.purchase_ts < :eff_start_ts THEN d.order_id END) AS n_orders_outside_effective_mapped,
       SUM(CASE WHEN i.price < 0 THEN 1 ELSE 0 END) AS n_negative_price_rows
FROM delivered d
JOIN {CAND_DB}.dwd_fact_order_item i ON i.order_id = d.order_id AND i.price_valid = 1
LEFT JOIN (
  SELECT c.customer_id AS customer_id,
         CASE WHEN c.customer_unique_id IS NOT NULL AND c.customer_unique_id <> '' THEN 1 ELSE 0 END AS mapped
  FROM {CAND_DB}.dim_customer c
) dc ON dc.customer_id = d.customer_id

-- @stmt: rfm_orders_window
-- Order-level counts over the requested window WITHOUT the item join (so zero-item orders
-- are visible), plus the purchase floor/ceiling used for the global-anchor predicate test.
SELECT COUNT(DISTINCT o.order_id) AS n_delivered_window,
       COUNT(DISTINCT CASE WHEN dc.mapped = 0 THEN o.order_id END) AS n_orders_missing_customer_window,
       MIN(o.order_purchase_timestamp) AS min_purchase_ts,
       MAX(o.order_purchase_timestamp) AS max_purchase_ts,
       MAX(o.order_delivered_customer_date) AS max_delivered_ts
FROM {CAND_DB}.dwd_fact_order o
LEFT JOIN (
  SELECT c.customer_id AS customer_id,
         CASE WHEN c.customer_unique_id IS NOT NULL AND c.customer_unique_id <> '' THEN 1 ELSE 0 END AS mapped
  FROM {CAND_DB}.dim_customer c
) dc ON dc.customer_id = o.customer_id
WHERE o.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_delivered_customer_date < :as_of_ts
  AND o.order_purchase_timestamp >= :start_ts
  AND o.order_purchase_timestamp < :as_of_ts

-- @stmt: rfm_time_travel
-- Time-travel guard evidence: delivered-status orders purchased inside the requested window
-- that are NOT observable at as_of (delivered on/after as_of_ts, or delivered ts missing).
-- These never enter any population; they are counted here so the exclusion is explicit.
SELECT COUNT(DISTINCT CASE WHEN o.order_delivered_customer_date IS NULL THEN o.order_id END) AS n_delivered_missing_ts,
       COUNT(DISTINCT CASE WHEN o.order_delivered_customer_date >= :as_of_ts THEN o.order_id END) AS n_delivered_on_or_after_asof,
       MIN(CASE WHEN o.order_delivered_customer_date >= :as_of_ts THEN o.order_delivered_customer_date END) AS first_delivered_on_or_after_asof
FROM {CAND_DB}.dwd_fact_order o
WHERE o.order_status = 'delivered'
  AND o.order_purchase_timestamp >= :start_ts
  AND o.order_purchase_timestamp < :as_of_ts

-- @stmt: rfm_missing_ts
-- Anchor reconciliation: valid item amount / order count of delivered-status orders in the
-- requested window whose delivery timestamp is NULL (excluded from every observable population).
-- When no order is delivered on/after as_of and start <= purchase floor, the signed M01/M02
-- anchors MUST equal window + this exclusion (the service proves it instead of assuming it).
SELECT COALESCE(SUM(i.price), 0) AS amount_delivered_missing_ts,
       COUNT(DISTINCT o.order_id) AS n_orders_delivered_missing_ts_with_items
FROM {CAND_DB}.dwd_fact_order o
JOIN {CAND_DB}.dwd_fact_order_item i ON i.order_id = o.order_id AND i.price_valid = 1
WHERE o.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NULL
  AND o.order_purchase_timestamp >= :start_ts
  AND o.order_purchase_timestamp < :as_of_ts

-- @stmt: rfm_grain
-- Physical grain witnesses (no join fanout allowed): one row per order_id / customer_id.
SELECT (SELECT COUNT(*) FROM {CAND_DB}.dwd_fact_order) AS n_order_rows,
       (SELECT COUNT(DISTINCT order_id) FROM {CAND_DB}.dwd_fact_order) AS n_order_ids,
       (SELECT COUNT(*) FROM {CAND_DB}.dim_customer) AS n_customer_rows,
       (SELECT COUNT(DISTINCT customer_id) FROM {CAND_DB}.dim_customer) AS n_customer_ids
