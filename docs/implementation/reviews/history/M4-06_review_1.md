# M4-06-review-1 — M4-06 独立审批

- **verdict: `changes_requested`**
- **review_id**: `M4-06-review-1`
- **reviewed_at_utc**: 2026-12-04T15:20:00+00:00
- **审批者**: job `hub-6-mx94g6wt` / session `session-e9d31b54-8f9f-47d0-bab7-a80072f81dca` / tier `flash` / model `MiniMax-M3.1-Flash` / provider `yijing`
- **身份收据**: `docs/implementation/runtime/M4-06_flash_review_dispatch.json`（root 保存的实际 dispatch 收据，未推测）
- **独立性**: 审批会话 session-e9d31b54… 与执行者起源会话 session-da2c37a1…（docs/implementation/runtime/M4-03_pro_dispatch.json）不同；本审批者非 M4-06 源码作者，未参与 g4_eval_runner.py / test_g4_eval_metrics.py 的编写。
- **被审版本**: `docs/implementation/M4-06/execution_report.json` sha256 `869364c49d2151dfe9b38752ef60e083e22b1d3497d811923cf8ffcc2752f6d1` / 12756 bytes / report_version 1（与 root 指定值逐字一致）

> 本阶段范围内不通过：存在 1 项真实阻断（发布到 G4 硬门禁报告的 micro_recall_at5 字段名与值定义不符，实测真值为 0.85 而发布值 0.8591666666666666 等于 macro）+ 1 项低severity 阻断（检索计数口径未区分 20/21/22 三个不同量）。其余 G4 硬门禁、冻结独立性、调用链、引用可追溯性、保护基线、失败面披露均经独立复算/实跑核验通过。退回执行者定点返修，不得重跑无关 ETL/全仓；返修后须重新提交执行报告并由不同会话复核。

---

## 1. Verdict 与范围

- **verdict**: `changes_requested`
- 范围：仅 M4-06 当前版本（独立评测与 G4 收口）。不审 M4-05 及更早阶段的最终交付，不扩大到全项目/M5/API/UI/M3 完整实现/人工金标。最终 G4 门禁由 root 记录。
- 结论（阶段范围内）：M4-06 阶段范围结论：G4 硬门禁（候选相等、返回全在候选、引用审计 100%、版本/快照一致、数字 SQL 对照独立源、噪声探针、空候选短路）经独立实跑全部为真；冻结集字节、标签来源（agent_assisted / human_confirmed=false）、冻结时序、expected 独立性、调用链、保护基线、历史升级链、secret 0 泄露均核验通过。
- 召回结论（不随返修改变）：召回结论本身（不随返修改变）：冻结代理辅助 silver 基准上 macro Recall@5 = 0.8591666666666666、真 micro = 0.85、macro MRR = 1.0、zh macro 0.8133 / pt macro 0.905 —— 均高于 0.80 参考阈值，但不构成人工金标目标完成。

## 2. Blocking findings（必须返修）

### B-01 — 发布指标与字段定义不符（micro 字段实际为 macro）

- **severity**: blocking
- **位置**: evaluation/m4/g4_eval_runner.py:173；产出 docs/implementation/M4-06/m4_06_eval_report.json 的 aggregate.micro_recall_at5 与 docs/implementation/M4-06/m4_06_eval_report.md 的『micro Recall@5=…』行
- **问题**: aggregate() 计算所谓 micro 的表达式为 `micro_recall = (_avg([1.0 if x >= 1.0 else x for x in recalls]) if recalls else None)`。Recall 值域为 [0,1]，故钳位 `1.0 if x>=1.0 else x` 是恒等操作，该行等价于 `_avg(recalls)` —— 即 macro 的逐题平均，而非 micro（Σhits/Σrelevant）。因此 aggregate.micro_recall_at5 恒等于 macro_recall_at5。发布值 0.8591666666666666 与评测报告自身 20 题的 hit 合计 51、relevant 合计 60 相矛盾：真 micro = 51/60 = 0.85。
- **独立证据**: 本审批用两套互不依赖的实现、基于评测报告实际 citation_keys 对冻结 relevant 独立重算（均不调用被测 aggregate）：实现 A 自写 Fraction 复算 → macro 1031/1200=0.8591666666666666、micro 51/60=0.85；实现 B root 独立辅助第二实现 Temp/m4_06_scoring_oracle/scoring_checker.py → macro_recall_at_5=0.85916667 (1031/1200)、micro_recall_at_5=0.85 (exact 17/20)，其 micro_denominators 明确 sum_relevant_total=60 / sum_hits_in_top5=51。我方独立端到端实跑（live 服务，隔离输出）再次复现：被测 aggregate 仍发布 micro=0.8591666666666666，而真值仍为 0.85。最小复现（1 题 recall 0.5/10 相关 5 命中 + 1 题 recall 1.0/1 相关 1 命中）：被测 micro=0.75，真 micro=6/11≈0.5455。
- **根因**: aggregate() 只读取 q['recall_at_k'] 与 q['mrr']，从不读取每题已存在的 q['relevant_count'] / q['relevant_hit']（源码中 'relevant_count'/'relevant_hit' 在 aggregate() 内零引用），结构上无法计算真 micro。
- **测试盲区**: tests/m4/test_g4_eval_metrics.py 对字符串 'micro_recall_at5' 断言次数为 0；其 test_macro_micro_and_language_groups 仅断言 macro 与 by_language.macro_*，且夹具 _q() 根本不携带 relevant_count/relevant_hit。141/141 全绿因此无法拦截该缺陷。
- **对结论的影响**: 不影响『是否达 0.80 阈值』这一结论：macro 0.8592 与真 micro 0.85 均 ≥ 0.80；也不影响任何 G4 门禁。但 G4 硬门禁报告对外发布了一个字段名声明『micro』而数值不满足该定义的指标（且同值重复计入两种平均，制造互为印证的假象），属事实性发布错误，必须修正后才可作为门禁依据放行。
- **必须动作**:
  1. 修正 evaluation/m4/g4_eval_runner.py:173：micro 改为 Σhits/Σrelevant（用每题已存在的 relevant_hit 与 relevant_count 求和），与 macro 明确定义区分并在源码注释写清口径。
  2. 同步修正输出：aggregate.micro_recall_at5 应为 0.85；建议同时发布 per-language micro（本审批独立算得 zh=24/30=0.8、pt=27/30=0.9），并在 JSON/MD 中给出 micro 的分母（Σhits=51 / Σrelevant=60）以便读者自核。
  3. 修正 MD 渲染（g4_eval_runner.py:299 印出的『micro Recall@5=…』）与 docs/implementation/M4-06/m4_06_eval_report.md 同源行。
  4. 补测试：新增断言在 macro≠micro 的夹具下 micro 等于 Σhits/Σrelevant（当前夹具必须携带 relevant_count/relevant_hit），并对真实 20 题断言 micro=0.85。
  5. 在执行报告如实记录该缺陷与修正（保留退修历史），并说明召回结论（macro/真 micro 均超 0.80 参考阈值）未因此改变。
  6. 重跑评测并重新提交执行报告；本轮原件已由 root 完整备份于 runtime/M4-06_review1_snapshot/manifest.json，返修不得丢失原件。
- **影响面**: 仅 evaluation/m4/g4_eval_runner.py 的 aggregate() 及其产出工件与相关测试；不得因此重跑 D6 ETL、重载 activeB、改 release pointer、重建 KB 或全仓回归。

### B-02 — 检索计数口径未区分三个不同量（20 / 21 / 22）

- **severity**: blocking（低；不影响任何门禁结论与召回结论）
- **位置**: evaluation/m4/g4_eval_runner.py:246；产出 docs/implementation/M4-06/m4_06_eval_report.json 的 retrieval_requests.client_requests 与 MD 的『client 检索请求=22』
- **问题**: client_requests = sum(len(r['queries']) for r in pair_results) + 2 是硬编码派生常数：20 语义检索 + 2 个探针调用。其中空候选探针经 request_sent=false 证实**未发送任何请求**（本地短路），故该字段实际混装了三个互不相等的量：语义检索实际发送 20 次、含噪声探针的实际 HTTP 发送 21 次、客户端方法调用 22 次。字段名『client_requests』在『已发送的请求』这一最自然读法下与真值（21）不符，且报告未声明 22 含有一次未发送的短路调用；该计数也不随探针代码变化而自动跟踪（写死 +2）。
- **独立证据**: 独立核对评测三段：20 题 request_sent 全 true；probes.empty_candidates.request_sent=false 且短路文案『本地短路，不发送请求』；probes.noise_key_injection 存在（另一次调用）。据此实际 HTTP 发送 = 20 + 1 = 21；runner 源码 246 行确认为 `+ 2` 硬编码；我方独立实跑复现同一 22 值。
- **公允界定**: 本审批不指其『编造未观测次数』：报告的 note 正确区分了客户端请求数与服务端 embedding 实际调用次数（后者全程未观测且如实写明），probes 段亦如实披露 request_sent=false。缺陷在于口径命名与计数来源不精确，而非数字被凭空捏造。
- **必须动作**:
  1. 把三个量分列并各自命名：client_search_method_calls=22（含 2 次探针调用）、http_requests_sent=21（由观测到的 request_sent 标志汇总：20 语义 + 1 噪声探针）、server_embedding_calls=null（未独立观测，不得填实测数）。
  2. 改为按观测 request_sent 标志推导，不再写死 +2（探针数量变化时计数自动跟踪）。
  3. 生成 LLM 次数：现为硬编码字面量 {"attempts":0,"successes":0}（runner 244-245 行）。对本 runner 结构上确无 LLM 调用路径，但按 runtime/M4-01_llm_readonly_audit.json 的 calls_caveat（『成功才计数的 0 不是无尝试的证明』），应改标为结构性断言（如 llm_usage: 'not_invoked_by_design'），不得表述为实测计数。
  4. MD 与 JSON 同步；不得把未观测的服务端 embedding 次数写成实测。
- **影响面**: 仅 g4_eval_runner.py 的报告构造段与其产出工件；与 B-01 同一轮返修一并完成，零额外重跑成本；同样不得触发无关 ETL/全仓。

## 3. Non-blocking findings

### NB-01 — runner 源码残留死代码

- **问题**: evaluation/m4/g4_eval_runner.py:311 存在 `md.append if False else None`（渲染 MD 表格循环内的无操作残留）。因条件为 False 故不抛错、不影响产出，但属交付源码中的明显残留。
- **为何非阻断**: 运行时无副作用（`md` 从未定义亦不会求值），产出字节与全部门禁结论不受影响；纯代码整洁度问题。
- **建议**: 在同一轮返修中删除该行即可，不需单独返修轮次。

### NB-02 — 发布完整性：缺少语言组 micro

- **问题**: aggregate 只发布 by_language 的 macro，未发布语言组 micro（zh 24/30=0.8、pt 27/30=0.9，本审批独立算得）。读者无法在报告内自查各语言组的真 micro。
- **为何非阻断**: macro 分组已正确发布并经独立复算；属完整性增强，不改变任何已发布数值。
- **建议**: 与 B-01 同轮补充 by_language 的 micro 与分母。

### NB-03 — MRR=1.0 的天花板效应未显式披露

- **问题**: 20/20 题 first_relevant_rank 均为 1（独立复算确认），故 macro MRR 恰为 1.0。该值真实，但在 10-pair 小规模 silver 集上属天花板效应，易被过度解读。
- **为何非阻断**: 数值真实可复算，报告亦已披露 zh/pt 差异未做显著性检验（残余风险）。属呈现层补充。
- **建议**: 在 limitations 中补一句『本冻结集所有查询首个相关位次均为 1，MRR=1.0 含天花板效应，不宜外推』。

### NB-04 — 部分门禁标志为常量而非计算值

- **问题**: g4_eval_runner.py 中 candidate_frozen_match（142 行）、version_checks_pass（228 行）、snapshot_consistent（230 行）为字面量 True，非计算所得。
- **为何非阻断**: 三者均有真实 fail-closed 前置断言支撑并已独立核证：候选集不等即抛 EVAL_CANDIDATE_UNIVERSE_MISMATCH（72-81 行）、版本不等即抛 EVAL_INDEX_VERSION_MISMATCH/EVAL_CORPUS_VERSION_MISMATCH（196-203 行）、快照不等即由 _require_same_snapshots 抛出（221 行）；常量在其之前可达即等价于已通过。故门禁为真，未被伪造成 pass。
- **建议**: （可选）改为由断言结果回填，使门禁字段本身成为可观测量而非常量表述。

## 4. Checks（独立复算 / 实跑 / 逐件实算）

| id | 检查项 | 结果 |
|---|---|---|
| CHK-01 | 审批者身份按 root 保存的实际 dispatch 收据记录（job/session/tier/model/provider 不猜） | **PASS** |
| CHK-02 | 绑定 root 指定的当前执行报告版本（实算 SHA256） | **PASS** |
| CHK-03 | 冻结评测集字节未被改动，且与 root 采纳收据绑定 | **PASS** |
| CHK-04 | expected 独立性：不得依据被测检索返回改 expected / 删难例 / 模板生成答案 | **PASS** |
| CHK-05 | 中葡双语组齐备且同 pair 共享 relevant 集 | **PASS** |
| CHK-06 | 空候选 / 错版 / 过滤噪声三类负例齐备 | **PASS** |
| CHK-07 | 按实际 citation_keys 对冻结 relevant 独立复算全部 20 题的 relevant_count/relevant_hit/Recall@5/首个相关位次/MRR | **PASS** |
| CHK-08 | macro Recall@5 正确（两套独立实现互证） | **PASS** |
| CHK-09 | micro Recall@5 是否为真 micro | **FAIL** |
| CHK-10 | macro MRR 正确性 | **PASS** |
| CHK-11 | 中葡分组定义与覆盖率分列 | **PASS** |
| CHK-12 | 所有返回均在 SQL 候选内（G4 硬门禁） | **PASS** |
| CHK-13 | review_key/order/source/doc/chunk 映射及内容 hash 100% 可追溯 | **PASS** |
| CHK-14 | text/corpus/index/d6 版本校验 | **PASS** |
| CHK-15 | 重复 key / fanout / 未知 chunk / 切换 / ABA 的 fail-closed | **PASS** |
| CHK-16 | SQL 全量数字与独立源对照 | **PASS** |
| CHK-17 | 独立端到端实跑评测（真实服务，非复述生产者） | **PASS** |
| CHK-18 | D01-D07 保护基线 64 条目 / 62 路径零漂移 | **PASS** |
| CHK-19 | DW-REP-SCORE-001 仍为基础存储待新仓版本；M4 绕过而非『修仓』 | **PASS** |
| CHK-20 | 历史升级链：M4-03 原字节归档 alias 真实存在、B01 已关闭且不被重开 | **PASS** |
| CHK-21 | M4-02 协调台账后续合法变更不被误判为执行物漂移 | **PASS** |
| CHK-22 | root 对本轮 06 报告/runner/tests 的原字节备份完整可用 | **PASS** |
| CHK-23 | 正式 runner 未导入第二实现，独立性未丢失 | **PASS** |
| CHK-24 | 测试套件复现 | **PASS** |
| CHK-25 | secret 0 泄露（自做独立扫描，不只信生产者扫描） | **PASS** |
| CHK-26 | 暴露声明诚实性：不得冒称从未见过 heldout / 全 20 题首次调用 | **PASS** |
| CHK-27 | 设计目标口径：0.80 是设计阈值而非实测；不得以设计阈值代实测 | **PASS** |
| CHK-28 | 检索计数定义（客户端请求数 / 服务端 embedding 实际调用 / 生成 LLM 调用 三者分列） | **FAIL** |
| CHK-29 | 失败类型与零候选对统计 | **PASS** |
| CHK-30 | 延迟重算 | **PASS** |
| CHK-31 | 索引幂等 / 恢复 / 回退范围及旧 KB 不变 | **PASS** |
| CHK-32 | M16 新增使原件覆盖 8/20（程序级台账）不被 M4-06 改写 | **PASS** |

### 检查明细

#### CHK-01 — 审批者身份按 root 保存的实际 dispatch 收据记录（job/session/tier/model/provider 不猜） → PASS

- **方法**: 只读 docs/implementation/runtime/M4-06_flash_review_dispatch.json（root 写入的收据），不推断。
- **证据**: 收据实读：id=hub-6-mx94g6wt，sessionId=session-e9d31b54-8f9f-47d0-bab7-a80072f81dca，tier=flash，model=MiniMax-M3.1-Flash，provider=yijing，status=running，startedAt=2026-12-04T15:11:36.701Z。与执行者起源收据 M4-03_pro_dispatch.json 的 session-da2c37a1… 不同会话。

#### CHK-02 — 绑定 root 指定的当前执行报告版本（实算 SHA256） → PASS

- **方法**: 对本机实际文件重算 SHA256 并与 root 指定值逐字比对；同时读 JSON report_version。
- **证据**: 实算 docs/implementation/M4-06/execution_report.json = 869364c49d2151dfe9b38752ef60e083e22b1d3497d811923cf8ffcc2752f6d1 / 12756 bytes，与 root 指定值逐字一致；JSON report_version=1。该值已平铺写入 fingerprints（路径键）。

#### CHK-03 — 冻结评测集字节未被改动，且与 root 采纳收据绑定 → PASS

- **方法**: 实算 cases.json SHA256，与 adoption.cases_sha256 与执行报告 pinned_byte_identity.cases_sha256 三方比对。
- **证据**: 实算 f3d58527509e9ac67c54262d339267be8073e01a1ffd8c21df477690405439a8 / 37649 bytes；adoption.cases_sha256 同值；执行报告 pinned_byte_identity.cases_sha256 同值。cases.json 现状 label_source=agent_assisted、human_confirmed=false、status=awaiting_final_corpus_gate（字段如实标注，非人工金标）。

#### CHK-04 — expected 独立性：不得依据被测检索返回改 expected / 删难例 / 模板生成答案 → PASS

- **方法**: （a）比对冻结时间线：cases.json created_at 13:23:27 → root adoption attested 05:27:46（前一阶段）→ 06 评测实跑 15:04:46/15:05:48；（b）确认 runner 载入时对 cases_sha256 做 fail-closed 校验且从不写 cases；（c）确认冻结集 10 pair 全部出现在评测中、无 pair 被剔除，relevant_count 与冻结 relevant_keys 逐 pair 全等；（d）确认标签判定为 0/1 显式逐条 judgments（含 reason/evidence）而非由返回生成。
- **证据**: (a) cases.json mtime 13:23:27、adoption attested_at_utc=2026-12-04T05:27:46Z、评测 generated_at=2026-12-04T15:04:46Z，冻结严格早于任何一次检索；(b) g4_eval_runner.py:52-55 对 cases 哈希不符抛 ADOPTION_CASES_DRIFT，全文无写 cases 的代码路径；(c) 评测 pairs=10 与冻结 cases=10 全等，独立复算 10 pair 的 relevant_count = 2,3,2,5,2,3,5,4,3,1 与冻结 relevant_keys 长度逐项相同，judgments 中 relevant==1 子集与 relevant_keys 集合全等（runner _judged_relevant 亦 fail-closed 校验，见 g4_eval_runner.py:86-91）；(d) cases.json 每条 judgment 带 reason 与 evidence（含 PT 原文片段），非模板填充。本审批者独立复算全程只读 labels，未改 labels。

#### CHK-05 — 中葡双语组齐备且同 pair 共享 relevant 集 → PASS

- **方法**: 独立遍历冻结 cases + 评测 pairs，检查每 pair 是否 zh/pt 双语齐、两种语言 relevant 集是否全等。
- **证据**: 独立复算：10/10 pair 均为 {pt,zh}，双语 relevant_keys 逐 pair 全等（bilingual_pairs_share_relevant 成立），无缺语言、无单语独享集。评测按语言分组发布 zh 10 / pt 10。

#### CHK-06 — 空候选 / 错版 / 过滤噪声三类负例齐备 → PASS

- **方法**: 读 runner 负例探针段与评测 probes 段；核对空候选探针用的是真实零 cohort 而非虚构空集。
- **证据**: (a) 空候选：spec= purchase_ym 2016-11 ∧ late ∧ bad，probe_empty.request_sent=false，短路文案『候选为空或候选均未索引——本地短路，不发送请求』；2016-11 为真实零 delivered 月（独立 oracle C05_month_2016_11_real_zero: orders=0，非虚构样本）；(b) 错版：g4_eval_runner.py:196-203 对 index_version/corpus_version 不等抛 EVAL_INDEX_VERSION_MISMATCH / EVAL_CORPUS_VERSION_MISMATCH，另有 D6 pointer/gate 快照前后全等校验（_require_same_snapshots 失败即抛）；(c) 过滤噪声：noise_keys 注入 rk_noise_not_in_corpus_000000，noise_probe_all_returned_in_sql_candidates=true，评测 JSON 与 MD 均披露该探针。

#### CHK-07 — 按实际 citation_keys 对冻结 relevant 独立复算全部 20 题的 relevant_count/relevant_hit/Recall@5/首个相关位次/MRR → PASS

- **方法**: 本审批自写独立实现（Temp/m4_06_flash_review/scorer/independent_scorer.py，Fraction 精确有理数，不 import 被测 runner、不 import root oracle、不调检索、不改 labels），逐题取评测报告 citation_keys 与冻结 relevant_keys 求交。
- **证据**: 20/20 题的五项字段（relevant_count、relevant_hit、recall_at_k、first_relevant_rank、mrr）与评测报告逐题全等，mismatches=0；另独立校验：citation_keys 无重复、100% 落在冻结候选面（越界 0）、判定 relevant=1 子集与 relevant_keys 全等；每 pair 双语 relevant 共享一致。

#### CHK-08 — macro Recall@5 正确（两套独立实现互证） → PASS

- **方法**: 实现 A = 本审批自写 Fraction 复算；实现 B = root 独立辅助第二实现 Temp/m4_06_scoring_oracle/scoring_checker.py（输入契约转换后调用），二者互不依赖。
- **证据**: A: macro = 1031/1200 = 0.8591666666666666；B: macro_recall_at_5 = 0.85916667 (exact 1031/1200)。与评测发布值 0.8591666666666666 一致。

#### CHK-09 — micro Recall@5 是否为真 micro → FAIL

- **方法**: 以冻结 relevant 与实际 citation_keys 独立重算 Σhits/Σrelevant，与被测 aggregate() 产出比对。
- **证据**: 独立实算 Σhits=51、Σrelevant=60 → 真 micro = 51/60 = 0.85（两套实现一致：自写实现 0.85；第二实现 exact 17/20 = 0.85）。被测评测发布 aggregate.micro_recall_at5 = 0.8591666666666666（= macro），且被测 runner 在我方独立实跑中同样复现该错误值。发布值与字段名所声明的定义不符。→ 见 blocking_findings B-01。

#### CHK-10 — macro MRR 正确性 → PASS

- **方法**: 独立复算每题首个相关位次倒数并取宏平均（Fraction）。
- **证据**: 20/20 题 first_relevant_rank=1（独立复算与报告一致）→ macro MRR = 1，与发布值 1.0 一致。

#### CHK-11 — 中葡分组定义与覆盖率分列 → PASS

- **方法**: 独立按语言分组复算宏平均并核对 coverage 口径。
- **证据**: zh macro = 61/75 = 0.8133333333333334（发布 0.8133333333333332，差 <1e-15，浮点表示差）；pt macro = 181/200 = 0.905（发布 0.905，一致）。独立另算语言内 micro：zh 24/30 = 0.8、pt 27/30 = 0.9（评测未发布，见 NB-02）。coverage 字段逐题给出 candidates / candidates_indexed / coverage_ratio 与口径句『已索引候选范围 TopK（非全库 TopK 相交）』，未冒称全库召回。

#### CHK-12 — 所有返回均在 SQL 候选内（G4 硬门禁） → PASS

- **方法**: 独立比对评测每题 citation_keys 与冻结 candidate_keys 集合；同时确认 runner 的候选一致性是 fail-closed 实断言而非常量。
- **证据**: 独立复算：100 个 citation（20 题×5）全部落在对应 pair 冻结 candidate_keys 内，越界 0、无重复。runner 侧 sql_candidates_for（g4_eval_runner.py:72-81）在 set(keys)≠set(frozen) 时抛 EVAL_CANDIDATE_UNIVERSE_MISMATCH，属真实断言（故 candidate_frozen_match 常量 True 有前置断言支撑，见 NB-04）。

#### CHK-13 — review_key/order/source/doc/chunk 映射及内容 hash 100% 可追溯 → PASS

- **方法**: 读 _audit_citation（services/logistics_review_analysis.py:206-237）逐条 fail-closed 分支；并以独立实跑验证全部 20 题零 gate_fail。
- **证据**: 审计含 7 条 fail-closed：CITATION_KEY_NOT_IN_CORPUS、CITATION_KEY_NOT_IN_MAPPING、CITATION_FIELD_MISMATCH（order_id + raw_review_score 与语料一致）、CITATION_MAPPING_MISMATCH（doc_id + chunk_id 与映射一致）、CITATION_DATASET_MISMATCH、CITATION_OUTSIDE_CANDIDATES、CITATION_TEXT_SHA_MISMATCH（sha256(sanitized_text) 与记录 body_sha 一致）。我方独立实跑 20 题 gate_fail 全为 null，且 citation_keys 与发布报告逐字节相同 → 核心引用 100% 实际有效（非伪造成绩）。

#### CHK-14 — text/corpus/index/d6 版本校验 → PASS

- **方法**: 读 runner 版本校验段与评测 provenance / snapshot_consistency；与当前 pointer 上下文比对（pointer 不作指纹）。
- **证据**: runner 校验 mapping.index_version / corpus_version 对 index_pointer 相等，不等即抛（g4_eval_runner.py:196-203）；评测 provenance 与 snapshot_consistency 起止全等（d6 active_data_version b1bc516f…、corpus 9b660bc6…、index b80e9cc0…、binding 57ab2c07…、d6 pointer/gate sha 前后一致）。上下文实读当前 pointer：index_version=b80e9cc017a539b45734acf30163d13e4d8b812d4ec2e9da2fdb76eda8341cbe、corpus_version=9b660bc6b0aaac22e0c532d2acc8e2077842c4d235c8469fa204d35e43f90b9f、binding_sha256=57ab2c07305f604a5bc7bfdbe92cdaef7a7423e898e32353b0b1c3b1158d3b73、d6=b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37 —— 与评测 provenance 逐项一致。

#### CHK-15 — 重复 key / fanout / 未知 chunk / 切换 / ABA 的 fail-closed → PASS

- **方法**: 在服务与发布代码中定位实际拒绝分支与对应测试。
- **证据**: 重复 key：review_index.py:215 raise CorpusRefused('MAPPING_FANOUT','index_ready 行存在重复 review_key')；doc_id 复用：review_retrieval.py:138 raise CorpusRefused('MAPPING_FANOUT', 'doc_id 复用')；切换：m4_release.py:330 状态机限定 idle/switching/released/rolled_back/failed，test_retrieval_release.py:69 test_gate_closed_refused / :75 test_switching_refused；ABA：m4_release.py:19 与 m4_corpus_load.py:12『发布序号单调永不复用；回滚/恢复以新 seq 发布（ABA 防线）』，:113 test_seq_monotonic_index；未知 chunk / 传输未知结局：m4_ragflow_transport.py:142,152 raise {method}_UNKNOWN_OUTCOME（变更型不自动重试）；产物绑定过期：logistics_review_analysis.py:375 ARTIFACT_BINDING_STALE。

#### CHK-16 — SQL 全量数字与独立源对照 → PASS

- **方法**: 以评测 numeric_crosschecks.got 的 10 个数字，对照 docs/implementation/runtime/M4_independent_oracles/oracles.json（raw-CSV 独立预计算，未连 Doris、未用生产者结果造 expected）的对应 case 值。
- **证据**: 逐项一致：m16_global_bad 14494=C01 bad_1_2_orders 14494；m16_global_rated 98673=C01 rated 98673；m15_orders_with_representative 98673=C12 m15 98673（=approved_d04 98673）；m15_avg_4dp 4.0864=C12；m13_delivered_total 96478=C02 orders 96478；m13_base 96470=C03 eligible 96470（=C11 approved_d04 base_orders）；m13_late 6534=C03/C11；m13_missing_estimated 0、m13_missing_delivered 8、m13_time_anomaly 0 = C03 exclusions。口径隔离正确：用的是 canonical D04 代表评分（14494），非 DW-REP-SCORE-001 的 MAX 存储值（14437）。

#### CHK-17 — 独立端到端实跑评测（真实服务，非复述生产者） → PASS

- **方法**: 以隔离输出目录 Temp/m4_06_flash_review/independent_rerun 重跑 evaluation/m4/g4_eval_runner.py --out <isolated>（live Doris + live 检索服务），不覆写任何已冻结工件；随后与发布报告逐题比对。
- **证据**: 实跑成功（未发生服务不可用）：exit 正常，8 项 G4 门禁全部 true，macro_recall_at5=0.8591666666666666、macro_mrr=1.0、zh=0.8133333333333332、pt=0.905 —— 与发布值逐项一致；20/20 题 citation_keys 与发布报告逐字节相同（检索在该冻结集上确定性可复现，成绩非伪造）；独立复算该次实跑输出：macro=1031/1200、真 micro=51/60=0.85，被测 aggregate 仍发布 micro=0.8591666666666666（缺陷在全新一轮中同样复现）。

#### CHK-18 — D01-D07 保护基线 64 条目 / 62 路径零漂移 → PASS

- **方法**: 对 runtime/M4_pre_dispatch_protected_hashes.json 的 files + D06_fingerprints + D07_fingerprints 全部条目逐件重算 SHA256。
- **证据**: 独立实算：条目 64、去重后路径 62（d07_schema_registry.json 与 d07_metrics_registry.json 在 files 与 D07_fingerprints 两处各计一次），匹配 64、漂移 0、缺失 0。D7 原权限/必要 CLI 载体（sql_guard.py、doris_client.py、monthly_analysis.py、d07_install_category_view.py、monthly_query.py、d07_*_registry.json、d07_ads_view_install.json 等）均在基线内且未变。

#### CHK-19 — DW-REP-SCORE-001 仍为基础存储待新仓版本；M4 绕过而非『修仓』 → PASS

- **方法**: 读 runtime/M4_warehouse_field_exceptions.json 与评测数字口径。
- **证据**: DW-REP-SCORE-001 status=independently_confirmed_by_M4-02_review-1；required_future_fix 明确『Correct warehouse transform storage in a new approved warehouse DataVersion and compatibility publication; do not mutate activeB/frozen source during M4』——仍待新仓版本。当前 M4 口径为从 dwd_fact_review 重算 canonical（评测用 14494 而非存储 MAX 14437，见 CHK-16），属绕过；M4-06 执行报告未声称已修仓，边界声明如实。

#### CHK-20 — 历史升级链：M4-03 原字节归档 alias 真实存在、B01 已关闭且不被重开 → PASS

- **方法**: 实算归档 alias 与当前路径哈希，并与 root 注解及 M4-04-review-2 的绑定比对。
- **证据**: 归档 docs/implementation/runtime/M4_03_exact_reconstruction/m4_corpus_verify.original_sha_bytes.json 实算 7c9c74e480ac70ea0305ee8c544012d99543cb46b817143206cb9d3460de71db / 2113 bytes，与 M4-03_post_gate_artifact_annotation.json 的 historical_original_bytes.sha256 与 bytes 一致；reconstruction_report.json 实算 92616b9d5f5dc30983a6262a2e7032a0a873eabc9418c6a8c4d289c8c5545f93，与注解一致；当前路径 docs/implementation/M4-03/m4_corpus_verify.json 实算 c0c60a19254a0a49f49e0794ece956fb9459453a25c023d2f814114e53e6b392，与注解 current_sha256 一致。M4-04_review_2.json 已显式绑定该归档 alias（superseded_archive_path/sha256、current_authoritative_sha256），B01 已由 04-review2/3 独立关闭 —— 本审批据此不重开该已关闭问题，亦不泛称全部历史路径 SHA 未变。

#### CHK-21 — M4-02 协调台账后续合法变更不被误判为执行物漂移 → PASS

- **方法**: 读 runtime/M4-02_post_gate_coordination_annotation.json 并据此调整指纹策略。
- **证据**: 注解记录 M4-02-review-2 曾误绑定可变 root 协调 ledger（runtime/m4_status.json），root 放行与 03 派发必然更新之，属非执行物漂移。据此本审批未把 m4_status.json / leader_continuation.json / HANDOFF.md / 当前 pointer 写入 fingerprints，仅作上下文读取。

#### CHK-22 — root 对本轮 06 报告/runner/tests 的原字节备份完整可用 → PASS

- **方法**: 对 runtime/M4-06_review1_snapshot/manifest.json 的 11 条目，逐一比对『现场文件』与『归档副本』与 manifest 声明三方。
- **证据**: 11/11 条目：live==archive==manifest sha256，bytes 全部相符，mismatches=0；manifest.json 自身 sha256=cff0e77ad097d7673d9c7e0750537c3753543568ffd0137f2f12acb0dbff0bd4。返修不丢原件的条件成立。

#### CHK-23 — 正式 runner 未导入第二实现，独立性未丢失 → PASS

- **方法**: 在被测 runner 与 evaluation/、tests/ 全部源文件中检索 scoring_checker / m4_06_scoring_oracle 引用。
- **证据**: g4_eval_runner.py 中 0 处引用；evaluation/** 与 tests/** 全树 0 处引用。runner 的期望值来自冻结 cases.json，非第二实现。root oracle 的 16/16 仅为其自身纯数学 fixture 自检，未被当作 06 性能成绩；本审批亦仅将其用作交叉验证之一，主依据为自写实现 A 与实际 citation_keys。

#### CHK-24 — 测试套件复现 → PASS

- **方法**: 独立运行 tests/m4 全套。
- **证据**: 实跑：Ran 141 tests in 14.375s — OK（141/141），与执行报告『141/141 OK』一致。注意：该套件并未断言 micro_recall_at5（见 B-01），故其全绿不能作为指标定义正确性的证据。

#### CHK-25 — secret 0 泄露（自做独立扫描，不只信生产者扫描） → PASS

- **方法**: 从仓库实际 .env 类文件收集 13 个真实私密值（仅内存用于匹配，不打印不落盘），叠加 4 条形态正则（sk-*、ragflow-*、Bearer *、password/secret/token/api_key/sessionid 键值形态），扫描 M4-06 发布目录全部文件 + runner + 相关测试。
- **证据**: 目标 9 件、真实值 13 个、形态正则 4 条 → findings=0。另核评测报告正文不含语料原文（text_pt 字段不存在），与执行报告『PT 引文仅入业务/评测报告 JSON』的声明不冲突——本评测报告仅含 review_key/order 级别可追溯字段。

#### CHK-26 — 暴露声明诚实性：不得冒称从未见过 heldout / 全 20 题首次调用 → PASS

- **方法**: 核对评测报告 exposure_note、执行报告 exposure_honesty，并与 M4-05 实跑事实对照。
- **证据**: 评测 exposure_note：『05 联调已运行全部 10 个中文 query（top8）；本基准为冻结代理辅助回归基准/中葡对照（20 query 全轮实跑），非首次 heldout 盲测；expected 自检索前冻结未改，与此不矛盾』；执行报告 exposure_honesty 同口径。事实核对：M4-05 报告 P1.evidence_search 确有 request_sent=true / returned=8（top8）的实跑证据 —— 05 确实跑过全部 10 个中文 query，故本轮只能称冻结代理辅助回归/中葡对照，披露准确，未越权宣称。

#### CHK-27 — 设计目标口径：0.80 是设计阈值而非实测；不得以设计阈值代实测 → PASS

- **方法**: 读 runner 常量与断言测试、评测 target_status 与 MD 表述。
- **证据**: runner RECALL_DESIGN_TARGET=0.80 且源码注释『V1 设计目标（非既有实测）』；test_target_is_design_not_measured_claim 断言源码含『设计目标/非人工金标/heldout』字样；评测 target_status=『达到 V1 设计目标（≥0.80）——为该冻结集上的代理辅助成绩，设计目标非既有实测，不冒称人工金标 Recall 达标』，MD 同步写『这是设计目标而非既有实测』。实测值本身由 aggregate 实算给出（非阈值回填）。本审批补充界定：本轮只能说『代理辅助基准的 macro 0.8592 与真 micro 0.85 均高于 80% 参考阈值』，**不能**称 V1 第 1812 行基于人工标注的 80% 目标已完成（human_confirmed=false 已另行披露，但披露不改变目标未达成人工金标这一事实）。

#### CHK-28 — 检索计数定义（客户端请求数 / 服务端 embedding 实际调用 / 生成 LLM 调用 三者分列） → FAIL

- **方法**: 读评测 retrieval_requests / llm / probes 三段与 runner 生成逻辑，逐一还原计数口径。
- **证据**: 20 题语义检索 request_sent 全为 true；空候选探针 request_sent=false（本地短路，未发请求）；噪声探针另发 1 次。runner 的 client_requests = sum(len(r['queries'])) + 2 = 22，属硬编码派生常数（含一次未发出的短路调用），非按观测 request_sent 统计的实际发送数；实际 HTTP 发送可还原为 21 次（20 语义 + 1 噪声）。服务端 embedding 实际调用次数全程未独立观测（评测 note 已如实写『≠服务端 embedding 实际调用次数』）。→ 见 blocking_findings B-02。

#### CHK-29 — 失败类型与零候选对统计 → PASS

- **方法**: 独立统计评测 failure_types / zero_candidate_pairs 与各题 request_sent / gate_fail。
- **证据**: 独立统计：20 题 request_sent=true 计数 20、false 计数 0、gate_fail 非空计数 0；failure_types={} 与 zero_candidate_pairs=[] 与之一致（空候选探针为 pair 之外的独立探针，不应计入 zero_candidate_pairs——runner aggregate 已按『已发请求即非零候选』语义修正，见执行报告『首跑 1F → 修 runner aggregate 语义』的返修记录）。无失败被静默计为满分。

#### CHK-30 — 延迟重算 → PASS

- **方法**: 独立统计发布报告与独立实跑两轮的每题 e2e_ms。
- **证据**: 发布报告 20 题 e2e_ms：min 221.8 / p50 269.1 / max 749.8 / mean 284.6 / 合计 5691.5ms；我方独立实跑：min 224.4 / p50 266.7 / max 811.3 / mean 287.1 / 合计 5741.2ms。两轮分布一致，量级与报告 latency_ms.retrieve 一致（同量级、无异常离群），延迟口径真实未被编造。

#### CHK-31 — 索引幂等 / 恢复 / 回退范围及旧 KB 不变 → PASS

- **方法**: 读发布与回退代码路径、相关测试，并核 M4 release 指针与 D07 KB 漂移。
- **证据**: 幂等/恢复/回退：m4_corpus_load.py 描述『①…②…③旧快照完整备份 backups/<seq>/（带版本/checksum，不可变）→④journal=switching（读者拒）』，回滚/恢复以新 seq 发布（ABA 防线）；test_retrieval_release.py:113 test_seq_monotonic_index 覆盖序号单调。旧 KB 不变：knowledge/generated 下 commerce_metrics_v1 / d07 均在保护基线内且 64/64 未漂移（CHK-18）；本轮仅新增/更新 knowledge/generated/m4/release（M4 自有范围，指针仅上下文读取未作指纹）。索引幂等/恢复/回退的完整实现归属 M4-04 范围（M4-04-review-3 pass，已独立关闭），本阶段不重开。

#### CHK-32 — M16 新增使原件覆盖 8/20（程序级台账）不被 M4-06 改写 → PASS

- **方法**: 上下文读取 runtime/leader_continuation.json（root 协调台账，刻意不作指纹），核对 M4-06 是否声称了超出自身范围的覆盖度。
- **证据**: 8/20 属 root 协调台账中的程序级覆盖度记录（含『remaining 12』），与 9 metricIDs / D04 基线均未被 M4-06 改写：d07_metrics_registry.json、d07_schema_registry.json 与 D04 相关工件均在保护基线内且逐字节未变（CHK-18）；M4-06 执行报告 boundaries_not_executed 如实声明未称完整 M3/M5/API/UI/人工金标。本阶段不扩大交付范围、不代 root 记录最终门禁。

## 5. 未验证 / 不在范围（如实留白）

- 未对 Doris 实库逐条复算 M4-06 的 10 个数字：CHK-16 的对照对象是仓库内既有的独立源 oracle（raw-CSV 预计算、18 case、未连 Doris），本审批核的是『评测发布值 vs 独立源预期值』这一对照本身成立；未独立重跑 SQL 模板逐条取数（与 CHK-16 声明的口径一致）。
- 服务端 embedding 实际调用次数未独立观测（评测报告亦如实声明），本审批不作任何实测断言。
- ANN 近似可能带来跨窗口波动：两轮（发布轮与本审批实跑轮）citation_keys 完全一致，提示本冻结集上当前窗口稳定，但不构成对任意未来窗口的保证。
- M4-05 及更早阶段的最终交付不在本次范围；M4-04/M4-05 的 pass 仅作为前置条件引用（M4-04-review-3 pass、M4-05-review-2 pass），未重开其已关闭结论（含 B01）。
- 8/20 程序级覆盖度台账、9 metricIDs、D04 基线属 root 协调层与前序阶段；本审批仅核其未被 M4-06 改写（保护基线 64/64 未漂移），不代 root 记录最终门禁。
- 完整 M3/M5/API/UI/人工金标未实施：按 M4-06 执行报告 boundaries_not_executed 如实留作待办，本审批不声称其已完成，亦不将其列入本阶段阻断。
- V1 第 1812 行基于人工标注的 Recall@5≥80% 目标本轮**未**完成：本轮只能称『冻结代理辅助 silver 基准上 macro 0.8592、真 micro 0.85 均高于 80% 参考阈值』，human_confirmed=false。
- 本审批未做任何写入性修改到执行物/代码/数据/服务/权限/KB/global；仅新增 docs/implementation/reviews/M4-06_review.json 与 .md，以及隔离 Temp/m4_06_flash_review/ 下的自建复算与实跑证据。

## 6. 治理结转

- G4 最终门禁由 root 记录；本审批不代 root 放行，也不自开后续阶段/后续任务。
- 返修范围限于 B-01/B-02 定点修改 + NB-01 同轮清理；不得因非阻断文案残留重跑无关 ETL、全仓回归、重载 activeB、改 release pointer 或重建 KB。
- 本轮原件（06 报告/runner/tests）已由 root 完整备份于 runtime/M4-06_review1_snapshot/manifest.json（11/11 三方全等已核），返修不得丢失原件，须保留退修历史。
- 根指纹继续只绑不可变执行/来源/验证工件；继续不绑 m4_status.json / leader_continuation.json / HANDOFF.md / 当前 pointer。
- M4-03 归档 alias（7c9c74e4…/2113 bytes）已闭档，不重开；M4-02 协调台账合法变更按 root 注解处理，不记为执行物漂移。

## 7. 本审批自建证据（隔离 Temp；不纳入 fingerprints）

- `Temp/m4_06_flash_review/scorer/independent_scorer.py` — sha256 `f5b4c22c169c896bfb445f9d8e5bc2890a0f49cb106fd97b440127b6b5a55c52`
- `Temp/m4_06_flash_review/scorer/independent_scores.json` — sha256 `0ac65b8891433a8a7dc148f50f2160e67d77cf0318fc7d035146d06a513dd77c`
- `Temp/m4_06_flash_review/scorer/oracle_cross_check.py` — sha256 `097d57c3831ac0be861d60d610afab8fa5a691376aa21802fdcb127a31049336`
- `Temp/m4_06_flash_review/scorer/oracle_second_impl_scores.json` — sha256 `109023cf57d11fde53527a194c0df1a2ac05bbcfb8e942b832dde9c9aa8c94b9`
- `Temp/m4_06_flash_review/scorer/compare_rerun.py` — sha256 `7edb670b3662397de57400baf636c117740489a2692312b853e58e83db3334c9`
- `Temp/m4_06_flash_review/scorer/demo_defect.py` — sha256 `420cd31b6a74092a63cf078265a38a2602757029ac104cf8b623bb8e47524a47`
- `Temp/m4_06_flash_review/scorer/check_protected.py` — sha256 `da47fb2927903f77088b1f36be0e6f5bc3983d5557376738e26b173fb671b2ea`
- `Temp/m4_06_flash_review/scorer/check_baseline_paths.py` — sha256 `a928b720857d24bd7b1e5c7428d957b0129a3dbd1629af7abc406ca2a968d63d`
- `Temp/m4_06_flash_review/scorer/check_snapshot.py` — sha256 `5ecbc21bd724bb7be579a05750f8a0ebb3279518185e8a8028143c47d2e6f606`
- `Temp/m4_06_flash_review/scorer/secret_scan.py` — sha256 `83abb317887944e1f28f0e214ff66131c85d19c60149f95fa517d112111910f2`
- `Temp/m4_06_flash_review/independent_rerun/m4_06_eval_report.json` — sha256 `ab7eaa5173aae279c7246f611dbacb08c02012fc8ca4dacfadb4fb01ededf1a4`

## 8. Fingerprints（平铺：实际路径 → 实算 sha256）

> fingerprints 为平铺 {实际相对路径: 实算 sha256}，全部由本审批在本机对仓库内实际文件逐件重算（root 门禁可逐件读取复算）。刻意不绑定 root 放行/后续派发必然变化的协调台账与指针：m4_status.json、leader_continuation.json、HANDOFF.md、knowledge/generated/m4/release/*.json（当前 pointer）、以及我的 dispatch 收据本身（其 status/endedAt 会在会话结束时被写入）。这些仅在需要时作为上下文读取。

| 实际路径 | 实算 sha256 |
|---|---|
| `docs/implementation/M4-06/execution_report.json` | `869364c49d2151dfe9b38752ef60e083e22b1d3497d811923cf8ffcc2752f6d1` |
| `docs/implementation/M4-06/execution_report.md` | `1c1a9e23e4e8f1b8f1f5ed7209b4970dd720b53544a98474e2a186220b35b80e` |
| `docs/implementation/M4-06/m4_06_eval_report.json` | `6d2f5c5eb3bbf4859ecdc50b1adbbae000c1d0c58c7a15409d419020e17c92dd` |
| `docs/implementation/M4-06/m4_06_eval_report.md` | `a57f168c3509303d6a4f4724524d57f28472f0862bc1e6d8ccbe99f88aa1f5fb` |
| `docs/implementation/M4-06/publication_scan.json` | `7aa1ba5d08dbdd6a1d1611196bf50ddad648d5bbd3f1bb3889ac44c5988cf264` |
| `docs/implementation/M4-06/security_scan.json` | `f43ba1696ec8c0eb4f610c5f6662d293e3c1f491935554e759b3edc8bc361c26` |
| `docs/implementation/M4-06/tools/gen_report_v1.py` | `7b01992a808628e050e357ee61ec54d4c14d77ed097f52faf52240014f9bf87d` |
| `docs/implementation/reviews/M4-04_review.json` | `6892dd0d803e2023012edf314aa88094b8ae396f33de1ece3a02000304122a95` |
| `docs/implementation/reviews/M4-05_review.json` | `4eb3f24e9fd22ae80c007c98eb7e3b72eef7c659a53fbab93d6fdfaa722b04e5` |
| `docs/implementation/runtime/M4-02_post_gate_coordination_annotation.json` | `59e755b81ac539907d2255de0db4ee64b3a045295c96680030ee71075739d408` |
| `docs/implementation/runtime/M4-03_post_gate_artifact_annotation.json` | `aeb45271b3956fa5ec2ce47390ae4fb69243abf3e4fe4e2316dac3fb405cb3e2` |
| `docs/implementation/runtime/M4-06_review1_snapshot/manifest.json` | `cff0e77ad097d7673d9c7e0750537c3753543568ffd0137f2f12acb0dbff0bd4` |
| `docs/implementation/runtime/M4_03_exact_reconstruction/m4_corpus_verify.original_sha_bytes.json` | `7c9c74e480ac70ea0305ee8c544012d99543cb46b817143206cb9d3460de71db` |
| `docs/implementation/runtime/M4_03_exact_reconstruction/reconstruction_report.json` | `92616b9d5f5dc30983a6262a2e7032a0a873eabc9418c6a8c4d289c8c5545f93` |
| `docs/implementation/runtime/M4_06_scoring_oracle.json` | `dc9a09fb8fa7e4f26fbc1eb5b4d8ff81f9dd83626dbd3cdd8960672db3a6fc17` |
| `docs/implementation/runtime/M4_independent_oracles/oracles.json` | `178957a78b754e446af65633a26c55febd60a8c62b51297f27b1868c5cbcd4a9` |
| `docs/implementation/runtime/M4_pre_dispatch_protected_hashes.json` | `7c08c0fcf16d3964c0af0c5eb0ad1153f77b40b3f8cd64dcfa4b4231fe4f61eb` |
| `docs/implementation/runtime/M4_semantic_label_adoption.json` | `0f1eb52ce1870711ea6a870ad2691580ee2cc8819f23942b21a08de4bf3a79bc` |
| `docs/implementation/runtime/M4_semantic_label_support/cases.json` | `f3d58527509e9ac67c54262d339267be8073e01a1ffd8c21df477690405439a8` |
| `evaluation/m4/__init__.py` | `d9073c98f1390fdd9cd93af83099a6b51a49c91d8ae276f9bf616c38109f78b1` |
| `evaluation/m4/g4_eval_runner.py` | `dc2fb4c586acc3d1d85015ba49196637dfc69e46f07dc054ba110696d6f8c7c0` |
| `tests/m4/test_g4_eval_metrics.py` | `5ec706a66f64f95199de21ef86d46d9aa955606592422563c5b2b67d1d66e9de` |
| `tests/m4/test_retrieval_mapping.py` | `d250e2979805088d23eda680235de0ae460048311fcb596f4842533e4538d6fd` |
| `tests/m4/test_retrieval_release.py` | `1a6e114458bb6e229240a46bf69d1d0e0a0e88a5e68b343a6f85f9812509fe55` |

### 刻意不绑定的文件（仅上下文读取）

- `docs/implementation/runtime/M4-06_flash_review_dispatch.json` — 我的身份收据——生命周期工件，status/endedAt 会在会话结束时被写入；身份字段已记入 reviewer 段。观察时 sha256=baa4be8cd354c8a4840160cf6aa5616c04fa25334ca14174ae13b67718d80c77。
- `docs/implementation/runtime/m4_status.json` — root 协调台账（root 放行必变）；仅上下文读取。
- `docs/implementation/runtime/leader_continuation.json` — root 协调台账（后续派发必变，含 8/20 程序级台账）；仅上下文读取，未作为指纹。
- `HANDOFF.md` — root 交接台账（后续派发必变）；仅上下文读取。
- `knowledge/generated/m4/release/index_pointer.json` — 当前指针（release_seq 2 / index_version b80e9cc0…）；仅上下文读取并与评测报告 provenance 比对一致，未作指纹。
- `knowledge/generated/m4/release/corpus_pointer.json` — 同上（corpus_version 9b660bc6…）。

## 9. Fingerprint details

### bytes

| 路径 | bytes |
|---|---|
| `docs/implementation/M4-06/execution_report.json` | 12756 |
| `docs/implementation/M4-06/execution_report.md` | 4788 |
| `docs/implementation/M4-06/m4_06_eval_report.json` | 30338 |
| `docs/implementation/M4-06/m4_06_eval_report.md` | 3127 |
| `docs/implementation/M4-06/publication_scan.json` | 590 |
| `docs/implementation/M4-06/security_scan.json` | 200 |
| `docs/implementation/M4-06/tools/gen_report_v1.py` | 20302 |
| `docs/implementation/runtime/M4-06_review1_snapshot/manifest.json` | 3446 |
| `docs/implementation/runtime/M4_03_exact_reconstruction/m4_corpus_verify.original_sha_bytes.json` | 2113 |
| `docs/implementation/runtime/M4_semantic_label_support/cases.json` | 37649 |
| `evaluation/m4/g4_eval_runner.py` | 19570 |
| `tests/m4/test_g4_eval_metrics.py` | 3514 |

### 描述

| 路径 | 描述 |
|---|---|
| `docs/implementation/M4-06/execution_report.json` | M4-06 阶段执行报告 v1（本轮审定的执行者产物，root 指定版本） |
| `docs/implementation/M4-06/m4_06_eval_report.json` | M4-06 G4 收口评测报告 v1（被审的指标工件；含被阻断的 aggregate.micro_recall_at5） |
| `docs/implementation/M4-06/m4_06_eval_report.md` | 同源 MD；第『成绩』节印有『micro Recall@5=0.8591666666666666』（与 JSON 同缺陷） |
| `docs/implementation/runtime/M4-02_post_gate_coordination_annotation.json` | root 协调台账合法变更注解（非执行物漂移） |
| `docs/implementation/runtime/M4-03_post_gate_artifact_annotation.json` | root 跨阶段字节重建注解（7c9c74e4… 归档 alias） |
| `docs/implementation/runtime/M4-06_review1_snapshot/manifest.json` | root 对本轮 06 报告/runner/tests 的完整原字节备份清单（11 件，live==archive==manifest 全等） |
| `docs/implementation/runtime/M4_03_exact_reconstruction/m4_corpus_verify.original_sha_bytes.json` | M4-03 verifier 原字节精确重建归档（B01 已关闭，本审批未重开） |
| `docs/implementation/runtime/M4_06_scoring_oracle.json` | root 独立辅助第二实现 checker 的准备说明（非审批、非性能成绩） |
| `docs/implementation/runtime/M4_independent_oracles/oracles.json` | 独立源预计算 oracle（18 case，raw-CSV 口径，未连 Doris） |
| `docs/implementation/runtime/M4_pre_dispatch_protected_hashes.json` | D01-D07 保护基线（64 条目 / 62 路径） |
| `docs/implementation/runtime/M4_semantic_label_adoption.json` | root 冻结输入采纳收据（cases_sha256 绑定） |
| `docs/implementation/runtime/M4_semantic_label_support/cases.json` | 冻结评测集（10 pair / 20 query / agent_assisted silver；human_confirmed=false） |
| `evaluation/m4/g4_eval_runner.py` | 被测 runner（缺陷定位行 173 / 246 / 311） |
| `tests/m4/test_g4_eval_metrics.py` | 指标单测（未断言 micro_recall_at5，见 B-01） |

---

*本文件与 `docs/implementation/reviews/M4-06_review.json` 由同一数据源生成；JSON 为机器权威面（当前机器记录唯一权威），本 MD 为一致人读面。*
