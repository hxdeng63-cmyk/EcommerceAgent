# M5-02-review-2 — M5-02 双业务适配层（facade） 独立审批（第 2 轮，CLOSED2）

- **verdict：`changes_requested`**
- 依据：合并两轮共 5 项真实阻断：review-1 的 B1（报告把源码变更前的旧产物重标为『18 源码/当前源码』产物，零月/低n/多类三例在当前绑定源码下不可复现）、B2（权威报告与同源 MD 的当前拒绝语义仍写着已撤销的 monthly_metrics_subset=METRICS_SUBSET_UNSUPPORTED）；本轮新增 B3（02 入口校验未执行 00 契约 schema 一致性，12 类标准 schema 必拒输入被接受/透传/静默替换/截断/丢弃）、B4（F1 成立：物流链 window 与 compare 内 score_band 被接受并写入 plan.json 但从未进入 SQL，报告范围误导）、B5（question_raw 非字符串 → TypeError 逃逸入口校验，崩溃而非结构化拒绝）。
- 审批者：hub-12-mx9wpmhr / session-753c6e6c-8d4d-467a-875d-3653d5733228 / flash / MiniMax-M3.1-Flash / yijing（回执：docs/implementation/runtime/M5-02_flash_review_dispatch.json）
- 作者（被审）：hub-2-mx8hm9eq / session-da2c37a1-8b36-4e57-91d3-f82b45f0edfc / pro（回执：docs/implementation/runtime/M4-03_pro_dispatch.json；closed turn=19）
- 被审产物：`docs/implementation/M5-02/execution_report.json`（sha256 `ed32aa48588de0b101aecbc3aad4cb58e2869d12c9c02218985146c592095be3`，report_version=3）
- 前轮 review 归档：review-1 原字节已归档（逐字节一致）至 docs/implementation/reviews/history/M5-02_review_1.json 与 .md；本轮 review-2 为独立文件，未覆写 review-1 任何字节。
- 门禁：review-1 无论何 verdict 都不自动过门禁；本轮为合并结论，放行由 root 决定。

## 1. 阻断项（必须修复后重报；B1/B2 来自 review-1 并保留）

### B1（blocking）报告把源码变更前生成的旧产物重标为「18 源码 / 当前源码」产物；且该批边界证据在当前绑定源码下不可复现（零月/低n/多类三例）

**复现**

- 当前绑定源码（services/commerce_facade.py sha 7b872913…、services/commerce_contracts.py sha e12d71a8…）下重跑作者原 plan 文件（只读）：
- python -X utf8 scripts/smoke/commerce_plan_query.py --plan "C:\Users\Administrator\AppData\Local\Temp\m5_02_runs\L2_zero_2016_11.plan.json" --out <隔离目录>  → exit=0, {"status":"unsupported"}, rejected_reason=PARAM_OUT_OF_WHITELIST，目录内无 report.json
- 同上 L3_lown_2016_09.plan.json / L4_multicat_full.plan.json → 均 unsupported/PARAM_OUT_OF_WHITELIST、无 report.json
- 而报告 execution_report.json 绑定 Temp/m5_02_runs/official_20261204T200856Z/L2|L3|L4 的 report.json（sha 5009e6f8…/eccf60a4…/c3f2756c…）并宣称 status=partial_with_limitations / complete_verified

**证据**

- 来源证明（字节级）：被绑定的 L2/L3 report.json 的 limitations 含「未申请评论证据（needs_reviews=false）；物流链无引用不出完整已核」——该串仅存在于 superseded/turn17/commerce_facade.turn17.py；superseded/turn19/commerce_facade.turn18.py（R2 恢复后）与 services/commerce_facade.py（当前）均含新串「needs_reviews=true 但未取得评论证据——不标完整已核」且不含旧串。
- 输入证明：被绑定的 L2/L3/L4 计划本身带 needs_reviews=false，而 R2 恢复后的源码对 false/缺失一律 NEEDS_REVIEWS_REQUIRED 拒绝（本人 C1/C2 实测 + 作者 false_reviews.plan.json 实测同拒）。
- 时间线证明：被绑定产物 generated_at_utc = 2026-12-04T20:10:14Z / 20:10:15Z / 20:10:38Z；root 要求做 R2 修正的任务书 docs/implementation/runtime/m5_requests/M5-02_root_contract_parity_followup.json 生成于 2026-12-04T20:13:15Z（本地 04:13:15）——产物早于要求约 3 分钟，不可能出自「R2 恢复后」源码。
- 规范依据：同一任务书原文要求「其他未变真实边界核SHA/兼容后可复用但标清原运行源版本，不把17旧结果虚称18新跑」；而报告 real_runs.run_versions.turn18_runs 写「官方目录 official_20261204T200856Z（18 源码 R2 恢复后产物，原字节保留）」、current_runs 写「其余物流边界未变按 SHA 复用 18 目录产物（L1/L2/L3/L4 + 负例）」，与该要求相反。
- 补充：报告绑定的 M1_monthly_compare（sha 44b2be4d…，20:10:17Z）同样无 alias 分列字段（requested_metrics_aliases=None），属 alias 修复前产物；而真正的当前源码产物 official2_20261204T202140Z/M1a_compare_alias/report.json（20:21:59Z，含 alias 三列）只以目录名出现在 pinned_byte_identity，未入 artifact_index。

**影响范围**：报告所审的物流边界证据（零月/低n/多类）实为 R2 修正前源码的产物，当前源码对同样输入产出显式拒绝；报告与 MD 对来源的陈述不实，等于把旧数据静默重标为新调用。若按现状放行，M5-03/后续阶段会继承一份来源陈述错误、且关键边界无法用绑定源码复现的证据链。

**最小修复**

- 用当前源码重跑 L2/L3/L4（计划改为 R2 合法的 needs_reviews=true，口径不变）到新的隔离目录，并把新 report.json 的 path/sha256/bytes 写入 artifact_index（本人隔离实跑已给出预期数值：零月=partial(NULL/NULL/NULL，4 局限)、低n=partial(1.0000/NULL/NULL，4 局限，exploratory)、多类=complete_verified(0.6148/0.0843/53.0467，3 局限，候选 14113/已索引 110)）
- 把 official_20261204T200856Z 的产物在报告中标清为「turn17 期（R2 修正前）历史字节」，与当前源码证据分列，并按 old→new 索引记入 superseded/superseded_index.json（保留原字节，不覆写）
- run_versions.current_runs 只保留确由当前源码产出的条目（official2_20261204T202140Z/M1a_compare_alias 等），并把该目录产物按 path/sha256/bytes 入 artifact_index
- 补绑证明 R2 修复生效的当前源码证据（official_20261204T200856Z/NEG_false_reviews/decision.json 或新的等价重跑）
- 数字本身无需改动：本人独立 SQL + 已批 M4-05 同口径 oracle 已逐项复现同一批数值

> L1（SP×2018-07，needs_reviews=true）可复现（本人用作者原 L1 plan 重跑得 complete_verified / 0.4742 / 0.0801 / 39.4134 / 3 局限 / 8 引用），无需重跑；仅 L2/L3/L4 与来源标注需退修。

### B2（blocking）权威报告（JSON + 同源 MD）的当前拒绝语义仍写着已撤销的旧说法：monthly_metrics_subset=METRICS_SUBSET_UNSUPPORTED，与 v3 实际行为（合法 alias 子集放行）矛盾

**复现**

- 读 docs/implementation/M5-02/execution_report.json → strict_rejections_implemented.monthly_metrics_subset == "METRICS_SUBSET_UNSUPPORTED（键产出固定指标集，不支持子集裁剪）"
- 读 docs/implementation/M5-02/execution_report.md → 「## 显式拒绝语义（不静默忽略）」段同文渲染该条
- 对照实现：合法 alias 子集被放行并真实执行（本人 A3/A5/A6 实跑 exit=0/complete_verified），只有不在该 intent 产出集/未知 alias/内部 ID 才拒绝（B5/B6/B7 unsupported）

**证据**

- 同一 JSON 的 review2_alias_fix_v3.semantics 写明「请求集合映射后 ⊆ 该 intent 实际产出集合 → 允许；D07 固定产出全部实际 ID 作为明确上下文输出（不裁剪 SQL 结果）」，并有 review2_alias_fix_v3.revert_of_wrong_claim 撤销 v2 说法
- 但顶层 strict_rejections_implemented（current semantics 位）未同步，MD 由该 JSON 机械渲染 → 人读面同样错
- 同一 JSON 的 review2_fix.consistency_matrix.result 仍写「E4 metrics 子集」为额外收紧，而实跑 docs/implementation/M5-02/tools/consistency_check.py（exit=0）输出为 E4 两边均接受、唯一 documented_tightening 是 E3
- root 预审指令原文：此处不是「合理额外收紧」，需真实修复——代码已修复，但权威报告的当前语义表述未回收

**影响范围**：权威报告与其 MD 仍把合法 metrics_monthly 子集描述为被拒绝的路径；M5-03 的规划器/开发者若据该节构建指标映射，可能重新引入 root 已要求修复的缺口；也使本阶段报告对自身行为陈述不一致。

**最小修复**

- 仅改文案（不改代码、不需重跑）：把 strict_rejections_implemented.monthly_metrics_subset 更新为 v3 实际语义（合法 alias 子集放行；映射后超出该 intent 实际产出 → METRIC_NOT_AVAILABLE；未知 alias/内部 ID → BAD_METRICS_MONTHLY），并同步 review2_fix.consistency_matrix 中关于 E4 的陈旧表述（标注为 v2 期历史或按 v3 重述）
- 由权威 JSON 重新同源渲染 execution_report.md，并重算报告自身 sha256/bytes 后交回
- 可复跑 docs/implementation/M5-02/tools/consistency_check.py（exit=0）确认 E1/E2/E3/E4 四项与 00 一致并在报告中引用其输出

> 代码行为本身正确且已由本人实跑双向验证；此项为权威报告陈述与实现不一致，属文档层缺陷但会直接误导下一阶段，故列为阻断。

### B3（blocking）02 入口校验未执行 00 契约的 schema 一致性：12 类标准 schema 必拒的输入被 02 接受（透传/静默替换/静默截断/静默丢弃），validator 自行改写后称合法

**复现**

- 审批者自写探针（不引用 C 的 probe.py）：python -X utf8 Temp/m5_02_review/probe_review2.py
- 对每个变体同时调用 00 已批验证器 docs/implementation/M5-00/tools/validate_contracts.py 的 _check/check_x_if_then/check_chain_intent/check_cross_field 与 02 的 commerce_contracts.validate_query_plan
- 结果：V01 compare.group_a.score_band、V01b compare.group_c、V02 window.inclusive、V03 clarifications[0].hint、V04 clarifications code=V09…（实为 WHY_NOW）、V05 evidence_policy 常量错、V06 evidence_policy 额外键、V07 monthly needs_reviews='true'、V08 clarify params=null、V09 question_raw 576 字符、V10 顶层 debug_trace、V11 plan_id=qp_ZZZZ、V12 rejected_reason=WHY_NOT —— 共 12 例：00 全部拒绝，02 全部接受

**证据**

- 00 拒绝原因逐例为标准 schema 关键字：additionalProperties violation（V01/V01b/V02/V03/V06/V10）、const mismatch（V05）、expect boolean（V07）、expect object（V08）、maxLength（V09）、pattern fail（V11）、not in enum（V04/V12）
- 02 源码位置：services/commerce_contracts.py L104 `params = plan.get("params") or {}`（V08 折叠 null）、L107-110 仅 params 级白名单（子对象未校验）、L136-142 window 只看 start/end_exclusive（V02）、L167 monthly needs_reviews 用 `is True` 判（V07 字符串不被拒）、L192-193 compare 只取 group_a/group_b 的 logistics（V01/V01b）、L206-208 clarify 只查非空 list（V03/V04）、L212-215 unsupported 只查非 None（V12）、L217-219 输出重建：顶层未知键被丢弃（V10）、question_raw 被 [:500] 截断（V09）、evidence_policy 被替换为标准常量（V05/V06）、plan_id 原样输出（V11）、params 原样透传（V01/V02）
- 对照组 10 例证明差异非探针假阳性：K01-K07 双方均拒（MISSING_KEY_AND_MONTHS / BAD_METRICS_MONTHLY / BAD_MONTHS / BAD_STATES / BAD_COMPARE_GROUPS / FIELD_MISSING / CLARIFY_WITH_REJECT），K08（question_raw 恰 500 字符）与 K09/K10（两个 00 官方样例）双方均接受
- 与 root 要求的分界：03 可信组装器填系统字段是允许的显式步骤，但 02 作为接收完整外部 QueryPlan 的入口，必须先拒绝非法输入，不得由 validator 自行改写后宣称合法——当前 V05/V06（evidence_policy 静默替换）、V08（params 折叠）、V09（question_raw 截断）、V10（顶层字段静默丢弃）正是 validator 自行改写

**影响范围**：02 入口对『形状/类型/枚举/常量/模式』层完全不设防：非法计划被判定为 ready 并真实执行（物流链、12 catalog 键均如此），plan.json 与 plan_fingerprint 面携带未定义字段；下游（M5-03 规划器/M5-04 Graph/M5-05 API）若以 02 的『合法』为前提，会把非法输入当成合法语义继续消费（例如按计划里的窗口/评分带推断范围）。这属于 00 契约明文要求必须拒绝的输入，不能以『没有 SQL 注入』或『合理额外收紧』为由放行。

**最小修复**

- 在 services/commerce_contracts.py 的 validate_query_plan() 最前面（L87 之前）插入一道 schema 一致性闸：只读加载 config/contracts/commerce_m5/query_plan.contract.json，按 00 已批验证器同语义实现 type/required/properties/additionalProperties:false/enum/const/pattern/maxLength/minItems/maxItems/items；任一违例抛 CommerceRefused("SCHEMA_CONFORMANCE", "<json-path>: <reason>")，使 commerce_facade.py L137 现有 except 分支直接产出结构化 unsupported（无需改动调用面）
- 该闸必须覆盖本轮 12 例与 X1：顶层 additionalProperties:false（V10）、plan_id pattern（V11）、question_raw type+maxLength（V09/X1：超长与非字符串一律拒绝，不得截断）、params type object（V08：不得 or {} 折叠）、rejected_reason enum（V12）、clarifications 逐项 enum/additionalProperties/message maxLength（V03/V04）、compare 及 group_a/group_b additionalProperties（V01/V01b）、window additionalProperties（V02）、evidence_policy const/additionalProperties（V05/V06）、needs_reviews type boolean（V07）
- 不要在 validate_query_plan 内改写输入来使其合法：evidence_policy/plan_id 等系统字段如需由 03 填充，走独立显式装配入口（例如新增 assemble_ready_plan(...) 或 trusted_assembly 分支），装配后再过同一道 schema 闸；validation 函数不得静默丢弃未知字段
- 不改 00 原件（config/contracts/commerce_m5/query_plan.contract.json sha 24bd0c91…）与 00 验证器；在 02 自有测试文件 tests/commerce/test_facade_contracts.py 增补 12 例负例（每例断言 02 拒绝且与 00 验证器判定一致），不修改既有 expected 以放行
- 保留本轮已核的正确行为：业务规则层（键↔intent、跨链 intent、needs_reviews R2、别名映射、月份/州/品类/组/窗口序）已严格，schema 闸只补形状/类型层，不得回退这些规则

> 本项与 root 并行 pro C 的审计结论一致，但 oracle 换成 00 已批验证器（docs/implementation/M5-00/tools/validate_contracts.py sha 82ef8c2f…）并加了 10 例对照校准；C 自建 mini-validator 的结论可作为旁证。

### B4（blocking）F1 成立：物流链的 window（00 合约允许字段）与 compare 内 score_band 被接受、写入 plan.json，但从未进入 SQL——用户条件被静默丢弃，报告范围因此误导

**复现**

- python -X utf8 Temp/m5_02_review/probe_f1.py（纯函数，无 SQL/RAG）
- 物流 ready + params.window={start:2018-01-01,end_exclusive:2018-08-01} → validate_query_plan 接受；commerce_facade.logistics_spec() 得 window_start=None/window_end=None；用真实模板渲染 m4_stats_cohort.sql 得 sql_has_purchase_ts=false（SQL 无窗口子句）；规范化 plan 仍带 params.window（run_plan 会原样落 plan.json）；报告 stats/evidence/limitations 均无 window 声明
- 物流 ready + params.compare.group_a.score_band='bad' → 02 接受且原样保留；logistics_spec() 得 spec_score_values=[]；渲染 SQL 无 score 过滤；plan.json 保留该字段

**证据**

- 源码位置：services/commerce_facade.py L327-333 logistics_spec() 只构造 {logistics, purchase_ym, customer_state, categories}，既不转发 window 也不消费 compare 内附加键；services/commerce_contracts.py L136-142 对 window 只做日期/半开校验后放行，L192-193 对 compare 只取 logistics 值
- 非能力不足：M4 公共层具备窗口能力——m4_query_filters.EvidenceFilterSpec 有 window_start/window_end 字段，m4_doris_client.render_template 支持 WINDOW_START/WINDOW_END 槽；实测把 window_start/window_end 传入同一 spec 后渲染 SQL 出现『o.purchase_ts >= \'2018-01-01 00:00:00\' AND o.purchase_ts < \'2018-08-01 00:00:00\'』半开子句（探针 Temp/m5_02_review/probe_win_cap.py）
- 报告面无披露：build_logistics_report 的 limitations 为静态三条，stats 键 late/on_time/delta/orders，evidence 键 review_citations/coverage，均无 window / score_band / 被改写内容说明；权威范围记录只有 sql_refs 中的 SQL 文本，需人工比对才能发现差异
- 对比：月度链对 states/categories/window 是显式拒绝（CHAIN_PARAM_MISMATCH，L168-170），说明『不支持的条件必须拒绝或澄清』的原则在本阶段已被承认，但物流链的 window 未按同一原则处理

**影响范围**：用户显式声明的筛选条件被系统接受、校验通过、写入计划与指纹面，却完全没有作用于统计与检索；plan.json 保留该条件会让人（含 M5-03/04/05 的消费者与审阅者）误以为报告范围已按该条件过滤，而实际 SQL 只含 is_delivered/purchase_ym/customer_state。这与任务书『不能静默丢用户条件』『无评论证据不能标完整已核』属同一类真实性问题，且发生在真实可执行的 ready 路径上。

**最小修复**

- 二选一，必须显式：A) 应用——把 plan.params.window 映射为 EvidenceFilterSpec 的 window_start/window_end（M4 公共层与 render_template 已支持，改动集中在 services/commerce_facade.py L327-333 logistics_spec()），并把 compare 内 score_band 纳入 spec.score_values 或明确拒绝；B) 拒绝——对物流链给出结构化拒绝/澄清（例如 UNSUPPORTED_FILTER_FIELD / WINDOW_UNSUPPORTED_FOR_CHAIN），不得接受后不执行
- 无论 A/B：规范化 plan 不得保留未实际执行的筛选（要么被执行、要么在入口被拒），避免 plan.json 与 SQL 口径不一致
- 报告面补『已应用筛选 vs 请求筛选』的显式记录（applied_filters / requested_filters），使范围可自证；对被拒绝的筛选在 limitations 记明原因
- 在 tests/commerce/test_facade_contracts.py 增加两条断言：(1) 物流计划带 window → 要么渲染 SQL 含 purchase_ts 半开子句，要么计划被结构化拒绝；(2) 规范化 plan 中不存在未被执行的筛选键

> 该问题独立于 B3 的 schema 形状层：即使 B3 的 schema 闸到位，window 仍是 00 合约明确允许的合法字段，必须靠『应用或拒绝』解决，不能靠 schema 收紧回避。

### B5（blocking）入口校验对非法类型未结构化拒绝：question_raw 非字符串时抛 TypeError 逃逸校验（崩溃而非先拒绝）

**复现**

- python -X utf8 Temp/m5_02_review/probe_review2.py（X1 例）
- monthly ready + question_raw=123 → 00 已批验证器拒（expect string）；02 抛 TypeError: 'int' object is not subscriptable（非 CommerceRefused）

**证据**

- 源码位置：services/commerce_contracts.py L218 `"question_raw": plan["question_raw"][:500]` 对非字符串直接切片；services/commerce_facade.py L137 只有 `except CommerceRefused`，不捕获 TypeError → resolve_capabilities 不返回结构化拒绝
- CLI 顶层 fail-closed 仍成立（写 FAILED.json、exit 6、不产 report.json），故未出现成功标记；风险在于异常类型外泄为 TypeError、入口校验语义从『先拒绝』退化为『崩溃』，且 04/05 复用该入口时可能把未处理异常暴露给调用方

**影响范围**：02 入口对类型非法输入不是拒绝而是崩溃；与 B3 同源于缺少 schema/type 闸，但故障形态不同（异常 vs 拒绝），需在实现上单独保证『任何非契约形状输入都变成结构化拒绝』。

**最小修复**

- 在 L218 取值前显式类型校验：非字符串 → CommerceRefused("BAD_QUESTION_RAW", ...)（B3 的 schema 闸若先行实现则自动覆盖）
- 在 commerce_facade.py L137 的 except 分支追加对未预期异常的统一兜底：转为结构化 refusal（fail-closed，错误只保留安全类型与路径，不外泄 traceback/对象 repr），保证入口永不以异常形态失败

> 该项可随 B3 的 schema 闸一并落地，但验收需单独断言『question_raw=123 走 decision.json（unsupported）而非 FAILED.json』。

## 2. 非阻断项

- **N1** artifact_index 键与实际路径表述不一致（Temp/… 实为 OS 临时目录；含 'security_scan.json@pre' 语义化键） — 键 'Temp/m5_02_runs/…'、'Temp/m5_00_probe/…' 的权威 path 实为 C:\Users\Administrator\AppData\Local\Temp\…；按项目根解析这些键会得到不存在的路径。另有键 'security_scan.json@pre' 属语义标签。权威 path 字段正确、sha/bytes 38/38 实算一致，故不阻断。 建议：键直接写实际绝对路径（或去掉 Temp 前缀歧义），语义标签另放说明字段。
- **N2** 证明 R2 修复生效的当前源码证据未入 artifact_index — real_runs.cases 列 NEG_false_reviews(unsupported)，但索引未绑定 official_20261204T200856Z/NEG_false_reviews/decision.json（该文件存在于 R2 修复后）。行为正确（本人重跑 false_reviews.plan.json → unsupported/PARAM_OUT_OF_WHITELIST），属证据绑定缺口。 建议：随 B1 修复一并补绑该文件或新的等价重跑。
- **N3** 拒绝原因码精度：METRIC_NOT_AVAILABLE 未被映射，落为 PARAM_OUT_OF_WHITELIST — services/commerce_facade.py 的 _reject_code_of() 字典未含 'METRIC_NOT_AVAILABLE'，导致「alias 映射后超出该 intent 实际产出集」（本人 B5）等情形的原因码回落为 PARAM_OUT_OF_WHITELIST，而 00 契约 rejected_reason 枚举本身含 METRIC_NOT_AVAILABLE。拒绝事实无误，仅原因码不精确。 建议：补一行映射即可，不改判定逻辑。
- **N4** 月度链 report.status 恒为 complete_verified，视图覆盖/可比性标志未提升为报告级局限 — build_monthly_report() 硬编码 status='complete_verified'；D07 视图的 coverage_status（tail_coverage_unverified/sparse）与 comparable=0 只留在原始行内。实测 missing_month_2016_11_mom 的 2016-11 为 0 行、sparse_month_2016_09 为 1 单，均仍标 complete_verified。零月与 SQL 错误可区分（不崩、NULL 正确），故不阻断。 建议：按 coverage_status/comparable 映射 partial_with_limitations 或至少写入 limitations。
- **N5** Graph 复用下事件契约归属不均：物流链 sql_ok/validate_ok/report_ok 由驱动层 emit，且 FacadeContext.events 永不写入 — 步骤函数仅 emit retrieve_ok（物流链）/sql_ok+analysis_ok（月度链）；run_plan 负责其余 emit。ctx.events 列表无任何写入，事件只经 observer 回调流出。本人按节点逐个调用分步 API 验证数字与 CLI 完全一致（接口确为真实分步可用），但 M5-04 若直接调用步骤函数，需自行补 emit 才有完整事件流，存在事后补日志风险。 建议：在 M5-04 前把事件 emit 下沉到步骤函数或写明事件契约归属与 seq 规则。
- **N6** 月度图表 metric_key 粒度不足（取首列名 ym/category，而非 D07 metric_id） — 数值确为同源 BRL 且与 report 一致（已逐条核对），单位标题标注 BRL/ratio/count 不混用；仅键名未落到 m01_…/m11_… 粒度。 建议：可选改进：metric_key 改用 requested/actual metric id。
- **N7** 00 契约 plan_id 格式未在业务侧校验 — config/contracts/commerce_m5/query_plan.contract.json 要求 plan_id 匹配 ^qp_[0-9a-f]{12}$；services/commerce_contracts.py 的 validate_query_plan() 只校验字段存在，不校验模式（作者自产 qp_m1cmp0607001 等不合规值仍被接受）。不影响路由语义。 建议：补一条正则校验即可。
- **N8** 报告未覆盖月度零月/低n 边界（证据缺口，非缺陷） — 作者未跑 missing_month_2016_11_mom / sparse_month_2016_09；本人实跑 12 个 catalog 键全部 exit=0，零月不崩且 NULL 正确，报告未声称已跑，故不阻断。 建议：下轮补跑并入索引。
- **N9** C 审计的 00 侧判定使用自建 mini-validator（jsonschema 未安装），未直接使用 00 已批验证器 — C 的 audit.md 自述 00 侧为内置 mini-validator 且未复刻 x-* 交叉规则。本轮已改用 00 已批 docs/implementation/M5-00/tools/validate_contracts.py（sha 82ef8c2f…）作 oracle 复现全部 12 例并加 10 例对照，结论与 C 一致；差异仅在证据方法，不构成对 C 结论的否定。 建议：后续同类审计直接以 00 已批验证器为 oracle，减少自建实现带来的口径漂移。
- **N10** resolve_capabilities 的 clarify 自动分支存在死码：MISSING_MONTH / AMBIGUOUS_METRIC 从未被 validate_query_plan 抛出 — services/commerce_facade.py L138 列出 ('MISSING_MONTH','AMBIGUOUS_METRIC','MISSING_COMPARE_GROUP') 三个 code；实际 contracts 中只有 MISSING_COMPARE_GROUP 会被抛出（L189），另两个在 services/commerce_contracts.py 中不存在（缺月抛 MISSING_KEY_AND_MONTHS、指标歧义抛 BAD_METRICS_MONTHLY）→ 缺月/指标歧义类输入只能得到 unsupported，无法产出 00 契约枚举内的 clarify。 建议：要么让校验层对缺月/指标歧义抛契约枚举内的 code，要么把该分支改为按 code 语义明确拒绝；避免看似支持 clarify 实则不可达。
- **N11** 00 交叉规则在 02 侧为手工复刻，存在漂移面 — 00 的 x-cross-field-rules（R1/R2/R3/R4/R5b）由 00 验证器实现，02 在 commerce_contracts.py 中逐条手工重写；本轮已发现形状层未复刻（→B3），业务规则层虽一致但无共同来源，未来 00 升版时易漂移。 建议：把 00 契约与 x-规则作为只读共享来源由 02 复用（单一事实源），02 仅保留业务语义扩展。

## 3. 逐项检查表

| id | 验收点 | 方法 | 结果 | 证据 |
|---|---|---|---|---|
| C01 | 审批者/作者会话分离；身份只取 root 真实回执 | static | **pass** | runtime/M5-02_flash_review_dispatch.json（id=hub-12-mx9wpmhr, sessionId=session-753c6e6c-8d4d-467a-875d-3653d5733228, tier=flash, model=MiniMax-M3.1-Flash, provider=yijing）；作者回执 runtime/M4-03_pro_di… |
| C02 | 执行报告当前字节 = root 给定 SHA（必须绑本轮当前版本） | real | **pass** | 实算 docs/implementation/M5-02/execution_report.json -> ed32aa48588de0b101aecbc3aad4cb58e2869d12c9c02218985146c592095be3, bytes=23631 |
| C03 | 内层 artifact_index 每条 path/sha/bytes 逐一实算（外层报告 SHA 对不等于内层对） | real | **pass** | 38/38 条实算一致（sha256+bytes 全等），0 不一致 |
| C04 | deliverables.new_modules_v1 与 tests.commerce_files 绑定实算 | real | **pass** | 5/5 + 2/2 一致（test_knowledge_release.py=be7093ba911c021cbc547a8c5071ab9cc361887163b03aa895ca43e5dcd244f3 实算一致） |
| C05 | 外层索引（root 阶段快照）与 93 项保护基线零改动；旧字节归档完整 | real | **pass** | runtime/M5_snapshots/M5-02/review1/manifest.json 62 条：0 changed / 0 missing / 0 archive mismatch；runtime/M5_pre_dispatch_snapshot/manifest.json 93 条：0 changed / 0 missing / 0 archive mismatch |
| C06 | 生产路由不得使用冻结 cases/expected（docs/Temp/acceptance） | static | **pass** | 对 commerce_contracts.py / commerce_facade.py / commerce_reports.py / commerce_plan_query.py 做 AST 全量扫描：load_frozen_cases/run_case/run_boundaries/run_report/oracles 标识符 0 命中；字符串 'frozen' 仅出现在注释；无 ev… |
| C07 | 无任意 SQL / db_tools / root / MySQL 回退 | static | **pass** | 新 4 模块内 SELECT/INSERT/UPDATE/DELETE/execute(/cursor/connect( 命中 0（仅 sys.path.insert 与函数名）；无 tools.db_tools import |
| C08 | monthly 键↔intent 一致（只读 catalog 实映射，非仅 enum） | real | **pass** | B4 intent=month_overview + key=compare_2018_06_07 → unsupported（PARAM_OUT_OF_WHITELIST）；12 个 catalog 键逐个实跑全部 exit=0 且按各自 intent 产出 |
| C09 | monthly unknown key / 额外参数 / 非法月份 / 目录外月份 必须拒绝 | real | **pass** | B8 unknown key→unsupported；B12 额外参数→unsupported/OUT_OF_SCOPE_FIELD；B11 非法月份→unsupported；B10 目录外月份→CLI exit=6 FAILCLOSED code=MONTH_NOT_IN_CATALOG，目录内无 report.json（无成功标记） |
| C10 | monthly 携带 SP/品类/window 等不支持条件必须拒绝或澄清，不得静默丢弃后仍输出带该条件标题的全量报告 | real | **pass** | B1 states=[SP]→unsupported/OUT_OF_SCOPE_FIELD；B2 categories=[health_beauty]→unsupported/OUT_OF_SCOPE_FIELD；B3 window→unsupported/OUT_OF_SCOPE_FIELD；三例均只产出 decision.json，无 report.json/图表 |
| C11 | 五 alias 映射真实（对照 D07 注册表 + METRIC_BY_INTENT） | static | **pass** | ALIAS_TO_METRIC_ID 五项逐一核对 knowledge/generated/d07/d07_metrics_registry.json：revenue_month→m01_monthly_goods_revenue_delivered_brl(BRL)、orders_month→m02_valid_delivered_orders(count)、aov_month→m04_a… |
| C12 | 00 monthly_compare 原样例必须原样通过并真实执行（不得去掉 metrics 字段才成功） | real | **pass** | A1 = config/contracts/commerce_m5/examples/query_plan.monthly_compare.example.json 的逐字节副本（sha 9c8180969b41d0b7dbad941fc020de0c1851972e2eeb211bace85aa5b67f7721）→ exit=0, status=complete_verified；201… |
| C13 | 合法 metrics_monthly 子集放行；不支持指标/未知 alias/内部 metric ID 拒绝 | real | **pass** | A3(metrics=[revenue_month])、A5(month_overview + [revenue_month,orders_month,aov_month])、A6(category_top + [category_share]) 全部 exit=0/complete_verified；B5(alias 不在该 intent 产出集)→unsupported；B6(未知 al… |
| C14 | 物流 ready 的 needs_reviews=false / missing 必须与 00 R2/N9 同拒 | real | **pass** | C1(needs_reviews=false)→unsupported/PARAM_OUT_OF_WHITELIST；C2(缺失)→unsupported/PARAM_OUT_OF_WHITELIST；作者原 false_reviews.plan.json 在当前源码同拒 |
| C15 | 两链真实跑：月度与物流；零月/低n/组合/多类边界；原 M4 代码与 93 基线不变 | real | **pass** | 我的隔离目录真实跑：C3 SP×2018-07=complete_verified(0.4742/0.0801/39.4134, 3 局限, 8 引用)；C4 零月 2016-11=partial(NULL/NULL/NULL, 4 局限)；C5 低n 2016-09=partial(1.0000/NULL/NULL, 4 局限, exploratory)；C6 多类=complete_ve… |
| C16 | 以独立源/已批同口径 oracle 核数字；不得把全状态与 delivered/M13 合格分母混比 | real | **pass** | 我自写 SQL（不经 M4 模板）独立复算：SP×2018-07 late 97/46、on_time 2597/208、late_full 100、on_time_full 2612；多类 late 1028/632、on_time 13022/1098、distinct orders 14139；全期 late 6381/3983、on_time 89443/8289、late_full… |
| C17 | 统计与 raw evidence 过滤分离；canonical 评分（非 MAX）；去重；NULL/低n；loaded 全文非空未知；真实覆盖分列 | real | **pass** | cohort_stats(m4_v_order_scope, rep_review_score_d04, is_delivered=1, late/on_time 仅 m13_eligible 内) 与 evidence_counts/candidate_keys 分函数分模板；多类 EXISTS 去重 distinct=14139=late1055+on_time13082+2 例 M13… |
| C18 | 返回真实 PT 原文/ID/hash 与 actual 候选一致 | real | **pass** | C3 的 8 条引用逐条回源核：review_key ∈ 我独立重算的实际候选全集(18)；corpus/mapping 均命中；order_id、doc_id、chunk_id 一致；text_pt 与语料 sanitized_text 逐字节相同；sha256(text)==content_sha256==records[rk].sanitized_text_sha256；PT 原文非空… |
| C19 | 源版本漂移/坏引用导致整链失败，不输出成功标记 | real | **pass** | 链路：_require_same_snapshots(d6/corpus/index) 漂移 → report.status=failed；引用审计失败 → 抛错终止、CLI 写 FAILED.json 且不产 report.json（B10 实测 exit=6，目录内仅 FAILED.json） |
| C20 | 分步接口应能支持真实 Graph 节点调用，而非事后补日志 | real | **partial** | 我按 Graph 节点方式逐个调用 resolve_capabilities→logistics_stats→logistics_candidates→logistics_retrieve→logistics_analysis→logistics_validate→build_logistics_report：全部 ok=true，产出的 late/on_time 与 CLI 黑盒完全相同（… |
| C21 | context 资源对象不进入 serializable state/report | real | **pass** | report.json/charts.json/events.json/plan.json 全部可被 json.loads 解析且无连接/凭据/SDK 对象串（正则查 mysql.connector\|MySQLConnection\|DorisClient\|RagFlow\|api_key\|password 命中 0）；StepResult.to_dict() 全部可 json.dumps |
| C22 | 图表与报告同源；单位 BRL/百分比/百分点不混 | real | **pass** | C3 图表：bar《M16 差评率（D04 订单口径，ratio）》late=0.4742/on_time=0.0801（n_denominator 97/2597），table《订单数（count…）》late=100/on_time=2612，dataset_ref 指向 report.json#stats 与 #stats.orders；A1 月度图表 value=856077.86/… |
| C23 | 验证实际模型未用（仅结构化 CLI 效果），不得说成人工金标或 NL 已通过 | static | **pass** | commerce_* 与 monthly_analysis 内无 llm/openai/chat/completion 调用；monthly_analysis 的 model_invoked 恒 False；报告 llm.not_invoked_by_design=true 且明写 '结构化入口成功 ≠ NL 准确率（NL 规划属 M5-03）' |
| C24 | 测试与最小必要回归（不全仓、不重跑 ETL） | real | **pass** | tests/commerce/test_facade_contracts.py 我实跑 26/26 OK（含 AST 无冻结入口断言）；tests/m4 我实跑 147/147 OK（16.5s，源码未变） |
| C25 | 旧字节归档与 old→new 索引；不覆写后再声称已归档 | real | **pass** | docs/implementation/M5-02/superseded/turn17\|turn19 与 superseded/superseded_index.json（sha e3526d18…）均在仓；归档字节与索引 sha 一致；我的所有复算/探针只写 Temp/m5_02_review/**，未动任何既有产物 |
| C26 | 报告所绑定的边界证据必须能在当前绑定源码下复现（否则须退修，不得静默重标旧数据为新调用） | real | **fail** | 用当前绑定源码跑作者原 plan 文件：C:\Users\Administrator\AppData\Local\Temp\m5_02_runs\L2_zero_2016_11.plan.json → exit=0, status=unsupported, rejected_reason=PARAM_OUT_OF_WHITELIST, 无 report.json；L3_lown_2016_0… |
| C27 | 报告当前拒绝语义必须与实现一致（不得残留已撤销的旧说法） | static | **fail** | execution_report.json.strict_rejections_implemented.monthly_metrics_subset = 'METRICS_SUBSET_UNSUPPORTED（键产出固定指标集，不支持子集裁剪）'，且 execution_report.md「显式拒绝语义」段同文渲染；而实现已按 v3 允许合法 alias 子集（B5/B6/B7 反向拒绝、A… |
| C28 | artifact_index 键必须是可解析的实际路径（不得用语义标签/歧义前缀代替路径） | static | **partial** | 键 'Temp/m5_02_runs/…' 与 'Temp/m5_00_probe/…' 的权威 path 实为 C:\Users\Administrator\AppData\Local\Temp\…（按项目根解析不存在）；另有键 'security_scan.json@pre' |
| C29 | 证明 R2 修复生效的当前源码证据须入 artifact_index | real | **partial** | real_runs.cases 列出 NEG_false_reviews(unsupported)，但 artifact_index 未绑定 official_20261204T200856Z/NEG_false_reviews/decision.json（该文件存在，生成于 R2 修复后） |
| C30 | 月度链零月/低n 边界证据覆盖 | real | **partial** | 作者未跑月度 missing_month_2016_11_mom / sparse_month_2016_09；我实跑：K00 2016-11 查询 0 行且不崩、NULL 正确；K01 2016-09 sparse（revenue 134.97/1 单、coverage_status=sparse、comparable=0） |
| C31 | root 并行 pro C 契约边界审计证据：独立核 SHA 并复现（不照抄） | real | **pass** | 实算四件：Temp/m5_contract_boundary_audit/audit.json=2780e458f281c40514a20605be27320c8e02b72a498ade07654118d1ac1493b3(9517B)、audit.md=79fd00361b5527c464603f71e9807f2080a50730a3d36a7e0736fc520bc0a584(616… |
| C32 | 以 00 已批验证器（docs/implementation/M5-00/tools/validate_contracts.py）作独立 oracle 复现 12 变体 + X1 | real | **pass** | 审批者自写探针 Temp/m5_02_review/probe_review2.py（不引用 C 的 probe.py），逐例调用 00 已批 _check/check_x_if_then/check_chain_intent/check_cross_field：V01/V01b/V02/V03/V04/V05/V06/V07/V08/V09/V10/V11/V12 共 12 例均为『00 … |
| C33 | 对照校准：证明上述差异不是探针假阳性（02 在别处确实严格） | real | **pass** | 10 例对照：K01 monthly ready 缺 key/months → 双方拒（00 R1 / 02 MISSING_KEY_AND_MONTHS）；K02 metrics_monthly 元素非字符串 → 双方拒（BAD_METRICS_MONTHLY）；K03 months 非数组 → 双方拒（BAD_MONTHS）；K04 states 小写 → 双方拒（BAD_STATES）… |
| C34 | F1 核：物流链携带 window 是否被接受但从未应用（静默丢用户条件并保留到 plan/报告） | real | **fail** | 探针 Temp/m5_02_review/probe_f1.py：logistics ready + params.window={start:2018-01-01,end_exclusive:2018-08-01} → validate_query_plan 接受；logistics_spec() 得 window_start=None/window_end=None；用真实模板渲染 m4… |
| C35 | F1 核：compare 内 score_band 等未执行筛选是否被透传并保留 | real | **fail** | logistics ready + params.compare.group_a.score_band='bad' → 02 接受且原样保留（02_params.compare.group_a.score_band='bad'）；logistics_spec() 得 spec_score_values=[]；渲染 SQL 无 score 过滤（sql_has_score=false）；pla… |
| C36 | 区分『公共层能力不足』与『02 未转发』 | real | **pass** | M4 公共层具备窗口能力：EvidenceFilterSpec 有 window_start/window_end 字段；m4_doris_client.render_template 支持 WINDOW_START/WINDOW_END 槽；实测把 window_start/window_end 传入同一 spec 后渲染 SQL 出现『o.purchase_ts >= '2018-01-… |
| C37 | X1：question_raw 非字符串时入口是否结构化拒绝 | real | **fail** | 02 抛 TypeError:'int' object is not subscriptable（services/commerce_contracts.py L218 `plan["question_raw"][:500]`），非 CommerceRefused；services/commerce_facade.py L137 的 `except CommerceRefused` 不捕获该… |
| C38 | 报告面是否声明未执行/被改写的内容 | static | **fail** | build_logistics_report 的 limitations 为静态三条（M16 口径 / ≤800 索引覆盖分列 / 全量原文非空未投影），stats 键为 late/on_time/delta/orders，evidence 键为 review_citations/coverage；均无 window / score_band / 被截断 question_raw / 被改写… |
| C39 | review-1 证据未漂移（未变证据按 SHA 复用，不重做数字/引用审查） | real | **pass** | review-1 的 39 条指纹逐条复算：0 漂移；被审 execution_report.json 仍为 ed32aa48588de0b101aecbc3aad4cb58e2869d12c9c02218985146c592095be3（23631B）；services/commerce_contracts.py=e12d71a8…、commerce_facade.py=7b872913…… |
| C40 | 本轮审批未改动生产/作者产物 | real | **pass** | 被审 38 条 artifact_index 逐条复算 0 不一致；M5_pre_dispatch_snapshot 93 项 0 改动；M5_snapshots/M5-02/review1 62 项 0 改动；本轮全部写入仅限 docs/implementation/reviews/{M5-02_review.json,.md,history/} 与 Temp/m5_02_review/** |

### 检查明细

- **C01** 审批者/作者会话分离；身份只取 root 真实回执 → `pass`（static）
  - 证据：runtime/M5-02_flash_review_dispatch.json（id=hub-12-mx9wpmhr, sessionId=session-753c6e6c-8d4d-467a-875d-3653d5733228, tier=flash, model=MiniMax-M3.1-Flash, provider=yijing）；作者回执 runtime/M4-03_pro_dispatch.json（id=hub-2-mx8hm9eq, sessionId=session-da2c37a1-8b36-4e57-91d3-f82b45f0edfc, tier=pro）
  - 说明：本轮为 M5-02 首次独立审批；此前无 M5-02 review 产物，故无前轮 review 原字节需归档；未覆写任何既有 reviews 产物。作者为附着 session 续办（closed turn=19），报告 executor 字段与该回执一致。
- **C02** 执行报告当前字节 = root 给定 SHA（必须绑本轮当前版本） → `pass`（real）
  - 证据：实算 docs/implementation/M5-02/execution_report.json -> ed32aa48588de0b101aecbc3aad4cb58e2869d12c9c02218985146c592095be3, bytes=23631
  - 说明：与 root 下发 SHA 完全一致；publication_scan.json 的 report_binding 同值；execution_report.md 同源 sha=361b10addc1077aac1bbdfa90e4b2939a01738a2c7ab3ed339010355269889cc。
- **C03** 内层 artifact_index 每条 path/sha/bytes 逐一实算（外层报告 SHA 对不等于内层对） → `pass`（real）
  - 证据：38/38 条实算一致（sha256+bytes 全等），0 不一致
  - 说明：含 services/commerce_contracts.py=e12d71a8…、commerce_facade.py=7b872913…、commerce_reports.py=6aca80a9…、scripts/smoke/commerce_plan_query.py=c3810878…、services/monthly_analysis.py=a54b93a6…、M4 公共面与 KB/索引指针等。
- **C04** deliverables.new_modules_v1 与 tests.commerce_files 绑定实算 → `pass`（real）
  - 证据：5/5 + 2/2 一致（test_knowledge_release.py=be7093ba911c021cbc547a8c5071ab9cc361887163b03aa895ca43e5dcd244f3 实算一致）
  - 说明：报告内其余 sha 字段（pinned_byte_identity 4 项、artifacts.report_generator_v3、superseded_ledger、consistency_tool）亦逐一实算一致。
- **C05** 外层索引（root 阶段快照）与 93 项保护基线零改动；旧字节归档完整 → `pass`（real）
  - 证据：runtime/M5_snapshots/M5-02/review1/manifest.json 62 条：0 changed / 0 missing / 0 archive mismatch；runtime/M5_pre_dispatch_snapshot/manifest.json 93 条：0 changed / 0 missing / 0 archive mismatch
  - 说明：services/monthly_analysis.py 仍为 a54b93a6…（与保护快照一致），D07/M4 已批代码与五件 userdirty 未被触碰。
- **C06** 生产路由不得使用冻结 cases/expected（docs/Temp/acceptance） → `pass`（static）
  - 证据：对 commerce_contracts.py / commerce_facade.py / commerce_reports.py / commerce_plan_query.py 做 AST 全量扫描：load_frozen_cases/run_case/run_boundaries/run_report/oracles 标识符 0 命中；字符串 'frozen' 仅出现在注释；无 evaluation/commerce、m5_independent_cases、acceptance 引用
  - 说明：services/logistics_review_analysis.py 中同名函数为 M4 已批评测入口，facade 仅 import _audit_citation/candidate_keys/cohort_stats/evidence_counts/global_crosschecks/_snapshots/_require_same_snapshots，未触达冻结路由。
- **C07** 无任意 SQL / db_tools / root / MySQL 回退 → `pass`（static）
  - 证据：新 4 模块内 SELECT/INSERT/UPDATE/DELETE/execute(/cursor/connect( 命中 0（仅 sys.path.insert 与函数名）；无 tools.db_tools import
  - 说明：用户参数只经 M4 受控模板白名单槽位进入 SQL（_RE_STATE/_RE_CATEGORY/_RE_YM/_RE_DATE），查询失败即 fail-closed（ClientRefused），无 root 账号或 MySQL 回退分支。
- **C08** monthly 键↔intent 一致（只读 catalog 实映射，非仅 enum） → `pass`（real）
  - 证据：B4 intent=month_overview + key=compare_2018_06_07 → unsupported（PARAM_OUT_OF_WHITELIST）；12 个 catalog 键逐个实跑全部 exit=0 且按各自 intent 产出
  - 说明：key_intent_map() 来自 monthly_analysis.catalog()（真实 12 键 → intent 映射）。
- **C09** monthly unknown key / 额外参数 / 非法月份 / 目录外月份 必须拒绝 → `pass`（real）
  - 证据：B8 unknown key→unsupported；B12 额外参数→unsupported/OUT_OF_SCOPE_FIELD；B11 非法月份→unsupported；B10 目录外月份→CLI exit=6 FAILCLOSED code=MONTH_NOT_IN_CATALOG，目录内无 report.json（无成功标记）
  - 说明：另测 key 与 months 互斥（B9→unsupported）、monthly 带 needs_reviews=true（B13→unsupported）、跨链 intent（D1→unsupported）。
- **C10** monthly 携带 SP/品类/window 等不支持条件必须拒绝或澄清，不得静默丢弃后仍输出带该条件标题的全量报告 → `pass`（real）
  - 证据：B1 states=[SP]→unsupported/OUT_OF_SCOPE_FIELD；B2 categories=[health_beauty]→unsupported/OUT_OF_SCOPE_FIELD；B3 window→unsupported/OUT_OF_SCOPE_FIELD；三例均只产出 decision.json，无 report.json/图表
  - 说明：未出现任何带 SP/品类/window 条件的报告；不存在静默全量冒充过滤结果的路径。
- **C11** 五 alias 映射真实（对照 D07 注册表 + METRIC_BY_INTENT） → `pass`（static）
  - 证据：ALIAS_TO_METRIC_ID 五项逐一核对 knowledge/generated/d07/d07_metrics_registry.json：revenue_month→m01_monthly_goods_revenue_delivered_brl(BRL)、orders_month→m02_valid_delivered_orders(count)、aov_month→m04_avg_order_value_delivered_brl(BRL/单)、category_share→m11_category_sales_contribution(ratio)、late_rate_month→m13_delivery_late_rate_naturaldays(ratio)
  - 说明：实现为 alias→metric_id 映射后与该 intent 实际产出集合求子集（⊆ 才放行），不再做 raw 集合相等比较。
- **C12** 00 monthly_compare 原样例必须原样通过并真实执行（不得去掉 metrics 字段才成功） → `pass`（real）
  - 证据：A1 = config/contracts/commerce_m5/examples/query_plan.monthly_compare.example.json 的逐字节副本（sha 9c8180969b41d0b7dbad941fc020de0c1851972e2eeb211bace85aa5b67f7721）→ exit=0, status=complete_verified；2018-06 revenue=856077.86 BRL / 6099 单，2018-07 revenue=867953.46 BRL / 6159 单；品类 share health_beauty(0.1246916022)/watches_gifts(0.0993222392) 与 2018-07(0.1192739297/0.1096427336) 两月分列
  - 说明：报告 stats.monthly 同时给出 requested_metrics_aliases=[revenue_month,category_share] / requested_metrics_resolved_ids / actual_metric_ids_produced 三列，未丢 metrics 字段、未裁剪实际产出。
- **C13** 合法 metrics_monthly 子集放行；不支持指标/未知 alias/内部 metric ID 拒绝 → `pass`（real）
  - 证据：A3(metrics=[revenue_month])、A5(month_overview + [revenue_month,orders_month,aov_month])、A6(category_top + [category_share]) 全部 exit=0/complete_verified；B5(alias 不在该 intent 产出集)→unsupported；B6(未知 alias profit_margin)→unsupported/METRIC_NOT_AVAILABLE；B7(内部 ID m01_…)→unsupported/METRIC_NOT_AVAILABLE
  - 说明：拒绝路径均落 decision.json，无半成功产物。
- **C14** 物流 ready 的 needs_reviews=false / missing 必须与 00 R2/N9 同拒 → `pass`（real）
  - 证据：C1(needs_reviews=false)→unsupported/PARAM_OUT_OF_WHITELIST；C2(缺失)→unsupported/PARAM_OUT_OF_WHITELIST；作者原 false_reviews.plan.json 在当前源码同拒
  - 说明：契约依据 config/contracts/commerce_m5/query_plan.contract.json 的 R2（params.needs_reviews 必须为 true）；consistency_check.py 实跑 exit=0，E1/E2 与 00 一致拒绝。
- **C15** 两链真实跑：月度与物流；零月/低n/组合/多类边界；原 M4 代码与 93 基线不变 → `pass`（real）
  - 证据：我的隔离目录真实跑：C3 SP×2018-07=complete_verified(0.4742/0.0801/39.4134, 3 局限, 8 引用)；C4 零月 2016-11=partial(NULL/NULL/NULL, 4 局限)；C5 低n 2016-09=partial(1.0000/NULL/NULL, 4 局限, exploratory)；C6 多类=complete_verified(0.6148/0.0843/53.0467, 3 局限)；D2 全期=complete_verified(0.6242/0.0927/53.1523)；另实跑 12 个 catalog 键全通过
  - 说明：输出全部落在我的隔离目录 Temp/m5_02_review/**，未覆写作者或既有冻结产物。
- **C16** 以独立源/已批同口径 oracle 核数字；不得把全状态与 delivered/M13 合格分母混比 → `pass`（real）
  - 证据：我自写 SQL（不经 M4 模板）独立复算：SP×2018-07 late 97/46、on_time 2597/208、late_full 100、on_time_full 2612；多类 late 1028/632、on_time 13022/1098、distinct orders 14139；全期 late 6381/3983、on_time 89443/8289、late_full 6534；零月 ym=2016-11 计数 0（全量 delivered_valid 96478）
  - 说明：全期口径与已批 M4-05 R1（rated=6381/89443，rate=0.6242/0.0927，差 53.1523）逐项一致；子群分母不同属正确过滤（报告 notes L1_vs_full_R1 属实）；M4 全局 oracle global_crosschecks 实跑 all_match=true（98673/14494/96478…）。
- **C17** 统计与 raw evidence 过滤分离；canonical 评分（非 MAX）；去重；NULL/低n；loaded 全文非空未知；真实覆盖分列 → `pass`（real）
  - 证据：cohort_stats(m4_v_order_scope, rep_review_score_d04, is_delivered=1, late/on_time 仅 m13_eligible 内) 与 evidence_counts/candidate_keys 分函数分模板；多类 EXISTS 去重 distinct=14139=late1055+on_time13082+2 例 M13 日期排除；coverage 分列 candidates_total_incl_empty_text/indexed_candidates/loaded_sanitized_nonempty/full_source_nonempty_count=null（C3 2703/18/18/null；C6 14113/110/110/null；D2 96353/716/716/null）
  - 说明：未伪造全量原文非空数；零分母 rate=null、rated<30 标 exploratory。
- **C18** 返回真实 PT 原文/ID/hash 与 actual 候选一致 → `pass`（real）
  - 证据：C3 的 8 条引用逐条回源核：review_key ∈ 我独立重算的实际候选全集(18)；corpus/mapping 均命中；order_id、doc_id、chunk_id 一致；text_pt 与语料 sanitized_text 逐字节相同；sha256(text)==content_sha256==records[rk].sanitized_text_sha256；PT 原文非空（如 'entrega demorada…'）
  - 说明：_audit_citation 六重校验在链内生效（不匹配即抛 ReportAuditFailed 终止整链）。
- **C19** 源版本漂移/坏引用导致整链失败，不输出成功标记 → `pass`（real）
  - 证据：链路：_require_same_snapshots(d6/corpus/index) 漂移 → report.status=failed；引用审计失败 → 抛错终止、CLI 写 FAILED.json 且不产 report.json（B10 实测 exit=6，目录内仅 FAILED.json）
  - 说明：CLI 对异常 fail-closed（exit=6），非零目录默认拒绝覆写（实测 exit=7 OVERWRITE_REFUSED）。
- **C20** 分步接口应能支持真实 Graph 节点调用，而非事后补日志 → `partial`（real）
  - 证据：我按 Graph 节点方式逐个调用 resolve_capabilities→logistics_stats→logistics_candidates→logistics_retrieve→logistics_analysis→logistics_validate→build_logistics_report：全部 ok=true，产出的 late/on_time 与 CLI 黑盒完全相同（46/97=0.4742、208/2597=0.0801），引用 8 条一致
  - 说明：月度 monthly_execute 亦可独立调用（steps=[sql,analysis]，metrics_used 与 CLI 一致）。但物流链的 sql_ok/validate_ok/fail/report_ok 事件由 run_plan 驱动层 emit（步骤函数只 emit retrieve_ok），且 FacadeContext.events 永不写入（仅 observer 回调）——见 N5。
- **C21** context 资源对象不进入 serializable state/report → `pass`（real）
  - 证据：report.json/charts.json/events.json/plan.json 全部可被 json.loads 解析且无连接/凭据/SDK 对象串（正则查 mysql.connector|MySQLConnection|DorisClient|RagFlow|api_key|password 命中 0）；StepResult.to_dict() 全部可 json.dumps
  - 说明：连接/语料/analyzer/retriever 只存于 CommerceRuntime（不进 state/报告）。
- **C22** 图表与报告同源；单位 BRL/百分比/百分点不混 → `pass`（real）
  - 证据：C3 图表：bar《M16 差评率（D04 订单口径，ratio）》late=0.4742/on_time=0.0801（n_denominator 97/2597），table《订单数（count…）》late=100/on_time=2612，dataset_ref 指向 report.json#stats 与 #stats.orders；A1 月度图表 value=856077.86/867953.46 等均取自同源 rows 的 BRL 列（source 带 sql_sha256）
  - 说明：ratio/count/BRL 分属不同图表且标题标单位；单序列内无跨单位混用；percentage_points 只在报告 stats.delta 出现并标 unit=percentage_points。
- **C23** 验证实际模型未用（仅结构化 CLI 效果），不得说成人工金标或 NL 已通过 → `pass`（static）
  - 证据：commerce_* 与 monthly_analysis 内无 llm/openai/chat/completion 调用；monthly_analysis 的 model_invoked 恒 False；报告 llm.not_invoked_by_design=true 且明写 '结构化入口成功 ≠ NL 准确率（NL 规划属 M5-03）'
  - 说明：runtime/M5_case_adoption.json 亦标注 label_source=agent_assisted、human_confirmed=false、未主张 human gold labels。
- **C24** 测试与最小必要回归（不全仓、不重跑 ETL） → `pass`（real）
  - 证据：tests/commerce/test_facade_contracts.py 我实跑 26/26 OK（含 AST 无冻结入口断言）；tests/m4 我实跑 147/147 OK（16.5s，源码未变）
  - 说明：未跑全仓、未重跑 ETL、未触碰数据/权限/KB；m4 147 的复用按 SHA 成立（相关源文件 sha 与 artifact_index 一致）。
- **C25** 旧字节归档与 old→new 索引；不覆写后再声称已归档 → `pass`（real）
  - 证据：docs/implementation/M5-02/superseded/turn17|turn19 与 superseded/superseded_index.json（sha e3526d18…）均在仓；归档字节与索引 sha 一致；我的所有复算/探针只写 Temp/m5_02_review/**，未动任何既有产物
  - 说明：作者对旧源码的归档方式本身有效（turn17/turn18 原字节保留）；问题在报告对旧产物的来源标注，见 B1。
- **C26** 报告所绑定的边界证据必须能在当前绑定源码下复现（否则须退修，不得静默重标旧数据为新调用） → `fail`（real）
  - 证据：用当前绑定源码跑作者原 plan 文件：C:\Users\Administrator\AppData\Local\Temp\m5_02_runs\L2_zero_2016_11.plan.json → exit=0, status=unsupported, rejected_reason=PARAM_OUT_OF_WHITELIST, 无 report.json；L3_lown_2016_09 同；L4_multicat_full 同。但报告绑定 Temp/m5_02_runs/official_20261204T200856Z/L2|L3|L4 的 report.json 并声称 partial_with_limitations/complete_verified
  - 说明：见 blocking finding B1（含字节级来源证明与时间线证明）。
- **C27** 报告当前拒绝语义必须与实现一致（不得残留已撤销的旧说法） → `fail`（static）
  - 证据：execution_report.json.strict_rejections_implemented.monthly_metrics_subset = 'METRICS_SUBSET_UNSUPPORTED（键产出固定指标集，不支持子集裁剪）'，且 execution_report.md「显式拒绝语义」段同文渲染；而实现已按 v3 允许合法 alias 子集（B5/B6/B7 反向拒绝、A3/A5/A6 正向放行）
  - 说明：同一 JSON 的 review2_alias_fix_v3 段已写明正确语义并撤销 v2 说法，但顶层 current-semantics 段与 MD 未同步——见 blocking finding B2。
- **C28** artifact_index 键必须是可解析的实际路径（不得用语义标签/歧义前缀代替路径） → `partial`（static）
  - 证据：键 'Temp/m5_02_runs/…' 与 'Temp/m5_00_probe/…' 的权威 path 实为 C:\Users\Administrator\AppData\Local\Temp\…（按项目根解析不存在）；另有键 'security_scan.json@pre'
  - 说明：权威 path 字段正确且 sha/bytes 全部实算一致，故不阻断——见 N1。
- **C29** 证明 R2 修复生效的当前源码证据须入 artifact_index → `partial`（real）
  - 证据：real_runs.cases 列出 NEG_false_reviews(unsupported)，但 artifact_index 未绑定 official_20261204T200856Z/NEG_false_reviews/decision.json（该文件存在，生成于 R2 修复后）
  - 说明：行为本身正确（我用当前源码重跑 false_reviews.plan.json → unsupported/PARAM_OUT_OF_WHITELIST）——见 N2。
- **C30** 月度链零月/低n 边界证据覆盖 → `partial`（real）
  - 证据：作者未跑月度 missing_month_2016_11_mom / sparse_month_2016_09；我实跑：K00 2016-11 查询 0 行且不崩、NULL 正确；K01 2016-09 sparse（revenue 134.97/1 单、coverage_status=sparse、comparable=0）
  - 说明：覆盖缺口而非缺陷（报告未声称已跑）；见 N8。
- **C31** root 并行 pro C 契约边界审计证据：独立核 SHA 并复现（不照抄） → `pass`（real）
  - 证据：实算四件：Temp/m5_contract_boundary_audit/audit.json=2780e458f281c40514a20605be27320c8e02b72a498ade07654118d1ac1493b3(9517B)、audit.md=79fd00361b5527c464603f71e9807f2080a50730a3d36a7e0736fc520bc0a584(6162B)、probe.py=bd0acd4b24070cc992abf785b9917d24519784140f4d2c10cf56d4fe53743011(12269B)、probe_results.json=b41b1f56a280f3f8f48c0fbcfc72a9f3d00fcddd51d2a488da2e01e4f9e922ac(17501B)；C 声明的输入 SHA 亦逐条复算一致：query_plan.contract.json=24bd0c91f3a64fb9…、services/commerce_contracts.py=e12d71a8abc47f96…、services/commerce_facade.py=7b872913d00e989b…、M5-00/tools/validate_contracts.py=82ef8c2fe03bc0cf…
  - 说明：C 的输入绑定与本轮一致（source 未变）；C 自述 probe exit 0 仅表示探针跑通、其审计非正式审批，本轮不以此作为结论。
- **C32** 以 00 已批验证器（docs/implementation/M5-00/tools/validate_contracts.py）作独立 oracle 复现 12 变体 + X1 → `pass`（real）
  - 证据：审批者自写探针 Temp/m5_02_review/probe_review2.py（不引用 C 的 probe.py），逐例调用 00 已批 _check/check_x_if_then/check_chain_intent/check_cross_field：V01/V01b/V02/V03/V04/V05/V06/V07/V08/V09/V10/V11/V12 共 12 例均为『00 拒、02 接受』；X1(question_raw=123) 00 拒、02 抛 TypeError:'int' object is not subscriptable（非 CommerceRefused）
  - 说明：00 拒绝原因逐例为标准 schema 关键字：additionalProperties violation（V01/V01b/V02/V03/V06/V10）、const mismatch（V05）、expect boolean（V07）、expect object（V08）、maxLength（V09）、pattern fail（V11）、not in enum（V04/V12）、expect string（X1）。与 C 结论一致，但 oracle 换成 00 已批实现，不依赖 C 自建 mini-validator。
- **C33** 对照校准：证明上述差异不是探针假阳性（02 在别处确实严格） → `pass`（real）
  - 证据：10 例对照：K01 monthly ready 缺 key/months → 双方拒（00 R1 / 02 MISSING_KEY_AND_MONTHS）；K02 metrics_monthly 元素非字符串 → 双方拒（BAD_METRICS_MONTHLY）；K03 months 非数组 → 双方拒（BAD_MONTHS）；K04 states 小写 → 双方拒（BAD_STATES）；K05 compare 缺 group_b → 双方拒（BAD_COMPARE_GROUPS）；K06 顶层缺 evidence_policy → 双方拒（FIELD_MISSING）；K07 clarify 带 rejected_reason → 双方拒（CLARIFY_WITH_REJECT）；K08 question_raw 恰 500 字符 → 双方接受；K09/K10 两个 00 官方样例 → 双方接受
  - 说明：差异集中在 schema 形状/类型/枚举层，业务规则层（键、链、指标、月、州、组、窗口序）02 已严格。
- **C34** F1 核：物流链携带 window 是否被接受但从未应用（静默丢用户条件并保留到 plan/报告） → `fail`（real）
  - 证据：探针 Temp/m5_02_review/probe_f1.py：logistics ready + params.window={start:2018-01-01,end_exclusive:2018-08-01} → validate_query_plan 接受；logistics_spec() 得 window_start=None/window_end=None；用真实模板渲染 m4_stats_cohort.sql 得 SQL 无 purchase_ts 子句（sql_has_purchase_ts=false）；规范化 plan 仍保留 params.window（plan.json 会落盘）；报告 stats/evidence/limitations 均无 window 声明（report_limitations_mention_window=false）
  - 说明：即：用户显式声明的窗口条件被接受、校验通过、写入 plan.json，但从未进入 SQL；报告范围因此隐含误导。源码位置 services/commerce_facade.py L327-333 logistics_spec() 只构造 logistics/purchase_ym/customer_state/categories。
- **C35** F1 核：compare 内 score_band 等未执行筛选是否被透传并保留 → `fail`（real）
  - 证据：logistics ready + params.compare.group_a.score_band='bad' → 02 接受且原样保留（02_params.compare.group_a.score_band='bad'）；logistics_spec() 得 spec_score_values=[]；渲染 SQL 无 score 过滤（sql_has_score=false）；plan.json 保留该字段
  - 说明：00 契约 compare.group_a 为 additionalProperties:false 且仅允许 logistics，故该字段本应在入口被拒；02 既不拒也不执行，仅透传到计划与指纹面。
- **C36** 区分『公共层能力不足』与『02 未转发』 → `pass`（real）
  - 证据：M4 公共层具备窗口能力：EvidenceFilterSpec 有 window_start/window_end 字段；m4_doris_client.render_template 支持 WINDOW_START/WINDOW_END 槽；实测把 window_start/window_end 传入同一 spec 后渲染 SQL 出现『o.purchase_ts >= '2018-01-01 00:00:00' AND o.purchase_ts < '2018-08-01 00:00:00'』半开子句
  - 说明：故 C34 不是能力不足，而是 02 入口接受后未转发；修复可选择『转发应用』或『显式拒绝/clarify』，两者都需显式，不得静默丢弃。
- **C37** X1：question_raw 非字符串时入口是否结构化拒绝 → `fail`（real）
  - 证据：02 抛 TypeError:'int' object is not subscriptable（services/commerce_contracts.py L218 `plan["question_raw"][:500]`），非 CommerceRefused；services/commerce_facade.py L137 的 `except CommerceRefused` 不捕获该异常 → resolve_capabilities 不返回 structured 拒绝
  - 说明：CLI 顶层有 fail-closed（写 FAILED.json、exit 6、无 report.json），故不产生成功标记；但入口校验的行为是崩溃而非『先拒绝』，且异常类型外泄为 TypeError。
- **C38** 报告面是否声明未执行/被改写的内容 → `fail`（static）
  - 证据：build_logistics_report 的 limitations 为静态三条（M16 口径 / ≤800 索引覆盖分列 / 全量原文非空未投影），stats 键为 late/on_time/delta/orders，evidence 键为 review_citations/coverage；均无 window / score_band / 被截断 question_raw / 被改写 evidence_policy 的声明
  - 说明：被审 report.md 亦无相关声明；权威范围记录只有 sql_refs 中的 SQL 文本，需人工比对才能发现差异。
- **C39** review-1 证据未漂移（未变证据按 SHA 复用，不重做数字/引用审查） → `pass`（real）
  - 证据：review-1 的 39 条指纹逐条复算：0 漂移；被审 execution_report.json 仍为 ed32aa48588de0b101aecbc3aad4cb58e2869d12c9c02218985146c592095be3（23631B）；services/commerce_contracts.py=e12d71a8…、commerce_facade.py=7b872913… 与 review-1 绑定一致
  - 说明：本轮未重跑 SQL/RAG/真实业务；review-1 的数字、引用回源、覆盖分列、93 基线等结论直接复用。
- **C40** 本轮审批未改动生产/作者产物 → `pass`（real）
  - 证据：被审 38 条 artifact_index 逐条复算 0 不一致；M5_pre_dispatch_snapshot 93 项 0 改动；M5_snapshots/M5-02/review1 62 项 0 改动；本轮全部写入仅限 docs/implementation/reviews/{M5-02_review.json,.md,history/} 与 Temp/m5_02_review/**
  - 说明：未改生产/输入/配置/服务/权限/KB/global；未派 Agent；未开始 M5-03。

## 4. 审查方法与分列

- method_and_isolation：{"recompute_dir": "Temp/m5_02_review/**（审批者独立输出；未覆写作者或既有冻结产物）", "real_runs": "41 个计划用 .venv/Scripts/python.exe + scripts/smoke/commerce_plan_query.py 实跑（32 个边界/拒绝例 + 9 个 catalog 键），记录真实退出码（0 成功/6 fail-closed/7 拒覆写）；另以作者原 8 个 plan 文件复跑（L1 复现、L2/L3/L4 被拒）", "independent_oracle": "本人自写 SQL（不经 M4 模板）复核物流数字，并与已批 M4-05 R1 同口径数值比对；D07 已批 compare_2018_06_07.json 的月度行与本人 A1 输出逐行一致", "reused_without_rerun": "D07/M4-05 历史报告按 SHA 复核未重跑；ETL/KB/数据/权限零触碰", "not_done": "未做 NL 规划/评测（属 M5-03）；未读 evaluation/commerce/cases/acceptance 与 24 题期望；未跑全仓回归；未验证 04/05/06 的 Graph/Web（属后续阶段）；未修改任何生产/输入/配置/服务/权限/KB/global 文件"}
- round2：{"scope": "root 在 review-1 运行中登记的补充审查（契约边界纯输入审计）；同一审批身份续办，非新 job、非生产作者。", "no_rerun": "本轮不重跑 SQL/RAG/真实业务；review-1 的数字、引用回源、覆盖分列、93 基线等结论按 SHA 复核后复用（review-1 的 39 条指纹 0 漂移）。", "oracle": "00 已批验证器 docs/implementation/M5-00/tools/validate_contracts.py（sha 82ef8c2fe03bc0cf4bd7ac67a3ff2e8c0094530dab454b3f6fff4852f8e0b321）作为独立 oracle；审批者自写探针 Temp/m5_02_review/probe_review2.py、probe_f1.py、probe_win_cap.py（不引用 C 的 probe.py）。", "pro_c_audit": "root 并行 pro C 的互补审计（Temp/m5_contract_boundary_audit/{audit.json,audit.md,probe.py,probe_results.json}）已独立核 SHA 并复现其 12 项结论；C 的 probe exit 0 仅代表探针跑通，不代表 02 契约无问题。", "03_vs_02_boundary": "03 可信组装器填系统字段＝允许的显式步骤（须装配后过同一道 schema 闸）；02 作为接收完整外部 QueryPlan 的入口＝非法输入必须先拒绝，不得由 validator 自行改写/静默丢弃后称合法。"}

**证据类别分列**

- real_new_run_by_reviewer: C09, C10, C12, C13, C14, C15, C16, C17, C18, C19, C20, C21, C22, C24, C26, C29, C30
- static_code_and_contract_read: C01, C02, C03, C04, C07, C08, C11, C23, C27, C28
- reused_by_sha_after_recheck: C05, C06
- round2_real_new_run_by_reviewer: C31, C32, C33, C34, C35, C36, C37, C39, C40
- round2_static_read: C38

**作者声明 vs 本次核实**

- monthly_compare 原样例通过并真实执行 → 成立（本人逐字节副本实跑 complete_verified，856077.86/867953.46 BRL + 两月品类 share）
- 五 alias 映射真实可用 → 成立（逐条对 D07 注册表核真；合法子集放行，不支持/未知/内部 ID 拒绝）
- 物流 ready needs_reviews=false/missing 同拒 → 成立（当前源码实拒）
- monthly 携带 SP/品类/window 不静默丢弃 → 成立（三例均显式 unsupported，无带条件标题的全量报告）
- 无冻结 cases/expected 参与生产路由 → 成立（AST 全量扫描 0 命中；新模块无 SQL 构造）
- 93 项基线零改动 → 成立（0 changed / 0 archive mismatch）
- artifact_index 38 条逐条实算 → 成立（38/38）
- L1/L2/L3/L4 为『18 源码 R2 恢复后产物』并按 SHA 复用 → 不成立（B1）
- 报告当前拒绝语义与实现一致 → 不成立（B2）
- 未使用模型 / 非人工金标 / 非 NL 已通过 → 成立（无 llm 调用；报告自述结构化入口 ≠ NL 准确率）
- C 审计 12 项 schema 差异 → 成立（以 00 已批验证器独立复现 12/12，并加 10 例对照校准）
- C 审计 X1 非结构化 TypeError → 成立（question_raw=123 → TypeError 逃逸 L137 的 except CommerceRefused）
- F1 是否把未执行筛选保留到 plan/报告并误导范围 → 成立且属阻断（B4）：window 与 compare 内 score_band 被接受并写入 plan.json，但从未进入 SQL，报告无披露

**明确不作主张**

- 本审批不构成放行（放行由 root 决定）
- 未以代理辅助标签（label_source=agent_assisted）充当人工金标
- 未把旧 job done 当作本回合完成（作者为附着 session 续办，closed turn=19）
- 未把 M5-03..M5-07 的计划/样例当作已实现
- 未把语言生成、embedding/HTTP/API 调用次数混用于同一结论（本阶段无 LLM 路径）
- 未复用作者『按 SHA 复用旧边界产物』的做法：凡源码变更后的旧绑定，一律以当前源码实跑为准
- 本轮未重新验证 review-1 的数字/引用结论（按 SHA 复用），亦未据此推断新结论

**审批者动作**

- 写入 docs/implementation/reviews/M5-02_review.json 与 .md（本轮新增，未覆写任何既有 review）
- 所有复算/探针输出仅落在 Temp/m5_02_review/**（含 plans/、runs/、rerun_author_plans/、oracle_results.json、probe_results.json）
- 未修改 services/、scripts/、tests/、config/、knowledge/、data/、docs/implementation/M5-02/**、任何 runtime 协调文件
- review-1 原字节已归档至 docs/implementation/reviews/history/M5-02_review_1.{json,md}（与 review-1 产物逐字节一致），再写 review-2

## 5. 指纹（平铺：实际路径 → 实算 sha256）

由脚本逐 Path.read_bytes() → hashlib.sha256 实算生成；bytes 与解析后绝对路径见 JSON `fingerprint_details`。未绑定 M5_checklist/HANDOFF/leader/m5_status 等动态协调文件，未绑定本轮状态回执，未绑定本 review 自身文件（避免自指）。

| 路径 | sha256 | bytes |
|---|---|---|
| `docs/implementation/M5-02/execution_report.json` | `ed32aa48588de0b101aecbc3aad4cb58e2869d12c9c02218985146c592095be3` | 23631 |
| `docs/implementation/M5-02/execution_report.md` | `361b10addc1077aac1bbdfa90e4b2939a01738a2c7ab3ed339010355269889cc` | 5807 |
| `docs/implementation/M5-02/publication_scan.json` | `1809129dd8b84a2bc88baddb7f68c3991af7c709413a2060ac9dffdcf694f542` | 590 |
| `docs/implementation/M5-02/security_scan.json` | `452addad234487b8161bc1702f963cb2976ded8c9883dd46a3700382069f30d3` | 200 |
| `services/commerce_contracts.py` | `e12d71a8abc47f96ea0469c0133486cfde72a629bafdceae14316afe34cb40db` | 16299 |
| `services/commerce_facade.py` | `7b872913d00e989b1c062d61365cd093885d7fd0cc13e2abbe4718a9f3dbf849` | 26484 |
| `services/commerce_reports.py` | `6aca80a9753351615c33c25ef83edf1372df53ed986aff1cbcf6013bc1b7c607` | 8769 |
| `scripts/smoke/commerce_plan_query.py` | `c381087809d598f2c8a3102f20383035cf55dbdd4eeffa1d72a884b6c16f08c0` | 3920 |
| `tests/commerce/test_facade_contracts.py` | `10247fb83c21d446c265b38375b9e31713b5b811e6990bbf023a215ed8efb508` | 14394 |
| `tests/commerce/test_knowledge_release.py` | `be7093ba911c021cbc547a8c5071ab9cc361887163b03aa895ca43e5dcd244f3` | 15567 |
| `docs/implementation/M5-02/tools/consistency_check.py` | `7c0fb9e3912122299a3de4250a2f9b8de6d331ed9d09b7551fb1663e537a9924` | 6450 |
| `docs/implementation/M5-02/tools/gen_report_v3.py` | `5a51e29286c865ebc5327a2a2965e4c7c7256fd77a1270b66b7fe8b151f578e9` | 22519 |
| `docs/implementation/M5-02/superseded/superseded_index.json` | `e3526d1825f9b76f0cb4c39f3cb3d0810c940fe0373e598cc1e18e3fc422b54e` | 14514 |
| `docs/implementation/M5-02/superseded/turn17/commerce_facade.turn17.py` | `d020943781c2225d4df42aa3b9c8e0bc92a0cdcc1b99dceb029f1ebddd3ef599` | 25454 |
| `docs/implementation/M5-02/superseded/turn17/commerce_contracts.turn17.py` | `af2cc5226c8189fd43d1c66d345caa44c90faea6e84af181a94e13dd13e38ed9` | 14958 |
| `docs/implementation/M5-02/superseded/turn19/commerce_contracts.turn18.py` | `1277bbce8de5283f1982b717252f2336a8d97505069ff30b14bede10f01b8763` | 15098 |
| `docs/implementation/M5-02/superseded/turn19/commerce_facade.turn18.py` | `28d4153d5b9a22142cd75e3237731cc2d8037e61477f36b9ff61216f80597227` | 25411 |
| `config/contracts/commerce_m5/query_plan.contract.json` | `24bd0c91f3a64fb9acbf669d1935340237882d38ba2635714861f11699709041` | 9002 |
| `config/contracts/commerce_m5/report_chart.contract.json` | `f69ca7fc0635b34a8ebf7c27ef7bf015b492092ee3be04a4dc879b5b6066c382` | 4003 |
| `config/contracts/commerce_m5/examples/query_plan.monthly_compare.example.json` | `9c8180969b41d0b7dbad941fc020de0c1851972e2eeb211bace85aa5b67f7721` | 894 |
| `docs/implementation/runtime/M5_case_adoption.json` | `22b5c3b63231fba2bf66f11e5b9cd7592c28e57ee931c89dcb55c9d78cc2f740` | 2742 |
| `docs/implementation/runtime/M5_pre_dispatch_snapshot/manifest.json` | `406b1559a2bbc1c4ab915f91a32ce1f122e2dc5c88c97f4498050f89a21d8ce7` | 34591 |
| `docs/implementation/runtime/M5_snapshots/M5-02/review1/manifest.json` | `d03c8ccd0a74d69a77a9149a410e76989c5975699f06217c67ff3b7b4587f9ff` | 21763 |
| `技术文档/DSH执行任务/M5/M5-02_execute.txt` | `9801ab05943f56bafc7c81a033e0566e92b2987238e2c8cb18ad6a5b68fdb4d9` | 3925 |
| `技术文档/DSH执行任务/M5/M5-02_review.txt` | `eddd86e608570bb184141ac4283beee0dc077a219e36f2e6cf04881eba0223c1` | 1701 |
| `技术文档/DSH执行任务/M5/M5_common_execute.txt` | `dfeee80a6938a4d9c11422913c27991e2dec84d72f3d103795fae1d2738a547f` | 2751 |
| `技术文档/DSH执行任务/M5/M5-02_root_contract_parity_followup.txt` | `40902c663b9fe9cbefb33ad70047c29869545dae970a2ad7b2369d48e08e3e0f` | 2177 |
| `技术文档/DSH执行任务/M5/M5-02_root_metric_alias_followup.txt` | `ea012751a758a772a52a7325f4e7138bbd3d5500531ea3cfd4d5200a9aaab02d` | 2485 |
| `C:/Users/Administrator/AppData/Local/Temp/m5_02_runs/official_20261204T200856Z/L1_sp_2018_07_compare/report.json` | `88c5cb09be5adc5a493f0c39ad7ddacb6507abbab0b02d20fcfb74fb50d48716` | 10377 |
| `C:/Users/Administrator/AppData/Local/Temp/m5_02_runs/official_20261204T200856Z/L2_zero_2016_11/report.json` | `5009e6f8088598f64de10cc569d7600ea658d1d1e2efc5116ef3ad1d0f6e26c3` | 3628 |
| `C:/Users/Administrator/AppData/Local/Temp/m5_02_runs/official_20261204T200856Z/L3_lown_2016_09/report.json` | `eccf60a4f2c1e58868c928ac62760afc321e986efa500e04662565dfce6dfc7d` | 3630 |
| `C:/Users/Administrator/AppData/Local/Temp/m5_02_runs/official_20261204T200856Z/L4_multicat_full/report.json` | `c3f2756c68ca92b8f245ca833fc4d08390de52410526b2eed801b88c4d7817d7` | 10385 |
| `C:/Users/Administrator/AppData/Local/Temp/m5_02_runs/official_20261204T200856Z/M1_monthly_compare/report.json` | `44b2be4d28f270dab1fe3e34114b64d4111da8849a94f43a09a27fd19230d112` | 20865 |
| `C:/Users/Administrator/AppData/Local/Temp/m5_02_runs/official_20261204T200856Z/NEG_false_reviews/decision.json` | `57a90f0ea8d288aedc5b88ff0259c0c9d103adbb73897db9e2e6e54806b8fa83` | 1979 |
| `C:/Users/Administrator/AppData/Local/Temp/m5_02_runs/official2_20261204T202140Z/M1a_compare_alias/report.json` | `09decb5711ca8059eb5f17e6f5a2bc57f7d3d91bb110d2d05411cf2e87757833` | 21448 |
| `Temp/m5_02_review/runs/_summary.json` | `62aa8709e702d2da6d5432e10e3e1a643e1a79ba28892dc05533782e59e0e423` | 15908 |
| `Temp/m5_02_review/rerun_author_plans/_rerun_summary.json` | `331549706fe2c3c82962fa3492c5ed6f885de485b9d0a18978b9b308cd41619e` | 4537 |
| `Temp/m5_02_review/oracle_results.json` | `8deb3269a781f58f95a68b08497521b987eaf6e89b95c2955c7adc645ad289b3` | 960 |
| `Temp/m5_02_review/probe_results.json` | `a9051ee8c1cdf165d190b2c6111b2f3d2a423e80933540bffd46552832b35e1e` | 20349 |
| `docs/implementation/reviews/history/M5-02_review_1.json` | `e8a6842fabd5e572a3ccebefc6278093afebd54dc2a0f3a03d360844663873b7` | 50423 |
| `docs/implementation/reviews/history/M5-02_review_1.md` | `891f74ddf4bb57ac1b39aaf1af2e3f41326bbf32a3efe8e474b7d14f2a0b6904` | 48349 |
| `Temp/m5_contract_boundary_audit/audit.json` | `2780e458f281c40514a20605be27320c8e02b72a498ade07654118d1ac1493b3` | 9517 |
| `Temp/m5_contract_boundary_audit/audit.md` | `79fd00361b5527c464603f71e9807f2080a50730a3d36a7e0736fc520bc0a584` | 6162 |
| `Temp/m5_contract_boundary_audit/probe.py` | `bd0acd4b24070cc992abf785b9917d24519784140f4d2c10cf56d4fe53743011` | 12269 |
| `Temp/m5_contract_boundary_audit/probe_results.json` | `b41b1f56a280f3f8f48c0fbcfc72a9f3d00fcddd51d2a488da2e01e4f9e922ac` | 17501 |
| `docs/implementation/M5-00/tools/validate_contracts.py` | `82ef8c2fe03bc0cf4bd7ac67a3ff2e8c0094530dab454b3f6fff4852f8e0b321` | 14815 |
| `config/contracts/commerce_m5/examples/query_plan.logistics_compare.example.json` | `39e286a63d8b682b81e8f874fdb329631c85f320b3fc5897396233accc2aff86` | 1164 |
| `config/contracts/commerce_m5/examples/query_plan.clarify_missing_month.example.json` | `19173597010d3028b1c254da67165ce7432f0802794898f8adbc6ef4aff2e288` | 1144 |
| `config/contracts/commerce_m5/examples/query_plan.reject_unsupported.example.json` | `22f48f0cedac5213d57752e5997b7fdd9325dabfd3f9388214419b6b225f847a` | 758 |
| `Temp/m5_02_review/probe_review2.py` | `54338af4deac5b93ebfcf275601ba6e87dd44d5f8e1909208887bcd58625c9b0` | 6517 |
| `Temp/m5_02_review/probe_review2.json` | `ab876743cff7e3edc565f9d6eab355ea9f796f50fa5eeb9a6fff0f3eac81b1dd` | 18126 |
| `Temp/m5_02_review/probe_f1.py` | `8ed2f3c90cb494d51ab71ecb70a7ef4d0fd89dd394de878e331e776f0b34ddb4` | 3717 |
| `Temp/m5_02_review/probe_f1.json` | `71e02c50932112790b24fd08edb1777f494e3aa8bc579c86d5049e3461690a86` | 2209 |
| `Temp/m5_02_review/probe_win_cap.py` | `f979158f81be8f3dacef495dc67b5f3f7968a4e1ff2d78ee21d8306a45b1d14e` | 636 |

- 指纹条目数：54；写后机械复算：checked=54, matched=54, mismatched=0

