# M4-06 执行报告（M4-06 独立评测与G4收口）

- 报告版本：**2**（由 JSON report_version 渲染；权威=execution_report.json，本 MD 同源机械生成）；generated_at_utc=2026-12-04T15:30:15+00:00
- ready_for_review=**True**；awaiting root 交原 flash 复审当前新 SHA 并另做第二实现计分；未真实 pass 不放 G4；NOT self-approved；B01/B02 已收口（v1 原字节归档 superseded/review1_fix/ + root snapshot runtime/M4-06_review1_snapshot 双保留，历史 SHA 指归档不指被覆写路径）
- 执行者：origin `hub-2-mx8hm9eq` / session `session-da2c37a1-8b36-4e57-91d3-f82b45f0edfc` / pro/glm-5.3-flash/yijing（同附着续办）

## 前置（已核验）

- M4-01..05 独立 pass（5/6）；M4-05-review-2 pass；04 hold 已释放
- 冻结输入（先于首次检索复核）：adoption 四 SHA 绑定全等（cases `f3d58527509e9ac6…`）；10 pair/20 query；judgments 0-1；query 无 key 泄露
- D01-D07 保护基线 64 项零漂移；D7 账户/CLI 必要不变（未重跑 ETL）

## G4 硬门禁（发布完整报告前提）

- ✓ candidates_equal_frozen_all_pairs
- ✓ returned_keys_all_in_candidates
- ✓ citation_audit_100pct
- ✓ version_checks_pass
- ✓ numeric_sql_matches_oracle
- ✓ numeric_18case_crosscheck_pass
- ✓ snapshot_consistent
- ✓ noise_probe_all_returned_in_sql_candidates
- ✓ empty_candidates_short_circuit_no_http
- **全部通过=True**；数字 SQL 对照 18 独立 oracle 全 match（非被测模板生成 expected）

## 成绩（agent_assisted silver 范围；设计目标非既有实测）

- **Recall@5 macro=0.8591666666666666 / micro=0.85（micro 分数 51/60）**；当前代理辅助基准达到 80% 参考阈值（macro=Σ逐题平均；micro=51/60=0.85 分列）——V1 原件 80% 阈值基于人工标注核心问题，本轮 silver 仅数值参考，不称原件人工目标已达成
- MRR macro=1.0；micro Recall@5=0.85；queries_scored=20
- zh：Recall@5=0.8133333333333332 MRR=1.0（n=10）
- pt：Recall@5=0.905 MRR=1.0（n=10）
- 暴露如实：05 联调已运行全部 10 个中文 query（top8）；本基准为冻结代理辅助回归基准/中葡对照（20 query 全轮实跑），非首次 heldout 盲测；expected 自检索前冻结未改，与此不矛盾

## 冻结 10 pair（SQL 候选=冻结；逐 query 见同源 JSON）

| pair | 过滤 | 候选 | zh R@5 | zh MRR | pt R@5 | pt MRR |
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

- LLM：not_invoked_by_design=True（结构性断言；attempts/successes=0/0 为常量，非实测 hook 计数）
- 本 run 请求：语义实发 20 + 探针实发 1 = 检索 API HTTP 21；方法调用 22（短路 1 次未发送）；server_embedding_calls=None（未独立观测）

## 边界与残留风险

- 不改 01-05 已批实现（有真实缺陷由 root 安排定点返修）；未发现需返修缺陷
- 不重跑 D6 ETL/不重载 activeB/不改 release pointer/gate/不重嵌 800/不重建 KB
- 不写 reviews/global；不递归派子 Agent；LLM 尝试=0（语言生成未使用）
- 不宣称全项目或 M5 完成（六阶段后余 root 统筹收尾）；heldout 盲测未做（如实披露 05 中文联调暴露）
- 服务端 embedding 实际调用次数未独立观测（client 请求数如实分列）
- 阶段范围：8/20 原件编码完成、剩 12 未编码；D6 MAX 字段待新仓版本；M5/API/UI 未做——不称全项目完成
- silver 标签含显式争议项（agent 辅助，human_confirmed=false）；后续人工抽核可能改变个别判定
- Recall 为 ≤800 已索引候选内的成绩；候选外评论不在评测面
- ANN 近似导致跨窗口波动（04 NB-11）；本轮成绩为窗口快照
- pt 0.905 vs zh 0.8133 的语言差未做显著性检验（样本 20）

## pinned 当前值（生成期实算）

- cases=f3d58527509e9ac6… index_ptr=1dd2efcd2bcba472… eval=a00adc85989a49b9…
- 历史 old→new 指向 superseded 归档路径（03 重建/02 注解等已核凭据如实引用，不误判漂移）

