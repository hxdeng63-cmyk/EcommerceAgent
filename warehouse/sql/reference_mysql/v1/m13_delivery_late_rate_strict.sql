-- v1.1: ch7-M13 配送超时率（严格版：固定解析+三类排除计数+分母分子；自然日 DATE 比较）
SELECT
    SUM(CASE WHEN flt.reason IS NULL AND DATE(flt.dc) > DATE(flt.ed) THEN 1 ELSE 0 END) AS late_orders,
    SUM(CASE WHEN flt.reason IS NULL THEN 1 ELSE 0 END) AS base_orders,
    SUM(CASE WHEN flt.reason = 'missing_date' THEN 1 ELSE 0 END) AS excluded_missing_date,
    SUM(CASE WHEN flt.reason = 'unparsable_date' THEN 1 ELSE 0 END) AS excluded_unparsable_date,
    SUM(CASE WHEN flt.reason = 'time_anomaly' THEN 1 ELSE 0 END) AS excluded_time_anomaly
FROM (
    SELECT o.order_delivered_customer_date AS dc,
           o.order_estimated_delivery_date AS ed,
           o.order_purchase_timestamp AS pur,
           CASE
               WHEN o.order_delivered_customer_date IS NULL OR o.order_estimated_delivery_date IS NULL
                   THEN 'missing_date'
               WHEN o.order_delivered_customer_date < o.order_purchase_timestamp
                   THEN 'time_anomaly'
               ELSE NULL END AS reason
    FROM `olist_orders` o
    WHERE o.order_status = 'delivered'
      AND EXISTS (SELECT 1 FROM `olist_order_items` oi WHERE oi.order_id = o.order_id AND oi.price > 0)
) flt
WHERE flt.reason IS NULL OR flt.reason IN ('missing_date', 'time_anomaly');
