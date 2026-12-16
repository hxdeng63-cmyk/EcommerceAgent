# U2-01 执行报告：MT-05 缺月先澄清

- 执行者：session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf（支持B转U2-01记录实施者），**actual_execution_turn=12**（前次 CLOSED11）；非自审批，交原 native flash C 独立复审。
- 生产改动：`agent/unified/conversation.py` 演进 `438d8db0…→f49213dd5ac8c639…`（+22 行纯插入澄清门）；`services/unified_runtime.py` 保持 `b3ccb81d…` 不变（授权保留未用）。context.py/contract.py/冻结48/评分器零改动。

## 实现与机制
context.py规则4缺月置clarify_pending=true但action=commerce下沉Planner；conversation.ask在submit前无澄清门→原T1真实sql_ok且succeeded，与pending矛盾（B9只读定位）

修法：conversation.py commerce提交前新增澄清门：clarify_pending→_persist(state=awaiting_clarification)+返回state=awaiting_clarification/clarification_message/answer/task_id=None（零capability.submit/零worker/零SQL）；规则3 clarify_followup合并通路与旧worker awaiting分支（L201-205）字节未动

## Checks（全部 pass）
- **mechanism_probe**：20/20：P1门拦截(submit0/task None/state awaiting/persist行flag=1,state=awaiting)/P2纯月合并恰1次submit/P3带月不澄清/P4换月+coref不误拦/P5 unsupported不变/P6 knowledge不变/P7 force_commerce不退化/P8重开同store续接/N1旧awaiting通路源文本原样
- **real_mt05_x3**：3个独立conversation经POST /api/unified/ask（mode=conversation,capability=auto,glm-5.4+真实Doris）：T1『看一下订单差评率的近况。』全部state=awaiting_clarification/task_id=null/latency~0.1s零child零SQL；T2『2018年6月。』全部rule=clarify_followup恰一次真实提交succeeded；原冻结score_u1_07.py L773-794判据逐表达式复验5/5（t1_clarified/t1_no_sql_executed/t2_month_followup/t2_cohort_2018_06真实数字6099/6075/607/0.0999/t1_zero_child_rows强实测）×3全过
- **mt06_style_override_regression**：真实换月对（T1带月succeeded→T2『换成2018年7月看看。』rule=month_override新task succeeded 4/4）——可继承路径未被门误拦；MT02去重/MT09重启续接/MT12拒答由context.py规则字节未动+机制探针P3/P4/P8佐证，未重跑全例
- **service_lifecycle**：8774先验空闲→起自有实例pid=30392（glm-5.4）→【R1】我方job_kill卡住wrapper时连带进程树致服务亡（连接拒绝，首探针尝试无数据写入）→如实重启pid=33024→全部真实轮→stop_unified确认pid gone/8774 free/8772 pid 6624前后不变
- **u2_gate_baseline**：python -X utf8 ops/dsh/u2_gate.py baseline → exit 0：{baseline: pass, protected_original_files: 645, u2_archived_files: 9}（原始stdout存probes/evidence/u2_gate_baseline_stdout.txt）
- **persistence_tree**：完整运行树持久保留output/unified/u2_mt05_20261210T155050/（72文件：conversations库/plan/report/decision/events/SQLite/未来树），逐文件SHA入real_tree_manifest.json；无悬空ref

## 失败与修复（如实分母）
- **R1**：启动wrapper shell经DSH后台job运行超时转后台，其healthz循环挂起；我方job_kill连带同job object的服务进程树（pid 30392）死亡，首个真实探针尝试连接拒绝失败（无业务数据写入） → 重启新实例pid=33024后全部真实轮一次通过；收尾改为先stop_unified再等wrapper自然退出（其自行exit 0）（resolved；如实计入本阶段失败分母）
- **R2**：机制探针两轮exit1（探针自身缺陷：kwarg形参/假消息类名），非生产缺陷 → 修正探针后exit0 20/20（resolved）

真实轮分母：8 attempted / 8 succeeded；MT05 3/3；机制探针 3 次尝试（2 次探针自身缺陷如实保留）终态 20/20；business_retries_to_green=0。

## 语义边界
evaluation/unified/score_u1_07.py=69c58d1b…零改动；验证按其L773-794原判据逐表达式复验；T1 state=awaiting_clarification真实值（非None冒充）；task_id=None仅表示零child；既有25/32+16/16=41/48、acceptance_pass=false历史不改；本阶段非正式48成绩，不进入score_summary。

## 证据树
持久根 `output/unified/u2_mt05_20261210T155050/`（72 文件逐件 SHA 见 real_tree_manifest.json）；gate baseline exit 0（645+9）。

- 真实worker awaitng_clarification分支（planner真实澄清→worker awaiting→L201-205）未在本轮真实触发（需planner决策clarify的问句），以源文本不变断言+U1-07 CI-06历史机制证据佐证
- MT02/MT09/MT12未重跑真实例——context.py与TaskStore路径字节未动+机制探针佐证；如审查需可补真实回归
- 8774为本轮自有瞬态测试实例，已停；输出树持久保留
- R1事件如实计入：服务被我方job_kill误杀一次后重启，全部真实轮在重启后一次通过
