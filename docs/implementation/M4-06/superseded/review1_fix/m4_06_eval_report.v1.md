# M4-06 G4 收口独立评测（report_version=1）

- generated_at_utc=2026-12-04T15:04:46+00:00；label_source=**agent_assisted**（human_confirmed=false）；cases sha 绑定 adoption
- 暴露口径：05 联调已运行全部 10 个中文 query（top8）；本基准为冻结代理辅助回归基准/中葡对照（20 query 全轮实跑），非首次 heldout 盲测；expected 自检索前冻结未改，与此不矛盾

## G4 硬门禁

- ✓ candidates_equal_frozen_all_pairs
- ✓ returned_keys_all_in_candidates
- ✓ citation_audit_100pct
- ✓ version_checks_pass
- ✓ numeric_sql_matches_oracle
- ✓ snapshot_consistent
- ✓ noise_probe_all_returned_in_sql_candidates
- ✓ empty_candidates_short_circuit_no_http

- **全部通过：True**（数字 SQL 对照 oracle：True）

## 成绩（agent_assisted silver 范围内解释）

- 查询计分：20（top_k=5）
- **Recall@5 macro=0.8591666666666666**（设计目标 ≥0.8——达到设计目标；这是设计目标而非既有实测）
- MRR macro=1.0；micro Recall@5=0.8591666666666666
- zh：queries_scored=10 Recall@5=0.8133333333333332 MRR=1.0
- pt：queries_scored=10 Recall@5=0.905 MRR=1.0

## 冻结 10 pair（SQL 候选=冻结 ✓；逐 query 明细见同源 JSON）

| pair | 过滤 | 候选 | zh Recall@5 | zh MRR | pt Recall@5 | pt MRR |
|---|---|---|---|---|---|---|
| P1 | `{"score_band": ["bad"], "logistics": ["late"], "purchase_ym": ["2018-03"]}` | 16 ✓ | 0.5 | 1.0 | 1.0 | 1.0 |
| P10 | `{"score_band": ["good"], "logistics": ["on_time"], "purchase_ym": ["2018-04"]}` | 41 ✓ | 1.0 | 1.0 | 1.0 | 1.0 |
| P2 | `{"score_band": ["bad"], "logistics": ["on_time"], "purchase_ym": ["2018-07"]}` | 13 ✓ | 0.6666666666666666 | 1.0 | 1.0 | 1.0 |
| P3 | `{"score_band": ["bad"], "logistics": ["on_time"], "purchase_ym": ["2018-02"]}` | 7 ✓ | 1.0 | 1.0 | 1.0 | 1.0 |
| P4 | `{"score_band": ["bad"], "logistics": ["on_time"], "purchase_ym": ["2017-11"]}` | 10 ✓ | 0.8 | 1.0 | 0.8 | 1.0 |
| P5 | `{"score_band": ["bad"], "logistics": ["other"], "customer_state": ["RJ"]}` | 8 ✓ | 1.0 | 1.0 | 0.5 | 1.0 |
| P6 | `{"score_band": ["mid"], "logistics": ["late"], "customer_state": ["SP"]}` | 11 ✓ | 1.0 | 1.0 | 1.0 | 1.0 |
| P7 | `{"score_band": ["good"], "logistics": ["on_time"], "purchase_ym": ["2017-06"], "customer_state": ["SP"]}` | 9 ✓ | 1.0 | 1.0 | 1.0 | 1.0 |
| P8 | `{"score_band": ["good"], "logistics": ["late"]}` | 25 ✓ | 0.5 | 1.0 | 0.75 | 1.0 |
| P9 | `{"score_band": ["bad"], "logistics": ["on_time"], "purchase_ym": ["2018-08"]}` | 7 ✓ | 0.6666666666666666 | 1.0 | 1.0 | 1.0 |

- LLM 尝试/成功=0/0；client 检索请求=22（≠服务端 embedding 调用次数）

## 局限

- silver 为 agent 辅助标注（显式争议项保留）；不宣称人工金标准确率
- Recall@5 为该冻结集上的代理辅助成绩；设计目标 ≥0.80 为设计目标——实测见 aggregate，未达标则如实表述未达标
- 检索面仅 ≤800 已索引候选；覆盖率已分列
- 失败类型计 client 短路与 gate 拒绝；服务端内部重试未独立观测

