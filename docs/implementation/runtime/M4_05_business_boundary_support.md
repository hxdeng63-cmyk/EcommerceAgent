# M4-05 受控业务边界输入建议（独立预计算；输入建议非执行/审批结果）

> 独立辅助者只读产出，2026-12-04T14:00:25Z（系统 UTC 实读）。依据实读：冻结 `M4_independent_oracles/oracles.json`（C01..C09，字段名逐条照抄）、`brief.md`、当前 `services/m4_query_filters.py`（EvidenceFilterSpec/candidate_counts_sql）。silver 标签与 expected 零改动；未运行真实 SQL/检索/外部服务。

## 候选生成（独立纯文件，算法与 hash）
候选 = `review_key_map.jsonl` 逐行 match：月/州取 `order_metadata` 实际源字段；**categories=EXISTS 语义**（订单 categories 集合与过滤列表交集非空即入选，订单级不展开品类对）；无 band/logistics 过滤（8 例均未用）；键排序后 `sha256(逗号拼接)`。未导入被测 SQL/检索实现、零 DB。脚本 `Temp/m4_05_business_boundary_support/gen_boundary_candidates.py`（sha `bf133211…`），输出 `boundary_candidates.json`（sha `871da396…`，含输入源动态 SHA）。
**边界声明**：语料内候选=已索引（index_pointer seq=2 expected 800/800/800）；**800 之外的全量候选计数待 SQL 验证**（`m4_query_filters.candidate_counts_sql` 三路 total/nonempty_text/indexed 分列）。

## 8 个边界输入 ↔ 已冻 oracle

| id | filter | 语料内候选 | oracle id | 关键 expected（实读值） |
|---|---|---|---|---|
| B1 全局 | {} | 800（7058518f） | C01+C02 | C01：99441/98673/768/14494 + 高精度率；C02：96478 系+late 6534/on_time 89936 拆分 |
| B2 2018-06 | purchase_ym=[2018-06] | 51（858c7cce） | C04_month_2018-06 | 6099/6075/607；late_rated 71 vs on_time_rated 6001；both≥30=true |
| B3 2018-07 | purchase_ym=[2018-07] | 46（7d2cec18） | C04_month_2018-07 | 6159/6121/592；200 vs 5918；both=true |
| B4 SP | customer_state=[SP] | 320（39555bf7） | C06_state_SP_delivered_valid | 40501/40273/4304；1786 vs 38480；**语料 320 与 selection_stats SP=320 独立吻合** |
| B5 双品类 EXISTS | categories=[watches_gifts,health_beauty] | 117（b5620219） | C07×2+C08 | 并集去重 **14139**=5495+8647−3（dedup_consistent=true）；C07 两单类形状同 C04 |
| B6 2016-11 真零月 | purchase_ym=[2016-11] | **0** | C05_month_2016_11_real_zero | 全零+rate=null（真实零 delivered 月，不虚构）；语料 0 键与全量一致 |
| B7 2016-09 低 n | purchase_ym=[2016-09] | **0** | C04_month_2016-09 | 全量 1 单/1 rated/bad=1/率"1"；**both_sides_rated_ge30=false → exploratory 必须**；语料未抽中 → 索引候选 0，全量待 SQL |
| B8 2016-12 低 n | purchase_ym=[2016-12] | **0** | C04_month_2016-12 | 全量 1 单/1 rated/bad=0/率"0"；both=false → exploratory；同 B7 待 SQL |

**无独立 expected（不伪造）**：月×品类交集、SP×月、band/logistics 与月/州/品类叠加的订单 cohort——18 冻结 oracle 无这些维度组合；band/logistics 本就仅 evidence 面（m4_query_filters），订单侧无预期属正常，报告不得自造。

## 边界
输入建议非执行/审批结果；候选键集为纯文件预计算，最终以受控 SQL 对照冻结 oracle 为准；silver 20 个中葡标签未读改、未新增/运行任何相关性评分；root 必要时交正式执行者/flash 裁用。
