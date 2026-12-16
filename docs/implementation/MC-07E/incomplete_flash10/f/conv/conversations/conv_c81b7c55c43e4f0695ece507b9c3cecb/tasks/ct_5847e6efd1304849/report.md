# 指标查询报告（task_id=ct_5847e6efd1304849，chain=metric_registry20，surface=metric_surface_v1）

- generated_at_utc=2026-12-15T02:24:51+00:00；status=**complete_verified**；report_id=ms_78ca58b543e81da018a895da
- 指标：M13 / m13_delivery_late_rate_naturaldays（配送超时率（自然日；双日期 delivered 分母））；backend=core8_cand_adapter
- 窗口：[2018-06-01, 2018-07-01)；grain=scalar；params={}
- 单位：late_rate（value_kind=ratio）；展示策略：比值非百分数（不×100）、NULL 显示为 null、数值按后端原精度
- 数据版本：parent_db=commerce_dw_cand_g514423729791；DV=514423729791a8eb…；manifest=bba39105016521ce…；registry=c5828d11e498d56b…；sql_sha256=f7c2a81110e8938a…

## 结果行（1 行；全部行见 report.json#metric_surface.rows）

| result_index | base_orders | delivered_total | late_orders | missing_delivered | missing_estimated | time_anomaly | exclusion_identity_ok | value | numerator | denominator | late_rate |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 6096 | 6099 | 71 | 3 | 0 | 0 | True | 0.011646981627296589 | 71 | 6096 | 0.011646981627296589 |

## SQL/版本/局限

- SQL sha=f7c2a81110e8938a…（report.json#metric_surface.raw_query20_envelope.provenance）
- kb_version 未知：无已验证 pointer（不伪装已知版本）；知识引用语义参考面在此环境下不可核版本
- metric 链不消费 KB/评论证据；数字仅来自已签 query20 后端（候选 514 只读）

## 图表数据（同源数字；ratio 不转百分数）

- table：《M13 m13_delivery_late_rate_naturaldays（late_rate；比值非百分数；null=空值）》 row=0.011646981627296589
