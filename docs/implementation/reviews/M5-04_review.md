# M5-04 独立审批评审（M5-04-review-1）

**verdict: pass**（blocking_findings=0；同源 JSON 权威：[M5-04_review.json](<docs/implementation/reviews/M5-04_review.json>)）

- 阶段：M5-04 业务图+CLI（v2 pre-review 修复轮：ROOT-M5-04-ERROR-MASK / ROOT-M5-04-ENTRYFAIL；错误/失败控制面）
- 审批者：独立原生 DSH 审批者（fresh pro 后备；非作者、非旧 flash、非辅助 C）（hub-18-mxa8tfol / session-ddb53b8e-d144-470f-abba-6375c8552b8f；glm-5.3-flash（provider=yijing，tier=pro））
- 后备原因：flash 前轮 hub-17（MiniMax-M3.1-Flash）503 quota_exhausted 失败且未写审批；用户已授权 flash 不可用转全新独立 pro（M5-04_flash_review_failed_completion.json）
- 被审报告：execution_report.json sha256=4fef57d3322e249559be53099a20c149ea29705bc53cfd41e4351187c842237c（53436B，report_version=2，=root 派发绑定值）

## 前轮 review 保全

reviews/ 无任何 M5-04 review 文件：前轮 flash 审批（hub-17）在产出前 503 quota_exhausted 失败（0.5s），未写评审字节；失败回执原字节已快照至审批者 Temp 并绑定指纹。无遗漏保全。

## Blocking findings

无。

## Non-blocking findings

### NB-1（non_blocking）：『闭包路由函数 NameError』归因表述沿旧断言（源码注释/报告措辞；非行为缺陷）

graph.py L7/L65 注释、graph_state.py L9-10 docstring 与 execution_report implementation.route_functions_module_level 仍表述为『00 探针：闭包路径函数 NameError；preflight H1 同形实证』。M5-00 review-2/3 权威定案（history/M5-00_review_1.json B01 + review-3 NB_B_closed）：决定性因素=类型注解全局可见性（get_type_hints 按模块 globals 解析 PEP 563 字符串注解；仅函数局部类型注解在 add_conditional_edges 抛 NameError），闭包+模块级注解/无注解闭包实测均可用，模块级为充分非必要的安全适配；preflight H1 实测的也是模块级路由成功（无闭包失败对照）。本阶段采用模块级为有效实现选择、行为正确，不要求本轮改代码或重跑；建议未来触碰这些文件时顺手把措辞改为准确归因（如『模块级为安全适配之一（00 实测：仅函数局部类型注解会 NameError）』），消除与 M5-00 已修正结论的字面冲突。

### NB-2（non_blocking）：entry snapshot 失败分支 decision 字段集与 _entry_failed 完整 schema 不一致（观测性差异）

graph.py entry snapshot 失败分支（L226-230）的 decision 仅 5 键（status/task_id/error/started_at_utc/ended_at_utc），而 _entry_failed（L54-60）为 17 键完整 schema（含 elapsed_ms/event_count/node_sequence/versions 等）；elapsed 经参数传入 _finalize 但未写入该 decision。实测两分支均稳定 failed+落盘、错误语义一致，纯结构观测性差异；建议未来统一失败 decision schema（复用 _entry_failed 构造），不影响本轮验收。

## Checks（全部 pass）

### R1-C01 审批者身份与授权链（作者/审批者会话分离） — pass

身份只取 root 真实回执：本评审=hub-18-mxa8tfol / session-ddb53b8e-d144-470f-abba-6375c8552b8f（tier=pro，glm-5.3-flash，provider=yijing，startedAt=2026-12-05T10:01:39Z，M5-04_pro_review_dispatch.json）；flash 前轮 hub-17（MiniMax-M3.1-Flash）503 quota_exhausted 0.5s 失败且未写任何审批（M5-04_flash_review_failed_completion.json，用户已授权 flash 不可用转全新独立 pro）；作者=session-4d012324-f0c5-4126-98b6-3012a710b8dd closed turn 2（执行报告 executor 段与派发回执一致 hub-16-mxa37hmp）。本评审与作者非同会话；未派 Agent；不自动下一阶段。

### R1-C02 前轮 review 原字节保全情况 — pass

reviews/ 目录 glob 确认不存在任何 M5-04 review 文件（前轮 flash 审批在产出前失败）；失败回执原字节已快照至审批者 Temp（snapshot_M5-04_flash_review_failed_completion.json，绑定指纹）。无前轮评审字节可存——如实记录，无遗漏保全。

### R1-C03 当前执行报告身份/SHA 绑定与 v1 归档 — pass

当前 execution_report.json 实算 sha256=4fef57d3322e249559be53099a20c149ea29705bc53cfd41e4351187c842237c（=root 派发绑定值，53436B），report_version=2，stage=『M5-04 v2 pre-review 修复轮』；评审期间 live 与快照逐字节一致（无漂移）。v1 归档 superseded/round1_v1/execution_report.json 实算=7e0e2a32f23ad36e8bee53486f3704d403e51fff75d55c3407e11b49e1c5be77（42220B），与报告 superseded_binding 自述一致。

### R1-C04 artifact_index 92 项逐层机械复算 + 禁绑扫描 + 无自指 — pass

审批者独立脚本（verify_artifact_index.py）逐条 Path 实算 sha256+bytes：92/92 全部一致（missing=0、mismatch=0）；对全部 92 路径重扫 HANDOFF/checklist/m5_status/currentpointer/本轮状态回执等动态类别 token：0 命中；execution_report/fingerprint 自指条目 0；preconditions.m5_03_report_sha256 实算=1d23fc83…（112035B）与绑定一致。外层 SHA 正确且全部内嵌 path/sha/bytes 独立复算通过——无『生成后改代码致旧绑定』。

### R1-C05 93 项保护基线独立复算（00-03 已批源零改动） — pass

审批者独立脚本按 M5_pre_dispatch_snapshot/manifest.json（406b1559…，34591B）逐文件实算：93/93 ok，drift_or_missing=0——与报告 protected_baseline_regression 自述独立吻合；00/01/02/03 已批源与 93 上游未被动。

### R1-C06 v1→v2 diff 范围独立复算（仅错误/失败控制面） — pass

审批者以 difflib 对归档 v1 逐文件重算：graph.py 18-/52+、nodes.py 7-/30+，graph_state.py/scripts_smoke/test_graph_flow/failclosed/checkpoint 五件 0/0 字节级相同——与报告 reuse_attribution 与 diff_summary（e32ea281…）声明一致；diff 内容逐行审读：仅新增 _safe_mech_error/_entry_failed/入口 try、三处捕获改走 mask_secrets、_safe_code_of 标量守卫、planner 节点异常护栏、_write_run_artifacts None 防御；无 prompt/model/SQL/业务算法改动。

### R1-C07 ROOT-M5-04-ERROR-MASK 修后独立复现（图机制/entry/post/节点面） — pass

审批者自写探针（probe_review.py，独立合成 fixture SYNTH-REVIEW-H1-b7e4…，进程内 register_secret；离线 stub，零网络）七案例对当前源实测：①planner 冒泡→v2 节点内护栏 planner_error.detail_masked=***MASKED***；②cancel_check 于 ctx.checkpoint 抛异常→graph.py 图机制捕获 error.code=RuntimeError/node=graph/detail 已掩码；③post 漂移→SNAPSHOT_DRIFT/post 掩码+成功报告撤销（report_status=null）；④sql 节点异常→RuntimeError/sql 掩码；⑤entry snapshot 异常→SNAPSHOT_UNAVAILABLE/entry 掩码。返回面+落盘全文件扫描：我的 fixture 与 root 原 fixture（SYNTH-PROBE-SECRET-9f27…）均 0 命中；error dict 键形={code,node,detail_masked} 安全标量；全案例 0 崩溃、无 'object at 0x' SDK repr；exit 0。落盘 decision.json 抽验含 ***MASKED*** 且无 fixture 原文。root 两项 finding 的原探针（1eb7a889…）与 audit（4ef3e4a5…/d36c6e29…）按字节复用为对照。

### R1-C08 ROOT-M5-04-ENTRYFAIL 修后独立复现（三入口路径稳定 failed+落盘） — pass

①fns.snapshot 抛异常：status=failed/error.code=SNAPSHOT_UNAVAILABLE，out_dir 落盘 decision.json+events.json+trace.json（非空产物），run_commerce_graph 正常返回（无 AttributeError、无 crash）；②CommerceRuntime.create 抛异常（进程内补丁）→_entry_failed：error.code=RESOURCE_INIT_FAILED/node=entry 稳定返回+落盘；③CommercePlanner.__init__ 抛异常→同面 RESOURCE_INIT_FAILED 稳定返回。_write_run_artifacts L321 final 非 dict 防御在位。三路径均无原 D1 崩溃复现。

### R1-C09 离线测试 32/32（新 9 项错误面 + v1 回归 23 项） — pass

审批者实跑 .venv python -m unittest discover -s tests/commerce -p test_graph_*.py：Ran 32 tests … OK，exit 0（与报告 ran_line 一致）；其中 test_graph_errorsanitization.py 为 v2 新增 9 项（entry×3/图机制×2/planner 冒泡/post 漂移/happy path 无 fixture/非法 task_id——与两 root finding 一一对应）。v1 的 23 项 test_graph_* 文件 0 字节未变（SHA 相同）；未改面的旧 98 项 facade/planner/knowledge 未重跑——93 基线零漂移按 SHA 复用 v1 全绿证据，符合『未变证据核 SHA 后复用』。

### R1-C10 monthly 链审批者首次独立真实运行（真实 LLM+SQL；不取评论） — pass

审批者隔离 CLI 实跑（--dev-case DEV-M-01，task_id=ct_m504revmo0001，独立 checkpoint/out 于审批者 Temp）：status=complete_verified，节点序 planner→sql→analysis→validate→report（无 retrieve 节点——monthly 不取评论语义实测成立），事件 10 条全带调用方 task_id；report contract=commerce_m5/report_chart@1、kb_version=commerce-m5-kb-v1、stats 块与作者 v1 归档 monthly 逐字段相等（真实 Doris 同数据交叉验证）；checkpoint 新进程 --inspect-checkpoint 重开读回 has_report=true、state_keys=17 业务字段。

### R1-C11 logistics 链独立真实运行（候选+引用真实执行；clarify 不执行 SQL） — pass

审批者三次隔离实跑：前两次（ct_m504revlo0001/0002，与作者同问句）真实 LLM 规划返回 clarify（clarification=MISSING_MONTH 要求明示区间端点语义，不代用户假定；仅 planner 节点、未执行 SQL——clarify 语义实测正确，两次如实记录非服务失败）；第三次消歧问句（ct_m504revlo0003）status=complete_verified，全链 planner→sql→retrieve→analysis→validate→report 14 事件：candidates_ok/retrieve_ok 真实事件、报告含 8 条 PT 原文引用（doc_id/chunk_id/content_sha(16)/葡语原文，六重审计全过、不假译）、覆盖率 2703 候选/18 已索引如实分列、late=46/97=0.4742 on_time=208/2597=0.0801 与作者 v1 归档完全一致（真实 SQL+RAG 交叉验证）；图表数字与报告同源（bar 0.4742/0.0801；table 100/2612=含 unrated 分母自洽）。事件从实际执行路径发射，无黑盒单调用伪造分节点进度（源码审读：节点直调 facade 分步函数，非 run_plan 黑盒）。

### R1-C12 StateGraph 编译/astream/checkpoint 生命周期（本机 .venv 实测） — pass

真实编译图两链 SqliteSaver 独立文件：运行内 checkpoint 写入→连接关闭→同进程 reopen_checkpoint_state 读回（checkpoint_reopen.json has_report=true）→新进程 CLI --inspect-checkpoint 再读回（monthly/logistics3 两文件均 exit 0，steps=analysis/sql/validate 与 candidates/retrieve/stats+validate 与实际链一致）；state_keys 恰为 STATE_FIELDS 17 业务字段，无 runtime/observer/cancel_check/连接/凭据/SDK 对象/私有思考（planner trace 走 run_record/trace 文件不入 state）；test_graph_checkpoint 9 项离线用例同轮通过；preflight F1/G1/G2（f2860849…/c7b6a406…）作为同版本形状证据按 SHA 复用。

### R1-C13 环境版本新鲜核对 — pass

审批者以 .venv 解释器 importlib.metadata 实测：langgraph=1.0.9、langgraph-checkpoint=4.0.0、langgraph-checkpoint-sqlite=3.0.3、langchain-core=1.2.14、aiosqlite=0.22.1、pydantic=2.12.5——与报告 environment.versions_fresh_at_report 六件逐一相同（无安装/升级动作）。

### R1-C14 state/资源边界与错误面形状（schema 静读+实测） — pass

graph_state.py CommerceGraphState(TypedDict,total=False) 17 字段全为业务数据/引用/版本/安全错误；资源经 config.configurable 注入（fns 工厂表 default_fns 13 件可覆写）；task_id 调用方提供全链沿用（我的两链运行 event/report/charts task_ids 实测==调用方值）；错误 dict 键形安全（{code≤40,node,detail_masked≤240}）；REPORT_STATUS_LEGAL 白名单+报告链机械校验（contract/task_id/sql_refs sha256/图表 source/引用 sha）源码审读在位且 report 链校验失败路径有离线用例覆盖。

### R1-C15 归因诚实性（旧产出标注/真实与注入分列/辅助 C 定位） — pass

runs/monthly 与 runs/logistics 全部产物按完整 SHA 标注『v1 源产出、修后未变正常路径兼容复用』（v1_source_at_runs graph=edbff00b…/nodes=d4753545…，与归档实算一致），未重标为新源新跑；本轮 zero_new_real_calls（model/sql/rag/http=0）与 diff 范围自洽（我独立复算证实仅错误控制面）；root 授权条件成立。injected_vs_real 分列（5 真实链/23 注入离线/无旧产出冒充）；repair_for.independent_evidence 将辅助 C 明确标为『executor_c 辅助、非正式审批』且我未省略独立复现；pre_fix/post_fix 结果 verbatim 分列。limits 六项如实（不宣称 G5/API/UI/人工准确率；并发写/interrupt/retry 未验证；取消为边界语义）。

### R1-C16 安全/发布扫描与 KB 版本接缝 — pass

security_scan.json：78 文件、7 注册密钥、findings=0；publication_scan.json：secret findings=0、artifact_index 92 条复算 0 漂移、fingerprint 63 条 0 漂移、forbidden_binding_hits=0。版本接缝：kb_version 取自已验证 runtime.pointer（nodes.kb_provenance_from），双源不一致→KB_VERSION_MISMATCH fail-closed（离线用例覆盖）；我的两链运行 kb_provenance.source=runtime.pointer+planner.knowledge、kb_version=commerce-m5-kb-v1 与 kboff 局限分列口径一致。

### R1-C17 本评审 fingerprints 机械自检（写入后循环复验） — pass

指纹由脚本逐 Path.read_bytes()→sha256 生成（无手抄/无省略号）；写入后机械循环二次复验：每值 64 位 hex 且等于该路径当前实算——checked=38，all_64hex=true，mismatch=0（见 details.fingerprint_self_check）；禁绑类别（动态 ledger/HANDOFF/checklist/currentpointer/本轮状态回执）0 绑定：身份回执仅以审批者 Temp 快照副本绑定，动态原件不绑。

## Fingerprints（脚本逐 Path.read_bytes()→sha256；写入后机械循环复验 checked=39，mismatch=0）

| 路径 | sha256 | bytes |
|---|---|---|
| docs/implementation/M5-04/execution_report.json | `4fef57d3322e249559be53099a20c149ea29705bc53cfd41e4351187c842237c` | 53436 |
| docs/implementation/M5-04/execution_report.md | `9c6676e3ce994eae7c88f256d56971fd6915b597832db1efb2ed181b1ee25f41` | 27722 |
| docs/implementation/M5-04/tools/gen_report.py | `f12e080eb16f5e2ca3f71626af7fd99e2a992a9e3bcd8a4d47461e2ddd232df4` | 42946 |
| docs/implementation/M5-04/security_scan.json | `e8f267d7bc3763ce4779b184204bc9277f1896480a92eb756ea8559db3891b7f` | 200 |
| docs/implementation/M5-04/publication_scan.json | `38fe648e45e1aa5836b0b329099ffea292b93cae5f97f463f77b9be3d0f4152f` | 384 |
| agent/commerce/graph.py | `6565899fe6191786395d00ae6c46b5f50dd4f97104d536570cd3d18d7156305d` | 17965 |
| agent/commerce/nodes.py | `65a38b4b432a37a2779d207fa9ef2f64e5d0df7efb9e297a0a8a46b3ef884d32` | 28929 |
| agent/commerce/graph_state.py | `da5fd383f1a7e68f6730366798f98a1c956f3e3191bc43e10dc67fac5fc161a0` | 3441 |
| scripts/smoke/commerce_graph.py | `7110ab46ba60a73263b1ab9f26b28c044a55ae2c5a1d0803b6b000f5a2f7b554` | 6740 |
| tests/commerce/test_graph_flow.py | `875757f44904c577b2ec9e27aee43e1545499c6ff9063a2b6cf956fd3e393526` | 11120 |
| tests/commerce/test_graph_failclosed.py | `118f8189eaf623265671360c5ba146866c23085077eea9ebf17b67fbad4ed05d` | 15550 |
| tests/commerce/test_graph_checkpoint.py | `435b07260c7b0d56c255527ef9f7ae4d86da2f2295f35c16f1c2cd91af34fa40` | 7639 |
| tests/commerce/test_graph_errorsanitization.py | `b3ebdfc27553b584ad4aa38a6a9d0ee55d75951a47e205dc63ad2faeffb31809` | 14271 |
| docs/implementation/M5-04/superseded/round1_v1/execution_report.json | `7e0e2a32f23ad36e8bee53486f3704d403e51fff75d55c3407e11b49e1c5be77` | 42220 |
| docs/implementation/M5-04/superseded/round1_v1/agent_commerce_graph.py | `edbff00b9905ee1df19b3a80373aaa6c6eeff7031076b6351c45cbac4fc57810` | 15661 |
| docs/implementation/M5-04/superseded/round1_v1/agent_commerce_nodes.py | `d475354569ebe054e1d812902987bae9199b0d628f5d73fd96097fa38046aa16` | 27732 |
| docs/implementation/M5-04/superseded/round1_v1/manifest_old_to_new.json | `b8ae820785814d81ba4d6eb066825412086ca1be1e4f066e532075d59ec7702b` | 4491 |
| docs/implementation/M5-04/runs/monthly/report.json | `44f7550b75d60209f8d91556b0c53702e636c7e11214043aaeeac8a7a534c531` | 2829 |
| docs/implementation/M5-04/runs/logistics/report.md | `c5773887af1e587d3b213f265f542152569fff46a3de63e2bdc3fe0630cbdfd9` | 2883 |
| docs/implementation/M5-04/runs/clarify/decision.json | `2bf23a7f02794ebb2f0e64b53fc9c633af81a24dbb843bfab516a0c80aedf9b8` | 959 |
| Temp/m5_graph_error_sanitization/probe.py | `1eb7a889c5329c90d1e3c318e6513e4a32c7b9f147468d56a821776fc703658a` | 9981 |
| Temp/m5_graph_error_sanitization/results.json | `3b214c7e1cd252d27e519cdec060f490e5b8baabb7d286404746185cfb6ca5f0` | 3152 |
| Temp/m5_graph_error_sanitization/audit.json | `4ef3e4a5e64ae0b6355eb13c2713b5e48f896c1ab7c258564eb8dc19d53c8dc3` | 5451 |
| Temp/m5_graph_error_sanitization/audit.md | `d36c6e299235508dc77b68ad603524cfe52a6459e4b8ee9533e9a304915f6efc` | 3197 |
| Temp/m5_04_work/error_sanitization_e/v1_to_v2_unified.diff | `e32ea281d4afe7f36cc5abcddcbc3aeca5f9b528518dd463e5ea57f610b712b4` | 10747 |
| Temp/m5_04_work/error_sanitization_e/v1_to_v2_diff_summary.json | `701297ad8efcdb3b7f6ccef4f3328974013463e8c126734480c883dcafad0ed4` | 943 |
| Temp/m504_review_pro_h1/probe_review.py | `6b9bc71ab45d7f6570bf2fcfce91966ad6297201dbc44b48ed822a1c99efdc09` | 13160 |
| Temp/m504_review_pro_h1/fault_probe_results.json | `97cdd0ea18f917ec916b6e4d3f8709db3165b802d0a68c39f2b9fe5f6d3bc70a` | 5541 |
| Temp/m504_review_pro_h1/verify_artifact_index.json | `c11e4143ca2d5d8ffa4386db7ade2f16956fd3762a419a9115f6b18c5ca88922` | 45951 |
| Temp/m504_review_pro_h1/verify_protected_baseline.json | `5b666f509d71fb4426511469c892667ab1d21f3c4ff0d227f6d2110a861fa179` | 163 |
| Temp/m504_review_pro_h1/snapshot_execution_report_v2.json | `4fef57d3322e249559be53099a20c149ea29705bc53cfd41e4351187c842237c` | 53436 |
| Temp/m504_review_pro_h1/snapshot_M5-04_flash_review_failed_completion.json | `193552bb8c4fbd1f83a1c786f337b987ac3cd07c16f619c67255029a4e6e677a` | 484 |
| Temp/m504_review_pro_h1/run_monthly/report.json | `fbf623c3f64042e7fca960ba571427ce2c2be4e7ffa9fd0e9e5c3cd426c7788a` | 2839 |
| Temp/m504_review_pro_h1/run_logistics3/report.md | `416ad092cd5e199116c6d4f6a28f7a8b506a70f91311e917ced45b9163c773ba` | 2881 |
| Temp/m504_review_pro_h1/run_logistics3/checkpoint_reopen.json | `22395dee2ef8fbef968868ec6baf82d550ccc338715eea741fbdd151d2dc9be4` | 602 |
| Temp/m504_review_pro_h1/run_logistics/decision.json | `3321af45ddfad1bed06fcf1af320bc0d3c6d55e02d207e7b499895f4af957eb2` | 957 |
| docs/implementation/M5-03/execution_report.json | `1d23fc831f55c59e09f7de9c02faacc3dc23a07f6f78cfe805ab3e2bc553bb57` | 112035 |
| docs/implementation/runtime/M5_pre_dispatch_snapshot/manifest.json | `406b1559a2bbc1c4ab915f91a32ce1f122e2dc5c88c97f4498050f89a21d8ce7` | 34591 |
| docs/implementation/reviews/history/M5-00_review_1.json | `184f9852ab5ccd6e383ed76b513a6b5e731b98812db73f61741b7a157c4d6b31` | 28096 |

## 边界声明

本评审仅覆盖 M5-04 当前阶段成果；不宣称 G5 全完成/API/UI/人工准确率；不把 v1 旧产出说成新源生成（runs/monthly 与 runs/logistics 按 SHA 标注 v1 源产出、修后未变正常路径兼容复用——root 授权且 diff 范围经我独立复算证实）；真实服务调用（审批者两链）与注入离线探针分列；旧 98 项未改面测试按 93 基线 SHA 复用未重跑。完成结束由 root 决定放行；本评审不自动开始 M5-05。
