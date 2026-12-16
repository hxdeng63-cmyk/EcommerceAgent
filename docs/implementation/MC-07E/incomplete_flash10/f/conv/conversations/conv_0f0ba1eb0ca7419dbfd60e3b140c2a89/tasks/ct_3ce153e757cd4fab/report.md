# 指标查询报告（task_id=ct_3ce153e757cd4fab，chain=metric_registry20，surface=metric_surface_v1）

- generated_at_utc=2026-12-15T02:24:58+00:00；status=**complete_verified**；report_id=ms_dae349a96c3637f21cf23e95
- 指标：M01 / m01_monthly_goods_revenue_delivered_brl（已交付有效明细商品收入）；backend=core8_cand_adapter
- 窗口：[2018-06-01, 2018-07-01)；grain=month；params={}
- 单位：BRL（value_kind=amount）；展示策略：比值非百分数（不×100）、NULL 显示为 null、数值按后端原精度
- 数据版本：parent_db=commerce_dw_cand_g514423729791；DV=514423729791a8eb…；manifest=bba39105016521ce…；registry=c5828d11e498d56b…；sql_sha256=c542716dbac843bc…

## 结果行（1 行；全部行见 report.json#metric_surface.rows）

| result_index | ym | revenue | orders | value | numerator | denominator |
|---|---|---|---|---|---|---|
| 0 | 2018-06 | 856077.86 | 6099 | 856077.86 | 856077.86 | null |

## SQL/版本/局限

- SQL sha=c542716dbac843bc…（report.json#metric_surface.raw_query20_envelope.provenance）
- kb_version 未知：无已验证 pointer（不伪装已知版本）；知识引用语义参考面在此环境下不可核版本
- metric 链不消费 KB/评论证据；数字仅来自已签 query20 后端（候选 514 只读）

## 图表数据（同源数字；ratio 不转百分数）

- table：《M01 m01_monthly_goods_revenue_delivered_brl（BRL；比值非百分数；null=空值）》 2018-06=856077.86
