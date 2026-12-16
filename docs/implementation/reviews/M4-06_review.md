# M4-06-review-2 — M4-06 独立审批（复审）

- **verdict: `pass`**
- **review_id**: `M4-06-review-2`
- **reviewed_at_utc**: 2026-12-04T15:40:00+00:00
- **审批者**: job `hub-6-mx94g6wt` / session `session-e9d31b54-8f9f-47d0-bab7-a80072f81dca` / tier `flash` / model `MiniMax-M3.1-Flash` / provider `yijing`
- **身份收据**: `docs/implementation/runtime/M4-06_flash_review_dispatch.json`（root 保存的实际 dispatch 收据，未推测）
- **续办说明**: 本次为同会话续审：原 spawn job 已完成，无新 job/job_id/tier/model/provider 变更——沿用同一收据docs/implementation/runtime/M4-06_flash_review_dispatch.json（id=hub-6-mx94g6wt）。未虚构新 spawn。执行者本轮为 closed turn11，其身份收据仍是 docs/implementation/runtime/M4-03_pro_dispatch.json（origin hub-2-mx8hm9eq/session-da2c37a1…）；本审批者非 M4-06 源码作者，不同会话。
- **被审版本**: `docs/implementation/M4-06/execution_report.json` sha256 `992f082738f78daa0fb8734f7bee6c63012b13259e664fe6b4a8ece17e969cc4` / 17723 bytes / report_version 2（与 root 指定值逐字一致）

> 本阶段范围内通过：R1 的 B-01（micro 字段实为 macro）与 B-02（检索计数口径混装）均已由源码真实修正并经本审批独立复算/独立实跑核验；本轮新增的 18 case 原脚本对照确为本轮真实执行（18/18）且经本审批独立复跑逐 case 零差异；全局 10 字段与 full 18 分列；冻结集字节/标签来源/冻结时序/expected 独立性、调用链、引用可追溯、保护基线、历史升级链、secret 0 泄露、边界口径全部核验通过。范围仅 M4/G4 当前小样（20 题 silver + 18 case 数字对照），不是全项目交付验收，也不是人工标注质量验收；最终 G4 门禁由 root 记录。非阻断残留 4 项已在 non_blocking_findings 列明（不构成放行条件，也不触发再返修）。

---

## 1. Verdict 与范围

- **verdict**: `pass`
- 范围：仅 M4-06 当前版本（execution_report.json report_version=2 / 修真版 eval 报告）。只审本轮变化（B01/B02 修复、18case 对照新增）与必要回归；未变证据经 SHA 复核后复用 R1 结论。不审 M4-05 及更早阶段的最终交付，不扩大到全项目/M5/API/UI/完整 M3/人工金标。G4 最终门禁由 root 记录。

### 本轮收口

- B-01 已收口：aggregate() 真 micro=Σhits/Σrelevant=51/60=0.85，macro=1031/1200=0.8591666… 分列发布（含 recall_hits_total/recall_relevant_total 与 macro_micro_note），并有 macro≠micro 手算 fixture 与 R1 不可变 20 题 51/60 回归用例；本审批自写实现与 root 第二实现 v2 独立复算逐项一致。
- B-02 已收口：请求计数由观测 request_sent 派生并分列（语义实发 20 / 探针实发 1 / 检索 API HTTP 合计 21 / 方法调用 22 / 短路 1），写死 +2 已移除；LLM 标 not_invoked_by_design 结构性断言；server_embedding_calls=null；HTTP 计数限检索 API。
- 新增 18 case 对照确为本轮真实执行（原脚本 main 未改、仅模块实例 OUT 重定向、exit 0、18/18、逐 case sql_sha256 留痕），并经本审批独立复跑逐 case 零差异；02 已批工件与原脚本字节均未被覆写；global 10 与 full 18 分列，数字门禁含 numeric_18case_crosscheck_pass。
- M4-06 阶段范围结论：9 项 G4 门禁经本审批独立端到端实跑全部为真；冻结集字节/标签来源（agent_assisted、human_confirmed=false）/冻结时序/expected 独立性、调用链、引用可追溯性、保护基线、历史升级链、secret 0 泄露、边界口径全部核验通过。
- 召回结论（本轮真实值，不随表述改变）：冻结代理辅助 silver 基准上 macro Recall@5=0.8591666666666666、真 micro Recall@5=0.85（Σhits=51/Σrelevant=60）、macro MRR=1.0、zh macro 0.8133/micro 0.8、pt macro 0.905/micro 0.9 —— 均高于 80% 参考阈值，但不构成 V1 人工标注 80% 目标达成（human_gold_target_verified=false）。
- 放行范围限定：本次 pass 仅覆盖 M4-06 当前版本与 G4 当前小样（20 题 silver + 18 case 数字对照）；不是全项目交付验收、不是人工标注质量验收；G4 最终门禁由 root 记录。

### R1 历史结转

- R1 = `M4-06-review-1` / verdict `changes_requested` / blocking `B-01, B-02` / NB 4 项
- B-01 已收口（aggregate 真 micro=Σhits/Σrelevant=51/60=0.85，macro 分列；含 macro≠micro 手算 fixture 与 R1 不可变 20 题 51/60 回归用例）；B-02 已收口（请求计数三分由观测 request_sent 派生、无写死 +2；LLM 标 not_invoked_by_design；server_embedding_calls=null；HTTP 计数限检索 API）。R1 的 4 项 NB：NB-01（死代码）与 NB-02/NB-03/NB-04（呈现层）仍未修，按 non-blocking 结转，不构成放行条件。R1 所审 v1 工件原字节在两处独立归档（root snapshot + 执行者 superseded/review1_fix/）且均未倒写。
- R1 的 pass/结论未被自动沿用于变更后的源码；R2 对当前源码与当前工件重新独立复算。

- **R1 原字节归档**: `docs/implementation/reviews/history/M4-06_review_1.json` sha256 `eb0e218927bd309b7aa01948904aa9b7e0724cb8cbfaf13033b7e5dca273342f` (49972B) / `docs/implementation/reviews/history/M4-06_review_1.md` sha256 `b363084738e80ea0eb8460dcae127baf15853ee471e5181279f5b924f8d99f9b` (49049B)
- R1 原字节已按本仓既有约定（reviews/history/<ITEM>_review_<N>.*，同 M4-04/M4-05 先例）归档为不可变历史，sha256/bytes 与其写入时逐字一致（eb0e2189…/49972、b3630847…/49049），未倒改、未纠正版标、未重写内容。R1 的 fingerprints 仍为语义名→嵌套对象，本轮不修改其字节；R2 的 fingerprints 为平铺 {实际路径: 实算 sha256 字符串}。

## 2. Blocking findings

**本轮 0 项阻断。** R1 的 B-01 与 B-02 均已收口（见第 1 节），其余门禁、冻结独立性、调用链、引用可追溯、保护基线、历史链、泄露面全部核验通过。

## 3. Non-blocking findings（不构成放行条件，不触发再返修）

### NB-01 — runner 源码残留死代码（R1 结转，未修）

- **问题**: evaluation/m4/g4_eval_runner.py 仍含 `md.append if False else None`（MD 表格渲染循环内的无操作残留），本轮实读确认仍存在。
- **为何非阻断**: 条件为 False 故不求值、无运行时副作用，产出字节与全部门禁结论不受影响；纯代码整洁度问题。
- **建议**: 后续任一维护轮次顺手删除该行即可，不应为它单开返修轮。

### NB-02 — 评测报告版本标签未随 schema 递增

- **问题**: docs/implementation/M4-06/m4_06_eval_report.json 的 report_version 仍为 1（MD 标题亦同），但其 aggregate/retrieval_requests/门禁 schema 已实质变更（新增 recall_hits_total、recall_relevant_total、macro_micro_note、human_gold_target_verified、numeric_18case_crosscheck，门禁 8→9）。同时归档 v1（superseded/review1_fix/m4_06_eval_report.v1.json）的 report_version 也是 1。
- **为何非阻断**: 当前权威文件唯一且路径明确；旧字节在 root snapshot 与 superseded/review1_fix/ 两处独立归档且字节未动；执行报告以 pinned_byte_identity.eval_report_sha256=a00adc85… 与 eval_v1_archive_sha256=6d2f5c5e… 显式区分两者，谱系无歧义。属标签未递增，不构成事实错误。
- **建议**: 下一次实质修改评测报告时把 report_version 递增为 2 并同步 MD 标题行。

### NB-03 — 噪声探针未在 probes 块直接发布 request_sent

- **问题**: probes.noise_key_injection 仅发布 returned_all_in_sql_candidates 与 note，未发布 request_sent；而 probes.empty_candidates 发布了 request_sent=false。
- **为何非阻断**: 噪声探针的实测事实已被无歧义地发布在 retrieval_requests.probe_api_sent=1（该值只可能来自 probe_noise.request_sent 为真；runner 调用点为 bool(probe_noise.get('request_sent'))），并由 http_requests_sent_retrieval_api=21 与 short_circuit_calls=1 相互印证。无任何已发布数字错误。
- **建议**: 在 probes.noise_key_injection 内补 request_sent 字段，与空候选探针对称，便于逐探针直接审阅。

### NB-04 — 数字来源标签与遗留措辞的精度残留

- **问题**: (a) 执行报告 numeric_crosschecks.source 仍写『18 独立纯源 oracle（…global_crosschecks SQL 直出对照…）』，而该块只承载 10 个全局字段/3 个 SQL 源——『18』指 oracle 文件的 18 case，与本块实际比对范围不同；full 18 已由兄弟块 numeric_18case_crosscheck 承载。(b) 评测报告 limitations 仍写『设计目标 ≥0.80 为设计目标』，与本轮改用的『参考阈值 + 人工金标未验收』措辞不完全一致；(c) 执行报告 boundaries_not_executed 仍写『LLM 尝试=0』，未复述 attempts/successes 为结构性断言。
- **为何非阻断**: 三处均为标签/措辞精度问题，不改变任何已发布数字或结论：10 个全局字段本身正确且与 18 case 对照一致（我的独立复跑中 C11 base=96470/late=6534/delivered_total=96478/exclusions=8/0/0、C12 98673/4.0864 与之一致），阈值与 LLM 的实质披露已在 aggregate.human_gold_target_verified=false、MD 成绩节与 llm 块中给出。
- **建议**: 在后续维护轮把 source 改为明确『本块=10 个全局字段/3 SQL 源，18 case 见 numeric_18case_crosscheck』，并把 limitations 与 boundaries 的措辞对齐『参考阈值』与『LLM 结构性断言』。

## 4. Checks（本轮独立复算 / 实跑 / 逐件实算）

| id | 检查项 | 结果 | 复用 R1 |
|---|---|---|---|
| R2-01 | 绑定 root 指定的当前执行报告版本（实算 SHA256） | **PASS** | — |
| R2-02 | R1 审批原字节历史不可变（保留、未倒写） | **PASS** | — |
| R2-03 | root 初轮原字节备份完整性（archive 侧） | **PASS** | R1 CHK-22 |
| R2-04 | 未变证据按 SHA 复核后复用 R1 结论 | **PASS** | R1 CHK-03/04/05/06/12/13/14/15/16/19/20/21/23/25/26/31/32 |
| R2-05 | 保护基线 64 条目 / 62 路径零漂移（复算确认） | **PASS** | R1 CHK-18 |
| R2-06 | B-01 修复：aggregate() 真用每题 hits/relevant counts 汇总，micro=Σhits/Σrelevant 与宏平均分列 | **PASS** | — |
| R2-07 | B-01 回归覆盖：macro≠micro 手算 fixture + R1 不可变 20 题 51/60 回归 + 无写死常数 | **PASS** | — |
| R2-08 | 按新报告实际按序 citation_keys 对冻结 relevant 独立重算全部 20 题 / 语言组 / 分子分母 | **PASS** | — |
| R2-09 | 新旧 ranked keys 逐题比对（判定原引用审计可否按 SHA/字段条件复用） | **PASS** | — |
| R2-10 | 难题未删未改、未把 relevant_keys 喂检索 | **PASS** | — |
| R2-11 | B-02 修复：请求计数三分由观测派生、无写死 +2 | **PASS** | — |
| R2-12 | LLM 标结构性断言、server embedding 未观测留白、HTTP 计数限检索 API | **PASS** | — |
| R2-13 | JSON / MD 计数与定义一致 | **PASS** | — |
| R2-14 | 18 case 对照为本轮真实执行（原脚本未改 main，仅 OUT 重定向） | **PASS** | — |
| R2-15 | 18 case 结果由本审批独立复跑核验（逐 case 零差异） | **PASS** | — |
| R2-16 | global 10 字段与 full 18 分列 | **PASS** | — |
| R2-17 | 独立端到端实跑修后 runner（live 服务，隔离输出） | **PASS** | — |
| R2-18 | 测试套件独立复现 | **PASS** | — |
| R2-19 | secret 0 泄露（自做独立扫描） | **PASS** | — |
| R2-20 | 边界口径保持（如实不越界） | **PASS** | — |
| R2-21 | 失败与迭代如实披露 | **PASS** | — |
| R2-22 | runner 未导入第二实现（独立性未丢失） | **PASS** | — |
| R2-23 | root 第二实现 v2 的输入绑定（非本审批，仅作交叉参照） | **PASS** | — |

### 检查明细

#### R2-01 — 绑定 root 指定的当前执行报告版本（实算 SHA256） → PASS

- **方法**: 对本机实际文件重算 SHA256 并与 root 本轮指定值逐字比对；同时读 JSON report_version。
- **证据**: 实算 docs/implementation/M4-06/execution_report.json = 992f082738f78daa0fb8734f7bee6c63012b13259e664fe6b4a8ece17e969cc4 / 17723 bytes，与 root 指定值逐字一致；JSON report_version=2。该路径键已平铺写入 fingerprints。

#### R2-02 — R1 审批原字节历史不可变（保留、未倒写） → PASS

- **方法**: 比对归档前后的 R1 文件 SHA256/bytes；并核 R1 所审 v1 工件在两处独立归档中的字节。
- **证据**: R1 原字节已按本仓既有约定（同 M4-04/M4-05 先例）归档至 docs/implementation/reviews/history/M4-06_review_1.json/.md，归档后实算 SHA256/bytes 与写入时逐字一致（eb0e2189…/49972、b3630847…/49049），未倒改、未纠正版标。R1 所审 v1 执行报告/评测报告原字节在 root snapshot（runtime/M4-06_review1_snapshot/）与执行者 superseded/review1_fix/ 两处独立归档，四件实算 SHA256 全部与 R1 所审值一致（869364c4…/6d2f5c5e…/1c1a9e23…/a57f168c…）。

#### R2-03 — root 初轮原字节备份完整性（archive 侧） → PASS

- **方法**: 对 runtime/M4-06_review1_snapshot/manifest.json 的 11 条目分别比对 archive 副本与 manifest 声明。
- **证据**: 11/11 条目 archive 副本 SHA256 == manifest 声明，archive mismatches=0；本轮合法推进的 live 路径为 8 个（execution_report.json/.md、m4_06_eval_report.json/.md、publication_scan.json、security_scan.json、evaluation/m4/g4_eval_runner.py、tests/m4/test_g4_eval_metrics.py），其余 3 个 live 路径未变。旧引用走真实归档，无倒写。
- **复用 R1**: R1 CHK-22

#### R2-04 — 未变证据按 SHA 复核后复用 R1 结论 → PASS

- **方法**: 对 R1 已核证据逐件重算 SHA256 并与 R1 记录值比对；未变即复用，不重跑无关 ETL/全仓、不重走 800 索引或外部数据采集。
- **证据**: 逐件实算全部一致：cases.json f3d58527…、adoption 0f1eb52c…、oracles.json 178957a7…、M4_pre_dispatch_protected_hashes.json 7c08c0fc…、M4-04_review.json 6892dd0d…、M4-05_review.json 4eb3f24e…、M4-03 归档 alias 7c9c74e4…(2113B)、reconstruction_report 92616b9d…、M4-06_review1_snapshot/manifest.json cff0e77a…。
- **复用 R1**: R1 CHK-03/04/05/06/12/13/14/15/16/19/20/21/23/25/26/31/32

#### R2-05 — 保护基线 64 条目 / 62 路径零漂移（复算确认） → PASS

- **方法**: 对 runtime/M4_pre_dispatch_protected_hashes.json 的 files + D06_fingerprints + D07_fingerprints 全部条目逐件重算。
- **证据**: 实算：条目 64、去重后路径 62（d07_schema_registry.json 与 d07_metrics_registry.json 在 files 与 D07_fingerprints 两处各计一次），匹配 64、漂移 0、缺失 0。D7 原权限/必要 CLI 载体（sql_guard.py、doris_client.py、monthly_analysis.py、d07_install_category_view.py、monthly_query.py、d07_*_registry.json、d07_ads_view_install.json）均未变。
- **复用 R1**: R1 CHK-18

#### R2-06 — B-01 修复：aggregate() 真用每题 hits/relevant counts 汇总，micro=Σhits/Σrelevant 与宏平均分列 → PASS

- **方法**: 读 evaluation/m4/g4_eval_runner.py 的 aggregate() 实现，逐行核对是否读取每题 relevant_hit/relevant_count，以及 micro 的分子分母定义。
- **证据**: 已修：aggregate()（第 147-202 行）新增 hits_total/rels_total 累加（第 168-169 行 hits_total += int(q['relevant_hit'])；rels_total += int(q['relevant_count'])），micro_recall = (hits_total / rels_total)（第 180 行），并发布 recall_hits_total=51 / recall_relevant_total=60 与 macro_micro_note『macro=逐题 recall 平均；micro=Σrelevant_hit/Σrelevant_count（二者分母语义不同，数值可不同）』（第 186-187 行）；R1 的钳位恒等行 `_avg([1.0 if x>=1.0 else x ...])` 已彻底移除。语言组亦分列 micro_recall_at5 与 recall_hits/recall_relevant（第 191-192 行）。报告侧：aggregate.micro_recall_at5=0.85 ≠ macro=0.8591666666666666（micro≠macro 断言成立）。

#### R2-07 — B-01 回归覆盖：macro≠micro 手算 fixture + R1 不可变 20 题 51/60 回归 + 无写死常数 → PASS

- **方法**: 读 tests/m4/test_g4_eval_metrics.py 新增用例，并独立实跑全套。
- **证据**: 新增/保留 13 项指标单测并全部通过：test_hand_fixture_macro_ne_micro（手算：q1=1/2=0.5、q2=4/5=0.8 → macro=0.65，micro=5/7，并断言 macro≠micro、hits=5、relevant=7）；test_micro_clamp_removed_regression_51_60（读 R1 不可变快照 runtime/M4-06_review1_snapshot 内评测报告，断言 hits=51、relevant=60、micro=0.85、macro=1031/1200、zh micro=24/30、pt micro=27/30）；test_no_hardcoded_plus_two；test_human_gold_and_llm_structural。全套实跑：Ran 147 tests in 14.339s — OK（147/147）。

#### R2-08 — 按新报告实际按序 citation_keys 对冻结 relevant 独立重算全部 20 题 / 语言组 / 分子分母 → PASS

- **方法**: 本审批自写独立实现（Fraction 精确有理数；不 import 被测 runner、不 import root 第二实现、不调检索、不改 labels），逐题取修真版报告 citation_keys 与冻结 cases.json relevant_keys 求交，独立算宏/微/mrr/语言组/分子分母。
- **证据**: 20/20 题逐题五项字段（relevant_count、relevant_hit、recall_at_k、first_relevant_rank、mrr）与报告逐题全等，mismatches=0；integrity_problems=0（无重复 citation、100% 落在冻结候选面、返回数均 ≤5）。独立复算：总 macro=1031/1200=0.8591666666666666；总 micro=17/20=0.85（Σhits=51 / Σrelevant=60）；macro MRR=1；zh macro=61/75=0.8133333333333334、zh micro=24/30=0.8；pt macro=181/200=0.905、pt micro=27/30=0.9。与报告发布值逐项一致（macro/micro/hits_total/rel_total/语言组 macro+micro 全 match）。

#### R2-09 — 新旧 ranked keys 逐题比对（判定原引用审计可否按 SHA/字段条件复用） → PASS

- **方法**: 以修真版报告与归档 v1（superseded/review1_fix/m4_06_eval_report.v1.json）逐题比对 citation_keys 的顺序、集合与逐题指标。
- **证据**: 20/20 题：order 差异 0、set 差异 0、逐题指标差异 0 —— 本轮 ANN 窗口未改变任何检索结果。故 R1 的源文/映射/内容 hash 审计可按『ranked_keys 未变』条件复用（本轮另以独立实跑再次实证 9/9 门禁全 true，见 R2-15）。

#### R2-10 — 难题未删未改、未把 relevant_keys 喂检索 → PASS

- **方法**: 独立统计冻结 pair 与计分 pair 集合、各 pair relevant_count 是否与冻结全等；并逐行核 runner 中 relevant 是否进入 search() 调用。
- **证据**: 冻结 10 pair 全在（missing_pairs=[]、added_pairs=[]），各 pair relevant_count 与冻结 relevant_keys 长度逐项相同（2,3,2,5,2,3,5,4,3,1），未删难例。runner 中 `relevant` 仅出现在 _judged_relevant 取值与第 122/125/126 行的计分、以及 aggregate 汇总；检索调用为 `retriever.search(q['query'], keys, top_k=top_k)`，其中 keys = sql_candidates_for(case)（SQL 派生候选），冻结 relevant_keys 未进入检索输入。

#### R2-11 — B-02 修复：请求计数三分由观测派生、无写死 +2 → PASS

- **方法**: 读 runner 的 request_accounting() 与调用点，核对各计数的来源是否为观测到的 request_sent 标志。
- **证据**: 已修：新增 request_accounting(semantic_sent, probe_sents, semantic_method_calls)（第 205-218 行）；调用点（第 273-277 行）semantic_sent = 实际 q['request_sent'] 为真的题数（20）、probe_sents=[probe_empty['request_sent'], bool(probe_noise.get('request_sent'))]、semantic_method_calls=实际 search() 调用数。输出分列 semantic_retrieval_api_sent=20 / probe_api_sent=1 / http_requests_sent_retrieval_api=21 / retrieval_method_calls=22 / short_circuit_calls=1 / server_embedding_calls=null。R1 的硬编码 `+2` 已移除（并有 test_no_hardcoded_plus_two 断言保护）。

#### R2-12 — LLM 标结构性断言、server embedding 未观测留白、HTTP 计数限检索 API → PASS

- **方法**: 核报告 llm 块与 retrieval_requests.scope_note 的措辞是否把未观测量写成实测。
- **证据**: llm 块 = {not_invoked_by_design: true, attempts: 0, successes: 0, note:『评测与报告链无语言生成 LLM 代码调用路径——结构性断言（非实测 hook 计数；无真实 hook 不伪造观测值）』}；MD 同源表述『LLM：not_invoked_by_design=True（结构性断言；attempts/successes=0/0 为常量，非实测 hook 计数）』。server_embedding_calls=null 并附『未独立观测：缓存/内部调用不可见』；scope_note 明确『http_requests_sent 仅覆盖检索 API；元数据/健康等其它 HTTP 流量未计』。空候选探针 request_sent=false 已发布。

#### R2-13 — JSON / MD 计数与定义一致 → PASS

- **方法**: 逐字段比对 m4_06_eval_report.json 与同源 .md 的成绩、计数、门禁、阈值表述。
- **证据**: 一致：macro 0.8591666666666666 / micro 0.85（MD 印『micro=Σhits=51/Σrelevant=60』并附 macro_micro_note）、zh macro 0.8133333333333332 / micro 0.8（24/30）、pt macro 0.905 / micro 0.9（27/30）、MRR 1.0、9 项门禁全 ✓、LLM 与请求计数表述一致、阈值表述一致（『80% 为参考阈值…silver 仅数值参考』+ human_gold_target_verified=False）。

#### R2-14 — 18 case 对照为本轮真实执行（原脚本未改 main，仅 OUT 重定向） → PASS

- **方法**: 核 scripts/smoke/m4_oracle_crosscheck.py 字节与 mtime、核 OUT 常量、核执行报告的 numeric_18case_crosscheck 块与发布的 18case 工件、并在隔离目录以同一方式独立复跑。
- **证据**: 脚本实算 SHA256=a8704fc3ee31adf1cbdd58a32d66867fd5af3e0dbc027ce40250cd176a4dc3ee、mtime 2026-12-04 11:18:21（早于本轮 23:28 的执行，未被改动）；其 OUT 常量仍硬编码为 docs/implementation/M4-02/m4_oracle_crosscheck.json（第 26 行，默认运行会覆写 02 工件）。执行报告 numeric_18case_crosscheck 块：exit_code=0、elapsed_s=0.3、cases_checked=18、all_match=true、sha256=75f9d005…，并注『未改原 main；本模块实例 OUT 重定向到本轮隔离输出（02 已批工件零覆写）』。发布工件 docs/implementation/M4-06/m4_oracle_crosscheck_18case.json 实算 75f9d005…/12755B，内含 18 个 case 的逐 case ok 与 checks、逐 case sql_sha256、elapsed_ms 与 registry data_version。

#### R2-15 — 18 case 结果由本审批独立复跑核验（逐 case 零差异） → PASS

- **方法**: 以同一方式（import 未修改脚本模块 → 仅重定向该实例的 OUT 至本审批隔离目录 → 调用原 main）独立复跑，再三方逐 case 比对。
- **证据**: 本审批独立复跑：main() 返回 0，输出 cases_run=18 / cases_ok=18 / all_ok=true，oracle_sha256=178957a7…；三方逐 case 比对（发布工件 vs 本人复跑 vs 02 原件）均『同 case 集合 + 逐 case 差异 0』。02 原件实算 SHA256 仍为 617515fe…/12766B、原始时间戳 2026-12-04 11:20:56 未变——本轮与本审批的运行均未覆写 02 已批工件。

#### R2-16 — global 10 字段与 full 18 分列 → PASS

- **方法**: 核评测报告 numeric_crosschecks（全局 10 字段 / 3 SQL 源）与 numeric_18case_crosscheck（18 case）是否为两块独立证据，且数字门禁是否含 18case 项。
- **证据**: 分列成立：numeric_crosschecks 仅含 10 个全局字段（sql_sources = m4_stats_global_all.sql / m4_m15_global.sql / m4_m13_global.sql），numeric_18case_crosscheck 为独立块（cases_checked=18、exit_code=0、sha256=75f9d005…）；门禁新增 numeric_18case_crosscheck_pass=true，合计 9 项，MD『全部通过：True（数字 SQL 对照：全局 oracle True；18case 原脚本隔离实例 18 case/exit 0）』亦分列。

#### R2-17 — 独立端到端实跑修后 runner（live 服务，隔离输出） → PASS

- **方法**: 以隔离目录 Temp/m4_06_flash_review_r2/independent_rerun 重跑 evaluation/m4/g4_eval_runner.py --out <isolated>（live Doris + live 检索），不覆写任何已冻结/已归档工件；再与发布报告逐题比对。
- **证据**: 实跑成功（服务可用，未冒称不可用）：输出 {"crosscheck":"ok","cases_ok":"18/18"} 且 eval ok，9 项门禁全 true；macro=0.8591666666666666、macro_mrr=1.0、zh=0.8133333333333332、pt=0.905。本审批独立复算该次实跑输出：macro=1031/1200、micro=51/60=0.85、hits/rel=51/60、micro≠macro；request_accounting 与发布报告逐字段一致；20/20 题 citation_keys 与发布报告逐字节相同。

#### R2-18 — 测试套件独立复现 → PASS

- **方法**: 独立运行 tests/m4 全套。
- **证据**: 实跑：Ran 147 tests in 14.339s — OK（147/147），与执行报告声明一致。

#### R2-19 — secret 0 泄露（自做独立扫描） → PASS

- **方法**: 从仓库实际 .env 类文件收集真实私密值（仅内存匹配，不打印不落盘），叠加形态正则，扫描 M4-06 全部文件 + runner + 测试 + 02 工件 + 18case 脚本。
- **证据**: env 文件 4 个、真实私密值 13 个、形态正则 4 条，目标 18 件 → findings=0；评测报告正文不含语料原文（无 text_pt 字段）。

#### R2-20 — 边界口径保持（如实不越界） → PASS

- **方法**: 核报告与执行报告的阈值措辞、暴露声明、阶段范围与遗留项表述。
- **证据**: 80% 为参考阈值而非人工金标目标：aggregate.human_gold_target_verified=false、MD『human_gold_target_verified=False（未做人工金标验证；不可称原件人工目标已达成）』、target_status『V1 原件 80% 阈值基于人工标注核心问题，本轮 silver 仅数值参考』；exposure_note 仍披露『05 联调已运行全部 10 个中文 query（top8）；本基准为冻结代理辅助回归基准/中葡对照，非首次 heldout 盲测』；residual_risks 保留『8/20 原件编码完成、剩 12 未编码；D6 MAX 字段待新仓版本；M5/API/UI 未做——不称全项目完成』；DW-REP-SCORE-001 仍为『待新 approved warehouse DataVersion』且 M4 用 canonical 14494（非存储 MAX 14437），未称修仓。

#### R2-21 — 失败与迭代如实披露 → PASS

- **方法**: 读执行报告 executed_real_commands 本轮段，核对是否如实记录中间失败。
- **证据**: 如实记录：『#1 GATES_FAILED exit5（x18 字段提取键不匹配——9 门禁中 numeric_18case=false，其余 8 过）→ #2 崩溃 exit1（残留 del 未定义名）→ #3 成功 exit0』，并给出最终隔离目录与 exit 0。未掩盖中间失败。

#### R2-22 — runner 未导入第二实现（独立性未丢失） → PASS

- **方法**: 在 g4_eval_runner.py 与 evaluation/、tests/ 全树检索 scoring_checker / m4_06_scoring_oracle 引用。
- **证据**: g4_eval_runner.py 0 处引用；evaluation/** 与 tests/** 全树 0 处引用。runner 的期望值来自冻结 cases.json，非第二实现；本审批与 root 第二实现 v2 均为独立于 runner 的外部复算。

#### R2-23 — root 第二实现 v2 的输入绑定（非本审批，仅作交叉参照） → PASS

- **方法**: 读 runtime/M4_06_independent_score_check_v2.json，核其输入绑定是否为修真版报告而非旧 6d2f 输入。
- **证据**: v2 的 input_binding_sha256.report_current = a00adc85989a49b9ae9ea225cb959a962cbe82b37413447ba44254e727ab752f（31904B，修真版），非旧 6d2f5c5e…；其独立结果 macro=1031/1200、micro=51/60=0.85、zh macro 122/150、zh micro 24/30、pt macro 0.905、pt micro 27/30、per_query_all_match=true、discrepancy=false，与本审批自写实现逐项一致。该结果为 root 辅助者产出，不构成本审批依据。

## 5. 未验证 / 不在范围（如实留白）

- 服务端 embedding 实际调用次数仍未独立观测（报告如实写 null）；本审批不作任何实测断言。
- 未对 Doris 实库逐条复算 10 个全局字段：对照对象是仓库内独立源 oracle（R1 已核）与本轮 18 case 原脚本实跑（本人已独立复跑 18/18 逐 case 零差异），本轮未另行手写 SQL 逐字段取数。
- ANN 近似可能带来跨窗口波动：本轮修真版与归档 v1 的 20/20 citation_keys 逐字节相同，且本人独立实跑亦相同，提示当前窗口稳定，但不构成对任意未来窗口的保证。
- M4-05 及更早阶段的最终交付不在本次范围；M4-04-review-3 / M4-05-review-2 的 pass 仅作前置条件引用，未重开其已关闭结论（含 B01）。
- 8/20 程序级覆盖度台账、9 metricIDs、D04 基线属 root 协调层与前序阶段：仅核其未被 M4-06 改写（保护基线 64/64 未漂移），不代 root 记录最终门禁。
- 完整 M3/M5/API/UI/人工金标未实施：按执行报告 boundaries_not_executed 与 residual_risks 如实留作待办，本审批不声称其已完成。
- V1 第 1812 行基于人工标注的 Recall@5≥80% 目标本轮仍『未验收』：本轮只能称冻结代理辅助 silver 基准上 macro 0.8591666…、真 micro 0.85 均高于 80% 参考阈值（human_confirmed=false）。
- root 的第二实现 v2 复算（M4_06_independent_score_check_v2.json）是辅助者产出，非本审批依据；本审批结论以其自写独立实现与实际 citation_keys 复算为主依据。
- 本审批未做任何写入性修改到执行物/代码/数据/服务/权限/KB/global；仅新增 reviews/M4-06_review.json/.md、reviews/history/M4-06_review_1.json/.md（R1 原字节归档），以及隔离 Temp/m4_06_flash_review_r2/ 下的自建复算与实跑证据。

## 6. 治理结转

- G4 最终门禁由 root 记录；本审批不代 root 放行，也不自开后续阶段/任务。
- 本轮 4 项 NB 均为呈现/整洁度残留，不构成放行条件，也不为此再触发返修轮或无关 ETL/全仓回归。
- 继续只绑不可变执行/来源/验证工件；继续不绑 m4_status.json / leader_continuation.json / HANDOFF.md / 当前 pointer。
- M4-03 归档 alias（7c9c74e4…/2113 bytes）已闭档不重开；M4-02 协调台账合法变更按 root 注解处理，不记为执行物漂移。
- R1 的 changes_requested 结论不因本轮 pass 而被追溯撤销；R1 原字节与其所审 v1 工件原字节保持不可变。

## 7. R1 证据复用策略

- 未变证据按 SHA 复核后复用 R1 结论，不重跑无关 ETL/全仓、不重走 800 索引或外部数据采集；变更部分（B01/B02 源码、18case 新增、指标口径）本轮全部重新独立复算。

- 复用项：CHK-03 冻结集字节与 adoption 绑定; CHK-04 expected 独立性与冻结时序; CHK-05 双语组与共享 relevant 集; CHK-06 空/错版/噪声三类负例齐备; CHK-12 返回全在 SQL 候选内; CHK-13 六/七重引用审计 fail-closed; CHK-14 text/corpus/index/d6 版本校验; CHK-15 重复 key/fanout/未知 chunk/切换/ABA fail-closed; CHK-16 数字 SQL 对照独立源; CHK-19 DW-REP-SCORE-001 仍待新仓版本; CHK-20 M4-03 归档 alias 与 B01 关闭; CHK-21 M4-02 协调台账合法变更; CHK-22 原字节备份完整性; CHK-23 runner 未导入第二实现; CHK-25 secret 0 泄露; CHK-26 暴露声明诚实性; CHK-31 索引幂等/恢复/回退与旧 KB 不变; CHK-32 8/20 与 9 metricIDs/D04 基线未被改写

## 8. 本审批自建证据（隔离 Temp；不纳入 fingerprints）

- `Temp/m4_06_flash_review_r2/scorer/independent_scorer_r2.py` — 本轮自写独立复算（Fraction 精确；不 import 被测 runner、不 import root oracle、不调检索、不改 labels）
- `Temp/m4_06_flash_review_r2/scorer/independent_scores_r2.json` — 逐题复算结果与报告比对明细（mismatches=0；integrity_problems=0）
- `Temp/m4_06_flash_review_r2/scorer/cmp_v1_v2.py` — 修真版 vs 归档 v1 的 ranked keys/逐题指标比对（order/set/metrics 差异均为 0）
- `Temp/m4_06_flash_review_r2/scorer/rerun_x18.py` — 本审批者对 18 case 原脚本的独立复跑（模块实例 OUT 重定向至隔离目录）
- `Temp/m4_06_flash_review_r2/scorer/verify_x18.py` — 发布 18case vs 本人复跑 vs 02 原件三方逐 case 比对
- `Temp/m4_06_flash_review_r2/scorer/verify_r2.py` — 修真版实跑对照 + 保护基线 + 快照 + 未变证据 SHA 复用核验
- `Temp/m4_06_flash_review_r2/scorer/verify_immut.py` — R1 快照 archive/live 三方比对 + v1 归档字节核验 + 扫描链绑定核验
- `Temp/m4_06_flash_review_r2/scorer/final_checks.py` — 自做 secret 扫描 + NB-01 残留 + 版本标签 + 噪声探针字段核验

## 9. Fingerprints（平铺：实际路径 → 实算 sha256）

> fingerprints 为平铺 {实际相对路径: 实算 sha256 字符串}，全部由本审批在本机对仓库内实际文件逐件重算（root 门禁可逐件读取复算）。刻意不绑定 root 放行/后续派发必然变化的协调台账与指针：m4_status.json、leader_continuation.json、HANDOFF.md、knowledge/generated/m4/release/*.json（当前 pointer），以及本审批者自己的 dispatch 收据（其 status/endedAt 会在会话结束时被写入）——这些仅作上下文读取。

| 实际路径 | 实算 sha256 |
|---|---|
| `docs/implementation/M4-02/m4_oracle_crosscheck.json` | `617515fedc46218c26ff462d2eaa57dbeb0b99d5aa26b29f65541e82d7625089` |
| `docs/implementation/M4-06/execution_report.json` | `992f082738f78daa0fb8734f7bee6c63012b13259e664fe6b4a8ece17e969cc4` |
| `docs/implementation/M4-06/execution_report.md` | `c6452b4d1979d4b4f281c9634d4ab65496f853315a4b58d3fe7fe75bf2632193` |
| `docs/implementation/M4-06/m4_06_eval_report.json` | `a00adc85989a49b9ae9ea225cb959a962cbe82b37413447ba44254e727ab752f` |
| `docs/implementation/M4-06/m4_06_eval_report.md` | `f63b6b876439082a0dec0498d9ebe2c11f5fa1330f124edfcae33e8b7a3cf630` |
| `docs/implementation/M4-06/m4_oracle_crosscheck_18case.json` | `75f9d005d82a7eb5a94311b78a02c2a81cd48e52c5394c68a3964c4fc137557b` |
| `docs/implementation/M4-06/publication_scan.json` | `d600d8309c0c5708c782bfb17eb2319b2febd9ea8df5d81a6156a1992dc1eebc` |
| `docs/implementation/M4-06/security_scan.json` | `fc9e27fc4d2f86f8044e2cd328f61d1556545f98f0ca9660a8f3407d3201734d` |
| `docs/implementation/M4-06/superseded/review1_fix/execution_report.v1.json` | `869364c49d2151dfe9b38752ef60e083e22b1d3497d811923cf8ffcc2752f6d1` |
| `docs/implementation/M4-06/superseded/review1_fix/execution_report.v1.md` | `1c1a9e23e4e8f1b8f1f5ed7209b4970dd720b53544a98474e2a186220b35b80e` |
| `docs/implementation/M4-06/superseded/review1_fix/m4_06_eval_report.v1.json` | `6d2f5c5eb3bbf4859ecdc50b1adbbae000c1d0c58c7a15409d419020e17c92dd` |
| `docs/implementation/M4-06/superseded/review1_fix/m4_06_eval_report.v1.md` | `a57f168c3509303d6a4f4724524d57f28472f0862bc1e6d8ccbe99f88aa1f5fb` |
| `docs/implementation/M4-06/superseded/superseded_index.json` | `a0ae7c89741f7292327284bba385ed65ebe2294d7b6f4e1c667dcf3641129195` |
| `docs/implementation/M4-06/tools/gen_report_v1.py` | `7b01992a808628e050e357ee61ec54d4c14d77ed097f52faf52240014f9bf87d` |
| `docs/implementation/M4-06/tools/gen_report_v2.py` | `dbf41e56a7c12860d3aa6321f29f82fa84b5bd4ff17567995b49fd1ac8da9655` |
| `docs/implementation/reviews/history/M4-06_review_1.json` | `eb0e218927bd309b7aa01948904aa9b7e0724cb8cbfaf13033b7e5dca273342f` |
| `docs/implementation/reviews/history/M4-06_review_1.md` | `b363084738e80ea0eb8460dcae127baf15853ee471e5181279f5b924f8d99f9b` |
| `docs/implementation/runtime/M4-06_review1_snapshot/manifest.json` | `cff0e77ad097d7673d9c7e0750537c3753543568ffd0137f2f12acb0dbff0bd4` |
| `docs/implementation/runtime/M4_03_exact_reconstruction/m4_corpus_verify.original_sha_bytes.json` | `7c9c74e480ac70ea0305ee8c544012d99543cb46b817143206cb9d3460de71db` |
| `docs/implementation/runtime/M4_03_exact_reconstruction/reconstruction_report.json` | `92616b9d5f5dc30983a6262a2e7032a0a873eabc9418c6a8c4d289c8c5545f93` |
| `docs/implementation/runtime/M4_06_independent_score_check_v2.json` | `a85a0702a74538470e4b65937bf67de280f77ad362ee4d3e64d7b2640e997467` |
| `docs/implementation/runtime/M4_independent_oracles/oracles.json` | `178957a78b754e446af65633a26c55febd60a8c62b51297f27b1868c5cbcd4a9` |
| `docs/implementation/runtime/M4_pre_dispatch_protected_hashes.json` | `7c08c0fcf16d3964c0af0c5eb0ad1153f77b40b3f8cd64dcfa4b4231fe4f61eb` |
| `docs/implementation/runtime/M4_semantic_label_adoption.json` | `0f1eb52ce1870711ea6a870ad2691580ee2cc8819f23942b21a08de4bf3a79bc` |
| `docs/implementation/runtime/M4_semantic_label_support/cases.json` | `f3d58527509e9ac67c54262d339267be8073e01a1ffd8c21df477690405439a8` |
| `evaluation/m4/__init__.py` | `d9073c98f1390fdd9cd93af83099a6b51a49c91d8ae276f9bf616c38109f78b1` |
| `evaluation/m4/g4_eval_runner.py` | `565413fb80a86220f65fd5887ce3658c41c1c439775a2a58a95660cf36ac5aac` |
| `scripts/smoke/m4_oracle_crosscheck.py` | `a8704fc3ee31adf1cbdd58a32d66867fd5af3e0dbc027ce40250cd176a4dc3ee` |
| `tests/m4/test_g4_eval_metrics.py` | `a725f03e19c46ddf01fd83dcb03dece67cc9c153d09f025ecc0237e3c19943e4` |
| `tests/m4/test_retrieval_mapping.py` | `d250e2979805088d23eda680235de0ae460048311fcb596f4842533e4538d6fd` |
| `tests/m4/test_retrieval_release.py` | `1a6e114458bb6e229240a46bf69d1d0e0a0e88a5e68b343a6f85f9812509fe55` |

### 刻意不绑定的文件（仅上下文读取）

- `docs/implementation/runtime/M4-06_flash_review_dispatch.json` — 本审批者身份收据——生命周期工件，status/endedAt 会在会话结束时被写入；身份字段已记入 reviewer 段。
- `docs/implementation/runtime/m4_status.json` — root 协调台账（root 放行必变）；仅上下文读取。
- `docs/implementation/runtime/leader_continuation.json` — root 协调台账（后续派发必变，含 8/20 程序级台账）；仅上下文读取，未作指纹。
- `HANDOFF.md` — root 交接台账（后续派发必变）；仅上下文读取。
- `knowledge/generated/m4/release/index_pointer.json` — 当前指针（release_seq 2 / index_version b80e9cc0…）；仅上下文读取并与评测报告 provenance 比对一致。
- `knowledge/generated/m4/release/corpus_pointer.json` — 同上（corpus_version 9b660bc6…）。

## 10. Fingerprint details

### bytes

| 路径 | bytes |
|---|---|
| `docs/implementation/M4-02/m4_oracle_crosscheck.json` | 12766 |
| `docs/implementation/M4-06/execution_report.json` | 17723 |
| `docs/implementation/M4-06/execution_report.md` | 5311 |
| `docs/implementation/M4-06/m4_06_eval_report.json` | 31904 |
| `docs/implementation/M4-06/m4_06_eval_report.md` | 3806 |
| `docs/implementation/M4-06/m4_oracle_crosscheck_18case.json` | 12755 |
| `docs/implementation/M4-06/publication_scan.json` | 590 |
| `docs/implementation/M4-06/security_scan.json` | 200 |
| `docs/implementation/M4-06/tools/gen_report_v2.py` | 25159 |
| `docs/implementation/runtime/M4-06_review1_snapshot/manifest.json` | 3446 |
| `docs/implementation/runtime/M4_03_exact_reconstruction/m4_corpus_verify.original_sha_bytes.json` | 2113 |
| `docs/implementation/runtime/M4_semantic_label_support/cases.json` | 37649 |
| `evaluation/m4/g4_eval_runner.py` | 25266 |
| `scripts/smoke/m4_oracle_crosscheck.py` | 14273 |
| `tests/m4/test_g4_eval_metrics.py` | 7062 |

### 描述

| 路径 | 描述 |
|---|---|
| `docs/implementation/M4-02/m4_oracle_crosscheck.json` | M4-02 已批 18 case 工件（本轮未被覆写，原字节与原时间戳保持） |
| `docs/implementation/M4-06/execution_report.json` | M4-06 阶段执行报告 v2（本轮审定的执行者产物；root 指定版本） |
| `docs/implementation/M4-06/m4_06_eval_report.json` | M4-06 修真版 G4 收口评测报告（B-01/B-02 修正后） |
| `docs/implementation/M4-06/m4_oracle_crosscheck_18case.json` | 本轮 18 case 原脚本隔离实例输出（进入当前证据与数字门禁） |
| `docs/implementation/M4-06/superseded/review1_fix/execution_report.v1.json` | R1 所审 v1 执行报告原字节归档 |
| `docs/implementation/M4-06/superseded/review1_fix/m4_06_eval_report.v1.json` | R1 所审 v1 评测报告原字节归档（B-01 错误值历史原样保留） |
| `docs/implementation/M4-06/superseded/superseded_index.json` | 执行者侧 old→new 台账（记录 v1 错误值原样保留不倒写） |
| `docs/implementation/reviews/history/M4-06_review_1.json` | R1 审批原字节归档（不可变历史） |
| `docs/implementation/reviews/history/M4-06_review_1.md` | R1 审批原字节归档（不可变历史） |
| `docs/implementation/runtime/M4-06_review1_snapshot/manifest.json` | root 对初轮 06 报告/runner/tests 的完整原字节备份清单（11 件） |
| `docs/implementation/runtime/M4_06_independent_score_check_v2.json` | root 独立辅助第二实现 v2 复算（非本审批；输入已绑定修真版报告 a00adc85…） |
| `docs/implementation/runtime/M4_independent_oracles/oracles.json` | 独立源预计算 oracle（18 case，raw-CSV 口径，未连 Doris） |
| `docs/implementation/runtime/M4_pre_dispatch_protected_hashes.json` | D01-D07 保护基线（64 条目 / 62 路径） |
| `docs/implementation/runtime/M4_semantic_label_support/cases.json` | 冻结评测集（10 pair / 20 query / agent_assisted silver；human_confirmed=false） |
| `evaluation/m4/g4_eval_runner.py` | 被测 runner（B-01 修复于 aggregate()；B-02 修复于 request_accounting()） |
| `scripts/smoke/m4_oracle_crosscheck.py` | M4-02 已批 18 case 对照脚本（原 main 未改；本轮仅模块实例 OUT 重定向） |
| `tests/m4/test_g4_eval_metrics.py` | 指标单测 13 项（macro≠micro 手算 fixture / R1 不可变 20 题 51/60 回归 / 请求三分与短路用例 / 无 +2 硬编码） |

---

*本文件与 `docs/implementation/reviews/M4-06_review.json` 由同一数据源生成；JSON 为机器权威面（当前机器记录唯一权威），本 MD 为一致人读面。*
