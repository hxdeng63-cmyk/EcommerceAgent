# 指标查询报告（task_id=ct_d1bf8d6688c34a94，chain=metric_registry20，surface=metric_surface_v1）

- generated_at_utc=2026-12-15T02:24:38+00:00；status=**complete_verified**；report_id=ms_9f77ec5c0edca5de0195046f
- 指标：M03 / m03_goods_unit_sales_delivered（已交付商品件数）；backend=engine_v4
- 窗口：[2018-06-01, 2018-07-01)；grain=scalar；params={}
- 单位：units（value_kind=count）；展示策略：比值非百分数（不×100）、NULL 显示为 null、数值按后端原精度
- 数据版本：parent_db=commerce_dw_cand_g514423729791；DV=514423729791a8eb…；manifest=bba39105016521ce…；registry=c5828d11e498d56b…；sql_sha256=d76b63b21a82b6e9…

## 结果行（1 行；全部行见 report.json#metric_surface.rows）

| month_start | value |
|---|---|
| null | 7010 |

## SQL/版本/局限

- SQL sha=d76b63b21a82b6e9…（report.json#metric_surface.raw_query20_envelope.provenance）
- kb_version 未知：无已验证 pointer（不伪装已知版本）；知识引用语义参考面在此环境下不可核版本
- metric 链不消费 KB/评论证据；数字仅来自已签 query20 后端（候选 514 只读）

## 图表数据（同源数字；ratio 不转百分数）

- table：《M03 m03_goods_unit_sales_delivered（units；比值非百分数；null=空值）》 row=7010
