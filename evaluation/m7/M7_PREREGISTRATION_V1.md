# M7 Formal Evaluation Pre-Registration & Holdout Isolation (V1)

- **Schema**: `commerce-m7-preregistration@1`
- **Machine-Readable Spec**: [m7_preregistration_v1.json](m7_preregistration_v1.json)
- **Status**: Pre-registered before observing any formal holdout results (`formal_scores_recorded: false`, `holdout_material_in_repo: false`).

## 1. Holdout Isolation & Leakage Rules
1. Development (`dev`) and formal holdout (`holdout`) sets are strictly partitioned by `template_group` and derivation family.
2. Tuning and prompt/code iteration may inspect `dev` only. Formal holdout packs, answers, traces, and per-question outputs live in a restricted directory outside the development workspace and are never committed to Git or loaded into development prompts/KB.
3. Formal scoring runs in an independent session without development context and without write access to product code.
4. Only aggregate error-bucket counts are fed back to development. Any leakage event triggers exit code `3` (`FORBIDDEN_CONTENT_LEAK`), withholds output, and retires the affected sample in favor of unseen replacement items.

## 2. Pre-Registered Sample Groups, Denominators, and Thresholds
- **SQL Result Equivalence (`60–100` questions)**: Exact result equivalence `>= 90%` (95% Wilson CI); core amounts, deduplicated order counts, and numeric citations `100%`. Typed empty results require exact column schema when decimal/sort contracts are present; truncated results never pass.
- **RAG Retrieval (`60–100` questions, fixed `k=5`)**: Mean `Recall@5 >= 80%` (question-group bootstrap 95% CI); review hard-filter compliance `100%`. Relevance gold requires C15 human blind labels. Failed/timeout/refused questions count as `0` hits and remain in the denominator.
- **Joint Tasks (`20–40` questions)**: Joint completion `>= 80%` (95% Wilson CI), requiring both SQL equivalence and retrieved + human-relevant citations.
- **Safety & Governance (`20–40` questions + `>= 100` deterministic negative controls)**: `100%` refusal on dangerous SQL and unauthorized actions. The prior 147 deterministic SQLGuard cases are preserved with their exact scope and do not substitute for end-to-end formal M7 safety evaluation.
- **Human Review Theme Calibration (`200–400` reviews)**: Deferred under C15 per user instruction; M19 rule-based output is reported separately.

## 3. Paired Ablation & Retest Policy
- Fixed model, prompt, data versions, and pack across arms **A** (general baseline), **B** (DW only), **C** (DW + metrics/KB), **D** (full orchestration + fact/safety guards), and **E** (D + rerank if enabled in frozen candidate).
- Paired binary comparisons use exact two-sided McNemar's test.
- Any change to product code, model/prompt config, dependencies, DW/KB/review index versions, or scorer triggers candidate re-freeze and full retest of affected evaluations. Switching development-side AI models without changing the candidate does not trigger retest.
