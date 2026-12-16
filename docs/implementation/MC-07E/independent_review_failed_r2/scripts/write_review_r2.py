# -*- coding: utf-8 -*-
"""Build r2 review.md then review.json (fingerprints include review.md; JSON is not self-referenced)."""
import json, sys, datetime
from pathlib import Path
C2 = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_r2")
mode = sys.argv[1] if len(sys.argv) > 1 else "md"
ident = json.loads((C2 / "reviewer_identity_turn3.json").read_text(encoding="utf-8"))
now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(timespec="seconds")

CHECKS = [
 ("C01", "reviewer identity turn3 SHA256 + fields", "pass", "32b59a63… match; session-c81703e8-ce92-46f6-961c-5dc4e3c10b33, actual_turn=3, native_tier=pro, yijing/glm-5.4, separate_from_both_authors=true"),
 ("C02", "independence / write domain", "pass", "not either author; no dispatch, no management tools; all outputs under mc07e_pro_review_r2 (v1 review.json sha 91241427… unchanged)"),
 ("C03", "r2 anchors SHA256 (manifest/scope/report/source-manifest)", "pass", "36fa4ffb… e0ebb526… d416f876… 7660a647… all match"),
 ("C04", "frozen batch r2 143 files", "pass", "143/143 pre and post review"),
 ("C05", "in-repo immutable witnesses 730", "pass", "730/730 (scope map == manifest map)"),
 ("C06", "external witnesses 16", "pass", "16/16"),
 ("C07", "revision2_source: 12 old-byte archives + current==frozen", "pass", "12/12 archives == old SHA; old SHAs present in prior failed freeze (aca92b46…) files/immutable maps; current live == r2 frozen; 7 changed (adapter, runtime, metric_entry, unified_metric_fact_guard, 3 tests) / 5 unchanged; prior freeze and root rejection (90ac6cb2…) preserved"),
 ("C08", "B1 context propagation across _run_bounded (copy_context().run)", "pass", "raw threading.Thread propagates=false (expected); real _run_bounded propagates=true; simulated turn → _knowledge_factory identity == kb514 pin; real commerce turn → guard thread identity == pin; two concurrent sessions → {kb514 identity, legacy identity} each with own bundle; restart → same conv/identity; in-flight metric task kept owner DW 514 across mid-flight switch to legacy, next turn legacy (probe_b1.json)"),
 ("C09", "B1 real knowledge path under kb514 pin (real V2 + RF stub, LLM stub)", "fail_blocking", "rt.ask(capability=knowledge) → error {code: AttributeError, detail: 'CommerceKnowledgeV2' object has no attribute 'manifest'} (specialists.py L371); direct tool.invoke same; real V2 has no manifest attr (v2api.json); isolated run of author's own test_pinned_kb514_thread_routes_knowledge_to_same_bundle errors identically (toolrepro)"),
 ("C10", "B1 real knowledge path under legacy pin", "fail_blocking", "propagated identity 'legacy:<pin_sha>' not accepted by specialists._knowledge (only None/'legacy'/'legacy:') → KNOWLEDGE_BUNDLE_NOT_LOADED → CommerceKnowledge.query calls=0; answer = KNOWLEDGE_SEMANTIC_UNAVAILABLE receipt while evidence still labels commerce-m5-kb-v1 (legacykn.json); regression vs r1 where identity was None"),
 ("C11", "B2 legacy pin (DW b1bc) + metric → refused before SQL", "pass", "M01/M02/M05/M18/M19: state=failed, readonly factory built=0, no result_ref, 0 core rows; task row error_code=BundleNotReady msg 'DW_OWNER_MISMATCH: metric 链执行 DW 514423729791… != owner snapshot DW b1bc516f5a49…'; reason retrievable via task_status (probe_b2.json, probe_n.json)"),
 ("C12", "B2 kb514 pin + 20 metrics via TestClient real chain", "pass", "20/20 succeeded+published, bundle kb514, report parent DV == owner DW 514423729791… for all 20, versions.d6 == owner, report_sha256 == file SHA, 20 unique tasks, facts>0 all"),
 ("C13", "B2 kb514 pin + legacy question; legacy pin + M99; requested=legacy under pin", "pass", "kb514+legacy question → failed (DW mismatch), bundle stays kb514, no result_ref; legacy+M99 → legacy chain (planner model blocked in reviewer run), bundle legacy; requested=legacy ignored (requested_ignored=true, succeeded under kb514)"),
 ("C14", "idempotent reuse / cancel / non-succeeded wrapper", "pass", "dedup_existing same task, tasks delta 0; cancel terminal_noop; cancelled wrapper 0 numbers (N3 boundary preserved)"),
 ("C15", "N1 coverage conservation", "pass_with_gaps", "rejected: coverage/labelled/eligible tamper, bool, negative, string, missing key, extra fake field, relabel, labelled>eligible, joint non-conserving (0.7 vs 100/200), joint zero+ratio, backend-only tamper (11+); published: joint conserving fake (100/200/0.5 both sides — file-internal limit), eligible 0 + coverage NULL (contract positive), labelled 278.0 float (Python 278.0==278) — see non-blocking; M19 default 8 theme rows (sum>1) still published"),
 ("C16", "N2 dispatch/window/metric_code witnesses", "pass_with_gaps", "rejected: dispatch end, dispatch metric, plan metric_code, envelope metric_code; published: dispatch start/end key removed (witness skipped when key absent), dispatch group/measure not witnessed (info)"),
 ("C17", "N4 planner hints same owner bundle", "pass", "kb514 snapshot → router.model is owner, legacy planner knowledge is CommerceKnowledgeV2 (services.commerce_knowledge_v2), hint source kb514; cold cache + invalid namespace → knowledge None + hint available=false error_code KB514_NAMESPACE_DIR_INVALID (not silent legacy); no snapshot → legacy CommerceKnowledge (probe_n4.json)"),
 ("C18", "verify_fact narrow dispatch unchanged", "pass", "unified_fact_guard.py byte-identical to r1 (f8560ac7…); metric_surface_v1. prefix → signed verify_metric_fact"),
 ("C19", "author r2 tests re-run (model HTTP blocked)", "pass", "test_metric_entry_assembly 10 + test_bundle_entry_isolation 12 + test_metric_fact_guard 14 = 36/36; legacy 5 modules 81/81 (0 model calls); kb selector 38/39 (1 error = MAX_PATH WinError 206 in reviewer deep TEMP; author log 39/39); 4 model transport calls blocked in author suite"),
 ("C20", "M10/M11 group contract (no test masking)", "pass", "'M11 2018-06 group=category' → signed router decision unsupported (UNSUPPORTED_INTENT, 81 ms, zero model HTTP, no crash); legal 'M11 2018-06'/'M10 2018-06' succeed (in 20/20 set)"),
 ("C21", "metrics endpoint honesty + live namespace observation", "pass", "registered 20, default_activated false, default_chat20_implemented false, coverage 8/20, kb514_bundle_ready=true (live); real metadata observed read-only: commerce-kb-514-v1, release_seq 1, state released, gate open, entry_count 53, manifest 83ec4d1f… (published by other thread, not this batch)"),
 ("C22", "producer stopped writing / no drift; reviewer wrote nothing to E", "pass", "143+730+16 match post-review; only 2 .pyc under E services/__pycache__ timestamped 14:31:08 (author window, before reviewer turn3 14:44); reviewer runs all -B"),
 ("C23", "legacy8 positive path end-to-end", "not_verified", "reviewer blocked model HTTP (legacy planner needs model); author legacy 81/81 pass is the evidence; B2 refusal/mismatch logic verified before planner"),
]

BLOCKING = [
 {"id": "R2-B1", "title": "kb514 knowledge path crashes in the real turn: knowledge_explain reads k.manifest but CommerceKnowledgeV2 has no manifest",
  "where": "agent/unified/specialists.py L368-373 (make_knowledge_explain_tool normal path) — unchanged in r2; services/commerce_knowledge_v2.CommerceKnowledgeV2 exposes capabilities/pointer/query/rf/state only",
  "observed": "real rt.ask(capability=knowledge) under kb514 pin (Temp released + RF stub + LLM stub) → error {code: AttributeError, detail_masked: \"'CommerceKnowledgeV2' object has no attribute 'manifest'\"}; direct tool.invoke identical; the author's own test method run in isolation errors identically — it passes inside the suite only when retrieval takes the degraded early-return path (probe_b1c.json, toolrepro.json)",
  "violates": "knowledge/supervisor/mixed/guard 每条真实路径都收到 owner 完整不可变 snapshot 并真实工作; 不能直接调用 _knowledge(snap.identity) 代替真实边界",
  "why_author_missed": "probe_b1_b2 and tests only record the identity passed to knowledge_single_shot_subagent; none assert the turn/tool outcome; supervisor/mixed share the same tool (static; not executed by reviewer to avoid research/LLM HTTP)"},
 {"id": "R2-B2", "title": "Regression: legacy knowledge turns no longer retrieve — propagated identity 'legacy:<pin_sha>' is rejected by _knowledge() as KNOWLEDGE_BUNDLE_NOT_LOADED",
  "where": "services/unified_runtime.py _knowledge_factory (ident = snap.identity for legacy snapshots; knowledge_for_snapshot pre-load skipped for namespace legacy) + agent/unified/specialists.py _knowledge (accepts only None/'legacy'/'legacy:' as legacy)",
  "observed": "real legacy rt.ask(capability=knowledge) → knowledge runnable bundle_identity='legacy:4350b2c8…' → tool: KNOWLEDGE_SEMANTIC_UNAVAILABLE, detail 'KB construct failed: BundleNotReady: KNOWLEDGE_BUNDLE_NOT_LOADED: legacy:4350b2…'; CommerceKnowledge.query calls = 0; answer is the degraded receipt; evidence still labels kb_version commerce-m5-kb-v1 (legacykn.json)",
  "violates": "B1 closure must not break the existing legacy knowledge path; old thread/legacy behaviour preserved; evidence must reflect actual retrieval",
  "why_author_missed": "test_knowledge_identity_propagates… asserts ids[-1].startswith('legacy:') (codifies the unmapped identity) and never checks the turn outcome"},
]

NON_BLOCKING = [
 ("N-r2-1", "Coverage witness accepts int→float type change (labelled 278.0) because Python 278.0==278; surface type not validated", "low"),
 ("N-r2-2", "Dispatch witness skipped when dispatch kwargs start/end key removed; dispatch group/measure/theme args not witnessed (numbers still bound by three window witnesses)", "low"),
 ("N-r2-3", "Joint conserving coverage fake (surface+backend both 100/200/0.5) publishes — file-internal consistency cannot detect; needs independent witness (e.g., labelled == M19 rows denominator in default report, or SQL re-run)", "medium"),
 ("N-r2-4", "DW_OWNER_MISMATCH surfaces in ask body as state=failed with error=null; reason only via task_status (NF2 masked) — pre-existing failed-task contract; consider structured pre-task rejection like BUNDLE_NOT_READY", "low"),
 ("N-r2-5", "Same-conversation dedup reuses the failed DW_OWNER_MISMATCH row after an explicit bundle switch (frozen TaskStore '同会话全状态复用') — usability wart, pre-existing", "low"),
 ("N-r2-6", "Metric report versions.kb_version=None under kb514 pin (metric chain knowledge=None; honest unknown, not legacy); response bundle carries the pin", "info"),
 ("N-r2-7", "registry_summary() constructs a legacy CommerceKnowledge twice per kb514 knowledge turn for static registry fields (kb_version not surfaced in tool return) — hygiene", "info"),
 ("N-r2-8", "kb selector test 1 error is environment (MAX_PATH 260 under reviewer deep TEMP); author log 39/39", "info"),
 ("N-r2-9", "Author's r2 suite attempts model HTTP (4 transport calls blocked in reviewer run) — '零外部模型' holds for the metric chain, not for the legacy-question test", "info"),
 ("N-r2-10", "Adapter DW guard applies only when an owner snapshot is bound (unified runtime always binds; U1-01 independent entry without snapshot runs unguarded — documented compat boundary)", "info"),
 ("N-r2-11", "Two .pyc under E services/__pycache__ at 14:31:08 (author window); not frozen files, no drift", "info"),
 ("N3", "Non-succeeded published wrapper with 0 numbers retained as honest boundary (allowed)", "info"),
]

LIMITATIONS = [
 "Zero model HTTP enforced by blocking agent.unified.model.bounded_post_chat and BoundedChargedCommerceModel._call_once in all reviewer r2 runs; legacy-planner outcomes under reviewer runs are 'blocked', not product verdicts; legacy8 positive path not end-to-end verified by reviewer (author legacy 81/81)",
 "kb514-pinned paths used the Temp strictly-released fixture (signed KB514B _NS) + faithful RF stub; the real namespace was only observed read-only (metadata) — not pinned/retrieved (the other independent Pro reviews real publication/retrieval)",
 "Supervisor/mixed path not executed (research/LLM HTTP risk); its failure is inferred from the shared make_knowledge_explain_tool",
 "Disclosure: in turn2 (r1) the reviewer re-ran the author's r1 suites without a model-HTTP block; a model key is configured in env files, so the author's legacy-question test may have issued model HTTP then. Reviewer's own r1 probes stubbed the LLM",
 "Full 48 matrix / 9 CSV / M19 rebuild not run (reused by SHA per instruction); author's 105 (r1) = 88+17 and r2 117 = 81+7+29 are reported as author counts, not re-summed",
 "Joint conserving coverage fake is undetectable by file-internal verification (see N-r2-3)",
]

flags = {"default_activation": False, "default_chat20_implemented": False, "local_default_metric_coverage": "8/20", "local_release_approved": False,
         "full_project_complete": False, "kb_published_by_this_batch": False}
review_common = {"stage": "MC-07E/revision2", "review_id": "MC-07E-review-2", "verdict": "fail",
    "reviewer_session": ident["session_id"], "actual_turn": ident["actual_turn"], "native_tier": ident["native_tier"], "provider": ident["provider"], "model": ident["model"],
    "separate_from_both_authors": True, "producer_session": "session-b99909a4-f626-4589-ad20-0b92c54829a8", "producer_actual_turn": 14,
    "report_sha256": "d416f8760ac9385df312eb8d623e3e612e599de020cd5dd558ae3c263bfc14eb",
    "stopped_manifest_sha256": "36fa4ffb6beadc5cdb0f87ae13d78493015b4c7afbf534b7aae1c431c570e1b0",
    "scope_sha256": "e0ebb52689286e7ebdf38252c2001fc86f4e0b40306344bf53c999fa98ebeb47",
    "verdict_basis": "B2 (DW owner consistency) closed and verified; B1 propagation mechanism fixed, but the knowledge sub-path — the snapshot's main consumer — crashes under kb514 (R2-B1) and is regressed to no-retrieval under legacy (R2-B2); N1/N2/N4 closed with minor gaps",
    "checks": [{"id": a, "name": b, "status": c, "evidence": d} for a, b, c, d in CHECKS], "blocking_findings": BLOCKING,
    "non_blocking_findings": [{"id": a, "title": b, "severity": c} for a, b, c in NON_BLOCKING], "limitations": LIMITATIONS,
    "code_assembly_approved": False, **flags,
    "kb_published_observed_live_by_other_thread": True, "kb_publication_approval": "not judged by this reviewer (see KB current pointer / KB Pro)",
    "generated_at": now, "generated_at_tz": "Asia/Shanghai", "write_domain": str(C2), "stopped_writing": True}

if mode == "md":
    md = [f"# MC-07E/revision2 独立 Pro 审查报告（MC-07E-review-2）\n", f"- verdict: **{review_common['verdict']}**\n- reviewer_session: {review_common['reviewer_session']}（actual_turn 3，native_tier pro，yijing/glm-5.4）\n- producer_session: {review_common['producer_session']}（actual_turn 14，已 CLOSED 停写）\n- report_sha256: {review_common['report_sha256']}\n- stopped_manifest_sha256: {review_common['stopped_manifest_sha256']}\n- scope_sha256: {review_common['scope_sha256']}\n- generated_at: {now}\n"]
    md.append("\n## 结论\n\nfail。冻结 143/730/16 全部无漂移，12 源旧字节见证完整；**B2 已闭合**（legacy pin b1bc 下 metric 在 SQL 前拒绝 DW_OWNER_MISMATCH、kb514 pin 下 20/20 真实链执行 DW==owner）；N1/N2/N4 已闭合（含少量小缺口）；**B1 传播机制已修**（contextvar 真实穿越 _run_bounded、在途 owner 不受切换影响、重启/并发不串），但其主要消费者——knowledge 子路径——在 kb514 下真实崩溃（R2-B1），在 legacy 下回归为不检索（R2-B2）。\n")
    md.append("\n## Checks\n\n| id | 检查 | 状态 | 证据 |\n|---|---|---|---|\n")
    for a, b, c, d in CHECKS: md.append(f"| {a} | {b} | {c} | {d} |\n")
    md.append("\n## Blocking findings\n")
    for b in BLOCKING:
        md.append(f"\n### {b['id']} {b['title']}\n- 位置: {b['where']}\n- 实测: {b['observed']}\n- 违反: {b['violates']}\n- 作者未覆盖原因: {b['why_author_missed']}\n")
    md.append("\n## Non-blocking findings\n\n| id | 标题 | 严重度 |\n|---|---|---|\n")
    for a, b, c in NON_BLOCKING: md.append(f"| {a} | {b} | {c} |\n")
    md.append("\n## Limitations\n"); [md.append(f"- {l}\n") for l in LIMITATIONS]
    md.append("\n## 报告标志\n\n- code_assembly_approved=false；" + "；".join(f"{k}={v}" for k, v in flags.items()) + "\n- kb_published_observed_live_by_other_thread=true（只读观察 commerce-kb-514-v1/seq1/released/gate open/53 entries）；发布是否批准见 KB 当前指针，本员不代判\n")
    md.append("\n## Fingerprints\n\n见 review.json 的 fingerprints（含 12 源当前版与旧字节归档、r2 freeze、旧源 manifest、独立脚本与结果、本 review.md；不自引 JSON）。\n")
    (C2 / "review.md").write_text("".join(md), encoding="utf-8"); print("wrote review.md")
else:
    fps = json.load(open(C2 / "out" / "fingerprints_r2.json", encoding="utf-8"))
    review = {**review_common, "fingerprints": [{"path": f["path"], "sha256": f["sha256"]} for f in fps]}
    (C2 / "review.json").write_text(json.dumps(review, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote review.json fingerprints", len(fps))
