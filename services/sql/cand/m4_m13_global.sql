-- DV-02 候选模板副本：仅将主库视图引用改为 {CAND_DB}.（1 处）；主库 M4 元数据表（m4_review_index_map / m4_review_sanitized_text）引用保留；其余与 services/sql/m4_m13_global.sql 逐字相同。
-- M4 受控统计模板：M13 全局超时率分子/分母 + 排除分解（B-01 修正式）。
-- 分母=M13 合格（SUM(m13_eligible)），96476/96478 为诊断粒度不作分母。
-- 排除数按 excluded_reason 直接计数（与 m13_eligible=1 互斥，不得再要求 eligible=1）；
-- 自洽断言（客户端）：base + missing_delivered + missing_estimated + time_anomaly = delivered_total。
SELECT SUM(o.m13_eligible) AS base_orders,
       COUNT(*) AS delivered_total,
       SUM(CASE WHEN o.m13_eligible = 0 AND o.m13_excluded_reason = 'missing_delivered_date' THEN 1 ELSE 0 END) AS missing_delivered,
       SUM(CASE WHEN o.m13_eligible = 0 AND o.m13_excluded_reason = 'missing_estimated_date' THEN 1 ELSE 0 END) AS missing_estimated,
       SUM(CASE WHEN o.m13_eligible = 0 AND o.m13_excluded_reason = 'time_anomaly' THEN 1 ELSE 0 END) AS time_anomaly,
       SUM(CASE WHEN o.late_group = 'late' THEN 1 ELSE 0 END) AS late_orders
FROM {CAND_DB}.m4_v_order_scope o
WHERE o.is_delivered = 1;
