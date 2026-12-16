# commerce_metrics_v1 指标文档（自动生成）

> 由 `services/metrics_registry.py` 生成于 2026-12-03T16:53:09+08:00；
> 校验：PASS；registry_sha256=`2be0bb61734fbfb4…`；
> data_version（64 位）=`b3fefce7bcb20ab2ce120d69140747c887d34f5f157e73893627f46d6da12ff3`。
> 权威=技术文档/CommerceAgent_技术方案_V1.0.md §7.1/§7.2/§7.3；DS08 legacy_mysql_validation_v0 保留为历史（不覆写）。

## 指标清单

| 本命名空间 metric_id | spec_code | 名称 | 粒度 | 分子/分母 | 单位 | 精度 | 可加性 | source_tables |
|---|---|---|---|---|---|---|---|---|
| `m01_goods_revenue_delivered_brl` | ch7-M01 | 商品销售额 | 全局标量（对 month/category/seller/customer_state 可加） | SUM(price) / — | BRL | 存储未舍入；展示 2 位 | 可加 | olist_orders, olist_order_items |
| `m02_valid_delivered_orders` | ch7-M02 | 有效订单量 | 订单（distinct） | COUNT(order_id) / — | orders | 整数 | 可加 | olist_orders, olist_order_items |
| `m04_avg_order_value_delivered_brl` | ch7-M04 | 商品客单价（第7章 M04） | 全局标量（不可加） | SUM(price) / COUNT(order_id)（has_valid_items；=0→NULL） | BRL/订单 | 展示 2 位 | 不可加（全部（比率）…） | olist_orders, olist_order_items |
| `m01_monthly_goods_revenue_delivered_brl` | ch7-M01（月度聚合扩展） | 月度商品金额（M01 月度变体·扩展 ID，不占用其它第7章编码） | 月（purchase 自然月归属） | SUM(price) GROUP BY 月 / — | BRL | 存储未舍入；展示 2 位 | 可加 | olist_orders, olist_order_items |
| `m10_sales_mom_pct_goods_revenue` | ch7-M10 | 销售环比（第7章 M10） | 月对（相邻自然月） | 当月 − 上月 / 上月（=0→NULL） | 比值（×100=%） | 4 位小数 | 不可加（全部（比率）…） | olist_orders, olist_order_items |
| `m11_category_sales_contribution` | ch7-M11 | 品类销售贡献（含 UNKNOWN） | 月×类别（或全期） | SUM(price) per category（含 UNKNOWN） / SUM(price) 全平台 | ratio（×100=%） | 4 位小数 | 不可加（占比不可加；关联订单数跨类别不可求和（桥重叠）…） | olist_orders, olist_order_items, olist_products, olist_category_translation |
| `m13_delivery_late_rate_naturaldays` | ch7-M13 | 配送超时率（第7章 M13） | 订单（distinct，has_valid_items） | DATE(actual) > DATE(estimated) 订单数 / 有效配送订单数（两侧排除后） | ratio | 4 位小数；分子分母与排除分列报告 | 不可加（全部（比率）…） | olist_orders, olist_order_items |
| `m15_order_avg_representative_score` | ch7-M15 | 订单平均评分（一订单一代表评分·第7章 M15） | 订单（有 ≥1 评价行） | SUM(代表分) / COUNT(DISTINCT order_id) | 分（1..5） | 4 位小数 | 不可加（全部（均值）…） | olist_order_reviews |
| `x01_review_score_full_record_avg` | extension（非第7章编码） | 全评价记录均值（扩展项；非 M15/M16/M17） | 评价行（99,224 行） | SUM(review_score) / COUNT(*) 评价行 | 分 | 4 位小数 | 不可加（全部…） | olist_order_reviews |

## 第7章编码 ↔ 本命名空间映射（§7.1 M01–M20 全枚举；唯一事实源对齐面）

| 第7章编码 | 名称 | 本轮实现 |
|---|---|---|
| M01 | 商品销售额 | ✓ `m01_goods_revenue_delivered_brl` |
| M02 | 有效订单量 | ✓ `m02_valid_delivered_orders` |
| M03 | 商品销量（SUM(item_count) 明细行数） | 本轮未实现 |
| M04 | 商品客单价（M01/M02） | ✓ `m04_avg_order_value_delivered_brl` |
| M05 | 支付记录金额 | 本轮未实现 |
| M06 | 运费金额 | 本轮未实现 |
| M07 | 取消率 | 本轮未实现 |
| M08 | 观察期独立客户数 | 本轮未实现 |
| M09 | 观察期复购率 | 本轮未实现 |
| M10 | 销售环比 | ✓ `m10_sales_mom_pct_goods_revenue` |
| M11 | 品类销售贡献（含 UNKNOWN） | ✓ `m11_category_sales_contribution` |
| M12 | 平均配送时长 | 本轮未实现 |
| M13 | 配送超时率 | ✓ `m13_delivery_late_rate_naturaldays` |
| M14 | 准时送达率（1−M13） | 本轮未实现 |
| M15 | 订单平均评分（一单一代表） | ✓ `m15_order_avg_representative_score` |
| M16 | 订单差评率 | 本轮未实现 |
| M17 | 评价记录差评率（评价粒度·按提交日） | 本轮未实现 |
| M18 | 支付方式金额占比 | 本轮未实现 |
| M19 | 投诉主题占比 | 本轮未实现 |
| M20 | 评论覆盖率 | 本轮未实现 |

| 扩展 ID（非第7章编码） | 说明 |
|---|---|
| `m01_monthly_goods_revenue_delivered_brl` | ch7-M01（月度聚合扩展） |
| `x01_review_score_full_record_avg` | extension |

## legacy_mysql_validation_v0 ↔ 本命名空间（保留历史，编号错位显式映射）

| 本命名空间 metric_id | 旧 legacy | 同定义? | 说明 |
|---|---|---|---|
| 本命名空间 `m01_goods_revenue_delivered_brl` (ch7-M01) | M02_revenue_items_delivered_brl（legacy_mysql_validation_v0） | 同定义 | 数值应一致；旧编号 M01_delivered_orders 是订单数——编号错位显式映射，禁止按编号对齐 |
| 本命名空间 `m02_valid_delivered_orders` (ch7-M02) | M01_delivered_orders（96,478） | **不同口径** | 旧 M01 无 has_items 前提；当前样本两值巧合相同（96,478）——语义仍不同，禁止互充 |
| 本命名空间 `m04_avg_order_value_delivered_brl` (ch7-M04) | M03_avg_ticket_delivered（R$137.04，legacy_mysql_validation_v0） | 同定义 | 定义一致（旧分母同为有明细 delivered）——数值一致且第7章编码 M04 ≠ 旧编号 M03，禁止按编号对齐 |
| 本命名空间 `m01_monthly_goods_revenue_delivered_brl` (ch7-M01（月度聚合扩展）) | M04_monthly_revenue_delivered（legacy_mysql_validation_v0，23 个月行） | 同定义 | 同口径；月键集合按 D03 覆盖核校 |
| 本命名空间 `m13_delivery_late_rate_naturaldays` (ch7-M13) | M05_delivery_late_rate_naturaldays（6,534/96,470=6.77%，legacy v0） | **不同口径** | 旧 M05 仅两日期非空（无 has_items、无 time_anomaly 排除）；DS10 口径再限有代表评分更窄——三者互不冒充；差异定量见差异报告（可为非 0） |
| 本命名空间 `m15_order_avg_representative_score` (ch7-M15) | M06b_reviews_representative_per_order（4.0864，legacy v0；DS08 排序=answer DESC→review_id DESC，review_id 重复 789 值非全序） | **不同口径** | 粒度同为订单代表，排序规则不同——两规则受影响订单数与均值差见 difference_report（当前样本 diff=0 为数值巧合，机制差异保留） |
| 本命名空间 `x01_review_score_full_record_avg` (extension（非第7章编码）) | M06a_reviews_full_record（4.0864，legacy v0） | 同定义 | 扩展 ID：第7章无全记录均值编码——显式声明不得占用 M15（订单代表）/M16（订单差评率）/M17（评价差评率） |

## 清洗契约摘要

- shipping_limit_date 两谓词显式：日期截断差（234）/时间戳级差（239，D03 基线口径）——并存各定量；30 天仅诊断，不参与经营过滤；M13 用实际/预计送达自然日。
- 产品尺寸缺失保留 NULL+质量标志；UNKNOWN 仅含空品类，未译 2 类保留葡语原名+未翻译标志（不并入 UNKNOWN、不虚构译名；D07 展示原名）。
- 代表评分排序：answer 非空优先→answer DESC→review_key DESC（NULL 显式最后；全序确定性；源实测 answer NULL=0）。
- 禁止编造成本/库存/曝光/退款指标。
