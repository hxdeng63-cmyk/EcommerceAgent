# M6-B3 execution_implementation — revision 5 (r4 candidate, verification closure; isolated author B actual3)

- producer_session `session-97d04c99-5270-4a8a-b1b7-a1de45995953` · actual_turn 3 · phase execution_implementation · revision 5 (candidate r4) · native DSH Pro (yijing/glm-5.4)
- implemented **true** · ready_for_review **true** · stopped_writing **true** · self_approved **false**
- actual_execution_authorized / execution_approved / metadata_execution_approved / ragflow_execution_approved / metadata_applied / ragflow_published / full_b3_complete / default_integration / default_activation / local_release_approved / full_project_complete **all false**
- closure scope `docs/implementation/runtime/M6-B3_r4_verification_closure_scope_and_ownership.json` (`0257c68d…`, verified); previous unverified archive `…/M6-B3_r4_author2_unverified_source/manifest.json` (`832dcdcb…`, 65 files byte-identical before this turn); write domain = the 20 evolvable r4 paths + the two output dirs only; copy_only 11/11, immutable 2937/2937, external 33 verified; no new product paths.

## Result

**Closed.** Final round (ledger round 8, actual3 round 2, PID 54960, exit 0, 7.78 s): **75 tests, 75 passed, 0 failures, 0 errors, 0 skipped**; CLI probes 8/8 expected codes with the REAL
anchor (zero adapters); scope 31/31 exact, copy_only 11/11, sys.path unchanged, 0 pycache; **`plan_digest_check_receipt` = true and `plan_consistent` = true** — the top
`execution_plan.json` was regenerated in-process by the real zero-connection plan builder *after* the last source change (file SHA `aa93e82d9d48068f…`), and all 31 candidate +
7 live witnesses equal the current bytes; index_version `8a31199b…` unchanged (same parser_config / naming / embedding); probe keys `…003506 / …004420 / …004604`.

What is proven on isolated fakes (zero real IO): provisioning end-to-end with profiles validated by the actual metadata factory and fed into `make_reader/writer_factory`
with an injected connector (B-3); probe→full load with idempotent resume; the full RF chain (create → upload → parse → poll → one-chunk/content-SHA proof → subset/cumulative →
index map); release with a payload-bound anchored authority (full64 atomic immutable dir, no activation); guarded adapter failures with receipts (B-5); and — new this turn —
**positive valid-permit CLI reachability**: `m6_execute_cli.main` → registry → permit/plan binding → input witnesses → shared Operator for provision / load / index / release
(exit 0, every receipt kind written), while the same CLI still refuses `registry_not_anchored` and `expired` (test-only keyword seams `_anchor` / `_adapters_factory`;
argv/env can never set them; production path unchanged).

## Process chain (honest)

- Budget actual3: ≤3 serial children, ≤600 s each → **used 2, 0 deadline hits, 0 nested processes**; ledger `evidence/process_rounds_r4.json`: rounds 1–6 (actual2, every failure
  preserved verbatim) + rounds 7–8 (actual3); per-round evidence archived in `evidence/history/round{6,7,8}_*`. Six non-test launches disclosed in the JSON report.
- Round 7 (PID 45200, exit 1): 75 ran, 2 failures + 1 error — **three test-fixture defects, no product defect**: expired-load expectation missing the new B-5
  `stopped_expired` receipt; the B-5 reader-failure fake matched batches by readback SQL text (identical for same-size batches); the CLI-reachability payload replica used
  placeholder input witnesses. Minimal fixes → round 8 green. No check was loosened; copy_only tests untouched; `RealDwCorpusTests` (5, real f92 SELECT) excluded as before.

## review8 dispositions

B-1 fixed+executed (CLI → operator, incl. the new reachability scenario) · B-2 fixed+executed (RF orchestrator) · B-3 fixed+executed (parent-bound target + factory fixture) ·
B-4 fixed+executed (`IDENTIFIED BY %s`) · **B-5 fixed+executed this turn** (guarded adapter calls with receipts) · NB-1..NB-4 confirmed. Root holds (execution r2 / artifact-binding
r2) remain covered by the green suites.

## Still unverified (by design, pending future grants)

Real parser one-chunk/content-SHA behaviour, run/progress values and pagination stability, `parser_config` acceptance on the real server; Doris `SHOW ALL GRANTS` shape on the
real server; actual dataset/doc/chunk IDs. Real admin/DB/RF/profile/env/DDL/GRANT/model calls: **0**; anchor/registry untouched. Independent review9 pending — this report is
not an approval. Machine-readable details: `execution_report.json`; mirrored byte-identically in `Temp/kb514_author/M6-B3/execution_implementation_r2/`.

Notes: the plan's `actual_turn` stamp comes from the plan builder's constant (2) — the plan itself was regenerated in actual3 round 8 (file SHA `aa93e82d…`, witnesses current);
left as-is (re-stamping would be a product edit without a justifying failure). The actual2 `contracts.json` had used set/ellipsis shorthand (not valid JSON); revision 5
rewrites it as valid JSON with the same content.

## revision 6 — record-only correction (actual4; no code/test/plan change)

- Corrected the one JSON record defect: `/process_chain/actual3_rounds/0` carried the key `failures` twice (numeric `2` and a descriptive string). The descriptive string is now `failure_details`; `failures = 2` is preserved. Parsed with `object_pairs_hook` so no value was lost; any other duplicate key would have failed the rewrite.
- Record metadata only: `actual_turn` 4 / `revision` 6; `record_only_correction=true`; `code_implementation_actual_turn=3`; `test_results_actual_turn=3`; flat flag fields copied from `flags` (identical values). All six actual2 rounds and both actual3 rounds (including the round-7 failure) are unchanged.
- The 75/75 result belongs to actual3 (ledger round 8). The 31 candidate sources, tests, plan and every other output are byte-identical to the sealed revision-5 state (`docs/implementation/runtime/M6-B3_revision5_before_report_key_correction/manifest.json`, `1515bb66…`). No test/CLI/probe/OS child was started (budget 0); only local Python file-IO hosts were used.
