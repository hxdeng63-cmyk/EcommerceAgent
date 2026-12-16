# M6-B1 合同草稿 — RFM / 客户留存 Cohort / ABC-product（analysis_rules_v1）

`producer_session=session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869`；`actual_turn=12`；`contract_version=analysis_rules_v1`；`planning_only=true`；`implemented=false`；`self_approved=false`；`ready_for_review=true`；`stopped_writing=true`。

**本合同与未来 B1 代码 + 真 SQL 证据一起送审，不是独立产品审批，不称任何工具已完成。** 规则以 `project_rule_version` 版本化——是项目固定规则，**不是行业唯一标准**。所有阈值/枚举/默认进白名单，不由 LLM 或调用方给 SQL。本批零 SQL/HTTP/模型执行；只读已签 DESCRIBE/registry/adapter SQL。

## 共享口径（跨工具一致）

| 口径 | 表达式 | 已签来源 | 用途 |
|---|---|---|---|
| **商品成交额（M01）** | `SUM(i.price) WHERE i.price_valid=1` JOIN `order_status='delivered'` | `core8_cand_adapter.py` L185–189；锚 **13221498.11** | RFM 的 M、ABC 金额 |
| 已送达订单数（M02） | `COUNT(DISTINCT o.order_id)` 同口径 | 同 L186；锚 **96478** | 人口对账 |
| `item_amount_sum` | 订单级预聚合 | — | **不用于 M**（与 M01 口径不同），仅对账参考 |
| 支付实付（M05） | `dwd_fact_payment.payment_value` | registry20 M05 | **不用于 M**：含运费/分期/多笔，守恒基准不同 |
| 运费 | `freight_value` | — | 不混入 |

- 窗口 `[start, as_of)` 右开，与 `core8._win` 一致。
- **`as_of` 的含义**：调用方显式传入的可证观察截止 / 输入上界。**不是"今天"，不是数据版本**；系统只验证 `start < as_of` 与格式，**不验证可得性**。
- **时间穿越守卫**：`delivered_date <= as_of`——as_of 之后才送达的订单不计入已送达人口。
- 用 4 个对象（`dwd_fact_order`、`dwd_fact_order_item`、`dim_customer`、`m4_v_order_scope`），全在 f92 10 对象内。
- **守恒规则**：全历史窗口下 Σ金额 == M01 锚，否则 `amount_conservation_violation`。

## RFM（关闭 N5）

- **M 单一口径** = M01 商品成交额；**status 人口** = delivered；**R 参考日** = `as_of`（观察截止）。这是 N5 要求的三项全部固定。
- `R = DATEDIFF(as_of, MAX(purchase_ts))`，自然日，≥0。`F = COUNT(DISTINCT order_id)`。`distinct customer_unique_id` 经 `dim_customer` 映射。
- 分档 `tertiles_3`（三分位，可复算）；**同值同档**（切点用 ≥ 下界）；某维度全同值 → 全同档并标 `degenerate_dims`。
- 缺键（`customer_unique_id` NULL/空）→ `n_missing_customer`，不入人口。M=0 但有订单 → 保留，M 最低档，`n_zero_amount`。人口=0 → `status=empty_population`，不造比率。
- `lookback_days ∈ {null,90,180,365}`：窗口外人口不进报告，`n_outside_lookback` 计数，不静默并入。
- 拒绝码：`window_invalid` / `as_of_before_start` / `as_of_not_date` / `lookback_invalid` / `tiers_invalid` / `dv_drift` / `guard_rejected` / `amount_conservation_violation`。

## 客户留存 Cohort（新建；≠ cohort_v3）

- **先全历史首购，再选 cohort 窗口**：`first_ts = MIN(purchase_ts)` over delivered，**不套 cohort 窗口、不套 as_of**；cohort 月 = 首购所在月；仅当 ∈ `[cohort_start, cohort_end)` 纳入。窗口外首购月计 `n_cohorts_outside_window`。
- `cohort_size` 固定（该月首购的 distinct `customer_unique_id`），不随 k 变。
- **月 0 = 1.0 是定义**（首购月自身即活跃），不是留存成功。
- `activity`：`cumulative_repeat`（相对月 k 内**有任意复购**的累计比例）vs `monthly_active`（恰在 k 活跃），二者分列。
- **右截尾 = NULL 不是 0**：`as_of < 首购月+k+1` → cell 不可观察 → NULL，`observable=false`；只算完整月。
- 只纳 delivered 且 `delivered_date <= as_of`，与 RFM/M01 收入范围一致；首购取首个 delivered 订单。
- 守恒：Σ cohort_size（全历史、无窗口）== distinct 全历史客户，否则 `population_conservation_violation`。

## ABC-product（关闭 N6）

- 人口 = delivered 订单上 `price_valid=1` 的 item；JOIN 按 `order_id` **去重订单**，不倍增。`product_amount = SUM(i.price)`，非负断言。
- 排序 `product_amount DESC, product_id ASC`（稳定并列）。
- **阈值固定 `cum80_95`**：A：cum_before < 80%；B：[80%,95%)；C：≥95%。
- **跨阈值行按前一累计占比归属**（整行归起点档，不跨档）；记 `boundary_rows`。并列各自整行归档，不用同值成组法（改法需新 rule_version）。
- 零金额 product → C，cum_share 不变，`n_zero_amount_products`。unknown（`product_id` NULL）→ `row_unknown_keep`（'unknown' 行入分层与守恒）或 `row_unknown_exclude`（排除并计 `n_unknown_amount`）。全 0 → `empty_population`。
- 守恒：Σ tier_sums(A+B+C) == total_amount（未舍入）。

## review 条件映射

| 条件 | 处置 |
|---|---|
| **N5** RFM 口径/参考日 | **CLOSED_IN_CONTRACT**：单一 M = M01；人口 = delivered；R 参考 = as_of；守恒对 M01/M02 锚；跨工具金额口径表 |
| **N6** ABC 阈值 | **CLOSED_IN_CONTRACT**：cum80_95 白名单；cum_before 归属；并列/零/unknown/守恒 |
| C07/C09/C11/C18 | 用 4 对象在 10 内；列声明对已签快照成立；tool→object 一致；cohort 新建不复用 cohort_v3 |
| N1 | 已采纳勘误：proposed_batches 为准（six_types→B4，integration→B5），留 root adoption 记录 |
| N2/N3/N4/N7 | → M6-B3 grant（本批只引用） |
| N8 | → M6-B5 grant |
| N9 | → 可选 M6-B2b |

## 产物

- `contracts.json`：精确参数/默认/枚举/范围/输出 surface/拒绝码/规则/源列+SHA。
- `sql_templates.sql`：**文档草稿**，100% 注释，固定受信 schema 与列、`:param` 绑定，无任何执行/GRANT/DDL/DML。
- `acceptance_cases.json`：39 条 + 4 跨工具，正负向**性质**（守恒/穿越/截尾/边界/拒绝码），不编数值 oracle；M01/M02 锚仅作实施期对账。
- `evidence_manifest.json`：path→64hex。

## 实施门禁

未来 B1 实施 = 本合同 + 代码（`services/analysis_surface.py`、`services/sql/analysis_*.sql`）+ 真 SQL 运行证据，一起审批；须 MC-07E 最终接口校准 + 单独 root 精确授权。本批不执行任何 SQL。

`default_chat20=8/20`；`full_V1=false`；`local_release_approved=false`；`full_project_complete=false`。
