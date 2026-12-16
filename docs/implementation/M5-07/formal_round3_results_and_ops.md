# M5-07 正式第三轮（r3）结果与运行实况（turn5；新路径；非审批非成绩收口）

授权链：[freeze_adoption_v4](../runtime/M5-07_freeze_adoption_v4.json)
（SHA=1b0c4ac4…）+ [root_freeze_check_v4](../runtime/M5-07_root_freeze_check_v4.json)
（SHA=72531d21…，1604 checks 0 fail）→ active [round3 freeze_manifest](../../../evaluation/commerce/round3/freeze_manifest.json)
（SHA=f6fcd5c1…，159 files）。本文件记录 actual r3 真成绩、历史失败与治理命令；
[冻结 runbook](commerce_cohort_v2_runbook.md)/[v3 修复说明](architecture_v4_cohort_v3_round3.md) 原文不动。

## 1. r3 执行实况

- 命令：`.venv python -B -X utf8 evaluation/commerce/runner_v3/run_formal40_v3.py --round 3
  --serve-entry cohort_v3 --phase all --port-main 8871 --port-boundary 8872 --port-fault 8873
  --port-f07 8874 --port-f08 8875`（exit 0）
- run_dir：`output/commerce/formalrun40_v3/r3_20261206T020727Z`（01:08 前目录不存在→运行时新建）
- 运行前全核：round3 159 零漂移 / old76 零漂移 / r1+r2 score 原字节 / validator 1604 checks
  0 fail / 8871-8880 全空闲 / r3 目录不存在
- 运行后全核：159 零漂移 / old76 零漂移 / r1 官方 4/24 与 r2 真实 23/24+7/8+7/8 原字节保留
- 唯一 ID 40/40、零 dedup 污染、零超时、abort=null；运行窗口 02:07:27Z→02:17:03Z（约 9.6 分钟）
- 已知 Windows 子进程捕获 UnicodeDecodeError（外层控制台 GBK 解码噪音）再现——仅如实分层记录，
  实际 runner exit=0 与证据束核验为准；冻结代码未修

## 2. r3 真成绩（固定 grader_v3 CLI；已见回归非盲测）

| 门禁 | r3 结果 | 判定 |
|---|---|---|
| 业务（24 分母固定） | **24/24 correct**（M-03 本轮闭合：ready month_pair_compare 无 compare） | ≥22 ✓ |
| wrong-success 硬阻断 | **0** | ✓ |
| 8 negative | **8/8 pass**（O-03 本轮闭合：哨兵信封 unsupported/UNSUPPORTED_INTENT 合法拒绝） | ✓ |
| 8 fault/lifecycle | **4/8 pass**（F-05/06/07/08 过；F-08=真实健康证据三重全 true；**F-01..F-04 唯一失败项=runner_v3 集成缺陷**，见下） | ✗ |

三焦点例闭合实证：M-03 succeeded（r2 GATE_REJECTED→本轮 ready 无 compare）；O-03 合法拒绝
（r2 MODEL_DRAFT_INVALID→本轮 plan_rejected/UNSUPPORTED_INTENT，plan.json=哨兵信封逐字）；
F-08 checks 全 true 且无 None（真实 pre/post 健康+identity/StartedAt+pointer SHA 证据推导，
零手填）。

## 3. 本轮唯一未闭合项与根因（transparent；不属于 DUT 行为）

- **F-01..F-04 fail 唯一失败项**：grader 明细「共享文件字节不变=False」——runner_v3（已冻结
  159 内）finally 缺一行 `run["shared_evidence_after"] = fh3.shared_evidence()`：
  finalize_shared_evidence 在 after={} 上计算得 False 并传播进四例 injection_isolation。
- 事实核（事后只读诊断，**非运行内证据、不回填**）：运行后当前五文件 SHA 与 manifest
  before 记录逐条 MATCH——文件实际未变；False 是 after 快照缺失的传播值。
- 其余项全过：task.state/error.code/注入仅副本/真实 guard 证据在场/无执行事件/无错误成功报告。
- 判据层零责任：grader 依冻结判据机械判 fail 正确（None/False 不计 pass 语义一以贯之）。

## 4. 调用分列

- 34 normal 例=真实 glm-5.3-flash（identity 全例一致）：35 次有界调用/34 成功响应/1 例修复轮；
  **rule_shortcut_used=0**（34 traces 全实证）；budget2/timeout 不变，零新 provider
- 6 harness 例=模型0（deterministic 注入恒标记）；F-05/F-06=normal_transport 真实模型（含在 34）
- F-08 health 额外 SQL（批准视图 LIMIT 1）与业务 SQL 分列；RAGFlow 只读元数据 API；
  采样限制如实落盘（每服务每 phase 边界一次，非全时可用监控）

## 5. UI 回归（本轮新证 + r2 已证项复用）

- 复用（旧 UI/static/Graph/API/surface2 冻结未改，SHA 核后复用 r2 实证，不重复启动 8 实例）：
  F-06 低样本 badge、F-07 interrupted 横幅、MD 下载刷新 dedup、dedup 复用机制
- 本轮新证（dedup 复用 0 新模型，单列不混 40）：
  - M-02（ct_51cfe42682aa4e70）滚动至 Δshare 节：标题+表头+数据行同框
    （screenshots/formal_round3/ui_r3_m02_delta_section_titled.png——NB01 视口缺口闭合）
  - M-03（ct_fa569426c2d148c5）succeeded 全链+Δ表 67 条（ui_r3_m03_succeeded_reuse.png）
  - O-03（ct_30a98988c5cf4e01）plan_rejected→UNSUPPORTED_INTENT 合法拒绝信封
    （ui_r3_o03_unsupported_envelope.png）

## 6. 治理与下一步

- r1 官方 4/24、r2 真实 23/24+7/8+7/8、r3 真实 24/24+8/8+4/8 全部原字节保留；
  候选/诊断不当正式分数；人工 gold/原 V1 完整 G5=false；MarketingFunnel 入仓/生产集群未做如实
- 边界保持：Doris 数据版本 b1bc516f…；KB3 类 28 条；原件 8/20 指标；10 项采集完成≠入DW/KB
- **总体 target_achieved=false**（8 fault 硬条件 4/8 未全过——根因=runner_v3 集成缺陷，
  属冻结 159 内，修复须 root 变更控制授权；一行修复+正式 r4 新 run_id 重跑，不挑分不回填）
- 本回合未动任何冻结源；当前 core3 类 28 条 KB；默认 8772 供 root 通过后单独激活核验
