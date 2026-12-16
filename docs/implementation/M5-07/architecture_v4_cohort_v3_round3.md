# commerce cohort_v3 round3 修复技术说明（最小必要；M5-07 turn4；非审批非成绩）

授权：[M5-07_repair_round3_authorization.json](../runtime/M5-07_repair_round3_authorization.json)
（SHA=88eda45d…）。作者：整改生产集成作者 session-c115d6a2（唯一生产写者；非审批者）。
本文件为 round3 修复面最小架构/运行说明；[冻结 runbook](commerce_cohort_v2_runbook.md)、
[v3 前最终说明](architecture_v3_cohort_v2_formal_round2.md) 原文不动；当前源码=cohort_v3
（原 V1 完整 G5 与人工 gold 未完，独立轨道）。

## 1. 修复面（review-2 BF-03/04/05 → v3）

| 阻断 | 修复 | 文件 |
|---|---|---|
| BF-04（O-03 两次非法非ready形状） | prompt v3 规则 8：非执行哨兵信封（unsupported→intent="unsupported"；clarify 未识别→intent="clarify"；chain 必为二选一非 null；禁编造上下文外 intent）——由真实模型自行输出，零代码改动（planner 哨兵降级路径 L306-308 既有） | [prompt v3](../../../prompt/commerce/planner_system_v3.md)（候选 8c450636… 集成；规则8 params 行按实际语义收窄）+ [policy_v3](../../../services/commerce_planner_policy_v3.py) |
| BF-05（M-03 monthly 携 compare） | prompt v3 规则 9+形状表：monthly 禁 compare/needs_reviews/metrics_logistics；logistics 禁 metrics_monthly/d07 key；key/months 互斥——与 00 契约逐条对应，真实模型自行遵守 | 同上 |
| BF-03 残留（F-08 共享栈证据） | harness_v3：F-08 前后真实只读共享栈采样（Doris 批准视图 LIMIT 1 经 execute_approved + docker identity/StartedAt + 端口 owner；RAGFlow 容器 identity + API 端口 + 只读元数据 API）→ checks 由证据推导（探针不可用=None 不冒充）；pointer 五文件 SHA 前后等 → 布尔；proxy 键改名 shared_files_unchanged 移入说明面；**finalize_shared_evidence 单一填充路径**（formal runner 与 harness 同源） | [harness_v3](../../../evaluation/commerce/harness_v3/commerce_fault_harness_v3.py) + [health_probe_v3](../../../evaluation/commerce/harness_v3/health_probe_v3.py)（候选 6986a0e6… 集成）+ [runner_v3](../../../evaluation/commerce/runner_v3/run_formal40_v3.py) |

不变项：v2 默认比较组/per-intent 完整表/全 5 物流核心统计/不猜过滤/相对时间澄清全部保留；
provider/model（glm-5.3-flash）/预算（30s、max_attempts=1）不变；零 caseID/题文/NL 路由/oracle
常量；判据/expected/阈值/精度零变更（grader_v3 源/binding 字节未动）。

## 2. 运行命令与命名空间

```powershell
# 生产 serve v3（默认 8772；output/commerce_cohort_v3 独立命名空间）
.venv/Scripts/python.exe -X utf8 scripts/smoke/commerce_api_serve_cohort_v3.py

# 正式 r3（root 独立采用 round3 freeze 后由后续 turn 执行；本回合未运行）
.venv/Scripts/python.exe -X utf8 evaluation/commerce/runner_v3/run_formal40_v3.py `
    --round 3 --serve-entry cohort_v3 --phase all `
    --port-main 8851 --port-boundary 8852 --port-fault 8853 --port-f07 8854 --port-f08 8855
# dry-run 预检：同命令 + --dry-run

# 判分（分离；判据零变更）
.venv/Scripts/python.exe -X utf8 evaluation/commerce/grader_v3/grader.py `
    --run-dir output/commerce/formalrun40_v3/<run_id> --out <判分输出>

# 冻结校验
.venv/Scripts/python.exe -X utf8 evaluation/commerce/round3/validate_round3.py
```

F-08 健康措辞（真实证据面）：本 harness 仅 kill 自有 spawn 的 commerce 进程（listener 子
PID 命令行归属核验）；共享 Doris/RAGFlow 前后只读采样可用且容器 identity/StartedAt 一致 +
共享 pointer 五文件字节不变；单样本不证全时连续可用（sampling_limits 如实落盘）。health
SELECT 与业务 SQL 分列（探针 SQL 计入 health_probe 额外 SQL，非正式模型/业务成绩）。

## 3. 预检证据（≤2 generic 真实模型；非正式成绩）

- P1 不支持业务 → 哨兵信封（status=unsupported/intent="unsupported"/chain=monthly_ops/
  rejected_reason 在场；task failed 如实）✓
- P2 合法 monthly → ready month_pair_compare 无 compare/needs_reviews/metrics_logistics，
  真实执行 complete_verified ✓
- F-08 候选自测 12/12（CLOSED2）+ 集成后 probe 真实采样冒烟全绿（独立记录在案）；
  候选证据不回填 r2。
