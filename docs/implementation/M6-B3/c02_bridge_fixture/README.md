# C02 canonical bridge, offline only

This candidate connects the already reviewed dormant C02 stages to the existing CommerceAgent authority loader, CLI test seam, shared operator and map writer callback. It runs only with explicit synthetic fixtures whose registries use the existing canonical file hash, record digest, tuple, action and expiry checks. A fixture grant never reaches a real service. The publication comparison has no publisher callback.

Run from the isolated worktree with Python 3.11 or later:

```powershell
python -I -B -X utf8 Temp/C02-stage3-final/test_integration.py
```

For the short operator and registry checks without the full 42,687-key proof:

```powershell
python -I -B -X utf8 Temp/C02-stage3-final/test_integration.py BridgeReplay FullScaleBridgeReplay.test_r29_shaped_chain_rejects_missing_reordered_reused_or_unbound_window
```

The replay reuses the tracked C01 synthetic fixture driver. It verifies the tracked operator test file by SHA-256 and loads only the existing self-contained synthetic @3 chain builder, avoiding unrelated historical imports. The actual unissued @3 envelope refusal additionally uses the exact public evidence JSON under `Temp/C02/unsigned-package.json`. If that evidence is absent, only that one check is explicitly skipped. The synthetic @3 positive control is independent and keeps all 13 fixture receipts byte-for-byte. Generated files go under ignored `Temp/C02-stage3-final/resume-*`. No command reaches actual Doris, RAGFlow, a credential loader, the Internet or a release writer.

The imported CLI enters the existing shared operator with a fixture-bound store and writer. An exact synthetic canonical grant binds the checkpoint, operation scope, source and target identity, window/slice and action. The guarded map writer keeps durable intent and checks the same pin at dispatch. A second invocation of the completed window appends no extra writes. The scale test independently validates 22 exact sequential synthetic windows with a 687-key tail and rejects absent, reordered, duplicated, unbound and expired predecessors. That test uses r29 cardinality and shape with synthetic records, not the historical r29 plan or physical state.

## What needs independent review before any production wiring

The old CLI accepts legacy grant shapes. It has no dedicated versioned C02 dispatch or validation of C02-only tuple fields. A production route must reject those legacy records at the new route, reject any new record at the legacy route, independently pin the reader/writer connection gate, and bind authoritative per-action physical snapshots and per-key checkpoints to exact window identities. A new separately registered release record must bind the recomputed payload, version and complete fresh proof. Review the distinct type and downgrade rules before any product code adopts them. Neither C02 execution nor a C02 checkpoint can supply release authority.

The synthetic bridge registers no actual permission. Real @3 issuance and seeding need a rooted current-plan grant, independently verified present text, map, dataset and chunk facts, and a bounded single-writer procedure. Synthetic comparison cannot attest real Doris consistency or the required C03 measurements for 2,000 keys with 2,002 parameters, the 687-key tail, exact version totals, independently scoped small write or live pagination above 10,000 documents. All service access and release/activation remain separately gated.

The repaired bridge checks that every predecessor checkpoint completed before the next window opened, verifies aggregate journal content and chronological lineage before the first proof callback, and requires a separately registered release proof for the same plan, corpus, index and complete checkpoint. The map adapter accepts only a registry-bound generated statement and full row tuple, including document and chunk IDs from the synthetic evidence. This remains a fixture comparator only.

The final offline repair additionally binds every canonical proof recheck to the exclusive checkpoint maximum-age deadline, including before the first physical read and certification. A frozen physical clock cannot extend that canonical lease. The fixture release comparator requires exact kind=index and independently requires kind in its registered tuple. These two checks add no production schema, route or grant.
