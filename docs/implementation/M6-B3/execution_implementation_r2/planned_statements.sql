-- M6-B3 r4 planned statements (NOT executed in this phase; admin under a future exact initialize permit)
-- parameter binding: mysql.connector %s (the connector quotes string parameters; never write '%s')
-- [ddl_db] DDL (root/admin (later grant))
CREATE DATABASE `commerce_kb514_reviews_m6v1`;

-- [ddl_text] DDL (root/admin (later grant))
CREATE TABLE `commerce_kb514_reviews_m6v1`.`m6_review_text_v2` (
  corpus_version CHAR(64) NOT NULL, review_key VARCHAR(64) NOT NULL, sanitized_text TEXT NOT NULL,
  sanitized_version VARCHAR(64) NOT NULL, text_sha256 CHAR(64) NOT NULL, source_data_version CHAR(64) NOT NULL,
  dw_parent_data_version CHAR(64) NOT NULL, batch_index INT NOT NULL, updated_at DATETIME NOT NULL
) ENGINE=OLAP UNIQUE KEY(corpus_version, review_key) DISTRIBUTED BY HASH(`review_key`) BUCKETS 10 PROPERTIES('replication_num'='1');

-- [ddl_map] DDL (root/admin (later grant))
CREATE TABLE `commerce_kb514_reviews_m6v1`.`m6_review_index_map_v2` (
  index_version CHAR(64) NOT NULL, corpus_version CHAR(64) NOT NULL, review_key VARCHAR(64) NOT NULL, order_id VARCHAR(64),
  doc_id VARCHAR(64), chunk_id VARCHAR(64), dataset_id VARCHAR(64), status VARCHAR(16) NOT NULL, updated_at DATETIME NOT NULL
) ENGINE=OLAP UNIQUE KEY(index_version, corpus_version, review_key) DISTRIBUTED BY HASH(`review_key`) BUCKETS 10 PROPERTIES('replication_num'='1');

-- [accounts] DDL (root/admin (later grant))
CREATE USER 'commerce_kb514_m6ro'@'172.20.0.1' IDENTIFIED BY '<POLICY-PLACEHOLDER-READER>';
CREATE USER 'commerce_kb514_m6rw'@'172.20.0.1' IDENTIFIED BY '<POLICY-PLACEHOLDER-WRITER>';

-- [grant_reader] GRANT (root/admin (later grant))
GRANT SELECT_PRIV ON `commerce_kb514_reviews_m6v1`.`m6_review_text_v2` TO 'commerce_kb514_m6ro'@'172.20.0.1'; GRANT SELECT_PRIV ON `commerce_kb514_reviews_m6v1`.`m6_review_index_map_v2` TO 'commerce_kb514_m6ro'@'172.20.0.1';

-- [grant_writer] GRANT (root/admin (later grant))
GRANT LOAD_PRIV ON `commerce_kb514_reviews_m6v1`.`m6_review_text_v2` TO 'commerce_kb514_m6rw'@'172.20.0.1'; GRANT LOAD_PRIV ON `commerce_kb514_reviews_m6v1`.`m6_review_index_map_v2` TO 'commerce_kb514_m6rw'@'172.20.0.1';

-- [verify_grants_reader] READBACK (SELECT_PRIV meta) (root/admin (later grant))
SHOW ALL GRANTS FOR 'commerce_kb514_m6ro'@'172.20.0.1';

-- [verify_grants_writer] READBACK (SELECT_PRIV meta) (root/admin (later grant))
SHOW ALL GRANTS FOR 'commerce_kb514_m6rw'@'172.20.0.1';
