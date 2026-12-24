# C02 offline checkpoint and full-proof replay

These modules form a dormant fixture candidate. They take explicit synthetic trust and transport callbacks. The replay does not import a CommerceAgent operator, use an active trust registry, read project evidence or service credentials, or interact with a service. It writes temporary journals and test bundles. It publishes no release.

## Replay

Run from any working directory with Python 3.11 or later. The five Python files must be in the same directory.

```powershell
python -I -B -X utf8 .\run_replay.py
```

From the isolated CommerceAgent worktree before promoting these files:

```powershell
Expand-Archive -LiteralPath .\Temp\C02-stage2-repair\clean-export.zip -DestinationPath .\Temp\C02-stage2-repair\reviewer-fresh
python -I -B -X utf8 .\Temp\C02-stage2-repair\reviewer-fresh\run_replay.py
```

The archive contains five Python files and this README. It carries no original historical evidence, credentials, pinned registry, tracked change or generated fixture. The replay builds all data deterministically in temporary directories.

## Scope

- `checkpoint.py` qualifies exact externally pinned synthetic attempt and checkpoint bytes against the durable local journal, origin, run, target and store. It enforces the same absolute UTC deadline across restart, stops on a changed trust pin or current identity, and rejects duplicate journal event digests. A repeat parse requires independent evidence for the same document and a current fixture read confirming recoverable FAIL immediately before dispatch. It verifies the intent at dispatch and refuses blind repeat writes. Its exact scope is one slice of one window. After an unacknowledged dispatch, a newer exact attempt must cite the independently reconciled checkpoint before any subsequent mutation.
- `full_proof.py` walks all bounded text/map reads and RF document and chunk callbacks. It first requires an exact applied mapping checkpoint for the entire cohort and verifies action-specific lineage, unique keys and content witnesses. It checks version lineage, key set, record counts and digests, document identity, strict terminal state, and dataset config. The absolute checkpoint lifetime and monotonic budget are checked around every physical read and at certification. Release comparison requires its own fixture pin for version, payload and verified proof, and reruns the complete physical comparison. No function in the module writes a release.
- `test_checkpoint.py` uses synthetic fixtures, durable journal files and a child process to exercise refusal, restart and bounded retry without access to workspace fixtures.
- `test_full_proof.py` generates 42,687 unique synthetic keys, 22 batches with a 687-key tail, 427 RF pages, and a document and exact chunk per key. It exercises proof and release comparison using mutable fixture responses to verify drift and refusal.
- `run_replay.py` runs both suites and denies socket connect, resolve, bind and datagram send in the replay process.

A successful fixture proof does not establish real Doris snapshot consistency, real RAGFlow readback or capacity, legitimate current-plan credentials, issuance of an execution record, physical adoption of the historical cohort, or permission to write or publish. Existing C01/V1 behavior and active registries remain outside this candidate.

The full-proof fixture currently supports one qualified checkpoint lineage for the cohort. A future multi-window integration must independently bind the real sequence of scoped checkpoints and prove the complete cohort before reading from real services.
