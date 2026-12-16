# -*- coding: utf-8 -*-
"""Build MC-07F review.md then review.json (fingerprints include review.md; JSON not self-referenced)."""
import json, sys, datetime
from pathlib import Path
CF = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07f_pro_review_v1")
mode = sys.argv[1] if len(sys.argv) > 1 else "md"
ident = json.loads((CF / "reviewer_identity_turn5.json").read_text(encoding="utf-8"))
runs = {n: json.load(open(CF / "out" / "runs" / f"{n}.json", encoding="utf-8")) for n in ("per_turn_verify", "alias_parse", "alias_e2e", "grant", "grant2", "marker", "cas", "warm_cache", "state")}
ptv, ae, mk, cas, g2 = runs["per_turn_verify"], runs["alias_e2e"], runs["marker"], runs["cas"], runs["grant2"]
now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(timespec="seconds")
CHECKS = [
 ("C01", "reviewer identity turn5 SHA256 + fields", "pass", "6c2e1c88… match; session-c81703e8-ce92-46f6-961c-5dc4e3c10b33, actual_turn=5, native_tier=pro, yijing/glm-5.4, separate_from_both_authors=true"),
 ("C02", "independence / write domain", "pass_with_disclosure", "not either author; no dispatch/management tools; outputs under mc07f_pro_review_v1. Disclosure: running the author's isolation/assembly suites wrote 7 cold_*.json into the author's E BATCH (hardcoded BATCH path in the two test files bypasses MC07F_BATCH_DIR); content byte-identical to frozen SHAs (freeze 359/359 post-review, no drift); live alias db sha still == marker"),
 ("C03", "MC-07F anchors SHA256 (manifest/report/scope/root-concerns)", "pass", "54d9f8d2… 1881d29a… 69e6f549… 527f5f7a… match"),
 ("C04", "frozen batch 359 files", "pass", "359/359 pre and post review"),
 ("C05", "in-repo immutable witnesses 961", "pass", "961/961"),
 ("C06", "external witnesses 16", "pass", "16/16"),
 ("C07", "source_before (11 archives) + u3 ledger substitution", "pass", "11/11 archives == old SHA; current == frozen; 9 changed / 2 unchanged (adapter.py, context.py byte-identical to MC-07E final); u3_status.json 206811c7→20dcec0d authorized evolution: old bytes archived (MC-07E_adoption_source) and immutable map records new SHA; development_state_before manifest 0370ef43… match"),
 ("C08", "old store conservation (24 SQLite/sidecars) + frozen cutover marker", "pass", "24/24 archives == recorded == live (bytes hashed only, never opened); inventory 5 alias / 5 conv dirs / 4 turns / 0 bundle records; frozen marker sha fbd00b23… lists 5 conv ids + 5 alias convs, turns_total 4, bundle_records_total 0, real roots; live alias db sha == marker alias_db_sha256; inventory NOT re-run"),
 ("C09", "F-WARM-CACHE-OWNER", "pass", "_knowledge(): foreign warm identity refused both directions (KNOWLEDGE_OWNER_MISMATCH), None refused under kb514, owner identity allowed, legacy None ok; registry_summary uses static _registry_knowledge (no retrieval)"),
 ("C10", "selector pin_legacy_first narrow API", "pass", "legacy-only (kb514 refused PIN_NAMESPACE_INVALID per author test 25/25); first pin writes bundle/history only (turns DB not created); old listed unpinned conversation → legacy first pin with original b1bc tuple (probe marker.old_listed_unpinned)"),
 ("C11", "F-PER-TURN-VERIFY (root concern)", "fail_blocking", f"default runtime path (ask→resolve_turn_snapshot(default_policy=True)) for an already-pinned kb514 conversation: unverified read_pin returns the record — gate closed → snapshot returned (verify_calls={ptv['default_path_gate_closed']['verify_calls']}), manifest drift → returned, namespace invalid → returned; control old path refuses PIN_VERIFY_FAILED each time; REAL rt.ask under closed gate with no requested → state={ptv['e2e_ask_gate_closed_no_requested']['state']}, factory_built={ptv['e2e_ask_gate_closed_no_requested']['factory_built']}, {ptv['e2e_ask_gate_closed_no_requested']['core_rows']} rows published on DW {ptv['e2e_ask_gate_closed_no_requested']['report_parent_dv']}; same with requested='kb514' → BUNDLE_NOT_READY before SQL (factory 0)"),
 ("C12", "F-ALIAS: legacy regression (root concern)", "fail_blocking", f"legacy-pinned old conversation + previously supported phrase '2018-06 商品销售额' → classify now 'metric' (namespace-unaware; adapter unchanged) → task failed BundleNotReady DW_OWNER_MISMATCH (owner DW b1bc vs metric DW 514), 0 rows (alias_e2e.legacy_pin_phrase)"),
 ("C13", "F-ALIAS: semantics (root concern)", "fail_blocking", f"real Doris under kb514 pin: 'M17 2018-06 差评率' executed as M16 (m16_order_bad_review_rate, {ae['kb514_explicit_M17_with_alias']['rows']} rows published); '2018-06-10至2018-06-12商品销售额' executed as whole June 2018 (window 2018-06-01..07-01, published); parse-level: '2018-05和2018-06 …' → first month only; 'M01 M02 …' → M01; 'sql=…'/'db=…'/'group=category' tokens erased before execution; positives: '2018-06 商品销售额'→M01 and '2018年6月 客单价'→M04 succeed with owner DW consistency"),
 ("C14", "F-GRANT-VALIDATION (root concern)", "fail_blocking", f"load_policy accepts activation=active with root_grant {{path: nonexistent, sha256: 'nothex'}} (ACCEPTED; only empty/partial dicts refused); CLI cmd_activate ACTIVATES (rc {g2['cli_activate_non_approval_grant']['rc']}, activation={g2['cli_resulting']['activation']}) with the scope JSON (a non-approval) as --root-grant; author's own test GRANT constant is the scope file; negatives: wrong sha → ROOT_GRANT_SHA_MISMATCH, dir/nonexistent/outside-repo → ROOT_GRANT_UNTRUSTED; status() root_approved binds grant sha to the canonical final-adoption filename but parses no approval semantics (static; final adoption absent today → not_started)"),
 ("C15", "F-MARKER-LOSS-AND-BINDING (root concern)", "fail_blocking", f"policy active: old unpinned conversation listed in marker → legacy first pin (b1bc) ✓; marker deleted → old unpinned conversation treated as NEW → kb514 first pin (DW {mk['old_unlisted_after_marker_loss']['dw']}); marker tampered (ids emptied) → kb514; config cutover_marker.sha256 ignored; marker roots/alias sha not validated; pinned conversations untouched"),
 ("C16", "F-CLI-CAS (root concern)", "fail_blocking", f"two real processes on a C config copy (A: hash check passes then pauses; B: commits; A: continues) → both report ok, final note='written by A' (lost_update={cas['lost_update']}), tmp shared"),
 ("C17", "author suites re-run (MC07F_BATCH_DIR redirect to C; 20-metric skipped)", "partial", "54 ran: 49 pass (isolation 8, selector 25 incl. narrow API, assembly selected 11); 5 cutover tests not runnable from C: candidate config must be repo-internal (CONFIG_PATH_UNTRUSTED) and CLI marker must be under REPO (ValueError relative_to) — environment constraint of the design, not re-run against E"),
 ("C18", "launcher / port / ledger", "pass", "api/unified_ui_app.py is a real uvicorn launcher (127.0.0.1:8774, workers=1, selected_binding SHA check; not a stub); 8774 idle before and after; author ledger live/budget_counter_B.json model 7 / retrieve 3 with per-event timestamps; secret scan of ledger/summary files: no credential strings"),
 ("C19", "status truth", "pass_with_note", "real repo status: activation inactive, default_tuple_ok true, readonly_ready true, default_active_for_new_conversations false, root_approved false, candidate not_started, default_chat20_implemented false; repo config inactive with null grant/marker; MC-07F_final_default_adoption.json absent. Note: mixed turn = commerce failed + knowledge ok (not an overall success; M6-B5 parity remaining)"),
 ("C20", "root concern sub-item: author grant literal vs real scope SHA", "not_confirmed", "author live_qualification grant sha 69e6f549… == real scope SHA (match); the gap is that the scope file is not an approval at all (see C14)"),
]
BLOCKING = [
 {"id": "F-B1", "title": "Default runtime path skips per-turn strong verification for already-pinned kb514 conversations (gate/authority/manifest drift not re-verified before SQL)",
  "where": "services/unified_runtime.py ask(): resolve_turn_snapshot(..., default_policy=(requested is None)); services/commerce_bundle_runtime.py resolve_turn_snapshot routes default_policy+requested=None to _resolve_default_policy, whose read_pin() returns the current record without verify (docstring claim '此处不会到达' is false)",
  "observed": "probe per_turn_verify.json: default path returned the kb514 snapshot with verify_calls=0 under closed gate, manifest drift and invalid namespace (old path refuses PIN_VERIFY_FAILED); real rt.ask under closed gate executed SQL (factory_built=1) and published 3 rows on DW 514; author's every-turn test exercises only the old path (no default_policy)",
  "violates": "已 pin 后下一 default turn gate/authority/index/KB/version 变坏必须强 verify 并在连接/模型前拒；首 pin 验证不能代替每 turn"},
 {"id": "F-B2", "title": "Alias normalization is namespace-unaware and silently rewrites explicit metric / window / params",
  "where": "services/commerce_metric_entry.py classify/normalize_metric_question/entry_runner (adapter unchanged → DW guard fires for legacy owners)",
  "observed": "legacy-pinned old conversation + '2018-06 商品销售额' → DW_OWNER_MISMATCH (previously legacy-supported phrase); under kb514: explicit 'M17 2018-06 差评率' executed and published as M16; '2018-06-10至2018-06-12商品销售额' executed as whole month; two-month question → first month only; multi-code collapsed; sql=/db=/group= tokens erased before execution",
  "violates": "alias 真正端到端+语义：显式 M17 不能变 M16；日窗/跨月不能变全月/首月；多 code 不能化一；禁止字段不能被抹掉后执行默认数值；legacy 原支持句不能因全局 alias 改路"},
 {"id": "F-B3", "title": "Root grant is validated by non-empty fields (runtime) or by file-hash only (CLI); activation succeeds with a non-approval JSON",
  "where": "services/commerce_default_bundle_policy.py load_policy (grant dict with any nonempty path/sha256); ops/unified/default_bundle_cutover.py cmd_activate (grant = any repo-internal file whose sha matches --expected-sha256; body never parsed); status() root_approved = filename+sha of canonical adoption file",
  "observed": "load_policy ACCEPTED {path: docs/x/nope.json, sha256: nothex}; cmd_activate rc 0 with the scope JSON as grant (activation=active, root_grant.path=scope); author test GRANT constant = scope file",
  "violates": "active root grant 必须验证文件存在+64hex+批准语义(stage/verdict/source/tuple/root scope)；CLI activate 对普通 repo JSON/假 hash/失败审批应拒；最终 approved 不能只靠文件名+sha"},
 {"id": "F-B4", "title": "Cutover marker loss/tamper migrates old unpinned conversations to kb514; config marker binding not consumed",
  "where": "commerce_bundle_runtime.load_cutover_manifest/is_pre_cutover_conversation (existence + conversation_ids only); _resolve_default_policy",
  "observed": "marker deleted or conversation_ids emptied → old unpinned conversation treated as new → kb514 first pin (DW 514); config cutover_marker.sha256/roots ignored; marker alias sha/roots unchecked",
  "violates": "marker 缺失/内容或 SHA/roots 错/被二次 inventory 覆盖时旧无 pin 会话不得误转 514；marker 存在性与配置绑定 hash/真实 roots/稳定代际必须实际使用；无 marker 应 refuse 或批准空 marker"},
 {"id": "F-B5", "title": "CLI config CAS is a pre-write hash check without cross-process serialization; lost update reproduced",
  "where": "ops/unified/default_bundle_cutover.py _cas_write_config (sha compare → shared .tmp → os.replace; no lock)",
  "observed": "two processes: A passes hash check and pauses, B commits, A continues and overwrites; both report ok (lost_update=true)",
  "violates": "并发提交必须原子 CAS：只一 success 其余 CAS 拒，不能 lost update / FileNotFound 假 CAS"},
]
NON_BLOCKING = [
 ("F-N1", "status() final approval binds grant sha to the canonical adoption filename but never parses approval semantics (stage/verdict/scope/tuple) — a forged body at that path with matching sha would read as 'final' (static; not dynamically reproduced because the REPO mirror broke readonly_ready)", "medium"),
 ("F-N2", "Formal tests still write into the author's E Temp BATCH: test_bundle_entry_isolation.py / test_metric_entry_assembly.py hardcode BATCH = REPO/Temp/mc_author/MC-07F/implementation for cold_*.json and mkdtemp roots (bypassing MC07F_BATCH_DIR); reviewer's run overwrote 7 frozen cold_*.json with byte-identical content", "medium"),
 ("F-N3", "5 cutover tests require repo-internal candidate config and marker (CONFIG_PATH_UNTRUSTED; marker.relative_to(REPO) raises ValueError for external roots instead of a clean CUTOVER refusal) — candidate qualification cannot be exercised from outside the repo tree", "medium"),
 ("F-N4", "r2 regression restoration partial: CAS switch/rollback ✓, every-turn re-verify (old path only) ✓, selector narrow API ✓; still absent: unpinned/pinned isolation, requested-via-API 400s, legacy-pin refusal, kb evidence provenance from pin", "low"),
 ("F-N5", "Mixed turn is commerce-failed + knowledge-ok; report's 'B_real_knowledge_mixed_supervisor ok' must not be read as mixed commerce success (M6-B5 / RC parity remaining)", "low"),
 ("F-N6", "cmd_inventory Windows pid liveness check is a no-op (only port 8774 is tested); report mentions PORT_CONFLICT fail-closed but unified_ui_app.py has no such string (binding SHA check present)", "info"),
 ("F-N7", "Alias semantic risk beyond the violations: '订单数'→M02 (valid delivered orders) and '销售额'→M01 vs M05 payment; composite regex is a finite list", "info"),
 ("F-N8", "Root concern sub-item not confirmed: author candidate grant literal == real scope SHA (69e6f549…)", "info"),
 ("F-N9", "Carried: MC-07E non-blocking boundaries (coverage int→float, dispatch witness gaps, dedup of failed rows, DW guard only with bound snapshot) unchanged by SHA", "info"),
]
LIMITATIONS = [
 "Zero real model/RF calls by reviewer: both transports stubbed+counted, httpx send guarded in knowledge-less probes; real Doris read-only used for 5 metric executions (1 under closed gate, 4 alias); blockers were confirmed locally so no additional model/retrieve budget was spent",
 "kb514 first-pin/alias/knowledge probes used the Temp released fixture (signed _NS); marker/default-policy probes used the real namespace read-only (verify_pin_strong/authoritative_tuple only, no retrieval); live API not started (8774 idle)",
 "Policy-active runtime behaviour was driven by patching commerce_default_bundle_policy.load_policy to a C candidate config (pure-function patch, disclosed) because COMMERCE_DEFAULT_BUNDLE_POLICY requires a repo-internal path; CLI was exercised in-process with the CLI module's REPO patched to a C mirror (grant = copied scope JSON, marker = C)",
 "Author's 5 cutover tests and the 20-metric test were not run under C (repo-internal constraints / budget); numeric backend, verifiers and the 20-metric Doris evidence are reused by SHA (adapter/context unchanged; metric_runner path unchanged except the alias wrapper)",
 "Disclosure: reviewer's author-suite run wrote 7 cold_*.json into E (byte-identical to frozen SHAs) — a write into E caused by the tests' hardcoded BATCH path; no other E writes (all other outputs under C)",
 "status() forged-adoption sub-case not dynamically reproduced (mirror broke readonly_ready); recorded as static",
]
flags = {"default_activation": False, "default_chat20_implemented": False, "local_default_metric_coverage": "8/20", "local_release_approved": False, "full_project_complete": False}
common = {"stage": "MC-07F", "review_id": "MC-07F-review-1", "verdict": "fail", "reviewer_session": ident["session_id"], "actual_turn": ident["actual_turn"], "native_tier": ident["native_tier"],
    "provider": ident["provider"], "model": ident["model"], "separate_from_both_authors": True, "producer_session": "session-b99909a4-f626-4589-ad20-0b92c54829a8", "producer_actual_turn": 17,
    "report_sha256": "1881d29a9380eb359cc9f97e3160bd57451d5288a9e6d0ad236a3496b5c984b2", "stopped_manifest_sha256": "54d9f8d2fbb9ae1ff831a1e20b8f110ebf386889b5c74933c19c9d5ae55b3346",
    "scope_sha256": "69e6f54961a83d022cce949bda901b5605bd02ec18001fc4ce81ebf2650a0f68",
    "verdict_basis": "All six root pre-review concerns reproduced on the real code path (five as blocking): default-path per-turn verify bypass (SQL under closed gate), namespace-unaware alias rewriting with wrong-metric/wrong-window publications, grant validated without approval semantics (CLI activates with a scope file), marker loss migrating old sessions to 514, and CLI CAS lost update; freeze/immutability, old-store conservation, warm-cache owner guard, selector narrow API and launcher/ledger checks are clean",
    "checks": [{"id": a, "name": b, "status": c, "evidence": d} for a, b, c, d in CHECKS], "blocking_findings": BLOCKING,
    "non_blocking_findings": [{"id": a, "title": b, "severity": c} for a, b, c in NON_BLOCKING], "limitations": LIMITATIONS,
    "implementation_approved": False, "candidate_qualification_approved": False, **flags, "kb_published_by_this_batch": False,
    "generated_at": now, "generated_at_tz": "Asia/Shanghai", "write_domain": str(CF), "stopped_writing": True}
if mode == "md":
    md = [f"# MC-07F 独立 Pro 审查报告（MC-07F-review-1）\n", f"- verdict: **{common['verdict']}**\n- reviewer_session: {common['reviewer_session']}（actual_turn 5，native_tier pro，yijing/glm-5.4）\n- producer_session: {common['producer_session']}（actual_turn 17，已 CLOSED 停写）\n- report_sha256: {common['report_sha256']}\n- stopped_manifest_sha256: {common['stopped_manifest_sha256']}\n- scope_sha256: {common['scope_sha256']}\n- generated_at: {now}\n"]
    md.append("\n## 结论\n\nfail。root 六项静态疑点全部在真实代码路径上复现，其中五项阻断：**F-B1** 默认运行时路径（`ask()`→`default_policy=True`）对已 pin kb514 会话跳过每 turn 强验证——gate 关闭/manifest 漂移/ns 失效均直接返回旧记录（verify_calls=0），真实 `rt.ask` 在 gate 关闭下执行 SQL 并发布 3 行；**F-B2** 别名规范化不区分 namespace 且静默改写——legacy 旧会话原支持句 `2018-06 商品销售额` 变 `DW_OWNER_MISMATCH`，kb514 下显式 `M17 … 差评率` 被当作 M16 发布、日窗 `06-10至06-12` 被当全月发布、跨月取首月、多 code 化一、`sql=/db=/group=` 被抹除后执行；**F-B3** root grant 运行时仅核非空 dict（非 64hex、不存在路径均 ACCEPTED），CLI `activate` 以 scope 文件（非审批件）作为 grant 成功激活（rc 0）；**F-B4** marker 丢失/篡改把旧无 pin 会话迁到 514，config 绑定 marker sha/roots 未消费；**F-B5** CLI `_cas_write_config` 无跨进程锁、共用 .tmp，真实并发复现 lost update（A/B 均 ok，A 覆盖 B）。冻结/不可变/旧库保全/热缓存 owner 守卫/selector 窄 API/launcher/账本均清白。候选资格不批准、最终激活不批准。\n")
    md.append("\n## Checks\n\n| id | 检查 | 状态 | 证据 |\n|---|---|---|---|\n")
    for a, b, c, d in CHECKS: md.append(f"| {a} | {b} | {c} | {d} |\n")
    md.append("\n## Blocking findings\n")
    for b in BLOCKING: md.append(f"\n### {b['id']} {b['title']}\n- 位置: {b['where']}\n- 实测: {b['observed']}\n- 违反: {b['violates']}\n")
    md.append("\n## Non-blocking findings\n\n| id | 标题 | 严重度 |\n|---|---|---|\n")
    for a, b, c in NON_BLOCKING: md.append(f"| {a} | {b} | {c} |\n")
    md.append("\n## Limitations\n"); [md.append(f"- {l}\n") for l in LIMITATIONS]
    md.append("\n## 报告标志\n\n- implementation_approved=false；candidate_qualification_approved=false；" + "；".join(f"{k}={v}" for k, v in flags.items()) + "；kb_published_by_this_batch=false\n- 正式默认未激活、repo config inactive、最终 adoption 不存在；不代 root 激活，失败交原作者窄修\n")
    md.append("\n## Fingerprints\n\n见 review.json 的 fingerprints（含 11 源当前版与旧字节归档、source_before/development_state_before manifest、r3→MC-07F 源 diff、冻结 config/marker、独立脚本与结果、本 review.md；不自引 JSON）。\n")
    (CF / "review.md").write_text("".join(md), encoding="utf-8"); print("wrote review.md")
else:
    fps = json.load(open(CF / "out" / "fingerprints_f.json", encoding="utf-8"))
    review = {**common, "fingerprints": [{"path": f["path"], "sha256": f["sha256"]} for f in fps]}
    (CF / "review.json").write_text(json.dumps(review, ensure_ascii=False, indent=2), encoding="utf-8"); print("wrote review.json fingerprints", len(fps))
