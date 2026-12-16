# 指标查询报告（task_id=ct_38cc265ae56141ba，chain=metric_registry20，surface=metric_surface_v1）

- generated_at_utc=2026-12-15T02:24:38+00:00；status=**complete_verified**；report_id=ms_9c7bd7c9f1661026d6dee39c
- 指标：M04 / m04_avg_order_value_delivered_brl（已交付客单价（先聚合再除））；backend=core8_cand_adapter
- 窗口：[2018-06-01, 2018-07-01)；grain=scalar；params={}
- 单位：BRL_per_order（value_kind=amount）；展示策略：比值非百分数（不×100）、NULL 显示为 null、数值按后端原精度
- 数据版本：parent_db=commerce_dw_cand_g514423729791；DV=514423729791a8eb…；manifest=bba39105016521ce…；registry=c5828d11e498d56b…；sql_sha256=b91474513c398011…

## 结果行（1 行；全部行见 report.json#metric_surface.rows）

| result_index | revenue | orders | aov | value | numerator | denominator |
|---|---|---|---|---|---|---|
| 0 | 856077.86 | 6099 | 140.36364322020003 | 140.36364322020003 | 856077.86 | 6099 |

## SQL/版本/局限

- SQL sha=b91474513c398011…（report.json#metric_surface.raw_query20_envelope.provenance）
- kb_version 未知：无已验证 pointer（不伪装已知版本）；知识引用语义参考面在此环境下不可核版本
- metric 链不消费 KB/评论证据；数字仅来自已签 query20 后端（候选 514 只读）

## 图表数据（同源数字；ratio 不转百分数）

- table：《M04 m04_avg_order_value_delivered_brl（BRL_per_order；比值非百分数；null=空值）》 row=140.36364322020003
