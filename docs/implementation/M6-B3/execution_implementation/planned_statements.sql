-- M6-B3 revision3 planned statements (NOT executed; root/admin only under a future exact initialization permit)
-- [db_exists] (preflight)
SHOW DATABASES LIKE 'commerce_kb514_reviews_m6v1';

-- [tables_exist] (preflight)
SHOW TABLES FROM `commerce_kb514_reviews_m6v1`;

-- [users_exist] (preflight)
SELECT user, host FROM mysql.user WHERE user IN ('commerce_kb514_m6ro','commerce_kb514_m6rw');

-- [create_db] (init)
CREATE DATABASE `commerce_kb514_reviews_m6v1`;

-- [create_text] (init)
CREATE TABLE `commerce_kb514_reviews_m6v1`.`m6_review_text_v2` (corpus_version CHAR(64) NOT NULL, review_key VARCHAR(64) NOT NULL, sanitized_text TEXT NOT NULL, sanitized_version VARCHAR(64) NOT NULL, text_sha256 CHAR(64) NOT NULL, source_data_version CHAR(64) NOT NULL, dw_parent_data_version CHAR(64) NOT NULL, batch_index INT NOT NULL, updated_at DATETIME NOT NULL) ENGINE=OLAP UNIQUE KEY(corpus_version, review_key) DISTRIBUTED BY HASH(`review_key`) BUCKETS 10 PROPERTIES('replication_num'='1');

-- [create_map] (init)
CREATE TABLE `commerce_kb514_reviews_m6v1`.`m6_review_index_map_v2` (index_version CHAR(64) NOT NULL, corpus_version CHAR(64) NOT NULL, review_key VARCHAR(64) NOT NULL, order_id VARCHAR(64), doc_id VARCHAR(64), chunk_id VARCHAR(64), dataset_id VARCHAR(64), status VARCHAR(16) NOT NULL, updated_at DATETIME NOT NULL) ENGINE=OLAP UNIQUE KEY(index_version, corpus_version, review_key) DISTRIBUTED BY HASH(`review_key`) BUCKETS 10 PROPERTIES('replication_num'='1');

-- [grant_reader] (init)
GRANT SELECT_PRIV ON `commerce_kb514_reviews_m6v1`.`m6_review_text_v2` TO 'commerce_kb514_m6ro'@'172.20.0.1'; GRANT SELECT_PRIV ON `commerce_kb514_reviews_m6v1`.`m6_review_index_map_v2` TO 'commerce_kb514_m6ro'@'172.20.0.1';

-- [grant_writer] (init)
GRANT LOAD_PRIV ON `commerce_kb514_reviews_m6v1`.`m6_review_text_v2` TO 'commerce_kb514_m6rw'@'172.20.0.1'; GRANT LOAD_PRIV ON `commerce_kb514_reviews_m6v1`.`m6_review_index_map_v2` TO 'commerce_kb514_m6rw'@'172.20.0.1';

-- [show_grants_reader] (init)
SHOW ALL GRANTS FOR 'commerce_kb514_m6ro'@'172.20.0.1';

-- [show_grants_writer] (init)
SHOW ALL GRANTS FOR 'commerce_kb514_m6rw'@'172.20.0.1';
