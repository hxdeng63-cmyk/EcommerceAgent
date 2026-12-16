-- D05 小样装载（可复现入口：python -X utf8 scripts/smoke/doris_model_smoke.py）
-- 幂等：先 TRUNCATE 自有表；凭据仅从 deploy/doris/.env.local 读取

-- TRUNCATE 清单（仅 D05 自有样本表）：
TRUNCATE TABLE commerce_dw.ods_orders;
TRUNCATE TABLE commerce_dw.ods_order_items;
TRUNCATE TABLE commerce_dw.ods_order_payments;
TRUNCATE TABLE commerce_dw.ods_order_reviews;
TRUNCATE TABLE commerce_dw.ods_customers;
TRUNCATE TABLE commerce_dw.ods_products;
TRUNCATE TABLE commerce_dw.ods_sellers;
TRUNCATE TABLE commerce_dw.ods_geolocation;
TRUNCATE TABLE commerce_dw.ods_category_translation;
TRUNCATE TABLE commerce_dw.dwd_fact_order;
TRUNCATE TABLE commerce_dw.dwd_fact_order_item;
TRUNCATE TABLE commerce_dw.dwd_fact_payment;
TRUNCATE TABLE commerce_dw.dwd_fact_review;
TRUNCATE TABLE commerce_dw.dim_date;
TRUNCATE TABLE commerce_dw.dim_category;
TRUNCATE TABLE commerce_dw.dim_product;
TRUNCATE TABLE commerce_dw.dim_customer;
TRUNCATE TABLE commerce_dw.dim_seller;
TRUNCATE TABLE commerce_dw.dim_geo_zip_state;
TRUNCATE TABLE commerce_dw.bridge_order_category;
TRUNCATE TABLE commerce_dw.bridge_order_seller;
TRUNCATE TABLE commerce_dw.dws_sales_monthly_v1;
TRUNCATE TABLE commerce_dw.dws_logistics_monthly_v1;

-- 3 类 DWD 建表（增量 IF NOT EXISTS）：
"""CREATE TABLE IF NOT EXISTS commerce_dw.dwd_fact_order_item (
        order_id VARCHAR(64) NOT NULL, order_item_id INT NOT NULL, product_id VARCHAR(64),
        seller_id VARCHAR(64), shipping_limit_date DATETIME, price DECIMAL(10,2), freight_value DECIMAL(10,2),
        price_valid TINYINT, source_file VARCHAR(64), source_row_no INT, batch_id VARCHAR(32))
        ENGINE=OLAP DUPLICATE KEY(order_id, order_item_id) DISTRIBUTED BY HASH(`order_id`) BUCKETS 3
        PROPERTIES('replication_num'='1')""";

"""CREATE TABLE IF NOT EXISTS commerce_dw.dwd_fact_payment (
        order_id VARCHAR(64) NOT NULL, payment_sequential INT NOT NULL, payment_type VARCHAR(32),
        payment_installments INT, payment_value DECIMAL(10,2), payment_value_valid TINYINT,
        source_file VARCHAR(64), source_row_no INT, batch_id VARCHAR(32))
        ENGINE=OLAP DUPLICATE KEY(order_id, payment_sequential) DISTRIBUTED BY HASH(`order_id`) BUCKETS 3
        PROPERTIES('replication_num'='1')""";

"""CREATE TABLE IF NOT EXISTS commerce_dw.dwd_fact_review (
        review_key VARCHAR(64) NOT NULL, review_id VARCHAR(64), order_id VARCHAR(64),
        review_score INT NULL, review_comment_title VARCHAR(255), review_comment_message TEXT,
        review_creation_date DATETIME, review_answer_timestamp DATETIME, score_valid TINYINT,
        source_file VARCHAR(64), source_row_no INT, batch_id VARCHAR(32))
        ENGINE=OLAP DUPLICATE KEY(review_key) DISTRIBUTED BY HASH(`review_key`) BUCKETS 3
        PROPERTIES('replication_num'='1')""";

-- 装载：ODS/维/桥 = 行集 INSERT；dwd_fact_order = 源派生（预聚合+代表评分+late_flag/delivery_duration_days/m13_excluded_reason）；
-- dws_sales_monthly_v1 = INSERT SELECT 聚合后按 policy-v2 回填 coverage_status/comparable/mom_pct（月状态源=D04 monthly_coverage_status.json）；UNIQUE KEY(ym)。
