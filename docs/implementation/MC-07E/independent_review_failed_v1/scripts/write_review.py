# -*- coding: utf-8 -*-
"""Build review.json + review.md for MC-07E-review-1 from verified facts. Writes only in reviewer C dir."""
import json, datetime
from pathlib import Path
C = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1")
R = r"E:\python\code\MultiAgent"
ident = json.loads((C / "reviewer_identity_turn2.json").read_text(encoding="utf-8"))
fps = json.load(open(C / "out" / "fingerprints.json", encoding="utf-8"))
now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(timespec="seconds")

CHECKS = [
    {"id": "C01", "name": "reviewer identity file SHA256 + fields", "status": "pass",
     "evidence": "reviewer_identity_turn2.json sha fbd01227… == expected; session_id=session-c81703e8-ce92-46f6-961c-5dc4e3c10b33, actual_turn=2, native_tier=pro, provider=yijing, model=glm-5.4, separate_from_both_authors=true"},
    {"id": "C02", "name": "independence from both authors", "status": "pass",
     "evidence": "reviewer != session-b99909a4-f626-4589-ad20-0b92c54829a8 (impl author) and != session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869 (KB author); no subagents, no management tools, no dispatch"},
    {"id": "C03", "name": "frozen anchor SHA256 (manifest/scope/report/dispatch/race-record)", "status": "pass",
     "evidence": "aca92b46… 09018571… 908f5872… 3496dcf7… 3728e140… all match (out/verify_freeze.json)"},
    {"id": "C04", "name": "frozen batch 37 files unchanged", "status": "pass", "evidence": "37/37 SHA256 match, 0 mismatch, 0 missing"},
    {"id": "C05", "name": "in-repo immutable witnesses 690 unchanged", "status": "pass", "evidence": "690/690 match; scope immutable map == manifest immutable map"},
    {"id": "C06", "name": "out-of-repo external witnesses 16 unchanged", "status": "pass", "evidence": "16/16 match (out/verify_external16.json)"},
    {"id": "C07", "name": "source-before old-byte archives + U3 ledger binding", "status": "pass",
     "evidence": "6/6 archives == recorded old SHA; u3_status.json sha 206811c7… matches; current files == frozen SHA (5 evolved as authorized, conversation.py byte-identical to old); old ledger untouched"},
    {"id": "C08", "name": "scope: 6 allowed existing + 4 new all frozen; no out-of-scope source", "status": "pass", "evidence": "allowed_existing_all_frozen=true; 4 new files exist and frozen"},
    {"id": "C09", "name": "real unified entry chain FastAPI→UnifiedRuntime→task store→entry_runner→metric graph→real readonly Doris→report→project_metric_facts→verify_fact→compose", "status": "pass",
     "evidence": "author tests/test_metric_entry_assembly.py re-run 8/8 (20/20 metrics succeeded+published, report_sha256 == file SHA, result_ref report.json); reviewer baseline M02/M18/M19 succeeded/published via real rt.ask"},
    {"id": "C10", "name": "numeric accuracy/conservation on real reports (M18 4 rows, M19 8 themes + coverage, M02 NULL)", "status": "pass",
     "evidence": "M18 sum(value)=1.000000000000000000000000000, sum(numerator_amount)=1012090.68==denominator, per-row ratio ok; M19 8 themes, ratio==numerator/denominator, cnt==numerator; coverage 278/2672==0.104041916…, labelled==M19 denominator; M02 value==orders==numerator=6099, denominator null honest; surface rows == raw_backend_result (Decimal as_returned_by_backend); three windows identical [2018-06-01,2018-07-01)"},
    {"id": "C11", "name": "metrics endpoint honesty: registered20 ≠ default8, default_activated false, kb514_bundle_ready reflects real namespace", "status": "pass", "evidence": "/api/unified/metrics registered_n=20, default_activated=false, default_chat20_implemented=false, coverage 8/20 (author test + static metrics_status)"},
    {"id": "C12", "name": "real kb514 unpublished → BUNDLE_NOT_READY before model/SQL/RF; no task created", "status": "pass",
     "evidence": "requested=kb514 → KB514_FIRST_PIN_REQUIRES_PIN_KB514 (HTTP 200 BUNDLE_NOT_READY, no task_id, commerce_tasks row count unchanged); pinned conv on real namespace → PIN_VERIFY_FAILED with zero knowledge/LLM calls (probe3b)"},
    {"id": "C13", "name": "requested enum only; db/path/sql/source/version fields → 400; unlisted free fields ignored and cannot alter pin", "status": "pass",
     "evidence": "9 forbidden fields → 400; 'kb514x' → 400; dw/pin/index_version/bundle fields → ignored, response bundle legacy/unpersisted"},
    {"id": "C14", "name": "verify_fact narrow dispatch (metric_surface_v1. prefix → signed verify_metric_fact, no recursion)", "status": "pass", "evidence": "unified_fact_guard.py L532-534; author test_managed_verify_fact_routes_new_namespace_only"},
    {"id": "C15", "name": "window witness tamper fail-closed (surface / plan / envelope; start / end / right_open / dispatch start)", "status": "pass",
     "evidence": "8 mutations → verification_failed, 0 rows (rv_attacks test_06, probe4)"},
    {"id": "C16", "name": "row relabel attacks fail-closed (M18 payment_type labels+values, M19 theme labels, cnt/numerator, cross-report M18→M19 identity, M19 rows→M02)", "status": "pass",
     "evidence": "all → verification_failed, 0 core rows (rv_attacks test_01/02/04/05, probe4 atk_m19_*)"},
    {"id": "C17", "name": "M19 coverage component conservation (coverage == labelled/eligible)", "status": "fail_non_blocking",
     "evidence": "tampered coverage 0.104→0.896, labelled 278→1278, eligible 2672→3672 each published 3 rows verification_ok=true (probe4 atk_cov_*); gap is in signed unified_metric_fact_guard.py (immutable, outside MC-07E grant)"},
    {"id": "C18", "name": "dispatch kwargs provenance end/metric witness", "status": "fail_non_blocking",
     "evidence": "_win_witness_mismatch checks kwargs start only; tampered dispatch end/metric publish unchanged M02 numbers (probe4 atk_dispatch_*)"},
    {"id": "C19", "name": "TURN_SNAPSHOT propagates into runtime turn thread (_run_bounded) for knowledge/supervisor/guard sub-paths", "status": "fail_blocking",
     "evidence": "threading.Thread does not propagate contextvars: run_bounded_propagates=false; real rt.ask under kb514 pin: _knowledge called ×4 with bundle_identity=None (legacy) while response bundle.namespace=kb514; _with_guard saw TURN_SNAPSHOT=None in turn thread; _knowledge_factory passed bundle_identity=None and skipped knowledge_for_snapshot (probe_cv, probe2v sim_turn, probe3 turn4)"},
    {"id": "C20", "name": "legacy pin DW=b1bc vs metric execution DW=514: strict consistency or refusal", "status": "fail_blocking",
     "evidence": "legacy pin dw.data_version=b1bc516f…db commerce_dw_cand_gb1bc516f5a49_r01; metric report parent.data_version=51442372… db commerce_dw_cand_g514423729791; response bundle.namespace=legacy, state=succeeded, no refusal, no DW-divergence disclosure; commerce path never reads TURN_SNAPSHOT (adapter/metric_entry); author test line 80 asserts bundle.namespace=='legacy' for all 20 metrics. Mitigation: numbers bound to 514 report (0 b1bc labels, evidence=[])"},
    {"id": "C21", "name": "same execution-owner model for MetricPlannerRouter and legacy v3 planner; alias repair re-binds same owner budget", "status": "pass",
     "evidence": "build_entry_planner(kind=metric): router.model is owner, CommercePlanner.model is owner (probe4 owner_model); adapter _build_planner rebuilds BoundedChargedCommerceModel with same binding budget/child_task_id/deadline"},
    {"id": "C22", "name": "idempotent reuse: same task, no new row, no re-execution", "status": "pass", "evidence": "second identical ask → outcome=dedup_existing, same task_id, commerce_tasks count unchanged (rv_attacks test_09, probe2v)"},
    {"id": "C23", "name": "failed/cancelled/interrupted/queued states publish zero numbers", "status": "pass_with_boundary",
     "evidence": "0 core rows, metric_projection.facts falsy for all four states; boundary: guard.status=published and verify.ok=true (vacuous) while answer text is honest ('【已收口】…子任务状态：{state}')"},
    {"id": "C24", "name": "author legacy regression set (6 modules)", "status": "pass", "evidence": "88 ran: 87 pass + 1 (TestBootstrap.test_subprocess_installs_via_sitecustomize) failed only because reviewer cwd=C (child python -c could not import 'agent'); passes with PYTHONPATH=repo (bootstrap_rerun.log). 88 legacy + 17 new = author's 105 (not 122)"},
    {"id": "C25", "name": "author new tests re-run", "status": "pass", "evidence": "17/17 OK in 70.1s with real Doris (author_new17.log)"},
    {"id": "C26", "name": "producer stopped writing / no drift", "status": "pass", "evidence": "37+690+16 all match frozen SHAs at review time"},
]

BLOCKING = [
    {"id": "B1", "title": "TURN_SNAPSHOT does not cross UnifiedRuntime._run_bounded's threading.Thread → kb514-pinned turns silently use legacy knowledge (kb514→legacy fallback) and legacy KB evidence",
     "where": "services/unified_runtime.py L432-462 (_run_bounded: threading.Thread(target=_target) without contextvars.copy_context().run), L371-384 (_knowledge_factory), L1453-1460 (_with_guard KB evidence); ask() sets TURN_SNAPSHOT at L490 in the anyio worker thread only",
     "observed": "probe_contextvar.json: contextvar_propagates_into_threading_Thread=false, run_bounded_propagates=false; probe2v: simulated turn (set snapshot in caller thread as ask() does) → _knowledge_factory passed bundle_identity=None, fell_back_to_legacy=true; probe3: real rt.ask(capability=knowledge) under kb514 pin → response bundle.namespace=kb514 but _knowledge requested inside the turn ×4 with bundle_identity=None (VERDICT_kb514_turn_requested_pinned_identity=false); probe_cv: real rt.ask(commerce) under kb514 pin → _with_guard saw snapshot None",
     "violates": "kb514不能回退旧库; 每turn/task owner含同一完整DW/KB/index snapshot; contextvar跨线程/子任务不串版本; author invariant '不把kb514回答贴旧kbversion'",
     "why_not_caught_by_author": "tests/test_bundle_entry_isolation.py::test_pinned_kb514_thread_routes_knowledge_to_same_bundle sets B.TURN_SNAPSHOT.set(snap) in the test thread and calls _knowledge(snap.identity) directly; it never crosses _run_bounded, so 9/9 cannot detect this",
     "impact_today": "latent in production (real kb514 namespace unpublished → no session can be kb514-pinned), but the delivered assembly and the report claim are incorrect for the pinned path"},
    {"id": "B2", "title": "Metric chain executes on DW 514 under a legacy pin whose DW is b1bc: neither strictly consistent nor refused; no disclosure",
     "where": "services/unified_commerce_adapter.py _effective_runner (never reads TURN_SNAPSHOT); services/commerce_metric_entry.py readonly_factory fixed PLAN_SHA256 f92 / DW 514; services/unified_runtime.py ask() only verifies pin, no DW check before commerce",
     "observed": "legacy_pin_from_disk: dw.data_version=b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37 db=commerce_dw_cand_gb1bc516f5a49_r01; M02 report metric_surface.parent: data_version=514423729791a8eb73e88c7bbfca4795405552728e42f1e0751e3bf9afc163f0 db=commerce_dw_cand_g514423729791; response bundle={namespace:legacy, pin_sha256:4350b2c8…}; state=succeeded; 0 occurrences of b1bc in response; evidence=[]; author test asserts bundle.namespace=='legacy' for all 20 metrics (tests/test_metric_entry_assembly.py L80)",
     "violates": "最关键负向：legacy pin DW=b1bc 与新指标执行固定 514 之间必须严格一致或拒绝",
     "mitigation_noted": "numbers are NOT labelled with legacy evidence (FactRef source_field/report_sha bind to the 514 report; evidence empty) — so '贴legacy证据' does not occur; but '严格一致或拒绝' does not hold and the turn declares DW b1bc while executing 514"},
]

NON_BLOCKING = [
    {"id": "N1", "title": "Signed verifier lacks coverage-component conservation: tampered coverage/labelled/eligible publish as verified", "detail": "probe4 atk_cov_coverage/labelled/eligible → published 3 rows verification_ok=true (e.g. coverage 0.8959 with labelled 278/eligible 2672). Pre-existing in immutable services/unified_metric_fact_guard.py (outside MC-07E grant); rows (ratio==numerator/denominator) are conserved and rejected correctly. Recommend follow-up to verifier owner.", "severity": "medium"},
    {"id": "N2", "title": "_win_witness_mismatch checks dispatch kwargs 'start' only", "detail": "tampered provenance.dispatch.kwargs_without_factory.end or .metric publishes (numbers unchanged); extend to end/metric for full provenance consistency", "severity": "low"},
    {"id": "N3", "title": "Non-succeeded states yield published wrapper with vacuous verify.ok=true", "detail": "failed/cancelled/interrupted/queued → guard.status=published, verify.ok=true, 0 numbers, honest answer text ('【已收口】…子任务状态：{state}'). Author disclosed as old contract boundary; recommend verify.ok not vacuously true for non-succeeded states", "severity": "low"},
    {"id": "N4", "title": "build_entry_planner hardcodes legacy CommerceKnowledge() for the legacy planner under any pin; KB failure swallowed to None", "detail": "services/commerce_metric_entry.py L56-60; affects planner hints only (not answer evidence)", "severity": "low"},
    {"id": "N5", "title": "Dead code", "detail": "commerce_bundle_runtime._legacy_cache unused; specialists._KNOWLEDGE_CACHE declared unused (singleton removed as claimed)", "severity": "info"},
    {"id": "N6", "title": "Author test count 105 = 88 legacy + 17 new", "detail": "verified: 6 legacy modules ran 88; do not sum to 122", "severity": "info"},
    {"id": "N7", "title": "Identity startup race (turn1)", "detail": "turn1 identity file arrived 13:29:26 after reviewer's 20×1s wait ended 13:29:19; root recorded MC07E_pro_identity_startup_race_record.json; not a product issue", "severity": "info"},
    {"id": "N8", "title": "producer_actual_turn", "detail": "dispatch text says 'producer_actual_turn22'; frozen facts (manifest producer_actual_closed_turn=12, report actual_turn=12) → recorded as 12", "severity": "info"},
    {"id": "N9", "title": "Unlisted free bundle fields are silently ignored rather than 400", "detail": "dw/pin/index_version/bundle in ask payload are dropped (only 'requested' consumed); verified they cannot alter the pin; API hygiene only", "severity": "info"},
    {"id": "N10", "title": "Legacy regression: 1 env-induced failure", "detail": "tests.test_u3_04_io_evidence.TestBootstrap.test_subprocess_installs_via_sitecustomize needs cwd=repo (child python -c import agent); passed with PYTHONPATH=repo; unrelated to MC-07E", "severity": "info"},
]

LIMITATIONS = [
    "Real kb514 namespace is unpublished: kb514-pinned paths were exercised only with a Temp strictly-released fixture (signed KB514B _NS builder) + faithful RF stub / stubbed retrieval object, as instructed; no real embedding, no real retrieval",
    "Zero external model/RF HTTP enforced: LLM paths (planner transport, knowledge single-shot summary) were not exercised live; owner-model sameness and alias-repair charging verified structurally (same BoundedChargedCommerceModel / same binding budget), not by observing a charged HTTP call",
    "No independent Doris oracle SQL written; accuracy verified by Decimal conservation, raw_backend_result equality and window consistency on real reports, not by re-deriving from source tables",
    "Full 48 matrix, 9 CSV and M19 row-set evidence not re-run (reused by SHA per instruction); legacy regression limited to the 6 affected modules the author listed",
    "Network/KB implementation review is performed by the other independent Pro; this review makes no claim about it beyond kb514_bundle_ready=false on the real namespace",
    "Reviewer ran tests with cwd=reviewer C dir and TEMP redirected to C; the single cwd-sensitive bootstrap test was re-run with PYTHONPATH=repo",
]

flags = {"default_chat20_implemented": False, "runtime_compatibility_approved": False, "local_default_metric_coverage": "8/20",
         "kb_published": False, "real_embedding": False, "real_retrieval": False, "local_release_approved": False, "full_project_complete": False}

review = {
    "stage": "MC-07E", "review_id": "MC-07E-review-1", "verdict": "fail",
    "reviewer_session": ident["session_id"], "actual_turn": ident["actual_turn"], "native_tier": ident["native_tier"],
    "provider": ident["provider"], "model": ident["model"], "reviewer_job_id": ident.get("job_id"),
    "separate_from_both_authors": True,
    "producer_session": "session-b99909a4-f626-4589-ad20-0b92c54829a8", "producer_actual_turn": 12,
    "report_sha256": "908f5872631a60151d078a977a72fef9cbd14efb70f6ee1302e3e70b24eb121b",
    "stopped_manifest_sha256": "aca92b46a4450e54ecb6da5b35b2680d00b46f863571aa722ff7653ba1355787",
    "scope_or_grant_sha256": "0901857156481519f65e4aa0adb96d0eadea09ea96732a1e65d218526ab714d3",
    "verdict_basis": "2 blocking findings (B1 contextvar/thread, B2 DW pin consistency); all frozen/immutability checks clean; real chain, accuracy and required negative attacks otherwise fail-closed",
    "checks": CHECKS, "blocking_findings": BLOCKING, "non_blocking_findings": NON_BLOCKING, "limitations": LIMITATIONS,
    "fingerprints": [{"path": f["path"], "sha256": f["sha256"]} for f in fps],
    "mc_report": {"code_assembly_approved": False, **flags, "metric_entry_implemented": True, "metric_coverage_assembly": "20/20 (TestClient real chain, reviewer re-run)", "kb514_bundle_ready": False},
    "kb_report": {"network_implementation_approved": False, **flags, "note": "not assessed by this reviewer (other independent Pro); real namespace kb514_bundle_ready=false observed"},
    "generated_at": now, "generated_at_tz": "Asia/Shanghai", "write_domain": str(C), "stopped_writing": True,
}
(C / "review.json").write_text(json.dumps(review, ensure_ascii=False, indent=2), encoding="utf-8")

md = []
md.append(f"# MC-07E 独立 Pro 审查报告（{review['review_id']}）\n")
md.append(f"- verdict: **{review['verdict']}**\n- reviewer_session: {review['reviewer_session']}（actual_turn {review['actual_turn']}，native_tier {review['native_tier']}，{review['provider']}/{review['model']}）\n- producer_session: {review['producer_session']}（actual_turn 12，已 CLOSED 停写）\n- report_sha256: {review['report_sha256']}\n- stopped_manifest_sha256: {review['stopped_manifest_sha256']}\n- scope_or_grant_sha256: {review['scope_or_grant_sha256']}\n- generated_at: {now}\n")
md.append("\n## 结论\n\nfail。冻结/immutable 全部无漂移，真实链与数值准确性成立，要求的窗口证词与行重标攻击均 fail-closed；但存在 2 项阻断缺陷：**B1** TURN_SNAPSHOT 不穿越 `_run_bounded` 的 `threading.Thread`（kb514 已 pin 会话在 turn 内静默回退旧库、KB 证据贴 legacy）；**B2** legacy pin DW=b1bc 下直接执行 DW 514 指标链，既不严格一致也不拒绝、无披露。\n")
md.append("\n## Checks\n\n| id | 检查 | 状态 | 证据 |\n|---|---|---|---|\n")
for c in CHECKS:
    md.append(f"| {c['id']} | {c['name']} | {c['status']} | {c['evidence']} |\n")
md.append("\n## Blocking findings\n")
for b in BLOCKING:
    md.append(f"\n### {b['id']} {b['title']}\n- 位置: {b['where']}\n- 实测: {b['observed']}\n- 违反: {b['violates']}\n")
    if b.get("why_not_caught_by_author"): md.append(f"- 作者测试未覆盖: {b['why_not_caught_by_author']}\n")
    if b.get("mitigation_noted"): md.append(f"- 已记录缓解: {b['mitigation_noted']}\n")
    if b.get("impact_today"): md.append(f"- 当前影响: {b['impact_today']}\n")
md.append("\n## Non-blocking findings\n\n| id | 标题 | 严重度 | 说明 |\n|---|---|---|---|\n")
for n in NON_BLOCKING:
    md.append(f"| {n['id']} | {n['title']} | {n['severity']} | {n['detail']} |\n")
md.append("\n## Limitations\n")
for l in LIMITATIONS: md.append(f"- {l}\n")
md.append("\n## 报告标志\n\n- MC: code_assembly_approved=false；" + "；".join(f"{k}={v}" for k, v in flags.items()) + "\n- KB: network_implementation_approved=false（本审查员未评估，另一独立 Pro 负责；真实 namespace kb514_bundle_ready=false）\n")
md.append("\n## Fingerprints（绝对路径 + SHA256）\n")
for f in fps: md.append(f"- `{f['sha256']}`  {f['path']}\n")
(C / "review.md").write_text("".join(md), encoding="utf-8")
print("written", C / "review.json", C / "review.md", "fingerprints", len(fps), "checks", len(CHECKS), "blocking", len(BLOCKING), "non_blocking", len(NON_BLOCKING))
