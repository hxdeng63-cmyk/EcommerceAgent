# M4-05 独立审批（M4-05-review-1）

- **verdict = changes_requested**
- 审查时间：2026-12-04T14:40:09+00:00
- 绑定执行报告：`docs/implementation/M4-05/execution_report.json` sha256 `b5dd9f5ce9bcaa8779b060c5634ba824b05bd4b604421e449ddfe52aa3555472` / 25515 bytes（report_version=2）
- 绑定业务报告：`docs/implementation/M4-05/m4_05_analysis_report.json` sha256 `e7077243fb8b3055b2ad230ce2c47aa52e90602337aef0427272b5b10ff21acd` / 165501 bytes（report_version=2）
- 审批者：独立原生 DSH 审批者（flash；非执行者；不派任务）；job `hub-5-mx92zyog` / session `session-11d8140e-f9f0-4ac2-b833-0bb23e652a7a` / flash / MiniMax-M3.1-Flash / yijing
- 执行者（origin 收据）：job `hub-2-mx8hm9eq` / session `session-da2c37a1-8b36-4e57-91d3-f82b45f0edfc` / pro / glm-5.3-flash / yijing

## 结论

本阶段范围内除 1 项外全部通过：统计口径、计数分列、引用可回源、fail-closed、覆写保护、保护基线与归档完整性均经本审批者独立实算核验通过；但已冻业务报告 m4_05_analysis_report.json 的 artifact_index 对 scripts/smoke/logistics_review_query.py 绑定的是修改前旧字节指纹（85b96004…/7299 vs 磁盘 fc883006…/7543），该『结论↔当前来源』的唯一绑定面存在 FALSE 断言，按 root 指定的必查项定性为真实阻断 → 本轮判 changes_requested，退修范围仅此一项且可机械修复（重跑生来源一致的新报告并归档 v2 旧件）。

## 阻断项（blocking）

### B-01｜冻结工件的来源指纹失真（内嵌 artifact_index 与当前源码不一致）

- **事实**：当前已冻业务报告 docs/implementation/M4-05/m4_05_analysis_report.json（sha256 e7077243fb8b3055b2ad230ce2c47aa52e90602337aef0427272b5b10ff21acd）的 artifact_index 中，scripts/smoke/logistics_review_query.py 被绑定为 sha256=85b9600462d7802fbcddd344564add2b81088ca8bcdd58aa01ede6e78e72a388 / 7299 bytes；而磁盘上的当前文件为 sha256=fc883006941f85fac681ee4953d19ca1f6b3f6a93af792392e69a0c45b5646e2 / 7543 bytes（差 244 bytes）。artifact_index 其余 26 条与磁盘逐字节一致，唯一失配即此一条。
- **独立证据**：①本审批者字节级实算磁盘文件 = fc883006…/7543；②从已冻报告 JSON 解析该条 = 85b96004…/7299；③以隔离目录真实执行 --run-report 重生成一份，其 artifact_index 对同一路径为 fc883006…/7543（与磁盘一致）——证明已冻报告内嵌的是修改前旧字节的指纹（该 CLI 在补 OverwriteRefused 捕获后又被改动），而非本轮报告不可复现；④root 预检 runtime/M4-05_root_pre_dispatch_check.json 记录同一事实（embedded=85b96004…/actual=fc883006…/matches=false）。
- **为何阻断**：该 artifact_index 是本阶段自定的『单一当前 artifact 索引（每 path 只动态实算一次 sha256/bytes）』，承担『结论↔当前来源』的唯一绑定职责；它对本次生成报告所用的 CLI 字节给出了 FALSE 断言，使任何读者/后续审计都无法据该报告判定其生成来源字节，直接违反『来源/版本可核』与『指纹绑定当前来源』的硬性要求。root 已明确列为必查阻断项，并要求不得因外层 13 对 SHA 正确就忽略内嵌旧绑定——本轮确认该内嵌旧绑定确实仍在。外层 execution_report.json（b5dd9f5c…，本轮绑定版本）的 deliverables.new_modules_v1 反而正确记录 fc883006…，两份冻结工件对同一文件给出互斥断言，进一步说明是『业务报告未随最后一次源码改动同步』的实质漂移，而非口径差异。
- **排除项**：非 root 台账误绑（按指示不绑定 m4_status/HANDOFF 类协调台账）、非冻结报告被他人改写（已冻文件 sha 与 execution_report 声明一致）、非统计或口径缺陷（见 R1-07…R1-19 全部 pass）。
- **要求修复**：执行者在最终源码稳定后，以 CLI 真实复跑到新的隔离输出位置（--run-report --out <新隔离目录>，保留本次已冻 v2 原字节并按既有 superseded 约定归档），生成来源一致的新业务报告后再提升；不得仅把旧数字重标为新调用、不得手改 artifact_index 数值、不得重建索引或重跑无关 ETL。建议同时加入生成期自检（发布前逐条把 artifact_index 与磁盘重算比对，不一致即拒绝发布），见 NB-04。
- **范围说明**：本条为唯一阻断项，范围窄、可机械修复；除此之外本阶段统计、引用、口径、fail-closed 与保护面均已独立核验通过（见 checks）。

## 非阻断项（non_blocking）

### NB-01｜MD 标签口径可读性

- **发现**：MD 冻结 10 case 表的『M16 rate』列取的是该 case 业务过滤下的整群 M16（如 P1=0.2117，即 2018-03 全部 delivered 订单的 D04 代表评分率），而相邻『全量候选』列是 band+logistics 过滤后的评论数（P1=881）。业务读者可能把 0.2117 误读为『late+bad 的差评率』；late 组单独率（0.6775）与 on_time 组（0.1049）只在 JSON 的 order_cohort_stats.m16_late/m16_on_time。
- **为何非阻断**：口径本身正确且在 counting_legend.order_m16 与 JSON 中显式定义，MD 亦在『计数说明』行给出分列定义；属人读呈现的标签精度问题，不构成事实错误或数值缺陷。
- **建议**：MD 表头或表注把该列改写为『M16 rate（该 case 业务过滤整群，订单级 D04 代表评分）’，并在同表补 late/on_time 两列，避免读者把订单级率与评论级候选数混读。

### NB-02｜MD 渲染小节标签

- **发现**：MD『空候选/零索引路径：…』一行把 B1_global（request_sent=True，800 候选的正常检索）也列入，源于渲染器对所有含 retrieval_proof 的条目一律拼接，该小节标题因此过度概括。
- **为何非阻断**：数值与语义均正确（B1 的 request_sent=true 是真实检索事实），仅小节归属标签不准；JSON 中字段名与取值无歧义。
- **建议**：渲染时把『零索引短路』与『正常检索』分两组呈现，或把标题改为『检索/短路路径』。

### NB-03｜覆盖率呈现

- **发现**：MD 只并列展示『全量候选 / 已加载非空 / 已索引』三个原始计数，未直接给出覆盖率百分比（JSON 有 coverage_indexed_over_total_raw，如 P1=16/881≈1.82%）。
- **为何非阻断**：覆盖率可由同表三列直接读出且 JSON 有精确值，业务可读性基本达标；root 要求的『覆盖率与全量统计并列』在计数层面已满足。
- **建议**：MD 表增一列『已索引/全量覆盖率』，使覆盖关系对业务读者一眼可见。

### NB-04｜测试覆盖缺口（本次失配的成因）

- **发现**：tests/m4 中 test_fresh_compute_and_missing / test_index_detects_change 只验证 build_artifact_index 函数会现算，但没有任何断言检查『已发布的业务报告 artifact_index 与当前磁盘源码一致』；这正是 B-01 可以发布出去而未被拦截的成因。
- **为何非阻断**：属测试覆盖增强项，不影响已发布报告的数值正确性；本次失配已由 B-01 单独阻断。
- **建议**：在报告生成末端加发布前自检（逐条重算 artifact_index 与磁盘比对，不一致即拒绝写盘/拒绝提升），并补一条针对已发布报告与当前源码一致性的测试。

### NB-05｜失败副产物落点

- **发现**：CLI 在 OverwriteRefused 时把 <stem>.FAILED.json 写在目标目录内；当目标指向已冻结的 docs/implementation/M4-05 时，会在该冻结目录新增一个失败副产物文件（已冻报告本身未被改动）。本审批者实测时该文件由我的探针产生，已立即删除，目录已恢复原状。
- **为何非阻断**：已冻成功载荷未被覆写或污染（sha 不变），仅新增一个自述失败的文件；不影响任何结论与数值。
- **建议**：把拒绝/失败副产物统一写入隔离 Temp 目录（CLI 已有 TEMP_DIR 约定），避免在受保护目录落任何新文件。

### NB-06｜公共辅助函数的上限语义

- **发现**：services/m4_query_filters.py 的 candidate_keys_sql（全量候选键列举）带硬 LIMIT 1500（DEFAULT_KEY_LIMIT），无法枚举超过 1500 的全量候选（如 P10 实测 5385）。实测该函数在发布路径上并未被使用（run_case 与 run_boundaries 均走 indexed_only=True 的 indexed_keys_sql；计数走 COUNT(DISTINCT) 无 LIMIT），故不影响任何已发布数字。
- **为何非阻断**：不影响本阶段已发布报告的任何数值或结论；仅作为后续 20 case 评测的公共辅助函数有静默截断风险。
- **建议**：在 docstring 显式写明该上限与『仅用于小样本键集枚举，不可用于全量候选』，或提供分页/去上限入口，避免后续调用者误用。

## 检查项（checks）

| id | 检查 | 方法 | 证据 | 结论 |
|---|---|---|---|---|
| R1-01 | 绑定当前执行报告版本（root 指定 sha256） | 对 docs/implementation/M4-05/execution_report.json 做字节级 SHA256 实算，与 root 交付值 b5dd9f5c…5472 比对；未使用历史轮次值。 | 实算 b5dd9f5ce9bcaa8779b060c5634ba824b05bd4b604421e449ddfe52aa3555472 / 25515 bytes，与 root 指定值一致；JSON report_version=2（唯一权威整数），MD 版本行『报告版本：**2**』由其渲染（MD 8435fc0b…0816b / 8798 bytes）。 | **pass** |
| R1-02 | 审批者身份以 root 保存的 dispatch 收据为准（不猜 job/session/tier/model/provider） | 实读 docs/implementation/runtime/M4-05_flash_review_dispatch.json 全字段；未使用任何推测值。 | 收据实读：id=hub-5-mx92zyog，sessionId=session-11d8140e-f9f0-4ac2-b833-0bb23e652a7a，tier=flash，model=MiniMax-M3.1-Flash，provider=yijing，status=running，startedAt=2026-12-04T14:30:59.920Z。收据 sha d8c33a9f8d0a6182440d662ec23f493ca321a1df597ef5d0c87030bbf3e27a0f / 253 bytes。 | **pass** |
| R1-03 | 执行者身份绑定 origin 收据（不把续办回合冒称新 spawn） | 实读 docs/implementation/runtime/M4-03_pro_dispatch.json 与 M4-03_pro_completion.json，并与 execution_report.json.executor 字段比对。 | origin 收据：hub-2-mx8hm9eq / session-da2c37a1-8b36-4e57-91d3-f82b45f0edfc / pro / glm-5.3-flash / yijing；completion 收据 status=done stopReason=completed。execution_report.executor.dispatch 六字段与 origin 收据逐字一致，且明确写『同附着 session 续办…无新 spawn job』，未冒称每次续办为新派发。 | **pass** |
| R1-04 | 审批独立性（不同会话；源码作者不自审） | 比对审批 session 与执行 session；核对本审批者在本轮未参与任何实现/写入。 | 审批 session-11d8140e… ≠ 执行 session-da2c37a1…（不同会话）；本审批者未修改任何执行物/代码/数据/服务/权限/KB/global，未派任务，未读取任何 agent 私有 analysis；全部新产物仅落隔离 Temp 与 docs/implementation/reviews/。 | **pass** |
| R1-05 | 业务报告 artifact_index 与磁盘逐条实算（root 指定的必查内嵌绑定） | 遍历当前 m4_05_analysis_report.json.artifact_index 全部 27 个条目，对每个 path 独立实算 sha256/bytes 并比对；同时以隔离 fresh --run-report 重生成一份作对照。 | 27 条中 26 条与磁盘逐字节一致；唯一不一致：scripts/smoke/logistics_review_query.py —— 报告 artifact_index 记 sha256=85b9600462d7802fbcddd344564add2b81088ca8bcdd58aa01ede6e78e72a388 / 7299 bytes，磁盘实际为 fc883006941f85fac681ee4953d19ca1f6b3f6a93af792392e69a0c45b5646e2 / 7543 bytes。隔离重跑生成的 artifact_index 对该项为 fc883006…（与磁盘一致），证实报告内嵌绑定为陈旧值。详见 B-01。 | **fail** |
| R1-06 | 隔离完整闭环实跑（SQL→候选→范围内检索→校引→Markdown 报告） | 在隔离 Temp 目录真实执行 .venv/Scripts/python.exe -X utf8 scripts/smoke/logistics_review_query.py --run-report --out <隔离目录>（实连 Doris + RAGFlow，零重建索引/零重嵌）。 | exit=0，耗时 9.19s，产出 10 case + 9 边界 + 78 条引用 + 全量交叉核对 + MD；隔离产出 json sha 12cfecfad0184f9f26368f2c07b50101a69d23e62fd8aa32d2c0cc734d9b84cb。与已冻报告逐字段比对：10 case 数值/引用键集 0 差异，9 边界 0 差异，business_report 全等，snapshot all_equal=true，audit 78/0。已冻 docs 工件运行前后 sha 不变。 | **pass** |
| R1-07 | 订单级统计独立复算（自写 SQL，不用被测模板造 expected） | 本审批者自写聚合 SQL 直查 commerce_dw.m4_v_order_scope（is_delivered=1 口径），逐值对照冻结 18 case oracle（docs/implementation/runtime/M4_independent_oracles/oracles.json）。 | R1 全群：orders=96478 rated=95832 unrated=646 bad=12273 late_rated=6381 late_bad=3983 on_time_rated=89443 on_time_bad=8289（=C02/C03 全值）；C01 全状态：99441/98673/768/14494 avg=4.0864（=C01/C12）；B2 2018-06：6099/6075/24/607 late_rated=71 on_time_rated=6001（=C04）；B3 2018-07：6159/6121/38/592 200/5918（=C04）；B4 SP：40501/40273/228/4304 1786/38480（=C06）；B5 双品类 EXISTS 并集去重：14139=5495+8647−3（=C08）；B6 2016-11：全 0、avg=NULL（=C05）；B7 2016-09：1/1/0/1；B8 2016-12：1/1/0/0；B9 2018-06×SP×health_beauty：366/365/1/26 rate=26/365=0.0712（无 expected，实测）。全部与报告及 oracle 一致。 | **pass** |
| R1-08 | D04 代表评分非 MAX（订单代表评论口径） | 在同一 cohort 上对比 rep_review_score_d04 与 rep_review_score_dwd_max，统计不等单量。 | 全局 delivered_valid 群中 103 单 rep_review_score_d04 ≠ rep_review_score_dwd_max（如 2018-06:0、2018-07:3、SP:45、双品类:10、全群:103），证实所用为 D04 代表评分而非 MAX(score)；报告列 rep_review_score_d04，未出现 MAX 口径混用。 | **pass** |
| R1-09 | 计数分列与口径（eligible/rated/unrated/bad、late/on_time、分母/排除数三列、M13 与 M16/M15 分开） | 解析报告 counting_legend、order_cohort_stats、oracle_crosschecks 的列结构；并以自写 SQL 验证 rated+unrated=orders 不变量。 | 订单级列齐备：delivered_valid_orders（分母/eligible）、m13_eligible_orders、m13_excluded_in_delivered（排除数）、rated/unrated/bad_1_2、late/on_time 的 full/rated/bad/unrated。rated+unrated=orders 在 R1/2018-06/2018-07/SP/2016-09/2016-12/2016-11 实测成立。oracle_crosschecks 中 m13_*（delivered_total/base/late/缺失估计/缺失送达/时序异常）、m15_*（代表评分订单/均值）、m16_*（bad/rated）三族分列，未混用。 | **pass** |
| R1-10 | 全量统计范围与过滤 SQL 一致（排除数与分母口径显式） | 核对 cohort_stats 模板渲染出的实际 WHERE 与 oracle population 字段；核对 C01 全状态面与 C02 delivered_valid 面分开断言。 | B1 同时给出两口径：m4_stats_global_all.sql（不限状态，C01 99441）与 m4_stats_cohort.sql（WHERE is_delivered=1，C02 96478），并显式给出 m13_excluded_in_delivered=8；未把全状态 oracle 直接当 is_delivered=1 的期望。 | **pass** |
| R1-11 | 0 分母率 NULL / 缺值不补 0 / SUM=NULL→0 仅限合法聚合语义 | 故障注入 + 独立 SQL：实跑 2016-11 空月 cohort；并统计全库 score_rated 是否存在 NULL（若存在则 SUM(1-score_rated) 的 unrated 口径会失真）。 | 空月实测：orders=0 rated=0 unrated=0 bad=0、rate_raw=null、rate_4dp=null、avg_rep=null（率 NULL 不显示 0.00%）；全库 score_rated NULL 数=0、rep_review_score_d04 NULL 数=768（=未评分订单数），故 _ints 的 NULL→0 仅在 COUNT=0 空集语义触发，不掩盖 SQL 错误。 | **pass** |
| R1-12 | 任一比较组 n<30 → 探索性提示（不只检查单组） | 检查 _rate_block 的逐组标记与报告 exploratory_groups 呈现；并以自写 SQL 复核 B7/B8 两组的 rated。 | exploratory_low_n 按每组 rated<30 独立标记，exploratory_groups 汇总三组；B7 2016-09：late_rated=1、on_time_rated=0 → 两组均标记；B8 2016-12：late_rated=0、on_time_rated=1 → 标记；B6 空月三组均标记。10 冻结 case 与 R1 两组 rated 均≥30 故未标记，符合规则而非遗漏。 | **pass** |
| R1-13 | raw 评论证据与订单代表评分分离；other 不冒充 M13 合格 late/on_time | 核对 SQL 生成（m4_query_filters.business_clauses）与报告 counting_legend.separation、citations 字段命名。 | score_band 仅进入 evidence 面 SQL（e.review_score IN (…)）；订单 cohort 参数不含 band/logistics（order_business_params 只传 CATEGORY_LIST/PURCHASE_YM/STATE_LIST/WINDOW_*）。other 生成 o.m13_eligible = 0，与 (m13_eligible=1 AND late_group=…) 分支并列且语义不同；报告显式声明 other 为检索对照、不进入 M16 对比。 | **pass** |
| R1-14 | 三路计数分列与覆盖率分母（全量候选含空正文；已索引 ≠ 全量） | 独立复算 10 case 与 9 边界的 total/非空/indexed 三路计数，并核对覆盖率分母。 | 独立 SQL 复算与报告逐边界逐 case 全等（如 P1 881/16/16、P10 5385/41/41、P8 1712/25/25、B1 41690/320/320、B5 14409/117/117、B9 370/3/3、B6 0/0/0、B7 4/0/0、B8 1/0/0）；已索引⊆全量候选恒成立；覆盖率分母用含空正文的全量候选（P1=16/881≈1.82%），search.coverage 仅含已给入候选口径且 scope_statement 逐字保留『已索引候选范围 TopK（非全库 TopK 相交）』。 | **pass** |
| R1-15 | loaded_sanitized_nonempty 命名诚实（不冒称全量原文非空） | 独立探针直接统计全库 evidence 面的 sanitized_text 非空数与 text_ready=1 数，判定视图是否投影了全量原文非空 flag。 | 全库：total_all=99224、sanitized_text 非空=800、text_ready=1=800、index_ready=1=800。即视图只对已加载 800 语料投影正文与 text_ready，确实不存在全量原文非空 flag；报告据此命名 loaded_sanitized_nonempty 并置 full_source_nonempty_count=null（未新增仓字段/未改已批视图）——与事实相符，非掩盖。 | **pass** |
| R1-16 | 候选评论 raw_score 不冒充订单代表评分 | 检查 citations 字段与订单统计取数列的来源分离。 | citations 字段名为 raw_review_score（单条评论分），订单统计取 rep_review_score_d04（订单代表分），两者不共轴；报告无任何『引用差评率』字段（引用条数不参与任何比率）。 | **pass** |
| R1-17 | TopK 引用不当作全量主题频率；延迟-差评仅观察关联 | 通读报告 limitations、business_report.late_vs_on_time 与 MD；检索关键词面为『TopK 引用/主题比例』等表述。 | 报告无主题频率/占比型断言；limitations 明写『M16 差评率为订单级口径；不能用 TopK 主题比例或样本比例替代』『late/on_time 为观察关联非因果；不生成行业外推』；R1 结论为『观察关联非因果』，无归因（未出现罢工/因果/行业外推表述）。 | **pass** |
| R1-18 | 78 条引用逐条独立审计（六重校验 + 可回真实清洗源文本） | 本审批者自写 SQL 重算每 case 的候选键集（indexed 与全量两套），逐条比对 review_key/order_id/review_score/doc_id/chunk_id/dataset_id/content_sha256，并把 text_pt 与 DB 真实清洗源文本 commerce_dw.m4_v_review_evidence_v2（text_ready=1，800 行）做逐字节比对。 | 78/78 通过：全部 ∈当前 SQL indexed 候选且 ∈全量候选；order_id/review_score 与归档 manifest 一致；content_sha256 == manifest.sanitized_text_sha256 == sha256(DB 正文)；doc_id/chunk_id/dataset_id == 当前激活索引映射（index_version=b80e9cc0…，active=true）；text_pt 与 DB 真实清洗源文本逐字节相等（无伪造/无中文伪译文）。初次出现的 6 条 P10 告警经复核实为本审批者自写探针 LIMIT 1500 截断所致（该 case 全量候选 5385），以无 LIMIT 的 COUNT 与逐键回查确认全部合法。 | **pass** |
| R1-19 | MD 与 JSON 同源一致（JSON 为唯一权威） | 以隔离重跑产出的 MD 与已冻 MD 做逐行 diff；并核对已冻 MD 的 sha 与 execution_report 声明的 md_sha256。 | 已冻 MD 836978c1cdb07b06bd4f272ebe5a9c451d816e1680867c3528a5a679debcfb2f / 6752 bytes == execution_report.deliverables.business_report.md_sha256；与隔离重跑 MD 逐行比对：仅 generated_at_utc 一行不同，其余 71 行全等（MD 为 JSON 机械渲染）。 | **pass** |
| R1-20 | 起止快照漂移 fail-closed（单 case 与报告两级；不得 ok/exit0） | 进程内 monkeypatch _snapshots 使第二次读到的 index/corpus 版本漂移，分别驱动 run_case_isolated 与 run_report_isolated。 | 单 case：返回 ok=False、无成功载荷、产出隔离 drift_case.FAILED.json（code=REPORT_SNAPSHOT_DRIFT）；报告级：ok=False、无 m4_05_analysis_report.json、产出 m4_05_analysis_report.FAILED.json（code=REPORT_SNAPSHOT_DRIFT）。CLI 侧 ok=False → 打印 FAILCLOSED 并以 exit=6 非零退出；不存在『记录 false 却仍 ok/exit0』路径。 | **pass** |
| R1-21 | 覆写防护（默认不覆写已冻报告；隔离输出；显式 --overwrite 才允许） | 实跑 --run-report --out docs/implementation/M4-05 与 --run-case P1 --out <已存在文件>，比对运行前后已冻工件 sha；并实跑 --overwrite。 | 两次默认调用均 FAILCLOSED/exit=6，已冻 m4_05_analysis_report.json 运行前后 sha 均为 e7077243…（未变）；加 --overwrite 后 exit=0 正常写入新隔离路径。已冻目录不产生成功载荷。 | **pass** |
| R1-22 | 空候选 / 零索引 → 本地短路不发 HTTP（并出明确空证据） | 实读报告 B6/B7/B8 的 retrieval_proof，并以注入式探针驱动 ReviewRetriever.search 空键集。 | 报告 B6（total=0/indexed=0）、B7（total=4/indexed=0）、B8（total=1/indexed=0）均记 empty_candidates_request_sent=false，short_circuit 文案为『候选为空或候选均未索引——本地短路，不发送请求（禁止空 document_ids）』；注入探针确认空键集时 request_sent=false、chunks=0，无 HTTP。 | **pass** |
| R1-23 | 模板/执行异常不得静默补 0（失败不转成成功零值） | 以未知参数键调用 render_template；并检查 CLI 顶层对失败的处置。 | render_template('m4_stats_cohort.sql', {'UNKNOWN_PARAM_XYZ':'1'}) 抛 ClientRefused(code=TEMPLATE_PARAM_UNKNOWN)，未返回 0 值；异常经 _failclosed/FAILED.json 落地并以非 0 退出，不产生成功报告。 | **pass** |
| R1-24 | 引用篡改 / 未知 chunk → 拒绝出文（不静默全库检索） | 注入式故障：改写语料行 sanitized_text（manifest sha 不变）与改写引用 chunk_id，分别驱动 run_case。 | 篡改文本 → CITATION_TEXT_SHA_MISMATCH；改写 chunk_id → CITATION_MAPPING_MISMATCH；两次均抛 ReportAuditFailed 拒绝出报告，未出现静默降级为全库检索。 | **pass** |
| R1-25 | Markdown 业务可读性（典型引文 / ID / 覆盖率 / 核心统计 / 局限） | 通读已冻 m4_05_analysis_report.md 全部 72 行，核对引文样本、标识、覆盖、统计与局限。 | MD 含 3 条可核 PT 典型引文（review_key/order_id/doc_id/chunk_id/sim/content_sha16/原文）、全量候选与已索引分列计数、R1 late/on_time 核心统计与 53.1523 百分点差、全量口径交叉核对、9 边界表、6 条局限；显式声明『原文引用，无翻译/无伪造译文』。业务读者可读；标签与覆盖率呈现有 3 处可改进项（见 NB-01/02/03）。 | **pass** |
| R1-26 | 保护基线零漂移（04 已批模块 / root protected hashes / 03·02·D6·D7） | 把 M4-04_review.json 记录的 04 已批模块 sha 与 runtime/M4_pre_dispatch_protected_hashes.json 与磁盘逐条实算比对。 | review_retrieval.py=b05859fe…、review_index.py=9a160faf…、m4_ragflow_transport.py=966c7387…、m4_corpus_client.py=e9a52369…、m4_release.py=cd675d36… 均与 04 已批绑定一致；protected 基线 sql_guard.py=69056fd5…、doris_client.py=215f6aaa…、agent/llm.py=6cc9523c…、tools/ragflow_tools.py=b68b113e…、tools/db_tools.py=d43ca746… 全一致；『不改 04 已批模块』属实。 | **pass** |
| R1-27 | 归档完整性与不可变历史（turn7 v1 + 补正前精确旧字节 3/3） | 实算归档件 sha，并把 runtime/M4-05_pre_review_source_snapshot/snapshot_manifest.json 的 expected_in_initial_business_report 与首版业务报告 v1 的 artifact_index 对照。 | v1 业务报告归档 sha=0217142e…（== execution_report.pinned_byte_identity.business_report_v1_archive_sha256），其 artifact_index 三项（caad6098…/96ab3c2e…/940f8dd1…）与 snapshot_manifest 的 expected_in_initial_business_report 逐项相同；归档的 3 份精确旧字节现仍在快照目录且 sha 未变（3/3 精确匹配）——历史可回溯，未把旧 SHA 当当前。 | **pass** |
| R1-28 | secret 零泄露（独立扫描公开 artifact 与源码） | 本审批者自写扫描：对 10 个 M4-05 公开 artifact/源码做 pwd/secret/api-key/token 赋值、Bearer、DORIS_APP_PASSWORD、Authorization 头、长 base64、JWT 形态匹配（排除 64-hex 哈希与纯数字高精度率串）。 | findings=0（2 条长串命中经核为文件路径 knowledge/generated/m4/release/manifests/ 的误报）；未见明文凭据、auth header、完整第三方 raw error 或未脱敏栈。 | **pass** |
| R1-29 | LLM 调用如实分列（实际未调用则标未调用） | 在 M4-05 三个模块内检索 llm/openai/chat-completion/agent 等调用路径；核对报告 llm 字段与 M4-01_llm_readonly_audit 的『attempted/succeeded 分列』要求。 | M4-05 模块内无任何 LLM/agent 调用路径（仅 used:false 声明与文案）；报告 llm.used=false 并注明『全部用例未调用 LLM；如后续使用仅解释并记录尝试/响应/模型版本』，与事实相符——不存在把未调用伪装为调用成功，亦未虚构响应。 | **pass** |
| R1-30 | 不过度声称（受控模板 CLI 闭环 ≠ 完整自然语言 Agent/API/UI/M5） | 在 execution_report.json/.md 与业务报告 JSON/MD 中检索 M5/M4-06 完成、自然语言 Agent、API/UI 交付、生产就绪等表述。 | 业务报告 JSON/MD 无任何过称表述；execution_report 中 M4-06/G4 相关均为显式『仍 gated / 不自开 M4-06』的未完成声明；review_status=『awaiting root 派不同会话 flash 正式审批 05；NOT self-approved』。未把受控模板 CLI 闭环宣称成完整 Agent/API/UI 或 M5 完成。 | **pass** |
| R1-31 | 测试套件实测（不自述成绩） | 本审批者实跑 .venv/Scripts/python.exe -X utf8 -m unittest discover -s tests/m4 与 test_logistics* 模式。 | tests/m4 全套：Ran 134 tests → OK（exit=0）；logistics 两件：Ran 32 tests → OK（exit=0）。覆盖含快照漂移/传输未知态/CorpusRefused failclosed、覆写拒绝/允许、空月 SUM=NULL→0、_ints None→0、loaded_sanitized 别名、9 边界与 oracle id、rate 0 分母 NULL、双组 exploratory。 | **pass** |
| R1-32 | 报告引用版本来自当前 M4 pointer（非 02 静态 not-loaded 捕获字段） | 实读 knowledge/generated/m4/release/index_pointer.json（seq=2）与报告 provenance.index 比对；并以隔离重跑确认非硬编码。 | 当前 pointer：release_seq=2、index_version=b80e9cc017a539b45734acf30163d13e4d8b812d4ec2e9da2fdb76eda8341cbe、binding_sha256=57ab2c07…、expected 800/800/800；报告 provenance.index 与之一致，index_version_source 声明『当前 M4 index_pointer（非硬编码；非 02 静态 not-loaded）』；隔离重跑实时读到的仍是同一值（未硬编码 seq2）。 | **pass** |
| R1-33 | 无翻译不伪造葡语原文（中文解释标注） | 通读 MD 引文节与全部 citations 的 text_pt 字段；比对 DB 真实清洗源文本。 | MD 标题即『PT 典型引文示例（P1；全部 78 条见 JSON；原文引用，无翻译/无伪造译文）』；78 条 text_pt 与 DB 真实清洗源文本逐字节相等（见 R1-18）；报告未生成任何中文译文冒充原文，也未把代理标注当人工。 | **pass** |
| R1-34 | 单 case CLI 退出码语义与隔离输出路径 | 实跑 --list-cases / --validate / --run-case / --run-report 并记录退出码；核 --validate 的 sql_guard 覆盖。 | --list-cases exit=0；--validate exit=0 且 10/10 case 的 candidate_keys/indexed_keys/candidate_counts 三条 SQL 全部通过 sql_guard 白名单校验（statement_type=Select）；--run-case P1 exit=0 且 8 条引用；--run-report exit=0；失败路径（覆写拒绝/快照漂移）exit=6 非零。 | **pass** |

## 治理承接与退修历史

### 技术文档/DSH执行任务/M4/M4-05_root_pre_review_focus.txt（root 提交前定点补正，7 项）

- 闭环状态：7/7 已由本轮独立实测闭环确认
- ①unrated 补全：已实测 late=153 / on_time=493（由自写 SQL 6534−6381=153、89936−89443=493 独立复核），不再显示为未知；rated/unrated/bad 分组补全，raw 证据与 D04 订单统计分离 —— 见 R1-07/R1-13。
- ②nonempty 计数诚实化：已独立证实视图仅投影 800 条正文且 text_ready=1 亦为 800，全量原文非空 flag 确不存在；现名 loaded_sanitized_nonempty、full_source_nonempty_count=null，覆盖率分母仍用含空正文的全量候选 —— 见 R1-14/R1-15。
- ③单 case 起止快照强检：注入漂移后 ok=False + REPORT_SNAPSHOT_DRIFT + 无成功载荷 + exit≠0，不再出现『记录 false 却仍 ok/exit0』 —— 见 R1-20。
- ④CLI 隔离输出与覆写防护：--out/--overwrite 齐备，默认拒绝覆写已冻目标（exit=6、已冻件 sha 不变），失败落在隔离 FAILED 文件 —— 见 R1-21、NB-05。
- ⑤业务边界：B1..B9 全部真实受控 SQL 实测（非仅 10 个语义 pair），含全局双口径、2018-06/07、SP、双品类 EXISTS 去重、2016-11 真零、2016-09/2016-12 低 n，以及月×州×品类组合 B9（无 expected 不伪造） —— 见 R1-07/R1-14。
- ⑥空月与低 n：空月 COUNT=0 计数为 0、率为 NULL、空证据不发 HTTP；低 n 按逐组 rated<30 标探索性；未把 SQL 错误统一补 0 —— 见 R1-11/R1-12/R1-22/R1-23。
- ⑦MD 可读性：含可核 PT 引文、review_key/ID、范围与覆盖、核心统计与局限；无翻译未伪造 —— 见 R1-25/R1-33（呈现改进项见 NB-01/02/03）。

### docs/implementation/runtime/M4_05_business_boundary_support.json/.md（辅助 pro 只读源 oracle 引用与纯文件候选，非实测通过）

- 闭环状态：未把辅助稿当成绩；其候选与预期均由本审批者以真实受控 SQL 独立复算后才采信
- 本
- 轮
- 未
- 直
- 接
- 引
- 用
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
- 每
- 个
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
- 均
- 与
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
- 或
- 本
- 审
- 批
- 者
- 自
- 写
-  
- S
- Q
- L
-  
- 结
- 果
- 对
- 照
- （
- 见
-  
- R
- 1
- -
- 0
- 7
- ）
- 。
- 该
- 辅
- 助
- 稿
- 的
- 『
- 语
- 料
- 内
- 候
- 选
- 』
- 数
- 字
- 与
- 本
- 轮
- 实
- 测
-  
- i
- n
- d
- e
- x
- e
- d
-  
- 计
- 数
- 一
- 致
- （
- 如
-  
- 2
- 0
- 1
- 8
- -
- 0
- 6
- =
- 5
- 1
- 、
- S
- P
- =
- 3
- 2
- 0
- 、
- 双
- 品
- 类
- =
- 1
- 1
- 7
- 、
- 2
- 0
- 1
- 6
- -
- 1
- 1
- /
- 0
- 9
- /
- 1
- 2
- =
- 0
- ）
- ，
- 但
- 其
- 自
- 述
- 的
- 『
- 8
- 0
- 0
-  
- 之
- 外
- 全
- 量
- 候
- 选
- 待
-  
- S
- Q
- L
-  
- 验
- 证
- 』
- 部
- 分
- 已
- 由
- 本
- 轮
- 实
- 测
- 补
- 齐
- （
- P
- 1
- =
- 8
- 8
- 1
- 、
- P
- 1
- 0
- =
- 5
- 3
- 8
- 5
- 、
- P
- 8
- =
- 1
- 7
- 1
- 2
-  
- 等
- ）
- 。

### docs/implementation/runtime/M4_05_report_audit_advisory.json/.md（报告层反例建议，非审批、非实测）

- 闭环状态：本审批者独立选择并实测了适用反例（不照抄建议、不当作测试结果）
- A
- 1
-  
- 口
- 径
- 混
- 淆
- （
- R
- 1
- -
- 1
- 3
- /
- R
- 1
- -
- 1
- 6
- ）
- 、
- A
- 2
-  
- 全
- 量
-  
- v
- s
-  
- 索
- 引
- 分
- 母
- （
- R
- 1
- -
- 1
- 4
- /
- R
- 1
- -
- 1
- 5
- ）
- 、
- A
- 3
-  
- 起
- 止
- 快
- 照
- 漂
- 移
- （
- R
- 1
- -
- 2
- 0
- ）
- 、
- A
- 4
-  
- 部
- 分
- 失
- 败
- 拒
- 绝
- 出
- 文
- （
- R
- 1
- -
- 2
- 4
- ）
- 、
- A
- 5
-  
- 空
- 候
- 选
- /
- 低
-  
- n
- /
- 零
- 分
- 母
- （
- R
- 1
- -
- 1
- 1
- /
- R
- 1
- -
- 1
- 2
- /
- R
- 1
- -
- 2
- 2
- ）
- 、
- A
- 6
-  
- 原
- 文
-  
- h
- a
- s
- h
-  
- 绑
- 定
- （
- R
- 1
- -
- 1
- 8
- ）
- 、
- A
- 7
-  
- 过
- 期
-  
- i
- n
- d
- e
- x
- _
- v
- e
- r
- s
- i
- o
- n
- （
- R
- 1
- -
- 3
- 2
- ）
- 、
- A
- 8
-  
- 模
- 板
- 静
- 默
- 失
- 败
- （
- R
- 1
- -
- 2
- 3
- ）
- —
- —
-  
- 均
- 在
- 当
- 前
- 实
- 现
- 上
- 以
- 故
- 障
- 注
- 入
- 或
- 独
- 立
-  
- S
- Q
- L
-  
- 实
- 测
- 确
- 认
- 行
- 为
- 正
- 确
- ；
- 建
- 议
- 中
- 的
-  
- s
- e
- q
- 2
-  
- 快
- 照
- 未
- 被
- 当
- 作
- 硬
- 编
- 码
- 契
- 约
- （
- 当
- 前
- 值
- 实
- 读
-  
- p
- o
- i
- n
- t
- e
- r
- ，
- 见
-  
- R
- 1
- -
- 3
- 2
- ）
- 。

### root 在 turn8 修改前的 3 份精确旧字节快照（runtime/M4-05_pre_review_source_snapshot）

- 闭环状态：按不可变历史对待，未把旧 SHA 当当前
- 归
- 档
- 的
-  
- 3
-  
- 份
- 旧
- 字
- 节
- 现
- 仍
- 在
- 原
- 位
- 且
-  
- s
- h
- a
-  
- 未
- 变
- （
- 3
- /
- 3
-  
- 精
- 确
- 匹
- 配
- ）
- ，
- 其
-  
- S
- H
- A
-  
- 仅
- 用
- 于
- 解
- 释
-  
- B
- -
- 0
- 1
-  
- 的
- 成
- 因
- 与
- 证
- 明
-  
- t
- u
- r
- n
- 7
-  
- v
- 1
-  
- 归
- 档
- 链
- 完
- 整
- ；
- 本
- 轮
- 所
- 有
- 『
- 当
- 前
- 源
- 码
- 』
- 判
- 定
- 一
- 律
- 以
- 磁
- 盘
- 实
- 算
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
- a
- 6
- 2
- b
- f
- 7
- 1
- 8
- …
- /
- 2
- e
- 8
- 6
- a
- 4
- e
- f
- …
-  
- 为
- 准
- （
- 见
-  
- R
- 1
- -
- 0
- 5
- 、
- R
- 1
- -
- 2
- 7
- ）
- 。

## 未核 / 超出范围

- M4-06 / G4 完整收口：属后续阶段且仍 gated，本轮未启动、未评估。
- 800 索引的构建过程与 ES 向量维度：按 root 指示沿用 M4-04-review-3 pass 的已核结论（未重建索引、未重嵌、未遍历 800 doc），本轮只核了当前激活索引映射本身（active=true、index_version=b80e9cc0…、映射 800 键）。
- 冻结 18 case oracle 数值本身对原始 CSV/JSONL 源文件的再推导：属 M4-02 独立 oracle 范围（已 pass）；本轮改为对照实时 Doris 视图与归档 corpus manifest 复核，与 oracle 逐值一致。
- docs/implementation/runtime/M4_semantic_label_support/cases.json 的 human_confirmed=false：该属性为 20 case silver 标注文件的既有状态，非 M4-05 引入；M4-05 未据此宣称人工确认，CLI --list-cases 如实透出该字段。仅作 carry-forward 观察，不计为 M4-05 缺陷。
- M4-01_llm_readonly_audit.json 提及的『calls0 不等于未尝试』：本阶段无 LLM 调用路径（M4-05 模块内不存在 llm/openai/agent 调用），故不触发 attempted/succeeded 分列要求；本轮仅核到『报告如实标未调用』这一层（R1-29），未审计 D07 NL-eval 的历史计数差异。

## 闭环声明

- **CL-01**：root 指定的必查内嵌指纹失真已独立实算确认并定性为真实阻断（B-01），并已一次性核完全其余功能与证据面：R1-06…R1-34 共 29 项检查全部 pass，无第二个阻断项。
- **CL-02**：隔离 Temp 输出达成：完整业务报告在独立目录真实复跑成功（10 case + 9 边界 + 78 引用 + 全量交叉核对），已冻 docs/implementation/M4-05/ 全部 6 个工件的 sha 运行前后不变，未覆写任何已冻 artifact。
- **CL-03**：退修历史保留：本轮为 M4-05 首次正式审批（此前无 M4-05 review），故 reviews/history/ 无 M4-05 前轮可归档；阶段自身历史（turn7 v1 → v2）及其补正前精确旧字节快照均以原字节保留在 superseded/ 与 runtime 快照目录，本 review 以只读方式核验其完整可回溯（R1-27）。
- **CL-04**：本审批者不自行开启后续阶段：结论仅限 M4-05 本阶段范围；后续是否派 M4-06 由 root 依据本 review 与执行者收据决定，本审批者不自开后续、不改执行物。

## 指纹（只绑不可变工件；不绑 root 放行即变的协调台账）

| 对象 | sha256 | bytes |
|---|---|---|
| reviewed_execution_report | `b5dd9f5ce9bcaa8779b060c5634ba824b05bd4b604421e449ddfe52aa3555472` | 25515 |
| reviewed_execution_report_md | `8435fc0be10c4da8427fe1825d31c7011ee87e922e4f33a8dcf8464dca30816b` | 8798 |
| reviewed_business_report | `e7077243fb8b3055b2ad230ce2c47aa52e90602337aef0427272b5b10ff21acd` | 165501 |
| reviewed_business_report_md | `836978c1cdb07b06bd4f272ebe5a9c451d816e1680867c3528a5a679debcfb2f` | 6752 |
| M4_05_current_source_cli | `fc883006941f85fac681ee4953d19ca1f6b3f6a93af792392e69a0c45b5646e2` | 7543 |
| M4_05_current_source_service | `2e86a4ef28aef1391d74ca6d8542020cef0904a52da572b54bc59f6c5f9a2093` | 49302 |
| M4_05_current_source_filters | `a62bf718f409d3c0e72e23cb34eb2a2018250e8dbc05dc9d9cfc26b7c7e8649c` | 11648 |
| **M4_04_approved_unchanged** | | |
| services/review_retrieval.py | `b05859fe0cf7db6061f6286bc210e688fd24077be3c24ab09ab42a0d5e151a1a` | 14082 |
| services/review_index.py | `9a160faf2f99faebd5abd0ecf907a87e7e22b3e3ccac39eab0f71bc0add9f1ce` | 12567 |
| services/m4_ragflow_transport.py | `966c7387f6e6b05fe9201817b289eb815a35327f6ffb6f14cf5430d2549aa74f` | 8770 |
| services/m4_doris_client.py | `47a4fb1b3c312e7e360f35ac84d22c9a079023a9e9bfdbd1324df131e0af5bb3` | 14470 |
| services/m4_corpus_client.py | `e9a523697bd3b8bb15db27111e98bf9b18bd7f3c36ef653f74078644b27b8ed4` | 9184 |
| services/m4_release.py | `cd675d3600fc8e3dd51f9259ccd7074392e77f3d5fb55761111aa931a4cd9426` | 20227 |
| **protected_baseline_unchanged** | | |
| services/sql_guard.py | `69056fd58f8939d95e318e4a627cd4efa47aefc694dca222e26c968750f83799` | 11282 |
| services/doris_client.py | `215f6aaa9fd63c8216ae77492b04149569f4c11b365be22c47273f1cd92426e3` | 23223 |
| **release_pointers_current** | | |
| knowledge/generated/m4/release/index_pointer.json | `1dd2efcd2bcba47293c0b4ed420a7903ab7cc7f727c7e1235705b13913c284f1` | 801 |
| knowledge/generated/m4/release/corpus_pointer.json | `041e9616f379593d5a9af231942708b5b5eff84aa75211e06f489fbcf328efd0` | 645 |
| knowledge/generated/m4/release/binding/index__b80e9cc0.binding.json | `57ab2c07305f604a5bc7bfdbe92cdaef7a7423e898e32353b0b1c3b1158d3b73` | 588 |
| **oracles_and_frozen_cases** | | |
| docs/implementation/runtime/M4_independent_oracles/oracles.json | `178957a78b754e446af65633a26c55febd60a8c62b51297f27b1868c5cbcd4a9` | 15593 |
| docs/implementation/runtime/M4_semantic_label_support/cases.json | `f3d58527509e9ac67c54262d339267be8073e01a1ffd8c21df477690405439a8` | 37649 |
| docs/implementation/reviews/M4-04_review.json | `6892dd0d803e2023012edf314aa88094b8ae396f33de1ece3a02000304122a95` | 54199 |
| **dispatch_receipts** | | |
| docs/implementation/runtime/M4-05_flash_review_dispatch.json | `d8c33a9f8d0a6182440d662ec23f493ca321a1df597ef5d0c87030bbf3e27a0f` | 253 |
| docs/implementation/runtime/M4-03_pro_dispatch.json | `de472f7310b2a442d9d9138ed213e1728f3f42bddf1c5e5be9028b426d397430` | 246 |
| **immutable_history_archives** | | |
| docs/implementation/M4-05/superseded/turn7/m4_05_analysis_report.v1.json | `0217142e3fa88f55b26307d46bfd5343ef78e551fc5811c348ea1a8bbdbcffba` | 138368 |
| docs/implementation/M4-05/superseded/turn7/execution_report.v1.json | `af22f8e979dac6659114ad471c380d553beffe153722a856fba526bc677d1b68` | 19545 |
| docs/implementation/runtime/M4-05_pre_review_source_snapshot/snapshot_manifest.json | `6cdcdaa31e7c214c1b33e32f009ca52681ba6d5198cb77e74d45b9602fa49a21` | 1661 |
| **scans** | | |
| docs/implementation/M4-05/publication_scan.json | `3cc17e78f86ae004771eb398072b164782557cfc83f656d5e164360c353dfd9a` | 613 |
| docs/implementation/M4-05/security_scan.json | `b10b5a9bad1c8de51b7f21fdcb2c0dcc3c411fe1e32271a9e9219f08699f2d2a` | 280 |
| **excluded_volatile_ledgers** | | |

- 排除的易变台账：按 root 指示不绑定以下必然随 root 放行/后续派发变化的协调台账；仅作上下文读取，未作为指纹。
- ['docs/implementation/runtime/m4_status.json', 'docs/implementation/runtime/leader_continuation.json', 'HANDOFF / global catalog / rootledger 等协调台账']

## 本审批者验证工件（隔离 Temp）

- 目录：`E:\python\code\MultiAgent\Temp\m4_05_flash_review_20261204_223220`

| 文件 | sha256 | bytes |
|---|---|---|
| probe_independent.py | `00297ac3a42479fe2587c2566951bc05840ac79bdbfb2af62ef2b47db8849f08` | 3800 |
| probe_evidence.py | `ea009c19e1f69ad5ec4b7719b81cfe7209d519400d79ea87a0cd7886340ad72e` | 3170 |
| probe_citations.py | `838e867fbe6e39f5928205f83fc42eb6bfa990ec812582c5714bebc5c42c0353` | 5016 |
| probe_boundaries.py | `58c269455f0e9a3973c6ea4173630df7709e02dc5efcb620427c66f1dddce04b` | 2140 |
| probe_nulls.py | `e370b67e2c9e883bc2b0af613a5b3d134f8dec080f7809f54dba9c3b7d075c4a` | 2104 |
| probe_faults.py | `3d5e7d3f6a3d4bb702ce63ec3a267784689d1537a73173dfc4e598f9dd522031` | 5403 |
| probe_drift.py | `a3e2760a2053d0689b2500c814cc9d337f3672346d6f767994b1109872257938` | 1797 |
| probe_secret.py | `26ed95c7f697c186b27ba6482beaa9ef7fce353d832c49209b49c83cc33a1387` | 1753 |
| probe_p10.py | `22da811967bca150a0a80e8d03f522890a5b9b54442606124c065515375dd6ad` | 1372 |
| isolated_rerun_m4_05_analysis_report.json | `12cfecfad0184f9f26368f2c07b50101a69d23e62fd8aa32d2c0cc734d9b84cb` | 165497 |
| isolated_rerun_m4_05_analysis_report.md | `4b70c184fe5ba8003b0febe2ae2de4536b48ecf9e4a0fbb240544809d5925c06` | 6752 |

- 隔离 Temp 输出用于防止覆写已冻 artifact：完整业务报告、78 条引用审计、10 case 与 9 边界独立 SQL 复算、故障注入（快照漂移/篡改文本/未知 chunk/模板未知参数/覆写拒绝）全部在本目录内完成；已冻结 docs/implementation/M4-05/ 六个工件在本轮前后 sha 不变。

- M4-05_review.json 与 M4-05_review.md 由同一生成器自同一 review 字典同源产出；verdict/review_id/checks/findings/fingerprints/closures 逐项一致；JSON 为唯一权威。

