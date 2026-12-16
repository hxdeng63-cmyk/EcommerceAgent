# M4-06 独立计分复算（第二实现对照；差异已定位）

独立辅助复算，2026-12-04T15:11:37Z（系统 UTC 实读）。命令：`.venv/Scripts/python.exe Temp/m4_06_independent_scoring_check/run_independent_check.py`，**exit 1 = 发现 aggregate 差异**（预期输出之一；硬失败 null、20 题输入绑定完整）。

## 输入绑定（先核 SHA）
| 件 | SHA256 |
|---|---|
| m4_06_eval_report.json | `6d2f5c5e…`（=review1_snapshot manifest 同条目，30338B） |
| 冻结 cases.json | `f3d58527…`（== adoption.cases_sha256） |
| adoption | `0f1eb52c…` |
| scoring_checker.py | `2637a074…`（未改、未重跑其数学自测） |

统一 20 题输入：`citation_keys` 实际按序为 ranked；candidate/relevant 全取冻结原文件；query 文本逐一等于冻结 query（0 mismatch）；case_id=pair+lang。**报告只给候选计数 → 本复算按冻结候选宇宙核计分，不冒称独立验证其 SQL 执行。**

## 独立结果 vs 报告
| 指标 | 独立（Fraction 精确） | 报告 | 判定 |
|---|---|---|---|
| macro Recall@5 | **1031/1200 = 0.85916666…** | macro 0.85916666… | ✅ 一致 |
| **micro Recall@5** | **51/60 = 0.85**（Σhits_top5=51，Σrelevant=60） | **0.85916666…** | ❌ **报告误标** |
| macro MRR | 1 | 1 | ✅ |
| zh / pt 宏 Recall | 0.81333 / 0.905 | 同 | ✅ |
| 20 题逐项 hit/recall/mrr | 全一致（per_query_all_match=true） | — | ✅ |

**差异定位**：报告把宏平均值同时写进了 `micro_recall_at5`——**单一 aggregate 字段口径错误**。root 预检 51/60=0.85 经实际键独立复核**正确**。逐项成绩与 ranking 无异常，无证据指向 labels/剔题/重排问题；按任务书不得以改 labels/删题/重排掩盖，更正报告字段由 root 交主作者处理（本辅助不改正式报告）。

## 范围声明
数据真实来源范围为冻结 800 语料宇宙与 20 题 silver（agent_assisted、human_confirmed=false）；05 已用全部 10 个中文 query——不称 heldout/人工金标/G4 通过。checker 原样 import 复用（score_all），数学自测文件未动。工件：[unified_input_20q.json](Temp/m4_06_independent_scoring_check/unified_input_20q.json)、[independent_score_result.json](Temp/m4_06_independent_scoring_check/independent_score_result.json)、[run_independent_check.py](Temp/m4_06_independent_scoring_check/run_independent_check.py)。正式 flash 审查另派。
