# 商务分析报告（task_id=ct_e89ca889f2b4f84a，chain=logistics_bad_review）

- generated_at_utc=2026-12-05T04:51:07+00:00；status=**partial_with_limitations**
- 版本：{"kb_version": null, "corpus_version": "9b660bc6b0aaac22e0c532d2acc8e2077842c4d235c8469fa204d35e43f90b9f", "index_version": "b80e9cc017a539b45734acf30163d13e4d8b812d4ec2e9da2fdb76eda8341cbe", "d6_data_version": null}

## 统计（全量 delivered_valid cohort；订单级 D04 代表评分）

- late：rate=None（0/0，unrated=0，exploratory）
- on_time：rate=None（0/0，unrated=0，exploratory）
- 差（百分点）= **None**（观察关联非因果）

## 覆盖（评论证据面）

- 全量候选（含空正文）=0；已索引=0；覆盖率=None；已加载非空=0（全量原文非空未投影）

## 评论证据（PT 原文；不假译）

- 无评论证据返回（不标完整已核）

## 图表数据（同源数字）

- table：《订单数（count，delivered_valid cohort）》 late=0；on_time=0

## SQL/版本/局限

- SQL sha=f7b619f796bdc530…（ref=SELECT COUNT(*) AS eligible_orders,
       SUM(o.score_rated…）
- M16 为订单级 D04 代表评分口径；观察关联非因果
- 评论证据仅 ≤800 已索引候选；覆盖率分列
- 全量原文非空 flag 未投影（full_source_nonempty_count=null）
- needs_reviews=true 但未取得评论证据——不标完整已核（事实性 partial）
