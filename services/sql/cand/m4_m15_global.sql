-- DV-02 候选模板副本：仅将主库视图引用改为 {CAND_DB}.（1 处）；主库 M4 元数据表（m4_review_index_map / m4_review_sanitized_text）引用保留；其余与 services/sql/m4_m15_global.sql 逐字相同。
-- M4 受控统计模板：M15 全局代表评分均值（C12 交叉校验；不是差评率）。
SELECT COUNT(*) AS orders_with_representative,
       AVG(o.rep_review_score_d04) AS avg_rep_score_raw
FROM {CAND_DB}.m4_v_order_scope o
WHERE o.score_rated = 1;
