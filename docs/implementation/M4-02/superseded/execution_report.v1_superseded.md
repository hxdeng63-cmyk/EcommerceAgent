# M4-02 执行报告 — 口径契约与受控读视图（v1）

> 生成：2026-12-04T10:29:47+08:00｜`ready_for_review=true`（待 root 派独立 fresh flash；未自批）
> 前置：M4-01-review-2 pass；安全 hold 已按 release marker 释放（旧 hold 文件字节保留不判 active）。仍仅 M4-02。

## 交付与安装

- M4 契约：`config/metrics/commerce_metrics_m4_v1.json`（引用 base sha `e869e9d5…` 零改动；冻结 M16/M13 继承/EXISTS 去重/低 n 标记/非因果）
- M4 只读投影（app=commerce_m4_app，仅 3 视图 SELECT_PRIV；基表/候选库/DDL/DML/管理全拒）：
  - `m4_v_order_scope`（D04 代表评分重算 + M13 合格/late_group + 州/月 + MAX 口径诊断列）
  - `m4_v_category_member`（(order,category) 去重；bridge 基表不授权）
  - `m4_v_review_evidence`（review_key 取证；不暴露 D6 原文；index/text NOT READY=0）
- operator 写元数据表（空，03 加载）：`m4_review_index_map` / `m4_review_sanitized_text`；M4 index_version=`m4-index-not-loaded`（独立字段，不冒充 D6 DV）
- 注册表：knowledge/generated/m4/{m4_schema,m4_metrics}_registry.json（v1；绑定 active pointer 与契约/base hash）

## 关键发现：D6 事实列 rep_review_score=MAX(review_score)（L630）≠ D04 代表规则

- MAX 口径：bad 14437 / avg 4.0889；D04 口径（M4 视图重算）：bad **14494** / avg **4.0864**（与独立源预计算一致）。M16 用 D04 口径；MAX 列改名 `rep_review_score_dwd_max` 仅诊断；D6 修正属后续轮次（root 统筹）。

## Oracle 对照（18/18 ok；expected 未进模板）

- 结果：[m4_oracle_crosscheck.json](m4_oracle_crosscheck.json)（sha `9b53706c7b629c8b…`）｜上游三件 SHA 保留（session-86 turn9 closed，非本阶段审批者）
- headline：M13 6534/96470（0.0677）｜M15 98673/4.0864｜M16 全局 14494/98673｜C08 并集去重 14139｜C05 真实零月｜C10 低 n 月如实｜late/on_time 全组+rated/unrated 分列
- 精度归一：oracle 高精度串=Decimal 默认 28 位有效数字除法语义（已对齐）；原始计数全等优先

## 探针与治理（16/16 全 match）

- M4 账户：3 视图 SELECT 通；基表/bridge/D7 端点/DDL/DML 全拒；commerce_app 访问 m4 视图被拒（原权不扩大）
- 原 D7 六端点经 commerce_app 逐一 SELECT 仍通（原权完好）
- information_schema=Doris 权限过滤虚拟视图：恰 33 列=3 个 m4 视图自身元数据，无基表元数据外泄
- 错版/closedgate/base 漂移/视图集不符：tests/m4 离线 fail-closed 实证（真实 gate 零改动）；21/21 离线回归 OK

## 保护：64 项指纹复检 mismatch=0 / missing=0 → all_ok=True（[protection_verification.json](protection_verification.json)）

## 边界（未执行/不冒称）

- G4 未放行：不输出带评论证据的综合结论；m4_v_review_evidence text/index 本阶段 NOT READY（空表，03 才加载小样），不靠空值冒称索引完成
- 未改 base commerce_metrics_v1.json（D6/D7 绑定其 hash）；未重跑 D6 ETL/重载 activeB/改 release pointer/gate
- 未扩大原 commerce_app 权限；未改原 5/6 视图与 23 基表；原 MySQL/旧 KB 零触碰
- metadata_condition inconclusive 与 reranker 未配置的现状不冒称成功（本阶段亦未使用）
- D6 事实列 rep_review_score 的 MAX 口径偏差仅记录，修正属后续轮次（root 统筹），本阶段经 M4 视图按 D04 规则重算
- 统计全量=Doris 受控 SQL；检索小样覆盖率（M4-01 18 case）另列，不与全量统计混算
- 不自审；不开始 M4-03+；不写 reviews/global HANDOFF/catalog

---

机器可读权威：[execution_report.json](execution_report.json)（本 MD 由其机械渲染；生成器 Temp/m4_02_gen_report.py，hash 见 JSON）。
