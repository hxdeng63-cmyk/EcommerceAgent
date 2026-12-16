# M4-05 报告层反例检查建议（audit advisory；未实施、非审批结论）

> 独立辅助者只读产出。依据当前服务源码实读（SHA 见 JSON `source_shas`，实钟 `created_at_utc`）。**建议≠通过结论、≠自造测试结果、≠审批**；root 将适用点交正式执行者与独立审批者。与 M4_05_integration_advisory（json d83e2b97…）互补不重复：那是接口/集成面，本稿是报告产出层的"坏报告该被拒绝"检查点。最多 8 条，每条含 触发/正确行为/接口或最小 fake 注入点。

## A1｜订单统计口径 vs raw score 证据口径混淆
- **触发**：报告把 late/on_time 差评率（必须出自 `m4_stats_cohort.sql` 订单级 `rep_review_score_d04` 列，services/sql/m4_stats_cohort.sql:5-20）与检索引用 chunk 的 `raw_review_score`（review_retrieval.py:241）混在一个比例里，或用引用条数当差评计数。
- **正确行为**：比率仅由 `m4_doris_client.high_precision_rate(bad, rated)`（m4_doris_client.py:290-297）从订单 cohort 列计算；证据区只列清单（每条带 raw_review_score 字段），不参与任何比率；两区各自标注口径（订单 D04 代表评分 / 单条 raw 评分）。
- **fake 注入点**：stub `ReviewRetriever.search` 返回全部 score=5 的证据、同时 cohort 桩给 bad>0——报告层若从证据推比率即违规；断言报告无"引用差评率"字段。

## A2｜全量分母 vs 800 已索引样本分母
- **触发**：以 ≤800 作语料级覆盖率/召回式百分比；或把全量候选 COUNT 与候选∩已索引混写。
- **正确行为**：三数分列（integr. advisory §3）：①`search` coverage {candidates, candidates_indexed, coverage_ratio, scope_statement}（review_retrieval.py:185-187，scope_statement 原文逐字保留"已索引候选范围 TopK"）；②同过滤全量候选 COUNT（evidence 视图 execute_m4 面）；③订单 cohort（§A1）。禁止任何"1200 条评论中 X% 被恢复"式表述。
- **fake 注入点**：stub `candidates()` 返回 1200 key、mapping 仅覆盖 300 → 断言报告呈现 300/1200 的 indexed-scope 覆盖且无全量百分比。

## A3｜报告开始↔结束 pointer/D6 版本漂移
- **触发**：报告生成跨时段，gate/pointer/journal/D6 在首个快照后被他人推进（04 复跑即曾覆写 03 文件——现实先例）。
- **正确行为**：整份报告包进快照对——`m4_release.corpus_snapshot/index_snapshot`（m4_release.py:211/221）+ D6 `snapshot_versions`，`before_after_drift`（:302-312）任一不等即拒绝发布；provenance（corpus_version/index_version/release_seq/binding_sha256/d6 dv/快照 sha）写入报告 JSON（同 review_retrieval._assert_same 语义 :152-158）。
- **fake 注入点**：fixture release_dir（临时目录拷贝）在两次读取间改 corpus pointer 字节 → 断言 CLI 抛 STATE_DRIFT 类拒绝而非输出报告。

## A4｜部分检索失败后的输出规则
- **触发**：回核 violations 非空 → `RETRIEVAL_EVIDENCE_FAILCLOSED`（review_retrieval.py:248-250）；或传输层 `TransportUnknownOutcome`/`TransportError` 抛出。正确行为是**整份报告 fail-closed**，无"尽力而为的残缺报告"。
- **正确行为**：CLI 顶层 catch CorpusRefused/TransportError → 报告 status=failed + code + 违规计数留审计线索，不发布任何业务结论；不得静默丢弃违规证据后继续出文。
- **fake 注入点**：fake Document 混入一条头行漂移 chunk（parse_chunk_content 失败）+ 若干合法 chunk → 断言 abort 且输出仅含 failed 元数据。

## A5｜空候选 / 低 n / 零分母
- **触发**：`candidates()==[]`（search 本地短路 request_sent=False+reason，:188-196）；late/on_time 任组 rated<30（cohort 列 late_rated/on_time_rated，cohort.sql:17-18，契约 low_n_rule）；rated=0 → rate=None（:290-297）。
- **正确行为**：空候选 → 报告明确"无索引候选"节，禁止任何 recall/coverage 数值；rated<30 → 两组各自全组人数+exploratory 标记强制呈现（late_on_time_display_rule）；rate None 渲染为 null，不得显示 0.00%。
- **fake 注入点**：stats 桩返回 rated_orders=0 与两组 <30 → 断言出现 exploratory 与 null，无 0.00。

## A6｜评论原文与引用 hash 绑定
- **触发**：报告引用某 review_key 的 PT 原文，但文本 ≠ `load_verified_corpus()` 的 `rows[rk].sanitized_text`，或 sha ≠ 证据 `content_sha256`（== manifest `sanitized_text_sha256`，review_index.py:162-164）。
- **正确行为**：每条引用带 {review_key, content_sha256, corpus_version}；**渲染时**再验 `chunk_body_sha256`/manifest sha（不只依赖检索时刻），不符 → fail-closed。
- **fake 注入点**：corpus 桩改写 sanitized_text 但 manifest sha 不变 → 渲染器必须拒绝该引用（不得输出旧 hash 配新文本）。

## A7｜引用里的过期 index_version / 未激活索引
- **触发**：报告写入早前会话变量中的 index_version，或索引未激活仍出文。
- **正确行为**：index_version 必须在报告快照对内取自 `load_index_mapping()` active 态（review_index.py:223-227）并与当前 index_pointer（seq=2 `b80e9cc0…`/binding `57ab2c07…`）一致；mapping active=False → 拒绝（INDEX_NOT_ACTIVE，:130-132）。
- **fake 注入点**：fixture mapping active=False → CLI 拒绝输出，不得渲染"index=unknown"。

## A8｜统计模板静默失败冒充零值
- **触发**：`render_template` TEMPLATE_PARAM_UNKNOWN/TEMPLATE_UNFILLED（m4_doris_client.py:162-164/:216-218）或 `execute_m4` EXECUTE_FAILED（:244-246）被 CLI 吞掉后以 0 填表。
- **正确行为**：模板/执行异常逐层传播；报告严禁把失败查询渲染成"0 单/0 评分"；failed 查询必须整报告 fail-closed 或显式 failed 状态。
- **fake 注入点**：以未知参数键（如 SCORE_BAND）调 render_template → 必须 CorpusRefused；CLI catch 后不得默认 0。

## 边界
本稿为建议检查点清单，无测试运行、无检索调用、未看 silver 检索输出；fake 注入点均为最小 stub 描述（未实现）。现状事实：`scripts/indexing/m4_build_index.py` 当前 SHA `4c9ffd2e…`（与上轮隔离补丁副本一致，主 pro 已合并——仅记录，非本辅助行为/非审批）。
