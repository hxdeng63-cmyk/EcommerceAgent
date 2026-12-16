# MC-01 执行报告（人读版）——剩余12指标口径与真实SQL基线

- 身份：session-5cb03aa6-a334-4544-8668-8f3db16b5a6b（lead，pro，yijing/glm-5.3）。actual_turn=7。
- 门：DV-04 root adoption（54329d3f… 复验一致，工件范围 pass）+ Flash corrected review-2（bd607fc1… 复验一致）；激活仍禁（RB-1/RB-2 保留）。
- **implemented_metric_coverage = 8/20 不变**——本轮是口径/SQL 设计工件，12 项不计为正式支持。

## 依据

原方案 §7.1–7.3 + 机器注册表 grain_conventions/cleaning_contract/chapter7_mapping + 已签候选（dv=514423…，manifest sha=bba39105…）。schema 实测（26 表 DESCRIBE 全列型）。

## 12 项口径（详见 JSON planned_metric_definitions）

| 项 | 草案 metric_id | 粒度/关键口径 | 主真实基线 | 关键边界（实测） |
|---|---|---|---|---|
| M03 | m03_goods_unit_sales_delivered | 明细行=件（Olist 无数量列，显式推导） | 全窗 110197 件；2017-06 3489 | 空窗→0；桥护栏 112650==112650 |
| M05 | m05_payment_value_sum | 支付行；delivered 主口径+全状态变体 | 15422461.77 / 16008872.12 | pay_rows 103886==fact 合计；fact↔明细 0 差 |
| M06 | m06_freight_amount_delivered | delivered+有效明细 | 2198275.64（fact==明细双算） | 空窗→NULL |
| M07 | m07_order_cancel_rate | canceled/全部（purchase 窗） | 2017-06：16/3245=0.4931% | 零分母→NULL（NULLIF） |
| M08 | m08_observed_distinct_customers | DISTINCT customer_unique_id | 全窗 93358；2017-06 3076 | **跨品类不可加：Σ95789>93358**（重叠 2431） |
| M09 | m09_observed_repeat_purchase_rate | 窗口内≥2 有效订单客户/有效客户 | 2017-06：58/3076=1.8856% | 空窗→0/0→NULL |
| M12 | m12_avg_delivery_duration | delivered+两时间有效 | 301.397h=12.5582 天（96470 单） | null 8 例排除、负时长 0；自然日列 12.4973 分列 |
| M14 | m14_ontime_delivery_rate | 与 M13 同分母（late_flag 同源） | 89936/96470=93.2269% | 互补恒等+排除集对值影响（0.9322691 vs …747） |
| M17 | m17_review_record_bad_rate | 评价行；**键=review_key**（review_id 有重复）；按提交日 | 2017-06：452/3440=13.1395% | 提交日 vs 下单日同月差 190 行 |
| M18 | m18_payment_type_value_share | 支付粒度（和=100%） | cc 78.464%/boleto 17.960%/voucher 2.224%/debit 1.351% | 订单级方式重叠 2246 单（>100% 可能，分列） |
| M19 | m19_complaint_theme_share | **数据建设缺口** | 无可执行 SQL | 无分类列（schema 实证）；800 索引条≠分类覆盖；不伪造金标 |
| M20 | m20_review_comment_coverage | 有正文留言/有效评价 | 全窗 40968/99224=41.292%；2017-06 41.512% | 空 58247/空白 9/仅标题 1729（不计分子，显式声明） |

维度白名单统一 month/category/seller/customer_state；金额 BRL decimal 不预舍入；窗口左闭右开；状态/去重/扇出/不可加逐项入定义。

## 已验证 SQL 与缺口

- **28 条真实执行**（11 主 + 17 负向/边界/护栏/探针；另 9 条前置不变量）——每条含 SQL 原文+SHA256+行集+耗时+时间戳（metrics_run/fixups/preprobe/m08_final）。
- 全部为真实数据只读查询，未写入任何受控 fixture 行（符合不写候选库）。
- **缺口 1 项：M19**（MC-01-BLOCK-1，工件范围内未闭合）。
- 不变量：item/freight/payment 三个 fact↔明细精确相等（0 差异）；M13 分母 96470/晚 6534 与已签 M13 证据一致。

## 分批实施清单（待审批+root 签收后另派）

A 交易（M03/05/06：注册表+月度聚合）→ B 状态客户（M07/08/09：不可加护栏）→ C 物流评价（M12/14/17/20：双单位/同分母/提交日）→ D 支付主题（M18 + M19 数据建设：分类来源决策→新事实表 DDL 需 root 批）。每批：基线值复算相等+回归不破坏+新增单测；纯追加无旧签名破坏。

## 边界合规

只读 SHOW/SELECT 显式限定库；零 DDL/DML；生产/active/GRANT/KB 零写；未跑 53/48/既有 8 基线（复用原 SHA）；未改任何已签代码/注册表；未开始 MC-02；他人变更零触碰。

清单实算核对后停写，交原 Flash 独立审。
