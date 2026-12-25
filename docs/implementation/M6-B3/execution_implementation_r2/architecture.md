# M6-B3 candidate_source_r4 — architecture (execution_implementation, revision 4)

producer_session `session-97d04c99-5270-4a8a-b1b7-a1de45995953` · actual_turn 3 (report revision 5; candidate r4) · implemented true · ready_for_review true (caveat in the report) · all approval flags false

**Principle.** One shared real operator path for the production CLI and for fixture tests. Trust is the protected root anchor plus its anchored registries (null now →
every real call refuses **before any adapter is built**). Production adapters are lazy and only constructed after an anchored permit, a bound plan, recomputed input
witnesses and the action check.

```
m6_execute_cli ──► load_root_anchor ──► registry null? ──REFUSED registry_not_anchored (0 adapters)
      │                                                   │
      │  permit record + plan file SHA + recomputed subplans (load/index_actions/index_identity/planned_statements/inputs/probe)
      │  + frozen-corpus witnesses (describe/verify_plan_inputs) + expected CV/IV from the PLAN
      ▼
Operator (services/m6_review_operator_v2)  ◄── fixtures inject ONLY the lowest-level IO adapters
  provision → run_provisioning (one statement/action, %s, Doris SHOW ALL GRANTS, parent-bound profiles, owned receipt)
  load      → build_load_plan (exact keys; probe = deterministic ≤3 batch-0 keys) → apply_load (resume, guarded adapters, per-batch reader readback, receipts)
  index     → dataset preflight → create_dataset(ParserConfig) → upload* → async_parse* → read-only poll → one-chunk proof → subset/cumulative → index map (resume) → receipts
  release   → receipts → payload digest → anchored release authority (tuple binds payload) → full64 atomic immutable version dir → reader-side reconstruction
  spot_check→ deterministic sample (854 for 42687)
```
CLI reachability: `m6_execute_cli.main(argv, *, _anchor=None, _adapters_factory=None)` — keyword-only test seams (never settable from argv/env); with a synthetic anchored registry + fake adapters the production code path runs end to end (provision/load/index/release) and still refuses `registry_not_anchored` / `expired`.
`*` every mutating RPC is preceded by `MutationGate.allow(action)` (real clock; expiry re-checked each time). Poll/read after expiry stays read-only.

**Trust.** Anchor = protected root-owned file (not a signature). r4 does **not** pin its file SHA in code: pinning created a cycle (code → anchor → registry → plan → code)
that would force a code change whenever root activates a registry. Registries are path-sandboxed; their file-byte SHA comes from the anchor; records are approved by
canonical-record SHA + tuple + finite expiry. The release registry tuple must bind `release_payload_sha256` (actual dataset/doc/chunk IDs + metadata/source binding +
parent/CV/IV; auth envelope excluded → no hash cycle).

**Isolation.** No candidate module inserts any path at import (any order); live bridges restore `sys.path`; the live app never imports the candidate; writes = 31 r4 paths +
the two output dirs; real IO this phase = 0. Machine-readable form: `architecture.json`.
