# C07 analysis and session replay

C07 stages the eight-tool Commerce analysis candidate in a separate tree. It uses the actual Analysis Capability, dispatcher, Worker, TaskSpace, Conversation and Context with deterministic service fakes. The two frozen test modules retain their 40 and 8 assertions. The focused suite adds natural mixed phrasing, owned evidence and clarification, long event streams, deadlines, and cancellation. Two further interpreter processes verify direct and mixed `as_of` recovery from persisted SQLite, with one resumed `abc_product` call in each conversation.

## Run from a checkout

Use Python 3.12 with the CommerceAgent runtime dependencies already installed. The recorded interpreter used LangChain 1.2.10, LangGraph 1.0.9 and langgraph-checkpoint-sqlite 3.0.3. Run from the checkout root.

```powershell
python -I -B -X utf8 docs/implementation/C07/replay.py --evidence-dir C07-local-replay
```

The evidence directory must be new. Omit `--evidence-dir` to use a fresh OS temporary directory. The command prints each child exit and writes exact arguments, PID, OS exit code, timeout and raw-log SHA-256 to `processes.json`. Raw logs record loaded modules and byte hashes, attempted blocked calls, and synthetic tool parameters. It checks the staged source, checkout dependencies and test drivers before and after the run. The replay restricts socket operations and subprocesses in the children, and confines SQLite and writes to synthetic fixture directories.

## Candidate lineage and behavior

The starting point is `M6-B5_R2_candidate3_stopped_frozen/manifest.json`, cross-bound to `M6-B5_R2_candidate3_flash_single_queue_scope.json`. `source_manifest.json` records the 16 frozen source hashes, the seven Analysis Surface witnesses, the 11 protected checkout source hashes, and the staged preflight references. During reconstruction all 16 source blobs matched the stopped archive, scope and historical working tree. The portable assembly reads only declared checkout dependencies. It contains no archived grant, real environment configuration or business data.

The engineering overlay records exact identities for newly written analysis artifacts alongside the task state. TaskSpace accepts owned task artifact paths and matches the bytes against that recorded identity. Clarification text comes from trusted persisted task state and the canonical question. The mixed path ties analysis clarification to the current capability call. Context uses verified task evidence to retain analysis intent on dimension and parameter follow-ups, and requests an explicit cutoff when a bare month leaves the date ambiguous.

Cancellation competes with analysis publication inside the same SQLite transaction. The Worker preserves the observer event until state and metadata settle. Its event scan covers streams beyond the old first-page limit. The metric entry retains its frozen SHA-256 and the original suites exercise legacy missing months, metric priority, 20 registered metrics, and RT-03, MT-04 and CE-03 contracts.

## Review boundary

This is the C07 engineering candidate. C08 owns versioned composition authorization and rollback. The active V1 policy and checkout product paths are untouched. Candidate3 already changed five sources covered by the V1 final source map. A direct replacement would therefore produce `GRANT_FINAL_SOURCE_DRIFT` under the historical grant check, as the staged preflight demonstrated. The staging command uses no real grant and contains no default or activation path.

Historical staged evidence covered only the eight preflight entries and eight dependency-drift refusals before a real connection. This replay adds synthetic worker and session evidence. The 40+8 technical assertions, focused replay, and restart checks are separate from the business 48 and real M7. Independent technical review is pending.

See the [replay results](REPLAY_RESULTS.md) for checks and the frozen source manifest hash.
