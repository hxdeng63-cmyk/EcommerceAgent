# M6-B1 实施合同（analysis_surface_v1 / analysis_rules_v1）

- producer_session `session-c77b0dfa-e892-458b-9dc0-ae5e717486b6` actual_turn 2；implemented true；self_approved false；stopped_writing true。冻结草稿（contract-draft 5 文件）原字节未动，本合同在其基础上修正四条 root 要求并落到代码 + 真实 SQL + 测试。

## 共享上下文
- 父库 `commerce_dw_cand_g514423729791`，DV `514423729791a8eb73e88c7bbfca4795405552728e42f1e0751e3bf9afc163f0`，父 manifest `bba39105016521ce3846fc10e0b9511dc76942710bb7c6075ebe7dbad98533b2`（真实字节 == root 采纳常量 == profile 公开 DV）。as_of 是调用方给的观察截止 DATE，与 DV 分开。
- 连接：`commerce_metric_entry.readonly_factory()`（f92 plan `f92a556224572d7b…`，零 root/.env 回退）；SQL：每条渲染语句先过 `sql_guard.validate_sql`（B1 四对象 ⊆ f92 十对象，app_db=父库）再执行；参数白名单渲染为字面量（守卫拒绝占位符）。
- 对象：dwd_fact_order, dwd_fact_order_item, dim_customer, bridge_order_category；不扩权：dim_category/dim_seller/bridge_order_seller 不在 f92，类别/卖家只展示 key。

## 金额口径
| 口径 | 表达式 | 用于 |
|---|---|---|
| price (M01) | SUM(i.price) WHERE price_valid=1，delivered 可观察订单 | rfm.M / abc_product / abc_seller |
| bridge.item_amount | 构建器 etl/d06 L632-643 = 同口径 price 在 (order_id, category) 粒度预聚合 | abc_category |
| payment_value / freight_value / item_amount_sum | 不用于 M | — |
- 运行时证明（abc_category）：全表 Σbridge == Σprice；窗口 Σbridge == Σprice；粒度唯一无扇出 → equivalent_to_price_caliber = True。

## 时间语义
- 截止：`order_delivered_customer_date < as_of 00:00:00`（真实 TIMESTAMP，半开）；送达时间 NULL 或 as_of 当日及之后送达的 delivered 订单 → 排除并计数。草稿 DATE 级 `delivered_date <= as_of` 会偷入同日订单（真实见证：as_of=2018-01-01 时 1 条，2018-01-01 05:47:11）。
- 购买窗：`[start 00:00:00, as_of 00:00:00)` 右开；lookback：effective_start = max(start, as_of−N)，被交集排除的订单/金额由控制 SQL 计数。

## 分档规则
- RFM 三分位（精确）：b(v)=严格更优值客户数；b·3<n→1；b·3<2n→2；否则 3。R 低优、F/M 高优；同值同档；全同值→全 2（degenerate）；n=1→2；n=2 两值→[1,2]；n=3 [5,5,7]→[1,1,3]；倾斜塌缩记 collapsed_dims。
- ABC：按前一累计占比整行归属（cum_before·100 < 80·total → A；< 95·total → B；否则 C）；排序 amount DESC, key ASC；零金额落 C；负金额拒绝；全零 empty_population；unknown keep/exclude 均守恒。
- Cohort：首购 = 全历史可观察 delivered 订单的 MIN(purchase_ts)（不套窗口）；k 为整数年月差；k=0 定义 1.0；monthly_active 与 cumulative_repeat（并集）分别给出；相对月不完整 → NULL；activity 选 cell.ratio。

## 四条 root 要求
- **B1-ASOF-TIMESTAMP**：actual TIMESTAMP dwd_fact_order.order_delivered_customer_date < as_of 00:00:00 (half-open); DATE-level m4_v_order_scope.delivered_date not used anywhere
- **B1-LOOKBACK-WINDOW**：effective_start = max(start, as_of - lookback_days); control SQL keeps requested start and counts the excluded slice
- **B1-EXACT-TIERS**：preceding_count_tercile (exact integer), R lower better, F/M higher better, same value same tier, degenerate/tiny/collapse defined
- **B1-CONSERVATION-BASELINE**：independent control SQL per tool reconciles exactly; exclusions counted; global anchors compared only if predicates match, else reconciled with the NULL-ts exclusion

## 草稿 43 性质 → 实际测试（节选，完整见 contracts.json draft_property_traceability）
- RFM-P1/P2/P3/P4/P5/P8/P9、COH-P1..P7、ABC-P1..P7、X-P1：真实 DW 正向 + 独立 SQL 对账 + fixture 性质均有具名测试；RFM-P6/P7（零金额/缺客户）在本 DW 无真实实例（均 0），由控制恒等式与规则测试覆盖并如实说明。
- 负向：RFM-N1..N4/N6、COH-N1..N3/N5、ABC-N1..N3、X-N1..N3 → 具名拒绝码测试（全部零连接/零执行）；RFM-N5/COH-N4/ABC-N4 为守恒拒绝码路径（每次真实运行断言 conservation ok）。

## 与冻结草稿的偏差

- delivered_date (DATE, m4_v_order_scope) → order_delivered_customer_date (TIMESTAMP, dwd_fact_order) with half-open '<' (B1-ASOF-TIMESTAMP)
- lookback [as_of-N, as_of) → explicit intersection max(start, as_of-N) with excluded-slice accounting (B1-LOOKBACK-WINDOW)
- tertile rule made exact: preceding_count_tercile with integer compare; collapse flag added (B1-EXACT-TIERS)
- conservation: independent control SQL per tool; global anchors compared only on predicate match, else reconciled with the NULL-delivery-ts exclusion (B1-CONSERVATION-BASELINE)
- objects_used: dwd_fact_order/order_item/dim_customer + bridge_order_category (category); m4_v_order_scope NOT used (draft listed it)
- abc_product/abc_seller unknown sentinel '(unknown)' (draft: 'unknown'); abc_category sentinel = builder 'UNKNOWN'
- boundary_rows record the crossing row plus next_tier_first_key (draft example mixed the two notions)
- cohort activity param selects cell.ratio; both monthly_active and cumulative_repeat numerators always exposed
- new revision2 tools abc_category/abc_seller added with caliber/grain proof and key-only exposure
