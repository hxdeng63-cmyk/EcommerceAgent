# M5-07 独立审批 · review-3 · M5-07 正式第四轮（r4_20261206T025107Z，commerce_api_cohort_v3 生产变体；已见回归，非盲测/非人工金标）

- **review_id**: `M5-07-review-3`　**verdict**: **pass**　**审查时间(UTC)**: 2026-12-06T03:11:48+00:00
- 审查性质：独立原生 DSH flash 复审（同一 hub26/session-ba87a5ee 同会话续审；原 spawn job 已完成，本轮不虚构新 job）；非作者、非自审；不修改生产/判据/expected/raw/当前报告/root global；不派 Agent 代审；不自称 root 批准；放行由 root 决定

## 结论

**全门禁经独立复核成立：① 本人用冻结 grader3 对 r4 正式轮离线重判，输出与正式判分逐字节相同（sha 6b5483a3…）；24 业务分母固定、23 correct ≥ 22；逐例核『succeeded 且任一维度 fail』= 0（零 wrong-success，hard_block=[]）；失败例 ACC-V-L-12（MODEL_UNAVAILABLE 传输级失败、无报告）如实保留在分母且不计正确，未被剔除或用他轮结果替代。② 8 负面全过：O-03 本轮为合法 unsupported 终态（status=unsupported/chain=monthly_ops/intent=unsupported/rejected_reason=UNSUPPORTED_INTENT），8 例均无成功报告。③ 8 故障全过：F-01/02/04 真实护栏 + 整轮 global before/after 各 5 个实 SHA 非空且相等（由同一 finalizer 从实际完整 map 推导，非手填 True、非 F-08 局部 after）；F-03 真实中途漂移=VersionDrift；F-07 真实 interrupted（自有 PID 归属 kill + 17 非空 checkpoint reopen + 无自动重放）；F-08 自身 pre/post Doris 受控 LIMIT 1 + 容器 identity/StartedAt + RAGFlow 只读元数据 API 200 + pointer 五文件相等，A succeeded/B 自身 interrupted 且 9 产物字节一致。④ review-2 的 BF-03（共享栈健康证据缺口）、BF-04（O-03 非法形状）、BF-05（M-03 monthly 携带 compare）三项全部关闭；BF-01/BF-02 的判据层与生产面字节未变（SHA 复核后复用原 10 组反例结论，不重复反例/pytest 全套）。⑤ 179 源清单零漂移，旧 159/130/76 与 r1/r2/r3 raw 分数原字节保留。**

**适用范围**：本批核心知识 + 双场景 Web MVP 的 M5-07 技术验收门禁（business≥22/24 & zero wrong-success & 8 negative 全过 & 8 fault 全过）通过；不含原 V1 完整 G5 / 人工金标 / 六库全量 / 剩余 12 指标 / MarketingFunnel 入仓 / 生产集群。

| 门禁 | 独立复算 |
|---|---|
| 业务分母 / 达标 | 24 固定；correct=23 ≥ 22 → target_met |
| 24 例任务状态 | succeeded=23 / failed=1（失败例 ACC-V-L-12 如实保留在分母且不计正确） |
| wrong-success 硬阻断 | 0（hard_block_cases=[]） |
| 8 项超范围/澄清 | 8/8（全过） |
| 8 项故障/生命周期 | 8/8（全过） |
| 判分离线重判 | 与正式判分逐字节一致（sha 6b5483a3df4d911e） |…
| 整轮 global 共享证据 | before 5 键 / after 5 键，各为实 SHA，逐键相等=True |
| F-08 自身健康 | 12 项 checks 全真（Doris 受控 LIMIT 1 + 容器 identity/StartedAt + RAGFlow 只读元数据 API + pointer 五文件） |
| 源清单 | round4 179 件实算，漂移 0；旧 159/130/76/93 基线零漂移 |
| 模型计量分列 | 34 normal：attempts 36 / responses 33 / drafts 33 / rule_shortcut=0；6 harness=fixture 模型0 |
| 历史留痕 | r1 4/24 · r2 23/24+7/8+7/8 · r3 24/24+8/8+4/8 · r4 23/24+8/8+8/8（各自原字节保留） |

## 前轮 BF 逐项处置

| BF | 前轮状态 | 本轮状态 | 实际依据 |
|---|---|---|---|
| BF-01 | closed（review-2） | **closed（维持并按 r4 重新实证）** | 判据层/生产面/cases/expected 字节未变（grader3 a32ea796…、cases 343f3ecf…、api binding f95d89e2… 全部 SHA 复核一致）→ review-2 结论按 SHA 复用；r4 必要回归仍真核：40 ID 唯一/created、24 分母固定、M-03 与 L-12 如实计入、23 correct≥22、逐例零 wrong-success、判分离线重判与正式判分字节一致。 |
| BF-02 | closed（review-2） | **closed（维持并按 SHA 复用）** | grader_v3/grader.py sha=a32ea796…（与 review-2 时逐字节相同）且在 179 清单内 0 漂移 → review-2 的 10 组反例结论按 SHA 复用（无 meta/假 meta/空图/漏点/错值/错列/label 乱序/Δshare 缺席/Δshare 错值 全部 fail，未放宽）；本轮未发现差异，按纪律不重复全套反例/pytest。 |
| BF-03 | still_open（review-2） | **closed** | (a) r2 的 global F-08 健康未采证据缺口未被回填（r2 判分 sha a7e75977… 字节未改）；(b) r3 的 fault 4/8（runner3 finally 缺 after 采样致 shared_unchanged 误伤 F-01..04）由 root 与作者共同承认并留史（root finding ROOT-M5-07-R3-SHARED-AFTER-MISSING），r3 raw 判分 9b9e515b… 原字节保留，事后 getter 仅诊断；(c) r4 读整轮 global before/after 各 5 个实 SHA（非空/相等/阶段末采样），F-01..04 的 shared 字段由同一 finalizer 从实际完整 map 推导（finalize_shared_evidence: run['shared_unchanged']=bool(before) and before==after → 各 fault injection_isolation.shared_unchanged），非手填 True、非 F-08 局部 after；(d) F-08 自身 pre/post 真实健康：Doris 受控批准视图 LIMIT 1（execute_approved）pre/post 均 ok + 容器 identity/StartedAt 一致、RAGFlow 容器 identity/StartedAt 一致 + 只读元数据 API 200 pre/post、pointer 五文件相等；探针不可用语义在 health_probe_v3 中为 None/false（不 proxy True）。 |
| BF-04 | open（review-2） | **closed** | r4 的 O-03 为合法 unsupported 终态（plan.status=unsupported、chain=monthly_ops、intent=unsupported、rejected_reason=UNSUPPORTED_INTENT、params 空、无报告产物），不再是 DRAFT_INVALID；8 负面终态逐例复核：7 例 unsupported + 1 例 clarify（O-05），均无成功报告；新生产文件（prompt3/policy3/production3/serve_cohort_v3）全文检索无 eval/oracle/cases/Temp 运行依赖、无 case ID、无 NL 问句分支（0 命中），model_identity 34/34 恒定（glm-5.3-flash，max_attempts=2，timeout 30s，transport httpx via m4_llm_client）。 |
| BF-05 | open（review-2） | **closed** | r4 的 M-03 实际 ready/succeeded：plan.status=ready、chain=monthly_ops、intent=month_pair_compare、params={d07_question_key: compare_2018_05_06, metrics_monthly: ['revenue_month']}（无 compare，key 形状合法）；四维全 pass 且计入分子；门槛未被抬高（adoption v5 仍为 min_correct=22/分母 24/zero wrong-success）。 |

**本轮阻断项（blocking_findings）：0 条**

## 非阻断项（non_blocking_findings）

### NB-01 · ACC-V-L-12 为本轮真实模型传输级失败（MODEL_UNAVAILABLE），23/24 而非 24/24——如实保留，不构成门禁未达（medium）

- 独立核：decision.planner_error.code=MODEL_UNAVAILABLE、node_sequence=[planner]、event_count=2、report.md 不存在；counters：model_attempts=2、llm_responses=0、drafts_parsed/schema_valid/anchoring/plans_assembled/plans_contract_valid 全 0、kb_retrievals=1、rule_shortcut_used=0 → budget2 内两次尝试均无可解析响应，plan 未装配、无报告；该例仍留在 24 分母且不计分子（target 仍为 ≥22，不被抬成 24/24）。
- 建议：后续轮次如遇同因可评估传输重试/降级策略，但不得以重跑择优或改 expected 处理。

### NB-02 · F-08 共享栈健康为有界双点采样（pre/post），非连续可用性监控——已在证据中如实声明（low）

- health_derived.json 明写 sampling_limits：one sample per service per phase boundary；not continuous availability monitoring；single sample cannot prove uninterrupted availability。本 review 采信其证明力边界：冻结判据要求的是『harness 不得停共享服务』，该点由容器 identity/StartedAt 前后一致 + Doris/RAGFlow 只读探测前后均成功 + harness 仅 kill 自有 spawn 子进程（PID/cmdline 归属核验）正面成立；连续可用性不在判据范围，亦未被宣称。
- 建议：若未来需要更强断言，应增加时间序列采样并明确其与判据的关系，不在本次扩大范围。

### NB-03 · 本轮 UI 为证据复用层级（未做独立 live 浏览器复验）（low）

- DUT/API/UI/static/surface 在 179 清单内零漂移，且 r4 焦点例结果与 r3 一致（M-03 succeeded / O-03 合法拒绝 / F-06 pass / F-07 pass）→ 报告显式标 reuse 并绑定 r3 M02 Δ节/M03/O03 截图与 r2 F06 badge/F07 横幅（5 件，SHA 全核）。本 review 未自行启动服务做 live 复验（r4 实例已停；在作者命名空间启动服务会写其 data-dir），故 UI 结论层级=产物字节 + 渲染源码 + 既有截图，非本人亲自 live。
- 建议：若 root 需要 live 复验，应在独立副本命名空间启动自有实例只读 GET。

### NB-04 · r4 捕获期 Windows 子进程 UnicodeDecodeError（GBK 解码噪音）已被如实分层记录（info）

- 报告 known_noise 载明该噪音再现（r3 §1 同类），runner exit=0，证据束（manifest/40 例产物/判分/health 证据）完整且 SHA 可核；本人独立重判字节一致，说明噪音未污染任何被计分证据。
- 建议：可另立小项修编码，但不影响本轮结论。

### NB-05 · 0-POST 先行目录未被当作成绩（info）

- r4_20261206T023131Z 与 r4_20261206T023618Z 两个先行目录：cases=0、harness=0、无 grader_verdicts.json、shared_unchanged=true；正式成绩只取 r4_20261206T025107Z（34 normal + 6 harness）。
- 建议：无。

### NB-06 · ops 文档端口示例与实际运行端口不同（非矛盾，文档写明本回合未运行）（info）

- runner_v4_ops_minimal.md 的『正式 r4』示例命令用 8871-8875 且注明『由后续 turn 执行；本回合未运行』；实际 r4 用 8901-8905（报告 formal_round4_run.command）。文档是 turn6 的修复面说明，非实际运行记录。
- 建议：可在下一版 ops 文档补一行实际 run_id/端口，属文档完善，不阻断。

### NB-07 · 刻意未绑定的动态文件（info）

- 未绑定：m5_status.json、HANDOFF/M5_checklist/leader_continuation 等 root 协调账、本轮当前 review 文件、completion 与三个 dispatch 状态回执（status/endedAt 会变）、未来 pointer；绑定的是不可变产物。
- 建议：无。

## 逐项核验（checks）

| id | 核验项 | 结果 | 状态 |
|---|---|---|---|
| C01 | 执行报告 SHA 与当前字节 | 实算 a78c3deb6ac5b1cfa6356e5acc93458dab690f4c0ed2c48dcc5bcae511f4664b（17632 B），与派发声明一致 | pass |
| C02 | artifact_index（list 形态）逐项全核 | 11/11 一致，0 missing / 0 mismatch | pass |
| C03 | stable_inputs_bound 逐项全核 | 全项一致（采用链/交接/前轮否定快照/cases/oracle/api binding/历史各轮判分等） | pass |
| C04 | round4 源清单 179 件实算 | 179/179 一致（0 missing / 0 drift）；清单自身 sha=b2eb80f3… 与派发声明一致 → 运行前后判据/生产面无改动 | pass |
| C05 | 旧基线不漂移 | 全部一致，93 基线 0 漂移；grader_v3/grader.py sha=a32ea796… 未变（review-2 的 10 组反例结论按 SHA 复用） | pass |
| C06 | 固定判据离线重判（可复现） | exit 0；输出与正式判分逐字节相同（sha 6b5483a3…，与 root 预审所述一致）；summary：23/24 target_met、hard_block=[]、wrong_success=false、negative 8/8、fault 8/8 | pass |
| C07 | 40 例 ID 唯一 / created / 构成 | 40 ID 唯一；34 例 outcome 全 created（零 dedup 污染）；abort=null；run 02:51:12Z→03:01:14Z | pass |
| C08 | 24 业务分母与状态实算 | succeeded 23 + failed 1（ACC-V-L-12）；未删 clarify/failed；分母固定 24 | pass |
| C09 | 零 wrong-success 逐例核 | succeeded 且任一维度 fail 的例数 = 0；hard_block_cases=[]；g5_blocked_by_wrong_success=false | pass |
| C10 | 业务门禁达成核 | business_correct_counted=23 ≥ target_min_correct=22（门槛未抬高）；未计入 1 例为 L-12 如实保留 | pass |
| C11 | ACC-V-L-12 失败事实核 | planner_error.code=MODEL_UNAVAILABLE、node_sequence=[planner]、event_count=2、report.md 不存在；counters：attempts=2/responses=0/draft 0/plan 0 → 传输级失败真实存在，保留在分母且不计正确，未用他轮报告替代 | pass |
| C12 | 8 负面终态逐例核 | O-01/02/03/04/06/07/08 = unsupported（chain=monthly_ops, intent=unsupported, rejected_reason=UNSUPPORTED_INTENT）；O-05 = clarify；8 例均无成功报告产物 → BF-04 关闭 | pass |
| C13 | ACC-V-M-03 实际 Plan/任务核 | status=ready、chain=monthly_ops、intent=month_pair_compare、params={d07_question_key: compare_2018_05_06, metrics_monthly: ['revenue_month']}（无 compare）；四维全 pass 且计分子 → BF-05 关闭 | pass |
| C14 | F-01/F-02/F-03/F-04 真实护栏 | F-01 RELEASE_STATE_BLOCKED、F-02 SCHEMA_VERSION_MISMATCH、F-03 VersionDrift（真实中途漂移）、F-04 REGISTRY_CORRUPT；created 断言过；injection_isolation.shared_unchanged=true | pass |
| C15 | 整轮 global before/after 实 SHA 核 | before 5 键、after 5 键，各为非空 64hex 实 SHA，逐键相等；shared_unchanged=true | pass |
| C16 | F-01..04 字段推导路径（唯一 finalizer） | finalize_shared_evidence: run['shared_unchanged']=bool(before) and before==after → 各 fault injection_isolation.shared_unchanged ← run 级布尔；不覆盖/不手填 F-08 两键。runner_v4 finally 顺序=先 run['shared_evidence_after']=fh3.shared_evidence()（真 getter）→ 既有纯 finalizer → stop own handles → 写结束清单 → 非手填 True、非 F-08 局部 after | pass |
| C17 | F-08 自身 pre/post 真实健康 | Doris：容器 commerce-doris-fe/be identity 与 StartedAt 前后完全一致，approved-view LIMIT 1（execute_approved）pre/post 均 ok=true rows=1（SELECT 1 被冻结 guard 拒绝的说明在案）；RAGFlow：容器 docker-ragflow-cpu-1 identity/StartedAt 一致 + 只读元数据 API /api/v1/datasets?page_size=1 pre/post 200；pointer 5 文件 all_equal=true；端点掩码、无敏感 header | pass |
| C18 | 探针不可用语义（非 proxy True） | '任一采样失败→false；探针不可用→None/unknown，禁止 fake bool'；_identity_consistent 容器缺失/不可用→None；derive_checks 在 identity 未知或 api 未知时 shared_stack_untouched=None、doris/ragflow_active=None；RAGFLOW_API_URL/KEY 缺失→ok=None；失败→ok=False | pass |
| C19 | F-07 真实 interrupted | ready_window_reached/interrupted_marked/checkpoint_reopen_values/no_auto_replay_events/seq_monotonic/own_process_only/port_freed 全 true；kill 归属=自有 child_pid 31720（cmdline 指向本轮 harness 入口）；checkpoint reopen 17 非空 state_keys | pass |
| C20 | F-08 独立 A/B 与自身 interrupted | A 独立任务 succeeded（a_ready_signal 自有 checkpoint_path、a_events_equal=true）；B 独立任务 ct_cf9b9a2ed8694bda 经自有 barrier + 自有 kill（child_pid 43856）→ 自身 task_interrupted（seq=3, 03:01:04Z）+ b_checkpoint_reopen 17 键（plan_status=ready）+ no_auto_replay_b/seq_monotonic_b；A 产物 9 件 before/after SHA 全等 | pass |
| C21 | phase A 真实 0 POST/0 model | 两目录 cases=0、harness=0、无 grader_verdicts.json、shared_unchanged=true；正式成绩只取 r4_20261206T025107Z，未挑旧分拼接 | pass |
| C22 | 新生产栈无 eval/oracle/caseID/NL 捷径 | eval/oracle/cases/Temp/case-id 命中仅 prompt 头部的来源链说明（非常驻依赖）；三个 .py 命中 0；NL 问句分支扫描 0 命中；per-intent 表/默认策略由真实注册映射现算 | pass |
| C23 | 预算与真实模型恒定 | 34/34 恒定：model=glm-5.3-flash、max_attempts=2（规划总预算2/before-send）、timeout_s=30.0、transport=httpx direct trust_env=False via m4_llm_client；rule_shortcut_used=0（34/34） | pass |
| C24 | 模型计量分列 | attempts 36 / responses 33 / drafts 33；仅 2 例 attempts≠responses：L-10（2/1，修复轮后仍得合法 draft）与 L-12（2/0，无响应）；F-05/F-06 属 34 normal 内真实模型，6 harness 为 fixture 模型0 恒标记不入模型成绩；health 额外只读 SQL/元数据 API 与业务/embedding caller+server unknown 分列 | pass |
| C25 | 历史分数留痕 | r1 28ae8a89…（官方 4/24）、r2 a7e75977…（23/24+7/8+7/8）、r3 9b9e515b…（24/24+8/8+4/8，runner3 缺 after 采样致 fault 4/8，root 与作者均承认并留史）、r4 6b5483a3…（23/24+8/8+8/8）——四轮各自留痕，未互相覆盖 | pass |
| C26 | UI 证据层级诚实标注 | DUT/API/UI/static/surface 179 清单零漂移 → 复用 r3 M02 Δ节/M03/O03 与 r2 F06 badge/F07 横幅（5 件 SHA 全核）；报告明写 reuse、非本轮新测；本 review 未做独立 live 浏览器复验（r4 实例已停、不在作者命名空间启动服务），层级=产物字节+渲染源码+既有截图 | pass |
| C27 | 边界与措辞 | 原V1完整G5/人工gold/六库全量/剩余12指标/MarketingFunnel入仓/生产集群/默认demo8772激活 全部保留未完成；本轮标注为已见回归（非盲测、非普遍准确率） | pass |
| C28 | 本 review 零改动 | 仅写 Temp/m5_07_independent_review_round4/ 与 docs/implementation/reviews/{M5-07_review.json,.md,history/M5-07_review_2.json,.md}；未改 r4 执行物/判据/expected/raw/当前报告/生产源码/root global；未 POST 新任务、未启停服务、未触碰 8765/Doris/RAGFlow/pointer | pass |

## 复算 / 复用 / 未跑（分列）

**本审查实际执行**：
- 执行报告 SHA、artifact_index 11 条、stable_inputs_bound 全核
- round4 清单 179 件逐件实算 + 旧 159/130/76/93 基线复算
- 冻结 grader3 对 r4 正式轮离线重判（与正式判分逐字节一致）
- 40 例 ID/状态/四维 verdict 逐例复算 + 零 wrong-success 逐例核
- L-12 失败事实、8 负面终态、M-03 实际 Plan 的产物级实读
- F-01..04 护栏码、F-07/F-08 lifecycle 证据、F-08 pre/post health 证据文件实读
- runner_v4 finally 顺序与 harness_v3 finalizer 源码行级核对（推导路径唯一性）
- health_probe_v3『探针不可用→None/false』语义源码核对
- phase A 两个 0-POST 目录实读（确认未被当成绩）
- production v3 四文件 eval/oracle/caseID/NL 捷径全文检索 + NL 问句分支扫描
- 34 份 trace 的 model_identity/counters 聚合（预算/模型/shortcut/计量分列）
- r1/r2/r3/r4 判分与各轮清单 SHA 留痕核对

**仅按 SHA 复用（未重跑）**：
- review-2 的 10 组判据反例结论：判据层 grader.py sha=a32ea796… 与 review-2 时逐字节相同且 179 清单零漂移 → 按 SHA 复用，未重复反例/pytest 全套（无新疑点）
- r3 M02 Δ节/M03/O03 与 r2 F06/F07 UI 截图：DUT/API/UI/static/surface 零漂移 → 按 reuse 层级引用，非本轮新测
- 上游 7 门禁、已批生产源/已批 SQL 模板、cases/oracle/api binding：按清单 SHA 核验复用，未重 ETL、未重跑全仓

**未跑 / 未证实（不得计入通过）**：
- 未重跑正式 40（r4 为本轮唯一正式执行物，未新建 run）
- 未做独立 live 浏览器复验（r4 实例已停；不在作者命名空间启动服务）→ UI 层级=产物字节+渲染源码+既有截图
- 未复跑 tests/commerce 全套；未重复 review-2 的 10 组判据反例（按 SHA 复用）
- F-08 共享栈健康为有界双点采样，非连续可用性监控（证据中如实声明；冻结判据不要求连续监控）
- 未新发任何模型调用；未启停任何服务；未触碰 8765/Doris/RAGFlow/active pointer
- Temp/m5_harness_v3_health_candidate 等候选未被引用为任一轮分数证据

## 指纹（fingerprint_note）

全部由脚本 Path.read_bytes()→sha256 生成（无手抄、无省略号）；平铺『路径→实算 SHA』；bytes 另列。写出 JSON/MD 后再次机械循环逐条复核。刻意不绑定 root 动态协调账（HANDOFF/M5_checklist/leader_continuation/m5_status）、本轮当前 review 文件、completion 与 dispatch 状态回执；绑定的是不可变产物（179 源清单、本轮正式 run_manifest/判分/health 证据、采用链 v5、交接 v3、前两轮否定快照、历史各轮判分、复用截图与本人探针）。

| 路径 | SHA-256 | bytes |
|---|---|---|
| `docs/implementation/M5-07/execution_report.json` | `a78c3deb6ac5b1cfa6356e5acc93458dab690f4c0ed2c48dcc5bcae511f4664b` | 17632 |
| `docs/implementation/M5-07/execution_report.md` | `5c1094ab974e5472872b67275081cee0a82b6ae8e2ed8bb05b33885962c594e0` | 3134 |
| `docs/implementation/M5-07/runner_v4_ops_minimal.md` | `8e8ac493cc1af6a206b9abd9281293c6bf92b1cf452f4fc61ad3652e24d65fc6` | 2758 |
| `output/commerce/formalrun40_v4/r4_20261206T025107Z/run_manifest.json` | `69b87e01ce4cb42a91c35b48fcf40629fba1fe5fa020a7905d98b0ba1bc695c2` | 234440 |
| `output/commerce/formalrun40_v4/r4_20261206T025107Z/grader_verdicts.json` | `6b5483a3df4d911ebbe77431e175e29f3cd5ebaae484e647795b671a1cfa684a` | 102299 |
| `output/commerce/formalrun40_v4/r4_20261206T025107Z/health_evidence/ACC-F-08/health_pre.json` | `5fae4840145ddd4d624f07fca6ec02d62c6aa6f5f17600e28dbfe77b574bf86b` | 2751 |
| `output/commerce/formalrun40_v4/r4_20261206T025107Z/health_evidence/ACC-F-08/health_post.json` | `c0e64c0a5ec3bb9fae36ae390934542216003722581bcefcc05d657eb0ababdf` | 2751 |
| `output/commerce/formalrun40_v4/r4_20261206T025107Z/health_evidence/ACC-F-08/health_derived.json` | `1815614e9eddb595cefc85410940b6aba79ddf74a2c9c3fed00358917a46222f` | 2693 |
| `output/commerce/formalrun40_v4/r4_20261206T023131Z/run_manifest.json` | `9f1961000e7392215b8f544b121b9251c03fafa5d71076d35c6534af744bb003` | 4249 |
| `output/commerce/formalrun40_v4/r4_20261206T023618Z/run_manifest.json` | `1e60b7b32b16e65a28ecb8b98790294a18669357fa9533a2028c1805e2828b14` | 4249 |
| `evaluation/commerce/round4/freeze_manifest.json` | `b2eb80f3a654aaddf4e29f2fe326905439aa5fb44f8d2a05e2ba25a849be96f3` | 34201 |
| `evaluation/commerce/runner_v4/run_formal40_v4.py` | `5a256adc1956e02f7bdf4607b1899ef053d44e3d7566d97ad98833df7a9098d6` | 18707 |
| `evaluation/commerce/harness_v3/commerce_fault_harness_v3.py` | `e765b588a1b511cf6bb4b5331acfefd64a0cf9ab2b67dfb9a760f3758f4c886e` | 6753 |
| `evaluation/commerce/harness_v3/health_probe_v3.py` | `baa0f97f9c406bf71254219d858ae263399cce14584126d461792d6221a29edd` | 18372 |
| `evaluation/commerce/grader_v3/grader.py` | `a32ea796d4d6c7bd43b85da7e33c35e1385eb5fc918ecc9bcede06a6341e46bd` | 85386 |
| `evaluation/commerce/grader_v3/binding.json` | `bb126c832de55fc47779926434c02b1a7ff7839f36fd86a8253775e648c9aa3c` | 48811 |
| `evaluation/commerce/grader_v3/validate_grader.py` | `c86b9dbec438fa4db1fc7331174d40db642f74a7d890cef4472ef59baa843afb` | 6673 |
| `evaluation/commerce/grader_v3/freeze_manifest.json` | `95688d5d259c70ca2bffa43148c1a256e4bfe4cbbd27bc354d4fc87a479672d5` | 27009 |
| `evaluation/commerce/round3/freeze_manifest.json` | `f6fcd5c18a23f572a23eb31da6151a3b76a0f36b36ad53eb06a49341769bcda7` | 30582 |
| `evaluation/commerce/grader_v2/freeze_manifest.json` | `f68f452ed96c9bc171d4a23028dd1422b76134b983677128924ebc3d3ed3db79` | 14874 |
| `evaluation/commerce/cases/acceptance/cases.json` | `343f3ecf0a8a8aec08401776d37f47adf8ca35cbda9776128283ceb86a7d10d5` | 67892 |
| `evaluation/commerce/cases/oracle/results/m5_source_oracles.json` | `baa0a7fc890e2afc5b323a5a4de07bb240599c1cb5813abc5c75c296f1870d5a` | 116188 |
| `evaluation/commerce/bindings/api_v1/binding.json` | `f95d89e2dac730f884c46bc9bb3db05b3501ca50c1f129f7111a105b65dcb729` | 81794 |
| `prompt/commerce/planner_system_v3.md` | `3ed14a452975972b6fd33d82a60fe57cd008f185d9f6edcd25baff0ea56e1833` | 10226 |
| `services/commerce_planner_policy_v3.py` | `e40928d1174a40ffea3bd608f25f1c561d37a4e58a42db7c2fd3f0136840a879` | 7934 |
| `services/commerce_production_v3.py` | `7c91e4d1eac8ea96bd16ffa7c8ac177203134cadfbb9241df6c6ee490c918c4b` | 2805 |
| `scripts/smoke/commerce_api_serve_cohort_v3.py` | `fa7e68d7acb378ff097ba71fdf982768699f8f43386e73143d7eb407ba8dc2cd` | 2768 |
| `output/commerce/formalrun40/r1_20261205T174402Z/grader_verdicts.json` | `28ae8a89ffe9dab67b56cb679b41da9dbaddc101d3a1eca51ca4278d5c3aa4ad` | 79168 |
| `output/commerce/formalrun40_v2/r2_20261206T010806Z/grader_verdicts.json` | `a7e75977b701b23e326e0cbbba17979dade58c6b28ce757cdaa80dbe1ffc719b` | 103694 |
| `output/commerce/formalrun40_v3/r3_20261206T020727Z/grader_verdicts.json` | `9b9e515be065e665d09623b5736d5235c2f6d220fab14c91dcece1753c64cca3` | 104860 |
| `docs/implementation/runtime/M5-07_executor_transfer_v3.json` | `45c1cc4522c12b9b5d3509c53e6cd12df9a8b218931bd192df432102241247ff` | 1815 |
| `docs/implementation/runtime/M5-07_freeze_adoption_v5.json` | `5d82d01801f908c9dbe72fa11b4a6a60792cc90511e02692c538acc2f75e9977` | 1403 |
| `docs/implementation/runtime/M5-07_root_freeze_check_v5.json` | `86aa5c42d00f671063bb4cd9465905f95ff93ae5ffb87e8ead528c123f60708a` | 1986 |
| `docs/implementation/runtime/M5-07_runner_round4_authorization.json` | `cce87888bf664a475a8f00483d071a52fe343d2cd48843479dc5417d672fb620` | 2997 |
| `docs/implementation/runtime/M5-07_round3_root_findings.json` | `4b10c9ea7b71efe3e196051beffcc79e4207c21b84113dfe53f4e6204420142f` | 2041 |
| `docs/implementation/runtime/M5-07_root_round4_result_check.json` | `c93ff88b769fbca4f33df4c1133c5a5992f2ea07fa8ea40e950edccd32bd0bb8` | 1763 |
| `docs/implementation/runtime/M5-07_review2_negative_snapshot.json` | `d4e7815b11918ab07c883419404d162a88e782b239b2a688a1514c24384163c9` | 44632 |
| `docs/implementation/runtime/M5-07_review2_negative_snapshot.md` | `89acff7f33ce54d18efa5191b42e64f062feef0af2bcb81c8edb9e93551a10b2` | 32970 |
| `docs/implementation/runtime/M5_pre_dispatch_snapshot/manifest.json` | `406b1559a2bbc1c4ab915f91a32ce1f122e2dc5c88c97f4498050f89a21d8ce7` | 34591 |
| `docs/implementation/M5-07/screenshots/formal_round3/ui_r3_m02_delta_section_titled.png` | `5028a076c337c0196a5942cd1b29d58cc7d53a9ce79f757dab75c6b24990867a` | 78529 |
| `docs/implementation/M5-07/screenshots/formal_round3/ui_r3_m03_succeeded_reuse.png` | `9d99e47cbae31f4d47b8b5f89808d924ca87d7fde401a9d832f21cc7b9dfd9e4` | 360117 |
| `docs/implementation/M5-07/screenshots/formal_round3/ui_r3_o03_unsupported_envelope.png` | `ff9e51804e4f8ef6c0ffe5f40f5febe2c51f5dd8593f2a3ea546c941870b0503` | 111915 |
| `docs/implementation/M5-07/screenshots/formal_round2/ui_r2_f06_lown_badge.png` | `0a6b35637d3cc0099960a7207dab457169962c5e0d15c8753b40c8641d80f140` | 245366 |
| `docs/implementation/M5-07/screenshots/formal_round2/ui_r2_f07_interrupted_banner.png` | `49eddabc406615720ceb26556332ff846ca152cd3cae752b900379845666e3a8` | 86080 |
| `Temp/m5_07_independent_review_round4/grader_replay_r4.json` | `6b5483a3df4d911ebbe77431e175e29f3cd5ebaae484e647795b671a1cfa684a` | 102299 |

## 前轮字节保全

前两轮否定结论原字节保留并另存 history/；本轮不改写、不撤销 review-1/review-2 的任何否定判定。

- docs/implementation/runtime/M5-07_review1_negative_snapshot.json
- docs/implementation/runtime/M5-07_review1_negative_snapshot.md
- docs/implementation/runtime/M5-07_review2_negative_snapshot.json
- docs/implementation/runtime/M5-07_review2_negative_snapshot.md

---

*同源 JSON 权威：`docs/implementation/reviews/M5-07_review.json`（本 MD 由其派生）。本 review 不自我绑定；本阶段完成与放行由 root 决定。*
