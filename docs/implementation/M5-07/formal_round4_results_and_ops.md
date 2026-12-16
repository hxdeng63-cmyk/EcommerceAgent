# M5-07 正式第四轮（r4）结果与运行实况（turn7；非审批非成绩收口）

授权链：[executor_transfer_v3](../runtime/M5-07_executor_transfer_v3.json)（SHA=45c1cc45…）+ [freeze_adoption_v5](../runtime/M5-07_freeze_adoption_v5.json)（SHA=5d82d018…）+ [root_freeze_check_v5](../runtime/M5-07_root_freeze_check_v5.json)（SHA=86aa5c42…）→ active [round4 freeze_manifest](../../../evaluation/commerce/round4/freeze_manifest.json)（SHA=b2eb80f3…，179 files，validator 1795/0×2）。本文件记录 actual r4 真成绩；[r3 ops](formal_round3_results_and_ops.md) 原文不动。

## 1. r4 执行实况

- 命令：`.venv python -B -X utf8 evaluation/commerce/runner_v4/run_formal40_v4.py --round 4 --serve-entry cohort_v3 --phase all --port-main 8901 --port-boundary 8902 --port-fault 8903 --port-f07 8904 --port-f08 8905`（exit 0）
- run_dir：`output/commerce/formalrun40_v4/r4_20261206T025107Z`（02:51:12Z→03:01:14Z，约 10 分钟；唯一 ID 40/40、零 dedup、abort=null）
- 运行前全核：round4 179 零漂移（validator 1795/0）/权威链 4 SHA/preformal 快照 215/215+live 8/8 抽查/8901-8910 全空闲
- 运行后全核：179 零漂移复跑 0 fail/共享 5 文件 disk==manifest/8901-8905 全释放/GBK 噪音如实分层（r3 同类已知）

## 2. r4 真成绩（固定 grader_v3 CLI；已见回归非盲测）

| 门禁 | r4 结果 | 判定 |
|---|---|---|
| 业务（24 分母固定） | **23/24 correct**（≥22：target_met） | ✓ |
| wrong-success 硬阻断 | **0** | ✓ |
| 8 negative | **8/8 pass** | ✓ |
| 8 fault/lifecycle | **8/8 pass**（F-01..04 真闭合=runner_v4 修复实证；F-08 12 检查全 true） | ✓ |

**target_achieved=true**（MVP8 阶段范围）。唯一 incorrect=ACC-V-L-12（state=failed；model_attempts=2/llm_responses=0 传输级失败；如实保留不重跑）。

## 3. 计量分列

- 34 normal 例=真实 glm-5.3-flash（identity 全例一致）：rule_shortcut_used=0（34/34）；attempts：32×1/1、1×2/1（修复轮）、1×2/0（L-12 失败）；budget2/单传输1/read30s 不变
- 6 harness 例=模型0；F-05/06=normal 真实模型；F-08 额外只读健康 SQL/元数据 API 分列
- grader verdicts sha=6b5483a3…；Temp 复现件逐字节相同；共享 5 文件 before/after 真采样相等+disk 一致

## 4. UI 复用（必要项最小化）

- DUT/API/UI/surface 全字节未改（179 validator 前后双 0 fail）→ 显式 reuse r3 M-02/M-03/O-03 与 r2 F-06/F-07 五图（SHA 核后引用，非本轮新测）
- L-12 无报告产物可截（API/artifact 层留证）；未开额外 live/模型；旧冻结图/文档零覆盖；demo 8772 未启动

## 5. 治理与下一步

- r1 4/24（官方）、r2 23/24+7/8+7/8、r3 24/24+8/8+4/8、r4 23/24+8/8+8/8 全部原字节保留；候选/诊断不当正式分数
- **总体 target_achieved=true**（MVP8 范围）；ready_for_review=true → 待 root 独立核后派 same flash26 续审 review3，实际 pass 才 8/8 收口
- 边界保持：人工 gold/full V1 G5/六库全量/12 指标/Funnel 入仓/生产集群未做如实 false；Doris 数据版本/KB3 类 28 条原件边界不变
- turn6 报告精确归档于 `superseded/turn6_report_pre_round4run/`；本 ops 与新报告均新路径，旧 179 freeze 文档零改动
