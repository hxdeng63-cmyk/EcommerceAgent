# DS-08 审查记录 — MySQL 临时验证 Schema 与核心指标文档（基线）

> **当前判定：PASS（review-1，初审通过）** · 审查日期 2026-12-03（Asia/Shanghai）· 判定以同名 JSON 为准：[08_schema_metrics_review.json](08_schema_metrics_review.json)

- **审查者**：独立 native pro 审批者（job `hub-10-mx6bgci5`，session `session-2352c7a9-c289-46c5-83e8-dd8a5506e467`，tier=pro，glm-5.3-flash / yijing；收据 `docs/data_sources/runtime/08_pro_review_dispatch.json`）。独立派发会话，未参与采集/加工。
- **审查对象**：`items/08_schema_metrics.md`、`data/derived/mysql_schema_metrics/`（ddl×8、query_results×7、validation_report）、`docs/data_sources/generated/mysql_schema_metrics/`（registry+doc）、`scripts/data_collection/08_schema_metrics.py`。
- **结论**：**通过**。实库独立复现全部关键统计；4 条非阻断备注留档（见下）。不进入第 09 项。

## 实际检查（摘要）

| # | 检查 | 结果 | 关键证据 |
|---|---|---|---|
| C1 | 派发收据与身份隔离 | ✓ | 原生收据 hub-10-mx6bgci5；审批会话≠采集会话 |
| C2 | 产物 hash 独立重算（Get-FileHash） | ✓ | 18 唯一路径中 17 个字节+SHA256 精确一致；唯一不匹配为 validation_report.json 陈旧自引用条目（备注 N2） |
| C3 | 只读事务独立连接实库 | ✓ | MySQL 8.0.40 / deep_search；快照 server_time 2026-12-03 00:07:42；凭据零暴露；全程仅 SELECT/SHOW |
| C4 | 表范围+精确 COUNT(*) | ✓ | 9 表=8 业务+demo_orders_backup(8 行,已排除)；8 表行数逐一相等；geolocation 0 表（源 CSV 在 big_data 确认存在） |
| C5 | DDL/列字典/约束全核 | ✓ | 8 表 SHOW CREATE TABLE 与交付 DDL 字节级一致；列字典一致；全库声明 FK=0（推断关系分列）；状态分布 8 种合计 99,441 |
| C6 | 7 条指标 SQL verbatim 重跑 | ✓ | M01 96,478 / M02 R$13,221,498.11 / M03 R$137.041586 / M04 23 月行 / M05 6,534·96,470·0.0677 / M06a 4.0864·99,224·98,673 / M06b 4.0864·98,673 —— 7/7 与保存结果精确一致 |
| C7 | 独立替代公式交叉验证 | ✓ | M02 EXISTS 半连接同值+运费分解自洽；M03 分子分母分解（96,478）；M04 合计对账 M02/M01 精确；M05 空日期=8、等日界 1,292；M06a 分布加权复算 4.0864；M06b 非窗口函数独立取代表同值（547 单多评价，扇出风险真实且已规避） |
| C8 | 口径纪律核对 | ✓ | BRL 不含运费；先聚合防扇出（items/reviews 复合 PK 经 information_schema 确认）；分母排除显式；自然日口径；两种评分粒度分列；Decimal 保精度 |
| C9 | 未实施声明一致性 | ✓ | 实库无 ods_/dwd_/dim_/dws_/ads_ 表；「Doris 待实施、Agent 未接入、文档化基线」三处如实；报告数值指向保存结果文件 |

## 非阻断备注（留档，供后续迭代）

1. **N1** registry 每条指标 `source_tables` 恒为 null（脚本 L296-297 子串判断死代码）；实际来源信息由 `source_tables_snapshot` 承载。
2. **N2** files_inventory 含 validation_report.json 上一轮陈旧自引用条目（84551319…/31835B ≠ 盘面 23903c13…/31833B），且 self_reference_note 与盘面不符；ddl×8+qr×7 各重复列一次（33 条目/18 唯一路径）。其余 17 文件 hash 全部独立复核成立。
3. **N3** item md §4「files_inventory 21 项」计数笔误（实为 33 条目/18 唯一路径）。
4. **N4** M03「无 items 订单不在分母」本轮为真空真（有明细 delivered=96,478=delivered 总数），属口径预留非错误。

以上均不影响来源/DDL/统计真实性，未构成阻断条件（政策：假数据/错误统计/不可核验关键证据/凭据泄露才阻断）。

## 通过绑定（hash 快照）

- validation_report.json 实际 `23903c13…d976b24`（31833B）· registry `93fb90ab…e323e`（14303B）· doc `8c386d15…0e9d4`（4899B）
- ddl×8 + query_results×7 与清单逐字节一致（完整 64 位 hash 见 validation_report.files_inventory）
- 文件再变时本结论不自动沿用。

## 边界（本轮未做）

- demo_orders_backup 逐行内容审计（排除即足；仅核实存在与 8 行计数）
- 08_schema_metrics.py 全量重建（避免审查覆写产物；以独立 hash 重算+SQL 重跑替代）
- MySQL server 配置/安全工程面审计（超出 review_policy 资料真实性范围）
- 「DS08 目录」不存在（派发指令提及）；实际产物目录均已核验
- 本库与上游 Kaggle 原始数据集逐行比对（不在本轮范围）

## 历史区（旧判定完整保留）

| 轮次 | 日期 | 判定 | 摘要 |
|---|---|---|---|
| review-1 | 2026-12-03 | **PASS** | 初审：9 项检查全过，4 条非阻断备注（N1-N4）；审查者 job hub-10-mx6bgci5。无更早历史（本轮为首轮审批）。 |
