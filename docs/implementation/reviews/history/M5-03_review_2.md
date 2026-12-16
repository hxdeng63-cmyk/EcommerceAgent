# M5-03 独立审批报告（M5-03-review-2）

- review_id: `M5-03-review-2`　verdict: **`changes_requested`**　轮次：2
- 阶段：M5-03 — 真实自然语言 QueryPlan（NL→受控计划→facade）
- 审批者（独立）：hub-14-mxa0mutu / session-5a52e20c-3688-455c-ab83-67384a42c388 / tier=flash / model=MiniMax-M3.1-Flash / provider=yijing（身份取自 docs/implementation/runtime/M5-03_flash_review_dispatch.json）
- 作者（非本审批者）：hub-13-mx9yc6c2 / session-b280f3f9-eb9b-4e60-b32b-7862c486beda / tier=pro / closed_turn=3（身份取自 docs/implementation/runtime/M5-02_fresh_pro_dispatch.json）
- 被审执行报告：`docs/implementation/M5-03/execution_report.json` sha256=`1bba06dd8c76a2f962f909c3adec13e72f3b5d70f1047ed9cac0b6dabefc7acc`（report_version=1）
- 协议评估附件：`docs/implementation/M5-03/protocol_assessment.json` sha256=`0b73e652c3b08791e0cee889a213f56db623db98bc3bfc359d5cf732ba0db0ce`

## 结论

轮次 2（同一独立审批 session 的新增后续核查，非重发轮次 1；轮次 1 结论原样继承）。本轮只补缺面与必要错误检查，未重跑月度链、未改生产/配置/KB/冻结 cases、未派 Agent。（A）物流链独立行为核查（root 点名缺面）：问句「对比2018年7月SP州延迟订单与准时订单的差评率」→ 首次真实调用即成功（model_attempts=1、llm_responses=1、真实 HTTP 200/5579ms/finish=stop/usage 2503 tokens、plan_id=qp_e10888d06222 通过 00 闸、--execute 后 02 facade 事件链 task_created→sql_ok→retrieve_ok(returned=8)→validate_ok→report_ok、报告 status=complete_verified）；执行 SQL 实含 `o.purchase_ym = '2018-07'` 与 `o.customer_state IN ('SP')`，D04 分母可对账（late 46/97+3 unrated=100 全量；on_time 208/2597+15 unrated=2612 全量；比率 0.4742/0.0801，delta 39.4134pp），8 条真实 PT 引用（review_key/order_id/doc_id/chunk_id/dataset_id/index_version/source_data_version/sanitized_version/content_sha256/text_pt 齐备、8 键 8 单互不重复、M4 索引集 dataset_id=162c16d3…），版本与覆盖如实分列（corpus 9b660bc6…、index b80e9cc0…、kb_version=null、coverage 18/2703、full_source_nonempty_count=null），sql_refs.sha256 与正文实算一致。未手填 plan、未以失败冒充成功、无需重跑。作者 turn3 的物流 execution-only 链（final_L05 计划 → 无新模型调用执行）另行核对为可追踪且与本人新跑口径自洽，但不替代本人独立新跑。（B）计数语义核查（root 点名）：CommerceModel.attempt_counter 为【实例累计】而非 invocation 本地——同一 CommerceModel 连续两次 draft_with_repair → 计数 1→2 且第 2 次返回的 attempt_count 为累计值；同一 CommercePlanner 连续两次 plan_question → 第 2 次 trace.counters.model_attempts=2 而本次真实模型调用仅 1 次（同次 llm_responses/drafts_parsed/plans_contract_valid 仍为本次值）。判定为『仅未用复用模式风险』（N7），非必须修：全仓实例化点只有 planner.py:346、scripts/smoke/commerce_question.py:71（每进程一问句）、tests 单测，无长生命周期复用；该位只会多报不会少报，不影响『发送前计数』语义；单次真实 HTTP 上限仍由 for round_no in (1,2) 硬边界决定、不受累计值影响。M5-05 若以常驻实例服务多请求，须每请求新建 planner 或复位计数。另记 N8：MAX_MODEL_ATTEMPTS 仅为声明性常量，实际边界由硬编码 (1,2) 决定，当前两者一致。（C）真实离线复现（root 点名）：在核对条件承接时发现确定性锚定层对『ASCII 码紧邻中文』整体漏检——Python `\b` 以 Unicode 词字符为界，中日韩字符属词字符，故 `_UF_RE`/`_CAT_RE`/`_DATE_ISO_RE`/`_MONTH_ISO_RE` 对『SP州』『州SP』『watches_gifts品类』『2018-07-01至…』不匹配（带空格/括号写法才匹配）。真实 CommercePlanner + stub 模型复现：问句『…SP州…』+ 模型 states=[RJ] → status=ready、plan states=[RJ]、violations 空（错州静默放行）；同问句改为『SP 州』→ status=clarify（保护层仅在带空格写法生效）；问句『…SP州…』+ 模型省略 states → ready 且按全州口径出数；问句『…watches_gifts品类…』+ 模型 categories=[health_beauty] → ready（错品类静默放行）。00 闸只校验 states 格式 ^[A-Z]{2}$，02 facade 直接把 plan.params.states 当 customer_state 过滤消费，两层都不知道用户原话 ⇒ 无其他层兜底。该结论与阶段报告 anchoring_semantics 的『明示月份/州/品类必须被 ready 计划逐项承接（漏接/错接→clarify）』声明直接冲突，列为阻断项 B2。（D）历史与纪律：轮次 1 的 B1（artifact_index 仍绑定冻结前源产物 + frozen_rule 声明与磁盘事实相反）本轮未关闭、保持阻断；轮次 1 的 18 项检查、6 项非阻断与全部结论原样继承；轮次 1 的 review 原字节已归档为 history/M5-03_review_1.json/.md（逐字节一致）后发布本文件；历史失败 invocation 未删除、未以补跑覆盖。结论：存在 2 项真实阻断（B1 未闭、B2 新增），本轮不能 pass；B1 与 B2 的修复均不需改 00/02 契约、M4 客户端、KB 或配置，B2 的修复会改 03 自有 planner.py，建议与 B1 合并为一次『改码 + 证据重绑』完成。放行与结束由 root 决定。

阻断项 2 项；非阻断项 8 项；检查项 24 项；绑定指纹 76 个。

## 阻断项（需作者修复后再审）

### B1 执行报告 artifact_index 仍绑定「冻结前源」产出的执行产物，且 deliverables.frozen_rule 的绑定声明与磁盘事实相反 （轮次 1 遗留，本轮未关闭）

影响范围：仅 M5-03 证据索引与声明层；不涉及生产代码正确性，不影响已核数字

**复现**

- 1) 取 root 指定为「本轮当前版本」的 docs/implementation/M5-03/execution_report.json（sha256=1bba06dd8c76a2f962f909c3adec13e72f3b5d70f1047ed9cac0b6dabefc7acc）：其 deliverables.frozen_rule 写明「同一源版本全部真实运行完成后不再改绑定源码；运行批/补跑均绑定上列 SHA」，deliverables.sources_current 列 agent/commerce/planner.py sha256=6a21c385e63f545bda1251385d815a650df2e02ae77dc5ceedcaa5ab0add9922。
- 2) 同文件 artifact_index 中，支撑 dev_runs.executed_reports（DEV-M-01/DEV-M-02 complete_verified 与 856077.86 / 867953.46）的 4 件执行产物为：Temp/m5_03_runs/20261205T054306Z_2018_6_5155df1d/run/report.json、Temp/m5_03_runs/20261205T054318Z_2018_6_7_9e030ea0/run/report.json、Temp/m5_03_runs/20261205T055045Z_2018_6_5155df1d/run/report.json、Temp/m5_03_runs/20261205T055059Z_2018_6_7_9e030ea0/run/report.json。
- 3) 磁盘实算：agent/commerce/planner.py 的最后修改时间为 2026-12-05 14:03:45（=06:03:45Z），晚于上述 4 件产物的产出时刻 05:43:06Z / 05:43:18Z / 05:50:45Z / 05:50:59Z；即被绑定的执行产物并非由 deliverables.sources_current 所列源码版本产出。
- 4) 以 trace 的 prompt_digest 做代差机械取证（同一问句「2018年6月订单差评率」）：05:44:09Z→total_chars=4636；05:51:34Z 与 06:02:38Z→4771；final_L04（冻结源 C）→4818。三值不同 ⇒ 至少三代源码；05:43Z–06:02Z 批次属冻结前源。
- 5) 当前源（冻结源 C）的执行证据确实存在但未进 artifact_index：Temp/m5_03_runs/turn3_current_source/DEV-M-01_exec/run/report.json（complete_verified，2018-06 revenue=856077.86000000）与 Temp/m5_03_runs/turn3_current_source/DEV-M-02_exec/run/report.json（2018-06=856077.86 / 2018-07=867953.46）；docs/implementation/M5-03/protocol_assessment.json 仅以 out_dir 路径字符串引用这两件，未给 sha256/bytes，故无法逐件机械对账。
- 6) 作者已在 protocol_assessment.json 的 source_version_batch_mapping 中披露该代差（「iteration_A/B …此后仍有两处编辑」「不把迭代 A/B 产出重标为冻结源 C 产出」），但被 root 指定为本轮当前版本的执行报告本身未随之修订，仍以冻结前源产物作为当前证据面并保留与之矛盾的 frozen_rule 声明。

**影响**

- root 若按 artifact_index 判读本阶段「执行产物」，读到的是冻结前源码产出的 report.json；虽其数字与当前源逐值相同（本人独立复跑 A/B 探针在当前源下得到同样的 856077.86 / 867953.46，见 checks C02/C08），但「哪一版源码产生了该产物」的溯源链在权威报告中断裂，与 deliverables.frozen_rule 的声明相反。
- 影响范围限于 M5-03 的证据索引与声明层：planner/commerce_model/00 闸/02 facade 的实现与行为不需改动，已核数字不需重算。
- 04 若以该报告为唯一溯源入口，后续对 03 执行产物的版本归属判断会继承该缺口。

**最小修复**

- 1)（无需改代码、无需重跑模型、无需重跑 ETL）把当前源的真实执行证据写入 execution_report.artifact_index，逐件给 path/sha256/bytes：Temp/m5_03_runs/turn3_current_source/DEV-M-01_exec/{plan.json,planner_trace.json,run/report.json}、Temp/m5_03_runs/turn3_current_source/DEV-M-02_exec/{plan.json,planner_trace.json,run/report.json}、Temp/m5_03_runs/turn3_current_source/DEV-L-05_report_from_plan/{report.json,execution_only_record.json}；本轮 reviewer 已实算其 SHA，见本 review 的 fingerprints，可直接核对取值。
- 2) 把 05:43Z–05:50Z 的 4 件冻结前源执行产物从当前证据面移出：或迁到独立键（如 superseded_iteration_runs），或在条目内显式标注 source_batch='iteration_A/B（冻结前源，planner.py 早于当前 sha 的版本）'；同时在 dev_runs.executed_reports 注明该两例数字的实际产出批次。
- 3) 修正 deliverables.frozen_rule 文字，使其与事实一致：绑定当前源 sha（planner.py=6a21c385…）的运行批仅 final_L04 / final_L05 / turn3_current_source 三批；05:41Z–06:02Z 批次属冻结前源。
- 4) execution_report 的 report_version 递增（v1→v2）并同步重生成 publication_scan.json 的 report_binding（当前为 1bba06dd… / 39cefb38…，修订后须重新实算）。
- 5)（可选，属源码变更，如需请另开修复轮）后续每条 planner_trace 增记 source_sha，使逐跑溯源可机械对账，不必再依赖 mtime 与 prompt 摘要推断。

修复代价说明：修复为纯证据/声明层编辑：turn3 与 final_L04/L05 产物已在磁盘且字节稳定，本人已实算其 SHA；无需重新调用模型、无需重跑 Doris/ETL、无需改任何生产代码。

### B2 锚点抽取对『ASCII 码紧邻中文』整体漏检 → 明示州/品类/ISO 日期的逐项承接规则在最自然中文表述下失效 （本轮新增）

影响范围：agent/commerce/planner.py 的锚点正则（03 自有文件）；不涉及 00/02 契约、M4 客户端、KB、全局配置；不改变已核数字

**复现**

- 1) 语义：agent/commerce/planner.py 的 extract_anchors 用 `\b` 界定 ASCII 码边界（_UF_RE=`\b(AC|…|SP|…)\b`、_CAT_RE=`\b([a-z][a-z0-9]*(?:_[a-z0-9]+)+)\b`、_DATE_ISO_RE=`\b(\d{4}-\d{2}-\d{2})\b`、_MONTH_ISO_RE=`\b(\d{4})-(\d{1,2})\b`）。Python 的 `\b` 以 Unicode 词字符为界，而中日韩字符属词字符，故 ASCII 码紧邻中文时无词边界 → 整段漏检。实测：'SP州' 与 '州SP' 均不匹配 \bSP\b；'SP 州'、'(SP)' 匹配；'watches_gifts品类' 不匹配品类正则；'统计2018-07-01至2018-07-31的差评率' 的 months/dates 均为空。
- 2) 后果面：anchor_check 的州/品类/日期承接分支以 `if a.states and …` / `if a.categories and …` 为前提，锚未抽出时整段不触发；而这是唯一把计划与用户明示条件绑定的层——00 闸只校验 states 格式 ^[A-Z]{2}$（services/commerce_contracts.py:168），02 facade 直接把 plan.params.states 当 customer_state 过滤条件消费（services/commerce_facade.py:342），两层都不知道用户原话。
- 3) 决定性复现（真实 CommercePlanner + stub 模型，零网络）：问句『对比2018年7月SP州延迟订单与准时订单的差评率』+ 模型 states=[RJ] → status=ready、plan.params.states=[RJ]、anchoring.violations 为空、无澄清 ⇒ 错州被静默放行。
- 4) 同一模型输出、仅问句改为『对比2018年7月 SP 州延迟订单与准时订单的差评率』→ status=clarify、violations=『用户明示州 [SP] 未被计划 states [RJ] 如实承接』⇒ 保护层在带空格写法生效、在自然中文写法失效。
- 5) 问句『…SP州…』+ 模型完全省略 states → status=ready、plan.params.states=null（按全州口径出数）⇒ 用户明示的州被丢弃亦不被拦。
- 6) 问句『对比2018年7月watches_gifts品类的差评率对比』+ 模型 categories=[health_beauty] → status=ready、plan.params.categories=[health_beauty] ⇒ 错品类静默放行。
- 7) 与阶段报告的对照：docs/implementation/M5-03/execution_report.json 的 anchoring_semantics 声明『UF 27 码 / snake_case 品类代码 / ISO 日期对』为已抽取锚，并声明『明示月份/州/品类必须被 ready 计划逐项承接（漏接/错接→clarify）』；实测该声明在上述自然中文表述下不成立。作者既有单测 tests/commerce/test_planner_flow.py::test_extract_anchors_basic 使用带空格写法（『SP 州 watches_gifts 品类』），作者真实批 DEV-L-07 的问句亦为带空格写法，故该盲区在作者证据中未被覆盖。

**影响**

- 在自然中文表述下，模型若把用户明示的州/品类写错或丢弃，确定性锚定层不会降级为 clarify，计划以 ready 通过 00 闸并被 02 facade 执行，最终产出一个『答非所问但形式合法』的业务结论（错州统计，或把『SP州』当成全州统计）。
- 与阶段设计意图直接冲突：确定性锚定层的存在理由正是兜住模型偶发错误（作者已实证过模型发明 intent、漏条件等真实失败）。该层在这些表述上处于盲区即等于该类错误无兜底。
- 影响范围：03 自有 planner.py 的锚点正则与相应单测；00 契约、02 facade、M4 客户端、KB、配置、冻结 cases 均无需改动；已核数字不受影响（本轮实测的 SP 州真实运行为正确值，但正确性来自模型当次表现，非来自保护层）。
- 风险外溢到 04/05/07：07 的正式 40 题若含『SP州』类写法，该批问题将不受承接校验保护。

**最小修复**

- 1)（改 03 自有源码，属源码变更）把 ASCII 码边界从 Unicode `\b` 改为「非 ASCII 词字符」边界：例如用 `(?<![0-9A-Za-z_])(AC|…|SP|…)(?![0-9A-Za-z_])` 替代 _UF_RE，`(?<![0-9A-Za-z_])([a-z][a-z0-9]*(?:_[a-z0-9]+)+)(?![0-9A-Za-z_])` 替代 _CAT_RE，日期/ISO 月份同理；使『SP州』『watches_gifts品类』『2018-07-01至』与带空格写法同效。
- 2) 同步补离线单测（tests/commerce/test_planner_flow.py）：至少覆盖『SP州』州锚、『watches_gifts品类』品类锚、『2018-07-01至2018-07-31』日期锚、以及『错州/漏州/错品类在无空格写法下必须降级为 clarify』三条降级用例。
- 3) 因 planner.py 属 03 自有源，按 B1 的同一纪律：修后须以新源码重跑受影响批次的 NL→facade 证据并重新绑定 artifact_index（含 sha256/bytes），否则当前 turn3 与 final_L04/L05 的绑定将同样变成旧源绑定——建议与 B1 的修复合并为一次证据重绑。
- 4) 不需要新能力、不需要改 00/02 契约、不需要重跑 Doris/ETL、不需要改动作者既有运行证据文件（只新增批次）。

修复代价说明：修复为 03 自有 planner.py 的正则与单测改动 + 一次证据重绑；已核数字、02 校验链、KB 与配置不受影响。

## 非阻断项

| id | 标题 | 说明 |
| --- | --- | --- |
| N1 | trace 未记录逐跑源码 SHA | protocol_assessment.json 已如实声明该留痕缺口。本轮代差只能靠文件 mtime + prompt_digest(total_chars/sha256) 推断；建议后续补 source_sha 字段（属源码变更，须另开修复轮，本轮不要求）。 |
| N2 | draft_with_repair 在第 2 轮 content=None 时会回退复用第 1 轮正文重新校验 | services/commerce_model.py 的 draft_with_repair 用 self._iter_call_contents(calls) 遍历全部轮次取『最近一次有 content 的响应』；当第 2 轮返回 ok=True 但 content=None（如 finish=length 空内容）时，会拿第 1 轮正文重新解析校验。本人注入实测：终态仍为 invalid/MODEL_DRAFT_INVALID（不产生假成功），且 43 份 trace 中 finish=length+空内容的 invocation 无一被判为 ready；仅影响错误 detail/parsed_masked 的溯源精度。 |
| N3 | dev_runs.aggregate 的 64/51 是报告生成时口径，修订报告时需写清 | 报告记 model_attempts_total_across_invocations=64 / llm_responses_total_across_invocations=51；本人实算：生成时点存在的 36 份 trace 恰为 64/51，报告生成后新增的 turn3 三跑为 +5/+5，当前 Temp/m5_03_runs 共 39 份 trace、累计 69 次真实 HTTP 尝试 / 56 次成功响应。两者不矛盾，但修订 v2 时应写明口径，避免后续读者按 69/56 反查 64/51。 |
| N4 | 网关可用性是 04/07 批量评测的实质风险 | 本人独立探针 C（缺参澄清）耗时 44.5s（1 次 ReadTimeout 后重试成功），作者报告亦记 9 次 invocation 出现 ReadTimeout。30s 读超时与 ≤2 次尝试上限未被放宽、失败显式落盘，行为正确；但推理型模型在网关拥塞窗口的失败率会直接影响 07 的 40 题验收。 |
| N5 | 计数口径细节供 M5-05 消费时沿用 | llm_responses 计的是传输 ok 的响应数（非可用 draft 数）；drafts_parsed 在成功路径用 max(...,1) 兜底。03 阶段『模型尝试前计数』语义已满足（timeout 样例 model_attempts=2 / llm_responses=0，计数在发送前 +1），M5-05 若对外暴露该口径应保持同一语义。 |
| N6 | 规则快捷入口统计位恒 0 的边界 | rule_shortcut_used 在 03 阶段恒 0 且源码中确无该路径（不存在词表/手填计划冒充 NL 成功的入口），报告亦如实声明。若 04+ 引入快捷入口，必须独立命名与独立统计，不得计入 NL 成功。 |
| N7 | CommerceModel.attempt_counter 为实例累计（复用模式风险，当前无调用路径） | 实测（C22）：同一 CommerceModel 实例连续两次 draft_with_repair → attempt_counter 由 1 累计到 2，第 2 次返回的 attempt_count 为累计值；同一 CommercePlanner 实例连续两次 plan_question → 第 2 次 trace.counters.model_attempts=2（累计），而本次真实模型调用仅 1 次（同次 llm_responses/drafts_parsed/plans_contract_valid 仍为本次值）。即 plan_question 的 counters.model_attempts 仅在『每次新建 planner』模式下与本次调用一一对应。判定为『仅未用复用模式风险』而非必须修：全仓实例化点只有 agent/commerce/planner.py:346（惰性建 model）、scripts/smoke/commerce_question.py:71（每进程一问句）、tests/commerce/test_planner_flow.py:98（单测），无长生命周期复用调用点；该位只会多报不会少报（不影响『发送前计数』语义），且单次真实 HTTP 上限由 for round_no in (1,2) 硬边界决定、不受累计值影响。M5-05 若以常驻实例服务多请求，须每次请求新建 planner（或每次调用前复位 attempt_counter），否则该位将跨请求累计。 |
| N8 | MAX_MODEL_ATTEMPTS 为声明性常量，实际边界由硬编码 (1,2) 决定 | services/commerce_model.py 的 MAX_MODEL_ATTEMPTS=2 仅用于 identity() 的对外声明；真实边界由 draft_with_repair 的 for round_no in (1, 2) 硬编码决定。若将来只改常量而不改循环，实际行为不变（声明与实现脱钩）。当前两者一致（报告 model_evidence.max_attempts_per_invocation=2 与实测上限 2 相符），不构成缺陷，但建议改为由常量驱动循环以消除漂移面。 |

## 检查项

| id | 检查 | 方法 | 结果 |
| --- | --- | --- | --- |
| C01 | 当前执行报告身份与绑定 | 对 root 派发所给 SHA 重新实算 sha256(Path.read_bytes())；逐项复算 artifact_index 内嵌 path/sha256/bytes | **pass** |
| C02 | 真实 NL→受控计划→facade 链（独立隔离复跑，真实模型） | 用仓库自建 CLI scripts/smoke/commerce_question.py 在独立输出目录 Temp/m5_03_review_probe/ 下跑 4 条问句（2 有效 + 缺参 + 超范围），不覆写任何已冻成果 | **pass** |
| C03 | 真实模型 HTTP 尝试 vs 计数一致性（嵌套重试） | 扫描 Temp/m5_03_runs 与自有探针全部 planner_trace.json，把 counters.model_attempts 与 trace.model_calls[*].attempts 的真实 HTTP 尝试条数、request_count 三者对账；并读源码核对编排 | **pass** |
| C04 | 旧 600 秒 / 8 重试未被沿用 + 无全局 provider 改动 | 读 agent/llm.py 的 legacy 参数；在子进程导入 commerce 链后检查 sys.modules；比对五件受保护文件与 M5-00 已批指纹；核对 env 解析来源 | **pass** |
| C05 | 真实 helper 故障注入（非布尔判断） | 用真实 CommerceModel/CommercePlanner/validate_query_plan/CommerceKnowledge.load_state 注入故障：非 JSON 文本、传输无响应、SQL/root/MySQL/表名/未知字段/注入式月份、key↔months 互斥、key↔intent 错配、指标越白名单、monthly+州、KB 错版/闸闭/seq 漂移/未 released/manifest 漂移 | **pass** |
| C06 | QueryPlan 契约与跨字段规则（00/02 实际契约） | 读 services/commerce_contracts.py 的 validate_query_plan/_schema_gate 与 key_intent_map（catalog 12 键只读映射）；以真实 00 schema 闸 + 业务闸复跑注入用例 | **pass** |
| C07 | 月度键与日期/指标一致 + 未知字段无 SQL/root/MySQL 路由 | 全文检索 services/commerce_facade.py 的 SQL 字面量与其读取的 plan params 键；核对 SQL 来源模块 | **pass** |
| C08 | 成功报告数字/引文沿 02 既有校验链，03 不让模型重算或新增无源事实 | 核对独立探针 A/B 的 run/report.json 结构（sql_sha256、rows、resolved metric ids、citations）；核对模型 draft schema 是否含数值字段与提示词约束 | **pass** |
| C09 | 推理模型私有思考正文未落盘（仅公开元数据） | 递归扫描 43 份 planner_trace.json 的全部键与全部字符串值，检索 reasoning_content / <think> | **pass** |
| C10 | finish=length / 空内容不得计为有效计划 | 扫描全部 trace 中 finish_reason=length 且 content 为空的 attempt，检查其所在 invocation 的终态；另以真实传输注入第 2 轮 content=None | **pass** |
| C11 | 生产依赖未引用冻结 eval 问题/answers/relevant；开发与验收路径暴露如实 | 在 agent/commerce、services/commerce_*.py、scripts/smoke/commerce_question.py、prompt/commerce 全文检索 acceptance / query_plan_expect / relevant / answers；核对 CLI 读 cases 的字段 | **pass** |
| C12 | 知识来源与实际注册表版本一致 | 读 knowledge/generated/commerce_m5/kb_manifest.json 与 release/current.json 的 kb_version/data_version/state/gate；与报告 model_evidence.kb 及各 trace 的 kb 段对照 | **pass** |
| C13 | 测试命令与退出码（真实复跑） | 独立复跑作者声明的测试命令并读真实输出 | **pass** |
| C14 | 内外 SHA 与受保护基线（93 项口径的冻结部分） | 逐条重算 docs/implementation/runtime/M4_pre_dispatch_protected_hashes.json 的 files/D06_fingerprints/D07_fingerprints 三组共 64 条 path→sha；并核对五件受保护文件与 M5-00 已批指纹 | **pass** |
| C15 | 凭据零落盘（独立复扫） | 内存读取 .env / deploy/doris/.env.local 的私密值并生成原值/JSON 转义/URL 编码/Base64 四种形态（值不打印），扫描阶段报告 6 件 + artifact_index 全部 105 件 | **pass** |
| C16 | 协议研究未被当作已支持证据 / low-stream 未启用 | 读 docs/implementation/M5-03/protocol_assessment.json 的决策/非声明段；核当前源码是否出现 reasoning_effort/stream/thinking 开关；核全局 M4 源未动 | **pass** |
| C17 | 批次归属与首次/重试/补跑分列 | 读 protocol_assessment.json 的 source_version_batch_mapping；用 trace 的 prompt_digest(total_chars/sha256) 逐批比对源码代差；核对 dev_runs.aggregate 口径 | **changes_requested** |
| C18 | 锚定降级路径与计数分列 | 核对 planner.anchor_check 的降级语义与 counters 分列；核对 43 份 trace 中 anchoring_enforced 实测值 | **pass** |
| C19 | 物流链独立首跑：自然问句→真实模型→受控计划→facade→报告 | 用仓库自带 CLI 在自有隔离目录跑 1 条完整物流业务问句并 --execute（不读验收题/expected，不复用作者 turn2/turn3 计划）；单独记录首次真实结果、模型尝试数、响应、合法计划、SQL/RAG 与报告状态 | **pass** |
| C20 | 物流报告的条件承接 / D04 分母 / PT 引用 / 版本与覆盖（沿 02 既有校验链） | 读自有探针 run/report.json + run/events.json + sql_refs，逐项核对用户明示条件是否进入执行 SQL、D04 分母口径是否可对账、PT 引用是否真实可溯、版本与覆盖是否如实分列 | **pass** |
| C21 | 作者 turn3 物流 execution-only 链的可追踪性（不替代本人独立新跑） | 核对 final_L05 计划 → turn3 execution-only → report 的链路连续性与口径一致性，并与我新跑结果做交叉对账 | **pass** |
| C22 | CommerceModel.attempt_counter 语义与 plan_question counters 的对应性 | 真实最小离线复现（注入传输层，不触网）：同一 CommerceModel 实例连续两次 draft_with_repair；同一 CommercePlanner 实例连续两次 plan_question；对照每次新建 planner；并检索全仓 CommercePlanner/CommerceModel 实例化点 | **non_blocking_risk_identified** |
| C23 | 锚点抽取对『ASCII 码紧邻中文』的漏检（跨字段承接规则实际覆盖面） | 用真实 extract_anchors 对多种自然中文表述取锚；再用真实 CommercePlanner + stub 模型注入错州/漏州/错品类，实测锚定降级是否触发 | **changes_requested** |
| C24 | 轮次 2 的增量纪律（不重跑、不删历史失败、证据复用） | 核对本轮新增运行/复算范围与轮次 1 结论的保留情况 | **pass** |

### 检查项证据

- **C01** 当前执行报告身份与绑定 — docs/implementation/M5-03/execution_report.json 实算 sha256=1bba06dd8c76a2f962f909c3adec13e72f3b5d70f1047ed9cac0b6dabefc7acc（=root 派发值，49422 bytes）；artifact_index 105 条逐条实算：105 条 path 存在、sha256 与 bytes 全部逐字节一致，missing=0、mismatch=0
- **C02** 真实 NL→受控计划→facade 链（独立隔离复跑，真实模型） — A「2018年6月的营业概览：营收、订单数、客单价分别是多少？」→status=ready、plan chain=monthly_ops/intent=month_overview/key=month_overview_2018_06、--execute 后 report status=complete_verified、rows 2018-06 revenue=856077.86000000 orders=6099 aov=140.3636432202；B「比较2018年6月与7月的商品金额和环比变化」→ready、key=compare_2018_06_07、--execute→complete_verified、2018-06=856077.86 / 2018-07=867953.46；C「2018年7月的订单差评率是多少？」→clarify(MISSING_COMPARE_GROUP)，未执行；D「2026年3月的利润率是多少？」→unsupported，未执行。四条均 model_attempts≥1、llm_responses≥1、rule_shortcut_used=0，tool_executed 与 plan 有效性分列（2 条 True/2 条 False）
- **C03** 真实模型 HTTP 尝试 vs 计数一致性（嵌套重试） — 43 份 trace：sum(model_attempts)=76 == sum(真实 HTTP attempt 记录)=76，sum(request_count)=76；0 条不一致；单次 invocation 的真实 HTTP 尝试上限=2。源码核对：services/commerce_model.py MAX_MODEL_ATTEMPTS=2（外层 draft+至多一轮 repair），每次调用 chat_completion(..., max_attempts=1)（内层传输不自行重试）；services/m4_llm_client.py 中 record["request_count"]+=1 发生在 client.post 之前；CommerceModel._call_once 中 self.attempt_counter+=1 发生在调用之前 → 计数即真实发送次数，无「外层重试×内层 max_attempts」相乘而只记方法调用
- **C04** 旧 600 秒 / 8 重试未被沿用 + 无全局 provider 改动 — agent/llm.py 仍含 httpx.HTTPTransport(retries=8)/timeout=600.0/max_retries=5；子进程实测导入 agent.commerce.planner 后 sys.modules 中 'agent.llm' 与 'llm' 均 not loaded（仅 agent/agent.commerce/agent.commerce.planner/agent.commerce.schemas/commerce_contracts/m4_llm_client/monthly_analysis）；五件受保护文件 agent/llm.py 6cc9523c…、api/server.py 7e2167aa…、prompt/prompts.yml bcb31281…、tools/db_tools.py d43ca746…、tools/ragflow_tools.py b68b113e… 与 M5-00_review.json 已批指纹逐字节一致（未改）；全部 trace 的 model_identity 均为 model_source='env files LLM_QWEN_MAX'(glm-5.3-flash) / base_url_source='env files OPENAI_BASE_URL'(axonhub.yijingcv.cn/v1)，未改绑；本阶段未改 .env / 私有配置
- **C05** 真实 helper 故障注入（非布尔判断） — F1 非 JSON → status=invalid/error_code=MODEL_DRAFT_INVALID/attempt_count=2 且内层 max_attempts 恒为 1；F2 传输超时 → unavailable/MODEL_CALL_FAILED/attempt_count=2（无响应不得计为有效计划）；F3a-F3f 六种越权/未知字段全部被真实 00 闸以 SCHEMA_CONFORMANCE 拒绝（params.sql/user/dsn/table/evil_field additionalProperties violation；months[0] pattern fail）；F4a CONFLICT_KEY_AND_MONTHS、F4b KEY_INTENT_MISMATCH、F4c metrics_monthly enum fail、F4d CHAIN_PARAM_MISMATCH；F5a-F5e 五种 KB 故障全部 raise KnowledgeNotReady（KNOWLEDGE_VERSION_MISMATCH / KNOWLEDGE_GATE_CLOSED ×2 / KNOWLEDGE_NOT_READY / KNOWLEDGE_MANIFEST_DRIFT）；F6 KB 故障被记录（kb.status=failed, kb_failures=1, kb_retrievals=0）且流程继续以注册表权威面产出 ready，不回查旧库
- **C06** QueryPlan 契约与跨字段规则（00/02 实际契约） — 真实闸对 key↔intent（KEY_INTENT_MISMATCH，catalog 中 month_overview_2018_06.intent=month_overview）、d07_question_key↔months 互斥（CONFLICT_KEY_AND_MONTHS）、指标白名单（METRICS_MONTHLY/METRICS_LOGISTICS enum）、monthly 链禁州/品类/window（CHAIN_PARAM_MISMATCH）均真实拒绝；独立探针 A/B 产出的 ready 计划经同一闸通过并带 evidence_policy=cc.EVIDENCE_POLICY 常量绑定
- **C07** 月度键与日期/指标一致 + 未知字段无 SQL/root/MySQL 路由 — commerce_facade.py 中 SELECT/FROM/WHERE 字面量命中 0 行；其仅读取 params 的 d07_question_key / metrics_monthly / months 三个白名单键；全部 SQL 模板位于 services/monthly_analysis.py（SQL_MONTH_PAIR / SQL_MONTH_OVERVIEW / SQL_LATE_MONTH / SQL_CATEGORY_* 等固定模板，参数化 %(a)s/%(b)s）。即 SQL 只能由 02 确定性构建器产生，计划内容无表名/账户/数据源路由入口
- **C08** 成功报告数字/引文沿 02 既有校验链，03 不让模型重算或新增无源事实 — 探针 A report.json：status=complete_verified、stats.monthly.executions[0] 含 sql_sha256=5114eb39…、rows=[2018-06, 856077.86000000, 6099, full_in_sample, 1, -0.1242570608, 140.3636432202, comparability-policy-v2-conservative-tail]、requested_metrics_resolved_ids 把 revenue_month→m01_monthly_goods_revenue_delivered_brl 等映射，actual_metric_ids_produced 为 02 实产 ID；探针 B 2018-06=856077.86/2018-07=867953.46 与作者 turn3 及 M5-02 已核同值一致；PlanDraft 无任何数值字段、prompt 明文「不执行 SQL、不计算数字、不编造引用」，模型输出仅 intent/chain/键/条件字段
- **C09** 推理模型私有思考正文未落盘（仅公开元数据） — 含 'reason' 的键集合恰为 {finish_reason, reasoning_tokens, rejected_reason} 三个公开/业务字段；reasoning_content 出现 0 次；'<think>' 出现 0 次；usage 为服务端原样返回（prompt/completion/total tokens + reasoning_tokens 计数），缺失时为 null 而非 0（commerce_model.py: out['usage']=rec.get('usage)）
- **C10** finish=length / 空内容不得计为有效计划 — 43 份 trace 中出现 finish=length+空内容的 invocation，无一被判为 ready（0 例）；注入探针：第 2 轮 ok=True 但 content=None 时终态仍为 invalid/MODEL_DRAFT_INVALID（不产生假成功），仅 parsed_masked 描述为上一轮 draft（见 N2）
- **C11** 生产依赖未引用冻结 eval 问题/answers/relevant；开发与验收路径暴露如实 — 生产面 acceptance 命中 0；query_plan_expect 唯一命中位于 scripts/smoke/commerce_question.py:46 的注释「问句文本本身；query_plan_expect 不进入任何 Prompt/路由」，代码实际只取 c['semantic']；CLI 读 evaluation/commerce/cases/development/cases.json（20 题）且 --dev-case 只取 semantic；evaluation/commerce/cases/acceptance/cases.json 本人未读取内容；报告 boundaries_not_executed 明示「未读 acceptance」「单次连通≠完整准确率；正式 40 验收留 07」，无「全新人工金标」表述
- **C12** 知识来源与实际注册表版本一致 — manifest kb_version=commerce-m5-kb-v1、data_version=b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37、entries=28；pointer state=released / gate=open / kb_version=commerce-m5-kb-v1 / data_version 同值 / manifest_sha256 与 current.json 字段一致（完整值见 details.non_file_digests）；报告 model_evidence.kb 记 kb_version=commerce-m5-kb-v1、data_version=b1bc516f5a49736d…、gate=open；各 trace 的 kb.kb_version=commerce-m5-kb-v1、entries_n=3（kb_retrievals=1 与 kb_failures=0 分列）
- **C13** 测试命令与退出码（真实复跑） — .venv/Scripts/python.exe -X utf8 -m unittest discover -s tests/commerce -p "test_*.py" → 输出 'Ran 77 tests in 0.199s' + 'OK'（exit code 0），与报告 tests.tests_run=77 / final=OK / exit_code=0 及拆分 planner_offline=29 + facade_02_suite=48 一致；单测为真实 planner + stub 模型/KB 的离线注入，无网络无 DB
- **C14** 内外 SHA 与受保护基线（93 项口径的冻结部分） — root 快照 64 条逐条实算：64 条 path 存在且 sha256 全部一致，bad=0（该台账为 root 动态台账，按规则不作为本 review 的 fingerprint 绑定，仅作对账）；五件受保护文件与 M5-00_review.json 记录逐字节一致（见 C04）；本阶段仅新增 agent/commerce、prompt/commerce、scripts/smoke/commerce_question.py、tests/commerce/test_planner_*.py、services/commerce_model.py 五处自有文件，未触碰任何受保护件
- **C15** 凭据零落盘（独立复扫） — 私密形态 12 个（值不输出）；被扫文件 111 件，命中 0 件；阶段自带 security_scan.json（files_scanned=49, findings_count=0, registered_secrets_count=6）与 publication_scan.json（files_scanned=2, findings_count=0）及其 report_binding（execution_report.json=1bba06dd…、execution_report.md=39cefb38…、security_scan.json=c2531d1b…）与磁盘实算一致
- **C16** 协议研究未被当作已支持证据 / low-stream 未启用 — protocol_assessment 明确 protocol_probe_executed=false、不声称代理支持 reasoning_effort/stream、不声称流式可用，且已按任务书评估「连续同类超时」并在 turn3 复跑证实（DEV-L-05 final 1 次尝试通过、turn3 三次调用 2/2/1 次尝试全成功），未把官方资料当项目已支持证据，也未因未采用建议而改源码；当前 services/commerce_model.py / services/m4_llm_client.py 均无 reasoning_effort/stream/thinking 参数；services/m4_llm_client.py 实算 f259eb13… 与报告 pinned_byte_identity 记录一致（全局 M4 源未动）；endpoint/model 由 env 解析，未改绑
- **C17** 批次归属与首次/重试/补跑分列 — 同一问句「2018年6月订单差评率」的 prompt 摘要随源码代差变化：05:44:09Z→total_chars 4636、05:51:34Z 与 06:02:38Z→4771、final_L04（冻结源 C）→4818，证明存在三代源码；而执行报告 artifact_index 仍绑定 05:43:06Z/05:43:18Z/05:50:45Z/05:50:59Z 四件冻结前源的执行产物，并同时以 deliverables.frozen_rule 声明「运行批/补跑均绑定上列 SHA」。详见阻断项 B1
- **C18** 锚定降级路径与计数分列 — 源码：锚定检查只降级真实 draft（ready→clarify/unsupported），不替模型选链；counters 中 model_attempts / llm_responses / drafts_parsed / drafts_schema_valid / anchoring_enforced / plans_assembled / plans_contract_valid / kb_retrievals / kb_failures / rule_shortcut_used / tool_executed / report_status 分列（tool_executed 与 report_status 由 CLI 在执行后追加）；实测 43 份 trace 中 anchoring_enforced 真实触发计数与报告 real_batch_trigger_count=0 一致（真实批未触发；降级路径由 4 个离线用例实证）
- **C19** 物流链独立首跑：自然问句→真实模型→受控计划→facade→报告 — 问句「对比2018年7月SP州延迟订单与准时订单的差评率」→ 首次即成功，无重跑：cli exit=0、elapsed=8.9s、status=ready；计数 model_attempts=1 / llm_responses=1 / drafts_parsed=1 / drafts_schema_valid=1 / anchoring_enforced=0 / plans_assembled=1 / plans_contract_valid=1 / kb_retrievals=1 / kb_failures=0 / rule_shortcut_used=0 / tool_executed=true / report_status=complete_verified。真实 HTTP：call[0] attempt_no=1 request_count=1 http_status=200 latency_ms=5579 finish_reason=stop usage.total_tokens=2503 content_chars=587（模型返回单一 JSON draft：chain=logistics_bad_review / intent=logistics_late_vs_on_time_bad_review / months=[2018-07] / states=[SP] / compare late↔on_time / needs_reviews=true）。合法计划 plan_id=qp_e10888d06222，question_raw 原样绑定，evidence_policy=cc.EVIDENCE_POLICY 常量。SQL/RAG：KB 语义检索 1 次（commerce-m5-kb-v1，entries_n=3）；facade 事件链 task_created→sql_ok(cohort_empty=false)→retrieve_ok(returned=8)→validate_ok→report_ok；报告 status=complete_verified。全程未手填 plan、未以失败冒充成功。
- **C20** 物流报告的条件承接 / D04 分母 / PT 引用 / 版本与覆盖（沿 02 既有校验链） — 条件承接：执行 SQL 含 `o.purchase_ym = '2018-07'` 与 `o.customer_state IN ('SP')`，与问句明示月份/州一致（events.json 同步记 versions）。D04 分母：SQL 用 SUM(o.score_rated)=rated_orders 与 SUM(1-o.score_rated)=unrated_orders 分列，分子为 SUM(rep_review_score_d04 BETWEEN 1 AND 2)；报告 late 组 denominator=97、numerator=46、unrated=3（97+3=100=late_orders_full），on_time 组 denominator=2597、numerator=208、unrated=15（2597+15=2612=on_time_orders_full），比率 46/97=0.4742、208/2597=0.0801、delta=39.4134pp，均可逐项对账。PT 引用：8 条 review_citations，字段齐备（review_key/order_id/raw_review_score/doc_id/chunk_id/dataset_id/index_version/source_data_version/sanitized_version/content_sha256/text_pt），text_pt 均为真实葡语评论正文（长度 27–110 字符），8 个 review_key 与 8 个 order_id 互不重复，dataset_id=162c16d3d4de4b49b5b2ac6491170773（M4 已核 800 评论索引集）。版本与覆盖：corpus_version=9b660bc6…、index_version=b80e9cc0…、kb_version=null（物流报告不经 KB，如实置空）、d6_data_version=null；覆盖分列 candidates_total_incl_empty_text=2703 / indexed_candidates=18 / coverage_ratio_raw=0.006659… / loaded_sanitized_nonempty=18 / full_source_nonempty_count=null（未投影即如实为 null）。sql_refs.sha256 与 sha256(ref 文本) 实算一致（02 溯源链未破）。limitations 如实声明 M16 为 D04 订单级口径、观察非因果、证据仅限已索引候选。
- **C21** 作者 turn3 物流 execution-only 链的可追踪性（不替代本人独立新跑） — Temp/m5_03_runs/final_L05/plan.json（冻结源 C 下的真实 NL 产出，plan_id qp_399ba9ec8708）→ Temp/m5_03_runs/turn3_current_source/DEV-L-05_report_from_plan/report.json（execution_only_record.json 记 model_calls=0、status=complete_verified）→ report 数字：late 0.5000(100/200, unrated 8)、on_time 0.0831(492/5918, unrated 30)、delta 41.6864pp、late_orders_full=208、on_time_orders_full=5948、citations=8、coverage 45/6139。该链为「真实 NL 计划 + 无新模型调用的执行」，链路可追踪且数字自洽（100/200=0.5、492/5918=0.0831）；与我新跑的 SP 州子集交叉对账：SP 州 late 100/97(+3 unrated) ⊂ 全州 late 208/200(+8)、SP 州 on_time 2612/2597(+15) ⊂ 全州 5948/5918(+30)，量级与口径自洽。注：root 已指明该链不能替代本人独立新跑，故另见 C19。
- **C22** CommerceModel.attempt_counter 语义与 plan_question counters 的对应性 — R1 同一 CommerceModel 实例两次 draft_with_repair：真实 HTTP 各 1 次，而 attempt_counter 由 1 累计到 2，第 2 次返回的 attempt_count=2 为累计值。R2 同一 CommercePlanner 实例两次 plan_question：第 2 次 trace.counters.model_attempts=2（累计），而本次真实模型调用仅 1 次；同次 llm_responses=1、drafts_parsed=1、plans_contract_valid=1 仍为本次调用值。R3 每次新建 planner：model_attempts=1（正确）。全仓实例化点检索：仅 agent/commerce/planner.py:346（planner 内部惰性建 model）、scripts/smoke/commerce_question.py:71（每进程新建 planner，每进程一问句）、tests/commerce/test_planner_flow.py:98（单测），无任何长生命周期复用调用点。结论：计数器为实例累计，plan_question 的 counters.model_attempts 只在『每次新建 planner』模式下与本次调用一一对应；复用实例时该位会高报（只会多报、不会少报，不影响『发送前计数』语义），且单次真实 HTTP 上限仍由 for round_no in (1,2) 硬边界决定、不受该累计值影响。
- **C23** 锚点抽取对『ASCII 码紧邻中文』的漏检（跨字段承接规则实际覆盖面） — extract_anchors 实测：`\bSP\b` 对『SP州』『州SP』不匹配（Python `\b` 以 Unicode 词字符为界，中日韩字符属词字符），对『SP 州』『(SP)』匹配；同理 `\b(cat)\b` 对『watches_gifts品类』不匹配、`\b(\d{4}-\d{2}-\d{2})\b` 对『2018-07-01至…』不匹配（『统计2018-07-01至2018-07-31的差评率』months/dates 均空）。决定性复现（真实 planner + stub 模型）：问句『对比2018年7月SP州延迟订单与准时订单的差评率』+ 模型 states=[RJ] → status=ready、plan states=[RJ]、violations 空（无澄清）；同问句改为『SP 州』→ status=clarify、violations『用户明示州 [SP] 未被计划 states [RJ] 如实承接』；问句『…SP州…』+ 模型完全省略 states → status=ready、plan states=null（按全州口径出数）；问句『…watches_gifts品类的差评率对比』+ 模型 categories=[health_beauty] → status=ready、plan categories=[health_beauty]（错品类不被拦）。详见阻断项 B2。
- **C24** 轮次 2 的增量纪律（不重跑、不删历史失败、证据复用） — 本轮未重跑月度链（root 指令）：轮次 1 的 A/B/C/D 四探针与其 63 项指纹按 SHA 复用，未重算模型、未重跑 Doris/ETL；轮次 1 的执行报告 SHA 1bba06dd… 未变、protocol_assessment.json 实算 0b73e652… 未变、生产源码 0 改动（agent/commerce/*、services/*、prompt/*、scripts/*、tests/* 指纹与轮次 1 逐字节一致）。轮次 1 的结论、B1 阻断、6 项非阻断与 18 项检查全部原样保留并继承；新增仅 C19–C24 与 B2、N7–N8；轮次 1 的 review 原字节已归档为 history/M5-03_review_1.json/.md（逐字节一致，见 prior_review_archive），未被覆写。历史失败（如作者 MODEL_UNAVAILABLE / MODEL_DRAFT_INVALID / GATE_REJECTED 各次 invocation）未被删除或改写。

## 前轮归档

轮次 1（review_id=M5-03-review-1）的原字节已归档至 docs/implementation/reviews/history/M5-03_review_1.{json,md}（逐字节一致）；本轮未覆写前轮任何字节。轮次 1 的结论、阻断项、非阻断项与检查项在本轮原样继承，未因补跑而删除任何历史失败。

- `docs/implementation/reviews/history/M5-03_review_1.json` sha256=`aaec7fbf97de1bbe69ec6f3f6073fea81efd2f102febc3d4c2884d0d68925d14` bytes=53235
- `docs/implementation/reviews/history/M5-03_review_1.md` sha256=`2ebaaf655a1e6daeca5af6a6c182f75cf516844945f4c4601ed7ae03784b063b` bytes=40488

## 绑定指纹（脚本实算：Path.read_bytes() → sha256）

| 路径 | sha256 | bytes |
| --- | --- | --- |
| `Temp/m5_03_review_probe/A_valid_overview/plan.json` | `66e5fc19da6d38bdaf390cb59c4d2a1f64a356fa14785d851223334c8c11ac13` | 873 |
| `Temp/m5_03_review_probe/A_valid_overview/planner_trace.json` | `66c60e74ec7c972c938ac8b3cfa1a90bf98f9a2a33784c880a19fc5fadcc71b1` | 6182 |
| `Temp/m5_03_review_probe/A_valid_overview/run/report.json` | `749cce11cdc1dd345574fdafcac1d7ad090a2424228a98845c747ac1e33babb5` | 2728 |
| `Temp/m5_03_review_probe/B_valid_compare/plan.json` | `55068632b7125b953c57d9258b00fa216aba7dae171eef74f5e64440740f51c2` | 813 |
| `Temp/m5_03_review_probe/B_valid_compare/planner_trace.json` | `e5eafa9d9abf1683c6165a00beb6921577bc2dc2489a5f7ac4ac7399219eaaf4` | 5907 |
| `Temp/m5_03_review_probe/B_valid_compare/run/report.json` | `c73641bc9d793d5dd11b974dabb32b22b3e2b2942f6961cd53a5e6f44095da60` | 21309 |
| `Temp/m5_03_review_probe/C_missing_param/plan.json` | `da24c9a37f707bfc52ef767409f7eae5af72ab7877cddc5931d1d6d3cb2104c1` | 1216 |
| `Temp/m5_03_review_probe/C_missing_param/planner_trace.json` | `e8862764a2df30e2e7d4010b5d6cbc996ab68f3e4cd8439627b65398f2a46e10` | 5049 |
| `Temp/m5_03_review_probe/D_out_of_scope/plan.json` | `3b6b7fdf7efd79b9daeeda9bc7390c84f9391c90acf7a78c587082cceace2768` | 715 |
| `Temp/m5_03_review_probe/D_out_of_scope/planner_trace.json` | `9e67ec87280095a977c989cc0615badf3047dce456c231b2ce9ada05526bcfc6` | 4082 |
| `Temp/m5_03_review_probe/E_logistics/cli_stdout.txt` | `c1c2769821b51c0e5982a9ab6464a6b5e8016dfa73ad6030b2982ce4b9ed6213` | 460 |
| `Temp/m5_03_review_probe/E_logistics/plan.json` | `238901a23c2df8ef837f27b08cc58badc1ff5da5c66720fb9b49900ada25240b` | 1155 |
| `Temp/m5_03_review_probe/E_logistics/planner_trace.json` | `da3cc818b0285489420f9773258922de4ca439fc201413d381f8731a3f709e99` | 4614 |
| `Temp/m5_03_review_probe/E_logistics/run/events.json` | `ef8c73e8c2b57153a17dc98a068b88e74a5efb5073bcb6d0e7d984932949adec` | 2593 |
| `Temp/m5_03_review_probe/E_logistics/run/report.json` | `795f93e862e0de911d7c7e919e4f22867534f1eee6d5423651fccf6eb96d82c1` | 10846 |
| `Temp/m5_03_review_probe/E_logistics/run/report.md` | `7839711354c52eb95d4defa757ead3cff0136f572128b83fcd96b510c8cc7271` | 2777 |
| `Temp/m5_03_review_probe/faults/anchor_blindspot_repro.json` | `0019c482877c8162b825c3189391cf36797ab0bd455c4c26b9d5e5f1a3d82ccd` | 1578 |
| `Temp/m5_03_review_probe/faults/attempt_counter_repro.json` | `793cc57322c931cbe41bf9b1620bc524efc72a02acf3083046026fb06e47ebc8` | 1049 |
| `Temp/m5_03_review_probe/faults/fault_injection_kb.json` | `cb074a6ccd69c41ef336425c335a5321c742a85be51dec2e018a56630ec9cfae` | 1328 |
| `Temp/m5_03_review_probe/faults/fault_injection_results.json` | `c9dec54b8e15f365fc9edcde06681a83120c5e1100d3b208703bcbadc57d3557` | 528 |
| `Temp/m5_03_review_probe/faults/fault_injection_results_2.json` | `e5dff8988c8161b5eccbd8c51d39361ba740c2e6fdbe9be721d2061d4983d592` | 2500 |
| `Temp/m5_03_review_probe/probe_summary.json` | `818dbb95934ebdb7f633100d32f7a088676e94b9a5cbe598ded1874301ce7803` | 2980 |
| `Temp/m5_03_runs/20261205T054306Z_2018_6_5155df1d/planner_trace.json` | `fb639690921d61428552de8bf23b8c2e04e8c941472f09c5a1b62b7aa05ea832` | 5995 |
| `Temp/m5_03_runs/20261205T054306Z_2018_6_5155df1d/run/report.json` | `c0cd35a9e6473380249e6d96ee2437b4819a0c83ca5863267ecc20785ff2b65a` | 2744 |
| `Temp/m5_03_runs/20261205T054318Z_2018_6_7_9e030ea0/run/report.json` | `89757f22da86df4efa66c69b0a7dc1574c9bb0bad3eca6d644148743d91652a7` | 21412 |
| `Temp/m5_03_runs/20261205T055045Z_2018_6_5155df1d/planner_trace.json` | `831d507f5daea4b0b26e3db273cfc7e9712865e11bf5a9d08ed9e22b7c7c466e` | 5808 |
| `Temp/m5_03_runs/20261205T055045Z_2018_6_5155df1d/run/report.json` | `5b79972e958805df0b3b0884c7354fbe5857efc515d160f9260fa1d21f243826` | 2744 |
| `Temp/m5_03_runs/20261205T055059Z_2018_6_7_9e030ea0/run/report.json` | `e89942717ee9b4975fdc3c1b72b634e0c42b9bd1e9e6a49ee4d85326b70e2d9f` | 21412 |
| `Temp/m5_03_runs/final_L04/plan.json` | `b634b56c90c21f4112c60ab60ac1e8df8226f203507c426c02a2cbc4d9f3edb3` | 1465 |
| `Temp/m5_03_runs/final_L04/planner_trace.json` | `63aa2ae3c454131f66c941df85350c91f251a6f13434d468ef662794288ff5d3` | 5183 |
| `Temp/m5_03_runs/final_L05/plan.json` | `a086e61215edc6c6bb822f50f9ddeae1b9ce80068d10f5993ad8b17f417cf446` | 1058 |
| `Temp/m5_03_runs/final_L05/planner_trace.json` | `ceb764c7babbc0ceefe3ad39df4fa4b1777902c79ba694751242958d366d01d0` | 4434 |
| `Temp/m5_03_runs/turn3_current_source/DEV-L-05_report_from_plan/execution_only_record.json` | `d50ba46b7c64c509adc275bcb3e762b99ec2f0be6731d8999864f9ce4de6ed97` | 380 |
| `Temp/m5_03_runs/turn3_current_source/DEV-L-05_report_from_plan/report.json` | `1e4a52e7471f3db35f65a5063e7faa025c3a2cfc46af87a16f347694aef4a66d` | 10825 |
| `Temp/m5_03_runs/turn3_current_source/DEV-M-01_exec/plan.json` | `76389bd408df0cd73f87a31a2c35fb1a4235bd12d1cd2d0a30a1015bbfe9f9cc` | 867 |
| `Temp/m5_03_runs/turn3_current_source/DEV-M-01_exec/planner_trace.json` | `22592c3c6adf216945eec7a10278be9124b19a73912251306dc7aabe9f729589` | 6152 |
| `Temp/m5_03_runs/turn3_current_source/DEV-M-01_exec/run/report.json` | `c2dbf0a96f45b20ea823d741104f7e4d0d98d60abdf1812c22f4e9c6ebd2865b` | 2690 |
| `Temp/m5_03_runs/turn3_current_source/DEV-M-02_exec/plan.json` | `a652da23f2f782744bc9923a3f4a4c210351c3d00a98805a149febfcb5179bdf` | 862 |
| `Temp/m5_03_runs/turn3_current_source/DEV-M-02_exec/planner_trace.json` | `e881fa1db8cd75eea19bbfe255db22f185527c3b93e79ba31fa7316dc9db823f` | 5948 |
| `Temp/m5_03_runs/turn3_current_source/DEV-M-02_exec/run/report.json` | `6c095c8c9336a1ee6b4f322633b9992424c2dae23cae315a52a1675f98077ef7` | 21354 |
| `Temp/m5_03_work/dev_batch/dev_batch_ledger.json` | `c5cbfc1f1f59f93eda036515b83074e8c28b030f8d51e420724dea1f4109e055` | 9454 |
| `Temp/m5_03_work/dev_batch/dev_retry_ledger.json` | `b4e67e870234569fb973a27749d0591e7cd068307b12fb89bab14feeeb02631e` | 3560 |
| `Temp/m5_03r2_anchor_repro.py` | `c2facc30d1f9a14fa1c75a500e4814537a4354893c1a6d9ffe6e74c843139d75` | 3663 |
| `Temp/m5_03r2_counter.py` | `a1d2f10fdcb2b6047e350c14d6b9aac4639aa4853f38cc2863b4c3540c5861c0` | 4345 |
| `Temp/m5_03r2_logistics_probe.py` | `7e6be6dca3e8df94f1cdfa9c97dae23d33ea9efe853afe3d4cd13b6af0a34923` | 955 |
| `agent/commerce/__init__.py` | `d33bf8e1777a76dd379bdb4fc98304a2f10521f951ba419c489e0e682fe6499f` | 349 |
| `agent/commerce/planner.py` | `6a21c385e63f545bda1251385d815a650df2e02ae77dc5ceedcaa5ab0add9922` | 22816 |
| `agent/commerce/schemas.py` | `883c44ef5586ef4c2438849350d7b8b4aa76e92fc17f25479a890fa592768022` | 4959 |
| `agent/llm.py` | `6cc9523cb883f7a5abafb10a0dbf12d72ffd77ec27cf727066ae5108187303fa` | 823 |
| `api/server.py` | `7e2167aaa6f32f3620b5780750339a1e23472e1712cf05139f6c8bcc79da6a3b` | 10025 |
| `config/contracts/commerce_m5/query_plan.contract.json` | `24bd0c91f3a64fb9acbf669d1935340237882d38ba2635714861f11699709041` | 9002 |
| `docs/implementation/M5-03/execution_report.json` | `1bba06dd8c76a2f962f909c3adec13e72f3b5d70f1047ed9cac0b6dabefc7acc` | 49422 |
| `docs/implementation/M5-03/execution_report.md` | `39cefb38d3d83d809cad7c43c2c348261ba3eaec4942a70864dfadad02da42ed` | 6580 |
| `docs/implementation/M5-03/protocol_assessment.json` | `0b73e652c3b08791e0cee889a213f56db623db98bc3bfc359d5cf732ba0db0ce` | 7511 |
| `docs/implementation/M5-03/protocol_assessment.md` | `b29fb6afc5aa88e992a7b068a04d8c361f0ba0e5d6936943709eef3ca405748f` | 4738 |
| `docs/implementation/M5-03/publication_scan.json` | `0530a4d4cc7b6c1a817a8a1e1c1cf3711f447a88b027ca7810bec92cffc59dd6` | 590 |
| `docs/implementation/M5-03/security_scan.json` | `c2531d1b1e396a1f6ca87a79c625d6a28dd6c913aee24659f1c3d4a14e05e995` | 200 |
| `docs/implementation/M5-03/tools/gen_report_v1.py` | `604bafd00f29d8f53397f8d86eb5905e5a9ac9b343409d243c5bf99df4ce882f` | 27668 |
| `docs/implementation/reviews/history/M5-03_review_1.json` | `aaec7fbf97de1bbe69ec6f3f6073fea81efd2f102febc3d4c2884d0d68925d14` | 53235 |
| `docs/implementation/reviews/history/M5-03_review_1.md` | `2ebaaf655a1e6daeca5af6a6c182f75cf516844945f4c4601ed7ae03784b063b` | 40488 |
| `evaluation/commerce/cases/development/cases.json` | `734546961765a714596030cddf893f72d0ea4f956ec41366bcd12511af889d51` | 15760 |
| `knowledge/generated/commerce_m5/kb_manifest.json` | `6fc93719e881b5d137a0ecf840ad28d2fd0afd3cb72c51e505914312bad50ab7` | 39266 |
| `prompt/commerce/planner_system.md` | `3dc0aa1ac9607b75521341374c9ab6027c25fcfee632b2e4db4a2ce5095fb8f3` | 3417 |
| `prompt/prompts.yml` | `bcb312815256ad4381336efd0fc96756ac0edcfd8ab5eb0f35f06a25044d5e97` | 8208 |
| `scripts/smoke/commerce_question.py` | `be380cb17956cdea1772eb4033c5a4afb69f3fa7ae659a07a7504fce2e39183b` | 4634 |
| `services/commerce_contracts.py` | `832f7103a9ed0d1f492fd2e95692582c94f88fdbbfbc1e264d5b15fc64edf583` | 17978 |
| `services/commerce_facade.py` | `1257ccbacd39f3c61199eeecd92477d55f600c3958620eb3422b76324a5614a8` | 28622 |
| `services/commerce_knowledge.py` | `58a8c674bdd289192067f47e9720246258ad9d28ea1300e2ec00dbeae3351143` | 8894 |
| `services/commerce_model.py` | `9a1d004bad5f98f734c6ad3f215729630e00cf2ab8ab1be6e9a7c91dae3351e0` | 8341 |
| `services/m4_llm_client.py` | `f259eb13335950bb291758a257d65ed312abdd8d092d4e414d006eabf14e4b51` | 15101 |
| `services/monthly_analysis.py` | `a54b93a6b4dc27228304f46195736be58e291d125b7e8af30e32ce54c2d143a2` | 17649 |
| `tests/commerce/test_facade_contracts.py` | `a637203294edb554fb3e1d6d18e516ea434df4fd3775761dda8060a8a64df861` | 24010 |
| `tests/commerce/test_planner_flow.py` | `9ef59941f6e6e2c335a360f1e4b0a4f38235c304f012c89a532d91344834a29d` | 13245 |
| `tests/commerce/test_planner_schemas.py` | `f2b7c274c319e5a11e815a9d75f26f149dc3e0328942aba2ee31bfe7e0442a08` | 2584 |
| `tools/db_tools.py` | `d43ca746398286c1616a0d8bc945fa4b078c6041f6abcb93758b88a81ebdcf75` | 14004 |
| `tools/ragflow_tools.py` | `b68b113e8657e26d0f2105a12cba40d41a8e5f02b625dd55069604b455b824c4` | 7276 |

未绑定：M5_checklist.md / HANDOFF.md / runtime/m5_status.json 等 root 动态 ledger；本轮与作者的状态回执；KB release current.json、gate.json（未来可变的 current pointer）。

## 明细（details）

- **fingerprint_generation**：`"fingerprints 由 Temp/m5_03_gen_review.py 逐条 Path.read_bytes()→hashlib.sha256() 自动生成并写入，未手抄工具输出、未使用省略号；bytes/说明置于 fingerprint_details 与 details，不以语义标签代替路径。"`
- **fingerprint_exclusions**：`"未绑定：M5_checklist.md、HANDOFF.md、runtime/m5_status.json 等 root 动态 ledger/checklist；docs/implementation/runtime/M5-03_flash_review_dispatch.json 与 M5-02_fresh_pro_dispatch.json 等本轮/作者状态回执（会变更）；knowledge/generated/commerce_m5/release/current.json 与 gate.json（未来可变的 current pointer，仅在 checks 中以观测值记录 kb_version/data_version/gate 状态）。"`
- **artifact_index_audit**：`{"entries": 105, "verified_ok": 105, "missing": 0, "mismatch": 0, "method": "逐条读取 artifact_index[*].path，Path.read_bytes()→sha256 实算，与内嵌 sha256/bytes 比对。"}`
- **nested_retry_audit**：`{"traces_scanned": 43, "sum_model_attempts": 76, "sum_real_http_attempt_records": 76, "sum_request_count": 76, "mismatched_traces": 0, "max_http_attempts_per_invocation": 2, "outer_budget": "services/commerce_model.py MAX_MODEL_ATTEMPTS=2（draft + 至多一轮 repair/retry）", "inner_budget": "每次 chat_completion(..., max_attempts=1) → 传输层 1 次 HTTP；计数在发送前 +1"}`
- **author_run_ledger_audit**：`{"author_traces": 39, "author_sum_model_attempts": 69, "author_sum_llm_responses": 56, "report_generation_time_scope": {"traces": 36, "model_attempts": 64, "llm_responses": 51}, "turn3_delta": {"traces": 3, "model_attempts": 5, "llm_responses": 5}, "note": "报告 aggregate 的 64/51 为生成时点 36 份 trace 的口径；turn3 三跑在其后新增 5/5；两者不矛盾。"}`
- **source_generation_evidence**：`{"planner_py_last_modified_utc": "2026-12-05T06:03:45Z", "bound_pre_freeze_executed_outputs_utc": ["2026-12-05T05:43:06Z", "2026-12-05T05:43:18Z", "2026-12-05T05:50:45Z", "2026-12-05T05:50:59Z"], "prompt_digest_total_chars_same_question": {"05:44:09Z": 4636, "05:51:34Z": 4771, "06:02:38Z": 4771, "final_L04(frozen C)": 4818}, "current_source_executed_outputs_present_but_unbound": ["Temp/m5_03_runs/turn3_current_source/DEV-M-01_exec/run/report.json", "Temp/m5_03_runs/turn3_current_source/DEV-M-02_exec/run/report.json"]}`
- **independent_probes**：`{"dir": "Temp/m5_03_review_probe/", "A_valid_overview": {"question": "2018年6月的营业概览：营收、订单数、客单价分别是多少？", "status": "ready", "executed": true, "report_status": "complete_verified", "revenue_2018_06": "856077.86"}, "B_valid_compare": {"question": "比较2018年6月与7月的商品金额和环比变化", "status": "ready", "executed": true, "report_status": "complete_verified", "revenue_2018_06": "856077.86", "revenue_2018_07": "867953.46"}, "C_missing_param": {"question": "2018年7月的订单差评率是多少？", "status": "clarify", "clarification_code": "MISSING_COMPARE_GROUP", "executed": false}, "D_out_of_scope": {"question": "2026年3月的利润率是多少？", "status": "unsupported", "executed": false}, "note": "全部为真实模型调用（model_attempts≥1、llm_responses≥1）；输出仅写入自有 Temp，未覆写任何已冻成果。"}`
- **protected_baseline_audit**：`{"root_snapshot_entries": 64, "verified_ok": 64, "bad": 0, "note": "docs/implementation/runtime/M4_pre_dispatch_protected_hashes.json 为 root 动态台账，仅作对账不作 fingerprint 绑定。"}`
- **credential_scan**：`{"secret_forms": 12, "files_scanned": 111, "files_with_hits": 0}`
- **reasoning_content_scan**：`{"traces": 43, "reasoning_content_hits": 0, "think_tag_hits": 0, "public_metadata_only": ["finish_reason", "usage", "reasoning_tokens", "model_returned", "response_id_present"]}`
- **non_file_digests**：`{"kb_data_version": {"value": "b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37", "source_path": "knowledge/generated/commerce_m5/kb_manifest.json", "source_pointer": "$.data_version"}, "kb_manifest_sha256": {"value": "6fc93719e881b5d137a0ecf840ad28d2fd0afd3cb72c51e505914312bad50ab7", "source_path": "knowledge/generated/commerce_m5/release/current.json", "source_pointer": "$.manifest_sha256"}, "logistics_corpus_version": {"value": "9b660bc6b0aaac22e0c532d2acc8e2077842c4d235c8469fa204d35e43f90b9f", "source_path": "Temp/m5_03_review_probe/E_logistics/run/report.json", "source_pointer": "$.data_versions.corpus_version", "note": "报告内的数据版本号（非文件哈希）；作者 turn3 物流报告同值"}, "logistics_index_version": {"value": "b80e9cc017a539b45734acf30163d13e4d8b812d4ec2e9da2fdb76eda8341cbe", "source_path": "Temp/m5_03_review_probe/E_logistics/run/report.json", "source_pointer": "$.data_versions.index_version", "note": "报告内的索引版本号（非文件哈希）；作者 turn3 物流报告同值"}}`
- **stage_scope_note**：`"Graph/Web（04/05/06）与正式 40 题验收（07）不在本阶段范围；本 review 不对未实现面作任何通过声明。"`
- **round2_logistics_probe**：`{"question": "对比2018年7月SP州延迟订单与准时订单的差评率", "first_result": {"cli_exit_code": 0, "elapsed_s": 8.9, "status": "ready", "retried": false, "note": "首次真实调用即成功；未手提重跑、未手填 plan"}, "model_attempts": 1, "llm_responses": 1, "real_http": {"http_status": 200, "latency_ms": 5579, "finish_reason": "stop", "usage_total_tokens": 2503, "content_chars": 587, "model": "glm-5.3-flash", "model_source": "env files LLM_QWEN_MAX", "base_url_source": "env files OPENAI_BASE_URL", "inner_max_attempts": 1}, "valid_plan": {"plan_id": "qp_e10888d06222", "chain": "logistics_bad_review", "intent": "logistics_late_vs_on_time_bad_review", "status": "ready", "params": {"months": ["2018-07"], "states": ["SP"], "compare": {"group_a": {"logistics": "late"}, "group_b": {"logistics": "on_time"}}, "needs_reviews": true, "metrics_logistics": ["bad_review_rate_m16_d04", "rated_orders", "unrated_orders", "late_orders_full", "on_time_orders_full", "coverage_indexed_over_total"]}, "gate": "00 契约闸通过（plans_contract_valid=1）"}, "sql_rag": {"kb_retrievals": 1, "kb_failures": 0, "kb_version": "commerce-m5-kb-v1", "kb_entries_n": 3, "executed_sql_conditions": ["o.purchase_ym = '2018-07'", "o.customer_state IN ('SP')"], "sql_ref_sha256_matches_text": true, "event_chain": ["task_created", "sql_ok(cohort_empty=false)", "retrieve_ok(returned=8)", "validate_ok", "report_ok"]}, "report_status": "complete_verified", "report_numbers": {"late": {"rate": "0.4742", "numerator": 46, "denominator": 97, "unrated": 3}, "on_time": {"rate": "0.0801", "numerator": 208, "denominator": 2597, "unrated": 15}, "delta_percentage_points": 39.4134, "late_orders_full": 100, "on_time_orders_full": 2612, "denominator_reconciliation": "97+3=100=late_orders_full；2597+15=2612=on_time_orders_full"}, "pt_citations": {"count": 8, "distinct_review_key": 8, "distinct_order_id": 8, "fields_complete": true, "text_pt_nonempty": true, "text_pt_len_range": "27-110", "dataset_id": "162c16d3d4de4b49b5b2ac6491170773"}, "versions": {"corpus_version": "9b660bc6b0aaac22e0c532d2acc8e2077842c4d235c8469fa204d35e43f90b9f", "index_version": "b80e9cc017a539b45734acf30163d13e4d8b812d4ec2e9da2fdb76eda8341cbe", "kb_version": null, "d6_data_version": null}, "coverage": {"candidates_total_incl_empty_text": 2703, "indexed_candidates": 18, "coverage_ratio_raw": "0.006659267480577136514983351831", "loaded_sanitized_nonempty": 18, "full_source_nonempty_count": null}, "outdir": "Temp/m5_03_review_probe/E_logistics"}`
- **attempt_counter_semantics**：`{"answer": "实例累计（instance-level cumulative），非 invocation 本地", "R1_same_model_instance": {"http_posts_call1": 1, "http_posts_call2": 1, "attempt_counter_after_call1": 1, "attempt_counter_after_call2": 2, "returned_attempt_count_call2": 2, "calls_recorded_call2": 1}, "R2_same_planner_instance": {"call1_model_attempts": 1, "call2_model_attempts": 2, "call2_real_model_calls": 1, "call2_llm_responses": 1, "call2_drafts_parsed": 1, "call2_plans_contract_valid": 1}, "R3_fresh_planner": {"model_attempts": 1}, "repo_instantiation_sites": ["agent/commerce/planner.py:346（惰性建 model，同一 planner 复用）", "scripts/smoke/commerce_question.py:71（每进程新建 planner，每进程一问句）", "tests/commerce/test_planner_flow.py:98（单测）"], "budget_impact": "无：单次真实 HTTP 上限由 for round_no in (1, 2) 硬边界决定，不随累计值变化", "severity_call": "仅未用复用模式风险（N7），非必须修；M5-05 若常驻实例须每次请求新建 planner 或复位计数"}`
- **anchor_blindspot**：`{"root_cause": "Python re 的 \\b 以 Unicode 词字符为界；中日韩字符属词字符，故 ASCII 码紧邻中文时无词边界 → 整段漏检", "affected_patterns": ["_UF_RE", "_CAT_RE", "_DATE_ISO_RE", "_MONTH_ISO_RE"], "measured": {"\\bSP\\b vs 'SP州'": false, "\\bSP\\b vs 'SP 州'": true, "\\bSP\\b vs '(SP)'": true, "\\bSP\\b vs '州SP'": false, "category 'watches_gifts品类'": false, "dates '统计2018-07-01至2018-07-31的差评率'": []}, "decisive_repro": [{"case": "无空格 SP州 + 模型 states=[RJ]", "status": "ready", "plan_states": ["RJ"], "violations": []}, {"case": "带空格 SP 州 + 模型 states=[RJ]", "status": "clarify", "violations": ["用户明示州 ['SP'] 未被计划 states ['RJ'] 如实承接"]}, {"case": "无空格 SP州 + 模型省略 states", "status": "ready", "plan_states": null, "violations": []}, {"case": "无空格 watches_gifts品类 + 模型 categories=[health_beauty]", "status": "ready", "plan_categories": ["health_beauty"], "violations": []}], "no_other_layer_catches": ["00 闸仅校验 states 格式 ^[A-Z]{2}$（services/commerce_contracts.py:168）", "02 facade 直接把 plan.params.states 当 customer_state 过滤条件消费（services/commerce_facade.py:342）"], "observed_wrong_output_in_real_runs": "0（本轮真实物流运行的 states=SP 正确；正确性来自模型当次表现，非保护层）"}`
- **round2_discipline**：`{"monthly_chain": "未重跑（按 root 指令复用轮次 1 的 A/B/C/D 证据与 63 项指纹，按 SHA 复核，未重算模型、未重跑 Doris/ETL）", "production_changes": "0（agent/commerce/*、services/*、prompt/*、scripts/*、tests/* 指纹与轮次 1 逐字节一致）", "author_evidence_untouched": true, "history_preserved": "轮次 1 review 原字节归档为 history/M5-03_review_1.json/.md；轮次 1 的 B1/6 非阻断/18 检查原样继承；历史失败 invocation 未删除或改写"}`

## 指纹自检

- `{"fingerprints_total": 76, "checked": 76, "non_file_digests_verified": {"kb_data_version": true, "kb_manifest_sha256": true, "logistics_corpus_version": true, "logistics_index_version": true}, "bad_length_or_charset": [], "value_mismatch": [], "md_rows_checked": 76, "md_row_mismatch": [], "md_sha_tokens": 79, "md_sha_tokens_not_in_fingerprints": [], "status": "pass"}`

---

放行与结束由 root 决定；本审批者不修改生产/输入/配置/服务/权限/KB/global，不派 Agent，不自动进入下一阶段。
