-- D05 验证查询（业务语句与 doris_model_smoke.py verify 段一致；期望值注释由 scripts/docs/generate_d05_model_docs.py
--   从 d05_model_results.json（expected 独立源，非 DB actual 反推）自动生成——勿手改期望值；复查：--check）
SELECT COUNT(*) FROM commerce_dw.ods_orders;            -- 期望 8
SELECT COUNT(*) FROM commerce_dw.ods_order_items;       -- 期望 13
SELECT COUNT(*) FROM commerce_dw.ods_order_payments;    -- 期望 11
SELECT COUNT(*) FROM commerce_dw.ods_order_reviews;     -- 期望 10
SELECT COUNT(*) FROM commerce_dw.dim_date;              -- 期望 791
SELECT COUNT(*), COUNT(DISTINCT category_pt) FROM commerce_dw.dim_category;  -- 期望 73/73
SELECT COUNT(*), COUNT(DISTINCT product_id) FROM commerce_dw.dim_product;    -- 期望 10/10
SELECT COUNT(*), COUNT(DISTINCT customer_id) FROM commerce_dw.dim_customer;  -- 期望 8/8
SELECT COUNT(*), COUNT(DISTINCT seller_id) FROM commerce_dw.dim_seller;      -- 期望 10/10
SELECT COUNT(*), COUNT(DISTINCT zip_prefix, state) FROM commerce_dw.dim_geo_zip_state; -- 期望 18/18
SELECT COUNT(*) FROM commerce_dw.dwd_fact_order_item;   -- 期望 13
SELECT COUNT(*) FROM commerce_dw.dwd_fact_payment;      -- 期望 11
SELECT COUNT(*) FROM commerce_dw.dwd_fact_review;       -- 期望 10
-- 扇出断言
SELECT COUNT(*) FROM commerce_dw.ods_order_items i JOIN commerce_dw.dim_product p ON p.product_id=i.product_id;  -- =13
SELECT COUNT(*) FROM commerce_dw.ods_order_items i JOIN commerce_dw.dim_seller s ON s.seller_id=i.seller_id;      -- =13
SELECT COUNT(*) FROM commerce_dw.ods_order_items i JOIN commerce_dw.dim_product p ON p.product_id=i.product_id
  JOIN commerce_dw.dim_category c ON c.category_pt=p.product_category_name;  -- =12（非空品类行；空品类经 bridge UNKNOWN）
SELECT COUNT(*) FROM commerce_dw.dwd_fact_order d JOIN commerce_dw.dim_customer c ON c.customer_id=d.customer_id; -- =8
SELECT COUNT(*) FROM commerce_dw.dwd_fact_order d JOIN commerce_dw.dim_date dd ON dd.d=DATE(d.order_purchase_timestamp); -- =8（唯一日键）
-- M13 排除真实计数
SELECT SUM(m13_excluded_reason='missing_date'), SUM(m13_excluded_reason='time_anomaly'),
       SUM(late_flag), SUM(m13_excluded_reason IS NULL)
FROM commerce_dw.dwd_fact_order WHERE order_status='delivered' AND has_items=1;  -- 期望 0/0/1/8（missing/time_anomaly/late/base）
-- DWS/ADS（policy-v2 门禁；小样 sample 标注）
SELECT ym, revenue, orders, coverage_status, comparable, mom_pct, policy_version
FROM commerce_dw.dws_sales_monthly ORDER BY ym;  -- 期望 7 行；2018-08=tail_coverage_unverified/comparable=0/mom_pct=NULL/原额 83.90000000 保留
SELECT category, amount, share, rnk FROM commerce_dw.ads_v_category_ranking ORDER BY rnk;
  -- 期望 9 行；Σshare=0.9999999996；UNKNOWN 7.79000000 rnk 9（仅空品类）
SELECT ym, revenue, orders, coverage_status, comparable, m10_mom_pct, policy_version, avg_order_value
FROM commerce_dw.ads_v_sales_overview ORDER BY ym;  -- 期望 7 行；m10_mom_pct 列（无 mom_rate）

-- 全量守恒守卫（root 衔接）：全体明细→product→category LEFT JOIN+COALESCE UNKNOWN
SELECT COUNT(*) AS n, SUM(COALESCE(i.price,0)) AS sum_price,
  COALESCE(MAX(CASE WHEN c.category_pt IS NULL AND (p.product_category_name IS NULL OR p.product_category_name='') THEN 'UNKNOWN' END),'no_unknown') AS has_unknown,
  COUNT(DISTINCT CASE WHEN c.translated=0 THEN c.category_pt END) AS untranslated_names
FROM commerce_dw.ods_order_items i
LEFT JOIN commerce_dw.dim_product p ON p.product_id=i.product_id
LEFT JOIN commerce_dw.dim_category c ON c.category_pt=p.product_category_name;
-- 期望：n=13（=len(items) 全保留）、sum_price 精确=源 1828.98000000、has_unknown=UNKNOWN（仅空品类）、untranslated_names=2（原名保留）

-- round3 新增断言一（review_key oracle）：键=rk_{sha16}_{ordinal:06d}（已批 0 基，不重编）；
--   对 review_key_source_map.jsonl 的全量逐行比对在 smoke verify 段完成（d05_model_results.json.verify.review_key_oracle），
--   此处断言 SQL 内不变式：期望 10/10/10/10/0/0/0
SELECT (SELECT COUNT(*) FROM commerce_dw.dwd_fact_review) AS dwd_rows,
       (SELECT COUNT(DISTINCT review_key) FROM commerce_dw.dwd_fact_review) AS dwd_uniq,
       (SELECT COUNT(*) FROM commerce_dw.ods_order_reviews) AS ods_rows,
       (SELECT COUNT(DISTINCT review_key) FROM commerce_dw.ods_order_reviews) AS ods_uniq,
       (SELECT COUNT(*) FROM commerce_dw.dwd_fact_review d LEFT JOIN commerce_dw.ods_order_reviews o ON o.review_key=d.review_key WHERE o.review_key IS NULL) AS missing_in_ods,
       (SELECT COUNT(*) FROM commerce_dw.ods_order_reviews o LEFT JOIN commerce_dw.dwd_fact_review d ON o.review_key=d.review_key WHERE d.review_key IS NULL) AS missing_in_dwd,
       (SELECT COUNT(*) FROM commerce_dw.dwd_fact_review WHERE review_key NOT REGEXP '^rk_[0-9a-f]{16}_[0-9]{6}$') AS bad_key_format;

-- round3 新增断言二（item 源追踪）：source_row_no 非空且互异、source_file/batch_id 固定；
--   期望 13/0/13/big_data/olist_order_items_dataset.csv/d05_sample_round
SELECT COUNT(*) AS item_rows,
       SUM(source_row_no IS NULL) AS null_row_no,
       COUNT(DISTINCT source_row_no) AS uniq_row_no,
       MIN(source_file) AS source_file,
       MIN(batch_id) AS batch_id
FROM commerce_dw.dwd_fact_order_item;

-- 附注：geo 源重复全保留（2698 行 / 301 完全重复组、review_id 重复组 0）；幂等=TRUNCATE 自有表重建，两轮逐项相等。
