# ADR-001：D05 commerce_dw staging 与版本发布方案

- 状态：Accepted（D05 阶段；root 衔接要求：稳定视图、物理版本与指针切换提前固化，全量发布留 D06）
- 日期：2026-12-03

## 背景

D07 品类贡献与后续 Agent 查询需要批准的 ADS/DWS 查询入口，避免直接读 DWD；小样阶段数据随每轮验证更新，需要物理表可重建、逻辑入口稳定。

## 决策

1. **命名空间**：库 `commerce_dw`（D02 锁定 Doris fe/be-4.1.5；单 BE `replication_num=1`——开发配置，非生产承诺）。
2. **分层**：`ods_*`（9 张源像，Duplicate Key 全行保留）→ `dwd_fact_order`（订单粒度预聚合 items/payments/reviews）+ `v_order_logistics`（物流视图）→ 维度 6 张 + 桥 2 张 → `dws_sales_monthly_v1` / `dws_logistics_monthly_v1`（物理，保留未舍入金额/计数/比率分子分母，§7.3）→ 稳定逻辑视图 `dws_sales_monthly` / `dws_logistics_monthly` → ADS 视图 `ads_v_category_ranking` / `ads_v_sales_overview`。
3. **版本发布**：物理表带 `_v1` 后缀；稳定视图 `CREATE OR REPLACE VIEW` 指向当前物理版本；发布=D06 全量装载新 `_v2` 表→校验→视图指针切换；回滚=视图指回旧表。**本阶段不发布全量**。
4. **模型选择（锁定版本实测）**：ODS 全部 Duplicate Key——源重复（geolocation 274 重复组/样本、reviews review_id 重复 789 组全量）必须全行保留、不被 Unique Key 静默合并；staging 查重/冲突用查询暴露（见 d05_model_results.verify.staging_dup_not_silently_merged）。粒度 1 FE+1 BE 单分桶哈希 3 桶实测可运行。
5. **指针纪律**：每阶段只有一个 current_results 权威（d05_model_results.json）；旧结果如保留一律显式 superseded。

## 后果

- 下游（D06/D07）只允许读 ADS/DWS 稳定视图或经批准的物理版本；读 DWD 需在阶段文档声明理由。
- 全量装载、分桶/副本生产参数调整 = D06 范围。
