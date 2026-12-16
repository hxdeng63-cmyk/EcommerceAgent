-- APP514-RO-PLAN planned_statements v1（可审；不含明文密码/认证哈希；plan_sha256=f8647a54c2997fb6262cf5f01b94a18892bbcb862f966e7512edbbe3bb49e5ca）
-- 顺序执行；每条前提不满足即停；不盲目重放；仅 root 获批后执行；密码仅执行时本机随机注入

-- seq=1 action=CREATE_USER sha256=0f9423fbec9203dd6d8b4a1313923a524dffd3af9b7308da729695a74e4c9511
-- precondition: 新用户名不存在（inspect 回读 mysql.user user/host 仅此两列）
CREATE USER 'commerce_dev514_ro'@'127.0.0.1' IDENTIFIED BY :password;

-- seq=2 action=GRANT_SELECT_TABLES sha256=af4cf3d7b018f1767625ae960af0438ce85b8aee6d1d1ee4dc031c75ab82ee50
-- precondition: CREATE USER 已成功且回读存在
GRANT SELECT ON commerce_dw_cand_g514423729791.dwd_fact_order TO 'commerce_dev514_ro'@'127.0.0.1';
GRANT SELECT ON commerce_dw_cand_g514423729791.dwd_fact_order_item TO 'commerce_dev514_ro'@'127.0.0.1';
GRANT SELECT ON commerce_dw_cand_g514423729791.dwd_fact_payment TO 'commerce_dev514_ro'@'127.0.0.1';
GRANT SELECT ON commerce_dw_cand_g514423729791.dwd_fact_review TO 'commerce_dev514_ro'@'127.0.0.1';
GRANT SELECT ON commerce_dw_cand_g514423729791.dim_customer TO 'commerce_dev514_ro'@'127.0.0.1';
GRANT SELECT ON commerce_dw_cand_g514423729791.bridge_order_category TO 'commerce_dev514_ro'@'127.0.0.1';
GRANT SELECT ON commerce_dw_cand_g514423729791.m4_v_order_scope TO 'commerce_dev514_ro'@'127.0.0.1';
GRANT SELECT ON commerce_dw_cand_g514423729791_m19v1.dwd_rt_rc2_0b5eedc0ffee TO 'commerce_dev514_ro'@'127.0.0.1';
GRANT SELECT ON commerce_dw_cand_g514423729791.m4_v_review_evidence TO 'commerce_dev514_ro'@'127.0.0.1';
GRANT SELECT ON commerce_dw.m4_v_review_evidence_v2 TO 'commerce_dev514_ro'@'127.0.0.1';

-- seq=3 action=READBACK_SHOW_GRANTS sha256=2d550e306125af5c96f233c5fc02ee09e372952b31dcc821f272703ecdc243ce
-- precondition: GRANT 全部成功
SHOW GRANTS FOR 'commerce_dev514_ro'@'127.0.0.1';

-- seq=4 action=VERIFY_READBACK sha256=e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
-- precondition: 
-- verify: TablePrivs 须恰为 10 个对象的 Select_priv；GlobalPrivs 仅 'normal: Usage_priv'；CatalogPrivs 为空；DatabasePrivs 为空；ResourcePrivs 为空；Roles 列不保留

