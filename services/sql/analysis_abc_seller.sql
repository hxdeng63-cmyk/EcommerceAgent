-- =====================================================================================
-- M6-B1  services/sql/analysis_abc_seller.sql  —  abc_seller fixed SQL templates (new file)
-- stage=M6-B1  producer_session=session-c77b0dfa-e892-458b-9dc0-ae5e717486b6  actual_turn=2
-- rule_version = analysis_rules_v1 (project rule; not an industry standard)
--
-- Format: "-- @stmt: <name>" starts a statement; comment lines dropped; one SELECT/WITH per
-- statement; every rendered statement passes services/sql_guard.validate_sql BEFORE execution
-- (allowed_views ⊆ f92 objects, app_db=parent db). Objects: dwd_fact_order, dwd_fact_order_item.
--
-- Population and amount: identical to abc_product (delivered observable orders in [start, as_of);
-- SUM(i.price) WHERE price_valid = 1 — the RFM/M01 caliber). Key = dwd_fact_order_item.seller_id
-- (KEY ONLY: no dim_seller / bridge_order_seller / geo — outside the f92 grant; no expansion).
-- Unknown key: seller_id NULL or '' -> :unknown_sentinel ('(unknown)'); keep/exclude policy,
-- 80/95 preceding-cumulative tiering, ordering (amount DESC, key ASC), zero/negative policy and
-- conservation are applied in the service with exact Decimal arithmetic.
-- =====================================================================================

-- @stmt: abc_rows
WITH delivered AS (
  SELECT o.order_id
  FROM {CAND_DB}.dwd_fact_order o
  WHERE o.order_status = 'delivered'
    AND o.order_delivered_customer_date IS NOT NULL
    AND o.order_delivered_customer_date < :as_of_ts
    AND o.order_purchase_timestamp >= :start_ts
    AND o.order_purchase_timestamp < :as_of_ts
)
SELECT CASE WHEN i.seller_id IS NULL OR i.seller_id = '' THEN :unknown_sentinel ELSE i.seller_id END AS seller_key,
       SUM(i.price) AS seller_amount
FROM delivered d
JOIN {CAND_DB}.dwd_fact_order_item i ON i.order_id = d.order_id AND i.price_valid = 1
GROUP BY CASE WHEN i.seller_id IS NULL OR i.seller_id = '' THEN :unknown_sentinel ELSE i.seller_id END
ORDER BY seller_amount DESC, seller_key ASC

-- @stmt: abc_control
SELECT COALESCE(SUM(i.price), 0) AS amount_window,
       COUNT(DISTINCT o.order_id) AS n_orders_window,
       COALESCE(SUM(CASE WHEN i.seller_id IS NULL OR i.seller_id = '' THEN i.price ELSE 0 END), 0) AS amount_unknown_key,
       COUNT(DISTINCT CASE WHEN i.seller_id IS NULL OR i.seller_id = '' THEN o.order_id END) AS n_orders_unknown_key,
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
-- Anchor reconciliation (see analysis_abc_product.sql): excluded NULL-delivery-ts delivered orders.
SELECT COALESCE(SUM(i.price), 0) AS amount_delivered_missing_ts,
       COUNT(DISTINCT o.order_id) AS n_orders_delivered_missing_ts
FROM {CAND_DB}.dwd_fact_order o
JOIN {CAND_DB}.dwd_fact_order_item i ON i.order_id = o.order_id AND i.price_valid = 1
WHERE o.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NULL
  AND o.order_purchase_timestamp >= :start_ts
  AND o.order_purchase_timestamp < :as_of_ts

-- @stmt: abc_time_travel
SELECT COUNT(DISTINCT CASE WHEN o.order_delivered_customer_date IS NULL THEN o.order_id END) AS n_delivered_missing_ts,
       COUNT(DISTINCT CASE WHEN o.order_delivered_customer_date >= :as_of_ts THEN o.order_id END) AS n_delivered_on_or_after_asof,
       MIN(CASE WHEN o.order_delivered_customer_date >= :as_of_ts THEN o.order_delivered_customer_date END) AS first_delivered_on_or_after_asof
FROM {CAND_DB}.dwd_fact_order o
WHERE o.order_status = 'delivered'
  AND o.order_purchase_timestamp >= :start_ts
  AND o.order_purchase_timestamp < :as_of_ts
