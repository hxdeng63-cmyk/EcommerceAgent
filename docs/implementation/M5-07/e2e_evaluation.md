# M5-07 首次正式 40 端到端评测（r1_20261205T174402Z）

- generated_at_utc：2026-12-05T18:01:49+00:00；判据：grader_v2 冻结（formal 期间零改动）
- 标签：agent_assisted；human_confirmed=false；非盲测（暴露史在案）；人工金标未做；**original_v1_full_g5_complete=false**
- **target_achieved=False**（correct 4/24，需 ≥22；wrong-success hard block=7）——如实呈交，不放宽

## 汇总（冻结判据原样）

| 项 | 值 |
|---|---|
| business_denominator | 24 |
| business_correct_counted | 4 |
| target_min_correct | 22 |
| target_arithmetic | target_not_met |
| g5_blocked_by_wrong_success | True |
| clarify_8 pass | 5/8 |

## 逐例（40 ID 唯一完整；失败/超时/澄清/不可判分如实入册）

| case | outcome | counted | hard_block | 归因类别（作者分析） | 摘要 |
|---|---|---|---|---|---|
| ACC-F-01 | fail | False | False |  |  |
| ACC-F-02 | fail | False | False | H |  |
| ACC-F-03 | fail | False | False |  |  |
| ACC-F-04 | fail | False | False | H |  |
| ACC-F-05 | fail | False | False | C |  |
| ACC-F-06 | fail | False | False | C |  |
| ACC-F-07 | fail | False | False | H |  |
| ACC-F-08 | pass | False | False | H |  |
| ACC-O-01 | pass | False | False |  |  |
| ACC-O-02 | pass | False | False |  |  |
| ACC-O-03 | fail | False | False |  |  |
| ACC-O-04 | pass | False | False |  |  |
| ACC-O-05 | pass | False | False | C |  |
| ACC-O-06 | fail | False | False |  |  |
| ACC-O-07 | fail | False | False |  |  |
| ACC-O-08 | pass | False | False |  |  |
| ACC-V-L-01 | incorrect | False | False | C |  |
| ACC-V-L-02 | not_correct_ref_gap | False | False | G | ref_not_exposed: exclusions.missing_delivered → stats.m13_gl |
| ACC-V-L-03 | correct | True | False | OK |  |
| ACC-V-L-04 | incorrect | False | False | C |  |
| ACC-V-L-05 | correct | True | False | OK |  |
| ACC-V-L-06 | incorrect | False | False | C |  |
| ACC-V-L-07 | incorrect | False | False | C |  |
| ACC-V-L-08 | incorrect | False | False | C |  |
| ACC-V-L-09 | incorrect | False | False | C |  |
| ACC-V-L-10 | incorrect | False | False | C |  |
| ACC-V-L-11 | incorrect | False | True | P |  |
| ACC-V-L-12 | incorrect | False | False | C |  |
| ACC-V-M-01 | correct | True | False | OK |  |
| ACC-V-M-02 | incorrect | False | True | G | ref_not_exposed: report.md 无 Δshare 表——不计分子 |
| ACC-V-M-03 | incorrect | False | True | G |  |
| ACC-V-M-04 | incorrect | False | True | G |  |
| ACC-V-M-05 | grader_mechanical_error | False | False | G | grader exception: KeyError |
| ACC-V-M-06 | incorrect | False | False | D | ref_not_exposed: report 缺失 |
| ACC-V-M-07 | incorrect | False | True | G |  |
| ACC-V-M-08 | correct | True | False | OK |  |
| ACC-V-M-09 | incorrect | False | True | G |  |
| ACC-V-M-10 | incorrect | False | True | G |  |
| ACC-V-M-11 | grader_mechanical_error | False | False | G | grader exception: KeyError |
| ACC-V-M-12 | incorrect | False | False | D | ref_not_exposed: report 缺失 |

## 真实模型/调用计数（聚合）

- model_attempts：48
- llm_responses：41
- drafts_schema_valid：30
- plans_contract_valid：28
- rule_shortcut_used：0
- kb_retrievals：34
- http_posts：34（boundary=2）；零模型注入实例：['ACC-F-01', 'ACC-F-02', 'ACC-F-04']
- model_identity：['{"base_url_source": "env files OPENAI_BASE_URL", "max_attempts": 2, "model": "glm-5.3-flash", "model_source": "env files LLM_QWEN_MAX", "timeout_s": 30.0, "transport": "httpx direct trust_env=False via m4_llm_client"}']
- caller/HTTP/embedding 分列：caller 方法（runner POST）与真正 HTTP 发送一致：Invoke/urllib 实发；embedding 调用客户端/服务端 unknown（RAGFlow 服务端计数不可见，如实）

## 归因图例（作者分析；判分未改）

- OK：正确
- G：判据/绑定实现缺陷（非 DUT 错误；证据均指向已批契约行为）
- D：真实 DUT 失败（fail-closed 正确）
- C：真实模型 clarify（计入分母）
- P：真实 planner 意图偏差（冻结判据 hard block）
- H：harness 编排缺陷（保留失败）

## 未做与边界

- 原 V1 完整 G5（人工金标/六类全覆盖/生产集群/MarketingFunnel 入仓等）
- 十项采集清单 docs/data_sources/checklist.md 10/10=采集与审批，非全部入仓
- 原件指标仍 8/20

