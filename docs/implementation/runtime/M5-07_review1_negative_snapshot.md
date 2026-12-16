# M5-07 独立审批（review-1）· M5-07 端到端验收（双场景 Web MVP：commerce_api_cohort_v1 生产变体 · 首次正式 40 真实执行 + 冻结判分 + UI 联验）

- **review_id**: `M5-07-review-1`　**verdict**: **changes_requested**　**审查时间(UTC)**: 2026-12-05T18:39:23+00:00
- 审查性质：independent_native_dsh_review (flash); 非作者、非自审；不修改生产/输入/配置/服务/权限/KB/global；不派 Agent；不推进下一阶段；放行由 root 决定

## 结论

**业务硬门禁未达且本轮数学上不可达：24 业务例实际任务状态 14 succeeded / 8 awaiting_clarification / 2 failed（复算自 run_manifest final_task_dto），即全部 succeeded 皆正确也仅 14 < 门槛 22；冻结判据计分 correct=4/24 且 wrong-success hard block=7 → g5_blocked_by_wrong_success=true。另 7 个 hard block 中 6 个经源码级复现为判据层实现/绑定缺陷（伪造失败），故障/生命周期 8 项硬条件仅 1 项通过且其 interrupted 断言借用 F-07 证据。**

| 项 | 值（独立复算） |
|---|---|
| 业务分母 | 24 |
| 24 业务例真实任务状态 | succeeded=14 / awaiting_clarification=8 / failed=2 |
| 本轮理论上限 | 14（全部 succeeded 皆对）＜ 门槛 22 → **本轮不可达** |
| 冻结判据计分 | correct=4/24；wrong-success hard block=7；g5_blocked_by_wrong_success=true |
| 判据层缺陷（复核确认） | 6 处 |
| 真实 DUT 偏差（复核确认） | ACC-V-L-11 |

## 身份与范围

- 审批者（真实回执 `docs/implementation/runtime/M5-07_flash_review_dispatch.json（root 真实回执）`）：hub-26-mxaquc7d / tier=flash / model=MiniMax-M3.1-Flash / session=session-ba87a5ee-e52a-488c-bddb-b83192ea1b10
- 执行者（回执 `docs/implementation/runtime/M5-07_fresh_pro_dispatch.json`）：hub-24-mxalr9xv / tier=pro / model=glm-5.3-flash / session=session-4316ebee-7e21-4fd3-91b5-275620556914 / closed turn=5（已有附着会话续办（无新 spawn job）；作者身份与审批者身份分离成立）
- 执行报告 SHA：派发声明 = `16140506977aa403f3b5abddba6cf34bd4a60932e3b0eec0bd8ffb01c87008c0`；审查实算 = `16140506977aa403f3b5abddba6cf34bd4a60932e3b0eec0bd8ffb01c87008c0`（一致=True）
- 审查动作：无（全部复算/探针输出仅写入 Temp/m5_07_independent_review/；已冻成果、cases/expected/oracle/判据/生产源码零改动）

**本轮不宣称**：原 V1 完整 G5 / 人工金标（未做）、六库与剩余 12 指标、生产集群、8 阶段依赖链完成、全项目完工。

## 阻断项（blocking_findings）

### BF-01 · 业务硬门禁未达，且本轮 40 的真实任务状态使 22/24 数学上不可达（最多 14）

- **严重度**：critical　**受审主张**：本轮达成 G5 技术验收：24 业务例 correct≥22 且零 wrong-success → **判定：false**
- **独立证据**：
  - run_manifest.json 的 34 条 cases[*].final_task_dto.state 复算：ACC-V-* 24 例中 succeeded=14、awaiting_clarification=8、failed=2（ACC-V-M-06、ACC-V-M-12 为 GATE_REJECTED fail-closed）
  - 34 例 cases + 6 例 harness = 40 例 ID 唯一、outcome 全为 created（无 dedup 复用、无 force）；run_manifest.abort=null
  - 冻结判据离线复跑：grader.py --run-dir output/commerce/formalrun40/r1_20261205T174402Z → summary business_correct_counted=4、hard_block=7、target_arithmetic=target_not_met、g5_blocked_by_wrong_success=true
  - 复跑输出与冻结 grader_verdicts.json 字节相同（两者 sha256 均为 28ae8a89ffe9dab67b56cb679b41da9dbaddc101d3a1eca51ca4278d5c3aa4ad），per_case 40 条逐条一致 → 作者判分可复现、非手工编辑
- **复现**：cd E:\python\code\MultiAgent; .\.venv\Scripts\python.exe -B -X utf8 evaluation/commerce/grader_v2/grader.py --run-dir output/commerce/formalrun40/r1_20261205T174402Z --out Temp/m5_07_independent_review/grader_replay.json ; exit=0
- **最小修复**：分两条并行：(a) 关闭真实 DUT 缺口——L-11 planner 未按冻结例声明 5 项 metrics_logistics（模型自身 rationale 确认只声明 bad_review_rate_m16_d04）；8 例澄清缺 compare 成对默认（L-01/L-04/L-06..L-10/L-12，plan.status=clarify、params 仅 needs_reviews）；M-06/M-12 所请求 metric 不在受控目录内（fail-closed 拒绝为正确行为，但计入分母）。(b) 先经 root 变更控制修正 BF-02 的 6 处判据缺陷并以新版本重新封存判据层，再以新 run_id 重跑。禁止：删失败例、换措辞重提覆盖首轮、改 expected/阈值/精度规则、以旧分母重算本轮成绩。
- **影响范围**：M5-07 验收；G5 继续阻塞；本轮原始分数与 raw 结果保持不改（另存新版本/新 run）。

### BF-02 · 冻结判据层存在 6 处实现/绑定缺陷，伪造了 10 例 succeeded 中的 9 例失败

- **严重度**：critical　**受审主张**：e2e_evaluation.json 的 7 个 hard block 与 4/24 成绩可作为 DUT 真实质量结论 → **判定：false**
- **独立证据**：
  - D1 ACC-V-M-05：grader.py:539 `_oracle_node(oracle, f"late_rate_{chk['ym']}")` 用 chk.ym='2017-11' 拼出 'late_rate_2017-11'，而 oracle 键为 'late_rate_2017_11' → KeyError（复现 traceback: KeyError: 'late_rate_2017-11'，行 539→122）
  - D2 ACC-V-M-11：grader.py:704 `_oracle_node(oracle, chk["oracle_ref"])`，chk.oracle_ref='monthly_chain_candidate.m11_full_period_delivered'，但 `_oracle()` 已返回 monthly_chain_candidate 节点 → 根层重复前缀 → KeyError（复现 traceback: KeyError: 'monthly_chain_candidate.m11_full_period_delivered'）
  - D3 ACC-V-M-10：grader.py:689 `node.get('entries.UNKNOWN.amount_display_2dp')` 把点路径当字面键 → want=None；DUT 实测 UNKNOWN/pc_gamer/portateis... = 170726.63/1306.95/3933.63，与冻结 oracle monthly_chain_candidate.untranslated_and_unknown.entries.*.amount_display_2dp 逐值相等
  - D4 ACC-V-M-07：grader.py:820-822 `if pv is None or rv is None or ...` 将 None==None 判为不一致 → 明细 '点0 None!=None'；该 exec0 columns=['view_rows','distinct_orders'] 无金额列（vi=None→rv=None），点值本应为 None，数字面（view_rows=96476）已由 sql_numbers 全过
  - D5 ACC-V-L-02：binding.status_policy.per_case['ACC-V-L-02'].pinned_refs 三条位置为 'stats.m13_global.{missing_delivered,missing_estimated,time_anomaly}'，而 DUT 实际嵌套为 'stats.m13_global.row.*' → 误判 ref_not_exposed；DUT 实测 row.missing_delivered=8、missing_estimated=0、time_anomaly=0（base 96470 / delivered_total 96478），且该块已在 UI 表格可见
  - D6 ACC-V-M-02/M-03/M-04/M-09：grader.py:816-819 对每个有行 exec 机械要求 点数≥行数；已批生产图构建 services/commerce_reports.py:62 `for r in rows[:12]`（Top-12 截断），而 exec1/exec2 实测 65/67/30 行 → '图点少于行(12<13)'。独立探针：已显示的 12 个点与前 12 行 amount 逐值全等（0 处不一致），chart.source.dataset_ref='report.json#stats.monthly.executions[i]' 且 sql_sha256 与 stats.executions 一致 → 非数值错误
  - 综合：14 例 succeeded 中仅 4 例计分子；未计的 10 例里 9 例归因上述判据缺陷，仅 ACC-V-L-11 为真实 DUT 偏差
- **复现**：cd E:\python\code\MultiAgent; .\.venv\Scripts\python.exe Temp/m5_07_independent_review/probe13.py   # 复现 M-05/M-11 KeyError traceback；probe1.py/probe3.py/probe10.py 分别复算 D6/D4/D5
- **最小修复**：机械修复、判据语义零变更（不得改 expected/阈值/eligibility/ref 必验集合）：D1 ym '-'→'_' 或 binding 显式给 oracle_ref；D2 oracle_ref 去根前缀（与 _chk_untranslated_rows/_chk_m11_top10 家族先例一致）；D3 改分层遍历 entries→name→amount_display_2dp；D4 无值列时跳过点值一致性且 None==None 不判坏；D5 三条 pinned 位置补 '.row' 段；D6 由 root 二选一定案：产品侧在 chart series 增截断元数据（如 top_n/rows_total/truncated）并由判据识别，或收窄冻结维度为『已显示点同源』——不得以放宽判据掩盖真实漏点。修复须走 root 变更控制：新判据版本 + 新封存 + 新 run_id；本轮成绩与 raw 结果不改。
- **影响范围**：判据层（evaluation/commerce/grader_v2/{grader.py,binding.json}）；连带 e2e_evaluation.json/.md、execution_report.json 的成绩表述；不涉及生产源码改动（生产 Top-12 截断为已批 M5-02 行为）。

### BF-03 · 故障/生命周期 8 项硬条件未实证：F-02/F-04 故障未真正执行，F-07 未触发 interrupted，F-08 的 interrupted 断言借用 F-07 证据

- **严重度**：critical　**受审主张**：故障注入与生命周期 8 项已按硬条件核验（fault_lifecycle_8 pass=1） → **判定：false**
- **独立证据**：
  - ACC-F-02：harness_error=RuntimeError 'ACC-F-02: first POST outcome != created: 202 dedup_existing' → pointer_mismatch 注入未执行（task.state=None、error.code=None）
  - ACC-F-04：harness_error=RuntimeError 'ACC-F-04: first POST outcome != created: 202 dedup_existing' → registry_corrupt 注入未执行
  - 根因在冻结 harness_resolution 自身：ACC-F-01/F-02/F-04 三例 pin 同一问句原文（ACC-V-M-01 问句）→ 同一 TaskStore 内 dedup 碰撞
  - ACC-F-07：checks.interrupted_marked=false；任务 17:58:14 创建、17:58:26 已 succeeded（kill 晚于完成）→ running→interrupted 未发生；仅 checkpoint reopen 读回非空 values、no_auto_replay_events、seq_monotonic、own_process_only 为真
  - ACC-F-08：判定 pass 且 checks.interrupted_explicit=true，但该断言按冻结 harness_resolution 'running→interrupted 显式（引用同 run F-07 实证）' 取自 F-07，而 F-07 证据为负 → F-08 的 pass 部分建立在未实证断言上
  - ACC-F-01：真实护栏证据在场（ok=true, code=RELEASE_STATE_BLOCKED，符合冻结 expected_error_code_any），但 injection_isolation.shared_unchanged=null → 判据要求『共享文件字节不变』取到 None 判 fail（证据缺口，非 DUT 行为错）
  - ACC-F-03：真实执行且 fail-closed 正确（task.state=failed，无执行事件、无错误成功报告），但实际 error.code=RESOURCE_INIT_FAILED（message: 'D6 release state changed during query: before_dv=b1bc… after_dv=ffff…（结果已丢弃）'），与冻结 expected_error_code_any={VersionDrift, REPORT_SNAPSHOT_DRIFT, SNAPSHOT_DRIFT} 不符；同样 shared_unchanged=null
- **复现**：cd E:\python\code\MultiAgent; .\.venv\Scripts\python.exe Temp/m5_07_independent_review/harness_ev.py ; .\.venv\Scripts\python.exe Temp/m5_07_independent_review/faults.py   # 打印 6 条 harness 原始证据与逐维判定
- **最小修复**：（a）每个故障例使用互不相同（或至少 dedup 键互不相同）的问句/CRID，使注入真正执行；可保留『真实业务问句逐字复用』原则但须逐例可区分，且不得用 fake runner 返回 GATE_NOT_OPEN/REGISTRY_CORRUPT 冒充实际 guard 测试。（b）F-07 须在任务仍在 running 的窗口内 kill（或使用足够长的执行路径），实测产生 interrupted + task_interrupted 事件，且 checkpoint 经生产 reopen 读回非空 state、无新增执行事件。（c）F-08 须独立实证自己的 interrupted 转换，不得引用 F-07。（d）注入前后记录共享文件字节哈希（当前为 null）。（e）F-03 的实际错误码与冻结期望集二选一对齐：生产漂移护栏改抛 VersionDrift 类码，或经变更控制修订冻结期望集。故障注入与真实重启须清楚分列。
- **影响范围**：evaluation/commerce/harness/commerce_fault_harness.py 与 grader_v2/harness_resolution.json 的期望集；8 例故障/生命周期仍在分母内，不可剔除。

## 非阻断项（non_blocking_findings）

### NB-01 · 『7 个 hard block』是判据层口径，不等于 7 个 DUT 数值错误；真实 DUT 偏差仅 1 例（另有 M-02 一处产品面缺口）（medium）

- 逐例复核后：真实 DUT 偏差＝ACC-V-L-11（planner 声明面：冻结例要求 5 项 metrics_logistics，模型只声明 bad_review_rate_m16_d04；该例 sql_numbers/chart_numbers/citations_versions 全过，71/6001/43/563 与 canonical 高精度率逐字一致）；ACC-V-M-02 另有一处真实产品缺口——report.md 只有月度受控执行/图表/SQL-版本/口径对照四节，未含冻结绑定要求的『Δshare 表（全部条目）』，故其 m11_delta_pp ref 为真实 ref_not_exposed（缺位不判 correct，不算错值）。8 例澄清与 2 例 GATE_REJECTED 为真实规划/目录行为，计入分母。
- 建议：对外表述一律按『判据层缺陷 / DUT 偏差 / 未执行 / harness 缺口』分列，禁止用单一 hard-block 计数概括模型准确率。

### NB-02 · 图表层两处表达力不足（非错值）：Top-12 截断未声明；计数型 exec 的图点 value=null（low）

- services/commerce_reports.py:62 的 rows[:12] 使 65/67/30 行的品类表只画 12 点，且 chart 元数据不含 top_n/rows_total/truncated 声明，判据无法区分『截断』与『漏点』；M-07 的 exec0（view_rows/distinct_orders）图点 value=null（数值仅在 label/metric_key），数据在图上不可直接读。两者共同促成 BF-02 的 D4/D6。
- 建议：在产品侧补图元数据（top_n + 总行数 + truncated 标记）并为计数型指标提供可读 value；属增强项，不要求本轮扩大范围。

### NB-03 · 作者自述『unittest discover tests/commerce 230/230 OK』未由本 review 复跑（low）

- 为避免重跑全量测试/触碰共享输出，本 review 未复跑该套件；改以 SHA 核验替代：4 个相关测试文件与 76 文件判据封存清单逐件实算全部一致（0 drift），validate_grader.py 独立跑 exit 0 / 309 checks 全过，冻结判据离线复跑输出字节级一致。
- 建议：定点修复后的新 run 应重跑受影响子集并留痕；不得据此声称『零回归』以外的新结论。

### NB-04 · e2e_evaluation.md 与 .json 数值一致，但逐例表缺少『归因层』列（low）

- 独立比对：MD 表中的 outcome/counted/hard_block 与 JSON 逐例一致（40 例齐全），业务分母 24、correct 4、clarify pass 5/8 均一致；但 MD 未把『判据缺陷 / DUT 偏差 / harness 缺口 / 澄清』分层呈现，容易被读成 7 个产品错误。
- 建议：下一版 e2e 视图加一列归因层（由新诊断产物驱动），并显式区分『新一轮评测』与『上游已见回归（按 SHA 复用）』。

### NB-05 · 根动态/本轮状态文件未纳入指纹（有意排除），身份以 root 真实回执引用（low）

- 未绑定：m5_status.json、HANDOFF/M5_checklist/leader_continuation 等协调账、本阶段当前 review 与 completion 回执、两个 dispatch 回执（status/endedAt 会变）、未来变化的 pointer。已绑定：不可变快照（adopted freeze manifest 副本、UI 截图、前阶段终审 review 字节、93 基线快照 manifest）。
- 建议：无（流程约定）。

### NB-06 · UI 联验的两项要求状态未实测（作者如实未宣称通过）（info）

- 已交付 UI 证据仅覆盖两条成功链（M-01 月度、L-05 物流）：截图绑定正式任务 id ct_1a4fdcf1452c4725 / ct_b4297710eb3d43ab，图表/SQL sha/kb 版本/下载同源可见，且本 review 复核数值与报告同源。F-06 低样本『探索性』徽标与 F-07 中断横幅未实际触发（作者明示不宣称通过）→ 该两项属未覆盖，不得计入通过项。
- 建议：以隔离场景（低 n 真实用例 + 真实被中断任务）补测并单列，与已通过证据分列记录。

## 逐项核验（checks）

| id | 核验项 | 结果 | 状态 |
|---|---|---|---|
| C01 | artifact_index 外层→内层逐件实算 | 48/48 sha256 与 bytes 全一致，0 missing / 0 mismatch | pass |
| C02 | 判据封存清单 76 件实算（证明 formal 后无源码改动） | 76/76 一致（0 missing / 0 drift）→ 封存后被判据层/cases/oracle/api_v1/生产面均无改动 | pass |
| C03 | 判据层一致性（adopted 23ed1309 vs current f68f452e） | 74 件相同 + 2 件不同（仅 evaluation/commerce/runner/run_formal40.py 与 evaluation/commerce/harness/commerce_fault_harness.py）→ 与报告 judged_layer_consistency 声明相符 | pass |
| C04 | infra 修正 diff 实算（判据层零改动） | 每文件恰 1 行：open(log_path,'ab',encoding='utf-8') → open(log_path,'ab')；判据/cases/oracle/api_v1 零字节改动 | pass |
| C05 | 冻结时序早于首次 POST | sealed 17:43:54Z < 首例 POST 17:44:08Z（早 14 秒），且 < 首个实例启动 17:44:07Z | pass |
| C06 | 前置 abort 零污染 | 该目录仅 run_manifest.json（3033 bytes）；cases=0、harness=0、instances={} → 0 任务 / 0 服务 / 0 sqlite / 0 模型调用 | pass |
| C07 | root infra 复核时序未回填 | reviewed_at 17:54:35Z 晚于 run 起始 17:44:07Z，记录明写 'not backdated'；原采用记录 46482a16… 未被改写（其 parent_manifest 仍指 23ed1309…），新治理链为追加记录 | pass |
| C08 | 40 例 ID / 24 业务分母构成实算 | 34+6=40 且 ID 唯一；ACC-V-* = 24（业务分母）；ACC-O-* = 8；ACC-F-* = 8；outcome 全 created | pass |
| C09 | 24 业务例真实任务状态复算 | succeeded=14、awaiting_clarification=8、failed=2 → 本轮上限 14 < 门槛 22（BF-01 的算术依据） | pass |
| C10 | 冻结判据离线复跑（可复现性） | exit 0；summary 与 per_case 40 条逐条一致；输出与冻结 grader_verdicts.json 字节相同（sha 28ae8a89…）→ 判分非手工编辑 | pass |
| C11 | 判据机械校验复跑 | exit 0；ok=true；checks=309；failures=[] | pass |
| C12 | 6 处判据缺陷源码级复现 | D1(M-05 hyphen) D2(M-11 根前缀) D3(M-10 点路径) D4(M-07 None 语义) D5(L-02 缺 .row) D6(M-02/03/04/09 top-12 点数) 全部以源码行号与实算证据确认 | fail |
| C13 | DUT 值 vs 冻结 oracle 逐值比对 | M-10 三值全等（170726.63 / 1306.95 / 3933.63）；L-02 missing_delivered=8 与 oracle C03 一致；L-11 其余三维全过（71/6001/43/563，canonical 0.6056338028169014084507042254 / 0.09381769705049158473587735377） | pass |
| C14 | 图表同源探针（Top-12 争议） | 已显示的 12 点与前 12 行金额逐值全等（0 处不一致）；chart.source.dataset_ref 与 sql_sha256 均指向同一 exec；行数 65/67/30 vs 点数 12 → 差异仅在数量，不在数值 | pass |
| C15 | C01 全平台率：DUT 自算自报（非 grader 代算） | DUT 自报 rate_high_precision=0.1468892199487195078694273002746445329523（40 位）；复算 |Δ|=2.33e-41；rate_4dp=0.1469（ROUND_HALF_UP）；numerator/denominator=14494/98673 自洽；rated+unrated=99441=eligible；unit=ratio、formula、scope（未应用本次筛选）齐备；rated=0 分支返回 NULL 并附警告（services/commerce_report_surface_v1.py:93-122） | pass |
| C16 | m13_global 暴露面核（证明 L-02 属绑定缺段而非缺值） | stats.m13_global.row = base_orders 96470 / delivered_total 96478 / missing_delivered 8 / missing_estimated 0 / time_anomaly 0 / late_orders 6534，且在 L-05 UI『统计范围与排除订单（全平台参照）』表格中可见 | pass |
| C17 | 新增生产源码与主实例入口审读 | 仅覆盖 4 个 Graph fns（logistics_stats/build_logistics_report/build_charts/render_markdown）并经 run_commerce_graph(fns=...) 接缝与 05 runner 扩展点接入真实 Planner/Graph/事件/checkpoint；新 SQL 模板 0 个（只用已批 m4_stats_cohort/m4_stats_global_all/m4_m13_global，只读）；无 eval/oracle 读取（仅注释声明不读）；恒等式/版本 fail-closed（PROJECTION_IDENTITY_FAIL / PROJECTION_VERSION_DRIFT / PROJECTION_SHAPE_FAIL）；cohort 与全平台参照显式分列并各带 sql_sha256 + scope；source_fingerprint 可追溯 | pass |
| C18 | UI 同源核（浏览器截图 + 源码） | L-05 截图 task ct_b4297710eb3d43ab（=正式 run 该例 task_id）：卡片 50% / 8.31% / 41.6864，原始比例 0.5000 / 0.0831，分子分母 100/200、492/5918，cohort 6159/6156/3/6121/38/592，全平台块 99441/98673/768/14494 且『全平台订单总体D04差评率（14494/98673）=0.1469』，m13 块 96470/96478/8/0/0；M-01 截图 task ct_1a4fdcf1452c4725：KPI 856077.86、图表 856077.86、SQL sha 5114eb39…、数据/语料/索引版本、下载 Markdown 按钮可见，无错误；页面与报告同源 | pass |
| C19 | 模型调用账本复算与『真实模型自然问句』核 | model_attempts 合计 48、llm_responses 合计 41、drafts_schema_valid 30、rule_shortcut_used=0（34/34）——与报告 counters_aggregate 完全一致；模型调用为真实 HTTP 200（含 prompt/completion tokens、latency_ms），问句为自然语言（24-25 字符），plan 由模型生成并带 rationale，无 key 快捷、无预造 JSON；embedding 调用数仍标 unknown（未填 0） | pass |
| C20 | 故障/生命周期 8 项实际执行核对 | F-02/F-04 因 dedup_existing 未执行注入；F-07 未触发 interrupted；F-08 的 interrupted 断言引用 F-07；F-01/F-03 因 shared_unchanged=null 判 fail 且 F-03 错误码 RESOURCE_INIT_FAILED 与冻结期望集不符；仅 F-08 pass（且其 interrupted 断言未独立实证）→ 见 BF-03 | fail |
| C21 | 共享栈零触碰 | release_gate / active_data_version / release_journal / d07_schema_registry / d07_metrics_registry 前后字节完全一致；仅用 8801-8805 自有端口；8765、Doris、RAGFlow、KB、active pointer 未触碰；shared_unchanged=true | pass |
| C22 | 93 个受保护基线文件复算 | 93/93 存在且 0 漂移 | pass |
| C23 | 身份分离与回执核 | 执行者 session-4316ebee…(hub-24-mxalr9xv, pro, turn5 续办) 与审批者 session-ba87a5ee…(hub-26-mxaquc7d, flash) 不同会话；本轮执行报告 SHA 实算与派发声明一致；本 review 位于 docs/implementation/reviews/ 且不自我绑定 | pass |
| C24 | 标签与边界（未把本批说成完整 G5） | label_source=agent_assisted、human_confirmed=false、blind_test=非全新盲测、human_gold=未做、original_v1_full_g5_complete=false、target_achieved=false；explicitly_not_done 四项如实列明 → 表述边界合规 | pass |
| C25 | 新评测与已见回归分列 | 本轮新跑=40 例真实执行+判分+UI 双链截图；复用=冻结清单 76 件（0 drift 即复用依据），未重跑 ETL/全仓/上游门禁，符合『避免无关全仓重跑』 | pass |
| C26 | 真实/模拟/注入/未跑分列 | 真实服务=main/boundary/fault 三实例自有 PID + 真实 Doris/RAGFlow；真实模型=48 次 HTTP 调用账；模拟注入=仅故障副本（copy_only=true）；未跑=F-02/F-04 注入、F-07 interrupted、F-06/F-08 UI 徽标/横幅、本 review 未复跑单测套件 | pass |

## 复算 / 复用 / 未跑（分列）

**本审查实际执行**：
- artifact_index 48 件逐件 sha256/bytes 实算（脚本）
- freeze_manifest 76 件逐件实算 + 与 adopted 23ed1309 逐路径比较
- runner/harness 与留史副本的 unified diff（2 行）
- 冻结判据离线复跑（--out Temp）+ 与冻结 grader_verdicts.json 逐条/字节比对
- validate_grader.py 复跑（309 checks）
- grader 内核方法直接调用复现 M-05/M-11 KeyError traceback
- 40 例状态/分母/ID 集合复算；34 份 trace 模型调用账本聚合
- M-02/M-03/M-04/M-07/M-09/M-10/L-02/L-11/L-05 报告与 oracle 逐值比对
- C01 全平台率 Decimal 高精度复算 + 恒等式核；UI 两张正式截图与源码对照
- 93 基线文件逐件实算；5 个共享文件 before/after 字节比对

**仅按 SHA 复用（未重跑）**：
- 上游 7 门禁与已批生产源/已批 SQL 模板：仅按冻结清单 SHA 核验（76/76 0 drift），未重跑 ETL、未重跑全仓、未重跑上游门禁
- 已批 M4 oracle（M4_independent_oracles）与公开源 oracle：按冻结 sha256 引用，未重算

**未跑 / 未证实（不得计入通过）**：
- F-02 pointer_mismatch 注入、F-04 registry_corrupt 注入（dedup_existing，未执行）
- F-07 running→interrupted 转换（kill 晚于完成）
- F-08 的独立 interrupted 实证（引用 F-07）
- UI 低 n『探索性』徽标、F-07 中断横幅（作者如实未宣称通过）
- 本 review 未复跑 unittest discover tests/commerce（避免全量重跑/共享副作用）；未复跑 ETL；未重启/停止任何共享服务；未触碰 8765/Doris/RAGFlow/active pointer
- 本 review 未新发任何模型调用、未重跑正式 40（fail-fast：硬失败已由 r1_20261205T174402Z 实测充分证实）

## 指纹（fingerprint_note）

全部由脚本 Path.read_bytes()→sha256 生成（无手抄、无省略号）；平铺『相对路径→实算 SHA 字符串』；bytes 另列于 fingerprint_bytes。已实算并逐条复核：48/48 artifact_index、76/76 判据封存清单、93/93 受保护基线。刻意不绑定：root 动态协调账（m5_status/HANDOFF/M5_checklist/leader_continuation）、本阶段当前 review 与 completion 回执、两个 dispatch 状态回执、未来变化的 current pointer；可绑定不可变快照（adopted 封存副本、UI 截图、前阶段终审字节、基线快照 manifest）。

| 路径 | SHA-256 | bytes |
|---|---|---|
| `docs/implementation/M5-07/execution_report.json` | `16140506977aa403f3b5abddba6cf34bd4a60932e3b0eec0bd8ffb01c87008c0` | 20359 |
| `docs/implementation/M5-07/execution_report.md` | `3ba0db9f4c74a57d58823e684a792277557ec96137cb208dc55ec9598779c038` | 12337 |
| `docs/implementation/M5-07/e2e_evaluation.json` | `e5950d10dd326a2212046c4bcfab3dfffedee4c77eafd0b4fd890a21458eccdd` | 92810 |
| `docs/implementation/M5-07/e2e_evaluation.md` | `32a1b53235d76558f91a4651299031d3f6e6858a0fa79905987267566c2e3556` | 4419 |
| `docs/implementation/M5-07/publication_scan.json` | `f415dd9811c7456ce693fddc35ff82213bb19465bf22ff70431b25e4a3654591` | 524 |
| `docs/implementation/M5-07/security_scan.json` | `0f2a5bbad05a45ed896c2f9094cf08574ea0ccf06ab2442100b30899362c3419` | 202 |
| `docs/implementation/M5-07/architecture_v2_cohort_v1.md` | `93206678fd276215e87525cd98520305385736e72d4cc836d24fed66c517c6a0` | 5053 |
| `docs/implementation/M5-07/commerce_cohort_v1_runbook.md` | `49d5d5a7f70df2ec17c74406b40641fd8043c19824d62d69b9cae495e1dd10cd` | 3937 |
| `docs/implementation/M5-07/prefreeze_cohort_plan.json` | `8542db0acb8cbd9efdb7654abbb027416173d43d9d2ad02fbd3ee9e020459656` | 11808 |
| `evaluation/commerce/grader_v2/freeze_manifest.json` | `f68f452ed96c9bc171d4a23028dd1422b76134b983677128924ebc3d3ed3db79` | 14874 |
| `evaluation/commerce/grader_v2/grader.py` | `1ed267e5bb7f8c15a6430da63d21caa3f3cfdf0863ff3d301d0313006ffcd06a` | 73692 |
| `evaluation/commerce/grader_v2/binding.json` | `e655eb0aafbb6b06b6746f6bbc8a3e62783c28037273f419fe7dc3f0618c7958` | 45705 |
| `evaluation/commerce/grader_v2/validate_grader.py` | `8c79cdaf8a48a589402e07e4b4d624f0fc61ff22692f67d3b9c60d32ef772bba` | 6581 |
| `evaluation/commerce/grader_v2/harness_resolution.json` | `352549b608a752cc4586d5c837b0a9dec7d1729538ce325e9bcbfb9da023165e` | 5602 |
| `evaluation/commerce/grader_v2/resolution.json` | `c905eea05cb2889a03c47d40b524168f88064edbe8942af08362919496790869` | 4878 |
| `evaluation/commerce/cases/acceptance/cases.json` | `343f3ecf0a8a8aec08401776d37f47adf8ca35cbda9776128283ceb86a7d10d5` | 67892 |
| `evaluation/commerce/cases/oracle/results/m5_source_oracles.json` | `baa0a7fc890e2afc5b323a5a4de07bb240599c1cb5813abc5c75c296f1870d5a` | 116188 |
| `evaluation/commerce/bindings/api_v1/binding.json` | `f95d89e2dac730f884c46bc9bb3db05b3501ca50c1f129f7111a105b65dcb729` | 81794 |
| `evaluation/commerce/runner/run_formal40.py` | `387749972975929047527ebf9fb99f9ca0fef38237fb3cb23c27b39f327be1f5` | 18137 |
| `evaluation/commerce/harness/commerce_fault_harness.py` | `35e9891b8e7430d4050168636805c67649c587773c31acd26e75fd979f92248b` | 28287 |
| `services/commerce_report_surface_v1.py` | `b193d8306885b9ebfd8934cb400490b61814a974819f314257f09e1bfac62131` | 20612 |
| `scripts/smoke/commerce_api_serve_cohort_v1.py` | `2fca68c280036520c02a1f5a2aa79780c25132edff47aece20d6be2dafb6b29e` | 2881 |
| `services/commerce_reports.py` | `6aca80a9753351615c33c25ef83edf1372df53ed986aff1cbcf6013bc1b7c607` | 8769 |
| `api/static/commerce/commerce.js` | `3e11ef93d195914b0c028da0c6d16aac95beb2badb64431de0833c49732d1efc` | 31365 |
| `output/commerce/formalrun40/r1_20261205T174402Z/run_manifest.json` | `fbc1b126aaa4f5672d845474ed5ef5e1969a4dc8e10a8d7c1ee71d73744f309f` | 151521 |
| `output/commerce/formalrun40/r1_20261205T174402Z/grader_verdicts.json` | `28ae8a89ffe9dab67b56cb679b41da9dbaddc101d3a1eca51ca4278d5c3aa4ad` | 79168 |
| `output/commerce/formalrun40/r1_20261205T174046Z/run_manifest.json` | `a9ad3ef65e2fb541ce05d6534e6524031c8bd23ad7be2ebb12456d4f3cd14ea6` | 3033 |
| `docs/implementation/runtime/M5-07_pre_submit_infra_amendment.json` | `384f9f91132504677ad31568fffde5215018e0e57be28b708d87dd816c96708f` | 2551 |
| `docs/implementation/runtime/M5-07_freeze_adoption_v2.json` | `46482a16a3fd15a32b00fd951a29a1dbef03da7baba4e561e30e1055acbbbae0` | 1005 |
| `docs/implementation/runtime/M5-07_projection_v2_authorization.json` | `572782d7483ab563e07e3dd318e6a35534696cbb4cdac845caf7bfa7450dd9bb` | 3330 |
| `docs/implementation/runtime/M5_pre_dispatch_snapshot/manifest.json` | `406b1559a2bbc1c4ab915f91a32ce1f122e2dc5c88c97f4498050f89a21d8ce7` | 34591 |
| `docs/implementation/reviews/M5-06_review.json` | `89f232f05602bcfc466c4e7d2f97c7b891df72a20d6d56df4d05ad29e3503ad8` | 17327 |
| `docs/implementation/reviews/M5-06_review.md` | `92eecf548e68f589dcec5c388c56695ebd0d99fb4d738b01ed4846d2a1f21d15` | 15529 |
| `Temp/m5_07_formal_round1/ui_formal_L05_logistics_rate.png` | `87c7e412f1ac4497bf75296715ec51ae2cee18894d1eee986a8654b5009c5c23` | 278103 |
| `Temp/m5_07_formal_round1/ui_formal_M01_monthly.png` | `6b3f88728cc3cd7c4bb81124fee70e03df449bb010631188900cc875a10fe211` | 170554 |
| `Temp/m5_07_formal_round1/adopted_freeze_manifest_23ed1309.json` | `23ed1309d3560da704118ac8eff4e5132676e76f22240e78b7c86c8939c28867` | 14874 |
| `Temp/m5_07_independent_review/artifact_index_recompute.json` | `a5864aba3c3c5d0961723b830809d6414b1f0d838b304a05cc525e7671370398` | 7994 |
| `Temp/m5_07_independent_review/grader_replay.json` | `28ae8a89ffe9dab67b56cb679b41da9dbaddc101d3a1eca51ca4278d5c3aa4ad` | 79168 |

---

*同源 JSON 权威：`docs/implementation/reviews/M5-07_review.json`（本 MD 由其派生）。本 review 不自我绑定；本阶段完成与放行由 root 决定。*
