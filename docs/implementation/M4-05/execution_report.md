# M4-05 执行报告（M4-05 物流差评联合分析CLI）

- 报告版本：**3**（由 JSON report_version 渲染；权威=execution_report.json，本 MD 同源机械生成）；generated_at_utc=2026-12-04T14:45:05+00:00
- ready_for_review=**True**；awaiting root 交原 flash 复审（绑定本轮新报告 SHA）；NOT self-approved；不自开 M4-06；B-01 已收口：真实 CLI 重跑（隔离目录，exit 0）→ 提升当前；已冻 v2 原字节归档 superseded/b01fix/（旧内嵌错值为历史事实，不倒写）
- 执行者：origin `hub-2-mx8hm9eq` / session `session-da2c37a1-8b36-4e57-91d3-f82b45f0edfc` / pro/glm-5.3-flash/yijing（同附着续办，无新 spawn job）

## 前置（已核证）

- M4-01..04 独立 pass（4/6）；M4-04-review-3 verdict=**pass**（0 blocking，绑定 v5 报告 5405018a…）
- root hold 释放：ROOT-M4-04-POST-UNKNOWN released（release 文件 sha 见 artifact_index）；M4-06/G4 完整收口仍 gated

## 版本（当前 pointer 实读，非硬编码）

- index：seq=2 version=`b80e9cc017a539b4…`（binding 57ab2c07305f604a…，dataset 162c16d3…，expected 800/800/800）
- corpus：seq=1 version=`9b660bc6b0aaac22…`；D6=`b1bc516f5a49736d…` @ commerce_dw_cand_gb1bc516f5a49_r01
- 业务报告起止 D6+corpus+index 三方快照全等（all_equal=true）

## 计数分列（防分母污染）

- **订单 M16**：delivered_valid cohort（D04 代表评分口径；rated/bad/率；0 分母 NULL；<30 exploratory 逐组标注）——模板 m4_stats_cohort/m4_stats_global_all/m4_m13_global/m4_m15_global 零改动
- **全量候选评论**：同业务过滤 COUNT（total 明确包含空正文；nonempty/indexed 分列）
- **已索引候选**：≤800 index_ready=1 + 覆盖率；search.coverage 仅已给入候选口径
- raw score_band 仅过滤评论证据；other=m13_eligible=0 检索对照（非 M13 合格 late/on_time）——口径分离写入 counts_legend

## 全量交叉核对（SQL vs 02 oracle，全部一致）

- M13 delivered_total=96478 base=96470 late=6534 排除 0/8/0
- M15 代表评分订单=98673 avg=4.0864；M16 全局 bad=14494 rated=98673

## 真实业务报告 R1：late vs on_time M16 差评率（全 delivered_valid 群）

- late：rated=6381 bad=3983 unrated=153 rate=0.6242
- on_time：rated=89443 bad=8289 unrated=493 rate=0.0927
- 差（百分点）=**53.1523**；观察关联非因果；unrated 另列

## 冻结 10 case（SQL 一致性 + 三路计数 + 引用审计）

| case | 过滤 | 语料切片=冻结 | 全量候选(含空正文) | 已加载非空 | 已索引 | M16 rate | 引用 |
|---|---|---|---|---|---|---|---|
| P1 | `{"score_band": ["bad"], "logistics": ["late"], "purchase_ym": ["2018-03"]}` | 16=16 ✓ | 881 | 16 | 16 | 0.2117 | 8 |
| P10 | `{"score_band": ["good"], "logistics": ["on_time"], "purchase_ym": ["2018-04"]}` | 41=41 ✓ | 5385 | 41 | 41 | 0.1179 | 8 |
| P2 | `{"score_band": ["bad"], "logistics": ["on_time"], "purchase_ym": ["2018-07"]}` | 13=13 ✓ | 492 | 13 | 13 | 0.0967 | 8 |
| P3 | `{"score_band": ["bad"], "logistics": ["on_time"], "purchase_ym": ["2018-02"]}` | 7=7 ✓ | 607 | 7 | 7 | 0.1938 | 7 |
| P4 | `{"score_band": ["bad"], "logistics": ["on_time"], "purchase_ym": ["2017-11"]}` | 10=10 ✓ | 630 | 10 | 10 | 0.1657 | 8 |
| P5 | `{"score_band": ["bad"], "logistics": ["other"], "customer_state": ["RJ"]}` | 8=8 ✓ | 392 | 8 | 8 | 0.1833 | 8 |
| P6 | `{"score_band": ["mid"], "logistics": ["late"], "customer_state": ["SP"]}` | 11=11 ✓ | 201 | 11 | 11 | 0.1069 | 8 |
| P7 | `{"score_band": ["good"], "logistics": ["on_time"], "purchase_ym": ["2017-06"], "customer_state": ["SP"]}` | 9=9 ✓ | 1019 | 9 | 9 | 0.1140 | 8 |
| P8 | `{"score_band": ["good"], "logistics": ["late"]}` | 25=25 ✓ | 1712 | 25 | 25 | 0.1281 | 8 |
| P9 | `{"score_band": ["bad"], "logistics": ["on_time"], "purchase_ym": ["2018-08"]}` | 7=7 ✓ | 440 | 7 | 7 | 0.0954 | 7 |

## 业务边界 B1..B9（受控 SQL；oracle 断言/真零/低n/组合实测）

| 边界 | 过滤 | 关键结果 | oracle |
|---|---|---|---|
| B1_global | `{}` | C01_all=99441 C02_delivered=96478 m13_excluded=8 | C01_global_all_orders_m16, C02_global_delivered_valid |
| B2_month_2018-06 | `{"purchase_ym": ["2018-06"]}` | orders=6099 rated=6075 bad=607 rate=0.0999 exploratory=False | C04_month_2018-06 |
| B3_month_2018-07 | `{"purchase_ym": ["2018-07"]}` | orders=6159 rated=6121 bad=592 rate=0.0967 exploratory=False | C04_month_2018-07 |
| B4_state_SP | `{"customer_state": ["SP"]}` | orders=40501 rated=40273 bad=4304 rate=0.1069 exploratory=False | C06_state_SP_delivered_valid |
| B5_dual_category_exists_dedup | `{"categories": ["watches_gifts", "health_beauty"]}` | union_dedup=14139 | C08_multicategory_set_dedup, C07_category_watches_gifts_full_period, C07_category_health_beauty_full_period |
| B6_month_2016-11_true_zero | `{"purchase_ym": ["2016-11"]}` | orders=0 rated=0 bad=0 rate=None exploratory=True；空候选短路 request_sent=False | C05_month_2016_11_real_zero |
| B7_month_2016-09_low_n | `{"purchase_ym": ["2016-09"]}` | orders=1 rated=1 bad=1 rate=1.0000 exploratory=True；空候选短路 request_sent=False | C04_month_2016-09 |
| B8_month_2016-12_low_n | `{"purchase_ym": ["2016-12"]}` | orders=1 rated=1 bad=0 rate=0.0000 exploratory=True；空候选短路 request_sent=False | C04_month_2016-12 |
| B9_combo_month_state_category_no_expected | `{"purchase_ym": ["2018-06"], "customer_state": ["SP"], "categories": ["health_beauty"]}` | orders=366 rated=365 bad=26 rate=0.0712 exploratory=True | —（无独立 expected，实测审计） |

- 引用审计 **78 条 0 失败**（六重校验/条）；LLM 未使用

## PT 典型引文示例（P1 前 3 条；全部 78 条见同源 JSON；原文引用，无翻译/无伪造译文）

| review_key | order_id | doc_id | chunk_id | sim | content_sha(16) | PT 原文（头160字符） |
|---|---|---|---|---|---|---|
| rk_012b61c7593e34f5_076518 | 7ccdf2db4cb8… | 3beec9bc2ddb… | cfd48c7078b9e9d7 | 0.2616 | 47c48d22ef183f44 | Produto não chegou no prazo, que era há quase uma semana, enviei mensagem à empresa e não tive resposta. Estou sem resposta e sem ação, pela primeira vez em tod |
| rk_012b61c7593e34f5_073770 | f1bc43675473… | d6cbd99b578b… | e996eaee4a3c0388 | 0.2609 | d3c2c649f1e8b47e | Não recebi e é outro produto das minhas compras que não me entregam ! Estou começando a ficar irritada e estressada pelo atraso absurdo !! Deveriam chegar no pr |
| rk_012b61c7593e34f5_088291 | 1cb38ae65fed… | 72cc16d8bac2… | 6a685c08df663204 | 0.2584 | 6091a455bded4ef6 | Deram-me um prazo aonde não foi cumprido , pois era para dar de aniversário , mais já passou e não recebi o pedido ainda . |

## 过滤补齐路线

- 新模块 `services/m4_query_filters.py`（root 预授权路线）；04 已批模块零改动（零改动 → 无需 superseded_M4-04 归档（root 条件：仅当确需改 04 模块时归档））

## 命令与失败迭代（本轮如实）

- py_compile（5 个新文件）+ unittest logistics 两件 → exit=初跑 1F+3E（测试自身 3 处错误：Temp 路径键/pp 断言值/重复 band 预期；生产代码 build_artifact_index Temp 路径 fallback 修正）→ 23/23 OK
- 全套 unittest discover tests/m4 → exit=125/125 OK
- logistics_review_query.py --validate → exit=首跑 exit4（两处测试性缺陷：白名单漏传 M4_VIEWS_V2、ok 聚合比较 dict vs str）→ 修正后 10/10 case guard ok
- --list-cases → exit=0
- --run-case P1 → exit=三次迭代：CANDIDATE_UNIVERSE_MISMATCH（881 vs 16——冻结宇宙=800 语料内切片，按 cases.json candidate_universe_note 修正为 index_ready=1 切片）→ CITATION_DATASET_MISMATCH（search 证据无 dataset_id 字段，改对照 retriever dataset 状态）→ CITATION_TEXT key（manifest identity records 为平铺键）→ ok（16=16、8 citations）
- --run-report → exit=0

## 边界

- 不改 04 已批模块（review_retrieval/build_candidates_sql/builder/transport 零改动→无需 05/superseded_M4-04 归档）
- 不重嵌 800/不重建 KB/不改 corpus/index identity/dataset/doc/chunk
- 不改 03/02/D6/D7 保护面；不写 reviews/global；不开始 M4-06
- LLM 未调用（不伪造响应）；不开放自然语言 SQL
- 任一比较组 rated<30 → exploratory 标注（本批 10 case 无；R1 两组均 ≥30）；不生成因果/行业外推结论
- 凭据零打印零 argv；RAGFlow/HTTP ≤30s 有界（实例级 transport）

## pinned 当前值（生成期实算）

- index=1dd2efcd2bcba472… corpus=041e9616f379593d… cases=f3d58527509e9ac6… biz_report=57e4c4b59088f2b5…
- 历史 old→new 绑定一律指向 superseded/ 归档路径（M4-01..04 各轮已归档，本报告不复制旧指纹）

