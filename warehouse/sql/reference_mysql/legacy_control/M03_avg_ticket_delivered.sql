-- legacy control SQL（原文提取自 DS08 query_results/M03_avg_ticket_delivered.json；executed_at=2026-12-03T00:03:34+08:00）
-- 用途：D04 旧基线重跑控制；不覆写 DS08 旧快照
SELECT SUM(oi.price) / COUNT(DISTINCT o.order_id) AS avg_ticket_brl_ex_freight FROM `olist_order_items` oi JOIN `olist_orders` o ON o.order_id = oi.order_id WHERE o.order_status = 'delivered'
