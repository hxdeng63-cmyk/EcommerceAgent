# M4-06 v2 独立计分复算（修真版报告对照：全部一致）

独立辅助复算，2026-12-04T15:32:47Z（系统 UTC 实读）。命令：`.venv/Scripts/python.exe Temp/m4_06_independent_scoring_check_v2/run_independent_check_v2.py` → **exit 0，discrepancy=false**。R1 历史（runtime/M4_06_independent_score_check.json/.md 与 Temp v1）原样保留。

## 输入绑定（先核 SHA）
| 件 | SHA256 |
|---|---|
| 当前 m4_06_eval_report.json（主 pro CLOSED11 修真版，31904B） | `a00adc85…` |
| 冻结 cases.json | `f3d58527…`（未变） |
| adoption | `0f1eb52c…`（未变） |
| scoring_checker.py | `2637a074…`（原样 import score_all；数学自测未重跑） |

20 题完整不缺不重；query/pair/lang 逐一与冻结一致；candidate/relevant 全取冻结原文件；**不使用被测 runner 字段造 expected、不导入被测 runner**；报告候选仅计数 → 按冻结候选宇宙计分，不冒称独立执行 SQL。

## 独立 Fraction 结果 vs 当前 aggregate（逐项一致）

| 指标 | 独立精确值 | 报告 | 一致 |
|---|---|---|---|
| 宏 Recall@5 | 1031/1200 = 0.85916666… | 0.8591666666666666 | ✅ |
| 微 Recall@5 | **51/60 = 0.85**（Σhits=51，Σrelevant=60） | 0.85（含 recall_hits_total/recall_relevant_total 字段） | ✅ |
| 宏 MRR | 1 | 1 | ✅ |
| zh 宏/微 | 0.81333… / 24/30=0.8 | 同 | ✅ |
| pt 宏/微 | 0.905 / 27/30=0.9 | 同 | ✅ |
| 20 题逐项 hit/recall/mrr | 全一致 | — | ✅ |

**R1 问题闭环确认**：R1 发现的"宏值误标 micro"已由主 pro 修正（现 aggregate 含 51/60 明细、macro_micro_note、语言组微平均）。

## request 记录核对（仅计数算术/源记录，非传输抓包）
报告用 `retrieval_requests` 字段（无 request_accounting 字段名，如实记录）：semantic_retrieval_api_sent=20、probe_api_sent=1、http_requests_sent_retrieval_api=21、retrieval_method_calls=22、short_circuit_calls=1、server_embedding_calls=null（自带 scope_note：仅计量 API）；per-query `request_sent=true` 计 20、`returned` 合计=100（20×5）——算术一致；empty_candidates probe `request_sent=false` 与 `zero_candidate_pairs=[]` 一致。无异常，无需重复探针。

## 边界
dev note（如实）：v2 脚本首轮 discrepancy=true 系本脚本比较误用 8dp 舍入串（差 3e-9），已改精确 Fraction 比较（checker 未改）。冻结 800 宇宙 + silver（agent_assisted、human_confirmed=false）、05 已用全部中文 query——不称 heldout/人工金标；**G4/门禁由 root 与正式 flash R2 决定，本复算不自行放行**。工件在 Temp/m4_06_independent_scoring_check_v2/。
