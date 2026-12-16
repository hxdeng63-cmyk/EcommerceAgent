# M4-05 物流差评联合分析业务报告（report_version=2）

- generated_at_utc=2026-12-04T14:43:44+00:00；重跑：.venv/Scripts/python.exe -X utf8 scripts/smoke/logistics_review_query.py --run-report --out <dir>\（支持 --out 隔离输出）
- 版本：corpus 9b660bc6b0aaac22…\（seq=1）；index b80e9cc017a539b4…\（seq=2）；D6 b1bc516f5a49736d…\；起止三方快照全等
- 前置：M4-04-review-3 pass（0 blocking；sha 见 artifact_index）；runtime/M4-04_root_gate_release.json（ROOT-M4-04-POST-UNKNOWN released）

## 真实业务报告：late vs on_time M16 差评率（全 delivered_valid 群；D04 口径）

- cohort 范围：全 delivered_valid 群（is_delivered=1；业务过滤=无；late/on_time 为 M13 合格群内分组）
- late：rated=6381 bad=3983 unrated=153 rate=0.6242
- on_time：rated=89443 bad=8289 unrated=493 rate=0.0927
- 差（百分点，late−on_time）：53.1523
- 口径：观察关联非因果；unrated 实数分列（SQL 原列直出）；raw 证据过滤不改变本口径

## 全量口径交叉核对（SQL vs 02 oracle，全部一致）

- M13：delivered_total=96478 base=96470 late=6534 排除 est/del/异常=0/8/0
- M15：代表评分订单=98673 avg=4.0864
- M16 全局（C01）：bad=14494 rated=98673

## 冻结 10 case（SQL 候选一致性 + 三路计数 + 证据引用）

| case | 过滤 | 语料切片=冻结 | 全量候选(含空正文) | 已加载非空 | 已索引 | M16 rate | 引用 |
|---|---|---|---|---|---|---|---|
| P1 | {"score_band": ["bad"], "logistics": ["late"], "purchase_ym": ["2018-03"]} | 16=16 ✓ | 881 | 16 | 16 | 0.2117 | 8 |
| P10 | {"score_band": ["good"], "logistics": ["on_time"], "purchase_ym": ["2018-04"]} | 41=41 ✓ | 5385 | 41 | 41 | 0.1179 | 8 |
| P2 | {"score_band": ["bad"], "logistics": ["on_time"], "purchase_ym": ["2018-07"]} | 13=13 ✓ | 492 | 13 | 13 | 0.0967 | 8 |
| P3 | {"score_band": ["bad"], "logistics": ["on_time"], "purchase_ym": ["2018-02"]} | 7=7 ✓ | 607 | 7 | 7 | 0.1938 | 7 |
| P4 | {"score_band": ["bad"], "logistics": ["on_time"], "purchase_ym": ["2017-11"]} | 10=10 ✓ | 630 | 10 | 10 | 0.1657 | 8 |
| P5 | {"score_band": ["bad"], "logistics": ["other"], "customer_state": ["RJ"]} | 8=8 ✓ | 392 | 8 | 8 | 0.1833 | 8 |
| P6 | {"score_band": ["mid"], "logistics": ["late"], "customer_state": ["SP"]} | 11=11 ✓ | 201 | 11 | 11 | 0.1069 | 8 |
| P7 | {"score_band": ["good"], "logistics": ["on_time"], "purchase_ym": ["2017-06"], "customer_state": ["SP"]} | 9=9 ✓ | 1019 | 9 | 9 | 0.1140 | 8 |
| P8 | {"score_band": ["good"], "logistics": ["late"]} | 25=25 ✓ | 1712 | 25 | 25 | 0.1281 | 8 |
| P9 | {"score_band": ["bad"], "logistics": ["on_time"], "purchase_ym": ["2018-08"]} | 7=7 ✓ | 440 | 7 | 7 | 0.0954 | 7 |

计数说明：candidate_reviews_total=全量候选（明确包含空正文评论，覆盖率分母用此值）；loaded_sanitized_nonempty=已加载800语料内 sanitized_text 非空（≠全量原文非空数）；full_source_nonempty_count=null（当前视图未投影全量原文非空 flag，不新增仓字段/不改已批视图）；indexed=当前激活索引映射内（index_ready=1，≤800）；全量候选 ⊇ 已索引候选

## 业务边界 B1..B9（受控 SQL；oracle 断言/真零/低n/组合实测）

| 边界 | 过滤 | 关键结果 | oracle |
|---|---|---|---|
| B1_global | {} | C01 全状态 99441 单 / C02 delivered 96478 单（late_bad=3983） | C01_global_all_orders_m16, C02_global_delivered_valid |
| B2_month_2018-06 | {"purchase_ym": ["2018-06"]} | orders=6099 rated=6075 bad=607 rate=0.0999 exploratory=False | C04_month_2018-06 |
| B3_month_2018-07 | {"purchase_ym": ["2018-07"]} | orders=6159 rated=6121 bad=592 rate=0.0967 exploratory=False | C04_month_2018-07 |
| B4_state_SP | {"customer_state": ["SP"]} | orders=40501 rated=40273 bad=4304 rate=0.1069 exploratory=False | C06_state_SP_delivered_valid |
| B5_dual_category_exists_dedup | {"categories": ["watches_gifts", "health_beauty"]} | 并集去重 14139（overlap=3） | C08_multicategory_set_dedup, C07_category_watches_gifts_full_period, C07_category_health_beauty_full_period |
| B6_month_2016-11_true_zero | {"purchase_ym": ["2016-11"]} | orders=0 rated=0 bad=0 rate=None exploratory=True | C05_month_2016_11_real_zero |
| B7_month_2016-09_low_n | {"purchase_ym": ["2016-09"]} | orders=1 rated=1 bad=1 rate=1.0000 exploratory=True | C04_month_2016-09 |
| B8_month_2016-12_low_n | {"purchase_ym": ["2016-12"]} | orders=1 rated=1 bad=0 rate=0.0000 exploratory=True | C04_month_2016-12 |
| B9_combo_month_state_category_no_expected | {"purchase_ym": ["2018-06"], "customer_state": ["SP"], "categories": ["health_beauty"]} | orders=366 rated=365 bad=26 rate=0.0712 exploratory=True | —（无独立 expected，实测审计） |

空候选/零索引路径：B1_global request_sent=True；B6_month_2016-11_true_zero request_sent=False；B7_month_2016-09_low_n request_sent=False；B8_month_2016-12_low_n request_sent=False

## PT 典型引文示例（P1；全部 78 条见 JSON；原文引用，无翻译/无伪造译文）

| review_key | order_id | doc_id | chunk_id | sim | content_sha（16） | PT 原文（头160字符） |
|---|---|---|---|---|---|---|
| rk_012b61c7593e34f5_076518 | 7ccdf2db4cb8… | 3beec9bc2ddb… | cfd48c7078b9e9d7 | 0.2616 | 47c48d22ef183f44 | Produto não chegou no prazo, que era há quase uma semana, enviei mensagem à empresa e não tive resposta. Estou sem resposta e sem ação, pela primeira vez em tod |
| rk_012b61c7593e34f5_073770 | f1bc43675473… | d6cbd99b578b… | e996eaee4a3c0388 | 0.2609 | d3c2c649f1e8b47e | Não recebi e é outro produto das minhas compras que não me entregam ! Estou começando a ficar irritada e estressada pelo atraso absurdo !! Deveriam chegar no pr |
| rk_012b61c7593e34f5_088291 | 1cb38ae65fed… | 72cc16d8bac2… | 6a685c08df663204 | 0.2584 | 6091a455bded4ef6 | Deram-me um prazo aonde não foi cumprido , pois era para dar de aniversário , mais já passou e não recebi o pedido ainda . |

引用审计：78 条全部通过（六重校验/条）；LLM：未使用。

## 局限

- M16 差评率为订单级口径；不能用 TopK 主题比例或样本比例替代
- 检索证据 ≤800 已索引候选；候选外评论不在证据面（覆盖率已分列）
- late/on_time 为观察关联非因果；不生成行业外推
- 任一比较组 rated<30 → exploratory（逐组标注；B7/B8 全量 1 单 → 必须 exploratory）
- 文本引用全部来自已批 800 语料（NB01 校验面）；全量原文非空 flag 未投影（full_source_nonempty_count=null）
- B9 月×州×品类组合无独立 expected → 实测后审计（不伪造预期）

