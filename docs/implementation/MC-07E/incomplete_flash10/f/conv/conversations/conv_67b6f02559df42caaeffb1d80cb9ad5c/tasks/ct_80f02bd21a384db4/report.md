# 指标查询报告（task_id=ct_80f02bd21a384db4，chain=metric_registry20，surface=metric_surface_v1）

- generated_at_utc=2026-12-15T02:24:53+00:00；status=**complete_verified**；report_id=ms_585655dab3d6f6d14ced99a2
- 指标：M16 / m16_order_bad_review_rate（低评分（1-2 分）订单占比（D04 代表评分，全状态对照））；backend=core8_cand_adapter
- 窗口：[2018-06-01, 2018-07-01)；grain=scalar；params={}
- 单位：bad_review_rate（value_kind=ratio）；展示策略：比值非百分数（不×100）、NULL 显示为 null、数值按后端原精度
- 数据版本：parent_db=commerce_dw_cand_g514423729791；DV=514423729791a8eb…；manifest=bba39105016521ce…；registry=c5828d11e498d56b…；sql_sha256=5b061d7da72be8c1…

## 结果行（1 行；全部行见 report.json#metric_surface.rows）

| result_index | eligible_orders | rated_orders | unrated_orders | bad_1_2_orders | avg_rep_score_raw | value | numerator | denominator | bad_review_rate |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 6167 | 6141 | 26 | 662 | 4.2774792379091355 | 0.10734554888924923 | 662 | 6167 | 0.10734554888924923 |

## SQL/版本/局限

- SQL sha=5b061d7da72be8c1…（report.json#metric_surface.raw_query20_envelope.provenance）
- kb_version 未知：无已验证 pointer（不伪装已知版本）；知识引用语义参考面在此环境下不可核版本
- metric 链不消费 KB/评论证据；数字仅来自已签 query20 后端（候选 514 只读）

## 图表数据（同源数字；ratio 不转百分数）

- table：《M16 m16_order_bad_review_rate（bad_review_rate；比值非百分数；null=空值）》 row=0.10734554888924923
