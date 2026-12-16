-- v1.1: ch7-M01 商品销售额（delivered+有效明细；SUM(price) 不含运费；存储未舍入）
SELECT SUM(oi.price) AS goods_revenue_brl
FROM `olist_order_items` oi
JOIN `olist_orders` o ON o.order_id = oi.order_id
WHERE o.order_status = 'delivered'
  AND oi.price > 0;
