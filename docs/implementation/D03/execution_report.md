# D03 执行报告（round2）— D03-review-1 B-01 定点退修

> 状态：`ready_for_review`（停等同一独立审查者按新哈希复审；不自批、不进入 D04）。
> **B-01 修复**：customers_without_orders 改用同命名空间集合差（cust_ids − cust_in_orders）；全量重跑受影响产物，stats/keys/EDA/报告 json/md 同一轮生成；旧 99,441 假孤儿已从全部当前统计移除。

## B-01 验证（双向一致）

- `customers_without_orders = 0`；`orphan_orders_customer_missing = 0`；orders.customer_id distinct 99,441 = customers 行数 → 每客户恰一单，双向一致。

## N-01..N-05（一并修复）

| 项 | 修复 |
|---|---|
| N-01 | version 方法描述与实现逐字一致（sorted join、无尾分隔符） |
| N-02 | 翻译表 manifest 实测标注 bom_present=true / utf-8-sig |
| N-03 | customers/sellers zip 样例实际填入（01003…/01001…） |
| N-04 | 按状态观察期真实统计（delivered 96,478 max 2018-08-29；尾部 20 单全未送达——与截尾自洽） |
| N-05 | shipping_limit_date 超观察期 4 行（max 2020-04-09）——保留/标记/D04 裁决，不静默删除 |

## 产物（同一轮生成，指纹全重算）

manifests 三件 + eda_stats + keys_orphans_conflicts + EDA.md + er_diagram.md（hash 见 execution_report.deliverables）；dataset_version 保持 `b3fefce7bcb20ab2…`。

## 边界

源只读；geo 唯一输入与 DS02 key 结论保持；未开始 D04；未改全局文档。
