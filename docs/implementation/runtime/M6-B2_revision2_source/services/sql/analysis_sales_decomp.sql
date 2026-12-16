-- =====================================================================================
-- M6-B2  services/sql/analysis_sales_decomp.sql  —  sales_decomp (new file)
-- stage=M6-B2  producer_session=session-c77b0dfa-e892-458b-9dc0-ae5e717486b6  actual_turn=3
-- rule_version = analysis_rules_v1 (project rule; not an industry standard)
--
-- Format: "-- @stmt: <name>" starts a statement; one SELECT/WITH per statement; every rendered
-- statement passes services/sql_guard.validate_sql BEFORE execution (allowed_views ⊆ f92 ten:
-- dwd_fact_order, bridge_order_category, dwd_fact_order_item; app_db = parent db).
--
-- Semantics: two non-overlapping periods A (base) = [start_a, end_a) and B (current) = [start_b, end_b),
-- both fully observable at as_of (end_b <= as_of). Observation cutoff dwd_fact_order.order_delivered_customer_date
-- < :as_of_ts (actual TIMESTAMP, half-open). Per (category, translated_flag) key AS STORED in
-- bridge_order_category: qty = SUM(item_rows) (valid item rows), amount = SUM(item_amount) — the bridge is the
-- only category source under the f92 grant (dim_product/dim_category are NOT granted), and B1 proved at run
-- time that item_amount == SUM(price) WHERE price_valid=1 and that the (order_id, category) grain is unique.
-- translated_flag is exposed as a separate column (1 = translated English name stored, 0 = untranslated PT
-- original stored, -1 = builder sentinel 'UNKNOWN'); the key is never presented as an English name.
-- The sequential decomposition (volume at base price, then price at current quantity), both period totals
-- reconciled independently, zero/new/lost/unknown classes and the residual are computed in the service with
-- unrounded Decimal arithmetic.
-- =====================================================================================

-- @stmt: sd_period_a
SELECT b.category AS category,
       b.translated_flag AS translated_flag,
       SUM(b.item_rows) AS qty,
       SUM(b.item_amount) AS amount,
       COUNT(DISTINCT o.order_id) AS orders
FROM {CAND_DB}.dwd_fact_order o
JOIN {CAND_DB}.bridge_order_category b ON b.order_id = o.order_id
WHERE o.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_delivered_customer_date < :as_of_ts
  AND o.order_purchase_timestamp >= :start_a_ts
  AND o.order_purchase_timestamp < :end_a_ts
GROUP BY b.category, b.translated_flag

-- @stmt: sd_period_b
SELECT b.category AS category,
       b.translated_flag AS translated_flag,
       SUM(b.item_rows) AS qty,
       SUM(b.item_amount) AS amount,
       COUNT(DISTINCT o.order_id) AS orders
FROM {CAND_DB}.dwd_fact_order o
JOIN {CAND_DB}.bridge_order_category b ON b.order_id = o.order_id
WHERE o.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_delivered_customer_date < :as_of_ts
  AND o.order_purchase_timestamp >= :start_b_ts
  AND o.order_purchase_timestamp < :end_b_ts
GROUP BY b.category, b.translated_flag

-- @stmt: sd_control_a
-- Independent period-A totals straight from items (no category grouping): must equal Σ category rows.
SELECT COALESCE(SUM(i.price), 0) AS amount,
       COUNT(i.order_item_id) AS item_rows,
       COUNT(DISTINCT o.order_id) AS orders
FROM {CAND_DB}.dwd_fact_order o
JOIN {CAND_DB}.dwd_fact_order_item i ON i.order_id = o.order_id AND i.price_valid = 1
WHERE o.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_delivered_customer_date < :as_of_ts
  AND o.order_purchase_timestamp >= :start_a_ts
  AND o.order_purchase_timestamp < :end_a_ts

-- @stmt: sd_control_b
SELECT COALESCE(SUM(i.price), 0) AS amount,
       COUNT(i.order_item_id) AS item_rows,
       COUNT(DISTINCT o.order_id) AS orders
FROM {CAND_DB}.dwd_fact_order o
JOIN {CAND_DB}.dwd_fact_order_item i ON i.order_id = o.order_id AND i.price_valid = 1
WHERE o.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_delivered_customer_date < :as_of_ts
  AND o.order_purchase_timestamp >= :start_b_ts
  AND o.order_purchase_timestamp < :end_b_ts

-- @stmt: sd_time_travel
-- Delivered-status orders purchased in A or B that are NOT observable at as_of — counted per period.
SELECT CASE WHEN o.order_purchase_timestamp < :end_a_ts THEN 'A' ELSE 'B' END AS period,
       COUNT(DISTINCT o.order_id) AS n_not_observable,
       COUNT(DISTINCT CASE WHEN o.order_delivered_customer_date IS NULL THEN o.order_id END) AS n_missing_delivery_ts,
       COUNT(DISTINCT CASE WHEN o.order_delivered_customer_date >= :as_of_ts THEN o.order_id END) AS n_delivered_on_or_after_asof
FROM {CAND_DB}.dwd_fact_order o
WHERE o.order_status = 'delivered'
  AND o.order_purchase_timestamp >= :start_a_ts
  AND o.order_purchase_timestamp < :end_b_ts
  AND (o.order_delivered_customer_date IS NULL OR o.order_delivered_customer_date >= :as_of_ts)
GROUP BY CASE WHEN o.order_purchase_timestamp < :end_a_ts THEN 'A' ELSE 'B' END

-- @stmt: sd_grain
-- Bridge grain witness for [start_a, end_b): rows == distinct (order_id, category) → no fanout on the order join.
SELECT COUNT(*) AS n_bridge_rows,
       COUNT(DISTINCT CONCAT(b.order_id, '|', b.category)) AS n_bridge_order_category
FROM {CAND_DB}.bridge_order_category b
JOIN {CAND_DB}.dwd_fact_order o ON o.order_id = b.order_id
WHERE o.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_delivered_customer_date < :as_of_ts
  AND o.order_purchase_timestamp >= :start_a_ts
  AND o.order_purchase_timestamp < :end_b_ts
  AND (o.order_purchase_timestamp < :end_a_ts OR o.order_purchase_timestamp >= :start_b_ts)
