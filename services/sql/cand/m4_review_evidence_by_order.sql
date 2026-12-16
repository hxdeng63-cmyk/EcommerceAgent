-- DV-02 候选模板副本：仅将主库视图引用改为 {CAND_DB}.（1 处）；主库 M4 元数据表（m4_review_index_map / m4_review_sanitized_text）引用保留；其余与 services/sql/m4_review_evidence_by_order.sql 逐字相同。
-- M4 受控模板：评论证据按订单候选（review_key 级取证；text/index 本阶段 NOT READY 如实列 0/NULL）。
-- {ORDER_KEYS} 由渲染器以 ^[0-9a-f]{32}$ 白名单校验后填充（SQL 候选约束先行，不做全库取证）。
SELECT review_key, review_id, order_id, review_score,
       review_creation_date, review_answer_timestamp,
       index_doc_id, index_chunk_id, index_version, index_data_version,
       sanitized_text, index_ready, text_ready
FROM {CAND_DB}.m4_v_review_evidence
WHERE order_id IN ({ORDER_KEYS});
