# D06/D04 对账 oracle 映射（短摘要）

- 性质：**既有证据定位，未执行新 Doris 对账，非审批；不声称 D06 已通过**。D06 分层 DQ 的实际对账与判定由主 pro 与独立审批完成。
- 审批基线：D04-review-5 **pass**（2026-12-03T17:42+08:00）；`docs/implementation/reviews/D04_review.json` verdict 与 hash_binding_note。
- 9 个 metric_id = 7 项第7章编码（M01/M02/M04/M10/M11/M13/M15）+ 2 扩展（m01_monthly、x01）；均**有**直接 MySQL+源双侧 oracle，无 missing。
- 唯一按指标 superseded：**M10**（policy-v1→`comparability-policy-v2-conservative-tail`）。现行四件套：`m10_policy_v2_results.json`（正式值）+ `monthly_coverage_status.json`（逐月状态）+ `v1_source_m10.json`（源侧 23 行）+ `m10_sales_mom_pct_comparable.sql`。正式可比链 **2017-02..2018-07（18 月）**；2018-08=`cur_tail_coverage_unverified`/M10=NULL/金额 838,576.64 保留；2018-06/07=full_in_sample 样本内观察月对（≠企业全量）。v1_mysql_results/v1_source_independent 仅 M10 行作废（各自 `_metadata.m10_superseded`，深比对 0 数值改动），**其余指标仍当前**。
- 关键值：M01=13221498.11（按分）；M02=96478；M04=137.04（MySQL 原生 137.041586，按分归一）；M13=6534/96470=0.0677，排除 8（missing_date；time_anomaly/unparsable=0）；M11=74 类、UNKNOWN=170,726.63、未译 2 类（pc_gamer / portateis_cozinha_e_preparadores_de_alimentos）保留葡语原名、parts=total；M15=4.0864（98,673 单代表，answer NULL 防御排尾）；x01=4.0864（99,224 行全记录均值）——**M15≠x01 数值巧合勿混**。
- 数据身份：`dataset_version=b3fefce7bcb20ab2ce120d69140747c887d34f5f157e73893627f46d6da12ff3`（D03 已批 64 位；算法=九输入按表名字典序 `table=sha256` 拼接再 sha256）。
- hash 核验：本轮实测 9 个绑定文件 SHA256 与 review-5 fingerprints **全部一致**。限制：`data/manifests/table_manifests.json` 与 `review_key_source_map.jsonl` 不在 review-5 清单（前者经 dataset_version 算法间接绑定、后者由 D03/D05 证据承载）；`D04_review.json` 自身 hash 为自证。
- 详表（含逐指标 JSON 路径、精度、月覆盖、anti-confusion 规则）：见同目录 `D06_D04_oracle_map.json`。月序列不在此复制。
