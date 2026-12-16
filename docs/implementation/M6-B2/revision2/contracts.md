# M6-B2 revision2 实施合同（analysis_surface_v1）

- producer_session `session-c77b0dfa-e892-458b-9dc0-ae5e717486b6` actual_turn 4 revision 2；implemented true；self_approved false；stopped_writing true。B1 五工具与 sales_decomp 规则不变（analysis_rules_v1）。

## 规则版本
- {"rfm_segment": "analysis_rules_v1", "customer_cohort_retention": "analysis_rules_v1", "abc_product": "analysis_rules_v1", "abc_category": "analysis_rules_v1", "abc_seller": "analysis_rules_v1", "logistics_compare": "analysis_rules_v2", "anomaly_scan": "analysis_rules_v2", "sales_decomp": "analysis_rules_v1"}

## review_event_v1
- observed_iff：review_creation_date AND review_answer_timestamp both known AND creation <= answer AND both strictly < as_of 00:00:00
- 已知时间：response (answer) event time; questionnaire creation time alone is NOT a known time for the score (creation is date-granular in this DW: 99,139/99,224 rows at midnight)
- 排除（计数）：['unknown_timestamp', 'date_contradiction', 'future_event']；无回退编造已知时间。
- 排序：eligibility applied BEFORE the signed D04 ordering (score_valid=1, nonnull-answer priority, answer DESC, review_key DESC); an earlier eligible answer survives a later ineligible future answer
- 视图用途：m4_v_order_scope only for order/logistics dimensions (late_group, m13_eligible, purchase_ts, customer_state, m13_excluded_reason); whole-history score fields never read
- 适用：logistics_compare rated/bad/Wilson/difference, anomaly_scan an_rep (rated/bad/score mean/rates), anomaly_scan an_reviews (observed events), covariates and candidate explanations
- 定义：{"rated": "order has an observed valid-score representative", "bad_1_2": "representative score in 1..2", "review_rows_valid": "observed events with score_valid=1", "review_rows_any": "observed events regardless of score validity", "orders_with_review": "orders with >=1 observed event", "zero_rated": "rate and Wilson are NULL, never zero"}

## robust_z_mad_v2
- None baseline values dropped before median/MAD; baseline_n_valid and baseline_n_dropped_none exposed；最少有效基线 3 → fewer than 3 valid baseline observations -> baseline_unavailable, anomaly null, excluded from candidate explanations

## NB-4 来源标志
- {"fields": ["provenance.connection_factory_injected", "provenance.provenance_source", "data_provenance"], "values": {"real": "readonly_factory:REAL_DW", "injected": "injected_connection_factory:SYNTHETIC"}, "applies_to": "every envelope including controlled refusals after step 0; scripted/injected results are never presented as real DW"}

## 不变项
- {"b1_tools": ["rfm_segment", "customer_cohort_retention", "abc_product", "abc_category", "abc_seller"], "sales_decomp": "rule sequential_volume_price_v1 and SQL unchanged (sha 3123ca4ad1ee15c4…)", "cli": "ops/analysis/run_analysis.py untouched", "b1_tests": "tests/test_analysis_surface.py and tests/test_customer_analysis_tools.py untouched"}

## 逐项映射
- **B-1**：logistics_compare + anomaly_scan: review_event_v1 applied before D04 ranking; view score fields no longer read; template/envelope claims corrected (window.no_future_leakage now names reviews); historical cutoffs re-run with independent controls
- **NB-4**：injected connection_factory flagged additively in every envelope (refusal and success); real entry marked distinctly; B1 numeric contracts unchanged
- **NB-5**：robust_z_mad_v2 None-safe; effective baseline_n_valid per metric; <3 valid -> explicit unavailable, no anomaly/explanations
- **NB-2**：view SQL witness added by root to the revision2 scope (immutable_source_witnesses); pinned at runtime by DEPENDENCY_WITNESSES
- **NB-1**：new evidence UTF-8 without BOM (verified); original BOM files preserved untouched
- **NB-3**：retained (deterministic row hashes deferred to B5)
- **NB-6/NB-7/NB-8/NB-9/NB-10/NB-12**：retained as info (no change this revision)
- **NB-11**：retained (CLI file mode -> B5)
