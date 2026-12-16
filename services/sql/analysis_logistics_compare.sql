-- =====================================================================================
-- M6-B2  services/sql/analysis_logistics_compare.sql  —  logistics_compare
-- stage=M6-B2  revision=2  producer_session=session-c77b0dfa-e892-458b-9dc0-ae5e717486b6  actual_turn=4
-- rule_version = analysis_rules_v2 (review-event observability policy; supersedes r1 analysis_rules_v1 for this tool)
--
-- Format: "-- @stmt: <name>" starts a statement; one SELECT/WITH per statement; every rendered
-- statement passes services/sql_guard.validate_sql BEFORE execution (allowed_views ⊆ f92 ten
-- objects: here m4_v_order_scope + dwd_fact_order + dwd_fact_review; app_db = parent db).
--
-- REVISION 2 (repairs independent review B-1 / root temporal hold):
--  * A review is OBSERVED at as_of iff its response EVENT is observable: review_creation_date AND
--    review_answer_timestamp are both known, creation <= answer, and BOTH are strictly < as_of 00:00:00.
--    Questionnaire creation time alone is NOT a known time for the score. Missing timestamps,
--    contradictory dates and future events (creation or answer on/after as_of) are EXCLUDED and
--    COUNTED (log_review_exclusions) — no fallback invents a known response time.
--  * Eligibility is applied BEFORE the signed D04 representative ordering (score_valid = 1, then
--    nonnull-answer priority, answer DESC, review_key DESC). An earlier eligible answer therefore
--    survives a later ineligible future answer; the whole-history winner is never picked first.
--  * The signed view m4_v_order_scope is used ONLY for order/logistics dimensions (late_group,
--    m13_eligible, purchase_ts, m13_excluded_reason). Its whole-history score fields
--    (rep_review_score_d04 / score_rated) are NOT an as_of-observable rating source and are not read.
--  * Observation cutoff for orders: dwd_fact_order.order_delivered_customer_date < :as_of_ts (actual
--    TIMESTAMP, half-open); purchase window [start, as_of). Groups: late / on_time each with
--    orders_total, rated (has an observed representative), unrated, bad_1_2. Zero rated is NOT a zero
--    bad rate (rate/wilson NULL). Wilson 95% single-group intervals, pp difference and the rated<30
--    exploratory flag are computed in the service. Observational association only — no causal claim.
--  * log_control is an INDEPENDENT formulation (anti-join instead of ROW_NUMBER, same predicates and
--    same eligibility rule) and must reconcile per group with log_groups.
-- =====================================================================================

-- @stmt: log_groups
-- Representative per order = first eligible valid-score event under the signed D04 ordering.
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
SELECT s.late_group AS late_group,
       COUNT(DISTINCT s.order_id) AS orders_total,
       COUNT(DISTINCT rep.order_id) AS rated_orders,
       COUNT(DISTINCT CASE WHEN rep.review_score BETWEEN 1 AND 2 THEN s.order_id END) AS bad_1_2_orders
FROM {CAND_DB}.m4_v_order_scope s
JOIN {CAND_DB}.dwd_fact_order o ON o.order_id = s.order_id
LEFT JOIN rep ON rep.order_id = s.order_id
WHERE s.m13_eligible = 1
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_delivered_customer_date < :as_of_ts
  AND s.purchase_ts >= :start_ts
  AND s.purchase_ts < :as_of_ts
GROUP BY s.late_group

-- @stmt: log_review_exclusions
-- Every review row attached to an m13-eligible observable order in the window, classified by the
-- event policy and by score validity. 'observed' + 'valid_score' rows are the only rating source.
SELECT CASE WHEN r.review_creation_date IS NULL OR r.review_answer_timestamp IS NULL THEN 'unknown_timestamp'
            WHEN r.review_creation_date > r.review_answer_timestamp THEN 'date_contradiction'
            WHEN r.review_creation_date >= :as_of_ts OR r.review_answer_timestamp >= :as_of_ts THEN 'future_event'
            ELSE 'observed' END AS event_status,
       CASE WHEN r.score_valid = 1 THEN 'valid_score' ELSE 'invalid_score' END AS score_class,
       COUNT(*) AS n_review_rows,
       COUNT(DISTINCT r.order_id) AS n_orders
FROM {CAND_DB}.dwd_fact_review r
JOIN {CAND_DB}.m4_v_order_scope s ON s.order_id = r.order_id
JOIN {CAND_DB}.dwd_fact_order o ON o.order_id = s.order_id
WHERE s.m13_eligible = 1
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_delivered_customer_date < :as_of_ts
  AND s.purchase_ts >= :start_ts
  AND s.purchase_ts < :as_of_ts
GROUP BY CASE WHEN r.review_creation_date IS NULL OR r.review_answer_timestamp IS NULL THEN 'unknown_timestamp'
            WHEN r.review_creation_date > r.review_answer_timestamp THEN 'date_contradiction'
            WHEN r.review_creation_date >= :as_of_ts OR r.review_answer_timestamp >= :as_of_ts THEN 'future_event'
            ELSE 'observed' END,
         CASE WHEN r.score_valid = 1 THEN 'valid_score' ELSE 'invalid_score' END

-- @stmt: log_control
-- Independent control: population rebuilt from base tables (no view), late group re-derived, and the
-- representative chosen by an ANTI-JOIN (no eligible valid-score event with a later answer, tie →
-- higher review_key) instead of ROW_NUMBER. Same eligibility rule. Must equal log_groups per group.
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
ev AS (
  SELECT r.order_id, r.review_score, r.review_answer_timestamp, r.review_key
  FROM {CAND_DB}.dwd_fact_review r
  WHERE r.score_valid = 1
    AND r.review_creation_date IS NOT NULL
    AND r.review_answer_timestamp IS NOT NULL
    AND r.review_creation_date <= r.review_answer_timestamp
    AND r.review_creation_date < :as_of_ts
    AND r.review_answer_timestamp < :as_of_ts
),
rep AS (
  SELECT e.order_id, e.review_score
  FROM ev e
  JOIN delivered d ON d.order_id = e.order_id
  WHERE NOT EXISTS (SELECT 1 FROM ev e2 WHERE e2.order_id = e.order_id
                    AND (e2.review_answer_timestamp > e.review_answer_timestamp
                         OR (e2.review_answer_timestamp = e.review_answer_timestamp AND e2.review_key > e.review_key)))
)
SELECT CASE WHEN d.ddate > d.edate THEN 'late' ELSE 'on_time' END AS late_group,
       COUNT(DISTINCT d.order_id) AS orders_total,
       COUNT(DISTINCT rep.order_id) AS rated_orders,
       COUNT(DISTINCT CASE WHEN rep.review_score BETWEEN 1 AND 2 THEN d.order_id END) AS bad_1_2_orders
FROM delivered d
LEFT JOIN rep ON rep.order_id = d.order_id
GROUP BY CASE WHEN d.ddate > d.edate THEN 'late' ELSE 'on_time' END

-- @stmt: log_exclusions
-- Delivered observable orders in the window by (m13_excluded_reason or 'eligible') × is_delivered.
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

-- @stmt: log_review_boundary
-- Boundary witness for the event policy at this as_of (whole DW, not only the window):
--   n_creation_eq_asof / n_answer_eq_asof: events with creation / answer EXACTLY at as_of 00:00:00 (excluded by strict '<');
--   n_creation_date_granular: creation timestamps that are date-granular (== midnight) — creation is NOT a known time for the score;
--   max_observable_answer / min_future_answer: latest observable answer and earliest future answer.
SELECT SUM(CASE WHEN r.review_creation_date = :as_of_ts THEN 1 ELSE 0 END) AS n_creation_eq_asof,
       SUM(CASE WHEN r.review_answer_timestamp = :as_of_ts THEN 1 ELSE 0 END) AS n_answer_eq_asof,
       SUM(CASE WHEN r.review_creation_date = CAST(r.review_creation_date AS DATE) THEN 1 ELSE 0 END) AS n_creation_date_granular,
       COUNT(*) AS n_review_rows_known,
       MAX(CASE WHEN r.review_answer_timestamp < :as_of_ts THEN r.review_answer_timestamp END) AS max_observable_answer,
       MIN(CASE WHEN r.review_answer_timestamp >= :as_of_ts THEN r.review_answer_timestamp END) AS min_future_answer
FROM {CAND_DB}.dwd_fact_review r
WHERE r.review_answer_timestamp IS NOT NULL AND r.review_creation_date IS NOT NULL
