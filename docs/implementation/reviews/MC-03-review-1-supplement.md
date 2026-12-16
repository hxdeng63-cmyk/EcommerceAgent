# MC-03 首审补证（MC-03-review-1-supplement）

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`（CLOSED21 保留），本轮实际回合 **22**
- 作者会话：`session-5cb03aa6-a334-4544-8668-8f3db16b5a6b`，CLOSED **12**（未变）
- 原首审：`docs/implementation/reviews/MC-03-review-1.json`
  SHA256 `d5f717ef5e9e62d2b38692dca76422d48f10ed3465b7d15f869f5e1eba3474b4`——**pass 原件与全部旧 review1 目录原字节保留**
- root hold：`docs/implementation/runtime/MC-03_root_adoption_scope_hold.json`
  SHA256 `40fcff13406fc805dccdc3631d901d44348cd9424020c6c6e682949df8d3e611`（E1–E5）
- 报告 `1467f352…2ce6` / 停写清单 `c2919fa8…aaf2` 绑定不变
- **判定：pass（supersedes_evidence_narrative_only=true；限定当前已批准固定 DV 514423…63f0 范围）**。`production_metric_coverage=8/20`、`integration_pending=true`、`activation_approved=false` 不变。root 完整签收前不推进 MC-04。

## 0. 如实更正（不编造找回）

actual21 独立脚本的 local `calls` 列表**从未赋给 out.calls**——结果 JSON 中 `calls=[]`，承诺的原始返回/SQL/完整 DV/provenance 未持久化。首审 21 个 boolean 检查真实存在但属有界证据。本轮不宣称找回，只新写脚本补受影响证据。

## 一、E1+E5：缺失原始返回补齐

- **June 三项 API 完整返回 + M07 full 一次真实查询**（4 份即时落盘）：每份含 rows、窗口绑定 start/end、unit、完整 provenance（physical_db=`commerce_dw_cand_g514423729791`、data_version=`514423…63f0` 全量、catalog/manifest/upstream SHA）——`provenance_complete_match` 全 true。
- **A14 重编译持久化（无 DB）**：14 条逐条 SQL 原文/双 SHA/params/窗口/full DV，`byte_identical_v1_v2` 全 true；不再重查 A 真实 smoke（沿用 actual21 已核 3,489）。
- 证据：[supplement_evidence.json](Temp/mc_review/MC-03/supplement1/supplement_evidence.json)（脚本 `bb99c946…`/结果 `ba8ef205…`）

## 二、E3：M09 月内语义真实对照（含跨月反例）

- 跨月窗口 **2017-06-15 ~ 2017-07-20**：实际 month 结果 June **25/1493**、July **33/2363** 与自有独立 SQL（同 window∩每月独立 ≥2 语义）逐月分子/分母**完全一致**。
- **6 个恰 2 单跨 2017-06/2017-07 两月的真实客户**（仅匿名 MD5 hash+聚合计数）：每月各仅 1 单 → 不进任何单月分子——**实证『跨月多单≠每月复购』**（窗内累计语义会误计）。
- 首版对照 SQL 曾误用窗内累计语义，已修正为合同语义后逐月相符（修正过程与两版 SQL 在档）。
- 证据：[E3_month_attribution.json](Temp/mc_review/MC-03/supplement1/E3_month_attribution.json)（脚本 `b1fd59e2…`/结果 `b53bdc65…`）

## 三、E2：计数更正

actual21 结果实有 **21 个 boolean checks**、negative 实为 **5 个请求 + factory_calls_during_negatives=0**（非第 6 个负向请求）——按实更正，扩展负向逐项真实列数，不给不存在的测试计 pass。

## 四、E4：NULL 语义更正（限定范围 pass，不隐去）

- **内存 fixture 论证**（非真实数据，未写库）：客户键 (u-1,1单)(u-2,2单)(**NULL,3单**)——M09 式 `GROUP BY cuid` 的 NULL 组被 `COUNT(*)` 计 1 且 3≥2 **泄入分子**（分母 3 vs M08 式 2）——两口径**非任意数据等价**，不能声称现有 SQL 天然忽略 NULL。
- 当前固定 DV 实测空/NULL 键=0 → 当前值不受影响；**本 pass 限定当前已批准固定 DV 范围**；未来数据版本出现空/NULL 键时，激活/数据建设前必须先隔离空键（`WHERE c.customer_unique_id IS NOT NULL`）或做口径决策——列为强制闭合前提。

## 五、root findings 覆盖对照

E1=S1、E2=S4、E3=S2、E4=S5、E5=S3+M07 full（S1）——全部闭合，无『后续再做』替代。

## 局限

- verdict=pass 限定当前固定 DV；未来数据版本 M09 NULL 键前提是激活前强制闭合项。
- 不重放 actual21 已过检查/A28 单测/既有数值（SHA 引用）；只读限定候选库；反例仅匿名 hash+聚合计数；无凭据/PII。
- 写入仅 `docs/implementation/reviews/MC-03-review-1-supplement.{json,md}` 与 `Temp/mc_review/MC-03/supplement1/**`；旧 review1 目录与全部历史工件原字节保持。

**verdict=pass（supplement，限定固定 DV），STOP WRITING，CLOSED** —— 同一 Flash 不换人；root 完整签收前不推进 MC-04。
