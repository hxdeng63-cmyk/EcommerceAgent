# -*- coding: utf-8 -*-
"""Build r3 review.md then review.json (fingerprints include review.md; JSON not self-referenced)."""
import json, sys, datetime
from pathlib import Path
C3 = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_r3")
mode = sys.argv[1] if len(sys.argv) > 1 else "md"
ident = json.loads((C3 / "reviewer_identity_turn4.json").read_text(encoding="utf-8"))
runs = {n: json.load(open(C3 / "out" / "runs" / f"{n}.json", encoding="utf-8")) for n in ("legacy", "kb514", "concurrent", "single_shot", "mixed", "supervisor", "unexpected", "combined", "numeric_entry")}
now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(timespec="seconds")
lc, kc, cc = runs["legacy"]["counts"], runs["kb514"]["counts"], runs["concurrent"]["counts"]
CHECKS = [
 ("C01", "reviewer identity turn4 SHA256 + fields", "pass", "841536f5… match; session-c81703e8-ce92-46f6-961c-5dc4e3c10b33, actual_turn=4, native_tier=pro, yijing/glm-5.4, separate_from_both_authors=true"),
 ("C02", "independence / write domain", "pass", "not either author; no dispatch/management tools; only mc07e_pro_review_r3 written (v1 review.json 91241427… and r2 review.json 2aa400b2… unchanged); nothing written to E (47 recent E files all timestamped 15:18–15:39:46 = author actual15 window; reviewer turn started 15:43)"),
 ("C03", "r3 anchors SHA256 (manifest/report/scope)", "pass", "e27bc63c… 314e9260… 3d964eec… match"),
 ("C04", "frozen batch r3 52 files", "pass", "52/52 pre and post review"),
 ("C05", "in-repo immutable witnesses 877", "pass", "877/877"),
 ("C06", "external witnesses 16", "pass", "16/16"),
 ("C07", "source_before (4 archives) + historical substitutions", "pass", "4/4 archives == old SHA; old SHAs present in r2 freeze (36fa4ffb…); current live == r3 frozen; exactly 4 changed (specialists.py, unified_runtime.py, test_bundle_entry_isolation.py, test_metric_entry_assembly.py); r2 freeze and root rejection (0a708f46…) preserved"),
 ("C08", "reuse by SHA of r2-verified logic", "pass", "byte-identical to r2: unified_commerce_adapter.py, commerce_metric_entry.py, commerce_bundle_runtime.py, unified_fact_guard.py, unified_metric_fact_guard.py, conversation.py, unified_router.py, test_metric_fact_guard.py → B2 DW guard / 20-Doris / N1 coverage / N4 hints / narrow dispatch reused; unified_runtime.py diff limited to _knowledge_factory preload for both namespaces (out/source_diff_r2_r3.patch) — _run_bounded/ask/_with_guard unchanged"),
 ("C09", "numeric chain intact through modified runtime (real Doris, TestClient)", "pass", f"M18 4 rows/12 facts and M19 coverage 3 facts succeeded+published under kb514 pin, report DV==owner DW, report_sha256==file; legacy pin + M02 refused (failed, no report, 0 rows); model transports 0 calls (numeric_entry counts {runs['numeric_entry']['counts']['bounded_post_chat']}/{runs['numeric_entry']['counts']['charged_call_once']})"),
 ("C10", "R2-B1 closed: kb514 knowledge turn real path (cold process)", "pass", f"action=knowledge error=null; tool 1×: kb_version commerce-kb-514-v1 == pin, entry_count_total 2 == V2 state entries, histogram {runs['kb514']['tool'][0]['hist']} == state entries ktype counts, entries 2, evidence kb514 from pin; v2_query={kc['v2_query']} rf_retrieve={kc['rf_retrieve']} bounded_post_chat={kc['bounded_post_chat']} unexpected={kc['unexpected']} httpx_send={kc['httpx_send']}; V2 has no manifest attribute (no fake manifest added)"),
 ("C11", "R2-B2 closed: legacy knowledge turn real path (cold process)", "pass", f"action=knowledge error=null; tool 1×: kb_version commerce-m5-kb-v1, entry_count_total 28 == real legacy manifest, histogram {runs['legacy']['tool'][0]['hist']} == real manifest ktype counts, entries 10 retrieved; legacy_query={lc['legacy_query']} (services.commerce_knowledge.CommerceKnowledge — the class the runtime actually uses) rf_retrieve={lc['rf_retrieve']} bounded_post_chat={lc['bounded_post_chat']} unexpected={lc['unexpected']}; answer is a summary, not a receipt"),
 ("C12", "two sessions concurrent (cold process)", "pass", f"kb514 and legacy turns both action=knowledge error=null; tool versions {sorted(t['kb_version'] for t in runs['concurrent']['tools'])}; distinct identities; legacy_query={cc['legacy_query']} v2_query={cc['v2_query']} rf_retrieve={cc['rf_retrieve']} unexpected={cc['unexpected']}"),
 ("C13", "shared tool via real local bounded-model tool-calling (cold processes)", "pass", f"single_shot: tool 1× kb514 version, bpc=1; mixed (action={runs['mixed']['turn']['action']}, cap={runs['mixed']['turn']['capability_effective']}): tool {len(runs['mixed']['tools'])}× kb514 only, identity resolved from contextvar (bundle_identity=None passed), bpc={runs['mixed']['counts']['bounded_post_chat']}; supervisor (mode=supervisor, cap={runs['supervisor']['turn']['capability_effective']}): tool 1× kb514 only, bpc={runs['supervisor']['counts']['bounded_post_chat']}; no degraded/error; unexpected=[] (routing stub emits task(business_knowledge_agent) on first bounded call)"),
 ("C14", "negatives/edges honest", "pass", "unexpected transport detected (bounded_post_chat counted as unexpected when not allowed); not-ready namespace → BUNDLE_NOT_READY/PIN_VERIFY_FAILED before any tool/model/query; RF transport error → tool degraded KNOWLEDGE_SEMANTIC_UNAVAILABLE, 0 entries, answer is an honest receipt; empty RF result → 0 entries, no fake entries, non-receipt summary"),
 ("C15", "pin tuple / cache / identity / in-flight / restart", "pass", "requested=legacy under kb514 pin ignored (requested_ignored=true, full pin tuple equal); cache keyed per namespace with distinct objects (legacy CommerceKnowledge vs kb514 CommerceKnowledgeV2); identity guard: foreign identity on cache miss → KNOWLEDGE_BUNDLE_NOT_LOADED, on cache hit returns that identity's own object (observed, see N-r3-2); in-flight kb514 turn kept owner across mid-flight switch to legacy, next turn legacy; restart restored same conversation/identity"),
 ("C16", "author r3 tests re-run from path-redirected copies (outputs to r3)", "pass", "14/14: test_bundle_entry_isolation 8 (4 cold cases), SharedToolPaths 3 (cold), ContextPropagation 1, tamper 2; author originals untouched (freeze 52/52 post-review)"),
 ("C17", "test coverage change vs r2", "note", "test_bundle_entry_isolation: 9 r2 tests removed (unpinned/pinned isolation, every-turn re-verify, CAS switch/rollback, requested-via-API 400, legacy-pin refusal, kb evidence provenance, 2 identity tests replaced) → 8; assembly: 4 removed (20-metric → zero-transport variant, legacy refusal → bounded-planner-stub variant, verify_fact routing, cancel) → 11 incl. 3 shared-tool; logic of removed tests lives in unchanged files (reused by SHA) but the regression net shrank (N-r3-1)"),
 ("C18", "live kb514 namespace observed read-only", "pass", "commerce-kb-514-v1, release_seq 1, state released, gate open, entry_count 53, manifest 83ec4d1f… (published by other thread, root-signed elsewhere); reviewer did not pin/retrieve against it"),
 ("C19", "producer stopped writing / no drift; reviewer no pyc under E", "pass", "52+877+16 match post-review; reviewer runs all -B with PYTHONDONTWRITEBYTECODE=1"),
]
BLOCKING = []
NON_BLOCKING = [
 ("N-r3-1", "Test coverage regression: 9 r2 isolation tests removed and only partially re-homed (isolation, every-turn re-verify, CAS switch/rollback, requested-via-API 400, kb evidence provenance); product logic unchanged (reused by SHA) — recommend restoring them", "medium"),
 ("N-r3-2", "specialists._knowledge() enforces the turn-identity guard only on cache miss; on cache hit a foreign identity already loaded in-process returns its own bundle's object. Not reachable via runtime paths (identity always from the owner snapshot/contextvar) — hardening note", "low"),
 ("N-r3-3", "Dual module instances of commerce_knowledge / commerce_knowledge_release (top-level vs services.* package path): two legacy CommerceKnowledge classes per process; registry_summary() still constructs a second legacy object inside kb514 turns (N-r2-7 persists); hygiene only", "info"),
 ("N-r3-4", "Author's r3 tests write temp roots and cold_*.json into BATCH = Temp/mc_author/MC-07E/revision3 (E:), including overwriting frozen cold evidence if re-run as-is; reviewer ran path-redirected copies", "info"),
 ("N-r3-5", "test_requested_enum_and_notready pins kb514 against the live real namespace (read-only verify_pin_strong) — acceptable but couples the test to live state", "info"),
 ("N-r3-6", "Carried from r2 (unchanged sources): N-r2-1 coverage int→float accepted; N-r2-2 dispatch start/end removal skips witness, group/measure unwitnessed; N-r2-3 joint conserving coverage fake undetectable file-internally; N-r2-4 DW_OWNER_MISMATCH reason only via task_status; N-r2-5 dedup reuses failed row after switch; N-r2-6 metric report kb_version=null under kb514; N-r2-10 DW guard only when owner snapshot bound; N3 published wrapper for non-succeeded with 0 numbers", "info"),
]
LIMITATIONS = [
 "Model transports replaced at transport level by counted local stubs (bounded_post_chat / BoundedChargedCommerceModel._call_once); answers are stub summaries, not real model text; mixed/supervisor were driven by a routing stub emitting task(business_knowledge_agent) on the first bounded call — the real agent loop, real tool, real query and real RF parsing executed",
 "kb514 pinned paths used the Temp strictly-released fixture (2 entries) + faithful RF transport stub (legacy table built from the real legacy manifest entries); the real namespace (53 entries) was only observed read-only — not pinned/retrieved (other independent Pro / root-signed)",
 "Per instruction, the 20-metric Doris run, legacy 81, kb selector 39 and full 48 were not re-run (reused by SHA from r2); numeric chain spot-checked via M18/coverage + legacy refusal through the modified unified_runtime.py",
 "httpx.Client.send was guarded in cold knowledge cases (0 attempts); the TestClient numeric entry ran without that guard because Starlette's in-process transport is httpx-based — model transports were stubbed and counted (0 calls) there",
 "Author's two r3 test files were executed from path-redirected copies (BATCH → r3); their original BATCH outputs were not regenerated",
]
flags = {"default_activation": False, "default_chat20_implemented": False, "local_default_metric_coverage": "8/20", "local_release_approved": False, "full_project_complete": False, "kb_published_by_this_batch": False}
common = {"stage": "MC-07E/revision3", "review_id": "MC-07E-review-3", "verdict": "pass",
    "reviewer_session": ident["session_id"], "actual_turn": ident["actual_turn"], "native_tier": ident["native_tier"], "provider": ident["provider"], "model": ident["model"], "separate_from_both_authors": True,
    "producer_session": "session-b99909a4-f626-4589-ad20-0b92c54829a8", "producer_actual_turn": 15,
    "report_sha256": "314e9260aea480a64c8a44937e0825cc94b079966daeb19189b5ab71ac68e3cf",
    "stopped_manifest_sha256": "e27bc63c63dc3b5f7fba8e8210edf6b0eb74f9225e4652f177ae40786d8af02c",
    "scope_sha256": "3d964eec6a887e18c680f82f5bef7fcfdf502f9ae28d32b3c0163f6982842d34",
    "verdict_basis": "R2-B1 and R2-B2 closed on the real consumer path in independent cold processes (kb514 V2 turn success with state-derived histogram and pin provenance; legacy full-identity turn with real CommerceKnowledge.query>0 and the real 28-entry manifest histogram); shared tool verified through real bounded-model tool-calling for single-shot/mixed/supervisor; pin tuple, per-namespace cache, not-ready/RF-error/empty honesty, in-flight owner and restart verified; numeric chain intact; freeze/immutability clean; no blocking finding",
    "checks": [{"id": a, "name": b, "status": c, "evidence": d} for a, b, c, d in CHECKS], "blocking_findings": BLOCKING,
    "non_blocking_findings": [{"id": a, "title": b, "severity": c} for a, b, c in NON_BLOCKING], "limitations": LIMITATIONS,
    "code_assembly_approved": True, **flags, "kb_published_observed_live_by_other_thread": True,
    "kb_publication_approval": "not judged by this reviewer (root-signed elsewhere / KB current pointer)",
    "generated_at": now, "generated_at_tz": "Asia/Shanghai", "write_domain": str(C3), "stopped_writing": True}
if mode == "md":
    md = [f"# MC-07E/revision3 独立 Pro 审查报告（MC-07E-review-3）\n", f"- verdict: **{common['verdict']}**\n- reviewer_session: {common['reviewer_session']}（actual_turn 4，native_tier pro，yijing/glm-5.4）\n- producer_session: {common['producer_session']}（actual_turn 15，已 CLOSED 停写）\n- report_sha256: {common['report_sha256']}\n- stopped_manifest_sha256: {common['stopped_manifest_sha256']}\n- scope_sha256: {common['scope_sha256']}\n- generated_at: {now}\n"]
    md.append("\n## 结论\n\npass。R2-B1/R2-B2 在真实消费者路径上闭合（两条正向各在独立冷进程验证后组合）：kb514 知识轮 → 真实 CommerceKnowledgeV2.query>0，版本/直方图来自真实 pin 与 V2 state（无 manifest 伪造）；legacy 完整 identity → 真实 CommerceKnowledge.query>0，返回已签旧 28 条目直方图与 10 条检索条目，成功 answer。共享 tool 在 single-shot/mixed/supervisor 的真实本地有界模型 tool-calling 路径均被覆盖（kb514 版本唯一、无降级）。requested 不改已 pin 完整 tuple、缓存按 namespace 隔离、not-ready/RF 异常/空结果均如实、在途 owner 与重启保持。numeric 链经修改后 runtime 定点实测完好；冻结 52/877/16 无漂移；无阻断缺陷。\n")
    md.append("\n## Checks\n\n| id | 检查 | 状态 | 证据 |\n|---|---|---|---|\n")
    for a, b, c, d in CHECKS: md.append(f"| {a} | {b} | {c} | {d} |\n")
    md.append("\n## Blocking findings\n\n无。\n")
    md.append("\n## Non-blocking findings\n\n| id | 标题 | 严重度 |\n|---|---|---|\n")
    for a, b, c in NON_BLOCKING: md.append(f"| {a} | {b} | {c} |\n")
    md.append("\n## Limitations\n"); [md.append(f"- {l}\n") for l in LIMITATIONS]
    md.append("\n## 报告标志\n\n- code_assembly_approved=true；" + "；".join(f"{k}={v}" for k, v in flags.items()) + "\n- kb_published_observed_live_by_other_thread=true（只读观察 commerce-kb-514-v1/seq1/released/gate open/53 entries）；发布是否批准见 KB 当前指针/root 签收，本员不代判\n")
    md.append("\n## Fingerprints\n\n见 review.json 的 fingerprints（含新 4 源当前版与旧字节归档、source_before manifest、r3 freeze、未变关键源、独立脚本与结果、本 review.md；不自引 JSON）。\n")
    (C3 / "review.md").write_text("".join(md), encoding="utf-8"); print("wrote review.md")
else:
    fps = json.load(open(C3 / "out" / "fingerprints_r3.json", encoding="utf-8"))
    review = {**common, "fingerprints": [{"path": f["path"], "sha256": f["sha256"]} for f in fps]}
    (C3 / "review.json").write_text(json.dumps(review, ensure_ascii=False, indent=2), encoding="utf-8"); print("wrote review.json fingerprints", len(fps))
