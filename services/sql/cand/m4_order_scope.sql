-- DV-02 候选模板副本：仅将主库视图引用改为 {CAND_DB}.（1 处）；主库 M4 元数据表（m4_review_index_map / m4_review_sanitized_text）引用保留；其余与 services/sql/m4_order_scope.sql 逐字相同。
-- M4-02 自有只读投影：{CAND_DB}.m4_v_order_scope（一订单一行；含 D04 代表评分与 M13 合格/分组）
-- 口径来源：V1 §7 M16 冻结契约（config/metrics/commerce_metrics_m4_v1.json）+ §11.5 + D04 代表排序
-- （score_valid=1；NULL-last → answer DESC → review_key DESC，同 etl/d06_transform_dq.py L240-244 已批实现）。
-- 诊断列 rep_review_score_dwd_max 原样透传 D6 事实列（MAX 口径，d06_transform_dq.py L630）——
-- 与 D04 口径在多评价订单上存在已记录差异，仅作诊断，不用于 M16。
-- {TARGET_DB} 由安装脚本按 D06 active pointer 派生替换（当前 B 快照）；数据版本变化须重装（fail-closed）。
CREATE VIEW `commerce_dw`.`m4_v_order_scope`
(`order_id`, `customer_state`, `order_status`, `is_delivered`, `purchase_ts`, `purchase_ym`,
 `delivered_date`, `estimated_date`, `delivered_actual_present`,
 `rep_review_score_d04`, `score_rated`, `rep_review_score_dwd_max`,
 `m13_eligible`, `late_group`, `late_flag_dwd`, `delivery_duration_days`, `m13_excluded_reason`) AS
SELECT o.order_id,
       c.customer_state,
       o.order_status,
       CASE WHEN o.order_status = 'delivered' THEN 1 ELSE 0 END AS is_delivered,
       o.order_purchase_timestamp AS purchase_ts,
       DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m') AS purchase_ym,
       DATE(o.order_delivered_customer_date) AS delivered_date,
       DATE(o.order_estimated_delivery_date) AS estimated_date,
       CASE WHEN o.order_delivered_customer_date IS NOT NULL THEN 1 ELSE 0 END AS delivered_actual_present,
       r.rep_review_score_d04,
       CASE WHEN r.rep_review_score_d04 IS NOT NULL THEN 1 ELSE 0 END AS score_rated,
       o.rep_review_score AS rep_review_score_dwd_max,
       CASE WHEN o.order_status = 'delivered'
             AND o.order_delivered_customer_date IS NOT NULL
             AND o.order_estimated_delivery_date IS NOT NULL
             AND o.order_purchase_timestamp IS NOT NULL
             AND o.order_delivered_customer_date >= o.order_purchase_timestamp
            THEN 1 ELSE 0 END AS m13_eligible,
       CASE WHEN o.order_status = 'delivered'
             AND o.order_delivered_customer_date IS NOT NULL
             AND o.order_estimated_delivery_date IS NOT NULL
             AND o.order_purchase_timestamp IS NOT NULL
             AND o.order_delivered_customer_date >= o.order_purchase_timestamp
            THEN CASE WHEN DATE(o.order_delivered_customer_date) > DATE(o.order_estimated_delivery_date)
                      THEN 'late' ELSE 'on_time' END
       END AS late_group,
       o.late_flag AS late_flag_dwd,
       o.delivery_duration_days,
       o.m13_excluded_reason
FROM {TARGET_DB}.dwd_fact_order o
LEFT JOIN {TARGET_DB}.dim_customer c ON c.customer_id = o.customer_id
LEFT JOIN (SELECT order_id, review_score AS rep_review_score_d04
           FROM (SELECT order_id, review_score,
                        ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY
                          CASE WHEN review_answer_timestamp IS NULL THEN 1 ELSE 0 END ASC,
                          review_answer_timestamp DESC, review_key DESC) AS rn
                 FROM {TARGET_DB}.dwd_fact_review WHERE score_valid = 1) t
           WHERE rn = 1) r ON r.order_id = o.order_id;
