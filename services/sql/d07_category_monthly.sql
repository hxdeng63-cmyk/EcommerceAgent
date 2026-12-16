-- D07 新增自有只读 ADS 投影：commerce_dw.ads_v_category_monthly_d07
-- 口径 = 已批 M11（m01 delivered 口径）：delivered 订单 + 桥表 price_valid=1 有效明细（已去重
-- category 桥，(order_id, category) 粒度，无 fanout），按购买自然月 × 类别聚合；
-- 保留 UNKNOWN（translated_flag=-1，仅空品类）与未翻译葡语原名（flag=0）。
-- {TARGET_DB} 由安装脚本按 D06 active pointer（release_gate/active_data_version.json）派生替换，
-- 禁止使用未发布 master 物理数据；数据版本变化须重新生成映射（fail-closed）。
-- 语义来源（不猜列/口径）：etl/d06_transform_dq.py L218-226（m11 实算）+ L632-643（bridge
-- category/translated_flag 定义）；join 侧 ods_orders 等价替换为候选库 dwd_fact_order
-- （order_status/order_purchase_timestamp 逐行拷贝自 ODS）。
-- 本视图为 D07 新增 Schema/metric 证据，不冒充 D06 已批 28 模型对象之一。
CREATE VIEW `commerce_dw`.`ads_v_category_monthly_d07`
(`ym`, `category`, `translated_flag`, `amount`, `month_total`, `share`) AS
SELECT ym, category, MAX(translated_flag) AS translated_flag,
       SUM(item_amount) AS amount,
       SUM(SUM(item_amount)) OVER (PARTITION BY ym) AS month_total,
       SUM(item_amount) / SUM(SUM(item_amount)) OVER (PARTITION BY ym) AS share
FROM (SELECT DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m') AS ym,
             b.category AS category,
             b.translated_flag AS translated_flag,
             b.item_amount AS item_amount
      FROM {TARGET_DB}.bridge_order_category b
      JOIN {TARGET_DB}.dwd_fact_order o ON o.order_id = b.order_id
      WHERE o.order_status = 'delivered') t
GROUP BY ym, category;
