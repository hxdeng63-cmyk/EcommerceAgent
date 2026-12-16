# M6-B2 revision2 实施报告（修复独审 B-1 / NB-4 / NB-5）

- producer_session `session-c77b0dfa-e892-458b-9dc0-ae5e717486b6`  actual_turn 4  revision 2（DSH-pro / yijing glm-5.4，r1 同作者）
- implemented: **true**  ready_for_review: **true**  stopped_writing: **true**  self_approved: false  default_integration: false  default_activation: false  local_release_approved: false  full_project_complete: false
- 前序失败：独审 r1 verdict=**fail**（blocking ['B-1']；NB ['NB-1', 'NB-2', 'NB-3', 'NB-4', 'NB-5', 'NB-6', 'NB-7', 'NB-8', 'NB-9', 'NB-10', 'NB-11', 'NB-12']），root disposition **fail**；失败原件与 r1 源字节均只读保留。
- 范围：`M6-B2_revision2_scope_and_ownership.json`（sha `644641f4c1423ccc…`）；仅演进 4 个既有文件（见下表 pre/post）；new_files 0；写域两个全新 revision2 目录；范围外写入 0。
- 接口预检：依赖见证 7/7（含 root 本轮补入 scope 的视图 SQL 见证 NB-2）；B1 25 条 + B2 24 条渲染语句全部过既有守卫；对象 ⊆ f92 十对象；只读文件（CLI、sales SQL、B1 两组测试、视图 SQL、r1 证据）字节未变。

## 源演进（4 文件）
| 文件 | r1 sha256（root 归档） | r2 sha256 |
|---|---|---|
| `services/analysis_surface.py` | `a4d881c8ae41f135…` | `4e8fbe58ac0e5fc4…` |
| `services/sql/analysis_logistics_compare.sql` | `92a7e775e1eac488…` | `1a2f292a3a01c74c…` |
| `services/sql/analysis_anomaly_scan.sql` | `b1edee1286e18456…` | `917ccd0caadf66c1…` |
| `tests/test_ops_analysis_tools.py` | `ed0f05d9c7bfb4cc…` | `cf7f86f9c8827778…` |

## 修复映射
- **B-1**：logistics_compare + anomaly_scan: review_event_v1 applied before D04 ranking; view score fields no longer read; template/envelope claims corrected (window.no_future_leakage now names reviews); historical cutoffs re-run with independent controls
- **NB-4**：injected connection_factory flagged additively in every envelope (refusal and success); real entry marked distinctly; B1 numeric contracts unchanged
- **NB-5**：robust_z_mad_v2 None-safe; effective baseline_n_valid per metric; <3 valid -> explicit unavailable, no anomaly/explanations
- **NB-2**：view SQL witness added by root to the revision2 scope (immutable_source_witnesses); pinned at runtime by DEPENDENCY_WITNESSES
- **NB-1**：new evidence UTF-8 without BOM (verified); original BOM files preserved untouched
- NB-3 / NB-11 → B5；NB-6/7/8/9/10/12 保留（info）。
- 规则版本：logistics_compare 与 anomaly_scan → `analysis_rules_v2`；B1 五工具与 sales_decomp 保持 `analysis_rules_v1`（含义不变）。

## review_event_v1（评论事件可观察规则）
- review_creation_date AND review_answer_timestamp both known AND creation <= answer AND both strictly < as_of 00:00:00
- 已知时间 = 响应（answer）事件时间；问卷创建时间不是评分已知时间（本 DW 创建时间为日期粒度：99139/99224 行落在午夜）。
- 资格过滤先于已签 D04 排序 → 早的合格 answer 不会被晚的未来 answer 遮住；未知/矛盾/未来事件显式计数；视图只保留订单/物流维度用途。

## 真实 DW 结果（stdout 模式 CLI；每条语句先守卫后执行；数字均来自 evidence）
### logistics_compare（rule analysis_rules_v2）
- as_of 2016-12-15（start 2016-09-15）：on_time 262 单 / rated 244 / unrated 18 / bad 40 → 0.16（Wilson95 [0.1228, 0.2155]）；late 3/3/2 → 0.67；差值 50.27 pp；exploratory=True；排除 {'future_event/valid_score': {'n_review_rows': 15, 'n_orders': 15}, 'observed/valid_score': {'n_review_rows': 249, 'n_orders': 247}}。
- as_of 2018-01-01：on_time 39432/38599 / bad 3516 → 0.09；late 1765/1685 / bad 963 → 0.57；差值 48.04 pp；排除 {'future_event/valid_score': {'n_review_rows': 626, 'n_orders': 622}, 'observed/valid_score': {'n_review_rows': 40587, 'n_orders': 40284}}；真实精确午夜创建事件 5 条（answer 恰在午夜 0 条）。
- 全窗 2018-12-01：on_time 89936/89443/8289，late 6534/6381/3983 —— 与 r1 完全相等（DW 无 2018-12-01 后评论，所有行仍合格）。
- r1 小样本证据（rated 259）被本规则取代：on_time rated 244，r1 used whole-history view scores: 15 orders carried answers dated after as_of 2016-12-15 (future_event, excluded and counted); order population unchanged (262/3)。
### anomaly_scan（rule analysis_rules_v2）
- as_of 2017-06-01，目标 2017-05，基线 ['2016-10', '2016-12', '2017-01', '2017-02', '2017-03', '2017-04']：各指标有效基线 {'delivered_orders': 6, 'delivered_amount': 6, 'avg_item_price': 6, 'late_rate': 6, 'bad_review_rate': 6}；anomalies=[]；排除 {'future_event/valid_score': {'n_review_rows': 505, 'n_orders': 502}, 'observed/valid_score': {'n_review_rows': 9378, 'n_orders': 9322}}。
- 全窗 2018-12-01，目标 2017-11：anomalies=['delivered_orders', 'delivered_amount', 'late_rate', 'bad_review_rate']（与 r1 相等）；候选解释（可观察协变量，非因果）=['avg_rep_score', 'item_rows', 'n_products', 'orders_with_payment', 'orders_with_review', 'payment_rows', 'review_rows_any', 'review_rows_valid']。
### sales_decomp（不变）
- rule analysis_rules_v1；金额 {'amount_a': '1713681.26', 'amount_b': '1751082.13', 'delta': '37400.87000000'}，与 r1 相等；SQL SHA 未变。

## 测试
- 受影响 B1 两组 51 + ops 24 = 75 tests OK，0 skip；恰 2 子进程、600s 硬期限、无嵌套、-B 无 pycache。
- synthetic fixtures（明确标注）：late future answer does not shadow earlier eligible answer (B-1 core)；NULL creation / NULL answer -> unknown_timestamp；creation > answer -> date_contradiction；answer exactly at as_of 00:00:00 -> excluded; last second before -> included；creation exactly at midnight -> excluded；only invalid-score events -> observed but unrated (not 0)；D04 ordering among eligible only (latest answer, review_key DESC tie)；robust_rule None baseline: not TypeError, not zero; <3 valid -> unavailable; constant MAD; empty target；NB-4 injected factory: refusal and scripted success both flagged SYNTHETIC；zero rated -> rate/Wilson NULL
- 真库独立控制：log_groups vs anti-join control per group (every run)；observed valid-score orders == Σ rated (every run)；Python mirror cross-check at 2016-12-15: raw review rows fetched by hand SQL → review_event_v1 mirror → per-group rated/bad == tool；anomaly target month orders/amount/item rows == independent control; per-month rated<=orders, bad<=rated；real midnight witnesses: creation-at-midnight at 2018-01-01 (5) and 2017-06-01 (157); answer-at-midnight none (synthetic only)；sales amounts unchanged vs r1

## 如实列出：运行中真实失败与修复

- ops tests first run: 4 failures — (a) static assertion read the template header comment (rep_review_score_d04 named in prose) → body-only check; (b) my tie expectation was wrong (review_key DESC → k3 wins) → mirror was right; (c) assumed min_future_answer == midnight → real exact-midnight rows are creation-side (date-granular creation) → boundary witness split into creation/answer; (d) injected fake factory written as a class with __call__ (not callable) → function object
- second run: 1 failure — structural assertion assumed WHERE precedes ROW_NUMBER in text (SQL has ROW_NUMBER in the SELECT list) → assert predicates precede 'rn = 1'
- template refinement during the same step: log/an_review_boundary split n_exact_midnight into n_creation_eq_asof / n_answer_eq_asof + date-granular share (witness precision, no business rule change)

## 未完成 / 不声称

- default chat / FactRef wiring NOT done (B5); no activation, release or git commit; 8774/8772 untouched
- NB-3 (deterministic rows_sha256 for unordered GROUP BY) and NB-11/NB-1 (CLI file mode hard-wired to frozen dirs) deferred to B5; CLI untouched this revision
- an answer exactly at as_of midnight has no real instance in this DW (creation is date-granular) → covered by synthetic fixture only, not claimed as real coverage
- no real instance of rated=0 with orders>0, low_sample with available baseline, m13 exclusion reasons, present_both qty==0 (NB-6 retained; synthetic/identity only)
- the reviewer's/root's probe numbers were used only to locate cutoffs; all reported numbers are recomputed by this implementation's SQL and reconciled by its independent controls

## 副作用
- 真库写入 0；8774/8772 未触碰；无 git/安装/全局设置；私有 profile 未读/打印/复制/哈希；MCP resource 0；ssh 0；模型/HTTP/RF 0；pycache 0；新证据 UTF-8 无 BOM（旧 BOM 件未重写）。

证据清单 `evidence_manifest.json`（path→64hex，无自引用）；合同 `contracts.json`/`contracts.md`。
