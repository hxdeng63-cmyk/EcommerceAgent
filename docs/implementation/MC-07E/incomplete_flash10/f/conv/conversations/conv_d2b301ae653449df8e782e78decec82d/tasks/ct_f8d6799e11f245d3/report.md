# 指标查询报告（task_id=ct_f8d6799e11f245d3，chain=metric_registry20，surface=metric_surface_v1）

- generated_at_utc=2026-12-15T02:24:55+00:00；status=**complete_verified**；report_id=ms_32bf44078e8b52f66050205c
- 指标：M18 / m18_payment_type_value_share（按支付类型的支付金额份额（固有多行：payment_type））；backend=engine_v4
- 窗口：[2018-06-01, 2018-07-01)；grain=scalar；params={}
- 单位：ratio（value_kind=share）；展示策略：比值非百分数（不×100）、NULL 显示为 null、数值按后端原精度
- 数据版本：parent_db=commerce_dw_cand_g514423729791；DV=514423729791a8eb…；manifest=bba39105016521ce…；registry=c5828d11e498d56b…；sql_sha256=5e0b602f308ce5f6…

## 结果行（4 行；全部行见 report.json#metric_surface.rows）

| month_start | payment_type | numerator_amount | denominator_amount | value |
|---|---|---|---|---|
| null | boleto | 152040.83 | 1012090.68 | 0.1502245134793653074643469694 |
| null | credit_card | 801289.55 | 1012090.68 | 0.7917171512734412295941703564 |
| null | debit_card | 35605.44 | 1012090.68 | 0.03518008880390045682467899023 |
| null | voucher | 23154.86 | 1012090.68 | 0.02287824644329300611680368403 |

- M18：固有多行（payment_type）；scalar 亦保留全部支付类型行

## SQL/版本/局限

- SQL sha=5e0b602f308ce5f6…（report.json#metric_surface.raw_query20_envelope.provenance）
- kb_version 未知：无已验证 pointer（不伪装已知版本）；知识引用语义参考面在此环境下不可核版本
- metric 链不消费 KB/评论证据；数字仅来自已签 query20 后端（候选 514 只读）

## 图表数据（同源数字；ratio 不转百分数）

- table：《M18 m18_payment_type_value_share（ratio；比值非百分数；null=空值）》 boleto=0.1502245134793653074643469694；credit_card=0.7917171512734412295941703564；debit_card=0.03518008880390045682467899023；voucher=0.02287824644329300611680368403
