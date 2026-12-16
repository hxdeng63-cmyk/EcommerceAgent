# M4 独立源预计算 brief（M16/物流关联 expected）

- 性质：**独立原始 CSV 预计算**（纯 stdlib），为后续 M16/物流对照提供 expected；**非 Doris/M4 链路通过、非人工标注、非审批**；未经 root 冻结不当作已审批新指标。所有权目录：`Temp/codex-collection-workflow/M4_independent_oracles/`。
- 锚点：V1 §7 编码表 M16（L752）=「代表评分≤2订单数 / 有效评分订单数」（与全评价行差评率区分）；V1 §11.5（L1289-1319）cohort 形状（delivered+三日期有效+delivered>=purchase；DATE(actual)>DATE(estimated) 分 late/on_time；单类桥内订单唯一、多类集合去重；n<30 仅探索；不宣称因果）。代表评分排序=D04 批准规则（NULL-last→answer DESC→review_key DESC；独立实现用 0 基序号 DESC 等价）。
- 实际运行：`python -X utf8 source_oracles.py`（finished 2026-12-04T09:4x+08:00）；9 源 manifest 全 match；**交叉校验通过**：M13 独立 6534/96470（rate 0.0677）✓、M15 98,673=4.0864 ✓、x01 99,224 行 ✓。

## 人群（definitions，全量原始计数）
- all_orders=99,441；rated=98,673；unrated=768；**全局 M16：bad(1-2)=14,494，rate=14494/98673（高精度串入 JSON）**。
- delivered_valid=96,478（rated 95,832 / unrated 646 / bad 12,273，rate≈0.128068）。
- M13 合格=96,470：**late 6,534（rated 6,381 / bad 3,983 / rate≈0.624197 / avg 2.2705）vs on_time 89,936（rated 89,443 / bad 8,289 / rate≈0.092674 / avg 4.2904）**——观察差异，不给因果推断；排除 missing_actual=8 / missing_estimated=0 / 其他时间异常=0。

## 18 个 case（键集合见 oracles.json `cases`，每 case 含原始计数）
- `C01` 全局 M16；`C02` delivered_valid 全局；`C03` M13 合格 late/on_time 双组（双方 rated 均 ≥30）。
- `C04_*` 月度真实 cohort：2018-06（6099/rated 6075/bad 607，late_rated 71 vs on_time_rated 6001）、2018-07（6159/6121/592，200 vs 5918）、2017-11（7289/7238/1199，887 vs 6350）——三者 late/on_time 双方 rated 均 ≥30（M4 可真实例）；2016-09（n=1，rated=1，bad=1——低 n 真实边界，both≥30=false）；2016-10（265/262，late_eligible=2）；2016-12（n=1）。
- `C05` **2016-11 真实零 delivered 月**（全零+rate=None，不虚构）。
- `C06` customer_state=SP（40,501/rated 40,273/bad 4,304，late_rated 1786 vs on_time_rated 38480，both≥30）。
- `C07` 类别 cohort：watches_gifts（5,495/rated 5,454，late_rated 395 vs on_time_rated 5,057，both≥30）、health_beauty（8,647/rated 8,601，633 vs 7,968，both≥30）。
- `C08` 多类集合去重演示：watches 5,495 + health 8,647 − 交集 3 = **并集去重 14,139**（一致）。
- `C09` §11.5 窗口例：watches_gifts 2018-06-01≤purchase<2018-09-01 → 1,338 单（late_rated 45 vs on_time_rated 1,283，both≥30）。
- `C10` 低评分月真实清单（2016-09/2016-12 rated=1）——不虚构。
- `C11/C12` 独立 vs D04 批准交叉校验（M13、M15/x01）。

## 边界
- 精度：比率先给 Decimal 高精度字符串（如 late 0.6241968…），4dp 仅便利列；**最终归一待 M4 契约冻结**。
- 未连 Doris、未导入 M4 服务/模板、未用生产者结果造 expected、未改任何项目文件；仅供 root 交主 pro 后续实库对照，最终另派独立 flash。
- 完整定义/键集合/hash（9 源+registry/v1/coverage/m10v2/review_key map/V1 文档）见 `oracles.json`。
