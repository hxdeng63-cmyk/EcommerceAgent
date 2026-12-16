# 数据源条目 10 — 真实业务分析案例库（3 案例，验证 SQL 结果）

> 状态：`ready_for_review`（待独立审批，不自行标 approved；十项采集清单的最后一项，整体完成与否以本轮及全部 reviews JSON 为准）。核验日期：**2026-12-03（Asia/Shanghai）**。

## 1. 案例与执行面（全部只读）

| 案例 | 主题 | 引擎 | 对账 |
|---|---|---|---|
| case1 | 月度经营与分期对比 | **MySQL 8.0.40 只读**（08 已验证业务表） | ✓ 逐单聚合后求和 vs 直接求和 |
| case2 | 物流履约×评价（观察性） | MySQL 只读 | ✓ 按月分母合计=同人群总数 |
| case3 | 营销漏斗覆盖与卖家关联 | **本地 sqlite 3.41.2 只读内存**（输入=DS-01 已批 CSV，hash 在案）+ MySQL 卖家存在性核对（分块 IN 只读） | ✓ 各 origin MQL 合计=总量 |

每案例：SQL 文件（data/derived/verified_analysis_cases/sql/）+ 结构化结果（columns/rows/executed_at/engine/sha256，results/×3）+ 中文报告（docs/analysis_cases/×3）。**未在 Doris 执行；未写库；凭据零暴露**。

## 2. 核心结果（数字逐项可追溯 results 文件）

- **案例1 分期对比**：2017-01..08 vs 2018-01..08 同月对齐 → delivered 商品金额（BRL 不含运费）**2,993,456.13 → 7,218,125.12 BRL（+141.1%）**，8 个同月逐月明细在 results。
- **案例2 观察性窗口**（04 项罢工为背景，**非因果**）：2018-04 迟到 297/6,752（评分 迟 2.232 vs 准 4.297）；2018-05 迟到 437/6,722（2.757 vs 4.339）；2018-06 迟到 71/6,072（2.310 vs 4.331）。代表评分规则确定性（每 order_id 取 review_answer_timestamp 最新，并列 review_id 最大）；迟到/准时评分差为监控指标；**时间/地域/品类/订单结构差异未控制，不推因果、不推定 Olist 损失=行业损失**。
- **案例3 漏斗纪律**：MQL 8,000（官方声明抽样）→ declared deals 842 → MySQL 在册卖家 **380（45.1%）**（与 DS-01 已证 matched380 一致）；按 origin 细分转化 11 行；分母不混：**只有 matched 卖家可关联订单**。

## 3. 边界（如实声明）

- 无成本/曝光/退款字段 → 不做利润/ROI/退款率；政府投诉数据无共同 order_id → 不当 Olist 售后工单；现代帮助/当前法规与 2018 历史证据分开（各前项已分列）。
- **十项采集通过 ≠ Doris/Agent 整体上线或 V1.0 里程碑验收**（registry.service_boundary 与卡片 scope 已声明）。
- 08 非阻断备注衔接：10 新清单去重并排除自身 hash；不复制 08 旧清单。

## 4. 产物与复现

- data/derived/verified_analysis_cases/：sql×3、results×3、validation_report.json（files_inventory 去重、排除自引用）。
- docs/analysis_cases/×3（人读报告）；knowledge/staging/reports/verified_analysis_cases/（cases_registry.json + 证据卡×4，Reports_KB/Analysis_KB 待接入标清）。

```powershell
.\.venv\Scripts\python.exe scripts\data_collection\10_analysis_cases.py                 # 只读执行三案例
.\.venv\Scripts\python.exe scripts\data_collection\10_analysis_cases.py --validate-only # 离线 hash 核对
```

## 5. 局限

1. 单库快照（server_time 在 results 执行时刻）；结论绑定本轮 hash。
2. 案例2 分母=delivered 且双日期非空且有代表评分（口径声明）；自然日比较忽略时分秒。
3. 案例3 为存在性计数（卖家在册），订单关联深度分析需另行只读查询；MQL 为抽样非全量。

## 6. 审批

- 执行代理：ds-pro/pro worker（本会话）。状态 `ready_for_review`，等待独立 pro 审批（收据 docs/data_sources/runtime/10_pro_review_dispatch.json）；**不自批整个清单完成**。
