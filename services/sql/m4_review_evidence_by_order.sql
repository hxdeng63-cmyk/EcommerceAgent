-- M4 受控模板：评论证据按订单候选（review_key 级取证；text/index 本阶段 NOT READY 如实列 0/NULL）。
-- {ORDER_KEYS} 由渲染器以 ^[0-9a-f]{32}$ 白名单校验后填充（SQL 候选约束先行，不做全库取证）。
SELECT review_key, review_id, order_id, review_score,
       review_creation_date, review_answer_timestamp,
       index_doc_id, index_chunk_id, index_version, index_data_version,
       sanitized_text, index_ready, text_ready
FROM commerce_dw.m4_v_review_evidence
WHERE order_id IN ({ORDER_KEYS});
