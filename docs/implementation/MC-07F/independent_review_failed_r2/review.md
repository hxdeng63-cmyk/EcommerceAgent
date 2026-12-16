# MC-07F/revision2 独立 Pro 审查报告（MC-07F-review-2）
- verdict: **fail**
- reviewer_session: session-c81703e8-ce92-46f6-961c-5dc4e3c10b33（actual_turn 6，native_tier pro，yijing/glm-5.4）
- producer_session: session-b99909a4-f626-4589-ad20-0b92c54829a8（actual_turn 18，已 CLOSED 停写）
- report_sha256: 81189827e3a7eb5825e1a36af079489fe2384c00eb0ea627ea65fd78c11dba98
- stopped_manifest_sha256: e8ba3cc4cea7f14ad5ae46b21cc04331eb81ee67ac0ca941fc772d2301dafb2e
- scope_sha256: 075aa1e9fe240eb27eff0df5cbf9c2ea4e39cd2c64b48b8890db7d5e0345975a
- generated_at: 2026-12-15T19:30:00+08:00

## 结论

fail（1 项新阻断）。r1 的 F-B1/F-B2/F-B3/F-B5 在真实路径上闭合：默认 `rt.ask` 每 turn 强 verify（gate 关闭 → PIN_VERIFY_FAILED，0 连接 0 数字；legacy pin 不被坏 KB 误迁）；别名仅对 kb514 owner 生效，legacy 原句保留原链，显式 M17 执行 M17，日窗/跨月/多 code/forbidden token 不被静默改写；grant schema 拒普通 JSON/假 sha/错 stage/失败 body/候选冒充 final；CAS 两真实进程恰一成功、另一 CONFIG_CAS_FAILED、无残留。**F-B4 新阻断**：marker 校验把整份 alias db 字节 SHA 当固定值——非空 alias inventory 之后，任何新会话的 `resolve_conversation` 都会插入 thread_alias 行 → 字节变化 → 默认解析/真实 `/api/unified/ask` 全部 `BUNDLE_NOT_READY/CUTOVER_MARKER_ALIAS_DB_DRIFT`（新线程与旧线程均 0 行）；作者 live 20/20 使用的是 **空 alias** inventory（sha None → 检查跳过），而冻结的真实 marker 含 5 个 alias（非空 sha），生产 cutover 必受影响。marker 丢失/篡改/错 roots/绑定错在写入前拒、recover 只改 policy、inventory 幂等均通过。非阻断：伪造 final body 可凭自引用绑定通过（缺不可自组装的 root 批准证明）；`客单价` 为已签 parser 直接命中（先于 MC-07F 存在）。

## Checks

| id | 检查 | 状态 | 证据 |
|---|---|---|---|
| C01 | reviewer identity turn6 SHA256 + fields | pass | fc8e89cb… match; session-c81703e8-ce92-46f6-961c-5dc4e3c10b33, actual_turn=6, native_tier=pro, yijing/glm-5.4, separate_from_both_authors=true |
| C02 | independence / write domain / process incident disclosure | pass_with_disclosure | outputs under mc07f_pro_review_r2; live scratch only under approved Temp/mc_root/MC07F_review2_live. DISCLOSURE 1: my rv_f2_cas.py (first version) lacked a __main__ guard and recursed into python subprocesses; root contained it (MC07F_R2_REVIEW_PROBE_PROCESS_INCIDENT.json, root_stop_matching_counts 1676/48/4 per scan); I also killed ~638 locally; harness defect, not a product finding; corrected guarded dispatch then regenerated bounded CAS evidence. DISCLOSURE 2: a PowerShell -Include cleanup over-matched and deleted my own scratch probe files (forged grants/configs/markers/SQLite in the approved scratch dir); C-side results were intact; fb3/fb4/fb5/fb4_api were re-run on fresh scratch so evidence files persist (39 files). No E product/author/root/output/config originals written (freeze 374/374, 1323/1323, 16/16 post-review; frozen real marker fbd00b23… and alias db unchanged; repo config inactive) |
| C03 | r2 anchors SHA256 (manifest/scope/report) | pass | e8ba3cc4… 075aa1e9… 81189827… match |
| C04 | frozen batch 374 files | pass | 374/374 pre and post review |
| C05 | in-repo immutable witnesses 1323 | pass | 1323/1323 |
| C06 | external witnesses 16 | pass | 16/16 |
| C07 | 16 source_before archives + prior failed freeze + root rejection preserved | pass | 16/16 archives == old SHA (all old SHAs present in r1 freeze 54d9f8d2… — authorized new bytes, not drift); current == frozen; 9 changed (bundle_runtime, metric_entry, adapter, policy, CLI, testkit, 3 tests) / 7 unchanged (unified_runtime, router, specialists, context, selector, selector test, repo config); r1 root rejection 4467850b… preserved |
| C08 | old store conservation (24 backups) + frozen actual marker | pass | 24/24 archives == recorded == live (bytes hashed only); SQLite analysed on C copies: 4 turn rows / 5 alias rows / 0 bundle records; frozen marker fbd00b23… unchanged, conv ids 5, alias_convs 5, alias_db_sha256 604a524d… == live alias db; inventory NOT re-run on real roots |
| C09 | F-B1 default-path per-turn strong verify (real rt.ask) | pass | pinned kb514 conv via default path: gate closed → PIN_VERIFY_FAILED (verify_calls=1), manifest drift → refused, namespace invalid → refused; real rt.ask (no requested) under closed gate → BUNDLE_NOT_READY/PIN_VERIFY_FAILED, factory_built=0, result_ref=None, rows 0, model/retrieve 0; gate reopened → succeeded (3 rows, real Doris); legacy pin under bad new KB stays legacy (b1bc516f5a49) — not migrated, not refused |
| C10 | F-B2 alias owner-aware (real task boundary, real Doris) | pass_with_boundary | legacy owner: 商品销售额/订单数/差评率 keep the legacy chain (bounded planner stub → MODEL_DRAFT_INVALID from stub text, NOT DW_OWNER_MISMATCH); kb514 owner: 商品销售额→M01, 客单价→M04 succeed with owner DW; explicit 'M17 2018-06 差评率' executes M17 (not M16); day window / two months → legacy chain (DW_OWNER_MISMATCH, no silent rewrite); multi-code → awaiting_clarification; sql= token → forbidden_hit → UNSUPPORTED_INTENT (no execution); classify(legacy owner) == legacy for the three alias-only phrases. BOUNDARY (non-blocking, pre-existing): '客单价' is a direct hit of the signed parser (ALIAS_TO_METRIC_ID aov_month → M04) independent of MC-07F — pre-MC07F classify archive already returns 'metric' for it, so a legacy-pinned conversation gets DW_OWNER_MISMATCH for 客单价 (unchanged by this revision; not covered by the author's legacy examples; recorded F-N2) |
| C11 | F-B3 grant schema (runtime + CLI) | pass_with_boundary | validate_grant refuses nonexistent / non-hex / wrong sha / plain JSON with real sha / wrong stage / failed body / candidate-as-final (GRANT_KIND_REQUIRED) / same-name fake final (tuple mismatch); legit r2 scope = candidate_execution_grant → status active_candidate, root_approved=false, coverage 8/20; load_policy refuses plain/wrong-sha/fake-tuple grants; CLI: plain JSON → refused no write; scope as candidate → activated candidate; --final with scope → refused; repo config inactive; no final adoption file. BOUNDARY (F-N1): a forged final_default_adoption body that copies the immutable_source_witnesses and binds final_tuple==ADOPTED plus one source binding is ACCEPTED as final (status root_approved=true '20/20 (final, verified)'; CLI --final rc 0) even with verdict:'refused' — schema has no approval attestation a non-root actor cannot self-assemble (pure-C/scratch negative, disclosed) |
| C12 | F-B4 marker validation: loss/tamper/roots/binding/ref/recover | pass | active policy: old conv in marker (no pin) → legacy first pin b1bc; roots wrong → ROOTS_MISMATCH; alias sha wrong / ids emptied / marker byte tamper → ALIAS_DB_DRIFT; missing → CUTOVER_MARKER_MISSING; all refused BEFORE writes (no conv dir created); old alias mapping kept; recover → inactive only, pins unchanged; inventory idempotent (no overwrite) |
| C13 | F-B4 regression: new conversation after NON-EMPTY alias inventory | fail_blocking | after inventory with ≥1 alias row (marker alias_db_sha256 non-null) + candidate activation, every new thread's first default resolve/turn is refused CUTOVER_MARKER_ALIAS_DB_DRIFT because resolve_conversation inserts a thread_alias row (normal operation) and the alias db bytes no longer equal the marker sha; via real /api/unified/ask (capability=auto, no requested): new_thread_1/2 and even the old thread → BUNDLE_NOT_READY/CUTOVER_MARKER_ALIAS_DB_DRIFT, 0 rows (CUTOVER_MARKER_ALIAS_DB_DRIFT); all default traffic halts after the first new thread. Author's live 20/20 used an EMPTY alias inventory (aliases=0 → alias_db_sha256 None → check skipped); the frozen real marker is non-null (604a524d…, 5 aliases) so the production cutover would be affected |
| C14 | F-B5 cross-process CAS (two real processes, controlled) | pass | A acquires lock and holds; B arrives during hold → refused CONFIG_CAS_FAILED current cb41082ec222 != expected 6ff9325836d5; A commits; reverse order: B ok, stale A refused; final == winner; no tmp/lock residue; exactly one ok per scenario (lost_update=false) |
| C15 | author suites re-run | pass_with_environment_note | MC07F_BATCH_DIR → C: 48/54 pass (isolation 8, selector 12, assembly selected 11, cutover 7); 6 cutover tests fail only because COMMERCE_DEFAULT_BUNDLE_POLICY requires a repo-internal config path (C workspace not in repo) — re-run with approved repo-internal scratch: 6/6 pass → 54/54. 20-metric test skipped (reused by SHA). No cold outputs written to E originals this time |
| C16 | launcher / port / ledger / budgets | pass | 8774 idle before/after (never started by reviewer); author r2 ledger model 1 / retrieve 1 (within 2/2), previous 7/3 preserved (scope previous17_real_calls_preserved); secret scan clean; reviewer spent 0 real model / 0 real RF (blockers confirmed locally); real Doris read-only: 5 metric executions (fb1 ×2, fb2 ×3) |
| C17 | status truth | pass | real repo: activation inactive, default_active_for_new_conversations false, root_approved false, candidate not_started, coverage 8/20, default_chat20_implemented false; final adoption absent. Mixed = commerce failed + knowledge ok (M6-B5 parity remaining, not an overall success) |
| C18 | reuse by SHA | pass | numeric backend / 20-metric Doris / 9CSV / M19 / index800 / 39 / original 48 RC / verifiers / registry / query20 / MC contracts unchanged (adapter diff limited to owner_namespace pass-through; metric_runner unchanged except alias wrapper) — reused from prior signed evidence |

## Blocking findings

### F-B4r Non-empty alias inventory blocks every new conversation: normal thread_alias inserts are treated as marker tamper (CUTOVER_MARKER_ALIAS_DB_DRIFT)
- 位置: services/commerce_bundle_runtime.py load_cutover_manifest (alias_db_sha256 == whole alias db bytes) + _resolve_default_policy (marker required when active)
- 实测: inventory with ≥1 alias → marker alias_db_sha256 non-null → candidate activate → resolve_conversation(new thread) inserts alias row → default resolve refused CUTOVER_MARKER_ALIAS_DB_DRIFT; via real /api/unified/ask: new_thread_1, new_thread_2 and old thread all BUNDLE_NOT_READY, 0 rows. Author's live qualification used aliases=0 inventory (sha None → check skipped); frozen real marker has 5 aliases (non-null sha)
- 违反: 新增回归：非空旧 alias inventory 之后，正常新增 alias/新请求必须能新 pin 514 并保留旧 alias 映射；不要把 cutover 时整份 alias_db 文件 SHA 当永远不变的 live DB，正常追加新 alias 不该被误判 tamper

## Non-blocking findings

| id | 标题 | 严重度 |
|---|---|---|
| F-N1 | final_default_adoption schema lacks a non-self-assemblable approval attestation: a forged body with copied immutable_source_witnesses, final_tuple==ADOPTED and one source binding validates as final (status root_approved/20/20; CLI --final rc 0) even with verdict:'refused'. Binding sources to themselves cannot prove root approval; needs a root signature/attestation outside the actor's write domain (disclosed pure-scratch negative; no E final file written) | high |
| F-N2 | '客单价' (and other signed-parser direct hits via ALIAS_TO_METRIC_ID, e.g. aov_month) still route legacy-pinned conversations to the metric chain → DW_OWNER_MISMATCH. Pre-existing (pre-MC07F classify archive already 'metric'), unchanged by this revision, but it is exactly the 'signed-parser direct hit overlapping alias' boundary root named; the legacy-phrase positive set of the author covers 商品销售额 only | medium |
| F-N3 | Author live qualification inventory ran with aliases=0, so the alias-drift branch was never exercised live; the old_conv re-check used a second inventory on rootsOld_ (1 alias) but replayed only the old turn, not a new thread. Recommend a live re-qualification on a non-empty alias inventory (after fix) | medium |
| F-N4 | Cutover tests require repo-internal candidate config/marker (CONFIG_PATH_UNTRUSTED for C roots) — reviewer had to use the approved repo-internal scratch; acceptable by design but limits out-of-repo verification | low |
| F-N5 | Mixed turn remains commerce-failed + knowledge-ok; not an overall success (M6-B5 / RC parity remaining) | low |
| F-N6 | Carried: r2-restored regression set still lacks unpinned/pinned isolation, requested-via-API 400s, kb evidence provenance; MC-07E non-blocking boundaries unchanged by SHA | info |
| F-N7 | Reviewer harness incident (recursive subprocess, root-contained) and scratch over-deletion are reviewer-side defects, disclosed in C02; no product impact | info |

## Limitations
- Zero real model / zero real RF by reviewer: both transports stubbed+counted; blockers were confirmed locally so no live budget was spent; 8774 never started by reviewer; real Doris read-only used for 5 metric executions
- kb514 pin/alias probes used the Temp released fixture (signed _NS); marker/grant/CAS probes used the real namespace read-only (verify/authoritative_tuple only) with candidate activation in the approved repo-internal scratch; repo config and frozen real marker untouched
- Author's 20-metric test and the 95 legacy/coverage suites not re-run (reused by SHA); 6 cutover tests were run under the approved repo-internal scratch only
- F-N1 (forged final) was constructed purely in scratch with copied bindings; status() was exercised via env-selected scratch config; no E final adoption file was created
- The first CAS probe attempt is invalid (harness recursion, root-contained); only the guarded controlled run (fb5_controlled.json) is relied upon

## 报告标志

- implementation_approved=false；candidate_qualification_approved=false；default_activation=False；default_chat20_implemented=False；local_default_metric_coverage=8/20；local_release_approved=False；full_project_complete=False；kb_published_by_this_batch=false
- 正式默认未激活、repo config inactive、最终 adoption 不存在；不代 root 激活，失败交原作者窄修

## Fingerprints

见 review.json 的 fingerprints（含 16 源当前版与旧字节归档、两 manifest、r1→r2 源 diff、冻结 config/marker、独立脚本与结果、scratch 证据、本 review.md；不自引 JSON）。
