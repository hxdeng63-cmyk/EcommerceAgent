# M5-02-review-4 — M5-02 双业务适配层（facade） 独立审批（第 4 轮，CLOSED4）

- **verdict：`pass`**
- 依据：第四轮复审结论：review-2 的 B3/B4/B5 与 review-3 的 B1/B2/B6/B7 全部经本人独立复核确认关闭——入口统一 schema 闸真实拒绝 12 类非法输入 + X1（复用上轮探针对当前 validator 复跑，13/13 结构化拒绝、对照维持）；B6 真闭（normalize(valid) 过 00 契约全量复核、再喂回入口成功且业务字段等价、params 无未知注入键、00 原样例去掉 metrics 字段亦通过）；B7 真闭（unittest.main 位于所有类之后，discover 与脚本两种方式本人实跑各 Ran 48 tests OK，含 14 schema 闸 + 6 normalize 不变量用例）；B1 闭（旧 official/official2/official3 三个目录在当前面仅作『仅历史』，无『18 源码/当前复用』假键；本轮 7 正例/8 负例为全新目录冻结源码实跑，154 条索引与 96 项 case 绑定逐件 0 不一致，15 例 source_version 与当前源全符）；B2 闭（当前语义表改为真实当前语义并带【历史更正】，旧 subset/E4 字样仅存 history 区，MD 内 E4=0、26/26=0）；历史原件 74 件 manifest 逐件 sha 一致、superseded_index 150 条 0 不一致；窄窗数字以本人自写 SELECT 独立复核一致。无真实阻断 → pass；剩余 6 项为非阻断观察（N1/N4/N10/N12/N13/N15），留待 03/05 消费面或后续清理。放行由 root 决定。
- 审批者：hub-12-mx9wpmhr / session-753c6e6c-8d4d-467a-875d-3653d5733228 / flash / MiniMax-M3.1-Flash / yijing（回执：docs/implementation/runtime/M5-02_flash_review_dispatch.json；同会话续审，未虚构新 job）
- 作者（被审）：hub-13-mx9yc6c2 / session-b280f3f9-eb9b-4e60-b32b-7862c486beda / pro（回执：docs/implementation/runtime/M5-02_fresh_pro_dispatch.json；closed turn=1；旧作者已退役）
- 被审产物：`docs/implementation/M5-02/execution_report.json`（sha256 `f18eaea19767e55bf5b9a6b9fc934428d49de4a41843734849dc1139ea283453`，report_version=5）
- 前轮 review 归档：review-1/2/3 原字节均已归档（逐字节一致）至 docs/implementation/reviews/history/M5-02_review_{1,2,3}.{json,md}；本轮 review-4 未覆写前轮任何字节。
- 门禁：review-1/2/3 无论何 verdict 都不自动过门禁；本轮为合并结论，放行由 root 决定。

## 1. 阻断项

- **无真实阻断**：review-2 的 B3/B4/B5 与 review-3 的 B1/B2/B6/B7 本轮经独立复核全部关闭（见第 1.1 节）；剩余 6 项为非阻断观察。

## 1.1 本轮确认关闭的阻断项

- **B1**（来自 M5-02-review-3）→ `closed`：旧 official 产物仅历史（turn17 期，标『仅历史』+归档位置），当前面无『18 源码/当前复用』假键；本轮 7 正例/8 负例为全新目录、冻结源码实跑、逐件入索引（96 项 case 绑定 + 154 条索引 0 不一致）。
  - 证据：run_versions 4 键语义核；旧句仅存 history.v2_legacy_claims_quoted 与 superseded/ 归档；归档 74 件 + superseded_index 150 条逐件 sha 一致。
- **B2**（来自 M5-02-review-3）→ `closed`：当前语义表已改为真实当前语义（alias 子集放行 / 两层错误码分列 / 入口 schema 闸优先），并带【历史更正】；旧『subset 被拒 / E4 收紧』字样仅存历史区；MD 同源且无旧字样与旧测试计数。
  - 证据：全文检索定位 3 处命中全在历史区或当前条目的更正说明内；MD 内 E4=0、26/26=0。
- **B6**（来自 M5-02-review-3）→ `closed`：normalize(valid) 过 00 契约全量复核、再喂回入口成功且业务字段等价；params 无 metrics_monthly_resolved 等未知项；解析元数据只进 analysis/report；00 原样例去掉 metrics 字段亦通过。
  - 证据：自写探针 5 用例逐项通过（含 reingest_accepted/biz_equal/input_unmutated）；00 原件 sha 未变。
- **B7**（来自 M5-02-review-3）→ `closed`：unittest.main 移至全部类之后；discover 与脚本两种方式均实跑 48 项 OK（含 14 schema 闸 + 6 normalize 不变量用例）；报告计数取自真实 runner 输出。
  - 证据：本人两种方式实跑各 Ran 48 tests OK；composition 与实际条数一致。
- **B3**（来自 M5-02-review-2）→ `closed_unchanged`：入口统一 schema 闸仍真实拒绝 12 类 + X1；未变逻辑按 SHA/diff 复用。
- **B4**（来自 M5-02-review-2）→ `closed_unchanged`：合法 window 仍接入 spec/统计 SQL/候选检索；requested/applied 一致；独立 SELECT 复核数字一致。
- **B5**（来自 M5-02-review-2）→ `closed_unchanged`：question_raw 非字符串 → 结构化拒绝，无异常外泄。

## 2. 非阻断项

- **N1** 索引仍有 1 处语义化键（security_scan.json@pre） — 154 条中仅此 1 条键与权威 path 不同名；path/sha/bytes 正确。 建议：键改写实际文件名或把标签另放说明字段。
- **N4** （沿用）月度 report.status 仍固定为 complete_verified — D07 视图 coverage_status=sparse/tail_coverage_unverified 与 comparable=0 仍只留在原始行内；零月/低月不因状态降级。 建议：按覆盖标志映射 partial_with_limitations 或写入 limitations。
- **N10** （沿用）facade clarify 分支含不可达 code — MISSING_MONTH / AMBIGUOUS_METRIC 在 commerce_contracts.py 中无抛出点（仅 MISSING_COMPARE_GROUP 可达），缺月/指标歧义只会得到 unsupported。 建议：在校验层抛 00 枚举内 code，或删除不可达分支。
- **N12** months 与 window 矛盾组合无显式冲突提示 — 两者均被应用（交集）且 requested/applied 双方披露，无条件被丢弃；矛盾组合产出空 cohort 但未显式声明互斥。 建议：在 report_filters 或入口加交集/互斥说明。
- **N13** 仓内残留冗余文件 — docs/implementation/M5-02/tools/gen_report_v4.py.bak 与 tools/__pycache__/（1 文件）仍在库，均未被索引绑定。 建议：清理或登记其用途。
- **N15** 决策层 rejected_reason 粒度仍粗 — 业务层 METRIC_NOT_AVAILABLE / NEEDS_REVIEWS_REQUIRED 在决策层统一映射为 PARAM_OUT_OF_WHITELIST（报告 residual_risks 已如实披露）；本轮 8 负例两层码已逐件分列，可核。 建议：如需决策层细分（如 NEEDS_REVIEWS_REQUIRED 直出），属 03/05 消费面设计单列变更。

## 3. 逐项检查表

| id | 验收点 | 方法 | 结果 | 证据 |
|---|---|---|---|---|
| C01 | 审批者/作者会话分离；身份只取 root 真实回执 | static | **pass** | runtime/M5-02_flash_review_dispatch.json（id=hub-12-mx9wpmhr, sessionId=session-753c6e6c-8d4d-467a-875d-3653d5733228, tier=flash, model=MiniMax-M3.1-Flash, provider=yijing）；作者回执 … |
| C02 | 执行报告当前字节 = root 给定 SHA（必须绑本轮当前版本） | real | **pass** | 实算 docs/implementation/M5-02/execution_report.json -> ed32aa48588de0b101aecbc3aad4cb58e2869d12c9c02218985146c592095be3, bytes=23631 |
| C03 | 内层 artifact_index 每条 path/sha/bytes 逐一实算（外层报告 SHA 对不等于内层对） | real | **pass** | 38/38 条实算一致（sha256+bytes 全等），0 不一致 |
| C04 | deliverables.new_modules_v1 与 tests.commerce_files 绑定实算 | real | **pass** | 5/5 + 2/2 一致（test_knowledge_release.py=be7093ba911c021cbc547a8c5071ab9cc361887163b03aa895ca43e5dcd244f3 实算一致） |
| C05 | 外层索引（root 阶段快照）与 93 项保护基线零改动；旧字节归档完整 | real | **pass** | runtime/M5_snapshots/M5-02/review1/manifest.json 62 条：0 changed / 0 missing / 0 archive mismatch；runtime/M5_pre_dispatch_snapshot/manifest.json 93 条：0 changed / 0 missing / 0 ar… |
| C06 | 生产路由不得使用冻结 cases/expected（docs/Temp/acceptance） | static | **pass** | 对 commerce_contracts.py / commerce_facade.py / commerce_reports.py / commerce_plan_query.py 做 AST 全量扫描：load_frozen_cases/run_case/run_boundaries/run_report/oracles 标识符 0 命中；字符串 … |
| C07 | 无任意 SQL / db_tools / root / MySQL 回退 | static | **pass** | 新 4 模块内 SELECT/INSERT/UPDATE/DELETE/execute(/cursor/connect( 命中 0（仅 sys.path.insert 与函数名）；无 tools.db_tools import |
| C08 | monthly 键↔intent 一致（只读 catalog 实映射，非仅 enum） | real | **pass** | B4 intent=month_overview + key=compare_2018_06_07 → unsupported（PARAM_OUT_OF_WHITELIST）；12 个 catalog 键逐个实跑全部 exit=0 且按各自 intent 产出 |
| C09 | monthly unknown key / 额外参数 / 非法月份 / 目录外月份 必须拒绝 | real | **pass** | B8 unknown key→unsupported；B12 额外参数→unsupported/OUT_OF_SCOPE_FIELD；B11 非法月份→unsupported；B10 目录外月份→CLI exit=6 FAILCLOSED code=MONTH_NOT_IN_CATALOG，目录内无 report.json（无成功标记） |
| C10 | monthly 携带 SP/品类/window 等不支持条件必须拒绝或澄清，不得静默丢弃后仍输出带该条件标题的全量报告 | real | **pass** | B1 states=[SP]→unsupported/OUT_OF_SCOPE_FIELD；B2 categories=[health_beauty]→unsupported/OUT_OF_SCOPE_FIELD；B3 window→unsupported/OUT_OF_SCOPE_FIELD；三例均只产出 decision.json，无 report… |
| C11 | 五 alias 映射真实（对照 D07 注册表 + METRIC_BY_INTENT） | static | **pass** | ALIAS_TO_METRIC_ID 五项逐一核对 knowledge/generated/d07/d07_metrics_registry.json：revenue_month→m01_monthly_goods_revenue_delivered_brl(BRL)、orders_month→m02_valid_delivered_orders(co… |
| C12 | 00 monthly_compare 原样例必须原样通过并真实执行（不得去掉 metrics 字段才成功） | real | **pass** | A1 = config/contracts/commerce_m5/examples/query_plan.monthly_compare.example.json 的逐字节副本（sha 9c8180969b41d0b7dbad941fc020de0c1851972e2eeb211bace85aa5b67f7721）→ exit=0, status=c… |
| C13 | 合法 metrics_monthly 子集放行；不支持指标/未知 alias/内部 metric ID 拒绝 | real | **pass** | A3(metrics=[revenue_month])、A5(month_overview + [revenue_month,orders_month,aov_month])、A6(category_top + [category_share]) 全部 exit=0/complete_verified；B5(alias 不在该 intent 产出集)→… |
| C14 | 物流 ready 的 needs_reviews=false / missing 必须与 00 R2/N9 同拒 | real | **pass** | C1(needs_reviews=false)→unsupported/PARAM_OUT_OF_WHITELIST；C2(缺失)→unsupported/PARAM_OUT_OF_WHITELIST；作者原 false_reviews.plan.json 在当前源码同拒 |
| C15 | 两链真实跑：月度与物流；零月/低n/组合/多类边界；原 M4 代码与 93 基线不变 | real | **pass** | 我的隔离目录真实跑：C3 SP×2018-07=complete_verified(0.4742/0.0801/39.4134, 3 局限, 8 引用)；C4 零月 2016-11=partial(NULL/NULL/NULL, 4 局限)；C5 低n 2016-09=partial(1.0000/NULL/NULL, 4 局限, explorator… |
| C16 | 以独立源/已批同口径 oracle 核数字；不得把全状态与 delivered/M13 合格分母混比 | real | **pass** | 我自写 SQL（不经 M4 模板）独立复算：SP×2018-07 late 97/46、on_time 2597/208、late_full 100、on_time_full 2612；多类 late 1028/632、on_time 13022/1098、distinct orders 14139；全期 late 6381/3983、on_time … |
| C17 | 统计与 raw evidence 过滤分离；canonical 评分（非 MAX）；去重；NULL/低n；loaded 全文非空未知；真实覆盖分列 | real | **pass** | cohort_stats(m4_v_order_scope, rep_review_score_d04, is_delivered=1, late/on_time 仅 m13_eligible 内) 与 evidence_counts/candidate_keys 分函数分模板；多类 EXISTS 去重 distinct=14139=late1055+… |
| C18 | 返回真实 PT 原文/ID/hash 与 actual 候选一致 | real | **pass** | C3 的 8 条引用逐条回源核：review_key ∈ 我独立重算的实际候选全集(18)；corpus/mapping 均命中；order_id、doc_id、chunk_id 一致；text_pt 与语料 sanitized_text 逐字节相同；sha256(text)==content_sha256==records[rk].sanitized… |
| C19 | 源版本漂移/坏引用导致整链失败，不输出成功标记 | real | **pass** | 链路：_require_same_snapshots(d6/corpus/index) 漂移 → report.status=failed；引用审计失败 → 抛错终止、CLI 写 FAILED.json 且不产 report.json（B10 实测 exit=6，目录内仅 FAILED.json） |
| C20 | 分步接口应能支持真实 Graph 节点调用，而非事后补日志 | real | **partial** | 我按 Graph 节点方式逐个调用 resolve_capabilities→logistics_stats→logistics_candidates→logistics_retrieve→logistics_analysis→logistics_validate→build_logistics_report：全部 ok=true，产出的 late/o… |
| C21 | context 资源对象不进入 serializable state/report | real | **pass** | report.json/charts.json/events.json/plan.json 全部可被 json.loads 解析且无连接/凭据/SDK 对象串（正则查 mysql.connector\|MySQLConnection\|DorisClient\|RagFlow\|api_key\|password 命中 0）；StepResult.to… |
| C22 | 图表与报告同源；单位 BRL/百分比/百分点不混 | real | **pass** | C3 图表：bar《M16 差评率（D04 订单口径，ratio）》late=0.4742/on_time=0.0801（n_denominator 97/2597），table《订单数（count…）》late=100/on_time=2612，dataset_ref 指向 report.json#stats 与 #stats.orders；A1 月… |
| C23 | 验证实际模型未用（仅结构化 CLI 效果），不得说成人工金标或 NL 已通过 | static | **pass** | commerce_* 与 monthly_analysis 内无 llm/openai/chat/completion 调用；monthly_analysis 的 model_invoked 恒 False；报告 llm.not_invoked_by_design=true 且明写 '结构化入口成功 ≠ NL 准确率（NL 规划属 M5-03）' |
| C24 | 测试与最小必要回归（不全仓、不重跑 ETL） | real | **pass** | tests/commerce/test_facade_contracts.py 我实跑 26/26 OK（含 AST 无冻结入口断言）；tests/m4 我实跑 147/147 OK（16.5s，源码未变） |
| C25 | 旧字节归档与 old→new 索引；不覆写后再声称已归档 | real | **pass** | docs/implementation/M5-02/superseded/turn17\|turn19 与 superseded/superseded_index.json（sha e3526d18…）均在仓；归档字节与索引 sha 一致；我的所有复算/探针只写 Temp/m5_02_review/**，未动任何既有产物 |
| C26 | 报告所绑定的边界证据必须能在当前绑定源码下复现（否则须退修，不得静默重标旧数据为新调用） | real | **fail** | 用当前绑定源码跑作者原 plan 文件：C:\Users\Administrator\AppData\Local\Temp\m5_02_runs\L2_zero_2016_11.plan.json → exit=0, status=unsupported, rejected_reason=PARAM_OUT_OF_WHITELIST, 无 report… |
| C27 | 报告当前拒绝语义必须与实现一致（不得残留已撤销的旧说法） | static | **fail** | execution_report.json.strict_rejections_implemented.monthly_metrics_subset = 'METRICS_SUBSET_UNSUPPORTED（键产出固定指标集，不支持子集裁剪）'，且 execution_report.md「显式拒绝语义」段同文渲染；而实现已按 v3 允许合法 alia… |
| C28 | artifact_index 键必须是可解析的实际路径（不得用语义标签/歧义前缀代替路径） | static | **partial** | 键 'Temp/m5_02_runs/…' 与 'Temp/m5_00_probe/…' 的权威 path 实为 C:\Users\Administrator\AppData\Local\Temp\…（按项目根解析不存在）；另有键 'security_scan.json@pre' |
| C29 | 证明 R2 修复生效的当前源码证据须入 artifact_index | real | **partial** | real_runs.cases 列出 NEG_false_reviews(unsupported)，但 artifact_index 未绑定 official_20261204T200856Z/NEG_false_reviews/decision.json（该文件存在，生成于 R2 修复后） |
| C30 | 月度链零月/低n 边界证据覆盖 | real | **partial** | 作者未跑月度 missing_month_2016_11_mom / sparse_month_2016_09；我实跑：K00 2016-11 查询 0 行且不崩、NULL 正确；K01 2016-09 sparse（revenue 134.97/1 单、coverage_status=sparse、comparable=0） |
| C31 | root 并行 pro C 契约边界审计证据：独立核 SHA 并复现（不照抄） | real | **pass** | 实算四件：Temp/m5_contract_boundary_audit/audit.json=2780e458f281c40514a20605be27320c8e02b72a498ade07654118d1ac1493b3(9517B)、audit.md=79fd00361b5527c464603f71e9807f2080a50730a3d36a7e… |
| C32 | 以 00 已批验证器（docs/implementation/M5-00/tools/validate_contracts.py）作独立 oracle 复现 12 变体 + X1 | real | **pass** | 审批者自写探针 Temp/m5_02_review/probe_review2.py（不引用 C 的 probe.py），逐例调用 00 已批 _check/check_x_if_then/check_chain_intent/check_cross_field：V01/V01b/V02/V03/V04/V05/V06/V07/V08/V09/V10/… |
| C33 | 对照校准：证明上述差异不是探针假阳性（02 在别处确实严格） | real | **pass** | 10 例对照：K01 monthly ready 缺 key/months → 双方拒（00 R1 / 02 MISSING_KEY_AND_MONTHS）；K02 metrics_monthly 元素非字符串 → 双方拒（BAD_METRICS_MONTHLY）；K03 months 非数组 → 双方拒（BAD_MONTHS）；K04 states … |
| C34 | F1 核：物流链携带 window 是否被接受但从未应用（静默丢用户条件并保留到 plan/报告） | real | **fail** | 探针 Temp/m5_02_review/probe_f1.py：logistics ready + params.window={start:2018-01-01,end_exclusive:2018-08-01} → validate_query_plan 接受；logistics_spec() 得 window_start=None/window… |
| C35 | F1 核：compare 内 score_band 等未执行筛选是否被透传并保留 | real | **fail** | logistics ready + params.compare.group_a.score_band='bad' → 02 接受且原样保留（02_params.compare.group_a.score_band='bad'）；logistics_spec() 得 spec_score_values=[]；渲染 SQL 无 score 过滤（sql_… |
| C36 | 区分『公共层能力不足』与『02 未转发』 | real | **pass** | M4 公共层具备窗口能力：EvidenceFilterSpec 有 window_start/window_end 字段；m4_doris_client.render_template 支持 WINDOW_START/WINDOW_END 槽；实测把 window_start/window_end 传入同一 spec 后渲染 SQL 出现『o.purc… |
| C37 | X1：question_raw 非字符串时入口是否结构化拒绝 | real | **fail** | 02 抛 TypeError:'int' object is not subscriptable（services/commerce_contracts.py L218 `plan["question_raw"][:500]`），非 CommerceRefused；services/commerce_facade.py L137 的 `except C… |
| C38 | 报告面是否声明未执行/被改写的内容 | static | **fail** | build_logistics_report 的 limitations 为静态三条（M16 口径 / ≤800 索引覆盖分列 / 全量原文非空未投影），stats 键为 late/on_time/delta/orders，evidence 键为 review_citations/coverage；均无 window / score_band / 被截… |
| C39 | review-1 证据未漂移（未变证据按 SHA 复用，不重做数字/引用审查） | real | **pass** | review-1 的 39 条指纹逐条复算：0 漂移；被审 execution_report.json 仍为 ed32aa48588de0b101aecbc3aad4cb58e2869d12c9c02218985146c592095be3（23631B）；services/commerce_contracts.py=e12d71a8…、commerce… |
| C40 | 本轮审批未改动生产/作者产物 | real | **pass** | 被审 38 条 artifact_index 逐条复算 0 不一致；M5_pre_dispatch_snapshot 93 项 0 改动；M5_snapshots/M5-02/review1 62 项 0 改动；本轮全部写入仅限 docs/implementation/reviews/{M5-02_review.json,.md,history/} 与… |
| C41 | 本轮报告当前字节 = root 给定 SHA；同源 MD 与发布扫描绑定一致 | real | **pass** | 实算 docs/implementation/M5-02/execution_report.json = d3d1ca1f349b6534118ddcfba84724a881246e12122ab13a553e642011c08f10（23672 B，与 root 下发值一致）；execution_report.md = bc12f696a5b756f… |
| C42 | 内层 artifact_index 每条 path/sha/bytes 实算 + deliverables/artifacts/pinned 绑定 | real | **pass** | artifact_index 39 条逐件实算：0 不一致（含 5 个新 run report 与 4 个 NEG decision 与 window_control_check.py）；deliverables.new_modules_v1 5 条实算一致（contracts da894f21…、facade 1722482e…、reports 6a… |
| C43 | 外层 root 快照（review1 62 条）复算，识别真实改动面 | real | **pass** | 62 条复算：8 条变化（M5-02/execution_report.json/.md、publication_scan.json、security_scan.json、superseded/superseded_index.json、services/commerce_contracts.py、services/commerce_facade.py… |
| C44 | 未变证据按 SHA 复用：93 项保护基线 / 00-01 产物 / 冻结用例 / 一致性工具 | real | **pass** | M5_pre_dispatch_snapshot 93 项复算：0 改动；M5-00/execution_report.json 32e4cd4e…、M5-01/execution_report.json 1d4657b8…、M5-00_review.json dbfdf0fe…、M5-01_review.json fff998d1…、developm… |
| C45 | 入口统一 schema 闸真实拒绝 12 类标准契约非法输入 + X1 数字 question | real | **pass** | 复用上轮探针 Temp/m5_02_review/probe_review2.py 对当前 validator 复跑：V01/V01b/V02/V03/V04/V05/V06/V07/V08/V09/V10/V11/V12 与 X1 全部 02=refused(code=SCHEMA_CONFORMANCE)，00 侧同判拒；对照 K01..K07 仍… |
| C46 | 规范化输出本身也合法（root 本轮明确要求） | real | **fail** | 对含 metrics_monthly 的月度计划，规范化输出经 00 验证器复核报 '$.params.metrics_monthly_resolved: additionalProperties violation'；把系统自身产出的 normalized plan 再喂回 validate_query_plan → refused(SCHEMA_C… |
| C47 | 不得截断/替换/丢字段把非法变合法；合法输入不被改坏 | real | **pass** | 12 例 + X1 全部走到『拒绝』而非改写：拒绝发生在 schema 闸，未见任何 case 由非法变合法；校验前后调用方 plan 对象未被改写（input_unmutated=true，contracts L103-105 深拷贝 params） |
| C48 | R2 与 alias 子集不回归 | real | **pass** | 当前 validator：logistics needs_reviews=false → NEEDS_REVIEWS_REQUIRED；缺失 → NEEDS_REVIEWS_REQUIRED；true → 接受；monthly alias 子集 [revenue_month] 与 [revenue_month,category_share] → 接受；… |
| C49 | 合法 window 确实传入 spec、统计 SQL、候选/检索 | real | **pass** | L5 spec: window_start=2018-07-01 / window_end=2018-08-01；渲染核：stats 模板含 purchase_ts（TRUE）、candidate_keys_sql 含 purchase_ts（TRUE）、indexed_keys_sql 含（TRUE）、candidate_counts_sql 含（T… |
| C50 | requested/applied filters 与实际一致 | real | **pass** | 5 个新 run 的 stats._filters：requested 与 applied 的 months/states/categories/window 逐项相等，rejected=[]；L4 requested categories=[watches_gifts,health_beauty] 与 applied=[health_beauty,w… |
| C51 | 非法额外 score_band / window.inclusive 在入口拒绝 | real | **pass** | V01（compare.group_a.score_band）与 V01b（compare.group_c）、V02（window.inclusive）→ 均 refused(SCHEMA_CONFORMANCE)，与 00 判定同拒 |
| C52 | months/window 冲突显式处理 | real | **partial** | 当前语义：months 与 window 同时给出时两者都进入 spec（purchase_ym AND purchase_ts 交集），并在 _filters 同时披露；矛盾组合（months=2018-07 + window=2018-08-01..09-01）被接受、无显式冲突提示，交集为空将产出零 cohort |
| C53 | 5 个新 run 的声明与实际产物、源/输入/时钟/版本对得上 | real | **pass** | real_runs.cases 的 report_sha256 与 artifact_index 条目与磁盘实际文件三者一致（L1 cf413632…、L2.r2 6a387ffd…、L3.r2 4453e2df…、L4.r2 7a23b3b2…、L5 613122e8…）；status/limitations_n/统计头与报告内声明一致（L1 0.4… |
| C54 | 窄窗关键数字用独立源/控制 SELECT 核（不拿被测模板自产 expected） | real | **pass** | 本人自写 SQL（不经 M4 模板/渲染器）：SP + purchase_ts∈[2018-07-01,2018-08-01) → late 97/46、on_time 2597/208、late_full 100、on_time_full 2612；候选计数（加 late/on_time 组限制，口径对齐 M4）→ 2703/18/18；与 L5/L… |
| C55 | 旧 v3 与所有旧绑定公开结果精确字节有归档，不得重标旧数据为新调用 | real | **pass** | superseded/superseded_index.json 新增 review2_b15_archive（at 2026-12-05T04:45:33Z，reason 记 M5-02-review-2 B1..B5），archived 61 条逐件 sha 复核 61/61 一致；归档的 execution_report.v3.json 实算 =… |
| C56 | 负例产物：当前源码可复现且与报告声明一致 | real | **partial** | 用当前源码复跑 3 个 NEG plan：NEG_states_on_monthly(OUT_OF_SCOPE_FIELD)、NEG_wrong_intent_key(PARAM_OUT_OF_WHITELIST) 与绑定件语义一致；但 NEG_unsupported_metric 绑定件声明 METRIC_NOT_AVAILABLE，当前源码实产 P… |
| C57 | 必要回归实况与报告测试声明一致 | real | **fail** | 实跑：python tests/commerce/test_facade_contracts.py → Ran 28 tests OK；import 后收集 → 42 tests；tests/m4 → 147 tests OK（源码未变，按 SHA 复用成立）。但报告 tests.result 称『commerce 26/26 OK（本轮实跑）』，与 … |
| C58 | 发布扫描/时钟/版本链自洽 | real | **pass** | security_scan.json（pre）at 04:53:11Z、39 文件扫描 0 findings、index 内 security_scan.json@pre = e3e07a9b…；publication_scan.json（post）at 04:53:12Z、report_binding = 报告与 MD 当前 sha；报告 secur… |
| C59 | 本轮范围纪律：无 SQL/RAG 重放 POST、无 KB 写入、未读 acceptance 内容、未跑全仓 | real | **pass** | 我的复算仅执行只读 SELECT（execute_m4，statement_type=SELECT）+ 入口层拒绝复跑（DB-free）；无 POST、无 RAG 检索重放、无 KB 写入；acceptance/cases.json 仅计算 SHA 未读内容；回归仅 commerce/m4 两个套件 |
| C60 | 本轮报告当前字节 = root 给定 SHA；执行者身份取新 pro 回执（旧作者身份不得套用到 v5） | real | **pass** | 实算 docs/implementation/M5-02/execution_report.json = f18eaea19767e55bf5b9a6b9fc934428d49de4a41843734849dc1139ea283453（148670 B，report_version=5，generated 2026-12-05T05:22:35Z，与文… |
| C61 | 真实当前 artifact_index 逐 path/sha/bytes 程序化复算 | real | **pass** | 154 条逐件实算：0 不一致（sha256+bytes 全等）；另 96 个案例级 output/input 绑定逐件核：case entry sha == index sha == 磁盘实际，0 不一致；15 个案例的 source_version SHA 与当前 5 个源文件逐一相符（0 不符） |
| C62 | 本轮 7 正例 / 8 负例：源、输入、时钟、版本、状态逐项对得上 | real | **pass** | 7 正例（L1/L2/L3/L4/L5/M1a/M1b）case_counts=positive 7（5 complete_verified + 2 partial）；每例含 command/exit_code/UTC started-finished/source_version(5 SHA)/input_plan sha/outputs 逐件 sh… |
| C63 | B1 关闭核：旧 official 产物仅历史、不再称 18/current；真正新文件逐件入索引 | real | **pass** | real_runs.run_versions 仅 4 键：current_runs=本轮全新目录 runs_v5_20261205T051658Z（冻结源码实跑 15 例）；official_20261204T200856Z=『turn17 期（R2 修正前）历史字节——仅历史』；official2_…=turn19 期 alias 轮历史；offic… |
| C64 | B2 关闭核：当前语义表无旧 subset 拒绝 / E4 收紧说法（仅历史区可引旧句） | static | **pass** | strict_rejections_implemented.monthly_metrics_subset 现为真实当前语义（合法 alias 子集放行；超出 intent → 业务层 METRIC_NOT_AVAILABLE、decision 层按现行映射 PARAM_OUT_OF_WHITELIST 两层分列；未知 alias/内部 ID → 入口 … |
| C65 | B6 关闭核：normalize(valid) 过 00 契约、再喂回入口成功且等价、params 无未知项、解析元数据只在 step/report | real | **pass** | 自写探针 probe_r4_b6.py（5 个用例：00 monthly_compare 原样例 / 同例去掉 metrics 字段 / revenue-only 子集 / alias 对 / logistics 官方样例）逐例：normalize 后经 00 已批验证器全量复核（_check+x-if-then+链-意图+跨字段）0 错误；param… |
| C66 | B7 关闭核：测试完整实跑（两种方式）、unittest.main 位于所有类之后、含新增 14 schema + 6 normalize 用例 | real | **pass** | 本人实跑：python -X utf8 -m unittest discover -s tests/commerce -p "test_facade*.py" → Ran 48 tests OK；python -X utf8 tests/commerce/test_facade_contracts.py → Ran 48 tests OK；文件结构复核… |
| C67 | 入口统一 schema 闸真实拒绝 12 类标准契约非法输入及 X1 数字 question | real | **pass** | 复用上轮探针 Temp/m5_02_review/probe_review2.py 对当前 validator 复跑：V01/V01b/V02/V03/V04/V05/V06/V07/V08/V09/V10/V11/V12 + X1 共 13 例全部 refused(SCHEMA_CONFORMANCE)，00 侧同判拒；10 例对照维持（K01..K… |
| C68 | R2 与 alias 子集不回归 | real | **pass** | 当前 validator：needs_reviews=false / 缺失 → NEEDS_REVIEWS_REQUIRED（两例复算一致）；合法 alias 子集与对子放行（M1b/M1a 实跑通过，报告三列真实保留）；未知 alias/内部 ID → 入口 SCHEMA_CONFORMANCE 拒；monthly 带 states/window →… |
| C69 | 合法 window 确实传入 spec、统计 SQL、候选/检索；requested/applied filters 与实际一致 | real | **pass** | 新 facade 仍含 spec.window_start 接线与 report_filters；L5（SP + [2018-07-01,2018-08-01)）实跑 complete_verified，报告 stats._filters requested==applied、rejected=[]，coverage 2703/18/18；本人自写 S… |
| C70 | 非法额外 score_band / window.inclusive 入口拒绝；months/window 冲突显式处理 | real | **partial** | V01（compare.group_a.score_band）与 V02（window.inclusive）→ refused(SCHEMA_CONFORMANCE)；NEG_bad_schema_window_extra 实跑 decision=unsupported/PARAM_OUT_OF_WHITELIST（业务层 SCHEMA_CONFORM… |
| C71 | NEG 错误码分层：以新 decision 实际值为准，区分 CommerceRefused.code 与 Decision.rejected_reason | real | **pass** | 8 负例逐例本人复算业务层码与报告 error_layers.validate_layer_commerce_refused.code 完全一致（NEEDS_REVIEWS_REQUIRED×2、SCHEMA_CONFORMANCE×3、METRIC_NOT_AVAILABLE、CHAIN_PARAM_MISMATCH、KEY_INTENT_MISMA… |
| C72 | 旧 v3 与所有旧绑定公开结果精确字节有归档，不重标旧数据为新调用 | real | **pass** | history 区逐 turn 标注历史字节（turn17 v1 报告 ef6a9fd1…、turn18 v2 d594a397…、turn19 v3 ed32aa48…、turn20 v4 d3d1ca1f…，各带 sha/bytes）；superseded/turn20/manifest.json（sha a042ac03…=声明）archived… |
| C73 | 历史原件与当前证据不混标；数据/源码分层 | static | **pass** | history 区 record_type 自述『历史区（明确历史字节；不属于本轮当前证据面）』，逐 turn 分列 report/runs_dir_note；当前 artifact_index 154 条全为当前面（源码、契约、样例、KB 指针、数据清单、本轮 15 例逐件产物与输入）；v2 旧句单列 v2_legacy_claims_quoted … |
| C74 | JSON→MD 同源；schema/window/applied filters/48 计数如实 | real | **pass** | MD 内计数：SCHEMA_CONFORMANCE 7、schema 7、window 9、_filters 3、applied 7、requested 10、'48' 6、'15 例' 1、turn17 2、history 1、METRIC_NOT_AVAILABLE 4；E4 0、'26/26' 0；MD 与 JSON 由同一 dict 渲染（报告… |
| C75 | 未变证据核 SHA 后复用（93 基线 / 00-01 / 冻结 cases / m4 公共面） | real | **pass** | M5_pre_dispatch_snapshot 93 项复算 0 改动；M5-00/M5-01 报告与 review、development/cases.json 73454696…、acceptance/cases.json 343f3ecf…（仅取 SHA 未读内容）、00 契约 24bd0c91… 均未变；报告 pinned_byte_iden… |
| C76 | 范围纪律：只审实际变化与必要回归；无 SQL/RAG 重放 POST、无 KB 写入、未读 acceptance 内容 | real | **pass** | 本轮我的复算：只读 SELECT（execute_m4，SELECT）+ 入口层拒绝复跑（DB-free）+ 测试套件实跑；无 POST、无 RAG 检索重放、无 KB 写入；acceptance 仅计算 SHA；未跑全仓回归 |
| C77 | B3/B4/B5 未变逻辑：核 SHA/diff 后复用，不重复旧全文审 | real | **pass** | B3：schema 闸复用上轮探针复跑仍 12/12+X1 拒绝（当前 contracts sha 832f7103…）；B4：window 接线与 report_filters 仍在当前 facade（sha 1257ccba…）且 L5 实跑窗口生效；B5：X1 → SCHEMA_CONFORMANCE 结构化拒绝（无 TypeError） |
| C78 | 剩余非阻断项现状（沿用 review-3 N1/N4/N10/N12/N13） | static | **partial** | N1 仍存：索引 1 处语义化键（security_scan.json@pre）；N4：月度 report.status 仍由 build_monthly_report 固定（commerce_reports.py 已无硬编码，facade 侧仍在）；N10 仍存：facade clarify 分支的 MISSING_MONTH/AMBIGUOUS_M… |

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
- **C41** 本轮报告当前字节 = root 给定 SHA；同源 MD 与发布扫描绑定一致 → `pass`（real）
  - 证据：实算 docs/implementation/M5-02/execution_report.json = d3d1ca1f349b6534118ddcfba84724a881246e12122ab13a553e642011c08f10（23672 B，与 root 下发值一致）；execution_report.md = bc12f696a5b756f28d819ff048454892751c6eccfed6aec1ef7a5ec2acef6170（5750 B）；publication_scan.report_binding 同两值；security_scan e3e07a9b…（index 内 security_scan.json@pre 同值）
  - 说明：report_version=4；generated_at_utc=2026-12-05T04:53:12Z（文件 mtime 12:53:12 本地，UTC+8 换算一致）。
- **C42** 内层 artifact_index 每条 path/sha/bytes 实算 + deliverables/artifacts/pinned 绑定 → `pass`（real）
  - 证据：artifact_index 39 条逐件实算：0 不一致（含 5 个新 run report 与 4 个 NEG decision 与 window_control_check.py）；deliverables.new_modules_v1 5 条实算一致（contracts da894f21…、facade 1722482e…、reports 6aca80a9…、CLI c3810878…、tests 0b872e86…）；artifacts.report_generator_v4 sha a43be721… 实算一致；pinned superseded_ledger 596fa976… = 当前 superseded_index.json 实算
  - 说明：键↔路径表述问题仍在（见 N1）。
- **C43** 外层 root 快照（review1 62 条）复算，识别真实改动面 → `pass`（real）
  - 证据：62 条复算：8 条变化（M5-02/execution_report.json/.md、publication_scan.json、security_scan.json、superseded/superseded_index.json、services/commerce_contracts.py、services/commerce_facade.py、tests/commerce/test_facade_contracts.py），其余 54 条未变
  - 说明：外层快照为 v3 时点快照，已被本轮真实改动超越；旧字节由 superseded/turn19_review2 归档（见 C55）。
- **C44** 未变证据按 SHA 复用：93 项保护基线 / 00-01 产物 / 冻结用例 / 一致性工具 → `pass`（real）
  - 证据：M5_pre_dispatch_snapshot 93 项复算：0 改动；M5-00/execution_report.json 32e4cd4e…、M5-01/execution_report.json 1d4657b8…、M5-00_review.json dbfdf0fe…、M5-01_review.json fff998d1…、development/cases.json 73454696…、acceptance/cases.json 343f3ecf…（仅取 SHA 未读内容）、tools/consistency_check.py 7c0fb9e3… 均未变
  - 说明：本轮未重跑 ETL/未读 acceptance 期望/未动 KB 与数据。
- **C45** 入口统一 schema 闸真实拒绝 12 类标准契约非法输入 + X1 数字 question → `pass`（real）
  - 证据：复用上轮探针 Temp/m5_02_review/probe_review2.py 对当前 validator 复跑：V01/V01b/V02/V03/V04/V05/V06/V07/V08/V09/V10/V11/V12 与 X1 全部 02=refused(code=SCHEMA_CONFORMANCE)，00 侧同判拒；对照 K01..K07 仍拒、K08/K09/K10 仍接受
  - 说明：实现：services/commerce_contracts.py L36-43 _schema_gate() 只读加载 00 原件 config/contracts/commerce_m5/query_plan.contract.json 并以 importlib 复用 00 已批验证器 _check（L30-33），违例抛 SCHEMA_CONFORMANCE；闸位于 L102，早于任何业务规则。
- **C46** 规范化输出本身也合法（root 本轮明确要求） → `fail`（real）
  - 证据：对含 metrics_monthly 的月度计划，规范化输出经 00 验证器复核报 '$.params.metrics_monthly_resolved: additionalProperties violation'；把系统自身产出的 normalized plan 再喂回 validate_query_plan → refused(SCHEMA_CONFORMANCE)
  - 说明：normalized params keys = [metrics_monthly, metrics_monthly_resolved, months, needs_reviews]；00 契约 params 为 additionalProperties:false 且不含 metrics_monthly_resolved。输入未被改写（input_unmutated=true），但输出越界——见 B6。
- **C47** 不得截断/替换/丢字段把非法变合法；合法输入不被改坏 → `pass`（real）
  - 证据：12 例 + X1 全部走到『拒绝』而非改写：拒绝发生在 schema 闸，未见任何 case 由非法变合法；校验前后调用方 plan 对象未被改写（input_unmutated=true，contracts L103-105 深拷贝 params）
  - 说明：question_raw 截断（V09）、params null 折叠（V08）、evidence_policy 替换（V05/V06）、顶层未知键丢弃（V10）四条改写路径已随 schema 闸关闭（该 12 例先被拒，不再进入改写分支）。
- **C48** R2 与 alias 子集不回归 → `pass`（real）
  - 证据：当前 validator：logistics needs_reviews=false → NEEDS_REVIEWS_REQUIRED；缺失 → NEEDS_REVIEWS_REQUIRED；true → 接受；monthly alias 子集 [revenue_month] 与 [revenue_month,category_share] → 接受；未知 alias/内部 ID → SCHEMA_CONFORMANCE 拒；monthly 带 states/window → CHAIN_PARAM_MISMATCH 拒
  - 说明：5 个新 run 的 plan.params.needs_reviews 均为 true（R2 合法形态），其中 L2.r2/L3.r2/L4.r2 为旧 needs_reviews=false 产物的当前源码重跑版。
- **C49** 合法 window 确实传入 spec、统计 SQL、候选/检索 → `pass`（real）
  - 证据：L5 spec: window_start=2018-07-01 / window_end=2018-08-01；渲染核：stats 模板含 purchase_ts（TRUE）、candidate_keys_sql 含 purchase_ts（TRUE）、indexed_keys_sql 含（TRUE）、candidate_counts_sql 含（TRUE）；L5 报告 sql_refs[0] 的 WHERE 实含『o.purchase_ts >= \'2018-07-01 00:00:00\' AND o.purchase_ts < \'2018-08-01 00:00:00\'』
  - 说明：实现：services/commerce_facade.py L343-345 logistics_spec() 写 spec.window_start/window_end；M4 公共层 EvidenceFilterSpec.window_start/end 与 render_template WINDOW 槽原生支持（上一轮已独立验证）。
- **C50** requested/applied filters 与实际一致 → `pass`（real）
  - 证据：5 个新 run 的 stats._filters：requested 与 applied 的 months/states/categories/window 逐项相等，rejected=[]；L4 requested categories=[watches_gifts,health_beauty] 与 applied=[health_beauty,watches_gifts]（集合相同、顺序不同）；L5 requested window={2018-07-01,2018-08-01}=applied
  - 说明：实现：facade L349-365 report_filters() 按实际 spec 计算 applied（不照抄 input），并在窗口未接线时追加 rejected 说明。
- **C51** 非法额外 score_band / window.inclusive 在入口拒绝 → `pass`（real）
  - 证据：V01（compare.group_a.score_band）与 V01b（compare.group_c）、V02（window.inclusive）→ 均 refused(SCHEMA_CONFORMANCE)，与 00 判定同拒
  - 说明：不再透传到 plan/指纹面；对照：合法 window 仍放行并被应用（C49/C50）。
- **C52** months/window 冲突显式处理 → `partial`（real）
  - 证据：当前语义：months 与 window 同时给出时两者都进入 spec（purchase_ym AND purchase_ts 交集），并在 _filters 同时披露；矛盾组合（months=2018-07 + window=2018-08-01..09-01）被接受、无显式冲突提示，交集为空将产出零 cohort
  - 说明：无任何条件被丢弃（applied==requested），故非静默丢条件；但『冲突』未被显式识别或声明——见 N12。
- **C53** 5 个新 run 的声明与实际产物、源/输入/时钟/版本对得上 → `pass`（real）
  - 证据：real_runs.cases 的 report_sha256 与 artifact_index 条目与磁盘实际文件三者一致（L1 cf413632…、L2.r2 6a387ffd…、L3.r2 4453e2df…、L4.r2 7a23b3b2…、L5 613122e8…）；status/limitations_n/统计头与报告内声明一致（L1 0.4742/0.0801/39.4134/3；L2 null×3/4；L3 1.0000/null/null/4；L4 0.6148/0.0843/53.0467/3；L5 同 L1/3）；5 份产物均含新 facade 的 stats._filters（旧源码无此结构）→ 确为当前源码产物；generated 04:51:05–04:51:12Z 早于报告 04:53:12Z；corpus 9b660bc6…/index b80e9cc0… 五份一致
  - 说明：kb_version=None 与前轮一致（KB 未加载，未写 KB）。
- **C54** 窄窗关键数字用独立源/控制 SELECT 核（不拿被测模板自产 expected） → `pass`（real）
  - 证据：本人自写 SQL（不经 M4 模板/渲染器）：SP + purchase_ts∈[2018-07-01,2018-08-01) → late 97/46、on_time 2597/208、late_full 100、on_time_full 2612；候选计数（加 late/on_time 组限制，口径对齐 M4）→ 2703/18/18；与 L5/L1 报告 0.4742/0.0801/39.4134、coverage 2703/18/18 逐项一致
  - 说明：我首轮独立候选查询未加 logistics 组限制得 2706，差异已定位为口径（3 条评论属既非 late 也非 on_time 组订单），加组限制后与报告一致；未使用作者自带的 window_control_check.py 作为结论依据（仅核其被索引并实算 SHA）。
- **C55** 旧 v3 与所有旧绑定公开结果精确字节有归档，不得重标旧数据为新调用 → `pass`（real）
  - 证据：superseded/superseded_index.json 新增 review2_b15_archive（at 2026-12-05T04:45:33Z，reason 记 M5-02-review-2 B1..B5），archived 61 条逐件 sha 复核 61/61 一致；归档的 execution_report.v3.json 实算 = ed32aa48588de0b101aecbc3aad4cb58e2869d12c9c02218985146c592095be3（= review-2 实际审过的字节）；旧 official/official2 全部 run 产物按原字节归档于 superseded/turn19_review2/runs/；归档时刻 04:45:33Z 早于新跑 04:51Z（先存档后新跑）
  - 说明：旧源码（turn17/turn18/turn19）与旧报告 v1/v2/v3 均保留原字节。
- **C56** 负例产物：当前源码可复现且与报告声明一致 → `partial`（real）
  - 证据：用当前源码复跑 3 个 NEG plan：NEG_states_on_monthly(OUT_OF_SCOPE_FIELD)、NEG_wrong_intent_key(PARAM_OUT_OF_WHITELIST) 与绑定件语义一致；但 NEG_unsupported_metric 绑定件声明 METRIC_NOT_AVAILABLE，当前源码实产 PARAM_OUT_OF_WHITELIST（schema 闸先于 metrics 白名单检查）→ 不一致；NEG_false_reviews 的输入 plan（false_reviews.plan.json）已从 OS 临时目录移除，仅存 decision.json
  - 说明：4 个 NEG decision.json 仍绑定旧 official 目录路径（其中 NEG_false_reviews 为本轮重写的新字节）——见 B1 residual。
- **C57** 必要回归实况与报告测试声明一致 → `fail`（real）
  - 证据：实跑：python tests/commerce/test_facade_contracts.py → Ran 28 tests OK；import 后收集 → 42 tests；tests/m4 → 147 tests OK（源码未变，按 SHA 复用成立）。但报告 tests.result 称『commerce 26/26 OK（本轮实跑）』，与 28/42 均不符；且新 schema 闸测试类 TestSchemaGateVariants 定义在 L324，位于 L319 的 if __name__=='__main__' 之后 → 脚本方式根本不收集执行
  - 说明：即本轮新增的 14 项闸测试在项目唯一可用调用方式（脚本；.venv 无 pytest，unittest discover 因缺 __init__.py 不可用）下永不执行——见 B7。
- **C58** 发布扫描/时钟/版本链自洽 → `pass`（real）
  - 证据：security_scan.json（pre）at 04:53:11Z、39 文件扫描 0 findings、index 内 security_scan.json@pre = e3e07a9b…；publication_scan.json（post）at 04:53:12Z、report_binding = 报告与 MD 当前 sha；报告 security_scan_chain 内嵌 pre 扫描真实值且不回写自指
  - 说明：未发现自指 hash 或时间倒挂。
- **C59** 本轮范围纪律：无 SQL/RAG 重放 POST、无 KB 写入、未读 acceptance 内容、未跑全仓 → `pass`（real）
  - 证据：我的复算仅执行只读 SELECT（execute_m4，statement_type=SELECT）+ 入口层拒绝复跑（DB-free）；无 POST、无 RAG 检索重放、无 KB 写入；acceptance/cases.json 仅计算 SHA 未读内容；回归仅 commerce/m4 两个套件
  - 说明：全部复算产物落在 Temp/m5_02_review/**；未改生产/输入/配置/服务/权限/KB/global。
- **C60** 本轮报告当前字节 = root 给定 SHA；执行者身份取新 pro 回执（旧作者身份不得套用到 v5） → `pass`（real）
  - 证据：实算 docs/implementation/M5-02/execution_report.json = f18eaea19767e55bf5b9a6b9fc934428d49de4a41843734849dc1139ea283453（148670 B，report_version=5，generated 2026-12-05T05:22:35Z，与文件 mtime 一致）；报告 executor.identity_source=runtime/M5-02_fresh_pro_dispatch.json（hub-13-mx9yc6c2 / session-b280f3f9-eb9b-4e60-b32b-7862c486beda / pro / glm-5.3-flash / yijing），completion 回执 M5-02_fresh_pro_completion.json status=done endedAt 05:23:48Z
  - 说明：runtime/M5-02_executor_transfer.json 实读：old_session=session-da2c37a1…closed_turn=20 退役、new_session=session-b280f3f9…、old_report_sha256=d3d1ca1f…、review_id=M5-02-review-3；旧作者身份未被套用到 v5。
- **C61** 真实当前 artifact_index 逐 path/sha/bytes 程序化复算 → `pass`（real）
  - 证据：154 条逐件实算：0 不一致（sha256+bytes 全等）；另 96 个案例级 output/input 绑定逐件核：case entry sha == index sha == 磁盘实际，0 不一致；15 个案例的 source_version SHA 与当前 5 个源文件逐一相符（0 不符）
  - 说明：键↔路径表述仅剩 1 处语义化键（security_scan.json@pre），见 N1。
- **C62** 本轮 7 正例 / 8 负例：源、输入、时钟、版本、状态逐项对得上 → `pass`（real）
  - 证据：7 正例（L1/L2/L3/L4/L5/M1a/M1b）case_counts=positive 7（5 complete_verified + 2 partial）；每例含 command/exit_code/UTC started-finished/source_version(5 SHA)/input_plan sha/outputs 逐件 sha+bytes；8 负例全 unsupported、exit 0、结构化终态；L1/L5=0.4742/0.0801/39.4134/8 引用；L2 全 NULL/4 局限；L3=1.0000/NULL/4；L4=0.6148/0.0843/53.0467；M1a=856077.86→867953.46 BRL、alias 三列齐备、normalized_params_keys=[metrics_monthly,months,needs_reviews]（无注入键）
  - 说明：5 个物流正例 plan.params.needs_reviews 全为 true（R2 合法形态）。
- **C63** B1 关闭核：旧 official 产物仅历史、不再称 18/current；真正新文件逐件入索引 → `pass`（real）
  - 证据：real_runs.run_versions 仅 4 键：current_runs=本轮全新目录 runs_v5_20261205T051658Z（冻结源码实跑 15 例）；official_20261204T200856Z=『turn17 期（R2 修正前）历史字节——仅历史』；official2_…=turn19 期 alias 轮历史；official3_…=turn20 期历史——三者均标『仅历史』并给出归档位置；全文检索『18 源码 R2 恢复后产物』『复用 18 目录』仅存于 history.v2_legacy_claims_quoted 与 superseded/ 归档
  - 说明：本轮当前面不再有任何『称旧目录为 18 源码/当前复用』的键。
- **C64** B2 关闭核：当前语义表无旧 subset 拒绝 / E4 收紧说法（仅历史区可引旧句） → `pass`（static）
  - 证据：strict_rejections_implemented.monthly_metrics_subset 现为真实当前语义（合法 alias 子集放行；超出 intent → 业务层 METRIC_NOT_AVAILABLE、decision 层按现行映射 PARAM_OUT_OF_WHITELIST 两层分列；未知 alias/内部 ID → 入口 schema 闸优先拒）并带【历史更正】标注；全文检索『METRICS_SUBSET_UNSUPPORTED/不支持子集裁剪/拒绝子集裁剪』仅出现在 history.v2_legacy_claims_quoted（2 处）与当前条目的历史更正说明内；『E4』仅出现在 review2_context.e4_restated_v3（E4 两侧均接受、唯一收紧为 E3）与 history 区；MD 内 E4 计数 0、26/26 计数 0
  - 说明：历史区明确标注『v2 期陈旧/错误表述原句，仅存本历史区与 superseded/ 归档』。
- **C65** B6 关闭核：normalize(valid) 过 00 契约、再喂回入口成功且等价、params 无未知项、解析元数据只在 step/report → `pass`（real）
  - 证据：自写探针 probe_r4_b6.py（5 个用例：00 monthly_compare 原样例 / 同例去掉 metrics 字段 / revenue-only 子集 / alias 对 / logistics 官方样例）逐例：normalize 后经 00 已批验证器全量复核（_check+x-if-then+链-意图+跨字段）0 错误；params 仅含契约白名单键、无 metrics_monthly_resolved；顶层键仅契约键；再喂回 validate_query_plan 全部接受且业务字段等价；调用方输入零改写
  - 说明：实现侧：contracts 新增 resolve_monthly_metrics（映射只进 analysis/report 元数据层），移除 params 注入；00 原件 sha 24bd0c91… 未改（未以改契约方式绕过）。
- **C66** B7 关闭核：测试完整实跑（两种方式）、unittest.main 位于所有类之后、含新增 14 schema + 6 normalize 用例 → `pass`（real）
  - 证据：本人实跑：python -X utf8 -m unittest discover -s tests/commerce -p "test_facade*.py" → Ran 48 tests OK；python -X utf8 tests/commerce/test_facade_contracts.py → Ran 48 tests OK；文件结构复核：unittest.main 位于全部类（含 TestSchemaGateVariants / TestNormalizedPlanInvariants）之后；报告 composition 与真实条数一致（Offline 5 + Fingerprint 2 + FrozenImports 1 + NormalizedPlanInvariants 6 + SchemaGateVariants 14 + ValidateReadyLogistics 20 = 48）
  - 说明：报告计数取自真实 runner 输出（discover/script 各 48/48 exit 0），非手抄；m4 147 按 SHA 复用（m4_sources_unchanged 8/8 equal=true）。
- **C67** 入口统一 schema 闸真实拒绝 12 类标准契约非法输入及 X1 数字 question → `pass`（real）
  - 证据：复用上轮探针 Temp/m5_02_review/probe_review2.py 对当前 validator 复跑：V01/V01b/V02/V03/V04/V05/V06/V07/V08/V09/V10/V11/V12 + X1 共 13 例全部 refused(SCHEMA_CONFORMANCE)，00 侧同判拒；10 例对照维持（K01..K07 拒、K08..K10 接受）
  - 说明：闸仍先于业务规则；不截断/替换/丢字段把非法变合法。
- **C68** R2 与 alias 子集不回归 → `pass`（real）
  - 证据：当前 validator：needs_reviews=false / 缺失 → NEEDS_REVIEWS_REQUIRED（两例复算一致）；合法 alias 子集与对子放行（M1b/M1a 实跑通过，报告三列真实保留）；未知 alias/内部 ID → 入口 SCHEMA_CONFORMANCE 拒；monthly 带 states/window → CHAIN_PARAM_MISMATCH 拒
  - 说明：本轮 5 个物流正例 plan.needs_reviews 全 true。
- **C69** 合法 window 确实传入 spec、统计 SQL、候选/检索；requested/applied filters 与实际一致 → `pass`（real）
  - 证据：新 facade 仍含 spec.window_start 接线与 report_filters；L5（SP + [2018-07-01,2018-08-01)）实跑 complete_verified，报告 stats._filters requested==applied、rejected=[]，coverage 2703/18/18；本人自写 SQL 独立复核同一 cohort：late 97/46、on_time 2597/208、late_full 100、on_time_full 2612、候选 2703/18/18 → 与报告 0.4742/0.0801/39.4134 逐项一致
  - 说明：独立核不使用被测模板/渲染器，也不引用作者自带的控制脚本结论。
- **C70** 非法额外 score_band / window.inclusive 入口拒绝；months/window 冲突显式处理 → `partial`（real）
  - 证据：V01（compare.group_a.score_band）与 V02（window.inclusive）→ refused(SCHEMA_CONFORMANCE)；NEG_bad_schema_window_extra 实跑 decision=unsupported/PARAM_OUT_OF_WHITELIST（业务层 SCHEMA_CONFORMANCE，本人复算一致）；months 与 window 同时给出仍为交集语义且双方披露，未见显式冲突判定
  - 说明：矛盾组合（months=2018-07 + window=2018-08）不被显式识别 → N12 沿用为非阻断。
- **C71** NEG 错误码分层：以新 decision 实际值为准，区分 CommerceRefused.code 与 Decision.rejected_reason → `pass`（real）
  - 证据：8 负例逐例本人复算业务层码与报告 error_layers.validate_layer_commerce_refused.code 完全一致（NEEDS_REVIEWS_REQUIRED×2、SCHEMA_CONFORMANCE×3、METRIC_NOT_AVAILABLE、CHAIN_PARAM_MISMATCH、KEY_INTENT_MISMATCH，8/8 match）；decision 层 rejected_reason 取新 decision.json 实际值（PARAM_OUT_OF_WHITELIST×6、OUT_OF_SCOPE_FIELD×1）
  - 说明：报告 current 语义表与 residual_risks 均如实说明『决策层统一映射为 PARAM_OUT_OF_WHITELIST，决策层细分属 03/05 消费面设计』。
- **C72** 旧 v3 与所有旧绑定公开结果精确字节有归档，不重标旧数据为新调用 → `pass`（real）
  - 证据：history 区逐 turn 标注历史字节（turn17 v1 报告 ef6a9fd1…、turn18 v2 d594a397…、turn19 v3 ed32aa48…、turn20 v4 d3d1ca1f…，各带 sha/bytes）；superseded/turn20/manifest.json（sha a042ac03…=声明）archived 74 件逐件复核 74/74 一致；superseded_index.json（sha 08985e6c…=声明，70820 B）归档条目 150 件复核 0 不一致；归档目录 turn19_review2/runs 51 件、turn20/runs_bound 65 件在库
  - 说明：旧 official/official2/official3 三个目录字节均归入历史区并指明归档位置，当前面无旧目录绑定。
- **C73** 历史原件与当前证据不混标；数据/源码分层 → `pass`（static）
  - 证据：history 区 record_type 自述『历史区（明确历史字节；不属于本轮当前证据面）』，逐 turn 分列 report/runs_dir_note；当前 artifact_index 154 条全为当前面（源码、契约、样例、KB 指针、数据清单、本轮 15 例逐件产物与输入）；v2 旧句单列 v2_legacy_claims_quoted 并注明仅存历史区
  - 说明：数据文件（corpus_manifest/review_key_map/指针）与源码分列在索引中，键名可区分。
- **C74** JSON→MD 同源；schema/window/applied filters/48 计数如实 → `pass`（real）
  - 证据：MD 内计数：SCHEMA_CONFORMANCE 7、schema 7、window 9、_filters 3、applied 7、requested 10、'48' 6、'15 例' 1、turn17 2、history 1、METRIC_NOT_AVAILABLE 4；E4 0、'26/26' 0；MD 与 JSON 由同一 dict 渲染（报告 MD sha 6b1d9587… 与 publication_scan 绑定一致）
  - 说明：MD 未出现旧 subset 拒绝/E4 收紧字样，也未出现旧测试计数。
- **C75** 未变证据核 SHA 后复用（93 基线 / 00-01 / 冻结 cases / m4 公共面） → `pass`（real）
  - 证据：M5_pre_dispatch_snapshot 93 项复算 0 改动；M5-00/M5-01 报告与 review、development/cases.json 73454696…、acceptance/cases.json 343f3ecf…（仅取 SHA 未读内容）、00 契约 24bd0c91… 均未变；报告 pinned_byte_identity.m4_sources_unchanged 8 项 equal=true（本人复核相符）
  - 说明：未重跑 ETL/147/KB；m4 147 按 SHA 复用前提成立。
- **C76** 范围纪律：只审实际变化与必要回归；无 SQL/RAG 重放 POST、无 KB 写入、未读 acceptance 内容 → `pass`（real）
  - 证据：本轮我的复算：只读 SELECT（execute_m4，SELECT）+ 入口层拒绝复跑（DB-free）+ 测试套件实跑；无 POST、无 RAG 检索重放、无 KB 写入；acceptance 仅计算 SHA；未跑全仓回归
  - 说明：全部产物落在 Temp/m5_02_review/** 与 Temp/m5_02_fresh_repair/**（作者侧），未改生产/输入/配置/服务/权限/KB/global。
- **C77** B3/B4/B5 未变逻辑：核 SHA/diff 后复用，不重复旧全文审 → `pass`（real）
  - 证据：B3：schema 闸复用上轮探针复跑仍 12/12+X1 拒绝（当前 contracts sha 832f7103…）；B4：window 接线与 report_filters 仍在当前 facade（sha 1257ccba…）且 L5 实跑窗口生效；B5：X1 → SCHEMA_CONFORMANCE 结构化拒绝（无 TypeError）
  - 说明：未重跑旧 102KB+99KB 文本审；仅按 SHA/diff 与行为复用。
- **C78** 剩余非阻断项现状（沿用 review-3 N1/N4/N10/N12/N13） → `partial`（static）
  - 证据：N1 仍存：索引 1 处语义化键（security_scan.json@pre）；N4：月度 report.status 仍由 build_monthly_report 固定（commerce_reports.py 已无硬编码，facade 侧仍在）；N10 仍存：facade clarify 分支的 MISSING_MONTH/AMBIGUOUS_METRIC 在 contracts 中仍无抛出点；N12 仍存：months×window 矛盾组合无显式冲突提示；N13 仍存：tools/gen_report_v4.py.bak 与 tools/__pycache__（1 文件）仍在库
  - 说明：均不改变本阶段验收结论（不影响拒绝语义、数字与证据绑定），留待 03/05 消费面或后续清理。

## 4. 审查方法与分列

- method_and_isolation：{"recompute_dir": "Temp/m5_02_review/**（审批者独立输出；未覆写作者或既有冻结产物）", "real_runs": "41 个计划用 .venv/Scripts/python.exe + scripts/smoke/commerce_plan_query.py 实跑（32 个边界/拒绝例 + 9 个 catalog 键），记录真实退出码（0 成功/6 fail-closed/7 拒覆写）；另以作者原 8 个 plan 文件复跑（L1 复现、L2/L3/L4 被拒）", "independent_oracle": "本人自写 SQL（不经 M4 模板）复核物流数字，并与已批 M4-05 R1 同口径数值比对；D07 已批 compare_2018_06_07.json 的月度行与本人 A1 输出逐行一致", "reused_without_rerun": "D07/M4-05 历史报告按 SHA 复核未重跑；ETL/KB/数据/权限零触碰", "not_done": "未做 NL 规划/评测（属 M5-03）；未读 evaluation/commerce/cases/acceptance 与 24 题期望；未跑全仓回归；未验证 04/05/06 的 Graph/Web（属后续阶段）；未修改任何生产/输入/配置/服务/权限/KB/global 文件"}
- round2：{"scope": "root 在 review-1 运行中登记的补充审查（契约边界纯输入审计）；同一审批身份续办，非新 job、非生产作者。", "no_rerun": "本轮不重跑 SQL/RAG/真实业务；review-1 的数字、引用回源、覆盖分列、93 基线等结论按 SHA 复核后复用（review-1 的 39 条指纹 0 漂移）。", "oracle": "00 已批验证器 docs/implementation/M5-00/tools/validate_contracts.py（sha 82ef8c2fe03bc0cf4bd7ac67a3ff2e8c0094530dab454b3f6fff4852f8e0b321）作为独立 oracle；审批者自写探针 Temp/m5_02_review/probe_review2.py、probe_f1.py、probe_win_cap.py（不引用 C 的 probe.py）。", "pro_c_audit": "root 并行 pro C 的互补审计（Temp/m5_contract_boundary_audit/{audit.json,audit.md,probe.py,probe_results.json}）已独立核 SHA 并复现其 12 项结论；C 的 probe exit 0 仅代表探针跑通，不代表 02 契约无问题。", "03_vs_02_boundary": "03 可信组装器填系统字段＝允许的显式步骤（须装配后过同一道 schema 闸）；02 作为接收完整外部 QueryPlan 的入口＝非法输入必须先拒绝，不得由 validator 自行改写/静默丢弃后称合法。"}
- round3：{"scope": "同一 flash 审批身份在 review-1 运行中登记的第三轮补充复审（producer closed20；原 spawn job 已完成，本轮同会话续审，不虚构新 job）；仅审本轮真实变化面与必要回归。", "no_rerun": "未重跑 SQL/RAG 业务链、未重放 POST、无 KB 写入；仅执行只读 SELECT（execute_m4）与入口层拒绝复跑（DB-free）；未读 acceptance 期望内容（仅取 SHA）；未跑全仓回归。", "reuse_by_sha": "93 项保护基线、00/01 报告与 review、development/acceptance 冻结用例、consistency_check 工具、review-1 的数字/引用/覆盖分列结论一律核 SHA 后复用。", "changed_surface": "外层 root 快照（review1 62 条）复算得 8 条真实变化：M5-02/execution_report.json/.md、publication_scan.json、security_scan.json、superseded/superseded_index.json、services/commerce_contracts.py、services/commerce_facade.py、tests/commerce/test_facade_contracts.py；其余 54 条未变。", "b1_b5_status": "B3/B4/B5 已关闭（B3 另有越界残留单列 B6）；B1 主体关闭但有残留（同一 run_versions 内仍保留旧错误键 + 旧 NEG 字节仍绑定）；B2 未执行（顶层/MD 旧说法未改，且本轮新语义未在报告面留痕）。", "new_findings": "B6 规范化输出不合法/自回灌被拒；B7 新增 schema 闸测试在唯一可用调用方式下不执行且报告测试计数不实。", "verdict_rule": "真实阻断未全部关闭 → changes_requested；放行由 root 决定。"}
- round4：{"scope": "第四轮复审（同一 flash 审批身份续审；原 spawn job 已完成，未虚构新 job）。作者已由 root 正式转移至新 pro session-b280f3f9…/hub-13-mx9yc6c2 CLOSED1；旧作者 session-da2c37a1… CLOSED20 退役。本轮只审 v5 的真实变化面与必要回归，未变逻辑按 SHA/diff 复用（未重复旧 102KB+99KB 全文审）。", "identity": "被审报告 v5 executor.identity_source=runtime/M5-02_fresh_pro_dispatch.json；transfer 记录 runtime/M5-02_executor_transfer.json（旧作者退役、新作者与 review-3/v4 报告 sha 对应）；completion 回执 M5-02_fresh_pro_completion.json（done，endedAt 05:23:48Z）。旧作者身份未被套用到 v5。", "no_rerun": "本轮未重跑 ETL/147/KB/RAG POST；我的复算仅只读 SELECT + 入口层拒绝复跑 + 测试套件实跑；未读 acceptance 内容（仅取 SHA）；未跑全仓回归。", "reuse_by_sha": "93 项保护基线、00/01 产物与 review、冻结用例、00 契约（24bd0c91…）、m4 公共面 8 项（报告 pinned_byte_identity.m4_sources_unchanged equal=true，本人复核相符）、review-1/2/3 的数字与引用结论按 SHA 复用。", "b_status": "review-2 B3/B4/B5 仍为已关闭（按 SHA/diff + 行为复核）；review-3 B1/B2/B6/B7 本轮经独立复核确认关闭；当前无真实阻断 → pass。", "closed_finding_ids": ["B1", "B2", "B6", "B7", "B3", "B4", "B5"], "identity_receipts_not_fingerprinted": "执行者身份来源回执（runtime/M5-02_fresh_pro_dispatch.json、M5-02_fresh_pro_completion.json、M5-02_executor_transfer.json）为本轮/转移期状态回执（status/endedAt 可变），按规则只作路径与观测值记录、不进 fingerprints；其观测值：job=hub-13-mx9yc6c2、session=session-b280f3f9-eb9b-4e60-b32b-7862c486beda、tier=pro、completion status=done endedAt=2026-12-05T05:23:48Z、transfer old=session-da2c37a1…(CLOSED20)→new=session-b280f3f9…(min turn 1)、old_report_sha256=d3d1ca1f…、review_id=M5-02-review-3。"}

**证据类别分列**

- real_new_run_by_reviewer: C09, C10, C12, C13, C14, C15, C16, C17, C18, C19, C20, C21, C22, C24, C26, C29, C30
- static_code_and_contract_read: C01, C02, C03, C04, C07, C08, C11, C23, C27, C28
- reused_by_sha_after_recheck: C05, C06
- round2_real_new_run_by_reviewer: C31, C32, C33, C34, C35, C36, C37, C39, C40
- round2_static_read: C38
- round3_real_new_run_by_reviewer: C41, C42, C43, C44, C45, C47, C48, C49, C50, C51, C52, C53, C54, C55, C56, C57, C58, C59
- round4_real_new_run_by_reviewer: C60, C61, C62, C63, C64, C65, C66, C67, C68, C69, C70, C71, C72, C73, C74, C75, C76, C77, C78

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
- B3 入口 schema 闸真实拒绝 12 类 + X1 → 成立（本人复跑 12/12 + X1 全部结构化拒绝）
- 旧 official 产物明确 turn17/R2 前历史，不再称 18/current → 部分成立（新增键已正确标注 turn17 期历史；但同一映射内 turn18_runs/current_runs 两个旧键仍称『18 源码 R2 恢复后产物』与『复用 18 目录产物』）→ B1 residual
- 当前真正新文件逐件入 artifact_index 且源/输入/时钟/版本对得上 → 成立（5 个新 run 逐件入索引、claim==index==磁盘 sha、时钟与版本一致）；但 4 个 NEG 负例仍绑定旧目录字节 → B1 residual
- 旧 v3 与所有旧绑定公开结果精确字节有归档 → 成立（归档 61 条逐件 sha 一致，归档 v3 报告字节 = ed32aa48…，归档先于新跑）
- 规范化输出也合法 → 不成立（B6）
- R2 及 alias 子集不回归 → 成立（needs_reviews false/缺失仍拒；合法 alias 子集与对子仍放行；未知 alias/内部 ID 仍拒）
- 合法 window 确实传入 spec/统计 SQL/候选检索，requested/applied 与实际一致 → 成立（四处 SQL 均含 purchase_ts；5 个 run requested==applied、rejected=[]）
- 非法额外 score_band / window.inclusive 入口拒绝 → 成立
- months/window 冲突显式处理 → 部分成立（交集语义 + 双方披露，无条件被丢弃；矛盾组合无显式冲突提示 → N12）
- 窄窗关键数字独立源/控制 SELECT 核 → 成立（本人自写 SELECT 复现 late 97/46、on_time 2597/208、候选 2703/18/18，与 L5/L1 报告一致）
- 顶层 JSON 与 MD 旧 metrics 子集拒绝/E4 说法改成真实当前语义 → 不成立（B2：两处旧说法仍在，MD 同源渲染同样旧）
- 内外层所有 path/sha/bytes 程序化复算 → 成立（内层 39/39 一致；外层复算得 8 条真实变化面）
- 未变的独立数字/引用/93 基线/原 01 与 00/冻结 cases 核 SHA 后复用 → 成立（93 项 0 改动；00/01 产物与冻结用例 SHA 未变；未重跑）
- B3/B4/B5 未变逻辑核 SHA/diff 后复用 → 成立（当前 contracts 832f7103…/facade 1257ccba… 下行为复核：12/12+X1 仍拒、window 仍接线、X1 结构化拒绝）
- B1 旧 official 仅历史、不再称 18/current；新文件逐件入索引 → 成立（run_versions 4 键语义正确；154 条索引 0 不一致；96 项 case 绑定 0 不一致；15 例 source_version 与当前源全符）
- B2 当前语义表无旧 subset/E4 说法、历史标记清楚 → 成立（旧句仅存 history 区；MD 内 E4=0、26/26=0）
- B6 normalize 合法 + 回灌成功 + 无未知项 + 00 原样例去 metrics 亦通过 → 成立（自写探针 5 用例全通过）
- B7 测试实际完整跑 48（含 14 schema + 6 normalize） → 成立（discover 与脚本两种方式本人实跑各 Ran 48 tests OK；unittest.main 位于所有类之后）
- NEG 错误码两层区分、以新 decision 实际值为准 → 成立（8/8 业务层码本人复算与报告一致；decision 层取新 decision.json 实际值）
- 历史原件 74 份精确保存、数据/源码不混标 → 成立（manifest 74/74 sha 一致；superseded_index 150 条 0 不一致；当前面无旧目录绑定）
- 窄窗关键数字独立源核 → 成立（本人自写 SELECT：late 97/46、on_time 2597/208、候选 2703/18/18，与 L5 报告一致）
- 内外层 path/sha/bytes 程序化复算 + 写后再验 64 位/current → 成立（内层 154 条 0 不一致；本 review 指纹写后复算全等）

**前轮非阻断项现状**

- N1：仍存（1 处语义化键 security_scan.json@pre）
- N4：仍存（月度 status 固定）
- N10：仍存（clarify 死码）
- N2：已随 B1/B4 修复闭环（键仍表述问题见 N1；执行事件归属见 N5 记录于 review-2）
- N3：仍存在（METRIC_NOT_AVAILABLE 原因码未映射，当前由 schema 闸先拒掩盖）
- N12：仍存（months×window 无显式冲突提示）
- N13：仍存（.bak 与 __pycache__）
- N14：已闭环（本轮 15 例输入 plan 均随产物保留于 runs_v5/inputs/）

**明确不作主张**

- 本审批不构成放行（放行由 root 决定）
- 未以代理辅助标签（label_source=agent_assisted）充当人工金标
- 未把旧 job done 当作本回合完成（作者为附着 session 续办，closed turn=19）
- 未把 M5-03..M5-07 的计划/样例当作已实现
- 未把语言生成、embedding/HTTP/API 调用次数混用于同一结论（本阶段无 LLM 路径）
- 未复用作者『按 SHA 复用旧边界产物』的做法：凡源码变更后的旧绑定，一律以当前源码实跑为准
- 本轮未重新验证 review-1 的数字/引用结论（按 SHA 复用），亦未据此推断新结论
- 本轮未重做 review-1 的数字与引用回源审查（按 SHA 复用），亦未据此推断新结论；窄窗数字为本人独立 SELECT 复核，未使用作者 window_control_check.py 的结论
- 本轮未重做 review-1 的数字与引用回源审查（按 SHA 复用）；review-4 的 pass 仅表示本阶段当前成果无真实阻断，放行由 root 决定

**审批者动作**

- 写入 docs/implementation/reviews/M5-02_review.json 与 .md（本轮新增，未覆写任何既有 review）
- 所有复算/探针输出仅落在 Temp/m5_02_review/**（含 plans/、runs/、rerun_author_plans/、oracle_results.json、probe_results.json）
- 未修改 services/、scripts/、tests/、config/、knowledge/、data/、docs/implementation/M5-02/**、任何 runtime 协调文件
- review-1 原字节已归档至 docs/implementation/reviews/history/M5-02_review_1.{json,md}（与 review-1 产物逐字节一致），再写 review-2
- review-2 原字节已归档至 docs/implementation/reviews/history/M5-02_review_2.{json,md}（逐字节一致），再写 review-3
- review-3 原字节已归档至 docs/implementation/reviews/history/M5-02_review_3.{json,md}（逐字节一致），再写 review-4

## 5. 指纹（平铺：实际路径 → 实算 sha256）

由脚本逐 Path.read_bytes() → hashlib.sha256 实算生成（全部条目全量重算，不沿用旧值）；bytes 与解析后绝对路径见 JSON `fingerprint_details`。未绑定 M5_checklist/HANDOFF/leader/m5_status 等动态协调文件，未绑定本轮状态回执，未绑定本 review 自身文件（避免自指）。

| 路径 | sha256 | bytes |
|---|---|---|
| `docs/implementation/M5-02/execution_report.json` | `f18eaea19767e55bf5b9a6b9fc934428d49de4a41843734849dc1139ea283453` | 148670 |
| `docs/implementation/M5-02/execution_report.md` | `6b1d9587c2ba306e28af6b1e020393fe9bd1dd4241b45c3089e8baa75f3d5c3c` | 12065 |
| `docs/implementation/M5-02/publication_scan.json` | `d79d068055b585dfb75be91516e03afbcdda3f76b11863b576265f24fcbffb00` | 608 |
| `docs/implementation/M5-02/security_scan.json` | `cee44a68a23ce82c112f984d3d2a543feac676e20535f94da43d5bb0bd0e62e6` | 218 |
| `services/commerce_contracts.py` | `832f7103a9ed0d1f492fd2e95692582c94f88fdbbfbc1e264d5b15fc64edf583` | 17978 |
| `services/commerce_facade.py` | `1257ccbacd39f3c61199eeecd92477d55f600c3958620eb3422b76324a5614a8` | 28622 |
| `services/commerce_reports.py` | `6aca80a9753351615c33c25ef83edf1372df53ed986aff1cbcf6013bc1b7c607` | 8769 |
| `scripts/smoke/commerce_plan_query.py` | `c381087809d598f2c8a3102f20383035cf55dbdd4eeffa1d72a884b6c16f08c0` | 3920 |
| `tests/commerce/test_facade_contracts.py` | `a637203294edb554fb3e1d6d18e516ea434df4fd3775761dda8060a8a64df861` | 24010 |
| `tests/commerce/test_knowledge_release.py` | `be7093ba911c021cbc547a8c5071ab9cc361887163b03aa895ca43e5dcd244f3` | 15567 |
| `docs/implementation/M5-02/tools/consistency_check.py` | `7c0fb9e3912122299a3de4250a2f9b8de6d331ed9d09b7551fb1663e537a9924` | 6450 |
| `docs/implementation/M5-02/tools/gen_report_v3.py` | `5a51e29286c865ebc5327a2a2965e4c7c7256fd77a1270b66b7fe8b151f578e9` | 22519 |
| `docs/implementation/M5-02/superseded/superseded_index.json` | `08985e6c10f19300fea6f75c574f800fffb863bac65b50bf38a5a3d03117553e` | 70820 |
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
| `技术文档/DSH执行任务/M5/M5_common_execute.txt` | `ac461ed724c8daf4213a1cee37d53e480977c5c76733c5c810db03fffb089256` | 3037 |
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
| `Temp/m5_02_review/probe_review2.json` | `ad409833fe139abb4ff35682dc19a2ab2c08b38ebb4c89d21a73c3b559f9b579` | 8967 |
| `Temp/m5_02_review/probe_f1.py` | `8ed2f3c90cb494d51ab71ecb70a7ef4d0fd89dd394de878e331e776f0b34ddb4` | 3717 |
| `Temp/m5_02_review/probe_f1.json` | `71e02c50932112790b24fd08edb1777f494e3aa8bc579c86d5049e3461690a86` | 2209 |
| `Temp/m5_02_review/probe_win_cap.py` | `f979158f81be8f3dacef495dc67b5f3f7968a4e1ff2d78ee21d8306a45b1d14e` | 636 |
| `docs/implementation/reviews/history/M5-02_review_2.json` | `956fb16437230bf426a71aa7dd930f98d82e0b844a578a5b2b177f1a2b9e45d1` | 79383 |
| `docs/implementation/reviews/history/M5-02_review_2.md` | `b93640b711c1b553bec89627595fdc910e8997e571ff304d7be2dd3794d1aaba` | 76424 |
| `docs/implementation/M5-02/superseded/turn19_review2/execution_report.v3.json` | `ed32aa48588de0b101aecbc3aad4cb58e2869d12c9c02218985146c592095be3` | 23631 |
| `docs/implementation/M5-02/superseded/turn19_review2/commerce_contracts.v3.py` | `e12d71a8abc47f96ea0469c0133486cfde72a629bafdceae14316afe34cb40db` | 16299 |
| `docs/implementation/M5-02/superseded/turn19_review2/commerce_facade.v3.py` | `7b872913d00e989b1c062d61365cd093885d7fd0cc13e2abbe4718a9f3dbf849` | 26484 |
| `docs/implementation/M5-02/superseded/turn19_review2/test_facade_contracts.v3.py` | `10247fb83c21d446c265b38375b9e31713b5b811e6990bbf023a215ed8efb508` | 14394 |
| `docs/implementation/M5-02/superseded/turn19_review2/runs/official_20261204T200856Z/L2_zero_2016_11/report.json` | `5009e6f8088598f64de10cc569d7600ea658d1d1e2efc5116ef3ad1d0f6e26c3` | 3628 |
| `docs/implementation/M5-02/tools/gen_report_v4.py` | `a43be7212ad46bfa6ee74e9c0f36e6dc13551511f83894960a624b155be91345` | 23087 |
| `Temp/m5_02_review/probe_r3_window.py` | `6af6ab33c29b9bda2db079d60d3499ae8c79f877fb6044f28aec52006558e881` | 4480 |
| `Temp/m5_02_review/probe_r3_window.json` | `d634528f05ef3ff0eff166852b1b5df738284e8c3beb7dc3b489d44a2e2c3c0b` | 4470 |
| `Temp/m5_02_review/probe_r3_norm.py` | `e96793710877a41ce5576672980fe720aa212baf11899fcc9406eb3333c00523` | 6357 |
| `Temp/m5_02_review/probe_r3_norm.json` | `52a63ea35334f4397b593a2c4da3ea8e0e01e67f89dc272efe2b1e703ceb3d03` | 8233 |
| `Temp/m5_02_review/probe_r3_neg.py` | `42d97219342002ae5f3e492230ce1da52f9e036c1b07e8b8e8dd0863f0eba83b` | 3318 |
| `Temp/m5_02_review/probe_r3_neg.json` | `177f3eb8e1c3561936398ac2dcc7493ac429cd85fcb03c8519a3887a48519855` | 2101 |
| `Temp/m5_02_review/rerun_neg_r3/NEG_states_on_monthly/decision.json` | `1ab040bb6746667ba8a14da9e3beeb03d697e63fe719421d8e47d3c8331d5b33` | 1903 |
| `Temp/m5_02_review/rerun_neg_r3/NEG_wrong_intent_key/decision.json` | `b13d00545b84bf7abfde1c93244f17e10341f73cbdfc10796b09f4e457eacc4a` | 1885 |
| `Temp/m5_02_review/rerun_neg_r3/NEG_unsupported_metric/decision.json` | `3ae83c002c2871890a4a7fedc148e73701b579946e53190a1d9d61bf348a8e42` | 1921 |
| `C:/Users/Administrator/AppData/Local/Temp/m5_02_runs/official3_20261205T045037Z/L1_sp_2018_07_compare/report.json` | `cf413632ec36464d49a4e5e427c990fef115112efd4a4e9f1afac32c0f62ce91` | 10949 |
| `C:/Users/Administrator/AppData/Local/Temp/m5_02_runs/official3_20261205T045037Z/L2_zero_2016_11.r2/report.json` | `6a387ffd7c34c407323fd91f42bf3afcb3ddba5b014291642933cbc0279a7f3b` | 4173 |
| `C:/Users/Administrator/AppData/Local/Temp/m5_02_runs/official3_20261205T045037Z/L3_lown_2016_09.r2/report.json` | `4453e2dfcfeed1f93ebc0b46fe93a5f610365fe19ac1b309c9bb33cd178f8308` | 4175 |
| `C:/Users/Administrator/AppData/Local/Temp/m5_02_runs/official3_20261205T045037Z/L4_multicat_full.r2/report.json` | `7a23b3b2360b3da84987ef39315ab29f7103582ff75a84dece9bacd9ef56c461` | 10981 |
| `C:/Users/Administrator/AppData/Local/Temp/m5_02_runs/official3_20261205T045037Z/L5_window_sp/report.json` | `613122e80070bbfadcf0cf276eb0ca83e7706f75b8058405e88f52854b5b0071` | 10835 |
| `docs/implementation/M5-02/superseded/turn20/manifest.json` | `a042ac03f4a6d0dd76e62c1867515d539f855ceb4121b524bae6786eedc39584` | 33758 |
| `docs/implementation/M5-02/superseded/turn20/execution_report.v4.json` | `d3d1ca1f349b6534118ddcfba84724a881246e12122ab13a553e642011c08f10` | 23672 |
| `Temp/m5_02_fresh_repair/tests_discover.log` | `42157428d029cb612404f811bac3eaa813f72f6c45bca9ce2b365daccb79f740` | 7149 |
| `Temp/m5_02_fresh_repair/tests_script.log` | `2b0c2f7684bf958fabb81209b126cc20d50fdff0f33de688a89d558e4aa38500` | 152 |
| `Temp/m5_02_review/probe_r4_b6.py` | `e23ca5ab7fcf355ce886499a3a29d3a3b96dfdbb8278d29c75adb87277c655c2` | 4369 |
| `Temp/m5_02_review/probe_r4_b6.json` | `bafc961ff3029d5e03ed4e5a50b5f052b3ed71cb5a164c7de9ac5a4aa7a56bef` | 5498 |
| `Temp/m5_02_review/sA1_hist3.py` | `75747ad59c701c5767706cca3c6d37a23efd716d2b6a9adcc6c47cc8450af8d3` | 2507 |
| `Temp/m5_02_review/sA2_sel.py` | `6bbce773e79615571d28d55f31fc34670a2472137c1aa49127f274cf5746170e` | 1776 |
| `Temp/m5_02_review/sA3_neg.py` | `4765c8d2db9a0c05ce0b83ec0aaf95b98fe4c6981052192e300a48e650ec959f` | 1761 |
| `Temp/m5_02_review/sA4_res.py` | `f611033c18976269729f10c55cef5effd807af02e7fdd0b784fdff49b57a8216` | 1142 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/pos/L1_sp_2018_07_compare/report.json` | `1803255582b646d31ed8574e7608feab7ef9799c1488fd600ac0df5375a875f5` | 10947 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/pos/L1_sp_2018_07_compare/plan.json` | `6a3e068ebb0e1523bebcd49a5bd4207f2f2c14780d28c8b8a60ca8c5cbf2b5c8` | 1091 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/inputs/L1_sp_2018_07_compare.plan.json` | `6a3e068ebb0e1523bebcd49a5bd4207f2f2c14780d28c8b8a60ca8c5cbf2b5c8` | 1091 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/pos/L2_zero_2016_11/report.json` | `83c27095c7be994ee49f67711505fee88cb6f524d295eca657538685ba9d0a66` | 4165 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/pos/L2_zero_2016_11/plan.json` | `5bfd449d577488db0c598c49c4501fa4155e9dc4f288042b29e7d483e5a04f55` | 977 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/inputs/L2_zero_2016_11.plan.json` | `5bfd449d577488db0c598c49c4501fa4155e9dc4f288042b29e7d483e5a04f55` | 977 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/pos/L3_lown_2016_09/report.json` | `64014f478c4dbc6078bd1d6052d798ee618262ea2401389145ecfe3837208e60` | 4167 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/pos/L3_lown_2016_09/plan.json` | `a881637d55cc20ceac7bf1c8ab3067d3c09a41a18dbb051429916b12b338aba6` | 973 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/inputs/L3_lown_2016_09.plan.json` | `a881637d55cc20ceac7bf1c8ab3067d3c09a41a18dbb051429916b12b338aba6` | 973 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/pos/L4_multicat_full/report.json` | `9069d423b280302f934f246a7325f9e5ae7a2ea0b30d4c9c345410ceea6135d7` | 10977 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/pos/L4_multicat_full/plan.json` | `64a32a3c6e9769fe6ab8000b6a6e2af45db55a6d7d0bc29b7797e301ee2efbbb` | 1019 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/inputs/L4_multicat_full.plan.json` | `64a32a3c6e9769fe6ab8000b6a6e2af45db55a6d7d0bc29b7797e301ee2efbbb` | 1019 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/pos/L5_window_sp/report.json` | `87a7e1ee650978a8a494aef7788c5cd9f3a173fb44cf47e0e339794afee2cc67` | 10832 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/pos/L5_window_sp/plan.json` | `5f0bed7f2c7a9b90d3fa7ee31f628e5c8af20f146e7a33503570a0b0195d38a2` | 1124 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/inputs/L5_window_sp.plan.json` | `5f0bed7f2c7a9b90d3fa7ee31f628e5c8af20f146e7a33503570a0b0195d38a2` | 1124 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/pos/M1a_monthly_compare_00_example/report.json` | `d04fdad830ecec5fcf4b86697bb5aa127df5df8fabbbb80f0733591f5257b7d2` | 21472 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/pos/M1a_monthly_compare_00_example/plan.json` | `d021215c2c8bddf4df223c99e89847a8d50bec55a139cb445cbfa906dd9f6259` | 870 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/inputs/M1a_monthly_compare_00_example.plan.json` | `9c8180969b41d0b7dbad941fc020de0c1851972e2eeb211bace85aa5b67f7721` | 894 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/pos/M1b_revenue_only/report.json` | `ffc6bcab155d291f39297f5cc3d52c2dfc5cf4afe1ce5d2a5fb1a1dc4400d254` | 21363 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/pos/M1b_revenue_only/plan.json` | `78de84d54a3402b3308ccb8b1e224cd95de2d3bd42f96d976613fd4b0ece7715` | 789 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/inputs/M1b_revenue_only.plan.json` | `78de84d54a3402b3308ccb8b1e224cd95de2d3bd42f96d976613fd4b0ece7715` | 789 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/neg/NEG_false_reviews/decision.json` | `1feb2fbdc9702178c13cbbd9cf17a2707e105ae66fc39d42d06a8be36ddc04a4` | 1978 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/neg/NEG_false_reviews/plan.json` | `fff9a4f8a2369a914c50de85ec617c28f49831943862c94934ae1603abde2360` | 814 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/inputs/NEG_false_reviews.plan.json` | `5c6727ac47f0e7ed43c40a637cbd0c8a242e3d4114c04c9541e24e9330fc5409` | 1092 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/neg/NEG_missing_reviews/decision.json` | `3eb29039a3b2e8361b224d659c40674dcfdf52a0b8449648feee0d04a190e2cc` | 1978 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/neg/NEG_missing_reviews/plan.json` | `e045acf528065c3f610752ad2f7459b8ea094c737deac8ceefe58a93e6b567bf` | 814 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/inputs/NEG_missing_reviews.plan.json` | `3a00ea057ea3b997e5caaa616e3e1fa00d72169901827291b1b6423027aa1b19` | 1065 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/neg/NEG_bad_schema_window_extra/decision.json` | `cfc2fc9c6397cf33c1e5439f1b1091519436bf0be18cd766f536c67af819e0a7` | 1999 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/neg/NEG_bad_schema_window_extra/plan.json` | `71bc99388b3e4e63c934a869d882fcc970e8b43a48bdaa09389f061080eaabb9` | 835 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/inputs/NEG_bad_schema_window_extra.plan.json` | `8720c5900afcb4460094f780a8d1276d2087ae68ef27fe6056d227de3d07677f` | 1147 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/neg/NEG_unknown_alias/decision.json` | `d3eb6717ebade48357efeb88e30e0be4034ff1144214065ee9ae0f5e15a6ed90` | 1921 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/neg/NEG_unknown_alias/plan.json` | `06d580697a7691f2d3989a748a74b8c8d9934abd1fabd704b6d30fe6f591b67e` | 757 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/inputs/NEG_unknown_alias.plan.json` | `6c909a4ad4ac7c0736af75c0cf10b633a5b6243bdfbf6f14639da5d08c9be340` | 777 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/neg/NEG_internal_id/decision.json` | `e41bcc28bf65b06299cec1dd2e4aa68a710ee6e50a5ec58570882fd5e0b9fcdc` | 1933 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/neg/NEG_internal_id/plan.json` | `99da6e1448523010a9140af1932b554c8f251adde810611a62d303825a402904` | 769 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/inputs/NEG_internal_id.plan.json` | `7e13c4f0b1275aa9f6e64f7c445cc2743b6e289a2b969a9c7c68ed45fda8bc4d` | 815 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/neg/NEG_alias_beyond_intent/decision.json` | `4b4b3ee36935e95f3401e6aa847a8db34b7fb1cf081c0dbf27f4dd25c428f952` | 1904 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/neg/NEG_alias_beyond_intent/plan.json` | `7d3a666f55488928d55bb8b114c3c9615f7c327798f5d4582d6a5e4ef95de99e` | 740 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/inputs/NEG_alias_beyond_intent.plan.json` | `040714a8e479190086c9f682cfbb596c2ed6a6beb3f24105ebfa26d36513093c` | 755 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/neg/NEG_states_on_monthly/decision.json` | `dd9fc19ee3f36c29bbc5d13f404080fa9b08cf35466ce3504183155979fa27d8` | 1903 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/neg/NEG_states_on_monthly/plan.json` | `bcd992f67b406e1671c2427da9f8fb0ef1fd724437eeb35fca3b6421287b202c` | 739 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/inputs/NEG_states_on_monthly.plan.json` | `6b52304c7ac2d5bcc4050ba83a0e48e98e86b92de3e61142bfc1bd1bf37cff8e` | 743 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/neg/NEG_wrong_intent_key/decision.json` | `77e7b70802414e404c3e9d3b7cd48aa259192604dab1cce56bf7e8b903eb52dd` | 1885 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/neg/NEG_wrong_intent_key/plan.json` | `72df48c741f0949e940557fc8bdaaa6636784965d2b218874a10f8896109410d` | 721 |
| `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z/inputs/NEG_wrong_intent_key.plan.json` | `d3322860bc731bdba9ac2f236eb02ca6ef35fcb6ce1302b6a11f420e8cf658a2` | 691 |

- 指纹条目数：131；写后机械复算：checked=131, matched=131, mismatched=0

