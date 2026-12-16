-- v1.1: ch7-M01 月度聚合扩展（purchase 自然月；缺月无行）
SELECT DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m') AS ym,
       SUM(oi.price) AS goods_revenue_brl,
       COUNT(DISTINCT o.order_id) AS orders
FROM `olist_order_items` oi
JOIN `olist_orders` o ON o.order_id = oi.order_id
WHERE o.order_status = 'delivered' AND oi.price > 0
GROUP BY DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m')
ORDER BY ym;
