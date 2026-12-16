-- M4-02 自有元数据空间表（operator 写；应用只读投影经 m4_v_review_evidence）。
-- 本阶段建空表：03 阶段才加载小样（DS02 已规则脱敏文本），不靠空值冒称索引完成。
-- review_key 源 = D6 dwd_fact_review.review_key（rk_{src16}_{ordinal:06d}）。
-- DUP 表不指定聚合类型（Doris 限制：非键列不得带 REPLACE 等）。
CREATE TABLE IF NOT EXISTS `commerce_dw`.`m4_review_index_map`
(`review_key` VARCHAR(64) NOT NULL COMMENT '',
 `order_id` VARCHAR(64),
 `doc_id` VARCHAR(128),
 `chunk_id` VARCHAR(128),
 `dataset_id` VARCHAR(128),
 `index_version` VARCHAR(64),
 `data_version` VARCHAR(128),
 `updated_at` DATETIME
) ENGINE=OLAP
DUPLICATE KEY(`review_key`)
DISTRIBUTED BY HASH(`review_key`) BUCKETS 3
PROPERTIES ("replication_num" = "1");

CREATE TABLE IF NOT EXISTS `commerce_dw`.`m4_review_sanitized_text`
(`review_key` VARCHAR(64) NOT NULL COMMENT '',
 `sanitized_text` TEXT,
 `sanitized_version` VARCHAR(64),
 `data_version` VARCHAR(128),
 `updated_at` DATETIME
) ENGINE=OLAP
DUPLICATE KEY(`review_key`)
DISTRIBUTED BY HASH(`review_key`) BUCKETS 3
PROPERTIES ("replication_num" = "1");
