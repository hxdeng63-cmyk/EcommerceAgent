-- legacy control SQL（原文提取自 DS08 query_results/M01_delivered_orders.json；executed_at=2026-12-03T00:03:33+08:00）
-- 用途：D04 旧基线重跑控制；不覆写 DS08 旧快照
SELECT COUNT(*) AS delivered_orders FROM `olist_orders` WHERE order_status = 'delivered'
