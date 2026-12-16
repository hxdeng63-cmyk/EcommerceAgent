-- v1.1: ch7-M04 商品客单价 = M01/M02（分母 0 → NULL，§7.1）
SELECT SUM(oi.price) / NULLIF(COUNT(DISTINCT o.order_id), 0) AS avg_order_value_brl
FROM `olist_order_items` oi
JOIN `olist_orders` o ON o.order_id = oi.order_id
WHERE o.order_status = 'delivered'
  AND oi.price > 0;
