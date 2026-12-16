# M4 本轮交付记录

M4-01—06 共六步已由不同会话独立审批通过，root逐步放行。本页是协调汇总，独立审批JSON为各阶段权威。完整项目尚未完成。

| 阶段 | 内容 | 执行报告版本 | 独立审批 |
|---|---|---|---|
| M4-01 | 服务与检索能力核验 | 3 | [M4-01-review-2 pass](reviews/M4-01_review.md) |
| M4-02 | 口径契约与受控读视图 | 2 | [M4-02-review-2 pass](reviews/M4-02_review.md) |
| M4-03 | 真实评论小样与追溯映射 | 1 | [M4-03-review-1 pass](reviews/M4-03_review.md) |
| M4-04 | 候选约束索引与检索 | 5 | [M4-04-review-3 pass](reviews/M4-04_review.md) |
| M4-05 | 物流差评联合分析CLI | 3 | [M4-05-review-2 pass](reviews/M4-05_review.md) |
| M4-06 | 独立评测与G4收口 | 2 | [M4-06-review-2 pass](reviews/M4-06_review.md) |

## 已运行结果

- 800条真实葡语评论，独立业务索引；SQL候选硬过滤、ID/原文hash/版本关联和核心引用有效性已核验。
- 18/18独立源SQL对照实际通过，147项测试、9/9技术门禁通过；旧02结果未覆写。
- 20题冻结代理辅助回归：宏Recall@5 **85.92%**，微Recall@5 **85.00%（51/60）**，MRR@5 **1.00**。
- 中文宏81.33%/微80.00%，葡语宏90.50%/微90.00%；第二实现按实际返回键独立复算一致。
- 本run方法调用22次，其中检索API发送21次（20语义+1探针），空候选短路1次；服务端embedding调用未独立观测。本流程设计上不调用生成LLM，0是结构性声明，未作为运行时实测计数。
- 标签human_confirmed=false；05已用10个中文问题联调，属于冻结回归与中葡对照，不能称未见过的盲测。原件人工金标80%目标仍待验收。

## 真实业务观察

延迟组差评率62.42%（3983/6381），准时组9.27%（8289/89443），相差53.1523个百分点。未评分订单153/493分列；这是观察关联，不是因果结论。

[业务报告](M4-05/m4_05_analysis_report.md) · [评测报告](M4-06/m4_06_eval_report.md) · [独立计分复算](runtime/M4_06_independent_score_check_v2.md)

## 复现

在项目目录使用项目Python，输出到一个全新目录以保留已批报告：

```powershell
.\.venv\Scripts\python.exe scripts/smoke/logistics_review_query.py --run-report --out Temp/user_logistics_run
.\.venv\Scripts\python.exe evaluation/m4/g4_eval_runner.py --out Temp/user_eval_run
```

## 交接范围

原件指标当前8/20，剩12；完整M3知识接入、M5显式业务图/任务事件与默认Agent/API/UI接线、人工金标评测仍待实施。D6基础MAX评分字段DW-REP-SCORE-001须在新仓版本治理，M4重算正确不表示基础存储已修。Marketing Funnel两表Doris导入仍待。

D01—D07保护基线64条目/62文件及V1原件保持核验值。旧未通过M4-05 v2一份执行JSON未恢复，旧MD/源码精确恢复与历史局限见[注解](runtime/M4-05_post_repair_history_annotation.json)；不声称所有旧版本字节齐备。

下一步完成知识接入并把已验证的经营/物流分析服务接入显式业务编排和API。
