# 指标查询报告（task_id=ct_c01596f13da04764，chain=metric_registry20，surface=metric_surface_v1）

- generated_at_utc=2026-12-15T02:24:43+00:00；status=**complete_verified**；report_id=ms_2a367474ec274c9106a8b68b
- 指标：M10 / m10_sales_mom_pct_goods_revenue（商品收入环比（comparability-policy-v2-conservative-tail；比值非百分数））；backend=core8_cand_adapter
- 窗口：[2018-06-01, 2018-07-01)；grain=month；params={}
- 单位：mom_pct_or_null（value_kind=ratio_nullable）；展示策略：比值非百分数（不×100）、NULL 显示为 null、数值按后端原精度
- 数据版本：parent_db=commerce_dw_cand_g514423729791；DV=514423729791a8eb…；manifest=bba39105016521ce…；registry=c5828d11e498d56b…；sql_sha256=09b71a3c3c83e1c4…

## 结果行（1 行；全部行见 report.json#metric_surface.rows）

| ym | amount | orders | prev_ym | prev_amount | prev_orders | delivered_max_day | days_in_month | coverage_status | prev_coverage_status | full_in_sample | comparable | comparability | value | mom_pct | numerator | denominator |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2018-06 | 856077.86 | 6099 | 2018-05 | 977544.69 | 6749 | 30 | 30 | full_in_sample | full_in_sample | True | True | comparable | -0.12425706082041116 | -0.12425706082041116 | -121466.82999999996 | 977544.69 |

- M10：policy=comparability-policy-v2-conservative-tail；基期=2018-05（序列窗 {'start': '2018-05-01', 'end': '2018-07-01', 'right_open': True}）；非可比 mom_pct=null、金额原样保留

## SQL/版本/局限

- SQL sha=09b71a3c3c83e1c4…（report.json#metric_surface.raw_query20_envelope.provenance）
- kb_version 未知：无已验证 pointer（不伪装已知版本）；知识引用语义参考面在此环境下不可核版本
- metric 链不消费 KB/评论证据；数字仅来自已签 query20 后端（候选 514 只读）

## 图表数据（同源数字；ratio 不转百分数）

- table：《M10 m10_sales_mom_pct_goods_revenue（mom_pct_or_null；比值非百分数；null=空值）》 2018-06=-0.12425706082041116
