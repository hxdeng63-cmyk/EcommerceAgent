# 数据源条目 08 — MySQL 临时验证 Schema 与核心指标文档（基线）

> 状态：`ready_for_review`（待独立审批，不自行标 approved）。核验日期：**2026-12-02/03（Asia/Shanghai）**。
> 所有数字为 scripts/data_collection/08_schema_metrics.py 只读 SQL 实测结果；用户已确认「先记录现有 MySQL 临时验证结果，标注 Doris 待实施」。

## 1. 实库与范围（只读验证）

- **server**：MySQL **8.0.40**；库 **deep_search**；server_time 2026-12-03 00:03:33（连接自 .env 凭据，未打印/未落盘）。
- **业务表 8 张**（实库实测行数 COUNT(*)，非 table_rows 估算）：olist_orders 99,441 / olist_order_items 112,650 / olist_order_payments 103,886 / olist_order_reviews 99,224 / olist_customers 99,441 / olist_products 32,951 / olist_sellers 3,095 / olist_category_translation 71。
- **临时/备份表（排除在业务口径外）**：demo_orders_backup。**geolocation 未建表**——如实记缺（源 CSV big_data 存在≠表已建）。
- **约束**：information_schema 实测全部 8 表 **无声明外键（fks=0）**——orders↔items 等业务关系为基于键名/数值的**推断关系**，与实际声明分列不混淆；逐列类型/null/default/key/字符集与 SHOW CREATE TABLE 已导出（data/derived/mysql_schema_metrics/ddl/×8 + validation_report.tables_detail）。

## 2. 核心指标注册表（7 条，全部只读 SQL 实测 + 独立对账）

| metric_id | 指标 | 实测值 | 对账 |
|---|---|---|---|
| M01_delivered_orders | 交付订单数（order_status='delivered'） | **96,478** | ✓（COUNT(*) vs COUNT(order_id)） |
| M02_revenue_items_delivered_brl | 商品金额（BRL 不含运费，items 先聚合再 join） | **R$ 13,221,498.11** | ✓（逐单聚合后求和） |
| M03_avg_ticket_delivered | 客单价（BRL 不含运费） | **R$ 137.04**（分母=有明细 delivered 订单） | — |
| M04_monthly_revenue_delivered | 月度销售（2016-09..2018-08，23 个月行） | 见 query_results/M04 | — |
| M05_delivery_late_rate_naturaldays | 配送超时率（自然日 DATE 比较） | **6,534/96,470 = 6.77%**（缺日期订单不计分母并单列 base） | ✓ |
| M06a_reviews_full_record | 全记录评分（评价行粒度，99,224 行） | **avg 4.0864**（98,673 个不同订单） | — |
| M06b_reviews_representative_per_order | 代表订单评分（订单粒度，98,673 单） | **avg 4.0864**（代表=每单取 review_answer_timestamp 最新，并列取 review_id 最大——确定性规则） | ✓（distinct orders 对账） |

口径纪律：默认 delivered；BRL、不含运费；金额先聚合 items 再 join（防扇出），付款/评价不扇出；缺失日期/无明细的计入排除与分母均已声明；两种评分粒度分列（本轮数据两者数值巧合一致，语义不同）；对账为**值包含检查**（标量 str 归一化，列名/类型可不同）。每条 SQL/结果/row_count/hash 存 query_results/*.json；源表行数快照+DDL hash 在注册表。

## 3. 边界（如实声明）

- **Doris ODS/DWD/DIM/DWS/ADS 设计目标未实施**（用户确认先记录 MySQL 临时验证；设计目标表名仅列于 generated 文档作参照，不冒充实库）。
- 本注册表为**本轮文档化基线**：不声称 Agent 已接入执行、不声称 Doris 语义层已部署。
- 实库无成本/库存/曝光点击/退款明细字段——相关指标不编造；payments 表存在但本轮核心指标未使用（后续可扩）。
- 全程只读：未导入/建删表/清备份；凭据零暴露。

## 4. 产物与复现

- data/derived/mysql_schema_metrics/：ddl/×8（SHOW CREATE TABLE 原文）、query_results/×7（SQL+columns+rows+row_count+hash+executed_at）、validation_report.json（files_inventory 21 项含 hash）。
- docs/data_sources/generated/mysql_schema_metrics/：metrics_registry.json（机器可读）+ metrics_doc.md（人读）。

```powershell
.\.venv\Scripts\python.exe scripts\data_collection\08_schema_metrics.py                 # 只读实测
.\.venv\Scripts\python.exe scripts\data_collection\08_schema_metrics.py --validate-only # 离线 hash 核对
```

## 5. 局限

1. 单库单次快照（server_time 在案）；行数/指标值随库变化，结论绑定本轮 hash。
2. M05 自然日口径忽略时分秒（已声明）；M03 分母不含无明细订单（已声明）。
3. M06a/M06b 本轮数值巧合一致（4.0864），不代表两口径恒等。
4. 未验证 demo_orders_backup 与业务表内容差异（排除即足，不读备份）。

## 6. 审批

- 执行代理：ds-pro/pro worker（本会话）。状态 `ready_for_review`，等待独立 pro 审批（收据 docs/data_sources/runtime/08_pro_review_dispatch.json）；不进入第 09 项。
