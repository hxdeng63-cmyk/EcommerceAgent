# 商务分析报告（task_id=ct_b72443b758ff3ee7，chain=logistics_bad_review）

- generated_at_utc=2026-12-05T04:51:05+00:00；status=**complete_verified**
- 版本：{"kb_version": null, "corpus_version": "9b660bc6b0aaac22e0c532d2acc8e2077842c4d235c8469fa204d35e43f90b9f", "index_version": "b80e9cc017a539b45734acf30163d13e4d8b812d4ec2e9da2fdb76eda8341cbe", "d6_data_version": null}

## 统计（全量 delivered_valid cohort；订单级 D04 代表评分）

- late：rate=0.4742（46/97，unrated=3）
- on_time：rate=0.0801（208/2597，unrated=15）
- 差（百分点）= **39.4134**（观察关联非因果）

## 覆盖（评论证据面）

- 全量候选（含空正文）=2703；已索引=18；覆盖率=0.006659267480577136514983351831；已加载非空=18（全量原文非空未投影）

## 评论证据（PT 原文；不假译）

| review_key | order_id | doc_id | chunk_id | sim | content_sha(16) | PT 原文（头160字符） |
|---|---|---|---|---|---|---|
| rk_012b61c7593e34f5_014079 | c1fccaa7401a… | 79e2bb42e79b… | 899ba18570e0c126 | 0.2361 | c78779ffd40ade86 | entrega demorada recebi dentro do prazo e correto, porem poderia ser mais rápido este atendimento. do resto ok |
| rk_012b61c7593e34f5_012231 | 01cce1175ac3… | 062090cb3b1a… | 0007f28e5586e2ea | 0.2321 | 6f0543998b7e24c2 | Recebi só metade dos prod Recebi metade dos produtos |
| rk_012b61c7593e34f5_062365 | 4d800ff31c8c… | f12fdc1b111c… | b258a7594bfa0d26 | 0.2313 | 432b89e081462c4b | recomendo chegou antes do prazo |
| rk_012b61c7593e34f5_071878 | 851ca56d98d5… | 1d17b8edda8e… | 1185a104ddbf0320 | 0.2294 | 566aa17170806c5f | Não recebi Ainda não recebi |
| rk_012b61c7593e34f5_071254 | e66785759d87… | 848d1afe1407… | 60e38de9beea9ecf | 0.2292 | 6559b956fd0d5e5f | otimo recebi ate antes do prazo previsto ! e de acordo com o produto comprado , obrigado e Deus abençoe , ok ? |
| rk_012b61c7593e34f5_008788 | 881d60b41ea9… | 5444ace669ce… | d08b6bb37c8440bd | 0.2273 | 5a0e84f1bd3469a0 | Produto não entregue Não chegou o produto poderiam enviar algum e-mail explicando |
- 共 8 条（全部逐条六重审计通过；完整清单见同源 JSON）

## 图表数据（同源数字）

- bar：《M16 差评率（D04 订单口径，ratio）》 late=0.4742；on_time=0.0801
- table：《订单数（count，delivered_valid cohort）》 late=100；on_time=2612

## SQL/版本/局限

- SQL sha=2cb0666f3228b495…（ref=SELECT COUNT(*) AS eligible_orders,
       SUM(o.score_rated…）
- M16 为订单级 D04 代表评分口径；观察关联非因果
- 评论证据仅 ≤800 已索引候选；覆盖率分列
- 全量原文非空 flag 未投影（full_source_nonempty_count=null）
