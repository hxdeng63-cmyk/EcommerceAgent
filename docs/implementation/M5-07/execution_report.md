# M5-07 turn7（formal round4 完整 40）执行报告

生成：2026-12-06T03:04:56+00:00｜作者 session-4b6bddf2…（hub-30-mxb8l4x9，唯一执行/报告写者，非审批者）｜源代码作者仍 c115（179 immutable）

## 门禁结果（grader_v3 固定 CLI；summary 原文）

| 门禁 | r4 结果 | 判定 |
|---|---|---|
| 业务（24 分母固定） | **23/24 correct**（eligible 23；target ≥22：target_met） | ✓ |
| wrong-success 硬阻断 | **0** | ✓ |
| 8 negative/clarify | **8/8** | ✓ |
| 8 fault/lifecycle | **8/8**（F-01..04 本轮真闭合） | ✓ |

**target_achieved = true**（MVP8 阶段范围内）。

## 完整 40 透明清单

- run_dir：`output/commerce/formalrun40_v4/r4_20261206T025107Z`（02:51:12Z→03:01:14Z，约 10.0 分钟，runner exit=0，abort=null，40/40 唯一 ID，零 dedup 污染）
- 唯一 incorrect：**ACC-V-L-12**＝state=failed，model_attempts=2/llm_responses=0（本轮真实模型传输级失败，plan/report 产物不可读）——如实计入分母、不重跑、非 wrong-success
- 任务态分布：{"succeeded": 25, "failed": 8, "awaiting_clarification": 1}（8 failed 含 7 例 O 组合法拒绝/拒答形态 + L-12；1 awaiting_clarification 为合法澄清）
- F-01..F-04：共享文件字节不变=False 传播缺陷已由 runner_v4 finally 真采样修复，本轮 4/4 pass；F-08 checks 12 项全 true（shared_stack_untouched/shared_pointer_unchanged 真证据推导）

## 计量与保真

- 34 normal 例=真实 glm-5.3-flash（34/34 identity 一致）；rule_shortcut_used=0（34/34 trace 实证）
- attempts/responses：{"attempts=1,responses=1": 32, "attempts=2,responses=1": 1, "attempts=2,responses=0": 1}（L-12=2/0 传输失败；1 例修复轮 2/1）
- 总规划预算2/单传输 max_attempts=1/read30s 不变；6 harness 例模型0（真实 guard/SQL/checkpoint/barrier）；F-08 额外只读健康采样分列
- grader verdicts sha=`6b5483a3df4d911ebbe77431e175e29f3cd5ebaae484e647795b671a1cfa684a`，Temp 复现件逐字节相同（不手改）
- 共享 5 文件 run 前/后真采样相等且 disk 实核一致；8901-8905 运行后全释放；GBK 控制台噪音如实分层记录（r3 同类已知）

## UI 复用（SHA 核后显式 reuse，非本轮新测）

- r3：M-02 Δ节滚动（NB01 已闭）/M-03 succeeded/O-03 合法拒绝信封；r2：F-06 低n badge/F-07 interrupted 横幅——5 件 SHA 见 artifact/report JSON
- 本轮新差异仅 L-12（无报告产物可截，API/artifact 层留证）；未开额外 live/模型；旧冻结图/文档零覆盖

## 历史与边界

- r1 官方 4/24｜r2 真实 23/24+7/8+7/8｜r3 真实 24/24+8/8+4/8｜r4 真实 23/24+8/8+8/8——raw/score 全部原字节保留
- 边界仍 false：人工 gold/full V1 G5/六库全量/12指标/Funnel入仓/生产集群/demo8772 激活

## 交接

- ready_for_review=true → 待 root 独立核后派 same flash26（session-ba87a5ee… actualCLOSED2）续审 review3；实际 pass 才 8/8 收口
- turn6 报告已精确归档：`docs/implementation/M5-07/superseded/turn6_report_pre_round4run/`
