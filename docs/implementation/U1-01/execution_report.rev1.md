# U1-01 执行报告（业务能力桥接与持久任务）

- 性质：**交付独立审查用**；非自我批准。会话 `session-0ff5c6be-7ba1-4503-8ac2-d1902f162c07`，第 3 实际回合（root 派发绑定）。
- 前置已核：U1-00 审批 `U1-00_review.json`=edfee454…、prior 报告=6a9a4d94…、gate baseline 645 件 pass、root 未变源绑定清单实核 MISMATCH=0。

## 新增交付（changed_files，SHA 当前字节实算）

| 文件 | SHA256 | 内容 |
|---|---|---|
| `services/unified_tasks.py` | `fa153479…d8558e4a` | UnifiedTaskSpace：会话独占冻结三库（构造期专属路径）、五类ID映射 links 库、归属守卫、verified_result_ref、重启 interrupted 恢复 |
| `services/unified_dispatcher.py` | `c6335026…9d1e820` | 全局容量2（worker.submit 前取）、PermitReleaseRule 双条件释放（直接 import contract，未改包导出）、未启动/提交异常独立安全释放、同会话 FIFO、防泄漏防双释放台账、Worker 惰性/闲置释放 |
| `services/unified_commerce_adapter.py` | `0c8a0ebf…eb5310` | commerce_analysis 能力 submit/get/cancel/verified_result_ref；user_utterance+resolved_question（后者=question_raw）；create_or_reuse 唯一去重权威；调用线程仅入队；U1-02 注入缝预留 |
| `probes/probe_u1_01_core.py` | `c9815510…487fb0f` | fixture 调度探针（27 checks 全过） |
| `probes/probe_u1_01_real_bridge.py` | `2d9912e4…09beea4` | 真实桥接探针（真实 LLM+SQL） |
| `probes/evidence/core_result.json` | `b342c5ae…7da5b59` | fixture 原始证据（观测/台账/线程/旧M5哈希） |
| `probes/evidence/real_bridge_result.json` | `626ae2bf…fca2a66` | 真实执行原始证据 |
| `probes/evidence/real_bridge_artifacts/ct_10420614167e4e4b_report.json` | `014a6ae7…e250fe` | 真实 Graph Report（绑定执行） |
| 同目录 `report.md`/`plan.json`/`decision.json` | `fbc27401…`/`08ec0366…`/`36ee9c59…` | 真实执行留档 |

## 真实桥接结果（REAL）

- 问题「2018年6月经营情况如何？」→ `ct_10420614167e4e4b`，**succeeded**，chain=monthly_ops，plan_fingerprint=e355ccbf…，**12.2s**。
- 事件链：task_created→plan_ok→**sql_ok**→analysis_ok→validate_ok→report_ok→task_succeeded（真实 v3 planner LLM + 真实 Doris SQL + 真实 Report）。
- runner 线程=commerce-worker_0（非调用线程）；许可释放=execution_settled（双条件）。
- 同题复用：dedup_existing、同 task_id、事件/许可数不变、**零新 SQL**；旧 M5 库哈希前后一致零触碰。
- 真实调用分母：尝试4次、业务成功3次、证据完整2次、**业务失败0**（两次为探针自身缺陷：F5 证据写盘失败、F6 提前收场，均如实记录）。

## 任务书实测项 → 证据（fixture 机制 27 checks 全过，原始数据在 core_result.json）

| 实测项 | 证据 |
|---|---|
| (a) 两会话同规范化问句→不同task_id+各自报告绑定 | T1（含规范化同键；各自 report_sha 实算） |
| (b) 同会话复用同task_id零新SQL | T2 + 真实任务 R2 复验 |
| (c) 固定store路径/旧M5并存 | T3/R3（重开同路径；旧库哈希不变） |
| (d) 竞争≤2/FIFO/许可无泄漏 | T4（interval 实测、同会话起始序=提交序、4acquire=4release、终态槽=2） |
| 真实提交到Graph/Report | R1 |
| 取消与interrupted | T5（running 标志不提前释放；queued 原子终态）+ T7（重启 interrupted 不重放）+ T10（提交异常→interrupted） |
| 两个澄清收口后仍可提交、FIFO 不锁死、不自动取消 | T6 |

## 补充令合规

R2-N7 经 `from agent.unified.contract import` 直接使用（contract/__init__ 字节零改动）；N5 去重唯一权威=create_or_reuse 三步零改动；挂起不被自动取消（禁假收口）；AtomicStore 事件库=同 _system 下 `commerce_events.sqlite`（T9）；U1-02 仅预留 runner/planner_factory 缝（无未计费代理，不越阶段）。

## 失败与修复（全部如实保留）

F1 探针路径层级错；F2 生产模块 require_owned 缺 row_factory（探针首轮发现当场修复）；F3 释放/退出时刻时钟不一致（补 released_at_mono）；F4 设计缺陷（未派发任务取消会超发槽位）运行前修正为队列移除路径；F5/F6 真实探针自身缺陷（见分母说明）。

## 门禁核验事实（非阶段审批）

真实桥接成功=pass；ID可追溯=pass；全局并发/FIFO/去重/隔离经实际调度验证=pass；无绕开持久层=pass。阶段裁决权在独立审查。

## 约束

零 git/依赖/全局配置变更；未启服务未绑端口（仅进程内线程且全部 shutdown）；645/cases/审批/root 台账零触碰；temp 成功后清理、真实 Report 留档；business LLM+SQL 仅真实桥接一次绑定执行（另2次成功执行如实记录于分母）。

**ready_for_review = true**（仅为可送审状态，无自我 pass）。停写，等待独立审查。
