# M6-B1 revision2 独立审批（review_id=M6-B1-review-1）

- reviewer_session: `session-cc8eb927-dd3c-4f36-b519-df74dcfee266`（actual_turn=1，native_tier=pro，yijing/glm-5.4，job=hub-2-mxowe6vt）
- producer_session: `session-c77b0dfa-e892-458b-9dc0-ae5e717486b6`（actual_turn=2，已停写）；旧合同作者 `session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869` 与本审批无关
- scope_sha256=`b426dea2231bc9693f98ac3349674234e79b52b543eccfbdbdbbfdb553fb229d`；stopped_manifest_sha256=`9ccb8cede5efe18514c14388ca491e47a5af48fd72c5cb08bb8c050a6501b176`；report_sha256=`a05dc00f27fbadb7d5ca72d554035a51dfb27a69af617d699c792a0ea9021f86`

## 结论：**PASS**（implementation_approved=True；standalone_tools_approved=['rfm_segment', 'customer_cohort_retention', 'abc_product', 'abc_category', 'abc_seller']）
blocking_findings=0；non_blocking_findings=7。default_integration/default_activation/local_release_approved/full_project_complete 均为 false；root 独自签字。

## 冻结与写域（C-1）
stopped manifest `files` 38/38、immutable 2124/2124、external 16/16、source_hashes 9/9 全部逐项 SHA 匹配（审批结束后复跑仍全匹配）；scope↔manifest 见证映射一致；manifest 文件无越域。审批全程前后树快照：无新增/删除文件，`__pycache__` 目录与文件数不变（10/10），所有子进程 `-B`+PYTHONDONTWRITEBYTECODE、TEMP/TMP 指向自有工作根。唯一观察到的变化是非冻结的 root 记账文件 `MC_ROOT_NEXT.json`（非本审批者写入，见 NB-7）。

## 真实数据独立核验（C-2：149/149 项，37 条自写控制 SQL，经既有 f92 只读工厂 + 既有 sql_guard，零真库写入）
- **RFM** `[2016-01-01, 2018-12-01)`：可观察 delivered 订单 96,470、金额 13220248.93；按 customer_unique_id 全量去重 93,350 人；**逐行**独立重算 R/F/M 与工具 93,350 行零差异；独立三分位实现逐行分档零差异（R 切点 242/383 天，M 档 1 下限 127.90、档 3 上限 58.89；F 97% 同值塌缩档 1 且如实标注 collapsed）。
- **送达时间截止**：8 条 delivered 订单送达时间 NULL（金额 1249.18）被排除；窗口 + 排除 = M01 13221498.11 / M02 96478（我方 SQL 独立复算锚值一致）。边界 as_of=2018-01-01：最后纳入 `2017-12-31 15:19:16`，首条排除 `2018-01-01 05:47:11`（同日 1 条），DATE 级草稿谓词会多纳 1 条；as_of 推到 01-02 恰好多纳 1 条（该客户 F 由 0→1）；精确午夜无真实行。
- **Lookback**：365 天交集起点 2017-12-01；窗内 58,290 单/7943205.43，被交集排除 38,180 单/5277043.50，两者之和精确等于请求窗口。
- **Cohort** `[2017-01,2017-04)` as_of=2018-01-01：全历史首购 Python 重算 39,964 客户/15 cohort，窗口内 717/1628/2503；**每个单元格**（月活、累计复购）与工具零差异；右截尾 NULL（upto 11/10/9）；去掉送达谓词有 14 个单元格数值变大（未来送达泄露被真实阻断）；"窗口内首购"反事实会把 2017-01 cohort 从 717 虚增到 718；608 个同月多单客户只计一次。
- **ABC**：product 32,214 / seller 2,970 / category 74 键逐键金额与独立 SQL 零差异，逐键分档与独立实现零差异，边界行为真实跨阈值行；bridge 粒度 99,470 行 = 99,470 (order,category) 对，Σitem_rows=112,650=有效明细行数，全表 Σitem_amount=Σprice=13,591,643.70，窗口 Σbridge=Σprice=13,220,248.93，双向覆盖缺口 0；'UNKNOWN' 1,392 单（exclude 策略守恒）；三表跨工具金额与 RFM ΣM 全等。
- **负向/篡改（零真库连接）**：自由 sql/db/path/threshold/out_dir → `param_unknown`（5 工具×8 探针）；越权 profile_path → `factory_not_ready`；依赖漂移 → `dependency_drift`；DV 漂移 → `dv_drift`；模板残留 → `template_invalid`；渲染干净但引用 dim_product → `guard_rejected/NON_WHITELIST_OBJECT`；夹带 DELETE → `guard_rejected/TOP_LEVEL_NOT_READONLY`（三者均零 execute、零连接）；篡改控制行 → `amount_conservation_violation`。空窗（RFM/ABC/Cohort）为 `empty_population` 非错误；n=2 真实小窗分档确定（R、F 退化→全 2 并标注，M [93.90,47.80]→[1,2]）。

## 作者测试与 CLI（C-3/C-4）
- 作者 `tests/test_analysis_surface.py` 31 + `tests/test_customer_analysis_tools.py` 20 = 51 全部 OK、0 跳过（real_sql 真跑），在进程内以 unittest 自冻结路径运行（无 pytest）。
- CLI 以**真实子进程**复跑（2 个子进程，30 秒期限，argv 数组，cwd=自有根）：rfm 1.46s、cohort 0.48s，exit 0，populations 与冻结证据完全一致。文件模式 `--out-dir` **未执行**（见 NB-1）。

## 非阻断发现
- **NB-1** CLI --out-dir is hard-wired to the author's two authorized output dirs, which are now frozen; a rerun with the author's exact params would overwrite frozen evidence（medium (blocking for B5 file-mode reuse, non-blocking for B1)）
- **NB-2** Global anchor file is not in the B1 dependency/immutable witness maps（low）
- **NB-3** connection_factory injection seam is unflagged in the envelope（low）
- **NB-4** commands.json cli_runs[].argv is not the literal process argv（low (report accuracy)）
- **NB-5** ABC tools do not re-run the dwd_fact_order grain check that RFM runs（info）
- **NB-6** category_key values are the bridge's category labels, not surrogate keys（info）
- **NB-7** Concurrent external change of a non-frozen root bookkeeping file observed during the review（info）

## 限制
- L-1 CLI file mode (--out-dir) was NOT executed by the reviewer: its only allowed targets are the frozen author directories and a rerun would overwrite frozen evidence (see NB-1). Reproducibility was proven through the default stdout mode with two real OS subprocesses.
- L-2 Reviewer fixture cases (section 8 of independent_checks: tercile ties/collapse, ABC equal-amount rows, cohort right-censoring, size-0 cohort) are synthetic rows on the pure functions, not real SQL; they are listed separately from the 37 reviewer control SQL statements that ran on the real DW.
- L-3 The exact-midnight instant (delivered_ts == as_of 00:00:00) has no live row on this DW (n_exact_midnight = 0); its half-open exclusion is verified by the rendered predicate ('<' on the TIMESTAMP) and by the single same-day row at 2018-01-01 05:47:11, not by a live midnight row.
- L-4 Zero-amount orders/customers, missing-customer orders, unknown product/seller keys and negative prices have no live instances on this DW (reviewer SQL: all 0). Those paths are exercised only by conservation identities and synthetic fixtures; the author discloses the same.
- L-5 Right-censoring marks a relative month observable when the calendar month has ended before as_of; orders purchased in that month but delivered after as_of remain unobservable (as-of semantics). The reviewer showed the delivery predicate is material (14 cohort cells differ without it); this is inherent, documented in the envelope definitions, not a defect.
- L-6 The reviewer's control SQL went through the signed sql_guard and the signed f92 readonly factory (same account commerce_dev514_ro); the SQL text is independent, the transport and credentials are not. No write statement was issued; no GRANT/DDL/DML; no service, network, plugin, model, RF or HTTP calls.
- L-7 Not run (out of scope): full 20/48 metric suite, KB publish, 800 retrieval, default chat/FactRef wiring (deferred to B5). default_integration/default_activation/local_release_approved/full_project_complete remain false.
- L-8 Reviewer's own script iterations: 5 failed runs occurred while developing independent_checks.py (reviewer bugs: datetime/date comparison, wrong column name i.price vs b.item_amount, threshold scaled by 100 twice, a KeyError on boundary-row keys, fixture expectations re-derived by hand). All were corrected and the final run is 149/149; they are listed in the review for transparency and are not product failures.
- L-9 pytest is not installed in the repo venv; the author's tests are unittest-based and were run in-process (no OS child) to respect the 2-child cap, so the two test files were not exercised as separate OS processes by the reviewer (the author's evidence logs show them run as 2 child processes with 31/20 tests).
- L-10 Observed concurrently-modified non-frozen file docs/implementation/runtime/MC_ROOT_NEXT.json (see NB-7); nothing in the frozen set changed.

## 指纹
唯一 path→sha256 共 62 行，见 `fingerprints.txt`（不含 review.json/review.md 自引用）。
