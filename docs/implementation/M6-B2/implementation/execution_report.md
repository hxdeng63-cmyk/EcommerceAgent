# M6-B2 实施报告（logistics_compare / anomaly_scan / sales_decomp）

- producer_session `session-c77b0dfa-e892-458b-9dc0-ae5e717486b6`  actual_turn 3（DSH-pro / yijing glm-5.4，原生会话）
- implemented: **true**  ready_for_review: **true**  stopped_writing: **true**  self_approved: false  default_integration: false  default_activation: false  local_release_approved: false  full_project_complete: false
- 范围：`M6-B2_scope_and_ownership.json`（sha `cc5d76fbf85f9c11…`）；演进 3 个既有文件（pre-B2 字节已由 root 归档 `349f6c55580a…`）；新建 4 文件；2 输出目录；B1 冻结见证全部未变（True）。
- 接口预检（evidence/static_guard_and_witness.json）：依赖见证 7/7（含已签视图定义 m4_order_scope.sql）；B1 25 条 + B2 19 条渲染语句全部过既有守卫；对象 ⊆ f92 十对象（bridge_order_category, dim_customer, dwd_fact_order, dwd_fact_order_item, dwd_fact_payment, dwd_fact_review, m4_v_order_scope）。

## 交付
| 文件 | sha256 | 类型 |
|---|---|---|
| `services/analysis_surface.py` | `a4d881c8ae41f135b6ef796c0513c6669198c895e51ff6f7f4502f0eadb770d1` | 演进（pre `349f6c55580a…`） |
| `ops/analysis/run_analysis.py` | `3a7e9cbba090295025d17a5cf07905c0ea065fc9cf419d6deffdfcfeba33e064` | 演进（pre `533963dee6c3…`） |
| `tests/test_analysis_surface.py` | `1a1c4e4d74479611cb89265d616bfaaaab6d1a7007109eb9e8ee0c1d752a89fc` | 演进（pre `21e667b9ad70…`） |
| `services/sql/analysis_logistics_compare.sql` | `92a7e775e1eac488ab50dffe14a94e92c571d9228501790db8bc844e06376500` | 新建 |
| `services/sql/analysis_anomaly_scan.sql` | `b1edee1286e184567182b57a6e15b4ba044563a05894d1d99b75aa211d8c40af` | 新建 |
| `services/sql/analysis_sales_decomp.sql` | `3123ca4ad1ee15c4ea520f34f6bb98ed0f56b511a59c7b37a2672e8fbbd12eee` | 新建 |
| `tests/test_ops_analysis_tools.py` | `ed0f05d9c7bfb4cc83f61a16332e395fe6925b39c7fd2b237fc5578675edd353` | 新建 |

## 真实 DW 结果（stdout 模式 CLI；每条语句先守卫后执行；数字均来自 evidence 文件）

### logistics_compare（全窗 [2016-09-01, 2018-12-01) ）
- on_time：89936 单 / rated 89443 / unrated 493 / 差评 8289 → 差评率 0.09（Wilson95 [0.0908, 0.0946]）
- late：6534 单 / rated 6381 / unrated 153 / 差评 3983 → 差评率 0.62（Wilson95 [0.6122, 0.6360]）
- 差值 53.15 pp；exploratory=False（两组 rated≥30）；视图与独立控制逐组相等（9 项校验 ✓）；排除：{'eligible': {'1': 96470}}，送达时间 NULL 8 单；**观察关联，非因果**。
- 小样本（[2016-09-15, 2016-12-15) ）：on_time 262/259 vs late 3/3 → exploratory=True（late rated 3<30，Wilson [0.208, 0.939]；差值 50.45 pp 仅探索性）。

### anomaly_scan（目标月 2017-11；基线 ['2017-05', '2017-06', '2017-07', '2017-08', '2017-09', '2017-10']；规则 robust_z_mad_v1 k=2.5）
- delivered_orders: target=7288.00 median=4011.00 MAD=324.00 thr=1200.91 → anomaly=True
- delivered_amount: target=987648.07 median=521929.47 MAD=62897.57 thr=233129.86 → anomaly=True
- avg_item_price: target=116.55 median=121.56 MAD=4.35 thr=16.11 → anomaly=False
- late_rate: target=0.12 median=0.03 MAD=0.00 thr=0.01 → anomaly=True
- bad_review_rate: target=0.17 median=0.10 MAD=0.00 thr=0.01 → anomaly=True
- anomalies=['delivered_orders', 'delivered_amount', 'late_rate', 'bad_review_rate']；候选解释（可观察协变量同规则同基线，非因果）=['avg_rep_score', 'item_rows', 'n_products', 'orders_with_payment', 'orders_with_review', 'payment_rows', 'review_rows_valid']；low_sample=False；校验 4/4 ✓（目标月订单/金额/明细行 == 独立控制；无未来泄露）。
- 基线不可用显式：start=2018-01-01, target=2018-03 → 基线池仅 2 月 < 3 → status=`baseline_unavailable`，metrics 全部 `['baseline_unavailable']`，anomalies=[]（不拿两三个月硬判）。

### sales_decomp（A=[2017-11-01,2018-01-01) → B=[2018-01-01,2018-03-01)；as_of 2018-12-01）
- 总额 A 1713681.26 / B 1751082.13，Δ 37400.87000000；类别 A 67 / B 69 / 并集 70；明细行 A 14661 / B 15555（两期总额与明细行均与独立控制相等；桥粒度无扇出）。
- 拆解：volume 112342.30 + price -78476.25 + new 3794.82 + lost -260.00 + residual -8.32E-45 = Δ（未舍入 Decimal，局部精度 50；残差仅除法精度）。
- 类别类别：{'present_both': 66, 'unknown_category': 1, 'new_category': 3, 'zero_amount_period': 4, 'lost_category': 1}；translated_flag 计数：{'1': 68, '-1': 1, '0': 1}（1=已译英文名串、0=未译 PT 原串、-1='UNKNOWN' 哨兵）——键按桥表原样输出，**不冒称英文名**。

## 测试
- 受影响 B1 两组：51 tests OK；B2 针对性：23 tests OK；合计 74，0 skip。恰 2 子进程、600s 硬期限、无嵌套、-B 无 pycache。
- 独立手写 SQL 对账：物流 late/on_time 计数、异常月序列订单数（目标+基线）、拆解两期总额/明细行；工具内控制语句每次运行均对账。负向全部零连接。

## 如实列出：运行中真实失败与修复

- stray write: services/sql/sales_decomp.sql created at a wrong path (new file) and deleted immediately; authorized path written instead
- logistics KeyError (group_stats key 'denominator' vs 'rated_orders') → fixed
- sales_decomp refused control_mismatch twice: (1) per-category order counts are non-additive (multi-category orders) → check changed to a documented lower bound; (2) new/lost categories put their whole delta into 'residual' and 28-digit Decimal rounding broke the exact identity → explicit new/lost effects, precision 50, tolerance identity
- anomaly target_month='2018-13' raised internal_error (date construction before validation) → validated first
- sales_decompose did not detect the same category carrying two translated_flag values in one period → category_flag_conflict added
- static evidence script missed the as_of_date literal (script bug; real run_tool supplies it) → fixed
- small-sample logistics window probed three times: [2016-09-15,2016-09-22) and [2016-10-03,2016-10-11) had no observable deliveries yet (empty_population); [2016-09-15,2016-12-15) gives late rated 3 (<30)
- test-side fixes: over-broad static assertion (signed late rule legitimately uses DATE() for grouping, not as cutoff); Wilson float edges at k=0/k=n

## 未完成 / 不声称

- default chat / FactRef wiring NOT done (B5); no activation, release or git commit
- NB-1 (CLI file mode hard-wired to frozen M6-B1 dirs) left to B5; B2 only added refuse-to-overwrite and never used file mode
- logistics: no difference interval (contract asks single-group Wilson + pp difference only); m13 exclusion reasons had no live instances in the full window (all 96,470 observable delivered orders eligible)
- anomaly: candidate explanations are observable co-movements only; low_sample real instance coincides with baseline_unavailable (2016-09/10) and was not separately evidenced
- sales: qty = valid item rows (not units>1 handling — Olist items are unit rows); per-category order counts non-additive by nature

## 副作用
- 真库写入 0；8774/8772 未触碰；无 git/安装/全局设置；私有 profile 未读/打印/复制/哈希；MCP resource 0；ssh 0；模型/HTTP/RF 0；pycache 0。
- 范围外写入：一次误建 `services/sql/sales_decomp.sql`（新文件、无既有内容）随即删除，改写授权路径；无其他范围外触碰。

证据清单 `evidence_manifest.json`（path→64hex，无自引用）；合同 `contracts.json`/`contracts.md`。
