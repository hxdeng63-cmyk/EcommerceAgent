# MC-07F/revision3 独立 Pro 审查报告（MC-07F-review-3）
- verdict: **pass**
- reviewer_session: session-c81703e8-ce92-46f6-961c-5dc4e3c10b33（actual_turn 7，native_tier pro，yijing/glm-5.4）
- producer_session: session-b99909a4-f626-4589-ad20-0b92c54829a8（actual_turn 19，已 CLOSED 停写）
- report_sha256: 57257622483ebe2e4b8f69515614643f4a9a820b9f9a3a50d7165604cb82cd18
- stopped_manifest_sha256: d8e3eec88dba14a2c704653187a4bae18f1c2f9b9c585b291b9a96cf28f15c76
- scope_sha256: 1b79a95820adc57eca9688e441b80237c2b8428ed827d7aeeee93409312bcc7b
- generated_at: 2026-12-15T20:19:37+08:00

## 结论

pass（无阻断）。三项聚焦全部在真实路径闭合：**F-B4r** 谱系 v2 保留冻结 v1、允许新增 alias——非空 5 alias 开局 → 合法 candidate 激活 → 真实 `/api/unified/ask`（auto 无 requested）新线程首 pin kb514、同线程下一 turn pin 不变、连续新线程均 kb514、重启同根恢复、旧 thread 走 legacy 链且 pin/映射保留、显式 Mxx 在旧 pin 按 B2 拒；roots 错/旧映射改/丢/字节篡改/live alias 篡改/v2 缺失均在写入前拒。**F-N2** legacy owner 下 客单价/aov_month/订单数/差评率/物流超时率/取消率 等 signed parser 原生命中普通词全部走原 legacy 链（真实任务边界，0 次 DW_OWNER_MISMATCH），仅显式 Mxx 判 metric；kb514 语义不倒退（M17 仍 M17、日窗/跨月不改写、多 code 澄清、forbidden 拒）。**F-N1** final 需 verdict=pass + 10 源完整绑定 + 真实 review/scope + root 独占登记（canonical path+sha、绑定一致）；未登记/伪造/复制/候选冒充/错源/错 tuple 在 CLI 与 status 均拒；生产登记与 final adoption 保持不存在、repo config inactive。CAS 两进程恰一成功 + pid 感知陈旧恢复（构造 mtime、只读探测）成立。非阻断：非规范 runtime_dir 未干净拒（v2 写入路径不随参数）、testkit 信任清单未含批准 scratch（已披露字节一致回写）。

## Checks

| id | 检查 | 状态 | 证据 |
|---|---|---|---|
| C01 | reviewer identity turn7 SHA256 + fields | pass | 62975496… match; session-c81703e8-ce92-46f6-961c-5dc4e3c10b33, actual_turn=7, native_tier=pro, yijing/glm-5.4, separate_from_both_authors=true |
| C02 | independence / write domain / harness discipline | pass_with_disclosure | scripts/results/review under mc07f_pro_review_r3; live scratch only under approved Temp/mc_root/MC07F_review3_live. Harness: child dispatch guarded before imports, parent under if __name__, ≤2 children each ≤30 s, parent deadline, argv-array + inherited UTF8, JSON-line stdout parsing; python process count stable 4→4 across all probes (no recursion). DISCLOSURE: the author suite (run with MC07F_BATCH_DIR → approved scratch) fell back to its default BATCH (Temp/mc_author/MC-07F/revision3, the author's frozen r3 batch dir) because the testkit trust list (Temp/mc_author/** ∨ approved C root) does not include the r3-approved Temp/mc_root scratch → 8 files (7 cold_*.json + f3cas2 cas.json) rewritten; all 8 are in the frozen set and byte-identical (freeze 404/404, 1701/1701, 16/16 post-review). No product/author/root/output/config originals otherwise written; frozen v1 marker fbd00b23… and alias db unchanged; repo config inactive; registry/final adoption absent; 8774 never started |
| C03 | r3 anchors SHA256 (manifest/scope/report) | pass | d8e3eec8… 1b79a958… 57257622… match |
| C04 | frozen batch 404 files | pass | 404/404 pre and post review |
| C05 | in-repo immutable witnesses 1701 | pass | 1701/1701 |
| C06 | external witnesses 16 | pass | 16/16 |
| C07 | 9 source_before archives + R1/R2 failures preserved | pass | 9/9 archives == old SHA (old SHAs in r2 freeze e8ba3cc4… — authorized new bytes); current == frozen; 7 changed (bundle_runtime, metric_entry, policy, CLI, cutover test, assembly test, testkit) / 2 unchanged (unified_runtime, isolation test); prior freeze e8ba3cc4… and review2 root rejection 24f498b1… preserved |
| C08 | old store (24 backups) + frozen actual v1 marker + root-only files absent | pass | 24/24 archives == recorded == live (C copies analysed: 4 turn rows / 5 alias rows / 0 bundle records); v1 marker fbd00b23… unchanged, 5 alias convs, live alias db == marker sha; no v2 written into the real runtime dir; MC-07F_root_approval_registry.json and MC-07F_final_default_adoption.json both absent (not created by reviewer); repo config inactive |
| C09 | F-B4r: non-empty old alias (5) → v1 kept + lineage v2 → candidate → real API new threads → kb514 | pass | inventory (5 old aliases): v1 written + v2 lineage (alias_lineage n=5, v1 sha bound); candidate activate binds v2 bytes; idempotent inventory keeps v1; REAL /api/unified/ask capability=auto no requested: new_t1 turn1 kb514 (pin 0cd57f08a7c4, DW 514, 3 rows) → same thread turn2 same pin; consecutive new threads kb514 (3/3 rows); alias rows 5→8 with all 5 old mappings kept; old thread → legacy chain (pin 4350b2c82634, b1bc) and explicit M01 on old thread → legacy first pin, 0 rows (B2 refusal, no silent 514) |
| C10 | F-B4r negatives before writes + restart + recover | pass | roots wrong → CUTOVER_LINEAGE_MARKER_ROOTS_MISMATCH; old mapping changed → CUTOVER_LINEAGE_ALIAS_MAPPING_CHANGED; mapping dropped → CUTOVER_LINEAGE_MARKER_BINDING_MISMATCH; byte tamper → CUTOVER_LINEAGE_MARKER_BINDING_MISMATCH; live alias db mapping tampered → CUTOVER_LINEAGE_ALIAS_MAPPING_CHANGED; v2 missing → CUTOVER_LINEAGE_MARKER_MISSING; all with no conv dir created; restart (new runtime, same roots): same thread kb514 seq1, old thread legacy pin unchanged, new thread after restart kb514; recover → inactive, pins unchanged |
| C11 | F-N2: legacy native signed-parser hits keep the legacy chain (real task boundary) | pass | classify(legacy owner)=legacy for 商品销售额/客单价/aov_month/订单数/差评率/物流超时率/取消率 and =metric only for explicit Mxx; real tasks under legacy pin: all 7 phrases ran the legacy production chain (action commerce / ns legacy; bounded planner stub → MODEL_DRAFT_INVALID or decision_status=failed) with ZERO DW_OWNER_MISMATCH; explicit M01 under legacy → DW_OWNER_MISMATCH (B2, unchanged); kb514 owner unchanged: alias → M01/M04, explicit M17 → M17, day window/two months → legacy chain (no rewrite), multi-code → awaiting_clarification, sql= → UNSUPPORTED_INTENT |
| C12 | F-N1: final registry schema (CLI + status) | pass | no production registry: full forged final → refused GRANT_FINAL_NOT_REGISTERED; verdict refused → refused GRANT_FINAL_VERDICT_INVALID; one source missing → refused GRANT_FINAL_BINDINGS_INCOMPLETE; wrong source sha → refused GRANT_FINAL_SOURCE_DRIFT; fake review → refused GRANT_FINAL_REVIEW_UNVERIFIED; scope mismatch → refused GRANT_FINAL_SCOPE_UNVERIFIED; candidate as final → refused GRANT_KIND_REQUIRED; with fixture registry (declared mock): registered → ACCEPTED final, unregistered identical body → refused GRANT_FINAL_NOT_REGISTERED, wrong sources/tuple → refused GRANT_FINAL_REGISTRY_BINDING_MISMATCH, verdict=fail entry → refused GRANT_FINAL_NOT_REGISTERED; status() with active final config and no registry → refused GRANT_GRANT_FINAL_NOT_REGISTERED (never root_approved); CLI --final with full forged final → rc 1 config stays inactive; real r3 scope still → candidate |
| C13 | CAS strict 2-process interleave + pid-aware lock recovery (constructed mtime, read-only pid probe) | pass | A holds lock → B refused CONFIG_CAS_FAILED; A commits; reverse: B ok, stale A refused; final == winner; no tmp/lock residue; old mtime + alive holder → not stale; old mtime + dead pid → stale; garbage lock → stale only after 2×STALE_S; fresh lock → not stale; pid probe OpenProcess/GetExitCodeProcess read-only (self alive, dead pid false); dead holder (killed child) recovered → B ok, final=winner, lock gone; no 60 s waits |
| C14 | marker location with non-canonical runtime_dir (runtime_dir ≠ <conv_root>/../_runtime) | note_non_canonical | CLI writes v1 to the passed runtime_dir but v2 via lineage_marker_path(conv_root) → FileNotFoundError (unhandled) after v1 is written; activate refused; runtime refuses new threads (fail-closed, no migration). Canonical layout (launcher/author live/real roots) unaffected. Root required '非规范根干净拒' — not clean (F-N1 below) |
| C15 | author r3 suites re-run | pass | Ran 49 tests in 41.945s OK (cutover 8 incl. lineage/native/final/CAS, isolation 8, selector 12, assembly selected 11); 20-metric skipped (SHA reuse); no stray processes |
| C16 | launcher / port / ledger / budgets | pass | 8774 idle before/after (reviewer never started it); author r3 ledger: [('final_summary.json', 0, 0), ('live/budget_counter_r3.json', 1, 1), ('live/live_r3_result.json', 1, 1)] (budget 1/1; history 7/3 + 1/1 preserved); secret scan clean; reviewer real model 0 / real RF 0; real Doris read-only (≈12 metric executions) |
| C17 | status truth / flags | pass | real status: {'activation_flag': 'inactive', 'default_tuple_ok': True, 'readonly_ready': True, 'default_active_for_new_conversations': False, 'default_activation_root_approved': False, 'candidate_qualification': 'not_started', 'local_default_metric_coverage': '8/20', 'default_chat20_implemented': False}; r3 scope = candidate; mixed legacy composite remains M6-B5/RC (knowledge success ≠ mixed success) |
| C18 | reuse by SHA | pass | F-B1 per-turn strong verify (unified_runtime/selector unchanged since r2), numeric backend, 20-metric Doris, 9CSV, M19, index800, 39, 95, original 48 RC: unchanged sources → prior signed evidence reused; only the 7 changed files re-tested |

## Blocking findings

无。

## Non-blocking findings

| id | 标题 | 严重度 |
|---|---|---|
| F-N1 | Non-canonical runtime_dir: CLI inventory writes v1 to the passed runtime_dir but v2 to <conv_root>/../_runtime → unhandled FileNotFoundError after a partial v1 write (not a clean ROOTS refusal); validator always reads <conv_root>/../_runtime while the runtime's alias db honours runtime_dir → a deployment with runtime_dir ≠ canonical layout would validate a different location than it writes. Canonical layout unaffected. Recommend: derive marker dir from the actual runtime_dir parameter or refuse non-canonical roots up front | medium |
| F-N2 | Testkit trust list does not include the r3-approved Temp/mc_root scratch: MC07F_BATCH_DIR pointing there silently falls back to the author's default BATCH (Temp/mc_author/MC-07F/revision3) — running the suites from the reviewer workspace rewrote 8 frozen r3 files byte-identically. Add the approved scratch to the trust list (or honour MC07F_BATCH_DIR under Temp/mc_root) | medium |
| F-N3 | is_pre_cutover_conversation swallows BundleNotReady from v2 validation and falls back to v1; safe on the default path (explicit validate_lineage_marker runs first) but any other caller would get v1 semantics on a tampered v2 — hardening note | low |
| F-N4 | final registry trust boundary is the root operator + fixed file (as scoped): a same-machine administrator who can write the registry can approve anything; schema now blocks self-assembled bodies without a registry entry. Accepted per scope, recorded | info |
| F-N5 | Mixed legacy composite still M6-B5/RC; not re-tested this round | info |
| F-N6 | Carried: cutover tests require repo-internal config/marker; MC-07E boundaries unchanged by SHA | info |

## Limitations
- Zero real model / zero real RF by reviewer (transports stubbed+counted); no local blocker found, but the live re-qualification was not independently repeated (author live r3: non-empty alias 20/20, restart, old phrase, model 1/1 retrieve 1/1 — same code by SHA)
- kb514 pin probes used the Temp released fixture (signed _NS); lineage/grant/CAS probes used the real namespace read-only with candidate activation in the approved repo-internal scratch; repo config, frozen v1 marker, old5 stores untouched
- Fixture registry (scratch) is a declared mock boundary — it only demonstrates that a registered final validates; no root approval was created or implied; production registry/final adoption remain absent
- Author's 20-metric test and 95 legacy/coverage suites not re-run (SHA reuse); CAS evidence relies on the guarded strict-entry run (cas.json) only
- Disclosure: author-suite run rewrote 8 frozen r3 BATCH files byte-identically (see C02/F-N2)

## 报告标志

- implementation_approved=true；candidate_qualification_approved=true；default_activation=False；default_chat20_implemented=False；local_default_metric_coverage=8/20；local_release_approved=False；full_project_complete=False；kb_published_by_this_batch=false
- 候选资格 ≠ 最终激活：登记与 final approval 由 root 创建，本轮两文件仍不存在；mixed 旧复合经营仍 M6-B5/RC

## Fingerprints

见 review.json 的 fingerprints（含 9 源当前版与旧字节归档、两 manifest、r2→r3 源 diff、冻结 config/v1 marker、独立脚本与结果、scratch 证据、本 review.md；不自引 JSON）。
