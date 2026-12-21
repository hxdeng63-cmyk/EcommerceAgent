# C11 typed SQL fixture replay

This public synthetic replay feeds the column metadata from the C11 fixture into the C10 development scorer. `typed_gold.json` fixes the expected ordered schema separately for the two archived empty-result cases, one with a Decimal contract and one with a sort contract. It also supplies the expected nonempty rows for the precision control. The synthetic subprocess receives only a question, an opaque thread ID, and a deadline.

`adapter-wire.patch` adds the observed ordered columns and completion flag to the response of the derived fixture. The original collector first checks the conversation, turn, task, source, terminal event, report checksum, facts, tool audit, and typed rows. The response then carries the ordered columns directly from that report. C10 performs its normal normalization and scoring, and the runner's ordinary protection checks still govern terminal and feedback output.

Run from the repository root with Python 3.12 and the project environment containing `sqlglot` for the full M7 regression. Give the replay a new, short scratch path on Windows.

```powershell
python -I -B evaluation/m7/c11_typed_handoff/replay.py --repo . --scratch Temp/c11-wire-replay
```

For the review package, use `Temp/C11-typed-handoff-r3/replay.py` in the same command. Python reads the exact public Git blobs listed in `inputs.json`, verifies all source and gold SHA-256 values before any fixture import, and checks the derived collector's SHA-256 before execution. The launcher applies the fixed four-line anchor and three-line insertion as a byte overlay to the verified archived adapter after requiring the anchor exactly once, then verifies the pinned LF digest before writing the derived file. `adapter-wire.patch` remains a SHA-pinned review artifact; the overlay uses the fixed bytes in `replay.py`, so host Git newline and attribute settings do not alter it. The scratch tree contains the archived `4cec129` fixture, the `aa7a14d` scorer, and a separate historical replay of the untouched fixture against `90ce509`. `commands.json` records each verification command and exit code. The historical replay keeps the original typed-empty error reproduction alongside the legacy untyped pass.

The new runner replay verifies both typed-empty passes, an exact nonempty Decimal and a refusal control, and a retrieval result with untrusted labels. The negative run exercises stale report checksums, missing, reordered and invalid schema, valid mismatched types, truncation, missing and malformed rows, omitted gold schema, and unavailable retrieval. All declared cases keep their denominator slots. A separate run checks that a protected schema value blocks terminal and feedback output.

The output has development status with zero formal M7 credit. Effective isolation between identities, real provider bindings, candidate certification, and formal scorer authorization remain pending. The smoke tests create only public synthetic reports and use the original fixture's local audit directory convention.
