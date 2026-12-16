# M4-05 独立审批（M4-05-review-2）

- **verdict = pass**
- 审查时间：2026-12-04T14:59:45+00:00
- 绑定执行报告：`docs/implementation/M4-05/execution_report.json` sha256 `5f43566716d1606b9fdf3147c04e462a3d1dfae3dae546b3d883a91f9f2d0120` / 27921 bytes（report_version=3）
- 绑定业务报告：`docs/implementation/M4-05/m4_05_analysis_report.json` sha256 `57e4c4b59088f2b5c6e93c77fa65b3e26137a8587c37e652dbe0eaad615666ef` / 165498 bytes（report_version=2，真实 schema 版本）
- 审批者：独立原生 DSH 审批者（flash；非执行者；不派任务；同会话续审，原 spawn job 已完成）；job `hub-5-mx92zyog` / session `session-11d8140e-f9f0-4ac2-b833-0bb23e652a7a` / flash / MiniMax-M3.1-Flash / yijing（同会话续审，原 spawn job 已完成，未虚构新 job）
- 执行者（origin 收据）：job `hub-2-mx8hm9eq` / session `session-da2c37a1-8b36-4e57-91d3-f82b45f0edfc` / pro / glm-5.3-flash / yijing（closed turn9）

## 结论

本阶段范围内通过：R1 唯一阻断 B-01 已收口并由本审批者独立复算确认——当前业务报告 27 条内嵌 artifact_index 与磁盘逐字节一致（CLI=fc883006…/7543 为 R1 期最终 CLI），修复方式为最终源码真实 CLI 隔离重跑（exit 0、9.28s、10 case/9 边界/78 引用），非手改数值重标；旧 v2 原字节归档未倒写。必要回归已完成且范围最小（唯一源码变更 2 hunk 只触及 artifact_index 生成，不触任何计算路径；变更后 134/134 + 32/32 实测通过），变更引用的 78 条已单独独立复核 78/78 通过。现存 9 项非阻断（6 项 R1 遗留未修 + 3 项本轮登记）如实保留，其中 NB-07 为已明确登记的历史可复现性局限（旧未通过版 v2 执行报告 JSON 原字节未恢复），经独立评估不构成当前阻断，且未谎称全部旧执行 JSON 均保留。结论仅限 M4-05 本阶段；未代 root 放行 M4-06/G4 最终。

## 阻断项

**无**（blocking_findings = []）。R1 唯一阻断 B-01 已收口并经本审批者独立复算确认（见 R2-04/R2-05/R2-08/R2-09）。

## 非阻断项（9 项：6 项 R1 遗留 + 3 项本轮登记）

### NB-01｜MD 标签口径可读性（R1 遗留，未修）

- **发现**：业务 MD 冻结 10 case 表的『M16 rate』列仍是该 case 业务过滤下的整群 M16（P1=0.2117 即 2018-03 全部 delivered 订单的 D04 代表评分率），相邻『全量候选』列却是 band+logistics 过滤后的评论数（P1=881）；late 组单独率（0.6775）仍只在 JSON。
- **为何非阻断**：口径正确且在 counting_legend 与 JSON 中显式定义；本轮源码变更未触及 MD 渲染逻辑（v3 MD 与 v2 MD 逐行 diff 仅时间戳与 2 个 similarity 值），属人读呈现精度问题，非事实错误。
- **建议**：MD 表头/表注改写为『M16 rate（该 case 业务过滤整群，订单级 D04 代表评分）』，并补 late/on_time 两列。

### NB-02｜MD 渲染小节标签（R1 遗留，未修）

- **发现**：MD『空候选/零索引路径：…』一行仍把 B1_global（request_sent=True，800 候选正常检索）列入，源于渲染器对所有含 retrieval_proof 的条目一律拼接。
- **为何非阻断**：数值与语义均正确（B1 request_sent=true 是真实检索事实），仅小节归属标签不准；JSON 字段无歧义。
- **建议**：渲染时把『零索引短路』与『正常检索』分组呈现，或改标题为『检索/短路路径』。

### NB-03｜覆盖率呈现（R1 遗留，未修）

- **发现**：业务 MD 仍只并列三个原始计数（全量候选/已加载非空/已索引），未直接给出覆盖率百分比（JSON 有 coverage_indexed_over_total_raw，如 P1=16/881≈1.82%）。
- **为何非阻断**：覆盖率可由同表三列直接读出且 JSON 有精确值，业务可读性基本达标。
- **建议**：MD 表增『已索引/全量覆盖率』列。

### NB-04｜【本轮已修】发布前绑定自检（R1 成因项）

- **发现**：R1 指出『无任何断言检查已发布业务报告的 artifact_index 与当前磁盘源码一致』是 B-01 的成因。本轮 services/logistics_review_analysis.py 新增 _verified_artifact_index：生成期逐条把内嵌值与磁盘重算比对，不一致/缺失即抛 ARTIFACT_BINDING_STALE 拒绝发布。
- **为何非阻断**：已修复并经故障注入验证（见 R2-08），本轮不再列为待办。
- **建议**：无需再改。可按需补一条针对『已发布报告 vs 磁盘』的独立测试。
- **状态**：closed_in_r2

### NB-05｜失败副产物落点（R1 遗留，未修）

- **发现**：CLI 在 OverwriteRefused 时把 <stem>.FAILED.json 写在目标目录内；目标指向已冻结目录时会在该目录新增失败副产物（已冻成功载荷本身不受影响）。
- **为何非阻断**：已冻工件不被覆写或污染，仅新增自述失败文件；本轮我的隔离实跑均落在 Temp，未在冻结目录留下残留（已核 M4-05 目录 16 件、sha 全部与发布态一致）。
- **建议**：把拒绝/失败副产物统一写入隔离 Temp（CLI 已有 TEMP_DIR 约定）。

### NB-06｜公共辅助函数上限语义（R1 遗留，未修）

- **发现**：services/m4_query_filters.py 的 candidate_keys_sql（全量候选键列举）带硬 LIMIT 1500，无法枚举超过 1500 的全量候选（如 P10 实测 5385）。该函数在发布路径上未被使用（run_case/run_boundaries 走 indexed_only=True；计数走 COUNT(DISTINCT) 无 LIMIT），不影响任何已发布数字。
- **为何非阻断**：不影响本阶段任何数值或结论；仅作后续 20 case 评测的公共辅助函数有静默截断风险。本轮 filters 模块与 R1 全等未改。
- **建议**：docstring 显式标注上限与『不可用于全量候选枚举』，或提供分页入口。

### NB-07｜【本轮新增·历史可复现性局限】未通过版 v2 执行报告 JSON 原字节未恢复

- **发现**：R1 所审且判 changes_requested 的执行报告 v2 JSON（sha b5dd9f5ce9bcaa8779b060c5634ba824b05bd4b604421e449ddfe52aa3555472 / 25515 B）经 root 限定公开路由查找后仍未恢复，其原字节当前不可从文件系统复现。
- **独立评估**：风险有限且不影响本轮结论：①该版本的 sha 由两个相互独立的实算同时背书——本审批者 R1 的实时字节级计算与 root 提交前预检 runtime/M4-05_root_pre_dispatch_check.json（execution_report_sha256 同值），身份无疑义，仅字节不可复现；②该版本从未获批，已被当前 v3 取代，且 R1 对它的结论（唯一阻断 B-01）已完整记录在 history/M4-05_review_1.json；③当前 v3 业务链由最终源码真实重跑产出并可完整复现（见 R2-05），无任何已批结论依赖该缺失文件；④取证是有界且留痕的（recovery_report.json 记录两轮公开会话扫描、33 条 tool/call 参数串扫描、Temp 递归搜索 0 命中，以及未尝试精确重放的理由），未以近似候选冒称恢复。
- **为何非阻断**：属历史可复现性局限，不构成当前 M4-05 的阻断；已明确不谎称『所有旧执行 JSON 均保留』。
- **禁止声称**：不得宣称所有旧执行 JSON 版本均已保留；不得宣称该版本曾获批。
- **建议**：维持如实登记即可；如需彻底闭合，可在后续阶段补一次受控的精确重放（需历史全树字节，成本高、收益低），root 已将其排除出本轮范围。
- **状态**：open_limitation_registered

### NB-08｜【本轮新增】检索相似度浮点不可位复现

- **发现**：同一查询对同一激活索引连续两次运行，78 条引用的 similarity/vector_similarity 出现约 1e-5 量级漂移（例：0.26165520066790887→0.26159983266790887；0.872184→0.87199944）。两次运行间业务数值、候选过滤、引用键集与顺序、正文与 sha 完全一致。
- **为何非阻断**：相似度是检索打分，不参与任何比率/分母（报告无『引用差评率』字段）；MD 展示的 sim 为四舍五入值，可能在两次运行间显示 0.2617/0.2616 差异。属 ES/RAGFlow 打分浮点非确定性，非数据漂移、非篡改——已由本审批者两次独立运行复现同一模式。
- **建议**：如需位级可复现，可考虑在报告中固定/屏蔽 similarity 展示或标注其非确定性；属呈现选择，不要求改生产代码。

### NB-09｜【本轮新增】生成期自检的适用范围（非缺陷登记）

- **发现**：_verified_artifact_index 只能发现『生成过程中』文件被改动的情形（对同一文件二次读取比对），无法发现『报告生成之后』再改源码而未重跑发布的情形——这正是 B-01 当初的时序形态。
- **为何非阻断**：当前发布态已自洽（27/27 内嵌绑定与磁盘一致，R2-04），且该残余路径由外层 execution_report v3 的来源绑定（deliverables.new_modules_v1 + pinned_byte_identity）交叉兜底：发布后再改源码会同时使外层绑定失配，下一轮独立审批即可发现（正如 R1 发现 B-01 那样）。本项为客观适用范围登记，不要求本轮再改生产代码。
- **建议**：维持现状；若后续要根治，应在提升发布环节（而非生成环节）加一道『提升前对磁盘重算』的门禁。

## 检查项（本轮）

| id | 检查 | 方法 | 证据 | 结论 |
|---|---|---|---|---|
| R2-01 | 绑定当前执行报告版本（root 指定 sha256） | 字节级实算 docs/implementation/M4-05/execution_report.json 的 SHA256/长度，与 root 本轮指定值比对；并读 JSON 唯一整数 report_version。 | 实算 5f43566716d1606b9fdf3147c04e462a3d1dfae3dae546b3d883a91f9f2d0120 / 27921 bytes，与 root 指定值逐字一致；JSON report_version=3，MD 版本行『报告版本：**3**』由其渲染（MD 28eae0d8…f7b / 8856 bytes，且与 publication_scan.report_binding.execution_report.md 声明一致）。 | **pass** |
| R2-02 | 审批者身份沿用原 dispatch 收据（续审不虚构新 job） | 实读 docs/implementation/runtime/M4-05_flash_review_dispatch.json；未新造 job/session/tier/model/provider。 | 收据实读：id=hub-5-mx92zyog，sessionId=session-11d8140e-f9f0-4ac2-b833-0bb23e652a7a，tier=flash，model=MiniMax-M3.1-Flash，provider=yijing，startedAt=2026-12-04T14:30:59.920Z（sha d8c33a9f…27a0f，与 R1 同一收据、字节未变）。本轮为同会话续审，原 spawn job 已完成，未声明新 job。 | **pass** |
| R2-03 | R1 原字节保全（本轮不改写前轮 review） | 把 R1 的 JSON/MD 逐字节复制到 reviews/history/M4-05_review_1.*，复制后复核 sha；随后本轮新 review 另存。 | history/M4-05_review_1.json sha=3bd6a69934dd8b8963439168cb80848c7e10f827c57400509627f323d58ffb93 / 49738 B；history/M4-05_review_1.md sha=1bd351a714558aedd127de33cb905434c6065816cd0bca5cedd72ca533a44fe7 / 43452 B —— 与 R1 当时发布的 sha/bytes 完全一致（byte-identical 校验 True）。R1 字节未被倒改、未纠正版标。 | **pass** |
| R2-04 | 【B-01 收口】当前业务报告内嵌 artifact_index 逐条对磁盘实算（27 条） | 解析当前 m4_05_analysis_report.json 的 artifact_index 全部 27 个 path，逐条独立重算 sha256/bytes 并与内嵌值比对；同时检测 JSON 原始文本层重复键与路径存在性。 | 27/27 全部一致（mismatches=[]）。关键条目：scripts/smoke/logistics_review_query.py=fc883006941f85fac681ee4953d19ca1f6b3f6a93af792392e69a0c45b5646e2/7543（=R1 期最终 CLI）、services/logistics_review_analysis.py=a66ff1a5c0e19ef67aa8455c3c774d8e9852fdd98dc54f3d4f34bc1d22f890d7/50185、services/m4_query_filters.py=a62bf718…/11648。重复键=0；全部路径当前存在；无陈旧路径、无 duplicate false current。 | **pass** |
| R2-05 | 执行者确用最终 CLI 真实重跑（非手改 artifact_index） | 以隔离目录实跑 .venv/Scripts/python.exe -X utf8 scripts/smoke/logistics_review_query.py --run-report --out <隔离目录>（实连 Doris+RAGFlow），再与已发布 v3 逐叶比对；并检查已发布报告的时间戳/来源绑定链。 | 本审批者隔离实跑：exit=0，耗时 9.28s，10 case + 9 边界 + 78 引用，产出 json sha 4928a25f…bbb3；与已发布 v3（57e4c4b5…）逐叶比对：added=0、removed=0、changed=127（126 个 similarity/vector_similarity 浮点 + 1 个 generated_at_utc），业务数值、artifact_index、引用键集/顺序/正文/sha 全部一致；我的重跑 artifact_index 同样绑定 fc883006…/a66ff1a5…。已发布 v3 的 generated_at_utc=2026-12-04T14:43:44+00:00（v2 为 14:25:32）且 CLI 内嵌值由旧 85b96004… 变为当前 fc883006… —— 证明是真实重新生成，非手改数值重标。 | **pass** |
| R2-06 | 旧 v2 执行报告/业务报告原字节归档与旧绑定有效性声明 | 实算 superseded/b01fix/ 两件归档字节并与 R1 绑定值比对；核对 superseded_index.json 与 v3 执行报告的归档指向。 | 归档 m4_05_analysis_report.v2.stale.json sha=e7077243fb8b3055b2ad230ce2c47aa52e90602337aef0427272b5b10ff21acd / 165501 B、.md sha=836978c1cdb07b06bd4f272ebe5a9c451d816e1680867c3528a5a679debcfb2f / 6752 B —— 与 R1 绑定逐字一致（旧内嵌错值 85b96004… 原样保留，未倒写）。v3 执行报告 pinned_byte_identity.business_report_v2_stale_archive_sha256 指向同一归档路径，review_status 明确『旧内嵌错值为历史事实，不倒写』。 | **pass** |
| R2-07 | 源码变更范围最小化（差异独立 diff） | 以 difflib 对 root AST 精确重建的 R1 期服务（2e86a4ef…/49302B，已核 sha 与 R1 绑定全等）与当前服务（a66ff1a5…/50185B）做逐行统一 diff；并核 CLI 与 filters 是否变更。 | 仅 2 个 hunk：①新增 _verified_artifact_index(paths)（build_artifact_index 后逐条对磁盘重算 sha256，不一致/缺失 → ReportAuditFailed('ARTIFACT_BINDING_STALE')）；②run_report 内 artifact_index 由 build_artifact_index 改为 _verified_artifact_index。ARTIFACT_PATHS 列表、全部 SQL/过滤/统计/引用/渲染逻辑逐字未改。CLI（fc883006…/7543）与 filters（a62bf718…/11648）与 R1 全等未改。 | **pass** |
| R2-08 | 新绑定自检的有效性（故障注入） | 进程内 monkeypatch build_artifact_index 注入四种情形，逐一驱动 _verified_artifact_index。 | ①正常路径：27 条通过，CLI=fc883006…、service=a66ff1a5…；②把 CLI 内嵌值改回旧值 85b96004…/7299 → 抛 ARTIFACT_BINDING_STALE（detail 含 embedded 与磁盘不一致）；③注入指向不存在文件的条目 → 同样抛 ARTIFACT_BINDING_STALE；④真实缺失路径（exists:false）→ 如实保留并跳过，不误判失败。 | **pass** |
| R2-09 | root guard assert_inner_report_bindings 复跑（只读） | 以 ops/dsh/m4_gate.py 中 assert_inner_report_bindings 的同逻辑对当前业务报告复算（CLI 绑定项存在 + 逐条 sha 相等），并独立复核无内嵌漂移。 | guard_cli_binding_present=true、guard_inner_drift_list=[]、guard_PASS=true。本审批者的 27 条独立复算结论与 guard 一致（该 guard 仅是额外门禁，未以其结果替代独立计算）。 | **pass** |
| R2-10 | 【变更引用独立复核】78 条引用逐条重核（SQL 范围/映射/真实源正文） | 因 similarity 浮点发生变化，按 root 指示不沿用 R1 的 QA：对当前已发布 v3 的 78 条引用重做独立复核——自写 SQL 重算每 case 候选键集（indexed 与全量两套）、比对归档 manifest 的 order/score/sha、当前激活索引映射的 doc/chunk/dataset、并与 DB 真实清洗源正文 commerce_dw.m4_v_review_evidence_v2(text_ready=1, 800 行) 做逐字节比对。 | 78 条全部通过：key∈当前 SQL indexed 候选且 ∈全量候选；order_id/review_score 与 manifest 一致；content_sha256 == manifest.sanitized_text_sha256 == sha256(DB 正文)；doc_id/chunk_id/dataset_id == 当前激活索引映射（active=true，index_version=b80e9cc0…）；text_pt 与 DB 真实清洗源文本逐字节相等。初次 6 条 P10 告警经无 LIMIT 的逐键回查确认全为本人探针 LIMIT 1500 截断（该 case 全量候选 5385，报告值 5385 一致），非引用缺陷。 | **pass** |
| R2-11 | 新旧业务报告差异全量分类（确认无隐藏改动） | 把已发布 v3 与归档 v2 的 JSON 递归展平为叶路径后逐叶比对，分类统计新增/删除/变更。 | added=0、removed=0、changed=147，逐叶分类：artifact_index 4（CLI sha+bytes、service sha+bytes）、citations[].similarity 71、citations[].vector_similarity 71、generated_at_utc 1。业务数值、计数、边界、oracle 交叉核对、audit（78/0）、outcome、provenance、snapshot_consistency 全部无叶变化；78 条引用的 review_key 与顺序、text_pt、content_sha256、doc/chunk/dataset/index_version/order_id/raw_review_score 全部逐条一致。 | **pass** |
| R2-12 | 外层执行报告升 v3（且未强改业务报告 schema 版本） | 读当前 execution_report.json 的 report_version 与 pinned_byte_identity/deliverables；核对业务报告 report_version。 | 外层 execution_report report_version=3（由 2 升版）；业务报告 report_version 仍为 2 —— 属真实 schema 版本（生产常量未改），未为迎合版号而改生产代码；v3 的 deliverables.business_report.note 如实写明『business report_version 保持 2（未改服务常量，照实记录）』，并记 generated_at=2026-12-04T14:43:44+00:00 与新 sha 57e4c4b5…；pinned_byte_identity.business_report_sha256=57e4c4b5…、analysis_module_sha256_now=a66ff1a5…、business_report_v2_stale_archive_sha256=e7077243…（指归档路径）。 | **pass** |
| R2-13 | 执行命令记录真实性（退出码/时间/结果路径可核） | 读 v3 execution_report.executed_real_commands.this_round3_b01_fix，并比对本审批者独立实跑。 | v3 记录：『真实 CLI 重跑 --run-report --out Temp/m4_05/report_b01fix_20261204T144335Z（全新隔离目录）』exit_code=0、elapsed_s=9.1、cases=10、boundaries=9、citations=78、snapshot_equal=true、cli_binding_embedded=fc883006…/7543、artifact_pairs=27、mismatch=[]；并记 134/134 回归（因源码变更全套重跑）。本审批者独立实跑 exit=0、9.28s、同为 10/9/78 —— 退出码与耗时口径自洽。 | **pass** |
| R2-14 | 回归：源码变更后的测试套件实测 | 本审批者实跑 unittest discover -s tests/m4（全套）与 test_logistics* 子集。 | tests/m4 全套：Ran 134 tests → OK（exit=0）；logistics 子集：Ran 32 tests → OK（exit=0）。与执行者声明的 134/134 一致，且为变更后源码的实测而非转述。 | **pass** |
| R2-15 | 回归：R1 证据复用前置（核心源码/模板/语料/索引/标签是否仍全等） | 逐条把当前磁盘 sha 与 R1 绑定值比对：04 已批 6 模块、root 保护基线 2 文件、index/corpus pointer 与 binding、冻结 cases.json、冻结 oracles.json、M4-04_review.json；并实算 02 已批 m4_* SQL 模板 sha 留档。 | 全部 unchanged=true：review_retrieval b05859fe…、review_index 9a160faf…、m4_ragflow_transport 966c7387…、m4_doris_client 47a4fb1b…、m4_corpus_client e9a52369…、m4_release cd675d36…、sql_guard 69056fd5…、doris_client 215f6aaa…、index_pointer 1dd2efcd…、corpus_pointer 041e9616…、binding 57ab2c07…、cases.json f3d58527…、oracles.json 178957a7…、M4-04_review.json 6892dd0d…；05 的 CLI 与 filters 亦与 R1 全等。故 R1 已实测的 33 项功能/统计/引用/口径证据与 9 边界、134 测试结论在本版本继续适用，无需重走 ETL/800 遍历。 | **pass** |
| R2-16 | 保护基线与上游已批证据零漂移 | 实算 root protected hashes（D06/D07 段）与 04 已批模块当前 sha，比对 R1 结论。 | 本轮抽核 services/sql_guard.py、services/doris_client.py、agent/llm.py、tools/ragflow_tools.py、tools/db_tools.py 与 R1 记录一致（未变）；04 已批 6 模块同上全等；01-04 已批证据与本轮无交互面变化（仅 05 自有服务新增自检函数）。未改 03/02/D6/D7 保护面，未重建索引、未重跑无关 ETL。 | **pass** |
| R2-17 | MD↔JSON 同源与可读性（当前版本） | 核对业务 MD 与执行 MD 的版本行/时间戳/内容绑定；并与归档 v2 MD 做逐行 diff。 | 业务 MD a3156a71…ddf86 / 6753 B 含 report_version=2 与 generated_at_utc=2026-12-04T14:43:44+00:00（与 JSON 一致）；执行 MD 含『报告版本：**3**』与 B-01 收口叙述。业务 MD 与归档 v2 MD 逐行 diff 仅 3 处：generated_at_utc 1 行 + 引文表 2 个 similarity 四舍五入值（0.2617→0.2616、0.261→0.2609），其余全等；典型 PT 引文、review_key/ID、覆盖与统计、局限仍完整可读。 | **pass** |
| R2-18 | secret 零泄露（当前版本公开工件复扫） | 对当前 10 个 M4-05 公开工件与 3 个 05 源码做凭据形态扫描（赋值/Bearer/DORIS_APP_PASSWORD/Authorization/长 base64/JWT，排除 64-hex 与纯数字率串）。 | findings=0（唯一命中为文件路径误报）；未见明文凭据、auth header 或未脱敏第三方 raw error。 | **pass** |
| R2-19 | 未过度声称（受控模板 CLI 闭环 ≠ 完整 Agent/API/UI/M5） | 在当前执行报告 JSON/MD 与业务报告 JSON/MD 中检索 M5/M4-06 完成、自然语言 Agent、API/UI 交付、生产就绪等表述。 | 业务报告无过称；执行报告 v3 的 M4-06/G4 相关仍为显式未完成声明，review_status=『awaiting root 交原 flash 复审（绑定本轮新报告 SHA）；NOT self-approved；不自开 M4-06』。未把受控模板 CLI 闭环宣称为完整 Agent/API/UI 或 M5 完成；未代 root 放行 06/G4 最终。 | **pass** |
| R2-20 | R1 年份笔误的定位与更正（不改 R1 字节） | 对 R1 的 JSON/MD 做字面量『2016-06』检索，并核对 R1-07 证据原文与 B2 的真实 case_id/oracle 归属。 | R1 的 JSON 与 MD 均无『2016-06』字面量（R1-07 原文为『B2 2018-06：6099/6075/24/607 …（=C04）』）；该年份笔误仅出现在我给 root 的 R1 公开对话摘要中，未进入 review 工件。底层数字本身正确：6099/6075/24/607 是本审批者 R1 自写 SQL 对 purchase_ym='2018-06' 实测所得，对应冻结 oracle C04_month_2018-06（population=delivered_valid purchase_month=2018-06），与 2016 年任何 case 无关。故无需重跑已核数字，也不倒改 R1 历史字节，仅在此声明更正。 | **pass** |

## 复用 R1 证据（经复用前置实算）

- **范围**：R1-06…R1-19、R1-21…R1-35（统计口径/计数分列/低n/零分母/D04非MAX/引用六重审计/快照漂移fail-closed/覆写防护/空候选短路/模板异常不补0/篡改与未知chunk拒绝/保护基线/归档完整性/secret扫描/LLM未调用/不过度声称/测试实测/MD可读性）
- **复用依据**：复用前置已实算成立（R2-15）：CLI fc883006…/7543 与 filters a62bf718…/11648 与 R1 逐字节全等；04 已批 6 模块、root 保护基线、index/corpus pointer 与 binding、冻结 cases.json、oracles.json、M4-04_review.json 全等；02 已批 m4_* SQL 模板未改；02/03/D6/D7 保护面无交互面变化。
- **适用边界**：唯一源码变更 services/logistics_review_analysis.py 的差异仅 2 hunk 且只触及 artifact_index 生成（见 R2-07），不进入任何统计/过滤/引用/渲染计算路径，故上述 R1 实测结论在本版本继续适用；本轮以 R2-05（重跑闭环）、R2-07（差异范围）、R2-10（变更引用独立复核）、R2-14（变更后 134 测试）、R2-15（复用前置）五项独立核验兜住该复用。
- **未重跑**：未重走 ETL、未重建/遍历 800 索引、未重跑 D6/D7、未重复 R1 的 10 case+9 边界全量 SQL 复算（复用前置成立且差异不触及其计算路径）。

## 治理承接与退修历史

### M4-05-review-1 唯一阻断 B-01

- 闭环状态：已收口（独立复核通过）
- 当
- 前
- 业
- 务
- 报
- 告
-  
- a
- r
- t
- i
- f
- a
- c
- t
- _
- i
- n
- d
- e
- x
-  
- 对
-  
- s
- c
- r
- i
- p
- t
- s
- /
- s
- m
- o
- k
- e
- /
- l
- o
- g
- i
- s
- t
- i
- c
- s
- _
- r
- e
- v
- i
- e
- w
- _
- q
- u
- e
- r
- y
- .
- p
- y
-  
- 的
- 绑
- 定
- 已
- 由
-  
- 8
- 5
- b
- 9
- 6
- 0
- 0
- 4
- …
- /
- 7
- 2
- 9
- 9
-  
- 更
- 正
- 为
-  
- f
- c
- 8
- 8
- 3
- 0
- 0
- 6
- …
- /
- 7
- 5
- 4
- 3
- （
- =
- R
- 1
-  
- 期
- 最
- 终
-  
- C
- L
- I
- ，
- 与
- 磁
- 盘
- 逐
- 字
- 节
- 一
- 致
- ）
- ；
- 2
- 7
-  
- 条
- 内
- 嵌
- 绑
- 定
- 全
- 部
- 与
- 磁
- 盘
- 一
- 致
- ；
- 旧
-  
- v
- 2
-  
- 原
- 字
- 节
- 归
- 档
-  
- s
- u
- p
- e
- r
- s
- e
- d
- e
- d
- /
- b
- 0
- 1
- f
- i
- x
- /
-  
- 未
- 倒
- 写
- 。
- 收
- 口
- 证
- 据
- ：
- R
- 2
- -
- 0
- 4
- 、
- R
- 2
- -
- 0
- 5
- 、
- R
- 2
- -
- 0
- 6
- 、
- R
- 2
- -
- 0
- 7
- 、
- R
- 2
- -
- 0
- 8
- 、
- R
- 2
- -
- 0
- 9
- 。

### root 提交前必查项（M4-05_root_pre_dispatch_check.json 的内嵌 SHA 不符）

- 闭环状态：已由本审批者独立实算确认并确认已修复
- r
- o
- o
- t
-  
- 预
- 检
- 记
- 录
-  
- e
- m
- b
- e
- d
- d
- e
- d
- =
- 8
- 5
- b
- 9
- 6
- 0
- 0
- 4
- …
- /
- a
- c
- t
- u
- a
- l
- =
- f
- c
- 8
- 8
- 3
- 0
- 0
- 6
- …
- /
- m
- a
- t
- c
- h
- e
- s
- =
- f
- a
- l
- s
- e
- ；
- 本
- 轮
- 实
- 算
- 当
- 前
- 已
- 发
- 布
- 业
- 务
- 报
- 告
- 该
- 条
-  
- e
- m
- b
- e
- d
- d
- e
- d
- =
- =
- a
- c
- t
- u
- a
- l
- =
- =
- f
- c
- 8
- 8
- 3
- 0
- 0
- 6
- …
- （
- R
- 2
- -
- 0
- 4
- ）
- ，
- 并
- 确
- 认
- 非
- 『
- 外
- 层
- 正
- 确
- 而
- 内
- 嵌
- 仍
- 旧
- 』
- 的
- 残
- 留
- 态
- （
- R
- 2
- -
- 1
- 1
-  
- 显
- 示
-  
- a
- r
- t
- i
- f
- a
- c
- t
- _
- i
- n
- d
- e
- x
-  
- 4
-  
- 处
- 叶
- 变
- 更
- 即
- 本
- 次
- 修
- 复
- 本
- 身
- ）
- 。

### root 历史 alias 与局限声明（M4-05_post_repair_history_annotation.json）

- 闭环状态：已独立复核；未以其替代审批
- ①
- 旧
-  
- v
- 2
-  
- 执
- 行
- 报
- 告
-  
- M
- D
- ：
- 精
- 确
- 恢
- 复
- 件
-  
- s
- h
- a
- =
- 8
- 4
- 3
- 5
- f
- c
- 0
- b
- …
- /
- 8
- 7
- 9
- 8
- B
- ，
- 与
-  
- R
- 1
-  
- 绑
- 定
- 全
- 等
- （
- 本
- 人
- 实
- 算
- ）
- —
- —
- 不
- 误
- 称
- 未
- 恢
- 复
- ；
- ②
- 旧
-  
- s
- e
- r
- v
- i
- c
- e
- ：
- r
- o
- o
- t
-  
- A
- S
- T
-  
- 精
- 确
- 重
- 建
- 件
-  
- s
- h
- a
- =
- 2
- e
- 8
- 6
- a
- 4
- e
- f
- …
- /
- 4
- 9
- 3
- 0
- 2
- B
- ，
- 与
-  
- R
- 1
-  
- 绑
- 定
- 全
- 等
- （
- 本
- 人
- 实
- 算
- ）
- —
- —
- 辅
- 助
- 稿
-  
- c
- o
- a
- r
- s
- e
-  
- 逆
- 向
- 路
- 线
- 的
-  
- n
- o
- t
- _
- r
- e
- c
- o
- v
- e
- r
- e
- d
-  
- 已
- 被
- 该
- 精
- 确
- 重
- 建
- 补
- 充
- ，
- 不
- 误
- 称
- 未
- 恢
- 复
- ；
- ③
- 旧
-  
- v
- 2
-  
- 执
- 行
- 报
- 告
-  
- J
- S
- O
- N
- ：
- 确
- 未
- 恢
- 复
- ，
- 已
- 按
-  
- N
- B
- -
- 0
- 7
-  
- 如
- 实
- 登
- 记
- 并
- 评
- 估
- 风
- 险
- ，
- 未
- 宣
- 称
- 全
- 部
- 旧
- 执
- 行
-  
- J
- S
- O
- N
-  
- 保
- 留
- 。

### M4-05_root_pre_review_focus.txt 七项补正闭环（R1 已核）

- 闭环状态：继续成立
- 七
- 项
- 对
- 应
- 的
- 实
- 测
- 证
- 据
- 仍
- 由
-  
- R
- 1
-  
- 记
- 录
- 且
- 其
- 依
- 赖
- 的
- 核
- 心
- 源
- 码
- /
- 模
- 板
- /
- 语
- 料
- /
- 索
- 引
- /
- 标
- 签
- 与
-  
- R
- 1
-  
- 全
- 等
- （
- R
- 2
- -
- 1
- 5
- ）
- ，
- 故
- 不
- 重
- 复
- 重
- 跑
- ；
- 本
- 轮
- 唯
- 一
- 新
- 增
- 项
- （
- 生
- 成
- 期
- 绑
- 定
- 自
- 检
- ）
- 已
- 作
- 为
-  
- N
- B
- -
- 0
- 4
-  
- 收
- 口
- 。

### M4_05_report_audit_advisory / M4_05_business_boundary_support（辅助稿）

- 闭环状态：仍非审批、非实测成绩
- 本
- 轮
- 未
- 以
- 其
- 结
- 论
- 作
- 为
- 通
- 过
- 依
- 据
- ；
- B
- 1
- .
- .
- B
- 9
-  
- 的
-  
- e
- x
- p
- e
- c
- t
- e
- d
-  
- 仍
- 以
- 冻
- 结
-  
- 1
- 8
-  
- c
- a
- s
- e
-  
- o
- r
- a
- c
- l
- e
-  
- 与
- 本
- 人
- 自
- 写
-  
- S
- Q
- L
-  
- 为
- 准
- （
- R
- 1
-  
- 已
- 逐
- 值
- 实
- 测
- ，
- R
- 2
- -
- 1
- 5
-  
- 确
- 认
-  
- o
- r
- a
- c
- l
- e
-  
- 与
-  
- c
- a
- s
- e
- s
- .
- j
- s
- o
- n
-  
- 未
- 变
- ）
- 。

## 未核 / 超出范围

- 旧未通过版 v2 执行报告 JSON（b5dd9f5c…/25515 B）的原字节：未恢复，已按 NB-07 登记为历史可复现性局限（其 sha 由本审批者 R1 实算与 root 预检双重背书）。
- M4-06 / G4 完整收口：属后续阶段且仍 gated，本轮未启动、未评估、未代 root 放行。
- 800 索引的构建过程与 ES 向量维度：沿用 M4-04-review-3 pass 的已核结论（未重建索引、未重嵌、未遍历 800 doc）。
- 冻结 18 case oracle 数值本身对原始 CSV/JSONL 源文件的再推导：属 M4-02 独立 oracle 范围（已 pass）；本轮与 R1 一致地对照实时 Doris 视图与归档 corpus manifest。
- cases.json 的 human_confirmed=false：为 20 case silver 标注文件既有状态，非 05 引入；05 未据此宣称人工确认。仅作 carry-forward 观察。
- R1 报告中『2016-06』年份笔误的载体范围：已实读确认其只存在于我给 root 的对话摘要，review 工件内不存在；故无需对 R1 工件做任何更正或重跑。

## 闭环声明

- **CL-R2-01**：R1 唯一阻断 B-01 收口并经独立复算确认：当前业务报告 27 条内嵌 artifact_index 与磁盘逐字节一致（CLI=fc883006…/7543）；修复方式为最终源码真实 CLI 重跑（隔离目录 exit 0/9.28s），非手改数值；旧 v2 原字节归档未倒写。
- **CL-R2-02**：必要回归完成且范围最小：唯一源码变更仅 2 hunk（新增生成期绑定自检），不触任何计算路径；变更后 134/134 + logistics 32/32 实测通过；R1 其余 33 项功能证据经复用前置实算后继续适用。
- **CL-R2-03**：变更引用已单独独立核验（不沿用 R1 的 QA）：78 条引用逐条重做 SQL 候选范围/归档 manifest/激活索引映射/DB 真实清洗源正文比对，78/78 通过；6 条初告经无 LIMIT 回查确认为探针截断。
- **CL-R2-04**：退修历史保留：R1 的 JSON/MD 原字节已归档 reviews/history/M4-05_review_1.*（sha 与发布时完全一致，未倒改）；阶段历史（turn7 v1、v2 stale、root 重建的旧 service/MD）均以原字节留存；唯一未恢复项已按 NB-07 如实登记。
- **CL-R2-05**：边界遵守：本轮仅写 docs/implementation/reviews/M4-05_review.json/.md 与 reviews/history/ 的 R1 原字节副本；未修改执行物/代码/数据/服务/权限/KB/global；未派任务；未自开 M4-06；全部验证产物落隔离 Temp；已冻 M4-05 工件 16 件 sha 与发布态一致、无残留。

## 指纹（平铺：实际路径 → 实算 sha256）

| 路径 | sha256 |
|---|---|
| `data/processed/m4_reviews/corpus_manifest.json` | `575822ec5910f8496dba510985e3dfd17e4a8d33e83946e67713540f7782f6ad` |
| `data/processed/m4_reviews/review_key_map.jsonl` | `4df9807f0f8d9c9f29562363d334052603e2b2bb294c5e907ff2cbadd820989e` |
| `docs/implementation/D06/active_data_version.json` | `60ac1c35b788acb44825c77f696a2bc74882d7e009241926844e9b6d14882a62` |
| `docs/implementation/D06/release_gate.json` | `577d10e76a759728e00407663f43792181636e343d13fbc99343831ac36b0afd` |
| `docs/implementation/M4-05/execution_report.json` | `5f43566716d1606b9fdf3147c04e462a3d1dfae3dae546b3d883a91f9f2d0120` |
| `docs/implementation/M4-05/execution_report.md` | `28eae0d80cd534f2a2b47891e82debcf56a04aea5dee7ff8bc34ea9cc6f6ff7b` |
| `docs/implementation/M4-05/m4_05_analysis_report.json` | `57e4c4b59088f2b5c6e93c77fa65b3e26137a8587c37e652dbe0eaad615666ef` |
| `docs/implementation/M4-05/m4_05_analysis_report.md` | `a3156a710ceaac32ed67b18ed76efd9cd700aec983dc86484c63f95d7dcddf86` |
| `docs/implementation/M4-05/publication_scan.json` | `ef4dc7fb18ae4d3bb4629852cbf970db90919d03128ddd76f18058ae1e67483f` |
| `docs/implementation/M4-05/security_scan.json` | `ffa2cb97eb88eb3c2302a7ed38ed1d4d7b665ea46d5eba0ab63d2eb4101fc444` |
| `docs/implementation/M4-05/superseded/b01fix/m4_05_analysis_report.v2.stale.json` | `e7077243fb8b3055b2ad230ce2c47aa52e90602337aef0427272b5b10ff21acd` |
| `docs/implementation/M4-05/superseded/b01fix/m4_05_analysis_report.v2.stale.md` | `836978c1cdb07b06bd4f272ebe5a9c451d816e1680867c3528a5a679debcfb2f` |
| `docs/implementation/M4-05/superseded/superseded_index.json` | `9ab8f4f4f5977374a26cd2b5196b2524d0ff91339afd3a93509f458a65cc74b9` |
| `docs/implementation/M4-05/superseded/turn7/execution_report.v1.json` | `af22f8e979dac6659114ad471c380d553beffe153722a856fba526bc677d1b68` |
| `docs/implementation/M4-05/superseded/turn7/m4_05_analysis_report.v1.json` | `0217142e3fa88f55b26307d46bfd5343ef78e551fc5811c348ea1a8bbdbcffba` |
| `docs/implementation/reviews/M4-04_review.json` | `6892dd0d803e2023012edf314aa88094b8ae396f33de1ece3a02000304122a95` |
| `docs/implementation/reviews/history/M4-05_review_1.json` | `3bd6a69934dd8b8963439168cb80848c7e10f827c57400509627f323d58ffb93` |
| `docs/implementation/reviews/history/M4-05_review_1.md` | `1bd351a714558aedd127de33cb905434c6065816cd0bca5cedd72ca533a44fe7` |
| `docs/implementation/runtime/M4-03_pro_dispatch.json` | `de472f7310b2a442d9d9138ed213e1728f3f42bddf1c5e5be9028b426d397430` |
| `docs/implementation/runtime/M4-04_root_gate_release.json` | `3758fdc7f5afb98c1f2f283373a3229ad3706a46ad03b627497c93885480c74d` |
| `docs/implementation/runtime/M4-05_flash_review_dispatch.json` | `d8c33a9f8d0a6182440d662ec23f493ca321a1df597ef5d0c87030bbf3e27a0f` |
| `docs/implementation/runtime/M4-05_post_repair_history_annotation.json` | `2cd1b70398b171797e4bff18d4b8001ef2320ca74a80b84ac6ebdfdae3be0d31` |
| `docs/implementation/runtime/M4-05_pre_rereview2_snapshot/manifest.json` | `ad7fc8dc1101cc66e5d8ac6dee960f1a2d5d776ab6557d369eaab6061b408656` |
| `docs/implementation/runtime/M4-05_pre_review_source_snapshot/snapshot_manifest.json` | `6cdcdaa31e7c214c1b33e32f009ca52681ba6d5198cb77e74d45b9602fa49a21` |
| `docs/implementation/runtime/M4-05_review1_source_snapshot/snapshot_manifest.json` | `a04b30a98e2915a8f1984ff96fd9a86b46cd842323bea16081d418b6ba6d0432` |
| `docs/implementation/runtime/M4-05_root_pre_dispatch_check.json` | `abe54a9132c8315871c6ce6c1c27ae2f427c10744954fe36403f6fd7b72ae06b` |
| `docs/implementation/runtime/M4_05_historical_bytes_recovery/reconstructed_service_review1.py` | `2e86a4ef28aef1391d74ca6d8542020cef0904a52da572b54bc59f6c5f9a2093` |
| `docs/implementation/runtime/M4_05_historical_bytes_recovery/recovered__execution_report.v2.md_8798B_` | `8435fc0be10c4da8427fe1825d31c7011ee87e922e4f33a8dcf8464dca30816b` |
| `docs/implementation/runtime/M4_05_historical_bytes_recovery/recovery_report.json` | `7dc972e62e763e05fca9ac2cf9403359db283949294c0ece6f68dc138c1e6bef` |
| `docs/implementation/runtime/M4_independent_oracles/oracles.json` | `178957a78b754e446af65633a26c55febd60a8c62b51297f27b1868c5cbcd4a9` |
| `docs/implementation/runtime/M4_semantic_label_support/cases.json` | `f3d58527509e9ac67c54262d339267be8073e01a1ffd8c21df477690405439a8` |
| `knowledge/generated/m4/release/binding/index__b80e9cc0.binding.json` | `57ab2c07305f604a5bc7bfdbe92cdaef7a7423e898e32353b0b1c3b1158d3b73` |
| `knowledge/generated/m4/release/corpus_gate.json` | `8ec8b92247528e4d86be218159ee395fdb74efcaeb4ac50c493f57740f63f131` |
| `knowledge/generated/m4/release/corpus_journal.json` | `297a52d02bf840b3480ae520fd199300d54376e777d44a4452d159b963a5f89f` |
| `knowledge/generated/m4/release/corpus_pointer.json` | `041e9616f379593d5a9af231942708b5b5eff84aa75211e06f489fbcf328efd0` |
| `knowledge/generated/m4/release/index_gate.json` | `a7cc5b5cbcb3730f06a844328b64cf98e29ce3aaa01d1ec7940b0030e04351ce` |
| `knowledge/generated/m4/release/index_journal.json` | `a302b84feb393b588b98d7540755a8dec311685d473691c3e70885edb30a7c49` |
| `knowledge/generated/m4/release/index_pointer.json` | `1dd2efcd2bcba47293c0b4ed420a7903ab7cc7f727c7e1235705b13913c284f1` |
| `knowledge/generated/m4/release/manifests/corpus__9b660bc6.json` | `575822ec5910f8496dba510985e3dfd17e4a8d33e83946e67713540f7782f6ad` |
| `knowledge/generated/m4/release/manifests/index__b80e9cc0.json` | `daf24bbc79b8b4ed525721f450eade008ca9b797c4e667b9c27a6355394762fc` |
| `scripts/smoke/logistics_review_query.py` | `fc883006941f85fac681ee4953d19ca1f6b3f6a93af792392e69a0c45b5646e2` |
| `services/doris_client.py` | `215f6aaa9fd63c8216ae77492b04149569f4c11b365be22c47273f1cd92426e3` |
| `services/logistics_review_analysis.py` | `a66ff1a5c0e19ef67aa8455c3c774d8e9852fdd98dc54f3d4f34bc1d22f890d7` |
| `services/m4_corpus_client.py` | `e9a523697bd3b8bb15db27111e98bf9b18bd7f3c36ef653f74078644b27b8ed4` |
| `services/m4_doris_client.py` | `47a4fb1b3c312e7e360f35ac84d22c9a079023a9e9bfdbd1324df131e0af5bb3` |
| `services/m4_query_filters.py` | `a62bf718f409d3c0e72e23cb34eb2a2018250e8dbc05dc9d9cfc26b7c7e8649c` |
| `services/m4_ragflow_transport.py` | `966c7387f6e6b05fe9201817b289eb815a35327f6ffb6f14cf5430d2549aa74f` |
| `services/m4_release.py` | `cd675d3600fc8e3dd51f9259ccd7074392e77f3d5fb55761111aa931a4cd9426` |
| `services/review_index.py` | `9a160faf2f99faebd5abd0ecf907a87e7e22b3e3ccac39eab0f71bc0add9f1ce` |
| `services/review_retrieval.py` | `b05859fe0cf7db6061f6286bc210e688fd24077be3c24ab09ab42a0d5e151a1a` |
| `services/sql_guard.py` | `69056fd58f8939d95e318e4a627cd4efa47aefc694dca222e26c968750f83799` |

- fingerprints 为平铺映射 {实际相对路径: 实算 sha256 字符串}，供 root 逐路径机械复算；bytes/角色/说明见 fingerprint_details。仅绑定不可变的执行/来源/验证工件与历史归档；按 root 指示不绑定必然随 root 放行与后续派发变化的协调台账（m4_status.json / leader_continuation.json / HANDOFF / global catalog / rootledger）——这些仅作上下文读取，未作为指纹。全部 sha 为本机字节级实算。

## 字节数与角色（fingerprint_details 摘要）

| 路径 | bytes | 角色 |
|---|---|---|
| `data/processed/m4_reviews/corpus_manifest.json` | 636961 | 业务报告 artifact_index 内嵌来源（逐条复核） |
| `data/processed/m4_reviews/review_key_map.jsonl` | 1781963 | 业务报告 artifact_index 内嵌来源（逐条复核） |
| `docs/implementation/D06/active_data_version.json` | 279 | 业务报告 artifact_index 内嵌来源（逐条复核） |
| `docs/implementation/D06/release_gate.json` | 237 | 业务报告 artifact_index 内嵌来源（逐条复核） |
| `docs/implementation/M4-05/execution_report.json` | 27921 | 当前权威阶段执行报告（v3；本轮唯一绑定对象） |
| `docs/implementation/M4-05/execution_report.md` | 8856 | 当前权威阶段执行报告 MD（与 JSON 同源） |
| `docs/implementation/M4-05/m4_05_analysis_report.json` | 165498 | 当前权威业务报告（report_version=2，schema 版本未改） |
| `docs/implementation/M4-05/m4_05_analysis_report.md` | 6753 | 当前权威业务报告 MD（与 JSON 同源） |
| `docs/implementation/M4-05/publication_scan.json` | 613 | 发布扫描 |
| `docs/implementation/M4-05/security_scan.json` | 280 | 发布前安全扫描 |
| `docs/implementation/M4-05/superseded/b01fix/m4_05_analysis_report.v2.stale.json` | 165501 | R1 所审 v2 业务报告原字节（旧内嵌错值保留不倒写） |
| `docs/implementation/M4-05/superseded/b01fix/m4_05_analysis_report.v2.stale.md` | 6752 | R1 所审 v2 业务报告 MD 原字节 |
| `docs/implementation/M4-05/superseded/superseded_index.json` | 2860 | 归档台账（old→new） |
| `docs/implementation/M4-05/superseded/turn7/execution_report.v1.json` | 19545 | turn7 v1 执行报告归档 |
| `docs/implementation/M4-05/superseded/turn7/m4_05_analysis_report.v1.json` | 138368 | turn7 v1 业务报告归档 |
| `docs/implementation/reviews/M4-04_review.json` | 54199 | 业务报告 artifact_index 内嵌来源（逐条复核） |
| `docs/implementation/reviews/history/M4-05_review_1.json` | 49738 | R1 审批原字节（不可变历史） |
| `docs/implementation/reviews/history/M4-05_review_1.md` | 43452 | R1 审批 MD 原字节（不可变历史） |
| `docs/implementation/runtime/M4-03_pro_dispatch.json` | 246 | 业务报告 artifact_index 内嵌来源（逐条复核） |
| `docs/implementation/runtime/M4-04_root_gate_release.json` | 1405 | 业务报告 artifact_index 内嵌来源（逐条复核） |
| `docs/implementation/runtime/M4-05_flash_review_dispatch.json` | 253 | 本审批者 dispatch 收据（身份唯一来源） |
| `docs/implementation/runtime/M4-05_post_repair_history_annotation.json` | 2640 | root 历史 alias 与局限声明 |
| `docs/implementation/runtime/M4-05_pre_rereview2_snapshot/manifest.json` | 2314 | root 当前 v3 复审前快照清单 |
| `docs/implementation/runtime/M4-05_pre_review_source_snapshot/snapshot_manifest.json` | 1661 | 补正前 3 份精确旧字节快照清单 |
| `docs/implementation/runtime/M4-05_review1_source_snapshot/snapshot_manifest.json` | 1918 | R1 期 CLI/filters 原字节快照 |
| `docs/implementation/runtime/M4-05_root_pre_dispatch_check.json` | 857 | root 提交前必查内嵌指纹预检 |
| `docs/implementation/runtime/M4_05_historical_bytes_recovery/reconstructed_service_review1.py` | 49302 | root AST 精确重建的 R1 期服务旧字节（sha 与 R1 绑定全等） |
| `docs/implementation/runtime/M4_05_historical_bytes_recovery/recovered__execution_report.v2.md_8798B_` | 8798 | 精确恢复的 v2 执行报告 MD（sha 与 R1 绑定全等） |
| `docs/implementation/runtime/M4_05_historical_bytes_recovery/recovery_report.json` | 5406 | 历史字节取证报告 |
| `docs/implementation/runtime/M4_independent_oracles/oracles.json` | 15593 | 业务报告 artifact_index 内嵌来源（逐条复核） |
| `docs/implementation/runtime/M4_semantic_label_support/cases.json` | 37649 | 业务报告 artifact_index 内嵌来源（逐条复核） |
| `knowledge/generated/m4/release/binding/index__b80e9cc0.binding.json` | 588 | 业务报告 artifact_index 内嵌来源（逐条复核） |
| `knowledge/generated/m4/release/corpus_gate.json` | 319 | 业务报告 artifact_index 内嵌来源（逐条复核） |
| `knowledge/generated/m4/release/corpus_journal.json` | 1811 | 业务报告 artifact_index 内嵌来源（逐条复核） |
| `knowledge/generated/m4/release/corpus_pointer.json` | 645 | 业务报告 artifact_index 内嵌来源（逐条复核） |
| `knowledge/generated/m4/release/index_gate.json` | 412 | 业务报告 artifact_index 内嵌来源（逐条复核） |
| `knowledge/generated/m4/release/index_journal.json` | 326 | 业务报告 artifact_index 内嵌来源（逐条复核） |
| `knowledge/generated/m4/release/index_pointer.json` | 801 | 业务报告 artifact_index 内嵌来源（逐条复核） |
| `knowledge/generated/m4/release/manifests/corpus__9b660bc6.json` | 636961 | 业务报告 artifact_index 内嵌来源（逐条复核） |
| `knowledge/generated/m4/release/manifests/index__b80e9cc0.json` | 1413 | 业务报告 artifact_index 内嵌来源（逐条复核） |
| `scripts/smoke/logistics_review_query.py` | 7543 | 业务报告 artifact_index 内嵌来源（逐条复核） |
| `services/doris_client.py` | 23223 | root 保护基线 |
| `services/logistics_review_analysis.py` | 50185 | 业务报告 artifact_index 内嵌来源（逐条复核） |
| `services/m4_corpus_client.py` | 9184 | 业务报告 artifact_index 内嵌来源（逐条复核） |
| `services/m4_doris_client.py` | 14470 | 业务报告 artifact_index 内嵌来源（逐条复核） |
| `services/m4_query_filters.py` | 11648 | 业务报告 artifact_index 内嵌来源（逐条复核） |
| `services/m4_ragflow_transport.py` | 8770 | 业务报告 artifact_index 内嵌来源（逐条复核） |
| `services/m4_release.py` | 20227 | 业务报告 artifact_index 内嵌来源（逐条复核） |
| `services/review_index.py` | 12567 | 业务报告 artifact_index 内嵌来源（逐条复核） |
| `services/review_retrieval.py` | 14082 | 业务报告 artifact_index 内嵌来源（逐条复核） |
| `services/sql_guard.py` | 11282 | root 保护基线 |

## 本审批者验证工件（隔离 Temp）

- 目录：`E:\python\code\MultiAgent\Temp\m4_05_flash_review_r2`
- 隔离重跑：exit=0，elapsed=9.28s，sha `4928a25fcfd9bacbc5bcffda5dec979dde60e277d379cc5680c02e6b11c7bbb3`

| 文件 | sha256 | bytes |
|---|---|---|
| gen_review2.py | `6371dac597467a2446734c8093b4734bedca84d200552d804cc9c5524e2de101` | 46080 |
| probe_bindings.py | `0cd4f80b9ba61a407d8794ed9f3d1d720d7eeccfaa90b0d34fa89388997a1ab1` | 2336 |
| probe_diff.py | `d290207052aadfefc0bcef15ab600f72c2ee97550265fb601a655951f189929e` | 2771 |
| probe_guard.py | `2dcd5c1d7b2ef89229324912b72588be0ec6ed60e9f62451ee1b9503c2d90263` | 2257 |
| probe_p10_r2.py | `35ed1a143b27b15752dcebae9eb0daa02485367de615c5cdea305cdf8251eeb7` | 1643 |
| probe_r2_cites.py | `85fa4d7e31b46d469c1810758ecb13d52b37091453a373598069fff2c60e9416` | 6194 |
| probe_reuse.py | `26df8a50c34c3229fcd22d633af99476e0274f505c58d15cd9a3acd5939e9623` | 2685 |
| probe_reuse2.py | `fe4a31ec814f055b421611edd9ef2715cda2f31d00a212f7646ae28ba902281b` | 2231 |
| probe_selfcheck.py | `f5cb708ca0a6e122f4d0860f8a64591dfa8f54f23bae8fa2d5675ea0e244e597` | 2545 |

- 隔离 Temp 输出用于防止覆写已冻 artifact：完整业务报告重跑、27 条内嵌绑定独立复算、78 条引用重核、生成期自检故障注入、root guard 复跑、源码差异 diff、复用前置核 均在本目录内完成；已冻结 docs/implementation/M4-05/ 16 件工件本轮前后 sha 不变、无残留。

- M4-05_review.json 与 M4-05_review.md 由同一生成器自同一 review 字典同源产出；verdict/review_id/checks/findings/fingerprints/closures 逐项一致；JSON 为唯一权威。

