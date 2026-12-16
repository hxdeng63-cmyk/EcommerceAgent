-- APP514-RO-PLAN planned_statements v2（可审；不含明文密码/认证哈希；plan_sha256=f92a556224572d7b9e685c35faeceb706ec8596bba3a8ff894431359bc35ab33）
-- 顺序执行；每条前提不满足即停；不盲目重放；仅 root 获批后执行；密码仅执行时本机随机注入

-- seq=1 action=CREATE_USER sha256=9182eaf6e174f6687236ebb101b1c8ebec2c8733038aaed86193a3cb676cde7a
-- precondition: 新用户名不存在（inspect 回读 mysql.user user/host 仅此两列）；FE 观察来源 host 已实测为 172.20.0.1
CREATE USER 'commerce_dev514_ro'@'172.20.0.1' IDENTIFIED BY :password;

-- seq=2 action=GRANT_SELECT_TABLES sha256=8ae1a8d4f50f062dc8931a2e177d8a32a5d3f0a612db55fc9f4598c6ff99277a
-- precondition: CREATE USER 已成功且回读存在
GRANT SELECT ON commerce_dw_cand_g514423729791.dwd_fact_order TO 'commerce_dev514_ro'@'172.20.0.1';
GRANT SELECT ON commerce_dw_cand_g514423729791.dwd_fact_order_item TO 'commerce_dev514_ro'@'172.20.0.1';
GRANT SELECT ON commerce_dw_cand_g514423729791.dwd_fact_payment TO 'commerce_dev514_ro'@'172.20.0.1';
GRANT SELECT ON commerce_dw_cand_g514423729791.dwd_fact_review TO 'commerce_dev514_ro'@'172.20.0.1';
GRANT SELECT ON commerce_dw_cand_g514423729791.dim_customer TO 'commerce_dev514_ro'@'172.20.0.1';
GRANT SELECT ON commerce_dw_cand_g514423729791.bridge_order_category TO 'commerce_dev514_ro'@'172.20.0.1';
GRANT SELECT ON commerce_dw_cand_g514423729791.m4_v_order_scope TO 'commerce_dev514_ro'@'172.20.0.1';
GRANT SELECT ON commerce_dw_cand_g514423729791_m19v1.dwd_rt_rc2_0b5eedc0ffee TO 'commerce_dev514_ro'@'172.20.0.1';
GRANT SELECT ON commerce_dw_cand_g514423729791.m4_v_review_evidence TO 'commerce_dev514_ro'@'172.20.0.1';
GRANT SELECT ON commerce_dw.m4_v_review_evidence_v2 TO 'commerce_dev514_ro'@'172.20.0.1';

-- seq=3 action=READBACK_SHOW_GRANTS sha256=46b7d6c604b75656256176bac6eebd08c646bc7775d45fb273dc627ecc846497
-- precondition: GRANT 全部成功
SHOW GRANTS FOR 'commerce_dev514_ro'@'172.20.0.1';

-- seq=4 action=VERIFY_READBACK sha256=08eb95ec762db8105ea995047ba82354435c91f9ff690570f11d465f26fdeb99
-- precondition: 
-- verify: TablePrivs 须恰为 10 个对象的 Select_priv：internal.commerce_dw_cand_g514423729791.dwd_fact_order;internal.commerce_dw_cand_g514423729791.dwd_fact_order_item;internal.commerce_dw_cand_g514423729791.dwd_fact_payment;internal.commerce_dw_cand_g514423729791.dwd_fact_review;internal.commerce_dw_cand_g514423729791.dim_customer;internal.commerce_dw_cand_g514423729791.bridge_order_category;internal.commerce_dw_cand_g514423729791.m4_v_order_scope;internal.commerce_dw_cand_g514423729791_m19v1.dwd_rt_rc2_0b5eedc0ffee;internal.commerce_dw_cand_g514423729791.m4_v_review_evidence;internal.commerce_dw.m4_v_review_evidence_v2；UserIdentity 须精确 == 'commerce_dev514_ro'@'172.20.0.1'（拒绝同 username@'%' 或其它 host）；GlobalPrivs 仅 'normal: Usage_priv'；CatalogPrivs/DatabasePrivs/ResourcePrivs 为空；不保留 Password/Roles/Comment 列

