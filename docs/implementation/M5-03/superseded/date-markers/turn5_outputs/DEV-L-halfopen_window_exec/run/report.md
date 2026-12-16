# 商务分析报告（task_id=ct_2635341ec516d43b，chain=logistics_bad_review）

- generated_at_utc=2026-12-05T06:40:47+00:00；status=**complete_verified**
- 版本：{"kb_version": null, "corpus_version": "9b660bc6b0aaac22e0c532d2acc8e2077842c4d235c8469fa204d35e43f90b9f", "index_version": "b80e9cc017a539b45734acf30163d13e4d8b812d4ec2e9da2fdb76eda8341cbe", "d6_data_version": null}

## 统计（全量 delivered_valid cohort；订单级 D04 代表评分）

- late：rate=0.5000（100/200，unrated=8）
- on_time：rate=0.0831（492/5918，unrated=30）
- 差（百分点）= **41.6864**（观察关联非因果）

## 覆盖（评论证据面）

- 全量候选（含空正文）=6139；已索引=45；覆盖率=0.007330184069066623228538849976；已加载非空=45（全量原文非空未投影）

## 评论证据（PT 原文；不假译）

| review_key | order_id | doc_id | chunk_id | sim | content_sha(16) | PT 原文（头160字符） |
|---|---|---|---|---|---|---|
| rk_012b61c7593e34f5_014079 | c1fccaa7401a… | 79e2bb42e79b… | 899ba18570e0c126 | 0.243 | c78779ffd40ade86 | entrega demorada recebi dentro do prazo e correto, porem poderia ser mais rápido este atendimento. do resto ok |
| rk_012b61c7593e34f5_005142 | 4af2fb154881… | 6b2516b8f593… | 576fb99b7fdc25ab | 0.2428 | 5769dee61d0ee1ee | PESSIMO Paguei por um frete onde os prazos não foram seguidos,nas informações de rastreio aparecia apenas a ocorrência de um imprevisto,a falta de informações d |
| rk_012b61c7593e34f5_012231 | 01cce1175ac3… | 062090cb3b1a… | 0007f28e5586e2ea | 0.2427 | 6f0543998b7e24c2 | Recebi só metade dos prod Recebi metade dos produtos |
| rk_012b61c7593e34f5_062365 | 4d800ff31c8c… | f12fdc1b111c… | b258a7594bfa0d26 | 0.2424 | 432b89e081462c4b | recomendo chegou antes do prazo |
| rk_012b61c7593e34f5_078402 | 44411d47c4ce… | 7d77bbccc738… | d92efba14998be2f | 0.2417 | 3294c001f21900ce | Muito bom Rapida entrega...bem antes da data |
| rk_012b61c7593e34f5_071254 | e66785759d87… | 848d1afe1407… | 60e38de9beea9ecf | 0.2403 | 6559b956fd0d5e5f | otimo recebi ate antes do prazo previsto ! e de acordo com o produto comprado , obrigado e Deus abençoe , ok ? |
- 共 8 条（全部逐条六重审计通过；完整清单见同源 JSON）

## 图表数据（同源数字）

- bar：《M16 差评率（D04 订单口径，ratio）》 late=0.5；on_time=0.0831
- table：《订单数（count，delivered_valid cohort）》 late=208；on_time=5948

## SQL/版本/局限

- SQL sha=c0ea0ff1084a0228…（ref=SELECT COUNT(*) AS eligible_orders,
       SUM(o.score_rated…）
- M16 为订单级 D04 代表评分口径；观察关联非因果
- 评论证据仅 ≤800 已索引候选；覆盖率分列
- 全量原文非空 flag 未投影（full_source_nonempty_count=null）
