# D03 独立审批记录 — 完成九表画像与关联核验（增量复审 round2）

> 判定：**PASS**（review_id `D03-review-2`，round 2；上一轮 D03-review-1 = fail）
> 审查者：独立 DSH 审批子 Agent（未参与执行，非主 root，不修改执行产物）
> 身份收据：`docs/implementation/runtime/D03_flash_review_dispatch.json`（sha256 `a48716f5924855fcd41f3e11492560e375b110423e5569a6983b75ce5adb990a`，与上一轮同一收据、本轮未变）
> job=`hub-15-mx77p3cl` / session=`session-6aac17bf-a021-450e-84f2-8d95e4d93db5` / tier=`flash` / provider=`yijing` / model=`MiniMax-M3.1-Flash`
> `D03_pro_review_dispatch.json` 仍不存在 → 非 pro 通道；模型名按原生收据记 `MiniMax-M3.1-Flash`；未借用其他失败通道收据。
> 范围：仅审 D03 增量复审；未修改任何执行产物；未启动 D04；未重新判定 D01/D02；不宣告 G1 或整个项目上线。

## 1. 判定理由

上一轮唯一阻断 B-01 已由执行者在 etl/profile_sources.py 定点修正（len(cust_ids - cust_in_orders)）并全量重跑；本轮以 164 项独立断言复算全部受影响产物：B-01 发布值=真值=0 且旧假值 99,441 未残留，九表 manifest 逐字段（bytes/sha256/编码+BOM/逻辑行/重复/缺失/候选键/前导零/样品）零差异，关联基数与孤儿全部与发布值一致，geolocation 完整/分片仍双口径等价且 canonical 唯一，review_key 99,224 行零不匹配，25 个月覆盖逐月一致；round-1 的 N-01..N-05 亦一并落地并复算通过。阶段四条验收全部成立，无实质阻断 → pass。

**阶段验收逐条（较上一轮：3 pass / 1 fail → 4 pass）**：

| 阶段验收 | 结果 | 证据 |
|---|---|---|
| 九类规范输入各有完整可复核记录 | pass | `data/manifests/table_manifests.json；Temp/d03_review_r2_verify.py（A 段 9 表逐字段，零差异）` |
| 完整geo和分片没有重复选入 | pass | `data/manifests/geolocation_decision.json；Temp/d03_review_r2_verify.py（E 段：序列哈希双侧同为 f681e233…、多重集合差 0/0）` |
| 核心关联与源行数可独立复算 | pass | `Temp/d03_review_r2_verify.py（B/C 段：customers_without_orders=0、孤儿全 0、缺口 775/1/768、基数逐项一致）` |
| 每种异常都有保留/隔离/解释路径 | pass | `docs/implementation/D03/keys_orphans_conflicts.json.anomaly_handling_paths（8 条，较上轮 +1，丢 0）` |

检查统计：本轮 18 项，pass 18，fail 0；独立断言 164 项，差异 0 项；上轮 16 项检查全部按改动面重算或按未变指纹复用。

## 2. 本轮改动面（先比对 round-1 指纹）

| 类别 | 文件 |
|---|---|
| 变更 | `docs/implementation/D03/execution_report.json` |
| 变更 | `docs/implementation/D03/execution_report.md` |
| 变更 | `docs/implementation/D03/EDA.md` |
| 变更 | `docs/implementation/D03/eda_stats.json` |
| 变更 | `docs/implementation/D03/keys_orphans_conflicts.json` |
| 变更 | `data/manifests/table_manifests.json` |
| 变更 | `data/manifests/geolocation_decision.json` |
| 变更 | `etl/profile_sources.py` |
| 未变（复用） | `docs/implementation/D03/er_diagram.md` |
| 未变（复用） | `data/manifests/monthly_coverage_orders.json` |
| 未变（复用） | `docs/implementation/D03/precondition_d02_gate.json` |
| 未变（复用） | `docs/implementation/runtime/D03_flash_review_dispatch.json` |

## 3. 指纹（与本判定绑定；文件变更后本 pass 不自动沿用）

| 文件 | SHA256 | bytes |
|---|---|---|
| `docs/implementation/D03/execution_report.json` | `85d3ead19cdbaecade7ac343387577116118c4774ef1e34d60a8b2f00f25732c` | 7726 |
| `docs/implementation/D03/execution_report.md` | `8551fa3be11fe14c5ff805048f143e3c24be914a0fb84735d8bb8cb0c8241233` | 1523 |
| `docs/implementation/D03/EDA.md` | `a0202b6db73170790851bac70588d0663a62c337360aafb81aefbefa9b85d5a5` | 3383 |
| `docs/implementation/D03/eda_stats.json` | `7b8a467ec041e3cf2e47d5bc8f411a35ec53e943373cd6dda298200a6e3caa6e` | 7368 |
| `docs/implementation/D03/er_diagram.md` | `9a5001ab14c54c6b0f4153ebe2dd73c1c3a5aa5f5aabe134dd7285e14240836d` | 1381 |
| `docs/implementation/D03/keys_orphans_conflicts.json` | `fa9b27c2cb692390516634423ad4d76409abd1854d6080f5a01e713b0029d512` | 6291 |
| `data/manifests/table_manifests.json` | `43af758c78ed10a0031fa88952565f6e0fac544e284e1e07d5dbe60855ea981b` | 15736 |
| `data/manifests/geolocation_decision.json` | `d70ba9fc47f4b493daffe1028ad29e348ac184c1f54ed28c3df464cd9d70ecc3` | 4233 |
| `data/manifests/monthly_coverage_orders.json` | `969358d284934440886eca7f4b5bea22b5e573b64475c28365c2cb843de7e6b1` | 953 |
| `etl/profile_sources.py` | `b2aee78b34347d8421714c0ddee3efdcc31044b6394d3e3d4e830689c5ac7b01` | 28668 |
| `docs/implementation/D03/precondition_d02_gate.json` | `332f39fcdca512980738d2e9867f60fca63c2e6fcff177d3f116999c5091bde5` | 489 |
| `docs/implementation/runtime/D03_flash_review_dispatch.json` | `a48716f5924855fcd41f3e11492560e375b110423e5569a6983b75ce5adb990a` | 254 |

绑定规则：本判定与 fingerprints 内全部哈希绑定；任何 D03 交付物、脚本或所审源变更后本 pass 不自动沿用，须由同一独立审查者按新哈希复审并递增 review_id。

## 4. 检查明细（期望 / 实际 / 结果 / 证据）

### D03R2-C-01 — 本轮改动面（先比对 round-1 指纹，确定可复用与需重算的边界）

- **期望**：先以 D03-review-1.fingerprints 逐文件 sha256 比对确认改动面，再据未变证据复用、按变更面重算
- **实际**：`{"bound_files": 12, "changed": 8, "unchanged": 4, "changed_files": ["docs/implementation/D03/execution_report.json", "docs/implementation/D03/execution_report.md", "docs/implementation/D03/EDA.md", "docs/implementation/D03/eda_stats.json", "docs/implementation/D03/keys_orphans_conflicts.json", "data/manifests/table_manifests.json", "data/manifests/geolocation_decision.json", "etl/profile_sources.py"], "unchanged_files": ["docs/implementation/D03/er_diagram.md", "data/manifests/monthly_coverage_orders.json", "docs/implementation/D03/precondition_d02_gate.json", "docs/implementation/runtime/D03_flash_review_dispatch.json"], "new_files_in_scope": 0, "missing_files": 0}`
- **结果**：**pass**（独立重算：是）
- **证据**：`Temp/d03_review_r2_diff.py（逐文件 sha256/bytes 比对）`
- **备注**：变更面=执行脚本 + 全量重跑的 5 个产物 + 2 个报告；er_diagram/monthly_coverage/precondition/派发收据未变。

### D03R2-C-02 — B-01 阻断项闭环：customers_without_orders 关键数值

- **期望**：根因修正为同命名空间集合差 cust_ids − cust_in_orders；发布值 = 真值 = 0；旧假值 99,441 不得残留于任何当前统计
- **实际**：`{"script_line_now": "len(cust_ids - cust_in_orders)", "script_old_defect_present": false, "eda_stats_value": 0, "keys_orphans_value": 0, "execution_report_key_results_value": 0, "EDA_md_value": 0, "independent_recompute_cust_ids_minus_cust_in_orders": 0, "cross_check": "orders.customer_id distinct=99441=orders 行数=customers 行数 且 orphan=0 → 每 customer_id 恰 1 订单，双向一致", "stale_false_value_scan": "当前交付中出现的 99441 全部为合法行数/distinct 计数，或为显式标注的 round1 假值订正说明；无假值残留"}`
- **结果**：**pass**（独立重算：是）
- **证据**：`etl/profile_sources.py:401；docs/implementation/D03/eda_stats.json；docs/implementation/D03/keys_orphans_conflicts.json；docs/implementation/D03/EDA.md §4；Temp/d03_review_r2_verify.py（B-01 四项断言）`

### D03R2-C-03 — 关联基数与孤儿全量重算（受变更脚本影响的关系面）

- **期望**：变更脚本重跑后，所有核心关系基数/孤儿/缺口仍可独立复算且与发布值一致
- **实际**：`{"orphan_orders_customer_missing": 0, "customers_without_orders": 0, "orphan_items_orders": 0, "orphan_payments_orders": 0, "orphan_reviews_orders": 0, "orphan_items_products": 0, "orphan_items_sellers": 0, "orders_without_items": 775, "orders_without_payments": 1, "orders_without_reviews": 768, "customer_id_distinct": 99441, "customer_unique_id_distinct": 96096, "customers_with_multiple_customer_id": 2997, "max_customer_id_per_unique": 17, "item_order_ids": 98666, "payment_order_ids": 99440, "review_order_ids": 98673, "review_rows": 99224, "review_id_distinct": 98410, "review_id_duplicated_values": 789, "categories_in_products_nonempty": 73, "translation_rows": 71, "untranslated": ["pc_gamer", "portateis_cozinha_e_preparadores_de_alimentos"], "all_equal_published": true}`
- **结果**：**pass**（独立重算：是）
- **证据**：`Temp/d03_review_r2_verify.py（关系面逐项断言）`

### D03R2-C-04 — 九表 manifest 全量重算（表_manifests.json 本轮变更）

- **期望**：九表的 bytes/sha256/编码+BOM/逻辑行/重复行/缺失/候选键/日期金额/前导零/样品在重生成后仍逐项等于实测
- **实际**：`{"per_table_assertions": "9 表 × {bytes, sha256, bom_present, encoding, logical_rows, duplicate_rows, unique_rows, missing(逐列), candidate_keys(distinct/duplicate_count), sample_distinct_prefix, zip_leading_zero}", "assertions_run": 164, "diffs": 0, "encoding_now": "9 表逐表标注 utf-8（无 BOM）/ utf-8-sig（BOM 存在，读取时剥离）；category_translation 实测 BOM=True", "logical_rows": {"customers": 99441, "geolocation": 1000163, "orders": 99441, "order_items": 112650, "order_payments": 103886, "order_reviews": 99224, "products": 32951, "sellers": 3095, "category_translation": 71}}`
- **结果**：**pass**（独立重算：是）
- **证据**：`Temp/d03_review_r2_verify.py（A 段 9 表逐字段断言）；data/manifests/table_manifests.json`

### D03R2-C-05 — 逻辑行 vs 物理行（评论嵌入换行）与源只读

- **期望**：order_reviews 逻辑行 99,224 ≠ 物理行 104,720；已批 26 项源 bytes+SHA256 零漂移
- **实际**：`{"order_reviews_logical_rows": 99224, "order_reviews_physical_lines": 104720, "d01_protected_items_reverified": 26, "d01_mismatches": 0, "review_key_map_lines": 99224, "source_rows": 99224}`
- **结果**：**pass**（独立重算：是）
- **证据**：`Temp/d03_review_a.py（round-1 已复算，行数口径未变）；Temp/d03_review_r2_verify.py（D01 26 项）`

### D03R2-C-06 — geolocation 唯一规范输入（geolocation_decision.json 本轮重生成）

- **期望**：完整 CSV 与五分片内容关系实测等价；canonical=complete；part1..5 明确 excluded；不得重复导入
- **实际**：`{"complete_rows": 1000163, "parts_concat_rows": 1000163, "sequence_hash_complete": "f681e2334b392fba35f60292363060e2efdea6a7c2e5a3b44a82021e5dc17c71", "sequence_hash_parts": "f681e2334b392fba35f60292363060e2efdea6a7c2e5a3b44a82021e5dc17c71", "sequence_equal": true, "rows_only_in_complete": 0, "rows_only_in_parts": 0, "multiset_equal": true, "canonical": "big_data\\olist_geolocation_dataset.csv", "excluded_count": 5, "manifest_geo_entries": 1, "conflicts_unchanged": {"groups_zip_prefix_plus_state": 19023, "groups_multi_city": 8554, "groups_multi_coords": 17781, "zips_spanning_multi_states": 8, "coords_outside_br_bounds": 31, "zip_prefix_leading_zero_rows": 245733}}`
- **结果**：**pass**（独立重算：是）
- **证据**：`data/manifests/geolocation_decision.json；Temp/d03_review_r2_verify.py（E 段）`

### D03R2-C-07 — N-01：dataset_version 方法描述与实现逐字一致

- **期望**：method 文本与 etl 实现一致；dataset_version 可独立复算；订正只改统计口径不改输入→版本值应保持不变
- **实际**：`{"declared_method": "sha256( \"|\".join(f\"{table}={sha256}\" for table in sorted(tables)) )——表名字典序、无尾分隔符，与 etl/profile_sources.py 实现逐字一致", "script_line": "|\".join(f\"{k}={selected[k]}\" for k in sorted(selected))", "recomputed": "b3fefce7bcb20ab2ce120d69140747c887d34f5f157e73893627f46d6da12ff3", "declared": "b3fefce7bcb20ab2ce120d69140747c887d34f5f157e73893627f46d6da12ff3", "same_as_round1": true, "selected_files_geolocation_still_path": "big_data\\olist_geolocation_dataset.csv（geolocation 自身 sha256 仍记录于 geolocation_decision.json，未丢失）"}`
- **结果**：**pass**（独立重算：是）
- **证据**：`etl/profile_sources.py:540-541；data/manifests/table_manifests.json.dataset_version_block；Temp/d03_review_r2_verify.py（F 段）`

### D03R2-C-08 — N-02：编码/BOM 记录与声称相符

- **期望**：manifest 逐表标注 bom_present 与实际编码语义，报告'manifest 有记录'的表述须成立
- **实际**：`{"manifest_bom_present_true_tables": ["category_translation"], "manifest_encoding_values": ["utf-8（无 BOM）", "utf-8-sig（BOM 存在，读取时剥离）"], "independent_bom_probe": "逐表读取首 3 字节：仅 category_translation 为 EF BB BF，其余 8 表无 BOM —— 与 manifest 完全一致", "claim_now_true": true}`
- **结果**：**pass**（独立重算：是）
- **证据**：`data/manifests/table_manifests.json（bom_present/encoding）；Temp/d03_review_r2_verify.py（A 段 bom/encoding 断言）`

### D03R2-C-09 — N-03：邮编前导零样品实际填入

- **期望**：customers/sellers 的 sample_distinct_prefix 不再为空，前导零以字符串可见
- **实际**：`{"customers": ["01003", "01004", "01005"], "sellers": ["01001", "01021", "01022"], "geolocation": ["01001", "01002", "01003"], "leading_zero_rows": {"customers": 23995, "sellers": 1027, "geolocation": 245733}, "script_change": "distinct 填充循环由 distinct_cols 改为全部 distinct（含 zip_cols）"}`
- **结果**：**pass**（独立重算：是）
- **证据**：`etl/profile_sources.py（distinct 填充）；data/manifests/table_manifests.json.sample_distinct_prefix；Temp/d03_review_r2_verify.py`

### D03R2-C-10 — N-04：按状态观察期与尾部截尾自洽

- **期望**：给出按 order_status 的计数与观察期；尾部稀疏月的订单状态与截尾解释自洽
- **实际**：`{"statuses": 8, "counts_sum": 99441, "observation_by_status_published_equals_recomputed": true, "delivered_count": 96478, "delivered_purchase_max": "2018-08-29 15:00:37", "tail_2018_09": "16 单 = canceled 15 + shipped 1（无 delivered）", "tail_2018_10": "4 单 = canceled 4（无 delivered）", "tail_all_non_delivered": true}`
- **结果**：**pass**（独立重算：是）
- **证据**：`docs/implementation/D03/eda_stats.json（orders_observation_by_status）；docs/implementation/D03/EDA.md §6；Temp/d03_review_r2_verify.py（C 段逐状态 min/max/count + 尾部状态明细）`

### D03R2-C-11 — N-05：shipping_limit_date 超观察期计数与异常路径

- **期望**：计数按声明口径可复算；该异常须有保留/隔离/解释路径
- **实际**：`{"declared_definition": "shipping_limit_date > orders.order_purchase_timestamp 全局最大值（观察期上界）", "recomputed_count_under_declared_definition": 4, "published_count": 4, "max": "2020-04-09 22:35:08", "max_matches": true, "anomaly_path_registered": true, "supplementary_measure_not_in_deliverable": {"items_with_sld_after_own_order_purchase": 112650, "items_sld_beyond_own_purchase_plus_30d": 239, "items_with_year_ge_2019": 4, "lag_days_median": 6, "lag_days_max": 1056}}`
- **结果**：**pass**（独立重算：是）
- **证据**：`docs/implementation/D03/eda_stats.json（items_shipping_limit_date_beyond_observation）；docs/implementation/D03/keys_orphans_conflicts.json（anomaly_handling_paths 新增行）；Temp/d03_review_r2_verify.py（D 段）`
- **备注**：口径为声明式且可复算；更宽口径的日期质量信号（>30 天承诺滞后 239 行、最大 1056 天）见 N-07，属 D04 口径建议。

### D03R2-C-12 — 异常保留/隔离/解释路径覆盖（重生成后）

- **期望**：每种异常均有路径；重生成不得丢项
- **实际**：`{"paths_count": 8, "items": ["reviews review_id 重复 789", "geolocation 完全重复行 261831", "geo 坐标界外 31", "items freight_value=0 383", "payments value<=0 9", "orders 交付链空值 160/1783/2965", "items shipping_limit_date 超观察期（新增）", "products category 缺失/未译 2 类"], "round1_paths_preserved": 8, "newly_added": 1, "dropped": 0, "values_against_recompute": "383/9/160/1783/2965/31/261831/789/2 —— 与 round-1 独立复算值一致"}`
- **结果**：**pass**（独立重算：是）
- **证据**：`docs/implementation/D03/keys_orphans_conflicts.json.anomaly_handling_paths；Temp/d03_review_r2_verify.py`

### D03R2-C-13 — 观察期/月份覆盖/不夸大声明（monthly_coverage_orders.json 未变 + eda_stats 重生成一致）

- **期望**：25 个月逐月计数、观察期上界、尾部稀疏与免责表述在重生成后保持一致；不得以 MAX 日期断言整月完整；公开样本不视作企业全量
- **实际**：`{"months_count": 25, "months_dict_equals_round1": true, "purchase_min": "2016-09-04 21:15:19", "purchase_max": "2018-10-17 17:30:18", "bad_purchase_parse": 0, "tail_sparse": {"2018-09": 16, "2018-10": 4}, "head_sparse": {"2016-09": 4, "2016-12": 1}, "disclaimer_present": ["EDA.md §6", "monthly_coverage_orders.json.interpretation", "eda_stats.json.orders_time_coverage.interpretation"], "monthly_file_sha_unchanged": "969358d284934440886eca7f4b5bea22b5e573b64475c28365c2cb843de7e6b1"}`
- **结果**：**pass**（独立重算：是）
- **证据**：`data/manifests/monthly_coverage_orders.json；Temp/d03_review_r2_verify.py（months dict 逐月断言 + 文件哈希未变）`

### D03R2-C-14 — DS02 review_key 复用与源行映射（复用未变证据 + 源行数未变）

- **期望**：review_key 规则与 99,224 行映射仍与 DS02 产物对齐；不重新清洗、不读评论明文
- **实际**：`{"source_sha256_16": "012b61c7593e34f5", "source_logical_rows": 99224, "map_lines": 99224, "rows_checked": 99224, "key_mismatches": 0, "order_review_pair_mismatches": 0, "rule_unchanged": "rk_{源CSV SHA256前16位}_{0起逻辑序号:06d}", "ds02_artifacts_untouched": true, "reuse_basis": "源 CSV 与 DS02 映射文件本轮未变（映射 99,224 行、键与 (order_id,review_id) 对零不匹配为 round-1 实测）"}`
- **结果**：**pass**（独立重算：是）
- **证据**：`data/processed/olist_reviews/review_key_source_map.jsonl；docs/implementation/D03/eda_stats.json；Temp/d03_review_c.py/e.py（round-1 实测，源与映射未变故复用）`

### D03R2-C-15 — ER 图（文件未变）与新 EDA 的一致性

- **期望**：er_diagram.md 未变且与 round-2 修订后的统计不冲突
- **实际**：`{"sha_unchanged": "9a5001ab14c54c6b0f4153ebe2dd73c1c3a5aa5f5aabe134dd7285e14240836d", "stale_customers_without_orders_refs": 0, "cardinality_labels_still_match_recompute": true, "direct_multivalued_geo_join": false}`
- **结果**：**pass**（独立重算：是）
- **证据**：`docs/implementation/D03/er_diagram.md；Temp/d03_review_r2_verify.py`

### D03R2-C-16 — 执行报告自述与实际执行的相符性

- **期望**：round2 报告声明的修复项、命令、产物指纹、边界须与实际一致；不得把未执行项写成已完成
- **实际**：`{"declared_round": 2, "declared_prior_review": "D03-review-1/fail/B-01", "declared_commands": ["python etl/profile_sources.py（本轮全量重跑）"], "declared_artifact_hashes_verified": 7, "artifact_hash_diffs": 0, "b01_fix_block_matches_reality": true, "n01_n05_fix_blocks_match_reality": true, "not_executed_still_listed": ["geo 维度建表（建议）", "营销加工（仅登记）", "基于 MAX 的整月完整性声明（明确拒绝）"], "any_unexecuted_item_claimed_as_done": false, "d02_precondition_still_valid": "D02 execution_report sha256 = 60834518…(与 D03 前置声明一致)；D02-review-4 = pass"}`
- **结果**：**pass**（独立重算：是）
- **证据**：`docs/implementation/D03/execution_report.json/.md；docs/implementation/D03/precondition_d02_gate.json；docs/implementation/reviews/D02_review.json；Temp/d03_review_r2_d02.py`

### D03R2-C-17 — 范围边界：营销两表仅登记；未越界到 D04/D05

- **期望**：营销两表仍仅登记（8,000 / 842 行，哈希与已批一致），不进入九表；D03 不建 geo 维度、不做清洗实施
- **实际**：`{"registry_entries": 2, "mql_rows": 8000, "closed_deals_rows": 842, "hashes_match_d01_approved": true, "in_nine_table_scope": false, "geo_dimension_table_built": false, "cleaning_rules_implemented": false, "d04_started": false}`
- **结果**：**pass**（独立重算：是）
- **证据**：`data/manifests/table_manifests.json.marketing_qualified_leads_registry；Temp/d03_review_r2_verify.py（D01 段）`

### D03R2-C-18 — 本轮审查者身份收据与轮次连续性

- **期望**：沿用同一独立审批会话/派发收据；轮次递增；不得借用其他通道收据
- **实际**：`{"dispatch_file": "docs/implementation/runtime/D03_flash_review_dispatch.json", "dispatch_sha256": "a48716f5924855fcd41f3e11492560e375b110423e5569a6983b75ce5adb990a", "dispatch_unchanged_since_round1": true, "id": "hub-15-mx77p3cl", "sessionId": "session-6aac17bf-a021-450e-84f2-8d95e4d93db5", "tier": "flash", "provider": "yijing", "model": "MiniMax-M3.1-Flash", "root_ledger": "docs/implementation/runtime/sequential_status.json → stages.D03: status=under_incremental_review, repair_for_review_id=D03-review-1, review_prior_turn=1 → 本轮为第 2 轮", "pro_dispatch_exists": false}`
- **结果**：**pass**（独立重算：是）
- **证据**：`docs/implementation/runtime/D03_flash_review_dispatch.json；docs/implementation/runtime/sequential_status.json`

## 5. 已闭环项（历次 fail 与修正历史保留）

| 编号 | 提出轮次 | 闭环轮次 | 标题 | 处置与验证 | 状态 |
|---|---|---|---|---|---|
| B-01 | 1 | 2 | customers_without_orders 发布为 99441（真值 0） | 已修正并经独立复算确认：脚本改为 len(cust_ids - cust_in_orders)；eda_stats.json 与 keys_orphans_conflicts.json 均发布 0；EDA.md §4 同为 0；旧假值 99,441 未残留于任何当前统计（残留的 99441 字样均为合法行数/distinct 计数或显式订正说明）。 | closed |
| N-01 | 1 | 2 | dataset_version 方法描述与实现不一致 | method 文本改为与 etl 实现逐字一致（sorted join、无尾分隔符）；dataset_version 复算一致且保持 b3fefce7… 不变。 | closed |
| N-02 | 1 | 2 | 编码/BOM 记录与声称不符 | manifest 逐表新增 bom_present 与编码语义标注（category_translation=utf-8-sig（BOM 存在，读取时剥离））；独立 BOM 探测与 manifest 一致。 | closed |
| N-03 | 1 | 2 | sample_distinct_prefix 对 customers/sellers 为空 | distinct 填充改为覆盖 zip_cols，customers/sellers/geolocation 样品已实际填入且与独立重算一致。 | closed |
| N-04 | 1 | 2 | 缺按 order_status 的观察期 | 新增 orders_observation_by_status（8 状态，计数合计 99,441）与尾部 20 单状态明细，逐状态 min/max/count 独立复算一致。 | closed |
| N-05 | 1 | 2 | 2 处异常缺处理路径 | 新增 items shipping_limit_date 超观察期路径（声明口径 4 行、最大 2020-04-09，独立复算一致）；products 尺寸/重量字段 2 行缺失仍无独立路径，但该项属次要字段缺失、非核心指标，保持为 N-07 建议。 | partially_closed |

## 6. 阻断项

**本轮无阻断项。** 上一轮唯一阻断 B-01 已闭环（见 §5），其发布值与独立重算真值一致（0 = 0）。

## 7. 非阻断项（工程改进，不阻断本阶段）

| 编号 | 领域 | 状态 | 说明 | 建议 | 证据 |
|---|---|---|---|---|---|
| N-06 | 营销登记表键名偏窄 | open（未修，非阻断） | table_manifests.json 的键名仍为 marketing_qualified_leads_registry，但内容含 closed_deals 与 MQL 两表（842 / 8,000 行，哈希与 D01 已批一致）。内容正确、范围声明正确，仅键名与内容不完全对应。 | 键名改为 marketing_funnel_registry 或拆成两条；不改变'不纳入九表'的范围声明。 | `data/manifests/table_manifests.json.marketing_qualified_leads_registry` |
| N-07 | 画像内存/流式程度与两项日期质量口径建议 | open（非阻断） | （a）profile_table 用 path.read_bytes()[:3] 探测 BOM —— 实际整文件读入后才切片（geo 61MB 瞬时占用），建议改为只读前 3 字节；行级完全重复检测以内存集合保存行摘要（geolocation 738,332 条唯一摘要），严格说并非纯流式，实测内存可控且结果正确，源规模扩大时建议改用 16 字节摘要或落盘去重。（b）N-05 的'超观察期'以'超过全局购买时间上界'定义，只覆盖 4 行；独立测得更有意义的信号为承诺滞后：sld 晚于本单购买时间 30 天以上共 239 行、滞后中位 6 天、最大 1056 天。（c）products 的 weight/length/height/width 各 2 行缺失仍无独立异常路径。 | （a）BOM 探测改 chunk 读取；（b）D04 定义物流时效指标时以 per-order 承诺滞后分布为口径基础，而非全局上界比较；（c）为 products 尺寸类缺失补登记路径。 | `etl/profile_sources.py:45-49, 74-80；docs/implementation/D03/eda_stats.json（items_shipping_limit_date_beyond_observation）；Temp/d03_review_r2_verify.py（D 段补充测量）` |

## 8. 边界声明

- 未修改 etl/profile_sources.py、data/manifests/*.json、docs/implementation/D03/* 任何执行产物（本轮指纹复核零漂移）
- 未触碰原 MySQL / RAGFlow / Dify；未执行任何 DDL、服务重启或写权限探针（本阶段无该类验收）
- 临时核验脚本与中间结果全部写在系统临时目录 C:\Users\Administrator\AppData\Local\Temp\d03_review_r2_*.py|json
- 仅写 docs/implementation/reviews/D03_review.json 与 D03_review.md；未修改 root 的 sequential_status.json
- 未启动 D04；未宣告 G1 或项目上线

## 9. 下一轮要求

- D03 阶段通过；后续阶段（D04 统一指标与清洗契约）由 root 另行派发，本审批不启动
- 建议 D04 采纳 N-07(b) 承诺滞后口径（sld 晚于本单购买 30 天以上 239 行、最大滞后 1056 天）作为物流时效指标基础，而非全局上界比较
- 建议下一轮顺手消化 N-06（登记表键名）

## 10. 审查历史（保留历次 fail/pass 与修正历史）

### round 1 — D03-review-1 — **fail**（2026-12-03T15:35+08:00）

- 判定理由：3/4 阶段验收达成；核心关联可复算一项因 customers_without_orders=99441（真值 0）失真而 fail
- 阻断：B-01（1 项）；非阻断：N-01,N-02,N-03,N-04,N-05,N-06（6 项）；检查 pass/fail：15/1
- 审查者：job=hub-15-mx77p3cl session=session-6aac17bf-a021-450e-84f2-8d95e4d93db5 tier=flash provider=yijing model=MiniMax-M3.1-Flash
- 独立证据：
  - 九表独立重算 bytes/SHA256/逻辑行 9/9 与 manifest 完全一致；order_reviews 物理行 104720 ≠ 逻辑行 99224（嵌入换行未用物理行代替）
  - geo 完整 1,000,163 行与五分片拼接 1,000,163 行：md5 顺序敏感序列哈希双侧同为 f681e233…、多重集合差两向均 0 → 内容完全等价；规范输入唯一、分片 5 个明确 excluded
  - zip+state 组 19,023 / 多城市 8,554 / 多坐标 17,781 / 跨州 zip 8（样品一致）/ 界外坐标 31 / 组内行数中位 29、最大 1,146 / 前导零 245,733+23,995+1,027 —— 全部独立复算一致
  - 关联复算：orders→customers/items/payments/reviews 孤儿均 0；orders_without_items 775 / payments 1 / reviews 768；items→products/sellers 孤儿 0；品类 73 非空 vs 71 译名、未译 2；review_id distinct 98410、重复值 789（涉 1,603 行）
  - review_key：映射 99,224 行，规则 rk_012b61c7593e34f5_{ordinal:06d} 逐行 99,224/99,224 零不匹配，(order_id,review_id) 对零不匹配；DS02 processed reviews_context.jsonl 99,224 行、抽样 review_key/review_id 全对齐
  - 月覆盖：25 个月逐月计数与交付完全一致；尾部 2018-09=16、2018-10=4，头部 2016-09=4、2016-12=1；观察期 2016-09-04 21:15:19→2018-10-17 17:30:18，坏解析 0
  - dataset_version 按 etl 实现方法复算 = b3fefce7bcb20ab2…（与声明一致）
  - D01 26 项已批源（14 big_data CSV 含 geo 完整+5 分片、12 扩展指针）bytes+SHA256 复校 0 失配 → 源只读与 D01 保护清单未被改写；D03 manifest 为独立 9 表且 geo 仅 1 份
  - D03 声明的 7 个产物 bytes+SHA256 全部与实际一致；D02 执行报告 SHA256 与前置门禁一致、D02-review-4 = pass
  - 发现关键数值失真：eda_stats.json 与 keys_orphans_conflicts.json 的 customers_without_orders=99441（真值 0），根因 etl/profile_sources.py 用 cust_ids - order_ids；EDA.md 同批写 0 → 交付内部自相矛盾 → B-01
- 结论：fail → 交 root 处置；执行者定点修正 B-01 并重跑受影响产物后重审（下一轮 D03-review-2）。G1 未宣告；本审批不启动 D04。

### round 2 — D03-review-2 — **pass**（2026-12-03T15:45+08:00）

- 判定理由：round-1 唯一阻断 B-01 已定点修正并经独立复算确认（发布 0 = 真值 0，旧假值未残留）；N-01..N-05 一并落地；164 项独立断言零差异；阶段四条验收全部成立 → pass
- 阻断：无（0 项）；非阻断：N-06,N-07（2 项）；检查 pass/fail：18/0
- 本轮闭环：B-01,N-01,N-02,N-03,N-04
- 审查者：job=hub-15-mx77p3cl session=session-6aac17bf-a021-450e-84f2-8d95e4d93db5 tier=flash provider=yijing model=MiniMax-M3.1-Flash
- 独立证据：
  - 改动面比对：D03-review-1 的 12 项指纹中 8 项变更（脚本 + 5 个重生成产物 + 2 个报告）、4 项未变（er_diagram.md、monthly_coverage_orders.json、precondition_d02_gate.json、派发收据），无新增/缺失文件
  - B-01 闭环：脚本现为 len(cust_ids - cust_in_orders)；独立重算 cust_ids−cust_in_orders=0；eda_stats/keys_orphans 均发布 0；旧假值 99,441 仅以订正说明形式保留
  - 九表逐字段重算（9 表 × bytes/sha256/bom/encoding/logical_rows/dup/unique/missing/candidate_keys/sample/zip_leading_zero）：零差异
  - 关系面全量重算：orders→customers/items/payments/reviews 孤儿均 0；customers_without_orders=0；orders_without_items 775 / payments 1 / reviews 768；items→products/sellers 孤儿 0；品类 73 vs 71 译名、未译 2；review_id 98410/789
  - geo 复算：完整与五分片各 1,000,163 行，md5 序列哈希双侧同为 f681e233…、多重集合差 0/0；canonical=complete、excluded 5；组/冲突统计 19,023/8,554/17,781/8/31 与前导零 245,733 未变
  - N-04 复算：8 状态计数合计 99,441，逐状态 count/min/max 与发布值一致；2018-09 = canceled 15 + shipped 1、2018-10 = canceled 4，尾部 20 单无 delivered → 与截尾自洽
  - N-05 复算：按声明口径（sld > 全局购买时间上界）4 行、最大 2020-04-09 22:35:08 一致；另测承诺滞后：>30 天 239 行、中位 6 天、最大 1056 天（记入 N-07 供 D04）
  - N-01/N-02/N-03 复算：dataset_version=b3fefce7…（按实现逐字复算一致且与前轮相同）；BOM 逐表探测仅 category_translation 为 True 与 manifest 一致；customers/sellers/geolocation 邮编样品已填且一致
  - review_key：源与 DS02 映射本轮未变，复用 round-1 实测（99,224 行、键与 (order_id,review_id) 对零不匹配）
  - D01 26 项已批源 bytes+SHA256 复校零失配；D03 声明的 7 个产物哈希全部一致；D02 执行报告 SHA256=60834518… 仍与 D03 前置声明一致、D02-review-4=pass
  - 全部 164 项独立断言：164 通过 / 0 差异
- 结论：pass → 交 root 核对并决定后续阶段；本审批不启动 D04，不宣告 G1 或项目上线。

### 执行者自述迭代历史（原样保留，供对照）

- **来源**：`docs/implementation/D03/execution_report.json.failures_and_iterations`
  - 执行者声明：首轮 orders→customers 孤儿误报 99,441 → 修正后孤儿=0（过程留痕）
    - 复核：现行交付 orphan_orders_customer_missing=0 复算一致；但同一表达式族在 customers_without_orders 上仍留有 99,441（见 B-01）——即首轮误报值恰以该数值形态残留于兄弟字段
  - 执行者声明：category_translation 含 BOM（utf-8-sig 统一剥离；严格 UTF-8 验证语义在 manifest 注明）
    - 复核：BOM 事实成立，但 manifest 无 BOM 标注 → N-02
  - 执行者声明：日期空串改计缺失语义（业务允许空），bad_parse=0
    - 复核：复算一致（orders 各日期列 bad_parse=0，缺失数 160/1783/2965 与 manifest 一致）
- **来源**：`docs/implementation/D03/execution_report.json.failures_and_iterations（round2）`
  - 执行者声明：round1 B-01：customers_without_orders 跨命名空间集合差错报 99,441（review-1 定位）→ 本轮同命名空间差修正并全量重跑
    - 复核：属实且经独立复算确认：脚本、eda_stats、keys_orphans、EDA 四处一致为 0
  - 执行者声明：round1 已留痕：孤儿误报、BOM、日期空串语义
    - 复核：前轮已复算确认，本轮对应值未变
  - 执行者声明：dataset_version 保持 b3fefce7…（订正只改统计口径，不改输入/顺序）
    - 复核：属实：按实现逐字复算一致，且与 round-1 值相同

## 11. 证据路径

- `docs/implementation/D03/execution_report.json`
- `docs/implementation/D03/execution_report.md`
- `docs/implementation/D03/EDA.md`
- `docs/implementation/D03/eda_stats.json`
- `docs/implementation/D03/keys_orphans_conflicts.json`
- `docs/implementation/D03/er_diagram.md`
- `data/manifests/table_manifests.json`
- `data/manifests/geolocation_decision.json`
- `data/manifests/monthly_coverage_orders.json`
- `etl/profile_sources.py`
- `docs/implementation/D03/precondition_d02_gate.json`
- `docs/implementation/D01/input_sources.json`
- `docs/implementation/reviews/D02_review.json`
- `docs/implementation/runtime/D03_flash_review_dispatch.json`
- `docs/implementation/runtime/sequential_status.json`
- `C:/Users/Administrator/AppData/Local/Temp/d03_review_r2_diff.py`
- `C:/Users/Administrator/AppData/Local/Temp/d03_review_r2_verify.py + d03_review_r2_verify.json`
- `C:/Users/Administrator/AppData/Local/Temp/d03_review_r2_d02.py`
- `C:/Users/Administrator/AppData/Local/Temp/d03_review_a.py + d03_review_a.json（round-1 行数/哈希）`
- `C:/Users/Administrator/AppData/Local/Temp/d03_review_b.py + d03_review_b.json（round-1 关系/geo 复算）`
- `C:/Users/Administrator/AppData/Local/Temp/d03_review_c.py / d03_review_e.py（round-1 review_key 复算）`
- `C:/Users/Administrator/AppData/Local/Temp/d03_review_d.py + d03_review_d.json（round-1 D01/产物哈希复校）`
