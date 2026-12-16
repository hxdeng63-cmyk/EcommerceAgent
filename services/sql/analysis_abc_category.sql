-- =====================================================================================
-- M6-B1  services/sql/analysis_abc_category.sql  —  abc_category fixed SQL templates (new file)
-- stage=M6-B1  producer_session=session-c77b0dfa-e892-458b-9dc0-ae5e717486b6  actual_turn=2
-- rule_version = analysis_rules_v1 (project rule; not an industry standard)
--
-- Format: "-- @stmt: <name>" starts a statement; comment lines dropped; one SELECT/WITH per
-- statement; every rendered statement passes services/sql_guard.validate_sql BEFORE execution
-- (allowed_views ⊆ f92 objects, app_db=parent db). Objects: dwd_fact_order,
-- bridge_order_category, dwd_fact_order_item (control only).
--
-- bridge_order_category.item_amount — builder trace (read-only witness etl/d06_transform_dq.py
-- L632-643, SHA 12ac80ee…): INSERT ... SELECT i.order_id, <category via dim_product +
-- ods_category_translation; '' -> 'UNKNOWN', translated_flag -1>, SUM(i.price), COUNT(*)
-- FROM dwd_fact_order_item i ... WHERE i.price_valid = 1 GROUP BY i.order_id, cat, translated_flag.
--   => item_amount IS the same price caliber as M01 (SUM(price) WHERE price_valid=1), pre-aggregated
--      at (order_id, category) grain over ALL orders (no status filter). It is NOT a different
--      amount; but it is a derived table, so equivalence is PROVEN at run time, not assumed:
--        abc_grain        : rows == distinct (order_id, category)  (no fanout on join)
--        abc_bridge_total : whole-table Σ item_amount
--        abc_items_total  : whole-table Σ price (price_valid=1)     -> must equal bridge total
--        abc_control      : window Σ item_amount (same predicates)   -> must equal abc_items_control
--      Only if all hold does the service label the category amount "equivalent to the price/M01
--      caliber under identical predicates"; otherwise the mismatch is reported (never called M01).
-- Category rows expose the KEY only (translated_flag semantics documented; no dim_category /
-- English-name join: those objects are outside the f92 grant and no permission is expanded).
-- Unknown key = the builder sentinel 'UNKNOWN' (products without a category); keep/exclude
-- policy as for product/seller.
-- =====================================================================================

-- @stmt: abc_rows
-- One row per category key with its delivered amount in the window.
WITH delivered AS (
  SELECT o.order_id
  FROM {CAND_DB}.dwd_fact_order o
  WHERE o.order_status = 'delivered'
    AND o.order_delivered_customer_date IS NOT NULL
    AND o.order_delivered_customer_date < :as_of_ts
    AND o.order_purchase_timestamp >= :start_ts
    AND o.order_purchase_timestamp < :as_of_ts
)
SELECT b.category AS category_key,
       SUM(b.item_amount) AS category_amount
FROM delivered d
JOIN {CAND_DB}.bridge_order_category b ON b.order_id = d.order_id
GROUP BY b.category
ORDER BY category_amount DESC, category_key ASC

-- @stmt: abc_control
-- Window control over the bridge (same predicates, no key grouping).
SELECT COALESCE(SUM(b.item_amount), 0) AS amount_window,
       COUNT(DISTINCT o.order_id) AS n_orders_window,
       COALESCE(SUM(CASE WHEN b.category = :unknown_sentinel THEN b.item_amount ELSE 0 END), 0) AS amount_unknown_key,
       COUNT(DISTINCT CASE WHEN b.category = :unknown_sentinel THEN o.order_id END) AS n_orders_unknown_key,
       SUM(CASE WHEN b.item_amount < 0 THEN 1 ELSE 0 END) AS n_negative_amount_rows,
       MIN(o.order_purchase_timestamp) AS min_purchase_ts,
       MAX(o.order_purchase_timestamp) AS max_purchase_ts
FROM {CAND_DB}.dwd_fact_order o
JOIN {CAND_DB}.bridge_order_category b ON b.order_id = o.order_id
WHERE o.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_delivered_customer_date < :as_of_ts
  AND o.order_purchase_timestamp >= :start_ts
  AND o.order_purchase_timestamp < :as_of_ts

-- @stmt: abc_items_control
-- Independent window total straight from the items (same predicates) — the caliber proof.
SELECT COALESCE(SUM(i.price), 0) AS amount_window_items,
       COUNT(DISTINCT o.order_id) AS n_orders_window_items
FROM {CAND_DB}.dwd_fact_order o
JOIN {CAND_DB}.dwd_fact_order_item i ON i.order_id = o.order_id AND i.price_valid = 1
WHERE o.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_delivered_customer_date < :as_of_ts
  AND o.order_purchase_timestamp >= :start_ts
  AND o.order_purchase_timestamp < :as_of_ts

-- @stmt: abc_grain
-- Bridge physical grain: one row per (order_id, category) — otherwise the order join would fan out.
SELECT COUNT(*) AS n_bridge_rows,
       COUNT(DISTINCT order_id) AS n_bridge_orders,
       COUNT(DISTINCT CONCAT(order_id, '|', category)) AS n_bridge_order_category,
       COUNT(DISTINCT category) AS n_bridge_categories,
       COALESCE(SUM(item_amount), 0) AS amount_bridge_all
FROM {CAND_DB}.bridge_order_category

-- @stmt: abc_items_total
-- Whole-table item price total (price_valid=1) — equals amount_bridge_all iff the bridge was
-- built from exactly the same item rows (builder caliber witness).
SELECT COALESCE(SUM(price), 0) AS amount_items_all,
       COUNT(*) AS n_item_rows_valid
FROM {CAND_DB}.dwd_fact_order_item
WHERE price_valid = 1

-- @stmt: abc_missing_ts
-- Anchor reconciliation over the bridge: amount / order count of delivered-status orders in the
-- window whose delivery timestamp is NULL (excluded from the category population).
SELECT COALESCE(SUM(b.item_amount), 0) AS amount_delivered_missing_ts,
       COUNT(DISTINCT o.order_id) AS n_orders_delivered_missing_ts
FROM {CAND_DB}.dwd_fact_order o
JOIN {CAND_DB}.bridge_order_category b ON b.order_id = o.order_id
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
