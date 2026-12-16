# 指标查询报告（task_id=ct_37be5cc162ef4a8b，chain=metric_registry20，surface=metric_surface_v1）

- generated_at_utc=2026-12-15T02:24:41+00:00；status=**complete_verified**；report_id=ms_bd037d39c138a58b05687f74
- 指标：M07 / m07_order_cancel_rate（订单取消率（canceled/全部订单，非 state 分布））；backend=engine_v4
- 窗口：[2018-06-01, 2018-07-01)；grain=scalar；params={}
- 单位：ratio（value_kind=ratio）；展示策略：比值非百分数（不×100）、NULL 显示为 null、数值按后端原精度
- 数据版本：parent_db=commerce_dw_cand_g514423729791；DV=514423729791a8eb…；manifest=bba39105016521ce…；registry=c5828d11e498d56b…；sql_sha256=582a8fcef10ce1f0…

## 结果行（1 行；全部行见 report.json#metric_surface.rows）

| month_start | numerator | denominator | value |
|---|---|---|---|
| null | 18 | 6167 | 0.002918761148046051564780282147 |

## SQL/版本/局限

- SQL sha=582a8fcef10ce1f0…（report.json#metric_surface.raw_query20_envelope.provenance）
- kb_version 未知：无已验证 pointer（不伪装已知版本）；知识引用语义参考面在此环境下不可核版本
- metric 链不消费 KB/评论证据；数字仅来自已签 query20 后端（候选 514 只读）

## 图表数据（同源数字；ratio 不转百分数）

- table：《M07 m07_order_cancel_rate（ratio；比值非百分数；null=空值）》 row=0.002918761148046051564780282147
