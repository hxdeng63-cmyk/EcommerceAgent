# M6-B2 revision2 独立复审（review_id=M6-B2-review-2）

- reviewer_session `session-cc8eb927-dd3c-4f36-b519-df74dcfee266`（actual_turn=4，native pro，yijing/glm-5.4）；producer `session-c77b0dfa-e892-458b-9dc0-ae5e717486b6` actual4 已停写
- scope `644641f4c1423ccc63b0973f407e0f92301442ef4c49a0f5b09480704a98c62e`；stopped_manifest `5c3620400d1dcb22326c67455f247374de11df3676877bb32001e7e54fc48cd5`；report `f80975e61d953cc89b7de600fb5c844d1e28580605471a5b39d409f61f287d89`
- 前轮 r1 FAIL（`independent_review_v1/review.json` sha `005d5455…`）与其 88 条指纹原件冻结不变（84 条字节一致；变化的 4 条恰是 4 个授权演进源，其 r1 字节已归档）

## 结论：**PASS**（implementation_approved=true；standalone_tools_approved=["logistics_compare", "anomaly_scan", "sales_decomp"]）
blocking_findings=0。root 单独签收并决定是否解除历史 hold。四个 default/release 标志均 false。

## B-1 / NB-4 / NB-5 处置
- **B-1 RESOLVED**：按 root 明示事件规则（creation 与 answer 均已知、creation≤answer、两者严格 < as_of 00:00:00；资格过滤先于 D04 排序）从原始行 Python 重算：
  - 物流 2016-12-15：on_time 262/**244**/40、late 3/3/2（r1 为 259/42：15 条未来事件被排除并计数；observed+valid 247 = 244+3）；最大可观察回答 2016-12-14 15:30:14；最早未来回答 2016-12-15 19:57:06。
  - 物流 2018-01-01：on_time 39432/38599/3516、late 1765/1685/963；未来事件 626 行/622 单；真实精确午夜创建事件 5 条被严格排除（answer 恰在午夜无真实实例）。
  - 物流 2017-06-01：同样一致，午夜创建事件 >0。全窗 2018-12-01：与 r1 证据完全相等（DW 无 2018-12-01 后评价，所有行仍合格）。
  - 异常 2017-06-01（目标 2017-05）：8 个月 × 22 格 = 176 格零差异；基线池 7（2016-11 无可观察订单）→ 取 6；5 指标/12 协变量 robust_z_mad_v2 全等；2018-12-01 全窗评价派生格与 r1 相等。
  - 模板：不再读视图评分字段；资格谓词在排名子查询内；声明已改为"INCLUDING REVIEWS"；视图仅用于订单/物流维度。工具的 Python 镜像在 98,673 个有评价的真实订单上与我的实现零差异。
- **NB-4 RESOLVED**：注入工厂 → `connection_factory_injected=true`、`provenance_source` 含 SYNTHETIC、`data_provenance=injected_connection_factory:SYNTHETIC`（成功与受控拒绝路径均带）；真实入口 → `readonly_factory:REAL_DW`；6 份证据全部 REAL_DW；CLI 无法注入；provenance 不能经参数伪造。
- **NB-5 RESOLVED**：None 剔除并计数，<3 有效 → `baseline_unavailable`/anomaly null；常量 MAD 与 None 目标语义保留；在真实异常运行中向一个协变量基线注入 None → 显式不可用（有效 2/丢弃 4），非 internal_error，且不进入候选解释。

## 已核验（C-1..C-5）
- 冻结：r2 files 30/30、immutable 2293/2293、external 21/21、source_hashes 7/7；r1 文件减 4 个演进源 25/25、r1 immutable 2163/2163 原样；R1 七源与 B1 三源归档字节精确；视图 SQL 已入 root scope/manifest 见证（NB-2 RESOLVED）；r2 证据 7 份无 BOM 且严格 JSON 可解析（NB-1 RESOLVED），r1 五份 BOM 原件保留；子进程/测试阶段仓库零写入；审批末 live 源仍等于停止清单。
- 独立真库 **74/74**（7 条控制 SQL + 原始行 Python 重算；21 项合成检查单列）：B1 与 sales 的函数/常量 AST 与 r1 归档完全一致（仅 robust_rule/assemble_months/_run_tool/_logistics/_anomaly/run_tool 及 ANOMALY_RULE/COVARIATES/__all__ 改变，新增 REVIEW_EVENT_POLICY/RULE_VERSION_BY_TOOL/两个镜像函数）；sales SQL/CLI/B1 模板/B1 测试字节不变；rfm smoke 与 sales 金额等于 B1/r1；参数/守卫/漂移负向全部零连接拒绝。
- 测试 **75/75**（B1 31+20 不变；ops 23→24）OK、0 跳过；CLI 真实子进程 ×2（stdout 无 BOM）与作者证据业务键完全相等。

## 非阻断（carried/new）
- **NB-3**（carried） rows_sha256 not reproducible for GROUP BY statements without ORDER BY (this review: 5/6 logistics, 5/12 anomaly statements differ from the author's evidence; business keys and series identical)（low (B5)）
- **NB-6**（carried） No live instance for rated=0 with orders>0, low_sample with available baseline, m13 exclusion reasons, present_both qty==0; additionally unknown_timestamp / date_contradiction exclusions and an answer exactly at midnight have NO real instance (all 99,224 review rows have both timestamps known and consistent)（info）
- **NB-7**（carried） guard() uses one global 7-object whitelist for all tools（info）
- **NB-8**（carried） r1 stray write incident (deleted in-step) — nothing new this revision（info）
- **NB-9**（carried） root ledger u3_status.json re-pinned by root; r1 immutable 2163/2163 still byte-identical（info）
- **NB-10**（carried） Concurrent root activity possible; this review observed zero repo changes during its child/test phase and an identical freeze result at the end（info）
- **NB-11**（carried） CLI file mode still hard-wired to the frozen M6-B1 dirs; refuse-to-overwrite verified (exit 2, sha unchanged)（info (B5)）
- **NB-12**（carried） zero_amount_period class also labels new/lost categories（info）
- **NB-N1**（new） The tool's Python mirror select_representative raises TypeError for a score_valid=1 row with a NULL score (SQL production path would count it rated-not-bad); no such row on this DW (0)（info）
- **NB-N2**（new） Anomaly at as_of 2017-06-01: month 2016-11 has no observable delivered orders, so the baseline pool is 7 months and the 6 used months are 2016-10, 2016-12..2017-04 (tool correct; the gap is real, consistent with the B1 cohort gap)（info）

## 限制
- L-1 CLI file mode (--out-dir) was not executed against any writable target (frozen M6-B1 dirs, B5); stdout mode verified with two real OS subprocesses (logistics 2016-12-15, anomaly 2017-06-01; no BOM) and file-mode refuse-to-overwrite verified on an existing frozen file (exit 2, sha unchanged).
- L-2 Of 74 checks, 21 are synthetic (pure-function property tests, the tool's Python mirror, and the injected-factory seam); real-DW evidence comes from 7 reviewer control SQL statements plus raw-row Python recomputation (orders/reviews/items/payments/bridge/customers). unknown_timestamp, date_contradiction and an answer exactly at midnight have no real instance on this DW and are covered by synthetic fixtures only.
- L-3 The reviewer's r1 temporary probe rule (creation<as_of with a future answer treated as unanswered) was NOT reused as a gold standard; every r2 number was recomputed under the root's explicit event rule and compared with the tool.
- L-4 Reviewer's own script iterations: several failed runs occurred while developing the reviewer scripts (reviewer bugs: wrong template key names, a date object passed where a string is required, envelope/groups mix-up, a hardcoded baseline list that ignored the 2016-11 gap, candidate-explanation semantics, an indexing slip, a guard-incompatible integrity SQL). All were corrected; the final run is 74/74 and byte-identical across three runs.
- L-5 The author's three test files were run in-process (unittest; pytest is not installed) to respect the 2-child cap; they were not OS subprocesses under the reviewer.
- L-6 rows_sha256 of unordered GROUP BY statements is not reproducible across runs (NB-3 retained for B5); business content was compared instead.
- L-7 Not run (out of scope): whole 20/48, KB publish, 800 retrieval, default chat/FactRef wiring (B5). No service/model/RF/HTTP/plugin changes; zero real-DB writes.
- L-8 Reviewer control SQL went through the signed sql_guard and the signed f92 readonly factory; the SQL text is independent, the transport and credentials are not.

## 指纹
唯一 path→sha256 共 100 行（不含自身）；全部复跑在登记前完成，结果文件跨运行字节一致。
