# M4-05 物流差评联合分析业务报告（report_version=1）

- generated_at_utc=2026-12-04T14:00:23+00:00；重跑：`.venv/Scripts/python.exe -X utf8 scripts/smoke/logistics_review_query.py --run-report`
- 版本：corpus `9b660bc6b0aaac22…`（seq=1）；index `b80e9cc017a539b4…`（seq=2）；D6 `b1bc516f5a49736d…`；起止三方快照全等
- 前置：M4-04-review-3 pass（0 blocking；sha 见 artifact_index）；runtime/M4-04_root_gate_release.json（ROOT-M4-04-POST-UNKNOWN released）

## 全量口径交叉核对（SQL vs 02 oracle）

- M13：delivered_total=96478 base=96470 late=6534 排除 est/del/异常=0/8/0（全部=oracle）
- M15：代表评分订单=98673 avg=4.0864
- M16 全局（C01）：bad=14494 rated=98673

## 真实业务报告：late vs on_time M16 差评率（全 delivered_valid 群；D04 口径）

- late：rated=6381 bad=3983 rate=0.6242
- on_time：rated=89443 bad=8289 rate=0.0927
- 差（百分点，late−on_time）：53.1523
- 口径：观察关联非因果；unrated 另列（cohort 详细列见 JSON order_cohort_stats）；raw 证据过滤不改变本口径

## 冻结 10 case（SQL 候选一致性 + 三路计数 + 证据引用）

| case | 过滤 | SQL候选=冻结 | 全量候选(含空正文) | 非空文本 | 已索引 | 证据 |
|---|---|---|---|---|---|---|
| P1 | `{"score_band": ["bad"], "logistics": ["late"], "purchase_ym": ["2018-03"]}` | 16=16 ✓ | 881 | 16 | 16 | 8 |
| P10 | `{"score_band": ["good"], "logistics": ["on_time"], "purchase_ym": ["2018-04"]}` | 41=41 ✓ | 5385 | 41 | 41 | 8 |
| P2 | `{"score_band": ["bad"], "logistics": ["on_time"], "purchase_ym": ["2018-07"]}` | 13=13 ✓ | 492 | 13 | 13 | 8 |
| P3 | `{"score_band": ["bad"], "logistics": ["on_time"], "purchase_ym": ["2018-02"]}` | 7=7 ✓ | 607 | 7 | 7 | 7 |
| P4 | `{"score_band": ["bad"], "logistics": ["on_time"], "purchase_ym": ["2017-11"]}` | 10=10 ✓ | 630 | 10 | 10 | 8 |
| P5 | `{"score_band": ["bad"], "logistics": ["other"], "customer_state": ["RJ"]}` | 8=8 ✓ | 392 | 8 | 8 | 8 |
| P6 | `{"score_band": ["mid"], "logistics": ["late"], "customer_state": ["SP"]}` | 11=11 ✓ | 201 | 11 | 11 | 8 |
| P7 | `{"score_band": ["good"], "logistics": ["on_time"], "purchase_ym": ["2017-06"], "customer_state": ["SP"]}` | 9=9 ✓ | 1019 | 9 | 9 | 8 |
| P8 | `{"score_band": ["good"], "logistics": ["late"]}` | 25=25 ✓ | 1712 | 25 | 25 | 8 |
| P9 | `{"score_band": ["bad"], "logistics": ["on_time"], "purchase_ym": ["2018-08"]}` | 7=7 ✓ | 440 | 7 | 7 | 7 |

各 case 完整 SQL/参数/分母/指标/引用链见 JSON（单一权威）；本文为机械渲染视图。

## 局限

- M16 差评率为订单级口径；不能用 TopK 主题比例或样本比例替代
- 检索证据 ≤800 已索引候选；候选外评论不在证据面（覆盖率已分列）
- late/on_time 为观察关联非因果；不生成行业外推
- 任一比较组 rated<30 → exploratory（本报告逐组标注）
- 文本引用全部来自已批 800 语料（NB01 校验面）；未投影非空 flag 的面以全部评论为分母并另列 nonempty

引用审计：78 条全部通过；LLM：未使用。
