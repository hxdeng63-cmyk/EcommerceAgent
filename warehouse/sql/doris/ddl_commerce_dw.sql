-- D05 commerce_dw 结构 DDL（round3；D05 对象=28（23 表+5 视图）；另有 D02 探针表 6 张保留未动；Doris 5.7.99；导出=2026-12-03T19:01:50+08:00；来源=SHOW CREATE（与库一致））

-- [bridge_order_category]
CREATE TABLE `bridge_order_category` (
  `order_id` varchar(64) NOT NULL,
  `category` varchar(64) NOT NULL,
  `translated_flag` tinyint NOT NULL DEFAULT "-1",
  `item_amount` decimal(38,8) NULL,
  `item_rows` int NULL
) ENGINE=OLAP
DUPLICATE KEY(`order_id`, `category`)
DISTRIBUTED BY HASH(`order_id`) BUCKETS 3
PROPERTIES (
"replication_allocation" = "tag.location.default: 1",
"min_load_replica_num" = "-1",
"is_being_synced" = "false",
"storage_medium" = "hdd",
"storage_format" = "V2",
"inverted_index_storage_format" = "V3",
"light_schema_change" = "true",
"disable_auto_compaction" = "false",
"group_commit_interval_ms" = "10000",
"group_commit_data_bytes" = "134217728"
);;

-- [bridge_order_seller]
CREATE TABLE `bridge_order_seller` (
  `order_id` varchar(64) NOT NULL,
  `seller_id` varchar(64) NOT NULL,
  `item_amount` decimal(38,8) NULL,
  `item_rows` int NULL
) ENGINE=OLAP
DUPLICATE KEY(`order_id`, `seller_id`)
DISTRIBUTED BY HASH(`order_id`) BUCKETS 3
PROPERTIES (
"replication_allocation" = "tag.location.default: 1",
"min_load_replica_num" = "-1",
"is_being_synced" = "false",
"storage_medium" = "hdd",
"storage_format" = "V2",
"inverted_index_storage_format" = "V3",
"light_schema_change" = "true",
"disable_auto_compaction" = "false",
"group_commit_interval_ms" = "10000",
"group_commit_data_bytes" = "134217728"
);;

-- [dim_category]
CREATE TABLE `dim_category` (
  `category_pt` varchar(64) NOT NULL,
  `category_name` varchar(64) NOT NULL,
  `translated` tinyint NOT NULL
) ENGINE=OLAP
DUPLICATE KEY(`category_pt`)
DISTRIBUTED BY HASH(`category_pt`) BUCKETS 3
PROPERTIES (
"replication_allocation" = "tag.location.default: 1",
"min_load_replica_num" = "-1",
"is_being_synced" = "false",
"storage_medium" = "hdd",
"storage_format" = "V2",
"inverted_index_storage_format" = "V3",
"light_schema_change" = "true",
"disable_auto_compaction" = "false",
"group_commit_interval_ms" = "10000",
"group_commit_data_bytes" = "134217728"
);;

-- [dim_customer]
CREATE TABLE `dim_customer` (
  `customer_id` varchar(64) NOT NULL,
  `customer_unique_id` varchar(64) NULL,
  `customer_zip_code_prefix` varchar(16) NULL,
  `customer_city` varchar(128) NULL,
  `customer_state` varchar(8) NULL
) ENGINE=OLAP
DUPLICATE KEY(`customer_id`)
DISTRIBUTED BY HASH(`customer_id`) BUCKETS 3
PROPERTIES (
"replication_allocation" = "tag.location.default: 1",
"min_load_replica_num" = "-1",
"is_being_synced" = "false",
"storage_medium" = "hdd",
"storage_format" = "V2",
"inverted_index_storage_format" = "V3",
"light_schema_change" = "true",
"disable_auto_compaction" = "false",
"group_commit_interval_ms" = "10000",
"group_commit_data_bytes" = "134217728"
);;

-- [dim_date]
CREATE TABLE `dim_date` (
  `d` date NOT NULL,
  `ym` varchar(7) NOT NULL,
  `month_start` date NOT NULL
) ENGINE=OLAP
DUPLICATE KEY(`d`)
DISTRIBUTED BY HASH(`d`) BUCKETS 3
PROPERTIES (
"replication_allocation" = "tag.location.default: 1",
"min_load_replica_num" = "-1",
"is_being_synced" = "false",
"storage_medium" = "hdd",
"storage_format" = "V2",
"inverted_index_storage_format" = "V3",
"light_schema_change" = "true",
"disable_auto_compaction" = "false",
"group_commit_interval_ms" = "10000",
"group_commit_data_bytes" = "134217728"
);;

-- [dim_geo_zip_state]
CREATE TABLE `dim_geo_zip_state` (
  `zip_prefix` varchar(16) NOT NULL,
  `state` varchar(8) NOT NULL,
  `lat_median` double NULL,
  `lng_median` double NULL,
  `city_mode` varchar(128) NULL,
  `source_rows` int NULL
) ENGINE=OLAP
DUPLICATE KEY(`zip_prefix`, `state`)
DISTRIBUTED BY HASH(`zip_prefix`) BUCKETS 3
PROPERTIES (
"replication_allocation" = "tag.location.default: 1",
"min_load_replica_num" = "-1",
"is_being_synced" = "false",
"storage_medium" = "hdd",
"storage_format" = "V2",
"inverted_index_storage_format" = "V3",
"light_schema_change" = "true",
"disable_auto_compaction" = "false",
"group_commit_interval_ms" = "10000",
"group_commit_data_bytes" = "134217728"
);;

-- [dim_product]
CREATE TABLE `dim_product` (
  `product_id` varchar(64) NOT NULL,
  `product_category_name` varchar(64) NULL,
  `dim_missing_flag` tinyint NULL
) ENGINE=OLAP
DUPLICATE KEY(`product_id`)
DISTRIBUTED BY HASH(`product_id`) BUCKETS 3
PROPERTIES (
"replication_allocation" = "tag.location.default: 1",
"min_load_replica_num" = "-1",
"is_being_synced" = "false",
"storage_medium" = "hdd",
"storage_format" = "V2",
"inverted_index_storage_format" = "V3",
"light_schema_change" = "true",
"disable_auto_compaction" = "false",
"group_commit_interval_ms" = "10000",
"group_commit_data_bytes" = "134217728"
);;

-- [dim_seller]
CREATE TABLE `dim_seller` (
  `seller_id` varchar(64) NOT NULL,
  `seller_zip_code_prefix` varchar(16) NULL,
  `seller_city` varchar(128) NULL,
  `seller_state` varchar(8) NULL
) ENGINE=OLAP
DUPLICATE KEY(`seller_id`)
DISTRIBUTED BY HASH(`seller_id`) BUCKETS 3
PROPERTIES (
"replication_allocation" = "tag.location.default: 1",
"min_load_replica_num" = "-1",
"is_being_synced" = "false",
"storage_medium" = "hdd",
"storage_format" = "V2",
"inverted_index_storage_format" = "V3",
"light_schema_change" = "true",
"disable_auto_compaction" = "false",
"group_commit_interval_ms" = "10000",
"group_commit_data_bytes" = "134217728"
);;

-- [dwd_fact_order]
CREATE TABLE `dwd_fact_order` (
  `order_id` varchar(64) NOT NULL,
  `customer_id` varchar(64) NULL,
  `order_status` varchar(32) NULL,
  `order_purchase_timestamp` datetime NULL,
  `order_delivered_customer_date` datetime NULL,
  `order_estimated_delivery_date` date NULL,
  `item_amount_sum` decimal(38,8) NULL,
  `freight_amount_sum` decimal(38,8) NULL,
  `payment_amount_sum` decimal(38,8) NULL,
  `item_rows` int NULL,
  `payment_rows` int NULL,
  `review_rows` int NULL,
  `rep_review_score` double NULL,
  `has_items` tinyint NULL,
  `has_payments` tinyint NULL,
  `has_reviews` tinyint NULL,
  `quality_flags` varchar(128) NULL,
  `late_flag` tinyint NULL,
  `delivery_duration_days` int NULL,
  `m13_excluded_reason` varchar(32) NULL
) ENGINE=OLAP
DUPLICATE KEY(`order_id`)
DISTRIBUTED BY HASH(`order_id`) BUCKETS 3
PROPERTIES (
"replication_allocation" = "tag.location.default: 1",
"min_load_replica_num" = "-1",
"is_being_synced" = "false",
"storage_medium" = "hdd",
"storage_format" = "V2",
"inverted_index_storage_format" = "V3",
"light_schema_change" = "true",
"disable_auto_compaction" = "false",
"group_commit_interval_ms" = "10000",
"group_commit_data_bytes" = "134217728"
);;

-- [dwd_fact_order_item]
CREATE TABLE `dwd_fact_order_item` (
  `order_id` varchar(64) NOT NULL,
  `order_item_id` int NOT NULL,
  `product_id` varchar(64) NULL,
  `seller_id` varchar(64) NULL,
  `shipping_limit_date` datetime NULL,
  `price` decimal(10,2) NULL,
  `freight_value` decimal(10,2) NULL,
  `price_valid` tinyint NULL,
  `source_file` varchar(128) NOT NULL,
  `source_row_no` int NOT NULL,
  `batch_id` varchar(32) NOT NULL
) ENGINE=OLAP
DUPLICATE KEY(`order_id`, `order_item_id`)
DISTRIBUTED BY HASH(`order_id`) BUCKETS 3
PROPERTIES (
"replication_allocation" = "tag.location.default: 1",
"min_load_replica_num" = "-1",
"is_being_synced" = "false",
"storage_medium" = "hdd",
"storage_format" = "V2",
"inverted_index_storage_format" = "V3",
"light_schema_change" = "true",
"disable_auto_compaction" = "false",
"group_commit_interval_ms" = "10000",
"group_commit_data_bytes" = "134217728"
);;

-- [dwd_fact_payment]
CREATE TABLE `dwd_fact_payment` (
  `order_id` varchar(64) NOT NULL,
  `payment_sequential` int NOT NULL,
  `payment_type` varchar(32) NULL,
  `payment_installments` int NULL,
  `payment_value` decimal(10,2) NULL,
  `payment_value_valid` tinyint NULL,
  `source_file` varchar(64) NULL,
  `source_row_no` int NULL,
  `batch_id` varchar(32) NULL
) ENGINE=OLAP
DUPLICATE KEY(`order_id`, `payment_sequential`)
DISTRIBUTED BY HASH(`order_id`) BUCKETS 3
PROPERTIES (
"replication_allocation" = "tag.location.default: 1",
"min_load_replica_num" = "-1",
"is_being_synced" = "false",
"storage_medium" = "hdd",
"storage_format" = "V2",
"inverted_index_storage_format" = "V3",
"light_schema_change" = "true",
"disable_auto_compaction" = "false",
"group_commit_interval_ms" = "10000",
"group_commit_data_bytes" = "134217728"
);;

-- [dwd_fact_review]
CREATE TABLE `dwd_fact_review` (
  `review_key` varchar(64) NOT NULL,
  `review_id` varchar(64) NULL,
  `order_id` varchar(64) NULL,
  `review_score` int NULL,
  `review_comment_title` varchar(255) NULL,
  `review_comment_message` text NULL,
  `review_creation_date` datetime NULL,
  `review_answer_timestamp` datetime NULL,
  `score_valid` tinyint NULL,
  `source_file` varchar(64) NULL,
  `source_row_no` int NULL,
  `batch_id` varchar(32) NULL
) ENGINE=OLAP
DUPLICATE KEY(`review_key`)
DISTRIBUTED BY HASH(`review_key`) BUCKETS 3
PROPERTIES (
"replication_allocation" = "tag.location.default: 1",
"min_load_replica_num" = "-1",
"is_being_synced" = "false",
"storage_medium" = "hdd",
"storage_format" = "V2",
"inverted_index_storage_format" = "V3",
"light_schema_change" = "true",
"disable_auto_compaction" = "false",
"group_commit_interval_ms" = "10000",
"group_commit_data_bytes" = "134217728"
);;

-- [dws_logistics_monthly_v1]
CREATE TABLE `dws_logistics_monthly_v1` (
  `ym` varchar(7) NOT NULL,
  `late_orders` int NULL,
  `base_orders` int NULL,
  `late_rate_raw` decimal(38,10) NULL
) ENGINE=OLAP
DUPLICATE KEY(`ym`)
DISTRIBUTED BY HASH(`ym`) BUCKETS 3
PROPERTIES (
"replication_allocation" = "tag.location.default: 1",
"min_load_replica_num" = "-1",
"is_being_synced" = "false",
"storage_medium" = "hdd",
"storage_format" = "V2",
"inverted_index_storage_format" = "V3",
"light_schema_change" = "true",
"disable_auto_compaction" = "false",
"group_commit_interval_ms" = "10000",
"group_commit_data_bytes" = "134217728"
);;

-- [dws_sales_monthly_v1]
CREATE TABLE `dws_sales_monthly_v1` (
  `ym` varchar(7) NOT NULL,
  `revenue` decimal(38,8) NULL,
  `orders` int NULL,
  `coverage_status` varchar(32) NULL,
  `comparable` tinyint NULL,
  `mom_pct` decimal(38,10) NULL,
  `policy_version` varchar(64) NULL
) ENGINE=OLAP
UNIQUE KEY(`ym`)
DISTRIBUTED BY HASH(`ym`) BUCKETS 3
PROPERTIES (
"replication_allocation" = "tag.location.default: 1",
"min_load_replica_num" = "-1",
"is_being_synced" = "false",
"storage_medium" = "hdd",
"storage_format" = "V2",
"inverted_index_storage_format" = "V3",
"enable_unique_key_merge_on_write" = "true",
"light_schema_change" = "true",
"disable_auto_compaction" = "false",
"group_commit_interval_ms" = "10000",
"group_commit_data_bytes" = "134217728",
"enable_mow_light_delete" = "false"
);;

-- [ods_category_translation]
CREATE TABLE `ods_category_translation` (
  `product_category_name` varchar(64) NOT NULL,
  `product_category_name_english` varchar(64) NULL
) ENGINE=OLAP
DUPLICATE KEY(`product_category_name`)
DISTRIBUTED BY HASH(`product_category_name`) BUCKETS 3
PROPERTIES (
"replication_allocation" = "tag.location.default: 1",
"min_load_replica_num" = "-1",
"is_being_synced" = "false",
"storage_medium" = "hdd",
"storage_format" = "V2",
"inverted_index_storage_format" = "V3",
"light_schema_change" = "true",
"disable_auto_compaction" = "false",
"group_commit_interval_ms" = "10000",
"group_commit_data_bytes" = "134217728"
);;

-- [ods_customers]
CREATE TABLE `ods_customers` (
  `customer_id` varchar(64) NOT NULL,
  `customer_unique_id` varchar(64) NULL,
  `customer_zip_code_prefix` varchar(16) NULL,
  `customer_city` varchar(128) NULL,
  `customer_state` varchar(8) NULL
) ENGINE=OLAP
DUPLICATE KEY(`customer_id`)
DISTRIBUTED BY HASH(`customer_id`) BUCKETS 3
PROPERTIES (
"replication_allocation" = "tag.location.default: 1",
"min_load_replica_num" = "-1",
"is_being_synced" = "false",
"storage_medium" = "hdd",
"storage_format" = "V2",
"inverted_index_storage_format" = "V3",
"light_schema_change" = "true",
"disable_auto_compaction" = "false",
"group_commit_interval_ms" = "10000",
"group_commit_data_bytes" = "134217728"
);;

-- [ods_geolocation]
CREATE TABLE `ods_geolocation` (
  `geolocation_zip_code_prefix` varchar(16) NOT NULL,
  `geolocation_lat` double NULL,
  `geolocation_lng` double NULL,
  `geolocation_city` varchar(128) NULL,
  `geolocation_state` varchar(8) NULL
) ENGINE=OLAP
DUPLICATE KEY(`geolocation_zip_code_prefix`)
DISTRIBUTED BY HASH(`geolocation_zip_code_prefix`) BUCKETS 3
PROPERTIES (
"replication_allocation" = "tag.location.default: 1",
"min_load_replica_num" = "-1",
"is_being_synced" = "false",
"storage_medium" = "hdd",
"storage_format" = "V2",
"inverted_index_storage_format" = "V3",
"light_schema_change" = "true",
"disable_auto_compaction" = "false",
"group_commit_interval_ms" = "10000",
"group_commit_data_bytes" = "134217728"
);;

-- [ods_order_items]
CREATE TABLE `ods_order_items` (
  `order_id` varchar(64) NOT NULL,
  `order_item_id` int NOT NULL,
  `product_id` varchar(64) NULL,
  `seller_id` varchar(64) NULL,
  `shipping_limit_date` datetime NULL,
  `price` decimal(10,2) NULL,
  `freight_value` decimal(10,2) NULL
) ENGINE=OLAP
DUPLICATE KEY(`order_id`, `order_item_id`)
DISTRIBUTED BY HASH(`order_id`) BUCKETS 3
PROPERTIES (
"replication_allocation" = "tag.location.default: 1",
"min_load_replica_num" = "-1",
"is_being_synced" = "false",
"storage_medium" = "hdd",
"storage_format" = "V2",
"inverted_index_storage_format" = "V3",
"light_schema_change" = "true",
"disable_auto_compaction" = "false",
"group_commit_interval_ms" = "10000",
"group_commit_data_bytes" = "134217728"
);;

-- [ods_order_payments]
CREATE TABLE `ods_order_payments` (
  `order_id` varchar(64) NOT NULL,
  `payment_sequential` int NOT NULL,
  `payment_type` varchar(32) NULL,
  `payment_installments` int NULL,
  `payment_value` decimal(10,2) NULL
) ENGINE=OLAP
DUPLICATE KEY(`order_id`, `payment_sequential`)
DISTRIBUTED BY HASH(`order_id`) BUCKETS 3
PROPERTIES (
"replication_allocation" = "tag.location.default: 1",
"min_load_replica_num" = "-1",
"is_being_synced" = "false",
"storage_medium" = "hdd",
"storage_format" = "V2",
"inverted_index_storage_format" = "V3",
"light_schema_change" = "true",
"disable_auto_compaction" = "false",
"group_commit_interval_ms" = "10000",
"group_commit_data_bytes" = "134217728"
);;

-- [ods_order_reviews]
CREATE TABLE `ods_order_reviews` (
  `review_key` varchar(64) NOT NULL,
  `review_id` varchar(64) NULL,
  `order_id` varchar(64) NULL,
  `review_score` tinyint NULL,
  `review_comment_title` varchar(255) NULL,
  `review_comment_message` text NULL,
  `review_creation_date` datetime NULL,
  `review_answer_timestamp` datetime NULL
) ENGINE=OLAP
DUPLICATE KEY(`review_key`)
DISTRIBUTED BY HASH(`review_key`) BUCKETS 3
PROPERTIES (
"replication_allocation" = "tag.location.default: 1",
"min_load_replica_num" = "-1",
"is_being_synced" = "false",
"storage_medium" = "hdd",
"storage_format" = "V2",
"inverted_index_storage_format" = "V3",
"light_schema_change" = "true",
"disable_auto_compaction" = "false",
"group_commit_interval_ms" = "10000",
"group_commit_data_bytes" = "134217728"
);;

-- [ods_orders]
CREATE TABLE `ods_orders` (
  `order_id` varchar(64) NOT NULL,
  `customer_id` varchar(64) NULL,
  `order_status` varchar(32) NULL,
  `order_purchase_timestamp` datetime NULL,
  `order_approved_at` datetime NULL,
  `order_delivered_carrier_date` datetime NULL,
  `order_delivered_customer_date` datetime NULL,
  `order_estimated_delivery_date` date NULL
) ENGINE=OLAP
DUPLICATE KEY(`order_id`)
DISTRIBUTED BY HASH(`order_id`) BUCKETS 3
PROPERTIES (
"replication_allocation" = "tag.location.default: 1",
"min_load_replica_num" = "-1",
"is_being_synced" = "false",
"storage_medium" = "hdd",
"storage_format" = "V2",
"inverted_index_storage_format" = "V3",
"light_schema_change" = "true",
"disable_auto_compaction" = "false",
"group_commit_interval_ms" = "10000",
"group_commit_data_bytes" = "134217728"
);;

-- [ods_products]
CREATE TABLE `ods_products` (
  `product_id` varchar(64) NOT NULL,
  `product_category_name` varchar(64) NULL,
  `product_name_lenght` int NULL,
  `product_description_lenght` int NULL,
  `product_photos_qty` int NULL,
  `product_weight_g` int NULL,
  `product_length_cm` decimal(10,2) NULL,
  `product_height_cm` decimal(10,2) NULL,
  `product_width_cm` decimal(10,2) NULL
) ENGINE=OLAP
DUPLICATE KEY(`product_id`)
DISTRIBUTED BY HASH(`product_id`) BUCKETS 3
PROPERTIES (
"replication_allocation" = "tag.location.default: 1",
"min_load_replica_num" = "-1",
"is_being_synced" = "false",
"storage_medium" = "hdd",
"storage_format" = "V2",
"inverted_index_storage_format" = "V3",
"light_schema_change" = "true",
"disable_auto_compaction" = "false",
"group_commit_interval_ms" = "10000",
"group_commit_data_bytes" = "134217728"
);;

-- [ods_sellers]
CREATE TABLE `ods_sellers` (
  `seller_id` varchar(64) NOT NULL,
  `seller_zip_code_prefix` varchar(16) NULL,
  `seller_city` varchar(128) NULL,
  `seller_state` varchar(8) NULL
) ENGINE=OLAP
DUPLICATE KEY(`seller_id`)
DISTRIBUTED BY HASH(`seller_id`) BUCKETS 3
PROPERTIES (
"replication_allocation" = "tag.location.default: 1",
"min_load_replica_num" = "-1",
"is_being_synced" = "false",
"storage_medium" = "hdd",
"storage_format" = "V2",
"inverted_index_storage_format" = "V3",
"light_schema_change" = "true",
"disable_auto_compaction" = "false",
"group_commit_interval_ms" = "10000",
"group_commit_data_bytes" = "134217728"
);;

-- [view:ads_v_category_ranking]
CREATE VIEW `ads_v_category_ranking`
(`category`,`amount`,`share`,`rnk`)
 AS SELECT `internal`.`commerce_dw`.`bridge_order_category`.`category`, SUM(`internal`.`commerce_dw`.`bridge_order_category`.`item_amount`) AS `amount`,
           SUM(`internal`.`commerce_dw`.`bridge_order_category`.`item_amount`) / NULLIF(SUM(SUM(`internal`.`commerce_dw`.`bridge_order_category`.`item_amount`)) OVER (), 0) AS `share`,
           RANK() OVER (ORDER BY SUM(`internal`.`commerce_dw`.`bridge_order_category`.`item_amount`) DESC) AS `rnk`
    FROM `internal`.`commerce_dw`.`bridge_order_category`
    GROUP BY `internal`.`commerce_dw`.`bridge_order_category`.`category` ORDER BY `rnk`;;

-- [view:ads_v_sales_overview]
CREATE VIEW `ads_v_sales_overview`
(`ym`,`revenue`,`orders`,`coverage_status`,`comparable`,`m10_mom_pct`,`policy_version`,`avg_order_value`)
 AS SELECT `internal`.`commerce_dw`.`dws_sales_monthly`.`ym`, `internal`.`commerce_dw`.`dws_sales_monthly`.`revenue`, `internal`.`commerce_dw`.`dws_sales_monthly`.`orders`, `internal`.`commerce_dw`.`dws_sales_monthly`.`coverage_status`, `internal`.`commerce_dw`.`dws_sales_monthly`.`comparable`, `internal`.`commerce_dw`.`dws_sales_monthly`.`mom_pct` AS `m10_mom_pct`, `internal`.`commerce_dw`.`dws_sales_monthly`.`policy_version`,
               `internal`.`commerce_dw`.`dws_sales_monthly`.`revenue` / NULLIF(`internal`.`commerce_dw`.`dws_sales_monthly`.`orders`, 0) AS `avg_order_value`
        FROM `internal`.`commerce_dw`.`dws_sales_monthly`
        ORDER BY `internal`.`commerce_dw`.`dws_sales_monthly`.`ym`;;

-- [view:dws_logistics_monthly]
CREATE VIEW `dws_logistics_monthly`
(`ym`,`late_orders`,`base_orders`,`late_rate_raw`)
 AS SELECT `internal`.`commerce_dw`.`dws_logistics_monthly_v1`.`ym`, `internal`.`commerce_dw`.`dws_logistics_monthly_v1`.`late_orders`, `internal`.`commerce_dw`.`dws_logistics_monthly_v1`.`base_orders`, `internal`.`commerce_dw`.`dws_logistics_monthly_v1`.`late_rate_raw` FROM `internal`.`commerce_dw`.`dws_logistics_monthly_v1`;;

-- [view:dws_sales_monthly]
CREATE VIEW `dws_sales_monthly`
(`ym`,`revenue`,`orders`,`coverage_status`,`comparable`,`mom_pct`,`policy_version`)
 AS SELECT `internal`.`commerce_dw`.`dws_sales_monthly_v1`.`ym`, `internal`.`commerce_dw`.`dws_sales_monthly_v1`.`revenue`, `internal`.`commerce_dw`.`dws_sales_monthly_v1`.`orders`, `internal`.`commerce_dw`.`dws_sales_monthly_v1`.`coverage_status`, `internal`.`commerce_dw`.`dws_sales_monthly_v1`.`comparable`, `internal`.`commerce_dw`.`dws_sales_monthly_v1`.`mom_pct`, `internal`.`commerce_dw`.`dws_sales_monthly_v1`.`policy_version`
        FROM `internal`.`commerce_dw`.`dws_sales_monthly_v1`;;

-- [view:v_order_logistics]
CREATE VIEW `v_order_logistics`
(`order_id`,`actual_date`,`estimated_date`,`lag_days`)
 AS SELECT `internal`.`commerce_dw`.`dwd_fact_order`.`order_id`,
    DATE(`internal`.`commerce_dw`.`dwd_fact_order`.`order_delivered_customer_date`) AS `actual_date`, `internal`.`commerce_dw`.`dwd_fact_order`.`order_estimated_delivery_date` AS `estimated_date`,
    DATEDIFF(DATE(`internal`.`commerce_dw`.`dwd_fact_order`.`order_delivered_customer_date`), `internal`.`commerce_dw`.`dwd_fact_order`.`order_estimated_delivery_date`) AS `lag_days`
    FROM `internal`.`commerce_dw`.`dwd_fact_order`
    WHERE `internal`.`commerce_dw`.`dwd_fact_order`.`order_delivered_customer_date` IS NOT NULL AND `internal`.`commerce_dw`.`dwd_fact_order`.`order_estimated_delivery_date` IS NOT NULL;;

-- === D02 探针表（非 D05 所有权；保留未动） ===

-- [d02_probe:d02_acceptance_probe]
CREATE TABLE `d02_acceptance_probe` (
  `id` int NOT NULL,
  `label` varchar(64) NOT NULL,
  `val` double NULL,
  `dt` datetime NULL
) ENGINE=OLAP
DUPLICATE KEY(`id`)
DISTRIBUTED BY HASH(`id`) BUCKETS 3
PROPERTIES (
"replication_allocation" = "tag.location.default: 1",
"min_load_replica_num" = "-1",
"is_being_synced" = "false",
"storage_medium" = "hdd",
"storage_format" = "V2",
"inverted_index_storage_format" = "V3",
"light_schema_change" = "true",
"disable_auto_compaction" = "false",
"group_commit_interval_ms" = "10000",
"group_commit_data_bytes" = "134217728"
);;

-- [d02_probe:d02_review2_probe]
CREATE TABLE `d02_review2_probe` (
  `id` int NOT NULL,
  `label` varchar(64) NOT NULL,
  `val` double NULL,
  `dt` datetime NULL
) ENGINE=OLAP
DUPLICATE KEY(`id`)
DISTRIBUTED BY HASH(`id`) BUCKETS 3
PROPERTIES (
"replication_allocation" = "tag.location.default: 1",
"min_load_replica_num" = "-1",
"is_being_synced" = "false",
"storage_medium" = "hdd",
"storage_format" = "V2",
"inverted_index_storage_format" = "V3",
"light_schema_change" = "true",
"disable_auto_compaction" = "false",
"group_commit_interval_ms" = "10000",
"group_commit_data_bytes" = "134217728"
);;

-- [d02_probe:d02_review2_run_probe]
CREATE TABLE `d02_review2_run_probe` (
  `id` int NOT NULL,
  `label` varchar(64) NOT NULL,
  `val` double NULL,
  `dt` datetime NULL
) ENGINE=OLAP
DUPLICATE KEY(`id`)
DISTRIBUTED BY HASH(`id`) BUCKETS 3
PROPERTIES (
"replication_allocation" = "tag.location.default: 1",
"min_load_replica_num" = "-1",
"is_being_synced" = "false",
"storage_medium" = "hdd",
"storage_format" = "V2",
"inverted_index_storage_format" = "V3",
"light_schema_change" = "true",
"disable_auto_compaction" = "false",
"group_commit_interval_ms" = "10000",
"group_commit_data_bytes" = "134217728"
);;

-- [d02_probe:d02_review3_probe]
CREATE TABLE `d02_review3_probe` (
  `id` int NOT NULL,
  `label` varchar(64) NOT NULL,
  `val` double NULL,
  `dt` datetime NULL
) ENGINE=OLAP
DUPLICATE KEY(`id`)
DISTRIBUTED BY HASH(`id`) BUCKETS 3
PROPERTIES (
"replication_allocation" = "tag.location.default: 1",
"min_load_replica_num" = "-1",
"is_being_synced" = "false",
"storage_medium" = "hdd",
"storage_format" = "V2",
"inverted_index_storage_format" = "V3",
"light_schema_change" = "true",
"disable_auto_compaction" = "false",
"group_commit_interval_ms" = "10000",
"group_commit_data_bytes" = "134217728"
);;

-- [d02_probe:d02_review3_runprobe]
CREATE TABLE `d02_review3_runprobe` (
  `id` int NOT NULL,
  `label` varchar(64) NOT NULL,
  `val` double NULL,
  `dt` datetime NULL
) ENGINE=OLAP
DUPLICATE KEY(`id`)
DISTRIBUTED BY HASH(`id`) BUCKETS 3
PROPERTIES (
"replication_allocation" = "tag.location.default: 1",
"min_load_replica_num" = "-1",
"is_being_synced" = "false",
"storage_medium" = "hdd",
"storage_format" = "V2",
"inverted_index_storage_format" = "V3",
"light_schema_change" = "true",
"disable_auto_compaction" = "false",
"group_commit_interval_ms" = "10000",
"group_commit_data_bytes" = "134217728"
);;

-- [d02_probe:d02_review_probe]
CREATE TABLE `d02_review_probe` (
  `id` int NOT NULL,
  `label` varchar(64) NOT NULL,
  `val` double NULL,
  `dt` datetime NULL
) ENGINE=OLAP
DUPLICATE KEY(`id`)
DISTRIBUTED BY HASH(`id`) BUCKETS 3
PROPERTIES (
"replication_allocation" = "tag.location.default: 1",
"min_load_replica_num" = "-1",
"is_being_synced" = "false",
"storage_medium" = "hdd",
"storage_format" = "V2",
"inverted_index_storage_format" = "V3",
"light_schema_change" = "true",
"disable_auto_compaction" = "false",
"group_commit_interval_ms" = "10000",
"group_commit_data_bytes" = "134217728"
);;
