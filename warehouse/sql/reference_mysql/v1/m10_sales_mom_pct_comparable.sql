-- v1.2: ch7-M10 销售环比（可比策略 v2：样本量 ≥30 且两侧月 coverage_status=full_in_sample）
-- tail_coverage_unverified = 该月 delivered 订单的最大下单日 < 日历天数（履约 cohort 未走完；不声称漏采/成熟度）
-- 任一侧非 full_in_sample → mom=NULL/comparable=false；原金额保留
WITH m0 AS (
    SELECT DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m') AS ym,
           DATE_FORMAT(DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m-01') + INTERVAL -1 MONTH, '%Y-%m') AS prev_ym,
           SUM(oi.price) AS rev,
           COUNT(DISTINCT o.order_id) AS ord_n,
           MAX(DAY(o.order_purchase_timestamp)) AS delivered_max_day
    FROM `olist_order_items` oi
    JOIN `olist_orders` o ON o.order_id = oi.order_id
    WHERE o.order_status = 'delivered' AND oi.price > 0
    GROUP BY ym, prev_ym
), m AS (
    SELECT ym, prev_ym, rev, ord_n, delivered_max_day,
           DAY(LAST_DAY(CONCAT(ym, '-01'))) AS days_in_month
    FROM m0
), st AS (
    SELECT ym, prev_ym, rev, ord_n, delivered_max_day, days_in_month,
           CASE WHEN ord_n < 30 THEN 'sparse'
                WHEN delivered_max_day IS NULL OR delivered_max_day < days_in_month THEN 'tail_coverage_unverified'
                ELSE 'full_in_sample' END AS coverage_status
    FROM m
)
SELECT cur.ym,
       cur.rev AS revenue_this,
       prev.rev AS revenue_prev,
       cur.coverage_status AS cur_coverage_status,
       prev.coverage_status AS prev_coverage_status,
       CASE WHEN prev.ym IS NULL THEN 'missing_prev_month'
            WHEN prev.rev IS NULL OR prev.rev = 0 THEN 'prev_zero_or_null'
            WHEN cur.ord_n < 30 THEN 'cur_sparse_below_threshold'
            WHEN prev.ord_n < 30 THEN 'prev_sparse_below_threshold'
            WHEN cur.coverage_status <> 'full_in_sample' THEN CONCAT('cur_', cur.coverage_status)
            WHEN prev.coverage_status <> 'full_in_sample' THEN CONCAT('prev_', prev.coverage_status)
            ELSE 'comparable' END AS comparability,
       CASE WHEN prev.ym IS NOT NULL AND prev.rev IS NOT NULL AND prev.rev <> 0
              AND cur.ord_n >= 30 AND prev.ord_n >= 30
              AND cur.coverage_status = 'full_in_sample' AND prev.coverage_status = 'full_in_sample'
            THEN (cur.rev - prev.rev) / prev.rev
            ELSE NULL END AS mom_pct
FROM st cur
LEFT JOIN st prev ON prev.ym = cur.prev_ym
ORDER BY cur.ym;
