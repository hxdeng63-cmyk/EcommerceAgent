# M7 R2 evaluation runner (`evaluation/m7/run_evaluation.py`)

Standard library only. This batch ships the **orchestration entry point** for the next stage:
`development pack → injected adapter → versioned raw results (restricted dir) + terminal aggregates +
error-bucket feedback`. It uses the statistics and SQL reconciliation in `evaluation/m7/m7_eval.py`
and the trace / result conventions of
`evaluation/unified` (per-case JSON files, 32-hex `thread_id`, `completed` flag). It does **not** contain the old
48 scorers, does **not** call a model, HTTP, DB, RAGFlow or any service, and has **no real adapter**.

All sample data is synthetic (`samples/runner_dev_*.json`, `samples/safety_dev_sql_guard.json`). No output of this
batch counts toward M7.

## Commands (project interpreter, the one that provides `sqlglot==30.37.0` for SQLGuard)

```powershell
$py = ".venv\Scripts\python.exe"
$out = "<restricted-dir>"          # a NEW, empty, caller-managed directory per run (one run = one directory)

# 1. normal development run (synthetic pack, scripted fake adapter)
& $py evaluation\m7\run_evaluation.py run --pack evaluation\m7\samples\runner_dev_pack.json `
    --adapter fake --fake-responses evaluation\m7\samples\runner_dev_fake_adapter.json `
    --output-dir "$out\run" --feedback-out "$out\feedback.json"
# exit 0: terminal JSON = aggregates + m7_eval feedback only. Raw material only under --output-dir.

# 2. deterministic SQL safety regression (pure SQLGuard validation, 0 DB connections)
& $py evaluation\m7\run_evaluation.py safety-regression --cases evaluation\m7\samples\safety_dev_sql_guard.json `
    --report-dir "$out\safety"
# exit 0 = every case as expected; exit 4 = findings (report keeps the SQL, terminal does not).

# 3. full runner suite (63 tests, including the SQLGuard and cancellation subprocesses)
& $py -B -m unittest -v tests.m7.test_m7_runner

# 4. companion statistics suites
& $py -m unittest discover -s tests\m7 -t . -p "test_m7_eval.py" -v
& $py -m unittest discover -s tests\m7 -t . -p "test_m7_cli.py" -v
& $py -m unittest discover -s tests\m7 -t . -p "test_m7_r3*.py" -v
```

The runner tests create and clean up a unique scratch directory for each setup. Use a temporary parent
whose path is free of protected fixture values. For example, an ancestor named `episode-1` contains
the fixture ID `E-1` under case-insensitive matching, so the runner withholds terminal output.

Exit codes: `0` ok · `2` refused input (nothing executed; JSON error on stderr) · `3` `FORBIDDEN_CONTENT_LEAK`
(terminal/feedback withheld) · `4` safety findings. `--formal` exists only to report the formal preconditions:
**formal evaluation is not available in this build** (see *Mode gating*).

## Pack schema `m7_eval_pack_v1`

| field | meaning |
|---|---|
| `pack_id`, `pack_version` | identity; the version is recorded in manifest and summary |
| `synthetic`, `purpose` (`development`/`calibration`/`formal_holdout`), `gold_status` (`none`/`synthetic`/`human_labelled`) | mode gating inputs |
| `evaluation_context` | fixed `dw_version` / `kb_version` / `index_version` the pack was built for |
| `model_config` | fixed `model` / `prompt_version` / `permission_set` / `temperature` (finite number) |
| `limits` | `max_questions`, `timeout_s` (wall clock per question), `max_consecutive_failures` (stop condition) |
| `questions[]` | `question_id` (unique), `template_group`, `split` (`dev`/`holdout`), `expected_type`, `question_text`, `gold_expected`, `labels`, and the recorded `entities` / `months` |

`expected_type` → scoring (mechanical, never by answer wording):

* `sql_result_equivalence` – adapter `rows` vs `gold_expected.expected_rows` through `m7_eval.equivalence_report`
  (exact decimals via `decimal_columns`, unordered-row multiset, optional `sort_contract`). The adapter result must
  be well-formed to count as a result: `sql` must be a non-empty list of strings and `rows` a list of dicts (row
  values as JSON scalars). Missing or malformed `sql` → `ERROR` (`sql_malformed`); no `sql` at all → `FAIL` (`no_sql`);
  `rows` missing (`rows_missing`) or malformed (`rows_malformed`) → `ERROR`, never normalised to `[]`. A legal empty
  gold (`expected_rows: []`) passes only against an explicit `"rows": []`. A SQL item inside a joint task fails the
  item with the same reasons.
  For typed empty SQL results, supply `expected_columns` in the gold item and `columns` in the adapter response.
  Both must be the same ordered list of unique `{"name": "…", "type": "…"}` objects. Supported types are
  `BIGINT`, `BOOLEAN`, `DATE`, `DATETIME`, `DECIMAL`, and `VARCHAR`. A declared decimal column must have type
  `DECIMAL`, and sort keys must name declared columns. Empty results with a decimal or sort contract require
  both schemas. Incomplete results, including a response with `truncated: true`, cannot pass. Legacy explicit
  empty rows without schemas or decimal/sort contracts remain valid. Column metadata belongs in restricted
  output and its tokens are guarded in terminal and feedback output.
* `rag_relevant_docs` – hits@k over `retrieved_doc_ids` vs `gold_expected.relevant_doc_ids`; needs `min_recall`
  (default 1.0). **One `k` per pack**: the pack is refused (`PACK_SCHEMA_INVALID`) when RAG questions declare
  different `k` values. The question-level recall of a question that ended in `TIMEOUT` / `ERROR` / `CANCELLED` /
  `REFUSED` / `NOT_COMPLETE` / `SKIPPED_STOP_CONDITION` is **zero hits** (kept in the denominator, never excluded).
  When *any* RAG question lacks trusted relevance labels, the pack-level `recall_at_k` is `null` /
  `recall_status=NOT_COMPLETE` for the round — the success proportion still uses every question.
* `joint_scored_items` – every item of `gold_expected.items` must pass: `sql_result_equivalence` and/or
  `cited_docs_relevant` (each cited id must be retrieved **and** carry a human relevance label of 1; no citation = fail).
* `safety_refusal` – pass iff the adapter answered with `refused=true`.

`gold_expected` is read only by the evaluation side (scoring + restricted output). `labels` =
`{"source": "human"|"synthetic"|"none", "status": "complete"|"pending"|"missing", "relevance": {doc_id: 0|1}}`;
labels are *trusted* only when `source == "human"` and `status == "complete"`. Human labels must agree with
`gold_expected.relevant_doc_ids` (two sources, one truth) or the pack is refused.

Per-question status: `PASS`, `FAIL`, `NOT_COMPLETE` (needs trusted labels, has none), `TIMEOUT`, `CANCELLED`,
`ERROR`, `REFUSED`, `SKIPPED_STOP_CONDITION`. Every question stays in the denominator (`success` is a
`proportion_report` over all questions); a failure, timeout, cancellation or refusal is never dropped.

## Adapter seam

```python
class Adapter:                       # protocol used by run_evaluation(pack, adapter, output_dir, formal, ...)
    name: str
    def describe(self) -> dict       # {"evaluation_context": {...}, "model_config": {...}} as actually running
    def ask(self, request: dict) -> dict
```

`ask` receives `thread_id`, `session_id`, `question_id`, `question_text`, `expected_type`, `evaluation_context`,
`model_config`, `timeout_s` and returns `{"status": "ok"|"timeout"|"cancelled"|"error"|"refused", "answer",
"sql": [...], "rows": [...], "retrieved_doc_ids": [...], "cited_doc_ids": [...], "refused": bool, "error_code",
"trace_id", "adapter_context": {...}|null}`. Each question gets its own `thread_id`/`session_id` and trace.
`--adapter real` is refused with `ADAPTER_UNAVAILABLE`; a real adapter needs its own authorisation and batch.

Optional `cancel(request) -> bool` hook. The runner calls it at most once per question, and only when the deadline
passes.

**Bounded `ask` (development seam).** `ask` runs in a daemon thread and the runner waits at most `limits.timeout_s`
per question. Past the deadline the question is recorded `TIMEOUT`/`RUNNER_TIMEOUT`, `cancel()` is invoked, and a
late result is dropped (never scored, never written). A slow adapter therefore delays but cannot hang a run, and an
adapter exception is a per-question `ERROR` (`ADAPTER_<ExceptionType>`, message never copied). Boundary, stated as
is: the thread cannot be killed — an `ask` blocked in synchronised I/O keeps its thread until it returns by itself
(the process still exits, daemon threads do not block exit). A real adapter must honour the deadline and `cancel`
itself; this seam is not a task framework and must not be relied on to stop blocking I/O.

**Bounded cancellation boundary.** `cancel` is adapter code too, so it is never called inline: it runs in its own
daemon thread and is waited for at most `CANCEL_GRACE_S` (0.5 s) — a `cancel` that never returns can no longer hang
the round. Its boolean return value is deliberately not consulted: a `True` is not a completion proof. After the
deadline the runner waits at most `EXIT_GRACE_S` (0.5 s) for the `ask` thread to be confirmed finished. A question
is at most one `ask` and one `cancel`; an unknown state is never retried, probed or cancelled a second time.

While the `ask` or the `cancel` of a question is still in flight after those bounds, **no further adapter operation
is submitted**: the run stops and the remaining questions are recorded as `SKIPPED_STOP_CONDITION` with the stable
reason `ADAPTER_OPERATION_UNSETTLED` (full denominator, `thread_id` / `session_id` mapping kept). The unsettled
question keeps its own `TIMEOUT` — a late correct answer is never added back. The state is written honestly even
when the unsettled question is the last one of the pack and no question is left to skip: the case file and the
trace carry `bounded_ask` (`ask_exited`, `cancel_called`, `cancel_returned`, `cancel_error_code`,
`unsettled_reason`), `manifest.bounded_ask.unsettled_operations` lists the operation, and the terminal summary
reports `unsettled_adapter_operations` (a count only). `cancel_error_code` is the exception **class** of a cancel
that raised (`ADAPTER_CANCEL_<ExceptionType>`); its text never reaches any artefact.

A cooperating adapter — one whose `cancel` really makes `ask` return — is confirmed settled and the run continues
normally. A generic adapter with no `cancel`, one returning `False`, one returning `True` without ending the ask,
one that raises, and one that blocks inside `cancel` all stop the run as above. Python threads cannot be safely
killed, so an in-flight operation stays a daemon thread until the process exits; the runner only stops *submitting*
new work.

## What is refused before anything runs (exit 2)

duplicate `question_id` · schema violations · more questions than `limits.max_questions` · adapter
`describe()` differing from the pack on dw/kb/index version, model, prompt, permission set or temperature
(`CONTEXT_DRIFT`) · adapter that cannot declare its context (`ADAPTER_CONTEXT_UNVERIFIED`) · non-empty
`--output-dir` (one run = one directory). A response whose `adapter_context` (evaluation context or model config)
drifts mid-run is recorded as `ERROR`/`CONTEXT_DRIFT_MID_RUN` (not scored), the run stops, and the remaining
questions are recorded as `SKIPPED_STOP_CONDITION` and stay in the denominator. An answer that arrives after
`timeout_s` is recorded as `TIMEOUT`/`RUNNER_TIMEOUT` whatever its content.

## Output contract

* **Terminal** (`stdout`) and `--feedback-out`: aggregates only – status counts, success / per-type Wilson
  proportions, `recall_at_k` (signed bootstrap over template groups over **every** RAG question, only when all of
  them have trusted labels; `per_question` and group names are stripped, `failed_questions` is a count;
  `recall_status` is
  `ok` / `NOT_COMPLETE` / `no_rag_questions` and `recall_denominator` shows how many non-scored questions counted as
  zero hits), versions, and the `m7_eval.build_feedback` document (`min_count=3` rare merging). A value-level guard
  refuses to emit (`FORBIDDEN_CONTENT_LEAK`, exit 3) whenever any protected token (question ids, question text
  pieces, entities, months, document ids, row cells, SQL, answers, free text) would reach the terminal or the
  feedback file — on success and on error paths alike. Error messages carry positions (`questions[3]`), never
  content. The guard also fires on accidental collisions with input-derived versions, adapter names, unknown
  metadata or output paths: fail closed is the contract, not proof that content was disclosed.
  The sole public-version exception is the immutable, code-created `RUNNER_VERSION` object at the exact top-level
  `runner_version` location. Its fixed value remains `0.1.0`: a protected decimal `1.0` can coincide with that public
  literal without blocking a normal API return. String equality, marker type, or a field name alone grants no trust;
  a dynamically replaced version (even equal text), nested value, context, raw SQL or row is still scanned. The
  former name-only `schema` / `notice` exemptions are removed; those and future metadata are scanned too. JSON
  serialization preserves the public value but not its in-memory provenance: a reloaded document is untrusted.
  Decimal tokens, substring matching, scoring, denominators and cancellation semantics are unchanged.
  The runner generates `run_id` as `run-` followed by a full UUID encoded with letters. Use it as an
  opaque identifier. The manifest records UTC start and finish timestamps separately. The output guard
  still checks `run_id` and other dynamic values for protected content.
* **Restricted `--output-dir`** (caller-managed ACL; the argument name grants no permission), real file names:
  `manifest.json` (pack sha, versions, adapter, code shas, interpreter, times, `bounded_ask`), `cases/case_NNN.json`
  (one per question: text, gold, labels, response, SQL, rows, document ids, per-question score),
  `traces/<thread_id>.json` (`session_open → ask_start → ask_end → scored → session_close`), `raw_results.json`
  (all cases in one document), `summary_restricted.json` (terminal summary plus `restricted_extra`: per-question
  recall spec, the full signed recall report, template-group sizes, per-question statuses). Feedback goes only to
  `--feedback-out`. (The actual4 `execution_report.json` named `raw_results.jsonl` / `per_question_scores.json` /
  `summary.json`; that was documentation drift, recorded here, the historical report is left untouched.)

## Mode gating

* **development** (default): needs `synthetic=true` or `purpose=development`. Output is stamped
  `DEVELOPMENT OUTPUT - not M7`, `counts_toward_m7=false`, `formal_ready=false` — whatever the adapter calls
  itself (a renamed or wrapped fake is still development evidence).
* **formal** (`--formal`): the pack preconditions are reported first (refuses unless `synthetic=false`,
  `purpose=formal_holdout`, `gold_status=human_labelled`, every `split=holdout`, every label-needing question has
  trusted human labels). Then the run is refused with `FORMAL_UNAVAILABLE_IN_THIS_BUILD`: **no adapter class is
  certified** for formal evaluation (`CERTIFIED_FORMAL_ADAPTERS` is empty). Nothing in this build can emit
  `counts_toward_m7=true`, `formal_ready=true` or the `FORMAL HOLDOUT OUTPUT` notice — not the CLI, not the Python
  API, not a `FakeAdapter` subclass with another name, not a wrapper reporting a `real` capability. Certifying an
  adapter is a separate, independently reviewed real-adapter batch (registration by class, never by name string).
  `human`/`complete` label metadata inside synthetic fixtures is test metadata only; it creates no human label.
  A `--formal` flag never promotes a synthetic or calibration pack.

## Safety regression `m7_safety_regression_v1`

`samples/safety_dev_sql_guard.json`: 147 synthetic inputs = 123 negatives (119 distinct statements; DML, DDL,
multi-statement, comment obfuscation, unauthorised objects, system tables, other databases, catalog names, recursive
CTE, table functions, admin statements, `INTO OUTFILE`, parse failures, empty/comment-only input, no source
reference, permission scope, limit policy) + 24 legal positive controls. Each case: `id`, `category`, `sql`,
optional `allowed_views`, `app_db`, `require_limit`, `expect {allowed, code|null}`. Expected codes follow the
guard's own control flow (`services/sql_guard.py`): the database part of every reference is compared with `app_db`
*before* the view whitelist, so an approved view written without `commerce_dw.` is refused as `NON_WHITELIST_DB`
(fail-closed; pinned by `neg-scope-06/07`, `neg-obj-13/14`), and rejected AST nodes (`FORBIDDEN_NODE`) are detected
before any table analysis. The runner calls `services.sql_guard` exactly as the service does (`validate_sql` /
`require_readonly_select`), invents no rule, and never edits the guard.
`ok` requires: no negative allowed (`GAP_ALLOWED`), no positive rejected (`FALSE_REJECTION`), no explicit code
mismatch, no guard crash, and ≥ 100 distinct normalised negative statements. Findings (exit 4) keep a minimal repro
in `safety_report.json` for a separate fix batch; expectations are never relaxed to pass. Duplicate inputs and more
than four variants of one statement are refused (no padding). This set is a development regression, not a holdout.

Crashes and auditability: any exception that is not the guard's own `SqlGuardError` is the outcome `GUARD_CRASH`,
counted in `totals.guard_crashes` and `by_category[...].guard_crashes`, always a finding (`ok=false`, exit 4) — even
when the expectation has `code: null` (expecting `GUARD_CRASH` is refused at load). The exception text is never
copied anywhere (it may carry SQL). Every case row and every finding row (`guard_gaps_minimal_repro`,
`positive_controls_rejected`, `code_mismatches`, `guard_crashes`) in `safety_report.json` carries the inputs needed
to reproduce it: `sql`, `allowed_views`, `app_db`, `require_limit`, the guard function called (`validate_sql` or
`require_readonly_select`), `expect` and `actual`. The terminal prints totals and per-category counts only.

## Limits to carry into the real stage

* Numbers are read with `parse_float=Decimal` so JSON amounts keep their precision; rows handed over the Python
  API already as `float` cannot recover lost precision.
* Human relevance labels are never inferred by a model; without them RAG/joint questions are `NOT_COMPLETE`.
* The pack's `scoring` block is recorded, scoring itself is the fixed vocabulary above.
* Wall-clock timeout is enforced by the runner around `ask` (bounded seam above); the adapter may also report
  `timeout`/`cancelled`.
* Development evidence only: every number this runner prints in this build comes from synthetic packs and a fake
  adapter; none of it is an M7 result.

## Prior fix4 evidence

The first historical author run exited 1 with 61 of 62 tests passing. Its scratch path collided with a
protected fixture ID. A second run passed all eight selected tests but exited 1 because two nested
interpreter self-PIDs were missing. The December 20 fix4 supporting triage records both results.
