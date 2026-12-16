# M5 验收集冻结说明（evaluation/commerce/cases/）

状态：**正式对齐冻结（数据/源算/manifest 面）**——非独立审批、非 G5 通过、非端到端执行结果。root 依本批另行采用；最终 07 阶段独立 review 仍要复审。

## 1. 出处与前置

- 前置核验（本回合已完成）：`docs/implementation/runtime/m5_status.json` 的 `approved_stages` 确含 **M5-00**（status=pass、review=M5-00-review-3、verdict=pass、blocking=0）；门禁锚=execution_report `32e4cd4e…`、review `dbfdf0fe…`（实际文件复算一致，validate_cases.py E 组机械核对）。
- 出发点：上轮真实候选——`Temp/m5_acceptance_freeze/audit/`（audit.json/.md，按 E1–E8）与独立 CSV 源算 `oracle_m5/results/m5_source_oracles.json`（物流 18 case 与已批 M4 oracle 逐 case 深比对一致；23 自然月月度链纯源计算）。**候选与原草案字节全部保留不动**（validate E 组 10 锚机械核对）。

## 2. 冻结内容

| 文件 | 说明 |
|---|---|
| `development/cases.json` | 20 题开发输入（monthly 12 + logistics 8）；**无任何 expected**；仅路由/接口开发用；QueryPlan 期望形状按最终 00 契约 |
| `acceptance/cases.json` | 40 项：24 业务（12+12，逐例独立 numeric_refs）、8 澄清/超范围、8 故障/生命周期（语义断言冻结） |
| `oracle/m5_source_oracles.py` | 独立源算源码公开副本（纯 stdlib；与 Temp 工作副本同字节） |
| `oracle/results/m5_source_oracles.json` | 公开 oracle 结果冻结副本（**不可变**；源数据变更→重新计算→新版本文件+manifest 更新，不覆盖） |
| `oracle/validate_cases.py` | 机械检查器（总数/唯一ID/契约形状/numeric 可核/manifest SHA/原字节/门禁锚；exit 0=全过） |
| `manifest.json` | 绑定：9 CSV SHA、table_manifest、原件契约（v1/M4）、M4 已批 oracle、**最终 00 三契约+00 报告+00 review**、算法源码与公开结果、cases 文件自身。**不绑**动态 m5_status/HANDOFF/checklist/未来 pointer；无自指（manifest 不含自身 hash） |

## 3. 数值纪律（与原件一致）

- canonical：率=m/rated 高精度 Decimal ratio 字符串 + 展示 4dp（HALF_EVEN）；金额=Decimal（oracle 存未舍入）+展示 2dp；m10=ratio，不可比→NULL（原额保留）；百分点一律 ×100 显式标 pp。
- 展示容差仅最终单位舍入（金额≤0.005、4dp≤0.00005、pp≤0.005）；分子/分母/计数必须精确；**禁止放宽容差掩盖错误**。
- 分母严格分层：99441 全状态 / 96478 delivered_valid / 96470 M13 合格 / 98673 rated / late·on_time 子群；**96476=任意状态双日期（物流视图口径）与 96470=delivered 限定双日期分列，不互相冒充**。
- **2016-10 与 2018-08 = tail_coverage_unverified**（D03 basis：cohort purchase 日范围<月历天数）→ m10 NULL；2016-11 缺月无行。
- 代表评分=D04 批准排序（最新 answer 行，**非 MAX(score)**）；多品类桥去重（union=14139）；top 类只断言集合正确+金额降序，同额 tie 顺序无来源规则不作断言。
- expected 不随未来 DUT 输出调整；真实 23 月源 oracle 不得改成匹配被测结果。

## 4. 验收与故障纪律

- 逐例四维：intent_condition / sql_numbers / chart_numbers / citations_versions；不适用显式 N/A；24 分母不删失败、目标 ≥22/24；任一 succeeded 报告内容错误=硬阻断。
- 故障/生命周期只允许隔离 fixtures 与本轮自有 commerce 进程；不改真实 active pointer/旧 KB；不停 Doris/RAGFlow；F07/F08 操作与观测语义已冻结、不伪造实测。
- 错误码/endpoint 若 M5-05 未建：单列 `api_binding_pending`，root 依已批 05 追加 transport binding，不改问题/expected 事实；**不得提前称全 40 已执行/已通过**。

## 5. 标签与暴露史

`label_source=agent_assisted`、`human_confirmed=false`。**非全新盲测**：数值 oracle（M4 C01–C18）已在 M4 G4 crosscheck 公开；旧 M4 二十题（P1–P10 中/葡）为评论语义检索、ranked 相关集公开，仅作回归；本批无 ranked 相关集，评论引用正确性按实际候选与源 hash 审计，不按当前检索结果反标 relevant。

## 6. 边界

本目录只含数据/源算/manifest/检查器——无产品实现、无 import services/*。所有权边界：本目录 + `Temp/m5_acceptance_freeze/`；生产代码/旧文档/KB/配置/服务/reviews/根台账零改动。
