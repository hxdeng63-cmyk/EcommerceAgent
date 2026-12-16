# M6-B2 revision1 独立审批（review_id=M6-B2-review-1）

- reviewer_session `session-cc8eb927-dd3c-4f36-b519-df74dcfee266`（actual_turn=3，native pro，yijing/glm-5.4）；producer `session-c77b0dfa-e892-458b-9dc0-ae5e717486b6` actual3 已停写
- scope `cc5d76fbf85f9c111c56677bf6617375a59511686d35f3dd6fc6a650db492eb0`；stopped_manifest `3eeaef00f1f1cff0801029b7cdc7a3b7b332b7abb0202356ebad775b35ceb3f3`；report `e9fd54d81140734b55985e1fd43bdb2964481edada49ae7978af5c9a4b91a08a`

## 结论：**FAIL**（implementation_approved=false；standalone_tools_approved=["sales_decomp"]）
blocking_findings=1；non_blocking_findings=12。default_integration/default_activation/local_release_approved/full_project_complete=false；root 独自签字。

## 阻断发现 B-1：评价类指标不可观察于 as_of（logistics_compare / anomaly_scan 偷入未来评价）
- 两模板经已签视图 `m4_v_order_scope.rep_review_score_d04`（**全历史**代表评分）/ 全量评价排名取 rated/bad，正文**无任何评价时间过滤**，却声明 "nothing after as_of is read" / "no future leakage"；envelope `window.no_future_leakage` 只断言 purchase/delivery 截止。
- 独立证据（原始行 Python 复算，非复用 root 探针）：窗 [2016-09-15, 2016-12-15)（作者自己的小样本证据运行）全历史评分 = 工具值 on_time 262/259/42、late 3/3/2；仅用 as_of 可观察评价 → on_time 262/**257**/42（2 单评价创建于 as_of 之后），**15 单回答时间 ≥ as_of**（首条 2016-12-16 11:07:22）。anomaly 历史 as_of=2017-06-01 时窗内订单有 1313 条评价创建于 as_of 之后会泄入 review 指标。
- 对作者证据的影响：仅 `logistics_compare_small_sample.json` 受影响；其余 4 份 as_of=2018-12-01（最晚评价创建 2018-08-31 00:00:00、最晚回答 2018-10-29 12:27:35，均早于 as_of）不受影响；sales_decomp 无评价依赖。
- 受影响输出：logistics 的 rated/bad/rate/Wilson/pp/差值/exploratory；anomaly 的 rated/bad/bad_review_rate/avg_rep_score/review_rows_valid/orders_with_review 及由其派生的候选解释。
- 要求：revision2 必须让所有评价派生量按 as_of 可观察（至少排除 review_creation_date ≥ as_of 的评价，并明确回答时间 ≥ as_of 对 D04 代表排序的处理；全历史视图不能作为 as_of 可观察评分来源），修正模板/envelope 声明，重跑小样本与历史 as_of 证据。与 root 的 temporal hold 一致。

## 已核验（C-1..C-6）
- 冻结：B2 files 29/29、immutable 2163/2163、external 16/16、source_hashes 7/7；B1 树除 3 个授权演进源外 35/35 原样、B1 五模板与其余测试字节不变；归档原字节 SHA = B1 冻结值；误写文件不存在；审批末 live 源仍等于停止清单。B1 immutable 2123/2124（root 台账 u3_status.json 由 root 重钉）。
- 独立真库核验 **83/83**（12 条自写控制 SQL + 原始行 Python 复算；6 项合成 fixture 单列）：物流两组 total/rated/bad 与 D04 代表评分 Python 复算全等，Wilson 逐组复算 <1e-12，差值 pp 精确；as_of 半开（2016-12-15 13:35:55 同日排除、推一天恰纳入）；真实边界 k=0（hi=z²/(n+z²)）与 k=n（lo=n/(n+z²)）、空窗 None；异常 23 月 × 21 指标 483 格全等，5 指标 median/MAD/阈值/判定全等，常量基线 n_states → 不可判定，基线不可用显式，不完整月排除；销售 70 键逐键效应精确相等，两期总额与独立 items SQL 相等，Δ=Σ贡献+Σ残差（prec50 末位），新 3/失 1/UNKNOWN(-1)/葡语原标签(0) 显式，零基期全归 new。
- 负向（零真库连接）：自由 sql/db/path/阈值、枚举/窗口/月份/期间拒绝、视图定义漂移 `dependency_drift`、DV 漂移、模板篡改（dim_category/dim_product、DELETE）`guard_rejected`、篡改控制行 `control_mismatch`、越权 profile_path `factory_not_ready`；CLI 文件模式拒绝覆盖冻结 B1 证据（exit 2、SHA 不变）。
- 作者测试 **74/74**（B1 31+20、B2 23）OK、0 跳过；B1 测试改动仅把 B1 专属断言限定到 B1 五模板（断言体未删未弱化）。
- CLI 真实子进程 ×2（stdout，无 BOM）：sales_decomp exit 0 数值一致；anomaly 基线不可用 exit 2。

## 非阻断发现
- **NB-1** The five CLI evidence JSON files begin with a UTF-8 BOM (PowerShell capture); json.load(..., encoding='utf-8') raises JSONDecodeError, utf-8-sig parses（low (evidence readability)）
- **NB-2** services/sql/cand/m4_order_scope.sql (signed view definition) is pinned at runtime by DEPENDENCY_WITNESSES but absent from the B2 scope/manifest immutable witness maps（low (freeze coverage, root side)）
- **NB-3** rows_sha256 is not reproducible across runs for GROUP BY statements without ORDER BY (sales 2/6, anomaly 6/9 differ from the author's evidence on rerun; physical row order differs)（low (reproducibility)）
- **NB-4** connection_factory injection seam is still unflagged in envelopes for the new tools（low）
- **NB-5** robust_rule raises TypeError when a baseline month has an undefined (None) metric value; run_tool would surface this as internal_error instead of an explicit status（low (robustness)）
- **NB-6** No live instance on this DW for: orders>0 with rated=0, low_sample (0<orders<30) with an available baseline, m13 exclusion reasons (all 96,470 observable orders eligible), a present_both category with qty==0（info）
- **NB-7** guard() uses one global 7-object whitelist for every tool (including B1 tools); B1 templates are byte-identical to the B1 freeze and still reference only their 4 objects（info）
- **NB-8** Author-disclosed stray write services/sql/sales_decomp.sql (new file, deleted in the same step)（info）
- **NB-9** B1 immutable map matches 2123/2124: docs/implementation/runtime/u3_status.json (root ledger) was re-pinned by root in the B2 scope to its current bytes（info）
- **NB-10** Concurrent root activity observed during the review (outside the frozen set; not written by the reviewer)（info）
- **NB-11** CLI file mode is still hard-wired to the frozen M6-B1 output dirs; B2 added refuse-to-overwrite (verified: exit 2, frozen file sha unchanged)（info (carried from B1 NB-1, B5)）
- **NB-12** zero_amount_period class also labels new/lost categories (absent side has amount 0 by construction)（info）

## 限制
- L-1 CLI file mode (--out-dir) was not executed against any writable target: its only allowed targets are the frozen M6-B1 dirs (B5). Stdout mode was verified with two real OS subprocesses (sales_decomp exit 0; anomaly_scan baseline_unavailable exit 2) and in-process main() calls; file-mode refuse-to-overwrite was verified on an existing frozen file (exit 2, sha unchanged).
- L-2 Synthetic fixture checks (6 of 83) are pure-function property tests, not real SQL; real-DW checks used 12 reviewer control SQL statements plus raw-row Python recomputation (orders/reviews/items/payments/bridge/customers) so that neither the signed view nor the templates were trusted.
- L-3 The as_of-observable rating rule used in the temporal probe (only reviews with review_creation_date < as_of; an answer dated >= as_of counts as unanswered at as_of) is the reviewer's reading of 'observable at as_of'. The exact repair rule belongs to revision 2; any correct rule must exclude reviews created after as_of, which the current templates do not.
- L-4 No live instance on this DW for several boundary paths (rated=0 with orders>0; low_sample with an available baseline; m13 exclusion reasons; present_both category with qty==0) — see NB-6.
- L-5 Reviewer control SQL went through the signed sql_guard and the signed f92 readonly factory (same account); the SQL text is independent, the transport and credentials are not. Zero write statements, zero real-DB writes, no service/model/RF/HTTP/plugin changes.
- L-6 The author's three test files were run in-process (unittest; pytest is not installed) to respect the 2-child cap; they were not OS subprocesses under the reviewer (the author's logs show 2 child processes, 51 + 23).
- L-7 Reviewer's own script iterations: several failed runs occurred while developing the reviewer scripts (reviewer bugs: reserved-word alias, keyword args inside tuples, wrong envelope keys, control-row detection order, exact equality on prec-50 sums, over-strict expected refusal codes, non-deterministic set ordering). All were corrected; final runs are 83/83 and 8/8, and result files were proven byte-identical across repeated runs before fingerprinting.
- L-8 Not run (out of scope): whole 20/48, KB publish, 800 retrieval, default chat/FactRef wiring (B5).
- L-9 Concurrent root activity was observed during the review (r1 source archive, temporal hold record, COMMANDER.md/HANDOFF.md); none of it is in the frozen set and none was written by the reviewer. The reviewer read the hold record read-only to understand the concern, then confirmed it independently.
- L-10 The reviewer's CLI subprocess envelopes differ from the author's evidence only in rows_sha256 / physical row order of unordered GROUP BY statements (NB-3).

## 指纹
唯一 path→sha256 共 88 行（不含 review.json/review.md/fingerprints/evidence_manifest 自引用）；所有复跑在登记前完成，结果文件已验证跨运行字节一致。
