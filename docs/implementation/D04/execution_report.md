# D04 执行报告（round5）— D04-review-4（B-06）纯报告订正

> 状态：`ready_for_review`（停等同一独立 flash 纯文档增量复核；不自批、不进入 D05）。
> **round4 = 放行前契约补正（非新增业务主题）**：M10 引入版本化月份覆盖/履约 cohort 状态与保守可比策略（policy-v2-conservative-tail）；2018-08=tail_coverage_unverified（delivered 最大下单日 29<31）→ 正式 M10=NULL、原额 838,576.64 保留；2018-06/07=full_in_sample 可比观察月对（≠企业全量）；≥30 仅为样本量条件；『每日有订单』不当作完整证明；月状态工件 monthly_coverage_status.json 供 D05/D06/D07 消费。两侧（MySQL/源）逐行一致、07/06 环比不回归、2016 门禁不回归。
> round3 = 仅 B-05 文档/注册表订正（root 选 b）：UNKNOWN 只含空品类；未译 2 类（pc_gamer/portateis_cozinha_e_preparadores_de_alimentos）保留葡语原名+未翻译标志（不并入、不虚构译名）；**M11 SQL/实测 results/源计算字节不变**（hash 前后一致，复用已批功能证据）；归集差异定量：74 类/UNKNOWN=170,726.63 ↔ 73 类/175,967.21（Δ5,240.58 BRL=0.0397% M01，仅类别归集、不影响 M01 总额）。
> 权威订正：**技术文档/CommerceAgent_技术方案_V1.0.md §7.1（M01–M20）/§7.2/§7.3**（B-04 修：round1 误指任务方案文件）。

## B-01..B-04 闭环

| 阻断 | 修复 |
|---|---|
| B-01 两谓词 | MySQL 实测并列：**日期截断差=234** / **时间戳级（sld>purchase+INTERVAL 30 DAY）=239（=D03 基线，精确复现）**，行级差 5；『239 不可复现』删除；主口径 234 标注谓词边界差异；证据键=cleaning_diagnostics.json.shipping_lag（真实存在） |
| B-02 悬空引用 | cleaning_contract.evidence_ref 改指真实键；数字口径同步 |
| B-03 缺第7章映射 | `v1_0_chapter7_mapping`：**M01–M20 全枚举**（implemented 7：M01/M02/M04/M10/M11/M13/M15；其余 not_implemented 显式）；冲突 id 语义化（m04_avg_order_value=ch7 M04、m10_sales_mom=ch7 M10）；x01=扩展项（非 M17）；月度=ch7-M01 月度扩展 ID；生成文档两列区分 |
| B-04 authority | 原件 §7.1+§7.2/§7.3（逐条编码采用声明） |

## root 契约疑点落实

- **编号**：metric_id 语义化+spec_code=ch7-X；DS08 旧编号仅存 legacy_mapping（7/7 历史保留）。
- **M10（唯一当前结论·policy-v2）**：可比链=**2017-02..2018-07（18 个月）**（D07 择两月）；**2018-08 已排除**（cur_tail_coverage_unverified、M10=NULL、原额 838,576.64 保留）；2017-01 不可比。当前结果指针：m10_policy_v2_results.json / monthly_coverage_status.json / v1_source_m10.json；历史文件 v1_mysql_results/v1_source_independent 的 M10 行已标 superseded 元数据。
- **M13 严格版**：三类排除计数（missing 8 / time_anomaly 0 / unparsable 0）+分母 96,470+分子 6,534；两侧同规则对账 ✓；旧 M05 差异分列（可非 0）。
- **有效明细**：行存在+price>0+键可关联；隔离计数（当前源全 0 实测证明）；可加性按维度（distinct 跨品类/商家桥不可相加）。
- **M11 首批（D07 批准）**：含 UNKNOWN；**类别金额和=总金额（按分实证）**；Δshare 确定公式（零变化显式 0.000000；缺月 NULL）；SQL+源双交付。归集差额 5,240.58 BRL ≈ **0.0396%**（Decimal 精算）。归集差额 5,240.58 BRL ≈ **0.0396%**（Decimal 精算）。归集差额 5,240.58 BRL ≈ **0.0396%**（Decimal 精算）。归集差额 5,240.58 BRL ≈ **0.0396%**（Decimal 精算）。
- **N 项**：N-01 775/delivered=0 分列；N-03 source_artifacts 登 DS02 映射（非表依赖）；N-05/06 64 位版本+算法原文引用；N-07 门禁+测试 20/20；N-08 命令字面+认证占位；N-09 answer NULL 源=0（防御/实测分列）。
- **N-02**：不改 DS02/D03；原始逻辑行索引复核留档（ordinal/key 唯一 99,224；764×2+25×3=814 额外行；review_id 作键压扁至 98,410）——与 root 审计一致。

## 对账（同版本）

MySQL（deep_search 只读）↔ 源独立计算：**全 true**（按注册精度归一）；legacy 控制 7/7 值语义匹配；旧快照未覆写；M11 SQL/结果字节不变（round3 零功能改动）。

## 边界

G1 待审批后 root 宣告；未开始 D05；ch7 未实现编码显式清单（不冒充）；reviews/全局文档未动；凭据零打印零落盘。


## round3 附记（2026-12-03T16:40:58+08:00）

- N-10 正确运行命令：`python -X utf8 tests/metrics/test_metrics_v1.py`（20 项已在 UTF-8 独立通过）。
- coverage_statement 数量笔误 8→9 已修。


## round4 附记（2026-12-03T16:55:13+08:00）

- M10 SQL v1.2（两层 CTE+coverage 状态）+ 源侧同规则：对账 rows_equal/side_by_side 全 true；回归断言 7/7（08 保留+NULL、07/06 可比、2016 门禁）。
- 初版 cohort 域错配（签收日）已订正为下单月域（与月归属一致），留痕。
