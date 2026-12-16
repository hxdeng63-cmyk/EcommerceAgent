-- v1.1: ch7-M02 有效订单量（delivered 且有效明细；口径≠旧 M01_delivered_orders）
SELECT COUNT(DISTINCT o.order_id) AS valid_delivered_orders
FROM `olist_orders` o
WHERE o.order_status = 'delivered'
  AND EXISTS (SELECT 1 FROM `olist_order_items` oi WHERE oi.order_id = o.order_id AND oi.price > 0);
