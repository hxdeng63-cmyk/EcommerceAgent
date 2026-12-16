# 指标查询报告（task_id=ct_e63d4fdc16ef4598，chain=metric_registry20，surface=metric_surface_v1）

- generated_at_utc=2026-12-15T02:24:56+00:00；status=**complete_verified**；report_id=ms_d7394f1fd6d1ca892a2644eb
- 指标：M19 / m19_complaint_theme_share（投诉主题份额（规则信号 rules_v2，非人工 gold）+ coverage 另报）；backend=m19_query
- 窗口：[2018-06-01, 2018-07-01)；grain=scalar；params={"measure": "theme_share", "theme": null, "source": "rules_v2"}
- 单位：ratio (theme_share=ratio_of_classified_distinct_keys; coverage=ratio)（value_kind=ratio）；展示策略：比值非百分数（不×100）、NULL 显示为 null、数值按后端原精度
- 数据版本：parent_db=commerce_dw_cand_g514423729791；DV=514423729791a8eb…；manifest=bba39105016521ce…；registry=c5828d11e498d56b…；sql_sha256=02de1db92225f4dc…

## 结果行（8 行；全部行见 report.json#metric_surface.rows）

| result_index | theme | cnt | numerator | denominator | ratio |
|---|---|---|---|---|---|
| 0 | anuncio_descricao | 1 | 1 | 278 | 0.0035971223021582736 |
| 1 | atendimento_sac | 6 | 6 | 278 | 0.02158273381294964 |
| 2 | atraso_entrega | 164 | 164 | 278 | 0.5899280575539568 |
| 3 | embalagem | 14 | 14 | 278 | 0.050359712230215826 |
| 4 | frete_envio | 1 | 1 | 278 | 0.0035971223021582736 |
| 5 | pagamento_cobranca | 6 | 6 | 278 | 0.02158273381294964 |
| 6 | produto_defeituoso | 79 | 79 | 278 | 0.2841726618705036 |
| 7 | produto_errado | 26 | 26 | 278 | 0.09352517985611511 |

- M19：m19 rules_v2 machine complaint signal (not human gold); coverage reported separately；measure=theme_share theme=None source=rules_v2；多标签和可>100%

## SQL/版本/局限

- SQL sha=02de1db92225f4dc…（report.json#metric_surface.raw_query20_envelope.provenance）
- kb_version 未知：无已验证 pointer（不伪装已知版本）；知识引用语义参考面在此环境下不可核版本
- metric 链不消费 KB/评论证据；数字仅来自已签 query20 后端（候选 514 只读）
- m19 rules_v2 machine complaint signal (not human gold); coverage reported separately

## 图表数据（同源数字；ratio 不转百分数）

- table：《M19 m19_complaint_theme_share（ratio (theme_share=ratio_of_classified_distinct_keys; coverage=ratio)；比值非百分数；null=空值）》 anuncio_descricao=None；atendimento_sac=None；atraso_entrega=None；embalagem=None；frete_envio=None；pagamento_cobranca=None；produto_defeituoso=None；produto_errado=None
