# M5-04 v2 pre-review 修复轮（ROOT-M5-04-ERROR-MASK / ROOT-M5-04-ENTRYFAIL；错误/失败控制面） 执行报告

- report_version=2；generated_at_utc=2026-12-05T09:59:06+00:00；ready_for_review=true
- executor：原生 DSH pro 执行者（本阶段新 pro；非审批者；不派 Agent；同会话续办无新 job）
- dispatch：job=hub-16-mxa37hmp session=session-4d012324-f… tier=pro model=glm-5.3-flash provider=yijing
- review_status：ready 仅表示提交；awaiting root 独立审批（不同会话）；NOT self-approved；未开始 M5-05；不宣称完整 G5/API/UI/人工准确率

## 修复轮（CLOSED1 后第 2 回合（新增 pre-review 修复；非重发））

- **ROOT-M5-04-ERROR-MASK**：graph.py 图机制/入口/post 三异常出口统一 _safe_mech_error：detail 经既有 m4_llm_client.mask_secrets（不改 M4 masker）；code 仅安全标量（str 型 e.code > 出口语义码 > 类名）；nodes._safe_code_of 同纪律；planner 节点意外异常结构化（不冒泡裸对象）
- **ROOT-M5-04-ENTRYFAIL**：入口 snapshot 失败带 out_dir 稳定返回 failed + 安全落盘 artifacts（final={} + _write_run_artifacts None 防御，不再 AttributeError）；runtime/planner 资源初始化失败同面结构化 RESOURCE_INIT_FAILED；无效 task_id 沿原 ValueError（未放宽）
- 范围：仅错误/失败控制面；无 prompt/model/SQL/节点业务算法改动（diff 见 v1_to_v2_unified.diff，逐行核查）
- C 独立证据：probe sha=1eb7a889c5329c90…；加载源=v1 一致（graph/nodes：{"graph.py": true, "nodes.py": true}）；发现={"F1_planner_bubble_leak": true, "D1_entry_snapshot_crash": true, "B_sql_node_masked_ok": true}
- 作者原样复跑（自有目录，不覆盖 C 原件）：probe 副本与 C 源字节一致={"pre": true, "post": true}；pre_fix={"A": {"crash": true}, "B": {"leak": false}, "C": {"leak": true, "leak_paths": ["decision.error.detail_masked.<str>", "decision.error.detail_masked", "final_state.decision.error.detail_masked.<str>", "final_state.decision.error.detail_masked"]}}；post_fix={"leak_cases": [], "A_status": "failed", "A_artifacts_on_disk": "decision.json/events.json/trace.json", "C_detail_masked": "planner_error.detail_masked=***MASKED***"}

## 前置与保护

- m5_00：M5-00-review-3 pass
- m5_01：M5-01-review-3 pass
- m5_02：M5-02-review-4 PASS
- m5_03：M5-03-review-4 pass
- m5_03_report_sha256：1d23fc831f55c59e09f7de9c02faacc3dc23a07f6f78cfe805ab3e2bc553bb57
- protected_baseline：docs/implementation/runtime/M5_pre_dispatch_snapshot/manifest.json
- interface_reuse：02 分步函数/报告 builder、03 CommercePlanner/PlanDraft、01 知识 reader、00 契约均按已批接口复用；零改动（SHA 见 artifact_index，与已批值一致）
- 保护基线机械回归：93/93 一致，漂移/缺失=0（每项实算 sha256/bytes 与 manifest 机械比对（生成器内 Fresh 复算））

## 实现要点

- 图节点：planner → sql → retrieve → analysis → validate → report（编译图实取结构见 runs/*/graph_structure.json）
- 条件边：planner={"ready": "sql", "clarify": "END", "unsupported": "END", "failed": "END"}；sql={"monthly": "analysis", "logistics": "retrieve", "failed": "END"}；validate→report/END
- state：17 业务字段；资源入 state=0；schema=agent/commerce/graph_state.py CommerceGraphState(TypedDict, total=False)
- 资源接缝：config.configurable（preflight D1/D2 实证；本机另证：config 参数必须标注 RunnableConfig，字符串化标注注入失效——见 implementation_notes）
- task_id 接缝：入口 run_commerce_graph(question, task_id) 接受调用方已有 ID；事件/FacadeContext/报告/所有 ChartDataset/decision 全链沿用同一 ID；00 QueryPlan 契约无 task_id 字段（params additionalProperties:false，不注入），plan 与 task 的绑定由 runs/<slug>/decision.json task_id↔plan_id 承载
- 注：LangGraph 1.0.9 本机实测：节点 config 参数必须标注为 RunnableConfig（或 RunnableConfig | None）；『from __future__ import annotations』把标注字符串化会导致注入失效（node 收到 None）——nodes.py 因此不用 future annotations（原始标注比对，警告信息实据）
- 注：sql 节点 monthly 键路由与 monthly_execute 同语义（catalog 固有月份集映射，复用 facade.intent_of/QUESTION_CATALOG）；analysis 节点消费 sql 节点产出的可序列化分析源（_monthly_analysis_payload 复用），不重查
- 注：report 节点双保险：报告链机械校验（task_id/契约/状态/SQL sha/引用 sha/图表 source）+ validate 步 ok 强制
- 注：runner 层 post 快照兜底：steps 非空时二次 _require_same；漂移即撤销成功报告面

## 版本接缝（kb_version）

- 问题：02 CommerceRuntime.versions() 仅查 kb_state 直接 kb_version/current.kb_version，01 load_state 返回 {pointer,gate,manifest} → 结构化 CLI 报告 kb_version 曾为 null
- 解法：04 图适配层 nodes.kb_provenance_from：kb_version/release_seq/manifest_sha256/dataset_id 取自已验证 runtime.kb_state.pointer + Planner 知识 provenance；双源并存不一致 → KB_VERSION_MISMATCH fail-closed；单源可用 → 单源取值+局限记录；双源皆缺 → kb_version 保持 null + 局限明确记录（不伪装已知版本）；validator 节点重读 load_state 核前后一致（漂移 → KB_VERSION_DRIFT fail-closed）；不改 02 已批源码、不硬编码 v1
- 实证：monthly kb_version=commerce-m5-kb-v1；logistics kb_version=commerce-m5-kb-v1；kboff 单源 provenance=runtime.pointer 且局限 2 条如实记录

## 真实链运行（真实服务；最终源码）

- **monthly**：status=complete_verified task_id=ct_m504finalmo0001 plan_id=qp_50b4e6d5e2fa nodes=planner→sql→analysis→validate→report events=10 kb_version=commerce-m5-kb-v1；首执行行=[["2018-06", "856077.86000000", "6099", "full_in_sample", "1", "-0.1242570608", "140.3636432202", "comparability-policy-
  - 事件序列：planner:node_start，planner:plan_planned，sql:node_start，sql:sql_ok，analysis:node_start，analysis:analysis_ok，validate:node_start，validate:validate_ok，report:node_start，report:report_ok
  - planner 计数：model_attempts=2 llm_responses=2 anchoring_enforced=0 kb_retrievals=1 rule_shortcut_used=0
- **logistics**：status=complete_verified task_id=ct_m504finallo0001 plan_id=qp_5bcd1ebf53ee nodes=planner→sql→retrieve→analysis→validate→report events=14 kb_version=commerce-m5-kb-v1；late=0.4742(46/97) on_time=0.0801(208/2597) delta=39.4134pp 引用=8
  - 事件序列：planner:node_start，planner:plan_planned，sql:node_start，sql:sql_ok，retrieve:node_start，retrieve:candidates_ok，retrieve:retrieve_ok，retrieve:node_ok，analysis:node_start，analysis:analysis_ok，validate:node_start，validate:validate_ok，report:node_start，report:report_ok
  - planner 计数：model_attempts=1 llm_responses=1 anchoring_enforced=0 kb_retrievals=1 rule_shortcut_used=0
- **clarify**：status=clarify task_id=ct_m504finalcl0001 plan_id=qp_1a2cbdc2953f nodes=planner events=2 kb_version=commerce-m5-kb-v1；澄清终态（未执行 SQL，无报告）
  - 事件序列：planner:node_start，planner:plan_clarify
  - planner 计数：model_attempts=1 llm_responses=1 anchoring_enforced=0 kb_retrievals=1 rule_shortcut_used=0
- **cancel**：status=cancelled task_id=ct_m504finalcx0001 plan_id=qp_6340e184ee27 nodes=planner events=3 kb_version=commerce-m5-kb-v1；取消于节点 sql（事件 task_cancelled）
  - 事件序列：planner:node_start，planner:plan_planned，sql:task_cancelled
  - planner 计数：model_attempts=2 llm_responses=2 anchoring_enforced=0 kb_retrievals=1 rule_shortcut_used=0
- **kboff**：status=complete_verified task_id=ct_m504finalkb0001 plan_id=qp_4533e8019429 nodes=planner→sql→analysis→validate→report events=10 kb_version=commerce-m5-kb-v1；首执行行=[["2018-05", "977544.69000000", "6749", "full_in_sample", "1", "0.0041196298", "comparability-policy-v2-conservative-tai
  - 事件序列：planner:node_start，planner:plan_planned，sql:node_start，sql:sql_ok，analysis:node_start，analysis:analysis_ok，validate:node_start，validate:validate_ok，report:node_start，report:report_ok
  - planner 计数：model_attempts=2 llm_responses=2 anchoring_enforced=0 kb_retrievals=0 rule_shortcut_used=0

### checkpoint 关闭重开读回（真实 SQLite 文件）

- monthly：task_id=ct_m504finalmo0001 plan_status=ready report_status=complete_verified steps=['analysis', 'sql', 'validate'] state_keys=17个业务键
- logistics：task_id=ct_m504finallo0001 plan_status=ready report_status=complete_verified steps=['analysis', 'candidates', 'retrieve', 'stats', 'validate'] state_keys=17个业务键

## 真实/注入分列与测试

- 真实链（v1 产出，按完整 SHA 兼容复用；本轮零新真实调用）：["monthly", "logistics", "clarify", "cancel", "kboff（--kb-off 为注入 KB 未接入，其余服务真实）"]
- 注入离线：23 项 test_graph_*（stub planner/analyzer/KB/快照/注入 fn 工厂；零网络零 DB）——覆盖条件路由/澄清不发SQL/SQL异常/坏引用/快照漂移/KB错配漂移/oracle失败/报告链校验/取消边界/checkpoint生命周期
- round2 测试范围：root 授权：仅重跑受影响 04 tests（test_graph_*.py，32 项含 9 项新错误面回归）；未改面的旧 98 项 facade/planner/knowledge 套件未重跑、其 v1 全绿证据保持
- 图测试（fresh）：`.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests/commerce -p test_graph_*.py` → exit=0 （Ran 32 tests in 0.714s；OK）

## 复用归属（旧源 v1 产出 vs 修后源）

- root 明确授权：v1 最终源产生的两链真实 NL 报告/图表/引用按完整 SHA 『旧源 v1 产出、修后未变正常路径兼容复用』；不重标为修后源新跑
- 跑图时源：graph.py=edbff00b9905ee1d… nodes.py=d475354569ebe054…
- 当前源：graph.py=6565899fe6191786… nodes.py=65a38b4b432a37a2…
- 复用依据：①v1→v2 diff 仅错误控制面（graph.py 18-/52+，nodes.py 7-/30+；CLI/graph_state 零行变化）；②离线正路径回归通过（happy_path 零 fixture、32 项 test_graph_* 全绿）；③正常业务条件/取消/checkpoint 用例仍通过
- 本轮新真实调用：{"model": 0, "sql": 0, "rag": 0, "http": 0}（zero new real calls 如实）
- v1 归档：docs/implementation/M5-04/superseded/round1_v1/（14 件精确字节；改前精确字节归档（报告/源/测试/扫描/gen_report）；v1 execution_report sha256=7e0e2a32f23ad36e8bee53486f3704d403e51fff75d55c3407e11b49e1c5be77；v1 最初 m504_* 预终源首跑 superseded 状态不变，不重新洗成成功）

## 局限（不冒称）

- 不宣称完整 G5/API/UI（本阶段仅业务图+CLI）
- 不宣称人工准确率/正式成绩（无人工金标；未读冻结 acceptance/expected）
- 同一 SQLite 文件多线程并发写 checkpoint 未验证（saver 限制；preflight 同此边界）——05 需并发时另行验证
- interrupt_before/after、retry_policy、cache_policy、stream_mode 其他值未使用未验证
- 取消为节点边界/有界调用后生效语义，不宣称强停远端服务
- monthly 图路径跳过 retrieve 节点（monthly 不走不需要的评论；00 R2 语义）

## 安全扫描

- pre 发布扫描：files=78 注册密钥=7 findings=0（post 扫描见 publication_scan.json）

## 绑定策略

- 禁绑类别命中：0；自指：无；动态台账绑定：0
- artifact_index：92 path（全部生成时机械实算 sha256/bytes）

## 产物

- [Temp/m5_04_work/error_sanitization_e/postfix_run/probe.py](<E:/python/code/MultiAgent/Temp/m5_04_work/error_sanitization_e/postfix_run/probe.py>) sha256=1eb7a889c5329c90… bytes=9981
- [Temp/m5_04_work/error_sanitization_e/postfix_run/results.json](<E:/python/code/MultiAgent/Temp/m5_04_work/error_sanitization_e/postfix_run/results.json>) sha256=b32ba60626a979ca… bytes=2669
- [Temp/m5_04_work/error_sanitization_e/prefix_run/probe.py](<E:/python/code/MultiAgent/Temp/m5_04_work/error_sanitization_e/prefix_run/probe.py>) sha256=1eb7a889c5329c90… bytes=9981
- [Temp/m5_04_work/error_sanitization_e/prefix_run/results.json](<E:/python/code/MultiAgent/Temp/m5_04_work/error_sanitization_e/prefix_run/results.json>) sha256=ea357010d5d4a668… bytes=3203
- [Temp/m5_04_work/error_sanitization_e/v1_to_v2_diff_summary.json](<E:/python/code/MultiAgent/Temp/m5_04_work/error_sanitization_e/v1_to_v2_diff_summary.json>) sha256=701297ad8efcdb3b… bytes=943
- [Temp/m5_04_work/error_sanitization_e/v1_to_v2_unified.diff](<E:/python/code/MultiAgent/Temp/m5_04_work/error_sanitization_e/v1_to_v2_unified.diff>) sha256=e32ea281d4afe7f3… bytes=10747
- [Temp/m5_graph_error_sanitization/audit.json](<E:/python/code/MultiAgent/Temp/m5_graph_error_sanitization/audit.json>) sha256=4ef3e4a5e64ae0b6… bytes=5451
- [Temp/m5_graph_error_sanitization/audit.md](<E:/python/code/MultiAgent/Temp/m5_graph_error_sanitization/audit.md>) sha256=d36c6e299235508d… bytes=3197
- [Temp/m5_graph_error_sanitization/probe.py](<E:/python/code/MultiAgent/Temp/m5_graph_error_sanitization/probe.py>) sha256=1eb7a889c5329c90… bytes=9981
- [Temp/m5_graph_error_sanitization/results.json](<E:/python/code/MultiAgent/Temp/m5_graph_error_sanitization/results.json>) sha256=3b214c7e1cd252d2… bytes=3152
- [Temp/m5_graph_preflight/preflight.json](<E:/python/code/MultiAgent/Temp/m5_graph_preflight/preflight.json>) sha256=f2860849329b131f… bytes=8655
- [Temp/m5_graph_preflight/preflight.md](<E:/python/code/MultiAgent/Temp/m5_graph_preflight/preflight.md>) sha256=5de551011d32311f… bytes=5257
- [Temp/m5_graph_preflight/probe.py](<E:/python/code/MultiAgent/Temp/m5_graph_preflight/probe.py>) sha256=53944d449b0a916c… bytes=12706
- [Temp/m5_graph_preflight/results.json](<E:/python/code/MultiAgent/Temp/m5_graph_preflight/results.json>) sha256=c7b6a4069bceea5f… bytes=5696
- [agent/commerce/__init__.py](<E:/python/code/MultiAgent/agent/commerce/__init__.py>) sha256=d33bf8e1777a76dd… bytes=349
- [agent/commerce/graph.py](<E:/python/code/MultiAgent/agent/commerce/graph.py>) sha256=6565899fe6191786… bytes=17965
- [agent/commerce/graph_state.py](<E:/python/code/MultiAgent/agent/commerce/graph_state.py>) sha256=da5fd383f1a7e68f… bytes=3441
- [agent/commerce/nodes.py](<E:/python/code/MultiAgent/agent/commerce/nodes.py>) sha256=65a38b4b432a37a2… bytes=28929
- [agent/commerce/planner.py](<E:/python/code/MultiAgent/agent/commerce/planner.py>) sha256=795e39612738c06f… bytes=30199
- [agent/commerce/schemas.py](<E:/python/code/MultiAgent/agent/commerce/schemas.py>) sha256=883c44ef5586ef4c… bytes=4959
- [config/contracts/commerce_m5/query_plan.contract.json](<E:/python/code/MultiAgent/config/contracts/commerce_m5/query_plan.contract.json>) sha256=24bd0c91f3a64fb9… bytes=9002
- [config/contracts/commerce_m5/report_chart.contract.json](<E:/python/code/MultiAgent/config/contracts/commerce_m5/report_chart.contract.json>) sha256=f69ca7fc0635b34a… bytes=4003
- [config/contracts/commerce_m5/task_event.contract.json](<E:/python/code/MultiAgent/config/contracts/commerce_m5/task_event.contract.json>) sha256=bd82a0663d4c8417… bytes=5216
- [docs/implementation/M5-03/execution_report.json](<E:/python/code/MultiAgent/docs/implementation/M5-03/execution_report.json>) sha256=1d23fc831f55c59e… bytes=112035
- [docs/implementation/M5-04/runs/cancel/decision.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/cancel/decision.json>) sha256=c0934a89d987e07f… bytes=935
- [docs/implementation/M5-04/runs/cancel/events.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/cancel/events.json>) sha256=692ba4555bb8ca6a… bytes=2009
- [docs/implementation/M5-04/runs/cancel/graph_structure.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/cancel/graph_structure.json>) sha256=cd6f6c099c56b1d0… bytes=2493
- [docs/implementation/M5-04/runs/cancel/plan.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/cancel/plan.json>) sha256=09343c2f99fc973f… bytes=795
- [docs/implementation/M5-04/runs/cancel/trace.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/cancel/trace.json>) sha256=2bb806e4aaea206e… bytes=7273
- [docs/implementation/M5-04/runs/clarify/decision.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/clarify/decision.json>) sha256=2bf23a7f02794ebb… bytes=959
- [docs/implementation/M5-04/runs/clarify/events.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/clarify/events.json>) sha256=a5d10af22b838581… bytes=1335
- [docs/implementation/M5-04/runs/clarify/graph_structure.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/clarify/graph_structure.json>) sha256=cd6f6c099c56b1d0… bytes=2493
- [docs/implementation/M5-04/runs/clarify/plan.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/clarify/plan.json>) sha256=99b41149d1438cba… bytes=1200
- [docs/implementation/M5-04/runs/clarify/trace.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/clarify/trace.json>) sha256=ddda0d677bb84703… bytes=5590
- [docs/implementation/M5-04/runs/kboff/charts.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/kboff/charts.json>) sha256=fcf666330eda9e82… bytes=6547
- [docs/implementation/M5-04/runs/kboff/decision.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/kboff/decision.json>) sha256=0c447d05cce6d78c… bytes=1197
- [docs/implementation/M5-04/runs/kboff/events.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/kboff/events.json>) sha256=413f6935e256f676… bytes=7217
- [docs/implementation/M5-04/runs/kboff/graph_structure.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/kboff/graph_structure.json>) sha256=cd6f6c099c56b1d0… bytes=2493
- [docs/implementation/M5-04/runs/kboff/plan.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/kboff/plan.json>) sha256=d0bae8650e4c4535… bytes=798
- [docs/implementation/M5-04/runs/kboff/report.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/kboff/report.json>) sha256=e676123b4775764a… bytes=21146
- [docs/implementation/M5-04/runs/kboff/report.md](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/kboff/report.md>) sha256=0c37504de8116d74… bytes=4121
- [docs/implementation/M5-04/runs/kboff/trace.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/kboff/trace.json>) sha256=c02fdcaa156f3acb… bytes=8270
- [docs/implementation/M5-04/runs/logistics/charts.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/logistics/charts.json>) sha256=111e247877f11cc3… bytes=1474
- [docs/implementation/M5-04/runs/logistics/checkpoint_reopen.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/logistics/checkpoint_reopen.json>) sha256=e2b63f45643cc8f5… bytes=606
- [docs/implementation/M5-04/runs/logistics/decision.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/logistics/decision.json>) sha256=8f847dd89e786531… bytes=1053
- [docs/implementation/M5-04/runs/logistics/events.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/logistics/events.json>) sha256=6adc55f075a614d3… bytes=10190
- [docs/implementation/M5-04/runs/logistics/graph_structure.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/logistics/graph_structure.json>) sha256=cd6f6c099c56b1d0… bytes=2493
- [docs/implementation/M5-04/runs/logistics/plan.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/logistics/plan.json>) sha256=de087ff875c062c6… bytes=1338
- [docs/implementation/M5-04/runs/logistics/report.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/logistics/report.json>) sha256=8a3967e65fb5c534… bytes=11078
- [docs/implementation/M5-04/runs/logistics/report.md](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/logistics/report.md>) sha256=c5773887af1e587d… bytes=2883
- [docs/implementation/M5-04/runs/logistics/trace.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/logistics/trace.json>) sha256=d244892c2f47b2fa… bytes=7147
- [docs/implementation/M5-04/runs/monthly/charts.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/monthly/charts.json>) sha256=84f6427a07c6fd77… bytes=707
- [docs/implementation/M5-04/runs/monthly/checkpoint_reopen.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/monthly/checkpoint_reopen.json>) sha256=df97830c33c00d38… bytes=572
- [docs/implementation/M5-04/runs/monthly/decision.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/monthly/decision.json>) sha256=a7c7de27dc9eacfc… bytes=1007
- [docs/implementation/M5-04/runs/monthly/events.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/monthly/events.json>) sha256=f84ea2911392036f… bytes=7217
- [docs/implementation/M5-04/runs/monthly/graph_structure.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/monthly/graph_structure.json>) sha256=cd6f6c099c56b1d0… bytes=2493
- [docs/implementation/M5-04/runs/monthly/plan.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/monthly/plan.json>) sha256=733ff0722c19c96e… bytes=867
- [docs/implementation/M5-04/runs/monthly/report.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/monthly/report.json>) sha256=44f7550b75d60209… bytes=2829
- [docs/implementation/M5-04/runs/monthly/report.md](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/monthly/report.md>) sha256=cb1ed36ff6ad967d… bytes=1658
- [docs/implementation/M5-04/runs/monthly/trace.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/runs/monthly/trace.json>) sha256=702941fe038c485a… bytes=8472
- [docs/implementation/M5-04/security_scan.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/security_scan.json>) sha256=e8f267d7bc3763ce… bytes=200
- [docs/implementation/M5-04/superseded/round1_v1/agent_commerce_graph.py](<E:/python/code/MultiAgent/docs/implementation/M5-04/superseded/round1_v1/agent_commerce_graph.py>) sha256=edbff00b9905ee1d… bytes=15661
- [docs/implementation/M5-04/superseded/round1_v1/agent_commerce_graph_state.py](<E:/python/code/MultiAgent/docs/implementation/M5-04/superseded/round1_v1/agent_commerce_graph_state.py>) sha256=da5fd383f1a7e68f… bytes=3441
- [docs/implementation/M5-04/superseded/round1_v1/agent_commerce_nodes.py](<E:/python/code/MultiAgent/docs/implementation/M5-04/superseded/round1_v1/agent_commerce_nodes.py>) sha256=d475354569ebe054… bytes=27732
- [docs/implementation/M5-04/superseded/round1_v1/execution_report.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/superseded/round1_v1/execution_report.json>) sha256=7e0e2a32f23ad36e… bytes=42220
- [docs/implementation/M5-04/superseded/round1_v1/execution_report.md](<E:/python/code/MultiAgent/docs/implementation/M5-04/superseded/round1_v1/execution_report.md>) sha256=17d946a2452b1b01… bytes=19646
- [docs/implementation/M5-04/superseded/round1_v1/fingerprint.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/superseded/round1_v1/fingerprint.json>) sha256=cfffe93da3c6d334… bytes=13431
- [docs/implementation/M5-04/superseded/round1_v1/fingerprint.md](<E:/python/code/MultiAgent/docs/implementation/M5-04/superseded/round1_v1/fingerprint.md>) sha256=f6bbe018259b56ad… bytes=8594
- [docs/implementation/M5-04/superseded/round1_v1/manifest_old_to_new.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/superseded/round1_v1/manifest_old_to_new.json>) sha256=b8ae820785814d81… bytes=4491
- [docs/implementation/M5-04/superseded/round1_v1/publication_scan.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/superseded/round1_v1/publication_scan.json>) sha256=9bf69ce1e7be936c… bytes=384
- [docs/implementation/M5-04/superseded/round1_v1/scripts_smoke_commerce_graph.py](<E:/python/code/MultiAgent/docs/implementation/M5-04/superseded/round1_v1/scripts_smoke_commerce_graph.py>) sha256=7110ab46ba60a732… bytes=6740
- [docs/implementation/M5-04/superseded/round1_v1/security_scan.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/superseded/round1_v1/security_scan.json>) sha256=1ab292097c22817d… bytes=200
- [docs/implementation/M5-04/superseded/round1_v1/tests_test_graph_checkpoint.py](<E:/python/code/MultiAgent/docs/implementation/M5-04/superseded/round1_v1/tests_test_graph_checkpoint.py>) sha256=435b07260c7b0d56… bytes=7639
- [docs/implementation/M5-04/superseded/round1_v1/tests_test_graph_failclosed.py](<E:/python/code/MultiAgent/docs/implementation/M5-04/superseded/round1_v1/tests_test_graph_failclosed.py>) sha256=118f8189eaf62326… bytes=15550
- [docs/implementation/M5-04/superseded/round1_v1/tests_test_graph_flow.py](<E:/python/code/MultiAgent/docs/implementation/M5-04/superseded/round1_v1/tests_test_graph_flow.py>) sha256=875757f44904c577… bytes=11120
- [docs/implementation/M5-04/superseded/round1_v1/tools/gen_report.py](<E:/python/code/MultiAgent/docs/implementation/M5-04/superseded/round1_v1/tools/gen_report.py>) sha256=7e0be9e4ca59cb81… bytes=33945
- [docs/implementation/M5-04/tools/gen_report.py](<E:/python/code/MultiAgent/docs/implementation/M5-04/tools/gen_report.py>) sha256=f12e080eb16f5e2c… bytes=42946
- [docs/implementation/runtime/M5-04_fresh_pro_dispatch.json](<E:/python/code/MultiAgent/docs/implementation/runtime/M5-04_fresh_pro_dispatch.json>) sha256=994fb5921d1bfeb5… bytes=247
- [docs/implementation/runtime/M5_pre_dispatch_snapshot/manifest.json](<E:/python/code/MultiAgent/docs/implementation/runtime/M5_pre_dispatch_snapshot/manifest.json>) sha256=406b1559a2bbc1c4… bytes=34591
- [scripts/smoke/commerce_graph.py](<E:/python/code/MultiAgent/scripts/smoke/commerce_graph.py>) sha256=7110ab46ba60a732… bytes=6740
- [scripts/smoke/commerce_question.py](<E:/python/code/MultiAgent/scripts/smoke/commerce_question.py>) sha256=be380cb17956cdea… bytes=4634
- [services/commerce_contracts.py](<E:/python/code/MultiAgent/services/commerce_contracts.py>) sha256=832f7103a9ed0d1f… bytes=17978
- [services/commerce_facade.py](<E:/python/code/MultiAgent/services/commerce_facade.py>) sha256=1257ccbacd39f3c6… bytes=28622
- [services/commerce_knowledge.py](<E:/python/code/MultiAgent/services/commerce_knowledge.py>) sha256=58a8c674bdd28919… bytes=8894
- [services/commerce_model.py](<E:/python/code/MultiAgent/services/commerce_model.py>) sha256=24b5dd73d57b3cd2… bytes=8872
- [services/commerce_reports.py](<E:/python/code/MultiAgent/services/commerce_reports.py>) sha256=6aca80a975335161… bytes=8769
- [tests/commerce/test_facade_contracts.py](<E:/python/code/MultiAgent/tests/commerce/test_facade_contracts.py>) sha256=a637203294edb554… bytes=24010
- [tests/commerce/test_graph_checkpoint.py](<E:/python/code/MultiAgent/tests/commerce/test_graph_checkpoint.py>) sha256=435b07260c7b0d56… bytes=7639
- [tests/commerce/test_graph_errorsanitization.py](<E:/python/code/MultiAgent/tests/commerce/test_graph_errorsanitization.py>) sha256=b3ebdfc27553b584… bytes=14271
- [tests/commerce/test_graph_failclosed.py](<E:/python/code/MultiAgent/tests/commerce/test_graph_failclosed.py>) sha256=118f8189eaf62326… bytes=15550
- [tests/commerce/test_graph_flow.py](<E:/python/code/MultiAgent/tests/commerce/test_graph_flow.py>) sha256=875757f44904c577… bytes=11120
- [tests/commerce/test_planner_flow.py](<E:/python/code/MultiAgent/tests/commerce/test_planner_flow.py>) sha256=193c1a9291e98261… bytes=28956
