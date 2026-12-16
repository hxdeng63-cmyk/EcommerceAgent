# MC-07E 独立 Pro 审查报告（MC-07E-review-1）
- verdict: **fail**
- reviewer_session: session-c81703e8-ce92-46f6-961c-5dc4e3c10b33（actual_turn 2，native_tier pro，yijing/glm-5.4）
- producer_session: session-b99909a4-f626-4589-ad20-0b92c54829a8（actual_turn 12，已 CLOSED 停写）
- report_sha256: 908f5872631a60151d078a977a72fef9cbd14efb70f6ee1302e3e70b24eb121b
- stopped_manifest_sha256: aca92b46a4450e54ecb6da5b35b2680d00b46f863571aa722ff7653ba1355787
- scope_or_grant_sha256: 0901857156481519f65e4aa0adb96d0eadea09ea96732a1e65d218526ab714d3
- generated_at: 2026-12-15T13:55:05+08:00

## 结论

fail。冻结/immutable 全部无漂移，真实链与数值准确性成立，要求的窗口证词与行重标攻击均 fail-closed；但存在 2 项阻断缺陷：**B1** TURN_SNAPSHOT 不穿越 `_run_bounded` 的 `threading.Thread`（kb514 已 pin 会话在 turn 内静默回退旧库、KB 证据贴 legacy）；**B2** legacy pin DW=b1bc 下直接执行 DW 514 指标链，既不严格一致也不拒绝、无披露。

## Checks

| id | 检查 | 状态 | 证据 |
|---|---|---|---|
| C01 | reviewer identity file SHA256 + fields | pass | reviewer_identity_turn2.json sha fbd01227… == expected; session_id=session-c81703e8-ce92-46f6-961c-5dc4e3c10b33, actual_turn=2, native_tier=pro, provider=yijing, model=glm-5.4, separate_from_both_authors=true |
| C02 | independence from both authors | pass | reviewer != session-b99909a4-f626-4589-ad20-0b92c54829a8 (impl author) and != session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869 (KB author); no subagents, no management tools, no dispatch |
| C03 | frozen anchor SHA256 (manifest/scope/report/dispatch/race-record) | pass | aca92b46… 09018571… 908f5872… 3496dcf7… 3728e140… all match (out/verify_freeze.json) |
| C04 | frozen batch 37 files unchanged | pass | 37/37 SHA256 match, 0 mismatch, 0 missing |
| C05 | in-repo immutable witnesses 690 unchanged | pass | 690/690 match; scope immutable map == manifest immutable map |
| C06 | out-of-repo external witnesses 16 unchanged | pass | 16/16 match (out/verify_external16.json) |
| C07 | source-before old-byte archives + U3 ledger binding | pass | 6/6 archives == recorded old SHA; u3_status.json sha 206811c7… matches; current files == frozen SHA (5 evolved as authorized, conversation.py byte-identical to old); old ledger untouched |
| C08 | scope: 6 allowed existing + 4 new all frozen; no out-of-scope source | pass | allowed_existing_all_frozen=true; 4 new files exist and frozen |
| C09 | real unified entry chain FastAPI→UnifiedRuntime→task store→entry_runner→metric graph→real readonly Doris→report→project_metric_facts→verify_fact→compose | pass | author tests/test_metric_entry_assembly.py re-run 8/8 (20/20 metrics succeeded+published, report_sha256 == file SHA, result_ref report.json); reviewer baseline M02/M18/M19 succeeded/published via real rt.ask |
| C10 | numeric accuracy/conservation on real reports (M18 4 rows, M19 8 themes + coverage, M02 NULL) | pass | M18 sum(value)=1.000000000000000000000000000, sum(numerator_amount)=1012090.68==denominator, per-row ratio ok; M19 8 themes, ratio==numerator/denominator, cnt==numerator; coverage 278/2672==0.104041916…, labelled==M19 denominator; M02 value==orders==numerator=6099, denominator null honest; surface rows == raw_backend_result (Decimal as_returned_by_backend); three windows identical [2018-06-01,2018-07-01) |
| C11 | metrics endpoint honesty: registered20 ≠ default8, default_activated false, kb514_bundle_ready reflects real namespace | pass | /api/unified/metrics registered_n=20, default_activated=false, default_chat20_implemented=false, coverage 8/20 (author test + static metrics_status) |
| C12 | real kb514 unpublished → BUNDLE_NOT_READY before model/SQL/RF; no task created | pass | requested=kb514 → KB514_FIRST_PIN_REQUIRES_PIN_KB514 (HTTP 200 BUNDLE_NOT_READY, no task_id, commerce_tasks row count unchanged); pinned conv on real namespace → PIN_VERIFY_FAILED with zero knowledge/LLM calls (probe3b) |
| C13 | requested enum only; db/path/sql/source/version fields → 400; unlisted free fields ignored and cannot alter pin | pass | 9 forbidden fields → 400; 'kb514x' → 400; dw/pin/index_version/bundle fields → ignored, response bundle legacy/unpersisted |
| C14 | verify_fact narrow dispatch (metric_surface_v1. prefix → signed verify_metric_fact, no recursion) | pass | unified_fact_guard.py L532-534; author test_managed_verify_fact_routes_new_namespace_only |
| C15 | window witness tamper fail-closed (surface / plan / envelope; start / end / right_open / dispatch start) | pass | 8 mutations → verification_failed, 0 rows (rv_attacks test_06, probe4) |
| C16 | row relabel attacks fail-closed (M18 payment_type labels+values, M19 theme labels, cnt/numerator, cross-report M18→M19 identity, M19 rows→M02) | pass | all → verification_failed, 0 core rows (rv_attacks test_01/02/04/05, probe4 atk_m19_*) |
| C17 | M19 coverage component conservation (coverage == labelled/eligible) | fail_non_blocking | tampered coverage 0.104→0.896, labelled 278→1278, eligible 2672→3672 each published 3 rows verification_ok=true (probe4 atk_cov_*); gap is in signed unified_metric_fact_guard.py (immutable, outside MC-07E grant) |
| C18 | dispatch kwargs provenance end/metric witness | fail_non_blocking | _win_witness_mismatch checks kwargs start only; tampered dispatch end/metric publish unchanged M02 numbers (probe4 atk_dispatch_*) |
| C19 | TURN_SNAPSHOT propagates into runtime turn thread (_run_bounded) for knowledge/supervisor/guard sub-paths | fail_blocking | threading.Thread does not propagate contextvars: run_bounded_propagates=false; real rt.ask under kb514 pin: _knowledge called ×4 with bundle_identity=None (legacy) while response bundle.namespace=kb514; _with_guard saw TURN_SNAPSHOT=None in turn thread; _knowledge_factory passed bundle_identity=None and skipped knowledge_for_snapshot (probe_cv, probe2v sim_turn, probe3 turn4) |
| C20 | legacy pin DW=b1bc vs metric execution DW=514: strict consistency or refusal | fail_blocking | legacy pin dw.data_version=b1bc516f…db commerce_dw_cand_gb1bc516f5a49_r01; metric report parent.data_version=51442372… db commerce_dw_cand_g514423729791; response bundle.namespace=legacy, state=succeeded, no refusal, no DW-divergence disclosure; commerce path never reads TURN_SNAPSHOT (adapter/metric_entry); author test line 80 asserts bundle.namespace=='legacy' for all 20 metrics. Mitigation: numbers bound to 514 report (0 b1bc labels, evidence=[]) |
| C21 | same execution-owner model for MetricPlannerRouter and legacy v3 planner; alias repair re-binds same owner budget | pass | build_entry_planner(kind=metric): router.model is owner, CommercePlanner.model is owner (probe4 owner_model); adapter _build_planner rebuilds BoundedChargedCommerceModel with same binding budget/child_task_id/deadline |
| C22 | idempotent reuse: same task, no new row, no re-execution | pass | second identical ask → outcome=dedup_existing, same task_id, commerce_tasks count unchanged (rv_attacks test_09, probe2v) |
| C23 | failed/cancelled/interrupted/queued states publish zero numbers | pass_with_boundary | 0 core rows, metric_projection.facts falsy for all four states; boundary: guard.status=published and verify.ok=true (vacuous) while answer text is honest ('【已收口】…子任务状态：{state}') |
| C24 | author legacy regression set (6 modules) | pass | 88 ran: 87 pass + 1 (TestBootstrap.test_subprocess_installs_via_sitecustomize) failed only because reviewer cwd=C (child python -c could not import 'agent'); passes with PYTHONPATH=repo (bootstrap_rerun.log). 88 legacy + 17 new = author's 105 (not 122) |
| C25 | author new tests re-run | pass | 17/17 OK in 70.1s with real Doris (author_new17.log) |
| C26 | producer stopped writing / no drift | pass | 37+690+16 all match frozen SHAs at review time |

## Blocking findings

### B1 TURN_SNAPSHOT does not cross UnifiedRuntime._run_bounded's threading.Thread → kb514-pinned turns silently use legacy knowledge (kb514→legacy fallback) and legacy KB evidence
- 位置: services/unified_runtime.py L432-462 (_run_bounded: threading.Thread(target=_target) without contextvars.copy_context().run), L371-384 (_knowledge_factory), L1453-1460 (_with_guard KB evidence); ask() sets TURN_SNAPSHOT at L490 in the anyio worker thread only
- 实测: probe_contextvar.json: contextvar_propagates_into_threading_Thread=false, run_bounded_propagates=false; probe2v: simulated turn (set snapshot in caller thread as ask() does) → _knowledge_factory passed bundle_identity=None, fell_back_to_legacy=true; probe3: real rt.ask(capability=knowledge) under kb514 pin → response bundle.namespace=kb514 but _knowledge requested inside the turn ×4 with bundle_identity=None (VERDICT_kb514_turn_requested_pinned_identity=false); probe_cv: real rt.ask(commerce) under kb514 pin → _with_guard saw snapshot None
- 违反: kb514不能回退旧库; 每turn/task owner含同一完整DW/KB/index snapshot; contextvar跨线程/子任务不串版本; author invariant '不把kb514回答贴旧kbversion'
- 作者测试未覆盖: tests/test_bundle_entry_isolation.py::test_pinned_kb514_thread_routes_knowledge_to_same_bundle sets B.TURN_SNAPSHOT.set(snap) in the test thread and calls _knowledge(snap.identity) directly; it never crosses _run_bounded, so 9/9 cannot detect this
- 当前影响: latent in production (real kb514 namespace unpublished → no session can be kb514-pinned), but the delivered assembly and the report claim are incorrect for the pinned path

### B2 Metric chain executes on DW 514 under a legacy pin whose DW is b1bc: neither strictly consistent nor refused; no disclosure
- 位置: services/unified_commerce_adapter.py _effective_runner (never reads TURN_SNAPSHOT); services/commerce_metric_entry.py readonly_factory fixed PLAN_SHA256 f92 / DW 514; services/unified_runtime.py ask() only verifies pin, no DW check before commerce
- 实测: legacy_pin_from_disk: dw.data_version=b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37 db=commerce_dw_cand_gb1bc516f5a49_r01; M02 report metric_surface.parent: data_version=514423729791a8eb73e88c7bbfca4795405552728e42f1e0751e3bf9afc163f0 db=commerce_dw_cand_g514423729791; response bundle={namespace:legacy, pin_sha256:4350b2c8…}; state=succeeded; 0 occurrences of b1bc in response; evidence=[]; author test asserts bundle.namespace=='legacy' for all 20 metrics (tests/test_metric_entry_assembly.py L80)
- 违反: 最关键负向：legacy pin DW=b1bc 与新指标执行固定 514 之间必须严格一致或拒绝
- 已记录缓解: numbers are NOT labelled with legacy evidence (FactRef source_field/report_sha bind to the 514 report; evidence empty) — so '贴legacy证据' does not occur; but '严格一致或拒绝' does not hold and the turn declares DW b1bc while executing 514

## Non-blocking findings

| id | 标题 | 严重度 | 说明 |
|---|---|---|---|
| N1 | Signed verifier lacks coverage-component conservation: tampered coverage/labelled/eligible publish as verified | medium | probe4 atk_cov_coverage/labelled/eligible → published 3 rows verification_ok=true (e.g. coverage 0.8959 with labelled 278/eligible 2672). Pre-existing in immutable services/unified_metric_fact_guard.py (outside MC-07E grant); rows (ratio==numerator/denominator) are conserved and rejected correctly. Recommend follow-up to verifier owner. |
| N2 | _win_witness_mismatch checks dispatch kwargs 'start' only | low | tampered provenance.dispatch.kwargs_without_factory.end or .metric publishes (numbers unchanged); extend to end/metric for full provenance consistency |
| N3 | Non-succeeded states yield published wrapper with vacuous verify.ok=true | low | failed/cancelled/interrupted/queued → guard.status=published, verify.ok=true, 0 numbers, honest answer text ('【已收口】…子任务状态：{state}'). Author disclosed as old contract boundary; recommend verify.ok not vacuously true for non-succeeded states |
| N4 | build_entry_planner hardcodes legacy CommerceKnowledge() for the legacy planner under any pin; KB failure swallowed to None | low | services/commerce_metric_entry.py L56-60; affects planner hints only (not answer evidence) |
| N5 | Dead code | info | commerce_bundle_runtime._legacy_cache unused; specialists._KNOWLEDGE_CACHE declared unused (singleton removed as claimed) |
| N6 | Author test count 105 = 88 legacy + 17 new | info | verified: 6 legacy modules ran 88; do not sum to 122 |
| N7 | Identity startup race (turn1) | info | turn1 identity file arrived 13:29:26 after reviewer's 20×1s wait ended 13:29:19; root recorded MC07E_pro_identity_startup_race_record.json; not a product issue |
| N8 | producer_actual_turn | info | dispatch text says 'producer_actual_turn22'; frozen facts (manifest producer_actual_closed_turn=12, report actual_turn=12) → recorded as 12 |
| N9 | Unlisted free bundle fields are silently ignored rather than 400 | info | dw/pin/index_version/bundle in ask payload are dropped (only 'requested' consumed); verified they cannot alter the pin; API hygiene only |
| N10 | Legacy regression: 1 env-induced failure | info | tests.test_u3_04_io_evidence.TestBootstrap.test_subprocess_installs_via_sitecustomize needs cwd=repo (child python -c import agent); passed with PYTHONPATH=repo; unrelated to MC-07E |

## Limitations
- Real kb514 namespace is unpublished: kb514-pinned paths were exercised only with a Temp strictly-released fixture (signed KB514B _NS builder) + faithful RF stub / stubbed retrieval object, as instructed; no real embedding, no real retrieval
- Zero external model/RF HTTP enforced: LLM paths (planner transport, knowledge single-shot summary) were not exercised live; owner-model sameness and alias-repair charging verified structurally (same BoundedChargedCommerceModel / same binding budget), not by observing a charged HTTP call
- No independent Doris oracle SQL written; accuracy verified by Decimal conservation, raw_backend_result equality and window consistency on real reports, not by re-deriving from source tables
- Full 48 matrix, 9 CSV and M19 row-set evidence not re-run (reused by SHA per instruction); legacy regression limited to the 6 affected modules the author listed
- Network/KB implementation review is performed by the other independent Pro; this review makes no claim about it beyond kb514_bundle_ready=false on the real namespace
- Reviewer ran tests with cwd=reviewer C dir and TEMP redirected to C; the single cwd-sensitive bootstrap test was re-run with PYTHONPATH=repo

## 报告标志

- MC: code_assembly_approved=false；default_chat20_implemented=False；runtime_compatibility_approved=False；local_default_metric_coverage=8/20；kb_published=False；real_embedding=False；real_retrieval=False；local_release_approved=False；full_project_complete=False
- KB: network_implementation_approved=false（本审查员未评估，另一独立 Pro 负责；真实 namespace kb514_bundle_ready=false）

## Fingerprints（绝对路径 + SHA256）
- `aca92b46a4450e54ecb6da5b35b2680d00b46f863571aa722ff7653ba1355787`  E:\python\code\MultiAgent\docs\implementation\runtime\MC-07E_stopped_manifest.json
- `0901857156481519f65e4aa0adb96d0eadea09ea96732a1e65d218526ab714d3`  E:\python\code\MultiAgent\docs\implementation\runtime\MC-07E_scope_and_ownership.json
- `908f5872631a60151d078a977a72fef9cbd14efb70f6ee1302e3e70b24eb121b`  E:\python\code\MultiAgent\docs\implementation\MC-07E\execution_report.json
- `3496dcf701db9c9430887bb4954514bef4b227ab013cacdaf27b61d589537d2a`  E:\python\code\MultiAgent\docs\implementation\runtime\PRO_FALLBACK_PARALLEL_DISPATCH_DECISION.json
- `3728e14076f1351806112c15070a429fec596c9d453ba41bce3e8d77d39fa4aa`  E:\python\code\MultiAgent\docs\implementation\runtime\MC07E_pro_identity_startup_race_record.json
- `cd2f87544e6d8c06c6f901d68909f6197c2e544f2d1424cad6c49aaaa8b65dc9`  E:\python\code\MultiAgent\docs\implementation\runtime\MC-07E_source_before\manifest.json
- `206811c76f385b625ea2f35914a4f84ec96d67e8839031ac881d019210d1b510`  E:\python\code\MultiAgent\docs\implementation\runtime\u3_status.json
- `cb68cdbe7dc1b68ad75d2e5e21a7eae4093f67351946f9bad1905c19c36baf01`  E:\python\code\MultiAgent\services\unified_commerce_adapter.py
- `bb4b913477661bd5e803792590aaf280794ac17b30e7f024c34cb04d1b3abbb2`  E:\python\code\MultiAgent\services\unified_runtime.py
- `f8560ac7e80314f446f26e29ae8d44be021988876ee478fca8e85bc59de80e54`  E:\python\code\MultiAgent\services\unified_fact_guard.py
- `f96ff520f9c78ed6f517f3290f50ef1a1354623ba3d89fd3b50152714b022b30`  E:\python\code\MultiAgent\agent\unified\conversation.py
- `87043e4980ed094259bb8f11f63cd539171127f383f54822b8aa8eaf81beaf45`  E:\python\code\MultiAgent\agent\unified\specialists.py
- `25ce1aa5467b4c381af7050cd330cc94b85956f132d8a34e75314c8d70c39659`  E:\python\code\MultiAgent\api\unified_router.py
- `b92e99d30fdc09b163b2ade4370dca937cda57c729203bc2968c1c8be46506da`  E:\python\code\MultiAgent\services\commerce_metric_entry.py
- `168d6dc6ba5fb2f1ba3c54845c7399a6041711eaa8baf030b1fb32d0c143820a`  E:\python\code\MultiAgent\services\commerce_bundle_runtime.py
- `22bc4a52be9b05c92b33e8dc73821f09cb11bf8e9e93b7243fd0751c2c3e8c77`  E:\python\code\MultiAgent\tests\test_metric_entry_assembly.py
- `9cd63b45631ada0d6ab354a3cab1789da19df8d90b512f47070fd4564a085c5c`  E:\python\code\MultiAgent\tests\test_bundle_entry_isolation.py
- `bdc7d9291acab4bd42da3edc1bb89e34c4487f0044d309d9b00dfcee3e2f2feb`  E:\python\code\MultiAgent\services\unified_metric_fact_guard.py
- `0227321c1bf6c2cf521da5516b32b7348ef4bb4d29d328f22480cf4df83b8f2a`  E:\python\code\MultiAgent\services\unified_metric_projection.py
- `fa153479677370c70e2b6a605d2b5dd12908cd12b714f06af2d03d73d8558e4a`  E:\python\code\MultiAgent\services\unified_tasks.py
- `fbd0122735547a4d4e09b777f1ea2503af54c25bb3a973840057d1fef4fb19a7`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\reviewer_identity_turn2.json
- `8d701ae8ca3fc2a02c9446f8c7b73ef4362e846feae11054fb30801656043b3d`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\reviewer_identity.json
- `a2870f107a8565bdd529a6c923aaa9a8fab0daa53c07411dffbefbb87c14340d`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\scripts\verify_freeze.py
- `cf1da537ec7bf875b90c5ed2db37a786bb22d40e004ae8361a933d33c6964314`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\scripts\probe_contextvar.py
- `407811e6fb732d1d38c55faf576e0f57efe9231423be7d53b7cd7ea83927574c`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\scripts\probe2.py
- `52742fe6412df6cf916af76a4275050de2328010d04a47d6630ee9b6029675ea`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\scripts\probe3.py
- `8f902db05be377389a38e4809081264567f7a76533af5b43b41830ddf27287e7`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\scripts\probe4.py
- `3e667b0273e9e08fd0ef0788820051803282019785a28bb1a37b9bb51af7ea98`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\scripts\probe5.py
- `aa000067a6ecc1f68c80f0fe3f973e2bdc0ccb38388c972961df0d2c16027eb4`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\scripts\rv_attacks.py
- `27655dd35414f30541449f113f9fd4a4cb6301548ca123fef31ebf502e254df5`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\scripts\run_tests.py
- `78d767d97459fd6d808650a4722a42a508afd9913f467b0d7bc13a5187d077b3`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\scripts\dump_tasks.py
- `a1b737c1ae3df627b2a2b446722ce6c5f63952278247eedae04bf84aeefa22b6`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\scripts\inspect_surfaces.py
- `ac41104de856071bd45f6be11d74cd3c47819e96d5e4156eb6c0ae63d8024457`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\scripts\fingerprints.py
- `4cb2fca6ee66d44a918b8577a19a2c4aafb667d02d11658abd5ff06cf6edc148`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\out\verify_freeze.json
- `fec84c66dfb2214e8c53d5b099c3ddab3b9f4cf705afda49ff7c1f2eecbe1d2d`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\out\verify_external16.json
- `e6695aa4502834d1820ab1cd05d265a0d6114360c0b344bf3bce0a58d3e7350d`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\out\probe_cv\probe_contextvar.json
- `b40e4654d6a149a8bd5e55fda14f45b5deb703bf14cef5e0796c0237ebb0400d`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\out\probe_cv\probe_contextvar.stdout.log
- `458d2e1d017602b63e5838fdfd1b389e1a0f88a5b3ba23e1adc16812d1a0f16e`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\out\probe2\probe2.json
- `15d992b4928da3ca515dbbaa5620ad9206d79d8d5cda7908e6509a284adf0f3d`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\out\probe2v\probe2.json
- `eb42e63f78f7d47d47fcc33091a52c1b016928a0794f6fe9cda537a9b0a159d1`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\out\probe2v\probe2.stdout.log
- `0c9715680c5e1f8a7328db0af0261572fb3c65ae6c1d93f65cdf0c6f0e68a0cd`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\out\probe3\probe3.json
- `93e58f66083c3b26b86242dfc6d701a02037c5e13e40d873e5b1397226c3d760`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\out\probe3\probe3.stdout.log
- `b1f85b829441724fae70834528ac51432a367dc0df2d75c35275b93cdc128d01`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\out\probe3\probe3b.stdout.log
- `659287d548090e0ee79ccfc872e9b55f211a258c074cafc25d34b5bbe9a15658`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\out\probe4\probe4.json
- `b581ba438cbd1474d0f2f21e0885c1fa0a78a3fd7661b80241f552d5eb907562`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\out\probe4\probe4.stdout.log
- `3c153c7681f81a6322fcb352d595a35772dfb2518508fd7c25fee1b7d3450d85`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\out\probe4\probe5_accuracy.json
- `40de7d6eece3f3bffdb8632debc00b560745319acf3bd737767917c9180d9df9`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\out\author_new17\author_new17.log
- `509749aa52761f28b4dca6f7a27e84d13550cf706fbd8f2d4c51794dbfe2c480`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\out\author_legacy\author_legacy.log
- `fe206336f0998540af754cb26d31a9a7fece63fcd6f768288998e71950573f99`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\out\author_legacy\bootstrap_rerun.log
- `563a22b8d7f43afaa91b7a0a10decfaa44c6f65c42e253c3a58a4e4c47316865`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\out\attacks\attacks.log
- `50973f6716a91a98e7f91b0b02beef193922ef2f01182e81244ce7717c1a072d`  C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_v1\out\attacks\attacks.stdout.log
