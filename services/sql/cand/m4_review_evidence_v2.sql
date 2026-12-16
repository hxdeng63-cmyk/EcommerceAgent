-- DV-02 候选模板副本：仅将主库视图引用改为 {CAND_DB}.（1 处）；主库 M4 元数据表（m4_review_index_map / m4_review_sanitized_text）引用保留；其余与 services/sql/m4_review_evidence_v2.sql 逐字相同。
-- M4-03 新增 v2 只读投影：{CAND_DB}.m4_v_review_evidence_v2（root 显式授权的版本化新增）
-- 目的：补 wrong-text-version 读取面——在 02 已批 v1 视图（13 列，字节不动）之外新增本视图；
-- 兼容原 13 列（列名/顺序一致），追加 3 个真实列：text_data_version / sanitized_version / index_dataset_id。
-- 无文本行（LEFT JOIN 未命中）三列及 sanitized_text 为 NULL（明确 NULL，不造值）；
-- index 未装载行 doc/chunk/dataset_id 为 NULL → index_ready=0（04 才真实生成，03 不写假 active）。
-- {TARGET_DB} 由安装脚本按 D06 active pointer 派生替换；数据版本变化须重装（fail-closed）。
CREATE VIEW `commerce_dw`.`m4_v_review_evidence_v2`
(`review_key`, `review_id`, `order_id`, `review_score`,
 `review_creation_date`, `review_answer_timestamp`,
 `index_doc_id`, `index_chunk_id`, `index_version`, `index_data_version`,
 `sanitized_text`, `index_ready`, `text_ready`,
 `text_data_version`, `sanitized_version`, `index_dataset_id`) AS
SELECT r.review_key, r.review_id, r.order_id, r.review_score,
       r.review_creation_date, r.review_answer_timestamp,
       m.doc_id AS index_doc_id, m.chunk_id AS index_chunk_id,
       m.index_version, m.data_version AS index_data_version,
       t.sanitized_text,
       CASE WHEN m.review_key IS NOT NULL THEN 1 ELSE 0 END AS index_ready,
       CASE WHEN t.review_key IS NOT NULL THEN 1 ELSE 0 END AS text_ready,
       t.data_version AS text_data_version,
       t.sanitized_version,
       m.dataset_id AS index_dataset_id
FROM {TARGET_DB}.dwd_fact_review r
LEFT JOIN `commerce_dw`.m4_review_index_map m ON m.review_key = r.review_key
LEFT JOIN `commerce_dw`.m4_review_sanitized_text t ON t.review_key = r.review_key;
