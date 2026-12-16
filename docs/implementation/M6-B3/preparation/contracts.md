# M6-B3 准备阶段合同（候选）

- producer `session-c77b0dfa-e892-458b-9dc0-ae5e717486b6` actual_turn 5；phase preparation；execution_approved **false**。

## 接受规则 m6-accept-v1
- 身份：review_key 规范；同 key 重复保留首行、同 key 冲突整体排除；review_id 跨订单共享**保留并标记**（DS02 真实 789 组中通过文本/关联的 307 组 / 624 行进入接受集）；相同内容分组保留并标记组锚点。
- 文本：空文本 / 仅占位 / 残留 PII 排除；清洗器原件不改（sanitized_version m4san1_*）。
- 关联：只读工厂 + 既有守卫（f92 十对象显式）；不一致/不在 DW 排除并计数；raw == accepted + Σexcluded。

## 身份三分
- {"raw_source": "Olist CSV sha 012b61c7… (review_key prefix) + DS02 JSONL shas", "dw_parent": "registry20.parent_514 (db/data_version/manifest sha) — DV 514", "corpus": "content-addressed corpus_version", "index": "content-addressed (plan.index_version)", "legacy_800_d6": "b1bc516f… preserved as-is (not rewritten to 514); all 800 legacy keys are inside the accepted set"}

## 候选 API（见 JSON）
- **corpus**：build_corpus(repo, out_dir, *, connection_factory, guard, dw_parent, batch_size), independent_rebuild(repo, corpus_dir, *, dw_rows), evaluate(...), plan_batches(...), guard_f92(...)
- **metadata**：parent_identity(dw_parent), index_identity(...), planned_statements(), Grant.load/require, load_m6_profile, make_reader_factory/make_writer_factory, read_version_rows, plan_load, apply_load, plan_index_actions
- **release (candidate m4_release m6 section)**：issue_authority, verify_authority, write_version, read_version, read_version_with_authority, read_current, move_current, before_after_drift
- **reader**：load_corpus_v2_pinned(version_state, text_reader, map_reader, ...)
- **selector**：reviews_pin(...), PIN_NAMESPACES += kb514_reviews
- **cli**：m6_reviews_cli build-corpus|plan|apply|index|read, m4_corpus_load main (dry-run), m4_build_index main (plan/refuse), m4_corpus_sample main (--build-full-corpus only)

## 验收合同映射（A1–A12 原文见 contracts.json）
- 全部 12 项在测试/计划/报告中逐项覆盖（execution_report.tests.coverage）。
