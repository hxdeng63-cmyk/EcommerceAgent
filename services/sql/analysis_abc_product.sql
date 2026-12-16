-- =====================================================================================
-- M6-B1  services/sql/analysis_abc_product.sql  —  abc_product fixed SQL templates (new file)
-- stage=M6-B1  producer_session=session-c77b0dfa-e892-458b-9dc0-ae5e717486b6  actual_turn=2
-- rule_version = analysis_rules_v1 (project rule; not an industry standard)
--
-- Format: "-- @stmt: <name>" starts a statement; comment lines dropped; one SELECT/WITH per
-- statement; every rendered statement passes services/sql_guard.validate_sql BEFORE execution
-- (allowed_views ⊆ f92 objects, app_db=parent db). Objects: dwd_fact_order, dwd_fact_order_item.
--
-- Population (identical predicates everywhere): order_status='delivered' AND
-- order_delivered_customer_date IS NOT NULL AND order_delivered_customer_date < :as_of_ts
-- (actual TIMESTAMP, half-open — B1-ASOF-TIMESTAMP) AND purchase_ts in [start, as_of).
-- Amount = SUM(i.price) WHERE i.price_valid = 1  (M01 caliber; freight/payment never used).
-- Grain: orders are deduplicated by the order-level CTE (one row per order_id), so the item
-- join never multiplies order amounts (B1-CONSERVATION-BASELINE).
-- Unknown key: product_id NULL or '' -> :unknown_sentinel (service whitelist: '(unknown)');
-- keep/exclude policy, ABC 80/95 preceding-cumulative tiering, deterministic ordering
-- (amount DESC, key ASC), zero/negative policy and conservation are applied in the service
-- with exact Decimal arithmetic.
-- =====================================================================================

-- @stmt: abc_rows
-- One row per product key with its delivered valid amount in the window.
WITH delivered AS (
  SELECT o.order_id
  FROM {CAND_DB}.dwd_fact_order o
  WHERE o.order_status = 'delivered'
    AND o.order_delivered_customer_date IS NOT NULL
    AND o.order_delivered_customer_date < :as_of_ts
    AND o.order_purchase_timestamp >= :start_ts
    AND o.order_purchase_timestamp < :as_of_ts
)
SELECT CASE WHEN i.product_id IS NULL OR i.product_id = '' THEN :unknown_sentinel ELSE i.product_id END AS product_key,
       SUM(i.price) AS product_amount
FROM delivered d
JOIN {CAND_DB}.dwd_fact_order_item i ON i.order_id = d.order_id AND i.price_valid = 1
GROUP BY CASE WHEN i.product_id IS NULL OR i.product_id = '' THEN :unknown_sentinel ELSE i.product_id END
ORDER BY product_amount DESC, product_key ASC

-- @stmt: abc_control
-- Independent control (no key grouping): total valid amount and order count over the same
-- predicates, unknown-key amount/count, negative-price witness, purchase floor/ceiling.
SELECT COALESCE(SUM(i.price), 0) AS amount_window,
       COUNT(DISTINCT o.order_id) AS n_orders_window,
       COALESCE(SUM(CASE WHEN i.product_id IS NULL OR i.product_id = '' THEN i.price ELSE 0 END), 0) AS amount_unknown_key,
       COUNT(DISTINCT CASE WHEN i.product_id IS NULL OR i.product_id = '' THEN o.order_id END) AS n_orders_unknown_key,
       SUM(CASE WHEN i.price < 0 THEN 1 ELSE 0 END) AS n_negative_price_rows,
       MIN(o.order_purchase_timestamp) AS min_purchase_ts,
       MAX(o.order_purchase_timestamp) AS max_purchase_ts
FROM {CAND_DB}.dwd_fact_order o
JOIN {CAND_DB}.dwd_fact_order_item i ON i.order_id = o.order_id AND i.price_valid = 1
WHERE o.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_delivered_customer_date < :as_of_ts
  AND o.order_purchase_timestamp >= :start_ts
  AND o.order_purchase_timestamp < :as_of_ts

-- @stmt: abc_missing_ts
-- Anchor reconciliation: valid item amount / order count of delivered-status orders in the
-- window whose delivery timestamp is NULL (excluded from the population).
SELECT COALESCE(SUM(i.price), 0) AS amount_delivered_missing_ts,
       COUNT(DISTINCT o.order_id) AS n_orders_delivered_missing_ts
FROM {CAND_DB}.dwd_fact_order o
JOIN {CAND_DB}.dwd_fact_order_item i ON i.order_id = o.order_id AND i.price_valid = 1
WHERE o.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NULL
  AND o.order_purchase_timestamp >= :start_ts
  AND o.order_purchase_timestamp < :as_of_ts

-- @stmt: abc_time_travel
-- Delivered-status orders purchased in the window that are not observable at as_of.
SELECT COUNT(DISTINCT CASE WHEN o.order_delivered_customer_date IS NULL THEN o.order_id END) AS n_delivered_missing_ts,
       COUNT(DISTINCT CASE WHEN o.order_delivered_customer_date >= :as_of_ts THEN o.order_id END) AS n_delivered_on_or_after_asof,
       MIN(CASE WHEN o.order_delivered_customer_date >= :as_of_ts THEN o.order_delivered_customer_date END) AS first_delivered_on_or_after_asof
FROM {CAND_DB}.dwd_fact_order o
WHERE o.order_status = 'delivered'
  AND o.order_purchase_timestamp >= :start_ts
  AND o.order_purchase_timestamp < :as_of_ts
