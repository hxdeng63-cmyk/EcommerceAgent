# 指标查询报告（task_id=ct_1a0895682aaa4a27，chain=metric_registry20，surface=metric_surface_v1）

- generated_at_utc=2026-12-15T02:24:37+00:00；status=**complete_verified**；report_id=ms_3fc3bd2234fe10bb833b7180
- 指标：M02 / m02_valid_delivered_orders（已交付有效订单数）；backend=core8_cand_adapter
- 窗口：[2018-06-01, 2018-07-01)；grain=scalar；params={}
- 单位：orders（value_kind=count）；展示策略：比值非百分数（不×100）、NULL 显示为 null、数值按后端原精度
- 数据版本：parent_db=commerce_dw_cand_g514423729791；DV=514423729791a8eb…；manifest=bba39105016521ce…；registry=c5828d11e498d56b…；sql_sha256=b91474513c398011…

## 结果行（1 行；全部行见 report.json#metric_surface.rows）

| result_index | revenue | orders | value | numerator | denominator |
|---|---|---|---|---|---|
| 0 | 856077.86 | 6099 | 6099 | 6099 | null |

## SQL/版本/局限

- SQL sha=b91474513c398011…（report.json#metric_surface.raw_query20_envelope.provenance）
- kb_version 未知：无已验证 pointer（不伪装已知版本）；知识引用语义参考面在此环境下不可核版本
- metric 链不消费 KB/评论证据；数字仅来自已签 query20 后端（候选 514 只读）

## 图表数据（同源数字；ratio 不转百分数）

- table：《M02 m02_valid_delivered_orders（orders；比值非百分数；null=空值）》 row=6099
