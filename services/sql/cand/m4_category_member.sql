-- DV-02 候选模板副本：仅将主库视图引用改为 {CAND_DB}.（1 处）；主库 M4 元数据表（m4_review_index_map / m4_review_sanitized_text）引用保留；其余与 services/sql/m4_category_member.sql 逐字相同。
-- M4-02 自有只读投影：{CAND_DB}.m4_v_category_member（(order,category) 去重成员；单类唯一，多类集合去重）
-- 语义来源：D6 bridge_order_category 定义（d06_transform_dq.py L632-643）；§11.5 多品类 EXISTS/先去重。
-- 应用账户不授 bridge 基表；本视图为唯一类别成员访问路径。
-- {TARGET_DB} 由安装脚本按 D06 active pointer 派生替换。
CREATE VIEW `commerce_dw`.`m4_v_category_member`
(`order_id`, `category`, `translated_flag`) AS
SELECT DISTINCT order_id, category, translated_flag
FROM {TARGET_DB}.bridge_order_category;
