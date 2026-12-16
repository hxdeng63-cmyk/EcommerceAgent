# 商务分析报告（task_id=ct_fcbd95fb2040c9ec，chain=logistics_bad_review）

- generated_at_utc=2026-12-05T04:51:10+00:00；status=**complete_verified**
- 版本：{"kb_version": null, "corpus_version": "9b660bc6b0aaac22e0c532d2acc8e2077842c4d235c8469fa204d35e43f90b9f", "index_version": "b80e9cc017a539b45734acf30163d13e4d8b812d4ec2e9da2fdb76eda8341cbe", "d6_data_version": null}

## 统计（全量 delivered_valid cohort；订单级 D04 代表评分）

- late：rate=0.6148（632/1028，unrated=27）
- on_time：rate=0.0843（1098/13022，unrated=60）
- 差（百分点）= **53.0467**（观察关联非因果）

## 覆盖（评论证据面）

- 全量候选（含空正文）=14113；已索引=110；覆盖率=0.007794232268121590023382696804；已加载非空=110（全量原文非空未投影）

## 评论证据（PT 原文；不假译）

| review_key | order_id | doc_id | chunk_id | sim | content_sha(16) | PT 原文（头160字符） |
|---|---|---|---|---|---|---|
| rk_012b61c7593e34f5_062982 | 8391a032db0a… | f3baa57daa19… | 1bf6479042a809aa | 0.2277 | 163c994ecf5557de | Chegou antes do prazo final |
| rk_012b61c7593e34f5_048408 | 1a269df47155… | 4a5294ede855… | 551720aa9bccdc24 | 0.2253 | 39276af6f59aed16 | Chegou antes do prazo. |
| rk_012b61c7593e34f5_057832 | 00ad1a02d4d9… | 5b69af066ae3… | 6f77288012ae52c5 | 0.2241 | b0cbb016a827c4af | Frete muito lento! |
| rk_012b61c7593e34f5_041579 | 990c6c497b9b… | 4b6cc9d2cf4d… | 03afd319609bc039 | 0.2233 | fe57c9db60850038 | Produto chegou mais de uma semana antes da data de previsão de entrega. Obrigada! |
| rk_012b61c7593e34f5_077205 | 99858c2ee752… | e2a0566c461c… | 8018b517a4800cf3 | 0.2232 | 71c924bf6f4d0227 | RECOMENDO Chegou a pouco, antes do prazo, produto funcionando corretamente.  Não dei 5 estrelas, porque ainda falta avaliar a durabilidade do produto, rsrs |
| rk_012b61c7593e34f5_048807 | e86c9bfc5e5c… | a0d255d13d5c… | 1e67c07746b0007d | 0.2223 | bf9c3d0479aa0866 | Dessa vez a culpa foi dos correios,ele se atrasaram deve ser a tal greve deles |
- 共 8 条（全部逐条六重审计通过；完整清单见同源 JSON）

## 图表数据（同源数字）

- bar：《M16 差评率（D04 订单口径，ratio）》 late=0.6148；on_time=0.0843
- table：《订单数（count，delivered_valid cohort）》 late=1055；on_time=13082

## SQL/版本/局限

- SQL sha=d401be672f26a5ca…（ref=SELECT COUNT(*) AS eligible_orders,
       SUM(o.score_rated…）
- M16 为订单级 D04 代表评分口径；观察关联非因果
- 评论证据仅 ≤800 已索引候选；覆盖率分列
- 全量原文非空 flag 未投影（full_source_nonempty_count=null）
