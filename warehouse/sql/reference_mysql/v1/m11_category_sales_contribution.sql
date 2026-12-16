-- v1.1: ch7-M11 品类销售贡献（含 UNKNOWN；类别金额和=总金额；跨月 Δshare 确定公式，零变化显式 0）
WITH base AS (
    SELECT DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m') AS ym,
           oi.order_id,
           oi.price,
           CASE WHEN COALESCE(p.product_category_name, '') = '' THEN 'UNKNOWN'
                WHEN t.product_category_name_english IS NOT NULL THEN t.product_category_name_english
                ELSE p.product_category_name END AS category
    FROM `olist_order_items` oi
    JOIN `olist_orders` o ON o.order_id = oi.order_id
    LEFT JOIN `olist_products` p ON p.product_id = oi.product_id
    LEFT JOIN `olist_category_translation` t ON t.product_category_name = p.product_category_name
    WHERE o.order_status = 'delivered' AND oi.price > 0
), cat AS (
    SELECT ym, category, SUM(price) AS cat_rev
    FROM base GROUP BY ym, category
), tot AS (
    SELECT ym, SUM(price) AS total_rev FROM base GROUP BY ym
), share AS (
    SELECT c.ym, c.category, c.cat_rev, t.total_rev, c.cat_rev / t.total_rev AS share,
           DATE_FORMAT(DATE_FORMAT(CONCAT(c.ym, '-01') + INTERVAL -1 MONTH, '%Y-%m-01'), '%Y-%m') AS prev_ym
    FROM cat c JOIN tot t ON t.ym = c.ym
)
SELECT s.ym, s.category, s.cat_rev, s.total_rev, s.share,
       p.share AS share_prev,
       CASE WHEN p.share IS NULL THEN NULL
            WHEN p.share = s.share THEN 0
            ELSE s.share - p.share END AS delta_share_pp
FROM share s
LEFT JOIN share p ON p.ym = s.prev_ym AND p.category = s.category
ORDER BY s.ym, s.category;
