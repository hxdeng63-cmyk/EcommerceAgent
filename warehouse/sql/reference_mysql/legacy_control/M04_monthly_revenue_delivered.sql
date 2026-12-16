-- legacy control SQL（原文提取自 DS08 query_results/M04_monthly_revenue_delivered.json；executed_at=2026-12-03T00:03:34+08:00）
-- 用途：D04 旧基线重跑控制；不覆写 DS08 旧快照
SELECT DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m') AS ym, SUM(oi.price) AS revenue_brl_ex_freight, COUNT(DISTINCT o.order_id) AS delivered_orders, SUM(oi.order_item_id IS NOT NULL) AS item_rows FROM `olist_order_items` oi JOIN `olist_orders` o ON o.order_id = oi.order_id WHERE o.order_status = 'delivered' GROUP BY ym ORDER BY ym
