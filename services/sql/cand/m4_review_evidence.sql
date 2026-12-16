-- DV-02 候选模板副本：仅将主库视图引用改为 {CAND_DB}.（1 处）；主库 M4 元数据表（m4_review_index_map / m4_review_sanitized_text）引用保留；其余与 services/sql/m4_review_evidence.sql 逐字相同。
-- M4-02 自有只读投影：{CAND_DB}.m4_v_review_evidence（评论证据映射；text/index 本阶段 NOT READY）
-- 边界：不暴露 D6 原文列（review_comment_title/review_comment_message 不出本视图——DS02 脱敏文本
-- 与 D6 原文不同，原文不得直接暴露/上传）；脱敏文本与索引映射来自 M4 自有元数据表（operator 写），
-- 本阶段为空表 → index_ready/text_ready=0，如实标 NOT READY（G4 未放行）。
-- {TARGET_DB} 由安装脚本按 D06 active pointer 派生替换。
CREATE VIEW `commerce_dw`.`m4_v_review_evidence`
(`review_key`, `review_id`, `order_id`, `review_score`,
 `review_creation_date`, `review_answer_timestamp`,
 `index_doc_id`, `index_chunk_id`, `index_version`, `index_data_version`,
 `sanitized_text`, `index_ready`, `text_ready`) AS
SELECT r.review_key, r.review_id, r.order_id, r.review_score,
       r.review_creation_date, r.review_answer_timestamp,
       m.doc_id AS index_doc_id, m.chunk_id AS index_chunk_id,
       m.index_version, m.data_version AS index_data_version,
       t.sanitized_text,
       CASE WHEN m.review_key IS NOT NULL THEN 1 ELSE 0 END AS index_ready,
       CASE WHEN t.review_key IS NOT NULL THEN 1 ELSE 0 END AS text_ready
FROM {TARGET_DB}.dwd_fact_review r
LEFT JOIN `commerce_dw`.m4_review_index_map m ON m.review_key = r.review_key
LEFT JOIN `commerce_dw`.m4_review_sanitized_text t ON t.review_key = r.review_key;
