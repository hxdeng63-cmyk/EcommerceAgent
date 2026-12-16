# M6-B2 实施合同（analysis_surface_v1 / analysis_rules_v1）

- producer_session `session-c77b0dfa-e892-458b-9dc0-ae5e717486b6` actual_turn 3；implemented true；self_approved false；stopped_writing true。B1 五工具行为不变；B1 专属模板断言按 R5 限定到 B1 五模板（未删弱）。

## 共享
- 连接 `commerce_metric_entry.readonly_factory()`（f92；零回退）；守卫先于执行，对象 = B1 四对象 + m4_v_order_scope + dwd_fact_payment + dwd_fact_review ⊆ f92 十对象；不扩 dim_category/dim_seller/geo。
- 观察截止 `order_delivered_customer_date < as_of 00:00:00`（真实 TIMESTAMP 半开）；as_of 是观察时间，与 DV 分开；late 的自然日 DATE 比较只用于分组，不作截止。

## logistics_compare
- §11.5：已签视图 late_group（m13_eligible 日期有效性规则）× D04 代表评分（rep_review_score_d04，非 MAX 口径）；每组全组订单数 + rated/unrated 分列；Wilson 95% 单组区间；差值 pp；任一组 rated<30 → exploratory；非因果；排除按 m13_excluded_reason 显式计数。

## anomaly_scan
- 六家族（订单/明细/支付/评价/州/品类）独立按月聚合后按月键合并；基线 = [start, as_of) 内完整自然月且严格早于目标月（最近 N 月，<3 → baseline_unavailable 且不评估）；robust_z_mad_v1（k·1.4826·MAD；MAD==0 → 不可判定；分母 0 → undefined）；目标月订单<30 → low_sample；候选解释只引用可观察协变量，非因果；不编造成本/退款/敞口。

## sales_decomp
- 两期非重叠顺序 (category, translated_flag) 键按桥表原样；sequential_volume_price_v1 未舍入 Decimal（精度 50）：volume=(Qb−Qa)·Pa、price=Qb·(Pb−Pa)、new/lost 类整体 Δ 记类目效应、residual 仅除法精度；Σ == Δ == 两期独立对账总额之差（容差 1e-9）；零/新/失/未知类与 translated_flag 显式；绝不冒称英文名；订单数按类别不可加（仅金额/销量可加对账）。

## 拒绝码
- 共享：param_unknown/window_invalid/as_of_not_date/as_of_before_start/guard_rejected/dv_drift/dependency_drift/control_mismatch/internal_error
- logistics：interval_invalid/low_n_invalid；anomaly：target_month_invalid/target_month_not_fully_observable/metric_invalid/baseline_months_invalid/k_invalid；sales：period_window_invalid/as_of_before_period_end/category_flag_conflict

## 需求映射
- **R1**：run_tool extended in place; B1 behavior and archived bytes preserved; f92 ten unchanged
- **R2**：logistics_compare contract above
- **R3**：anomaly_scan contract above
- **R4**：sales_decomp contract above
- **R5**：b1_compatibility.b1_test_change
- **R6**：CLI: new params/choices, stdout-only actual runs, file mode refuses overwrite, write domain unchanged; NB-1 left to B5
- **R7**：tests + independent control SQL (see execution_report)
- **R8**：this report/contracts/manifest
