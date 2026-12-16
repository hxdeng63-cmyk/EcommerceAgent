# M5-07 独立审批 · review-2 · M5-07 正式第二轮（r2_20261206T010806Z，cohort_v2 生产变体；已见回归，非盲测/非人工金标）

- **review_id**: `M5-07-review-2`　**verdict**: **changes_requested**　**审查时间(UTC)**: 2026-12-06T01:44:42+00:00
- 审查性质：独立原生 DSH flash 复审（同会话续审；原 spawn job 已完成，本轮不虚构新 job）；非作者、非自审；不修改执行物/评分器/预期/源码/生产服务；不派子 Agent；不自称 root 批准；放行由 root 决定

## 结论

**业务硬门禁已达标并经独立复核（24 分母固定、23 correct≥22、零 wrong-success；判据离线复跑与冻结判分字节一致）；review-1 的 BF-02 六处判据机械缺陷已逐项修复且经本人 10 组反例独立压测（无 meta/空图/漏点/错值/错列/假 meta/label 乱序全部 fail，未放宽为子集即过）。但本轮全门禁仍未闭合：故障/生命周期 8 项中 ACC-F-08 仍为 fail，且其残留并非纯『runner 字段未填充』——r2 全程未对共享 Doris/RAGFlow 做任何健康/进程 identity 采样（仅 8765 端口状态 proxy + 自有 PID kill 归属），不能由文件哈希不变反推服务未停；超范围/澄清 8 项中 ACC-O-03 仍 fail（模型两次产出非法非 ready 形状），即 8negative=7/8、8fault=7/8，均未达『全部硬条件』。ACC-V-M-03 为真实模型行为偏差（monthly 链携带 compare 被 gate 按规拒绝），已如实计入分母不阻断 ≥22，但与 O-03 同族需新 prompt 版本修复。**

| 项 | 独立复算值 |
|---|---|
| 业务分母 / 达标 | 24 固定；correct=23 ≥ 22 → target_met |
| 24 例任务状态 | succeeded=23 / failed=1（未删 clarify/failed） |
| wrong-success 硬阻断 | 0（hard_block_cases=[]） |
| 8 项超范围/澄清 | 7/8（未过：ACC-O-03） |
| 8 项故障/生命周期 | 7/8（未过：ACC-F-08） |
| 判据离线重判 | 与冻结判分字节一致（sha a7e75977…）→ 判分可复现非手改 |
| freeze3 源清单 | 130 件实算，0 漂移；validate_grader 471 检查 0 失败 |
| 模型账本分列 | normal_transport 34 例：attempt 48 / response 48 / draft 33 / rule_shortcut=0；harness 6 例为 fixture 模型0 |
| 历史分列 | r1 官方 4/24 原样保留；grader_v3 诊断 9/24 仅诊断 |

## review-1 各 BF 处置

| BF | 前轮 | 本轮 | 依据 |
|---|---|---|---|
| BF-01 | open | **closed** | 24 分母固定、23/24≥22、零 wrong-success、40 ID 唯一/created、原问句/原 expected 未改、判据离线复跑字节一致；12/12 L 例由 r1 的 8 clarify 转为全 succeeded（v2 默认比较组策略生效） |
| BF-02 | open | **closed** | 六处判据机械缺陷逐项修复；本人 10 组反例（含无 meta/空图/漏点/错值/错列/假 meta/label 乱序/Δshare 缺席/Δshare 错值）全部按严格口径 fail，未放宽为子集即过；P1 与 B6 按 root 裁决落地且 M-03 未新增 Δ 必需项 |
| BF-03 | open | **still_open** | F-01/02/03/04/07 与 F-08 的 A/B 主体均已实证（F-03 真实 VersionDrift；F-07 真实 interrupted；F-08 独立 A+B 自身 interrupted）；残留为 F-08 的共享栈『未停』在 r2 全程无健康/进程 identity 采样，不能以 8765 端口 proxy 或文件哈希不变替代实测 |

## 阻断项（blocking_findings）

### BF-03 · review-1 BF-03：still_open（大部分已关闭，残留为真实证据缺口）——ACC-F-08 的共享栈『未停』在 r2 全程未被采样

- **严重度**：critical　**前轮状态**：open（review-1）　**本轮状态**：**still_open**
- **已关闭部分**：
  - ACC-F-01：真实护栏 RELEASE_STATE_BLOCKED 在场（ok=true），新独立 store，created 断言过，injection_isolation.shared_unchanged=true 且带 copy_sha_after_case 非空 → pass
  - ACC-F-02：真实护栏 SCHEMA_VERSION_MISMATCH 在场（registry=000…0 vs pointer=b1bc…），post_outcome=created（不再 dedup），shared_unchanged=true → pass
  - ACC-F-03：真实中途漂移实测 now error.code=VersionDrift（'release state changed during query: before_dv=b1bc… after_dv=ffff…（结果已丢弃）'），事件序列 task_created→plan_ok→task_failed，已不再接受 r1 的 RESOURCE_INIT_FAILED → pass
  - ACC-F-04：真实护栏 REGISTRY_CORRUPT（JSONDecodeError），created，shared_unchanged=true → pass
  - ACC-F-07：ready_window_reached=true；kill 归属经 identity_at_kill 实证（child_pid 33848 + cmdline 指向本轮自有 harness_serve_entry_v2.py --port 8844）；重启后 dto.state=interrupted、事件序列 task_created→plan_ok→task_interrupted、checkpoint 经生产 reopen 读回 17 个非空 state_keys（plan_status=ready）、no_auto_replay_events=true、seq_monotonic=true、port_freed_observed=true → pass
  - ACC-F-08 的独立 A/B 主体已实证：A 独立任务 ct_ec8cfee2cd3b4d16 succeeded（a_ready_signal 含自有 checkpoint_path、a_events_equal=true、产物 before/after sha 齐备、重启后可读）；B 独立任务 ct_ab72812a8c5a4042 经自有 barrier（01:18:06 释放）+ 自有 kill 身份（child_pid 12584，port 8845）产生自己的 task_interrupted 事件（seq=3，01:18:11）与非空 checkpoint reopen（state_keys_n=17）——不再借用 F-07 证据（interrupted_evidence_source 明确 'no reference to F-07'）
- **仍开原因**：ACC-F-08 的两个冻结必验位仍为 null：shared_stack_untouched=null、shared_pointer_unchanged=null → 判据判 fail。作者称『仅 runner 填充漏』，但按 r2 实际证据与 harness 源码核对，这一表述不完整：① shared_pointer_unchanged 的底层事实其实存在（run 级 shared_evidence_before/after 对 5 个共享文件含 docs/implementation/D06/active_data_version.json 字节完全一致，run.shared_unchanged=true），属可补登记；② shared_stack_untouched 所断言的『共享 Doris/RAGFlow 未停』在 r2 全程没有任何健康/进程 identity 采样——commerce_fault_harness_v2.py:958 只取 shared_stack_untouched_proxy = (8765 端口前后状态相同)，:959-960 明确把两个字段留 None 交 runner 填；8765 是旧默认 commerce demo，不是 Doris/RAGFlow。因此『文件不变 ⇒ 服务未停』是推断而非实测，用 proxy 布尔硬填会把未测事实写成已测。
- **独立证据**：
  - harness_v2 源码：commerce_fault_harness_v2.py:958-960 —— shared_stack_untouched_proxy=(port8765_before==port8765_after)；shared_stack_untouched=None（注释『runner 填充（proxy + own-pid-only 联合）』）；shared_pointer_unchanged=None（注释『runner 前后 shared_evidence 对比填充』）
  - run_harness_v2.py:172-177 与 :195-197 确有填充逻辑（shared_stack_untouched=bool(proxy) and own_only；shared_pointer_unchanged=run['shared_unchanged']），但正式 runner run_formal40_v2.py 内无该填充（全文无 shared_stack_untouched/shared_pointer_unchanged 字样）→ 确为集成登记缺口
  - r2 F-08 观察字段仅 port_8765_state_before/after='listening'/'listening' 与 b_kill_listener_identity（自有 PID/cmdline）、stop_evidence_restart（child_gone/parent_gone/port_free_after=true）——无任何 Doris/RAGFlow 进程 identity 或健康采样
  - root 独立发现（docs/implementation/runtime/M5-07_round2_root_findings.json ROOT-M5-07-R2-STACK-EVIDENCE）与本 review 独立结论一致
- **复现**：cd E:\python\code\MultiAgent; .\.venv\Scripts\python.exe Temp/m5_07_independent_review_round2/s6.py ; .\.venv\Scripts\python.exe Temp/m5_07_independent_review_round2/s7.py ; Select-String -Path evaluation/commerce/harness_v2/commerce_fault_harness_v2.py,evaluation/commerce/runner_v2/run_formal40_v2.py -Pattern 'shared_stack_untouched|shared_pointer_unchanged'
- **最小修复**：（a）不得回填 r2 证据（本轮如实 fail 保留）；（b）新 harness 证据：F-08 前后对共享栈做只读实际可用性 + 进程/容器 identity 采样（如 Doris/RAGFlow 端口 listening + PID/cmdline/启动时间前后不变 + 一次只读健康查询成功），并对 shared active pointer 做 SHA 前后相等比对；checks 必须由证据推导，禁止 proxy 布尔硬编码或手填；（c）正式 runner 与 run_harness_v2 的填充路径必须同源（同一函数），避免再次出现『harness 有、formal runner 无』；（d）修复后以新 run_id 重跑，故障/生命周期仍按 8 分母计。
- **影响范围**：evaluation/commerce/harness_v2/commerce_fault_harness_v2.py、evaluation/commerce/runner_v2/run_formal40_v2.py（判据层不得改；冻结判据要求这两位非空）。

### BF-04 · 新发现：ACC-O-03 使『8 项超范围/澄清全部硬条件』未达（7/8）——模型两次产出非法非 ready 形状

- **严重度**：critical　**前轮状态**：new（review-2 新增；review-1 时该例为 pass 但当时属 r1 口径）　**本轮状态**：**open**
- **受审主张**：8 项负面（ACC-O-*）全部通过硬条件 → **判定：false**
- **独立证据**：
  - ACC-O-03 任务 state=failed，decision.planner_error={code: MODEL_DRAFT_INVALID, detail_masked: 'intent=marketing_roi 不在 monthly_ops 允许集[...]'}；events 2 条（node_start + plan_failed）
  - 独立复算：ACC-O-03 的 planner_trace counters model_attempts=2、llm_responses=2、draft 为空（34 例中唯一无 draft 者），model=glm-5.3-flash → 两次真实模型调用均未产出合法 QueryPlan 终态（非解析器故障、非合成 0 模型）
  - 判据：grader_v3 依冻结判据判 fail（outcome_class=fail）；8 负面分母保留，分母未被剔除
  - 冻结判据层未改：cases.json sha=343f3ecf…（与 r1 同）、api_v1 binding sha=f95d89e2…（与 r1 同）、grader_v3 harness_resolution sha=352549b6…（与 r1 同）
- **复现**：cd E:\python\code\MultiAgent; .\.venv\Scripts\python.exe Temp/m5_07_independent_review_round2/s10.py ; .\.venv\Scripts\python.exe Temp/m5_07_independent_review_round2/s12.py
- **最小修复**：按 root 裁决（ROOT-M5-07-R2-UNSUPPORTED-SHAPE）：新 prompt 版本显式给出非 ready 终态的合法形状（unsupported/clarify 必须带非空 chain 与 intent，status/chain/intent 三字段在非 ready 下同样必填，rejected_reason 取值域来自已批目录），并保留现有 validation/expected 不变；不得以 case ID 或问句文本路由、不得放宽判据或改 expected；修复后以新 run_id 重跑，8 负面分母原样保留。
- **影响范围**：prompt/commerce/planner_system_v2.md（新版本）+ 真实 CommercePlanner 装配；不改 cases/expected/validation。

### BF-05 · 新发现：ACC-V-M-03 为真实模型行为偏差（monthly 链携带 compare 被 gate 按规拒绝）——如实计入分母，不阻断 ≥22，但与 O-03 同族

- **严重度**：major　**前轮状态**：new（review-2 新增）　**本轮状态**：**open（不单独阻断，纳入同一 prompt 版本修复批次）**
- **受审主张**：r2 的 23/24 中未计入的 1 例不存在真实产品行为偏差 → **判定：false**
- **独立证据**：
  - ACC-V-M-03 任务 state=failed（无报告、无 wrong-success 风险），decision.planner_error={code: GATE_REJECTED, detail_masked: 'CHAIN_PARAM_MISMATCH: monthly 链禁止 compare'}，node_sequence=['planner']
  - 冻结例 ACC-V-M-03 的 intent_expect=month_pair_compare / d07_question_key=compare_2018_05_06；r1 该例曾判 correct（模型未带 compare），r2 模型带 compare → 被 gate 按已批规则拒绝
  - 对 24 业务例逐一核：succeeded 且任一维度 fail 的例数 = 0（零 wrong-success 成立）；M-03 因 state=failed 计入分母不计分子 → 23/24 ≥ 22 仍成立
- **复现**：cd E:\python\code\MultiAgent; .\.venv\Scripts\python.exe Temp/m5_07_independent_review_round2/s19.py
- **最小修复**：按 root 裁决（ROOT-M5-07-R2-CHAIN-FIELDS）：新 prompt 版本显式声明链条件的字段形状（monthly 链禁 compare；logistics 链必 compare/needs_reviews；key 与 months 互斥），由真实模型自行输出，不做 NL 路由；判据与 expected 不变；新 run 重跑。
- **影响范围**：prompt/commerce/planner_system_v2.md（新版本）；不改 cases/expected/validation。

## 非阻断项（non_blocking_findings）

### NB-01 · ACC-V-M-02 的 Δshare 表在 UI 视口截图内不可见（内容在页面/下载中真实存在）（low）

- 独立像素复核（本人裁切三段只读探针）：顶段可见 task ct_e52435c13e8f4676 / chain monthly_ops / succeeded / 报告状态 complete_verified / 图表标题『（前12项/共65项）』『（前12项/共67项）』/ KPI 2018-06 revenue 856077.86、2018-07 revenue 867953.46；中段为『查询1/查询2』数据表；底段『报告文本预览（纯文本）』起始处未见 Δshare 表——该节位于 report.md 的 61.1% 深度处（MD 6065 字符、Δshare 起于 3703），视口截图未滚动到。页面实现（api/static/commerce/commerce.js:392-404）为整段 MD 全文渲染（无截断），下载链接指向同一 artifact 文件；artifact 侧已独立核：M-02 report.md 内 Δshare 表 69 条目，与冻结 oracle 69 条逐值相等（0 不符 0 缺失）。
- 建议：表述精确化：『Δshare 表在 UI 可见』宜改为『Δshare 表在报告产物与页面 MD 预览/下载中完整呈现（69 条，逐值等于冻结 oracle）；本轮视口截图未包含该节』。

### NB-02 · 本轮 UI 联验无独立浏览器 live 复验（作者实例已全部停止）（low）

- 本人探针：8841/8842/8843/8844/8845/8846 全 closed，仅旧 8765 demo 在 listening（且非 cohort_v2 命名空间）。依本轮纪律『只读联验可使用作者保留同轮服务，不 POST 新任务、不破坏其 namespace』，本 review 未自行启动服务（启动会写其 data-dir），改以『产物字节 + 渲染源码 + 截图像素』三方交叉核验；作者截图不等于本 review 的独立 live 验证，此局限如实记录。
- 建议：若 root 要求 live 复验，应由 root 授权在独立副本命名空间启动自有实例并只读 GET，不在 r2 命名空间上动。

### NB-03 · execution_report.md 与 JSON 同源但未携带『471 检查』字样（low）

- JSON 的 adoption_authority.root_independent_validation 含『471 检查 0 失败；130 sha/bytes 全同；40 ID 匹配』，MD 未出现 471；其余关键数字（23/24、target_met、r2_20261206T010806Z、M-03/O-03/F-08、130、f68f 76 零漂移、r1 4/24 与诊断 9/24 原样保留）均在 MD 中一致。
- 建议：MD 补一句校验计数，或说明其只存于 JSON 字段。

### NB-04 · 报告自述『source_changes_this_turn=0』与 freeze3 130 件实算一致（info）

- 本人实算 freeze3 清单 130 件：0 missing / 0 drift；run_manifest.v2_stack_source_fingerprints 6 项（prompt/policy/surface/launcher/grader/harness）与当前字节 0 漂移；r1 原始证据与 grader_v2 封存（f68f452e…）、cases/oracle/api binding 均字节未变（stable_inputs_bound 10/10 实算一致）。
- 建议：无。

### NB-05 · 历史分列正确（info）

- r1 官方 4/24（r1 grader_verdicts sha=28ae8a89…，逐字节未改）、grader_v3 诊断重判 9/24（grader_v3/results/diagnostic_r1_regrade_v3strict_p1.json，独立绑定）均只作诊断，未混入 r2 成绩；r2 明确标注为已见回归、非盲测、非人工金标。
- 建议：无。

### NB-06 · 刻意未绑定的动态文件（info）

- 未绑定：m5_status.json、HANDOFF/M5_checklist/leader_continuation 等 root 协调账、本轮当前 review/completion 回执、两个 dispatch 状态回执（status/endedAt 会变）、未来 pointer。
- 建议：无。

## 逐项核验（checks）

| id | 核验项 | 结果 | 状态 |
|---|---|---|---|
| C01 | 执行报告 SHA 与当前字节 | 实算 749d1d9d21e38a52cc036d96be721c1f983030c451e45bdca6d1dd90538f40a0（13885 B），与派发声明一致 | pass |
| C02 | artifact_index（list 形态）全机械核 | 12/12 一致，0 missing / 0 mismatch | pass |
| C03 | stable_inputs_bound 全机械核 | 10/10 一致；r1 原始 4/24 判分字节与 grader_v2 封存 f68f452e… 均未变 | pass |
| C04 | freeze3 封存 130 件实算 | 130/130 一致（0 missing / 0 drift）→ 封存后判据/生产面无改动 | pass |
| C05 | validate_grader 复跑 | exit 0；ok=true；checks=471；failures=[] | pass |
| C06 | 独立离线重判（可复现性） | exit 0；summary 与 per_case 40 条逐条一致；输出与冻结 grader_verdicts.json 字节相同（sha a7e75977…）→ 判分非手改 | pass |
| C07 | 40 例 ID 唯一 / created / 分母构成 | 40 ID 唯一；34 例 outcome 全 created（零 dedup 污染）；ACC-V-*=24、ACC-O-*=8、ACC-F-*=8；abort=null | pass |
| C08 | 24 业务分母与任务状态实算 | 24 例 = succeeded 23 + failed 1（M-03）；未删 clarify/failed；分母固定 24 | pass |
| C09 | 零 wrong-success 逐例核 | succeeded 且任一维度 fail 的例数 = 0；hard_block_cases=[]；g5_blocked_by_wrong_success=false | pass |
| C10 | 业务门禁达成核 | business_correct_counted=23 ≥ target_min_correct=22 → target_met；未计入 1 例为 M-03（state=failed，如实计入分母） | pass |
| C11 | 原问句/原 expected 未改 | 三者均一致；24 业务例问句 0 不符；O/F 例问句取自未改的 api_v1 绑定 | pass |
| C12 | review-1 BF-02 六处判据机械缺陷逐项复验 | D1 late_rate 下划线（grader_v3:596）、D2 根前缀容错（_chk_oracle_node）、D3 点路径逐段（M-10 entries.* 与 M-11 totals unknown_amount 两处）、D4 None==None 等价且 None↔数值不等（:945-950）、D5 pinned_refs 补 .row（binding 已为 stats.m13_global.row.*）、D6 镜像核验（点数=min(cap,行数)、label+value 逐点镜像、排行降序）→ 六处均已修 | pass |
| C13 | B6 反例压测（本人 10 组） | 无 meta→fail；空图→fail；漏 1 点→fail；错值→fail；meta.value_column 错→fail；meta.rows_total 造假→fail；label 乱序→fail；移除 Δshare 表→ref_not_exposed 不计分子；Δshare 值错→fail+hard_block；未篡改对照→correct。全部按 root 裁决严格化，未放宽为『子集即过』 | pass |
| C14 | P1（M-02 Δshare 强制 + M-03 不加新必需项） | M-02 模板仍含 m11_delta_pp（缺席=ref_not_exposed、在场错值=硬阻断）且 r2 产物 Δshare 表真实在场 69 条、与冻结 oracle 69 条逐值相等（0 不符 0 缺失）；M-03 模板未新增 Δ 必需项（仅 crosscheck note-only） | pass |
| C15 | 生产面不读 oracle/eval/caseID/NL 捷径 | 仅命中注释性声明（『不含 eval case id/问句/oracle』『不读 eval/oracle』）；无 case id、无问句常量、无 NL 关键词 Python 构造；per-intent 表由 METRIC_BY_INTENT×ALIAS_TO_METRIC_ID 现算并与 prompt 内嵌表 fail-closed 比对（policy_metadata.prompt_registry_check.ok=true） | pass |
| C16 | v2 策略真实落地（L-11 五项/默认比较组/不发明过滤） | L-11 params.metrics_logistics = [bad_review_rate_m16_d04, rated_orders, unrated_orders, late_orders_full, on_time_orders_full]（5/5）+ compare 成对 + months=['2018-06']；prompt v2 明确『缺省比较组 late/on_time』『不得猜测/编造时间、州、品类』『相对时间/含糊→clarify』；12/12 L 例本轮均 succeeded（r1 为 8 clarify） | pass |
| C17 | 真实 Planner/Graph 接缝与真实数据面 | 真实 CommercePlanner(prompt_path=v2)；04 run_commerce_graph(planner=,fns=) + 05 create_app(runner=) 接缝；Doris 真实受控查询（events sql_ok）；RAGFlow 检索（candidates_ok n=47 / returned=8）；report 事件 report_ok status=complete_verified | pass |
| C18 | 故障 F-01/F-02/F-04 真实护栏 + shared 非 null | F-01 RELEASE_STATE_BLOCKED；F-02 SCHEMA_VERSION_MISMATCH（registry=000…0 vs pointer=b1bc…）；F-04 REGISTRY_CORRUPT(JSONDecodeError)；三者 created 断言过、injection_isolation.shared_unchanged=true、copy_sha_after_case 非空 | pass |
| C19 | 故障 F-03 真实中途漂移=VersionDrift | observed_error_code=VersionDrift（before_dv=b1bc… after_dv=ffff…（结果已丢弃））；事件 task_created→plan_ok→task_failed；已不再接受 r1 的 RESOURCE_INIT_FAILED | pass |
| C20 | 生命周期 F-07 真实 interrupted | ready_window_reached=true；kill 身份=自有 child_pid 33848 + cmdline(port 8844)；重启后 state=interrupted、事件 task_created→plan_ok→task_interrupted；checkpoint 生产 reopen 读回 17 个非空 state_keys（plan_status=ready）；no_auto_replay_events/seq_monotonic/own_process_only/port_freed_observed 全 true | pass |
| C21 | F-08 独立 A/B 与自身 interrupted（不借 F-07） | A=ct_ec8cfee2cd3b4d16 独立 succeeded（自有 ready 信号含 checkpoint_path、a_events_equal=true、产物 before/after sha 齐备）；B=ct_ab72812a8c5a4042 经自有 barrier(01:18:06) + 自有 kill(child_pid 12584, port 8845) 产生自己的 task_interrupted(seq=3) 与非空 checkpoint reopen(state_keys_n=17)；interrupted_evidence_source 明示无 F-07 引用 | pass |
| C22 | F-08 共享栈『未停』证据缺口（关键残留） | shared_stack_untouched=null、shared_pointer_unchanged=null → 判据 fail；harness_v2:958-960 只取 8765 端口状态 proxy 且明确留 None 交 runner；正式 runner run_formal40_v2.py 无该填充逻辑（run_harness_v2.py:172-197 有）；r2 全程无 Doris/RAGFlow 健康或进程 identity 采样 → 『文件不变⇒服务未停』为推断非实测 | fail |
| C23 | fixture 与真实模型分列 | 34 例 normal_transport：model_attempts 合计 48、llm_responses 合计 48、draft 33、rule_shortcut_used=0（34/34）、model 身份恒为 glm-5.3-flash；F-05/F-06 为真实 HTTP 200（prompt_tokens 2649/2642）；harness 6 例为 deterministic 模型0 注入且恒标记不入模型成绩 | pass |
| C24 | UI 同源（产物/源码/像素三方交叉） | M-02 产物：chart 标题含『（前12项/共65项）/（前12项/共67项）』、chart_display 元数据 7 字段齐备、L-01 cohort 0.1281 vs 全平台 0.1469（14494/98673）分列、F-06 exploratory=true 且 on_time rate=None（0/0）严格区别于 0、F-07 interrupted DTO；像素：task ct_e52435c13e8f4676 / monthly_ops / succeeded / complete_verified / KPI 856077.86 与 867953.46 / TopN 标题可见；MD 下载链接指向同一 artifact 且 manifest sha==实际字节 | pass |
| C25 | 共享栈/受保护基线未漂 | 5 个共享文件（release_gate / active_data_version / release_journal / d07_schema_registry / d07_metrics_registry）前后字节完全一致；freeze3 130 件 0 漂移；r1 原始与 grader_v2 封存未变；本轮端口 8841-8846，未触碰 8765 | pass |
| C26 | 报告 JSON/MD 同源 + 技术说明边界 | MD 与 JSON 在 23/24、target_met、r2 run_id、M-03/O-03/F-08、130 件、f68f 76 零漂移、r1 4/24 与诊断 9/24 原样保留上一致（MD 未含『471 检查』→ NB-03）；architecture_v3 明确 cohort_v2 新入口（非 8765 默认）、KB 3 类 28 条、8 原件指标 20 之内、剩余 6KB 未入仓边界、人工 gold=false、原 V1 完整 G5=false | pass |

## 复算 / 复用 / 未跑（分列）

**本审查实际执行**：
- 执行报告 SHA、artifact_index 12 条、stable_inputs_bound 10 条、freeze3 130 件逐件实算
- grader_v3 validate（471 检查）与离线重判（字节一致复现冻结判分）
- 40 例 ID/状态/四维 verdict 逐例复算 + 零 wrong-success 逐例核
- 本人 10 组反例压测（复制 r2 产物至 Temp 后篡改，用冻结 grader_v3 重判）
- F-01..F-08 harness 记录与 harness_v2/runner_v2 源码行级核对
- production_v2 四文件全文检索（oracle/eval/case id/NL 捷径）+ policy_metadata 现算自检
- 34 份 trace 模型账本聚合 + F-05/F-06 明细 + harness 模型0 分列
- r2 产物字节核（Δshare 69 条 vs 冻结 oracle、chart_display 元数据、cohort/global 分列、F-06 NULL≠0、F-07 interrupted DTO、report.md sha）
- 本人裁切像素探针三段（顶/中/底）读 M-02 截图
- 端口占用探针（8841-8846 全闭、8765 旧 demo 在听）

**仅按 SHA 复用（未重跑）**：
- 上游 7 门禁、已批生产源/已批 SQL 模板、cases/oracle/api binding：按 freeze3 与 stable_inputs 实算（0 漂移）复用，未重 ETL、未重跑全仓
- r1 原始 40 与官方 4/24 判分：仅按 SHA 复核，未重算、未改写

**未跑 / 未证实（不得计入通过）**：
- 未重跑正式 40（r2 为本轮唯一正式执行物，未新建 run）
- 未自行启动 cohort_v2 服务做 live 浏览器复验（作者实例已停；启动会写其命名空间）
- 未复跑 tests/commerce 全套（以 SHA 核验 + 本人定向反例替代）
- r2 未采样的共享栈 Doris/RAGFlow 健康与进程 identity（本 review 同样未采样，故 BF-03 残留判为未证）
- Temp/m5_harness_v3_health_candidate（后于 r2 的独立候选）未作为 r2 证据引用、未回填 r2、未用于替代 F-08 成绩

## 指纹（fingerprint_note）

全部由脚本 Path.read_bytes()→sha256 生成（无手抄、无省略号）；平铺『路径→实算 SHA』；bytes 另列。写出 JSON/MD 后再次机械循环逐条复核。刻意不绑定 root 动态协调账（HANDOFF/M5_checklist/leader_continuation/m5_status）、本轮当前 review 文件、completion 与两个 dispatch 状态回执；绑定的是不可变产物（判据源清单、本轮逐例总表、r1 原始 score、review-1 否定快照、采用链、架构指南、截图与本人探针）。

| 路径 | SHA-256 | bytes |
|---|---|---|
| `docs/implementation/M5-07/execution_report.json` | `749d1d9d21e38a52cc036d96be721c1f983030c451e45bdca6d1dd90538f40a0` | 13885 |
| `docs/implementation/M5-07/execution_report.md` | `6a58ecb9b3ed02b18449c906eaea61bb64c58a8dcd37047b1242776b61278ae8` | 3644 |
| `docs/implementation/M5-07/architecture_v3_cohort_v2_formal_round2.md` | `475bcb08cb903db09ef4ccfa82bf196817305bd2047679c8aa54ff9cd61cb35b` | 5833 |
| `docs/implementation/M5-07/commerce_cohort_v2_runbook.md` | `baad82cd32ebe37f37218714fe810bdd626d0e5f517a2323631ab478d1a2bcef` | 5286 |
| `docs/implementation/M5-07/screenshots/formal_round2/ui_r2_m02_delta_topn.png` | `35906138bcb17402a1b925341acc9917f1d0bf985015a3f8168136993efc806c` | 361170 |
| `docs/implementation/M5-07/screenshots/formal_round2/ui_r2_l01_cohort_global.png` | `05903ad5b037ba3f63e628fae0200e7b8afa3773e657ea238956d9e4d83ec729` | 301559 |
| `docs/implementation/M5-07/screenshots/formal_round2/ui_r2_f06_lown_badge.png` | `0a6b35637d3cc0099960a7207dab457169962c5e0d15c8753b40c8641d80f140` | 245366 |
| `docs/implementation/M5-07/screenshots/formal_round2/ui_r2_f07_interrupted_banner.png` | `49eddabc406615720ceb26556332ff846ca152cd3cae752b900379845666e3a8` | 86080 |
| `output/commerce/formalrun40_v2/r2_20261206T010806Z/run_manifest.json` | `3ab7f79d47f422cdc3d361cd0133e7484a484eb0069e64e093ad37294eee3f68` | 224126 |
| `output/commerce/formalrun40_v2/r2_20261206T010806Z/grader_verdicts.json` | `a7e75977b701b23e326e0cbbba17979dade58c6b28ce757cdaa80dbe1ffc719b` | 103694 |
| `evaluation/commerce/grader_v3/freeze_manifest.json` | `95688d5d259c70ca2bffa43148c1a256e4bfe4cbbd27bc354d4fc87a479672d5` | 27009 |
| `evaluation/commerce/grader_v3/grader.py` | `a32ea796d4d6c7bd43b85da7e33c35e1385eb5fc918ecc9bcede06a6341e46bd` | 85386 |
| `evaluation/commerce/grader_v3/binding.json` | `bb126c832de55fc47779926434c02b1a7ff7839f36fd86a8253775e648c9aa3c` | 48811 |
| `evaluation/commerce/grader_v3/validate_grader.py` | `c86b9dbec438fa4db1fc7331174d40db642f74a7d890cef4472ef59baa843afb` | 6673 |
| `evaluation/commerce/grader_v3/harness_resolution.json` | `352549b608a752cc4586d5c837b0a9dec7d1729538ce325e9bcbfb9da023165e` | 5602 |
| `evaluation/commerce/grader_v3/results/diagnostic_r1_regrade_v3strict_p1.json` | `78f0d69ee0b4b9daaa7601da48202a960c60bfa633278a0e56dbf3833b6efa18` | 80632 |
| `evaluation/commerce/harness_v2/commerce_fault_harness_v2.py` | `d894d6df8b8578e252f7550b04c69c5b3e6b3176820234e337e418db4687cfd8` | 48508 |
| `evaluation/commerce/harness_v2/harness_serve_entry_v2.py` | `ea033a467769ca96bdcc18ce53f718f53b74581ef26a36abfdd2408cacb5d261` | 12686 |
| `evaluation/commerce/runner_v2/run_formal40_v2.py` | `3ec3cd6888e9d1137db80d196240082cfb757eb6958ad777b9d6e78d5dec9660` | 18566 |
| `evaluation/commerce/runner_v2/run_harness_v2.py` | `aae94279c5a23200174130fb88e305e4cc35403cbad5143e119e2c7f44528c47` | 12763 |
| `evaluation/commerce/runner_v2/preflight_p1_turn2.py` | `fe67e9293fb169e001bbe2a529838f22872df49a56dfe56d063cd97199de9b88` | 10449 |
| `services/commerce_planner_policy_v2.py` | `b0b9b945f9bdcd5bedb4b3c9ca6a3af045266e4f8a3f723fb75c58262d98db86` | 7662 |
| `services/commerce_report_surface_v2.py` | `61dc3d489a86968c60a0dd404aaba055e3956257899c9af19df55d826ea72c01` | 16296 |
| `prompt/commerce/planner_system_v2.md` | `3b264223837bbc81e74cef4889ea28263d20a3819b96dcb855c9554db694f60f` | 5868 |
| `scripts/smoke/commerce_api_serve_cohort_v2.py` | `0de18b9b5c5bae63ee4e09dc2b0cd5d008be996ea7238b97edacbb9b15965bac` | 2993 |
| `evaluation/commerce/cases/acceptance/cases.json` | `343f3ecf0a8a8aec08401776d37f47adf8ca35cbda9776128283ceb86a7d10d5` | 67892 |
| `evaluation/commerce/cases/oracle/results/m5_source_oracles.json` | `baa0a7fc890e2afc5b323a5a4de07bb240599c1cb5813abc5c75c296f1870d5a` | 116188 |
| `evaluation/commerce/bindings/api_v1/binding.json` | `f95d89e2dac730f884c46bc9bb3db05b3501ca50c1f129f7111a105b65dcb729` | 81794 |
| `evaluation/commerce/grader_v2/freeze_manifest.json` | `f68f452ed96c9bc171d4a23028dd1422b76134b983677128924ebc3d3ed3db79` | 14874 |
| `output/commerce/formalrun40/r1_20261205T174402Z/run_manifest.json` | `fbc1b126aaa4f5672d845474ed5ef5e1969a4dc8e10a8d7c1ee71d73744f309f` | 151521 |
| `output/commerce/formalrun40/r1_20261205T174402Z/grader_verdicts.json` | `28ae8a89ffe9dab67b56cb679b41da9dbaddc101d3a1eca51ca4278d5c3aa4ad` | 79168 |
| `docs/implementation/runtime/M5-07_repair_v2_authorization.json` | `60eacac378d13de7a299a08519bd8817469cb20fb62586f8df28aca4875e1afb` | 3281 |
| `docs/implementation/runtime/M5-07_repair_v2_decisions.json` | `a34c2e4684cd4cb7b65dc3caa4d6990ee8bcfd946577f54df2cb8c57b1931ccc` | 1875 |
| `docs/implementation/runtime/M5-07_freeze_adoption_v3.json` | `a0bddab6b7814f9d6d87fca61fccc1a796b5ce09285fa5b2b17854db6fbf478d` | 1155 |
| `docs/implementation/runtime/M5-07_root_freeze_check_v3.json` | `5c8dae2f569b10f2346e034b7fae8a5260dea161775549f2c3451c98701dd276` | 1168 |
| `docs/implementation/runtime/M5-07_round2_root_findings.json` | `16a748216ffe02a3f17ed1a1c3e0679e5039e3acb4710d57788deb45e7408750` | 3004 |
| `docs/implementation/runtime/M5-07_executor_transfer_v2.json` | `445a8ad259eca3c3ad4add007102785bd086bcdc0b566c10bf7996b05e2c1fae` | 1384 |
| `docs/implementation/runtime/M5-07_review1_negative_snapshot.json` | `fc3b4f331aa3bc5380ef717afcd1b41b1b1becc9e0b54ca03fe24721961e960c` | 41632 |
| `docs/implementation/runtime/M5-07_review1_negative_snapshot.md` | `7a236a09ec5d4656fd97426a8f7c25510e157b96ee17f5df3a388ec5d0ca60f2` | 30800 |
| `Temp/m5_round2_gap_diagnosis/diagnosis.json` | `607d0cce222c2be3a9206f90ebcb847cc7cef5df47bbf5e3d7751cdf133b659a` | 11190 |
| `Temp/m5_round2_gap_diagnosis/diagnosis.md` | `25cc1893d9cda5dd6a56bf32592440ae2ec72063e7a9345e361a2d1a5045fce7` | 5907 |
| `tests/commerce/test_grader_v3_mechfixes.py` | `e0b22d4ac1fdb8b4a3c7d6b7744620b4d16676279465a546a257e3a6b2578fe0` | 16411 |
| `Temp/m5_07_independent_review_round2/grader_replay_r2.json` | `a7e75977b701b23e326e0cbbba17979dade58c6b28ce757cdaa80dbe1ffc719b` | 103694 |
| `Temp/m5_07_independent_review_round2/counterexamples_result.json` | `342a068cdacd84829f72fce919ef12a18b1594d6c2cda674a19c12b2ae98fd00` | 3814 |
| `Temp/m5_07_independent_review_round2/probe_m02_top.png` | `7a89318332b5aac4c606d15ab27eb379ddf27b0f6b3e278c4ba32b2097baf7aa` | 202556 |
| `Temp/m5_07_independent_review_round2/probe_m02_mid.png` | `2522b21ade1515d95b655bf2b253784533e3051e7ae38f2ba2e04b6cffc3a3c4` | 159788 |
| `Temp/m5_07_independent_review_round2/probe_m02_bot.png` | `45cc75a88a37d8c83b634e6737e365770f554beefbbd4d3eefe2d37db51dabf1` | 274157 |

## 前轮字节保全

前轮否定结论（verdict=changes_requested，BF-01/02/03）原字节保留；本轮不撤销、不改写前轮判定，仅逐条标注 closed/still_open。

- docs/implementation/runtime/M5-07_review1_negative_snapshot.json
- docs/implementation/runtime/M5-07_review1_negative_snapshot.md

---

*同源 JSON 权威：`docs/implementation/reviews/M5-07_review.json`（本 MD 由其派生）。本 review 不自我绑定；本阶段完成与放行由 root 决定。*
