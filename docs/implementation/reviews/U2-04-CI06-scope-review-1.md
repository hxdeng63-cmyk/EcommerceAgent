# U2-04-CI06-scope-review-1（CI06 验收脚本与冻结场景一致性 · 范围专审 · verdict: **pass**）

- reviewer: C · session-39801f0a-6649-41a9-829c-9761c8871f5c · flash · actual_review_turn=25
- 性质：review_kind=harness_alignment_scope_only——仅批准精确演进范围；非 U2-04 阶段审批；未运行任何服务/API/网络/模型/SQL/capability（B 仍 actual24 活动中，零干扰）
- **诊断独立确认**（冻结失败原件 08_case_U1B-CI-06.json）：t5/t6 task_id=null、dispatcher observation 全 null、released=false——U2-01 澄清门在 capability.submit 前拦截 harness 近况问句（无 task/无 worker/无许可），冻结 CI06 目标（真实 Worker 澄清收尾+许可释放）未被执行；t1/t2/t3/t4/t6b/t7 正常
- **冻结字面保真**：proposal 替换串与 cases.json U1B-CI-06 turns[4]/[5].request 逐字节一致；当前 harness t5/t6 为不同近况问句
- **可行性静态验证 13/13**（纯 resolve_turn+norm_hash，冻结快照字节）：t5/t6 新字面无近况词→rule4 不触发（根因消除）；t5 后 pending=True 但 t6 非纯月→rule3 不合并；无换月提示词→rule5 不误触→rule9 new_baseline→capability.submit；**dedup 必要+充分证明**（normalize=strip、任意状态全串键——带后缀 norm hash 与 t1/t4 必不同=新提交；无后缀必与 t1/t4 精确相撞=fixture 永不运行）；s.ask 足够、无其它 harness 改动需要
- **不降标准**：冻结 score_u1_07.py CI-06 判据字节不变（t5_settled_clarification_released/t6_second_clarification_released/t6b_real_submit_absorbed/t7 未退出拒释放/final_active_zero 全为原严格断言）——替换使机制真正执行这些断言，通过必须真实 permit/future 路径工作
- **approved_exact_scope**：path=evaluation/unified/u1_07_harness.py（oldsha=4a9dc8df…）；仅两问句替换；无其它放宽；冻结用例/oracle/scorer/runner 不动；实现由 B 独笔；实现后须真实独立 CI06+full48 复跑（阈值/分母不变）+主 U2-04 独立审批强制；harness 演进前全量结果仍=25/32+15/16=false 无历史改写
- blocking=0；non-blocking=2（NF1 仅范围批准未实施；NF2 t6 带 pending 到达为良性注记）
- fingerprints=22 纯实路径全对盘（proposal/manifest/10 快照/live harness+cases/源码/我的静态验证脚本与结果）；无动态台账绑定
- written_at: 2026-12-11T00:52:07+08:00

—— Reviewer C · flash · turn25 · 停写
