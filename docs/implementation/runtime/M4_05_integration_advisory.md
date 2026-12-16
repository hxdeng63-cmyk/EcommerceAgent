# M4-05 集成指引：实际接口与最小补齐（advisory，未实施；不预批 04/05）

> 辅助只读核查。04 已提交 flash（hub4/sessionc9）审中；现状以实测为准：index_pointer seq=2、index_version `b80e9cc017a539b45734acf30163d13e4d8b812d4ec2e9da2fdb76eda8341cbe`、binding `57ab2c07…`、dataset `162c16d3d4de4b49b5b2ac6491170773`、expected_counts 800/800/800（knowledge/generated/m4/release/index_pointer.json:3-16）。**02 注册表静态 "m4-index-not-loaded" 不是当前版本**；当前版本以 index pointer + `review_index.load_index_mapping()` 激活态为准。

## 1) 全量统计：已有受控模板调用
- 入口：`m4_doris_client.render_template(name, params)`（:152-219，槽位白名单 :65-66）、`run_template`（:286）、`execute_m4(sql, row_cap=2000, timeout_s=60)`（:222-283，含前后快照漂移丢弃 :257-263）、比率 `high_precision_rate(bad, rated)`→None/高精度（:290-297）、`avg_4dp`（:300）。
- 模板/槽位/列：`m4_stats_cohort.sql` {CATEGORY_EXISTS_CLAUSE, EXTRA_CLAUSE}→eligible_orders/rated/unrated/bad_1_2_orders/avg_rep_score_raw/m13_eligible_orders/late(on_time)_orders_full/_rated/_unrated/late_bad/on_time_bad（order 级 delivered 群，:5-20）；`m4_m13_global.sql` 无槽→base_orders/delivered_total/missing_*(oracle 断言 96470/96478/8,0,0/late 6534)；`m4_m15_global.sql`→orders_with_representative/avg_rep_score_raw；`m4_stats_m13_split.sql`→按 late_group 分组同列；`m4_stats_by_month.sql`→purchase_ym 汇总；`m4_stats_global_all/delivered_valid`→全局单行。EXTRA_CLAUSE 支持 PURCHASE_YM/STATE_LIST/WINDOW（render :180-207）；多品类经 CATEGORY_EXISTS_CLAUSE EXISTS 去重（:166-179）。**bad/rated 全部是 rep_review_score_d04（订单 D04 代表评分）口径，不是逐条 raw review_score**。

## 2) 检索候选接口与冻结 20case 的差距
- `review_retrieval.build_candidates_sql(*, categories, states, purchase_ym, window_start, window_end, delivered_only, late_group, limit=1500)`（:74-119）+ `ReviewRetriever.candidates(**filters)`（:160-171，execute_m4 row_cap=1500/timeout_s=120）。支持：品类 EXISTS 去重、州 IN、单一 purchase_ym、半开 purchase_ts 窗、delivered_only→m13_eligible=1、late_group∈{late,on_time}；基线 `e.text_ready=1 AND review_score BETWEEN 1 AND 5`（:78）。
- 冻结 20case（cases.json structured_filter）需转换/补齐：**score_band bad(1-2)/mid(3)/good(4-5) 无参数**（需 e.review_score 区间，10/10 case 都带）；**logistics="other"（m13_eligible=0）不可表达**（P5，:109-113 仅 delivered/late/on_time）；月均为单值 ✓。注意口径：候选过滤用 evidence 的 **raw review_score**（评论文本所在评论），与统计的订单 D04 代表评分指标不互换——本 800 语料即代表评论行，两者数值一致但不许混写口径。
- 最小补齐（只建议，root 授权后实施）：04 正在 flash 审中，**勿改 build_candidates_sql**；05 在自有 CLI 内加薄包装（复用 execute_m4+白名单校验，拼 `e.review_score BETWEEN x AND y` 与 `o.m13_eligible = 0`），或待 04 pass 后 root 批准向 build_candidates_sql 增可选参。

## 3) 三个 count 分列（防分母污染）
- 索引小样候选：`ReviewRetriever.search` coverage={candidates, candidates_indexed, coverage_ratio, scope_statement}（:185-187）——**≤800 的已索引候选范围**。
- 全量候选评论数：同一过滤在 m4_v_review_evidence(_v2) 的 COUNT（review 级，不受 800 限制的证据面）；索引候选 ⊆ 全量候选。
- eligible/rated/unrated/bad 订单数：§1 统计模板（**订单级 D04 口径**）。三层禁止互当分母：结论差评率只允许订单级口径；文本引用只来自已验证 800 语料；若文本可用性字段未暴露对应关系，如实以全部评论数为分母并标注"已索引候选范围覆盖率"另列（search 已内建 scope_statement；text_ready=1 已在候选基线）。

## 4) 引用可信字段与一致性
- search 证据字段（:239-247）：review_key/order_id/raw_review_score/doc_id/chunk_id/content_sha256/similarity/vector_similarity/term_similarity；逐 chunk 回核失败即整体 fail-closed（unknown_document/chunk_mapping_mismatch/chunk_header_invalid/content_hash_or_key_mismatch/evidence_outside_candidates，:209-250）。**正文不随检索返回**：引用文本取 `load_verified_corpus()`（review_index.py:114-182，逐行 sha/键集/版本六重校验）的 `rows[rk].sanitized_text`；chunk 头行剥离已由 `parse_chunk_content`（:65）完成且 body sha==manifest。
- 检索前后三方快照（D6+corpus+index，:144-158/_assert_same :251-252）**只覆盖检索调用**；05 报告整体一致须再包一层：起止各取一次 `m4_release.corpus_snapshot/index_snapshot`+D6（`before_after_drift` :302），并把 provenance（corpus_version/index_version/dataset_id/d6 dv/快照 sha/seq=2）写入报告 JSON。

## 5) 边界与最小兼容升级（只建议）
- 0 候选：search 本地短路 `request_sent=False`+reason（:188-196）→05 报"无索引候选"，禁止当 0 相关；
- 0 分母：high_precision_rate=None（:290）+契约 empty_cohort_rule；
- 任组 rated<30：契约 low_n_rule→exploratory 标记必须出现在报告（含 late/on_time 两组各自全组人数，late_on_time_display_rule）。
- 升级项＝§2 的 score_band/other 过滤薄包装 + exploratory 报告字段；其余零改动（不动 02 已批文件、不重建 800 索引）。

## 6) 可复用问题 ID 与 oracle
- 检索冒烟：冻结 20case 的 P1（bad/late/2018-03，候选 16/相关 2）、P4（bad/on_time/2017-11，10/5）、P8（good/late，25/4）——candidate_keys/relevant_keys 已冻结于 cases.json，05 只消费不改标签；SQL 候选数应与冻结候选数一致（同语料宇宙），不一致即 fail-closed。
- 统计冒烟：复用 18-case oracle（m4_oracle_crosscheck，C11 硬断言）与 m4_m13_global/m4_stats_m13_split 已发布值（96470/96478/8,0,0/6534），交叉核对 by_month 求和==split==global；**不生成新企业事实，不先写业务报告**。

结论：以上全部为未实施建议；接口现状与差距以本回合实读为准，不预批 04/05。
