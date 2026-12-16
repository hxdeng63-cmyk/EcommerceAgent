# M6-B1 实施报告（analysis_surface_v1）

- producer_session: `session-c77b0dfa-e892-458b-9dc0-ae5e717486b6`  actual_turn: 2  (DSH-pro / yijing glm-5.4，原生会话，standard preset)
- implemented: **true**  default_integration: false  default_activation: false  local_release_approved: false  full_project_complete: false  stopped_writing: **true**
- 范围：`docs/implementation/runtime/M6-B1_revision2_scope_and_ownership.json`（sha `b426dea2231bc969…`）；仅写 9 个新文件 + 2 个输出目录；既有文件改动 0；冻结草稿 5 文件原字节未动
- 接口预检 14/14 通过（evidence/preflight_interface.json）：readonly_factory() 公开状态 ready、f92 plan SHA 一致、f92 十对象 ⊇ B1 四对象、守卫接受 B1 对象且拒绝占位符/非白名单对象、父 manifest 真实字节 == root 采纳常量 == profile 公开 DV、真库守卫探针 dwd_fact_order=99441

## 交付（均为新文件）
| 文件 | sha256 |
|---|---|
| `services/analysis_surface.py` | `349f6c55580a0078dd9141e7819143b465638981ffab135e407568e77c3e0810` |
| `services/sql/analysis_rfm.sql` | `24dbacd9916af4a396c2ac2489a06f17cb992427cba16d563ad9b335af357d6c` |
| `services/sql/analysis_customer_cohort.sql` | `3d46e78b63071abe4312e4f21827b594bec9b16ffbf673e229fdb5c52d9d3749` |
| `services/sql/analysis_abc_product.sql` | `7889b98554ca22f97e34a753b6bce515db4da9cdb83987bd2ae8568fe583e568` |
| `services/sql/analysis_abc_category.sql` | `82bb4ecf0a1133d0dee050b7a94827e5dc972d410210cc82ec1fcd917ed49d6c` |
| `services/sql/analysis_abc_seller.sql` | `4b211d964d83c8da144c3d9f7ee1326b8ffa077bece46561fec48e4d8ea963c5` |
| `tests/test_analysis_surface.py` | `21e667b9ad70268d59cdf7866ebf6f2dbe997d412ec3934555b09180ecf731cf` |
| `tests/test_customer_analysis_tools.py` | `26094cedd4045b853a0be8fba39c16d9e6f185ad32cfe564e2964657b5a4e40a` |
| `ops/analysis/run_analysis.py` | `533963dee6c35556a25501d080c564710d6edd494ddcc2b6e5f39afc8f028ae4` |

## 真实 DW 结果（经 f92 只读工厂 + sql_guard；每条语句先守卫后执行；全部可追溯到 evidence 文件与 sql_sha256）

| 运行 | status | 关键人口 | 金额 | 分层 | 证据 |
|---|---|---|---|---|---|
| rfm_segment (rfm) | ok | 客户 93350 / 订单 96470 / 窗口 effective_start 2016-01-01 | 13220248.93 | R {'1': 31188, '3': 31074, '2': 31088} / M {'1': 31138, '3': 31100, '2': 31112} / F 塌缩 ['F'] | `rfm_segment_aa0841f6e4.json` |
| rfm_segment (rfm_lb) | ok | 客户 56962 / 订单 58290 / 窗口 effective_start 2017-12-01 | 7943205.43 | R {'2': 19185, '3': 18742, '1': 19035} / M {'1': 18988, '3': 18961, '2': 19013} / F 塌缩 ['F'] | `rfm_segment_ecd4a9a458.json` |
| customer_cohort_retention (coh) | ok | 全历史客户 39964 / 窗口 cohort 3 / 客户 4848 / activity cumulative_repeat | — | 2017-01 size 717 upto_k 11; 2017-02 size 1628 upto_k 10; 2017-03 size 2503 upto_k 9 | `customer_cohort_retention_48da92e649.json` |
| customer_cohort_retention (coh_ma) | ok | 全历史客户 39964 / 窗口 cohort 3 / 客户 4848 / activity monthly_active | — | 2017-01 size 717 upto_k 11; 2017-02 size 1628 upto_k 10; 2017-03 size 2503 upto_k 9 | `customer_cohort_retention_8e536d4cf6.json` |
| abc_product (prod) | ok | keys 32214 / 订单 96470 / unknown 订单 0 | 13220248.93 | A 10576355.23 (8351) / B 1982968.32 (11058) / C 660925.38 (12805) | `abc_product_aa0841f6e4.json` |
| abc_category (cat) | ok | keys 74 / 订单 96470 / unknown 订单 1392 | 13220248.93 | A 10746704.73000000 (18) / B 1843741.32000000 (16) / C 629802.88000000 (40) | `abc_category_aa0841f6e4.json` |
| abc_seller (sell) | ok | keys 2970 / 订单 96470 / unknown 订单 0 | 13220248.93 | A 10579104.10 (533) / B 1980301.30 (735) / C 660843.53 (1702) | `abc_seller_aa0841f6e4.json` |

### 四条 root 合同修正的落地与证据

1. **B1-ASOF-TIMESTAMP**：截止用真实 TIMESTAMP `dwd_fact_order.order_delivered_customer_date < as_of 00:00:00`（半开），不用 DATE 级 `delivered_date`。真实边界见证（as_of=2018-01-01）：可观察 41197；as_of 当日 00:00 起送达 1 条（首条 2018-01-01 05:47:11）被排除；恰午夜 0；之后各日 2495；草稿 DATE<=as_of 谓词会纳入 41198 = 41197+1（即偷入同日订单）。
2. **B1-LOOKBACK-WINDOW**：effective_start = max(start, as_of−N)。lookback=365 运行：effective_start 2017-12-01，人口 56962 客户 / ΣM 7943205.43；被交集排除 38180 单 / 5277043.50；二者之和 == 请求窗口总额 13220248.93。
3. **B1-EXACT-TIERS**：preceding_count_tercile（整数精确比较）；R {'1': [94, 242], '2': [243, 383], '3': [384, 807]}；M {'1': ['127.90', '13440.00'], '2': ['58.90', '127.89'], '3': ['0.85', '58.89']}；F 在本 DW 塌缩为档 1（{'1': 93350}，97% 客户 F=1，同值同档不人为拆档，`collapsed_dims=['F']`）。
4. **B1-CONSERVATION-BASELINE**：每工具独立控制 SQL 精确对账（Decimal）。全局锚：直接相等在本 DW 任何 as_of 下都不适用——8 条 delivered 订单送达时间为 NULL（金额 1249.18）无法证明可观察，被显式排除；对账桥：可观察窗口 13220248.93 + 排除 1249.18 = 13221498.11 == M01 13221498.11；订单 96470 + 8 = 96478 == M02 96478（均 ✓）。

### bridge.item_amount 口径追溯（abc_category）
构建器 `etl/d06_transform_dq.py` L632-643：SUM(i.price) WHERE price_valid=1 GROUP BY (order_id, category, translated_flag)（全订单，无状态过滤）——与 price/M01 同口径的预聚合，不是另一种金额。运行时证明：全表 Σbridge 13591643.70000000 == Σprice 13591643.70；窗口 Σbridge == Σprice 13220248.93；粒度 (order_id, category) 唯一 99470 行无扇出；equivalent_to_price_caliber = True。类别只展示 key（'UNKNOWN' = 无品类商品，1392 单 / 170726.63，keep 策略参与分层）。

## 测试
- `tests/test_analysis_surface.py`：31 tests OK（2.575s）；`tests/test_customer_analysis_tools.py`：20 tests OK（0.604s）；合计 51，0 skip（真库用例已跑）。
- 执行：恰 2 个子进程（每文件 1 个），硬期限 600s，无嵌套子进程；日志 evidence/test_*.log。独立手写 SQL 对账（非模板写法）覆盖 RFM / cohort / category（含粒度）/ seller。
- 负向：任意 SQL/DB/路径/阈值 → param_unknown；as_of<=start、非规范日期、非白名单枚举 → 对应拒绝码；守卫拒绝（注入非 B1 白名单）→ guard_rejected 零执行零连接；DV 漂移 → dv_drift；负金额 → negative_amount；全部零连接。

## 如实列出：运行中真实失败与修复

- turn-2 shell: PowerShell stripped inner double quotes in python -c (twice) → switched to literal here-string piped to python - (my quoting error, not a tool fault)
- first live cohort run REFUSED population_conservation_violation: my verification wrongly required first_repeat_k <= max_k (first repeat may legitimately occur later); fixed the check
- first live abc_category run REFUSED amount_conservation_violation: keep-policy double counted n_unknown_amount in conservation; fixed
- live empty-window RFM raised unhandled ValueError (min_purchase_ts None) → fixed (floor None) and run_tool now converges unexpected exceptions to internal_error
- test expectation errors fixed: boundary-row notion (crossing row vs next-tier first row), statement count 21→25, Decimal/str JSON typing, cumulative k=0 scale, same-day vs on-or-after as_of

## 未完成 / 不声称

- default chat / FactRef wiring NOT done (deferred to B5 by scope); no activation, no release, no git commit
- 8774/8772 services untouched; MC-07E/MC-07F sources untouched; original 645/history/index800/KB53 untouched
- no full48 run, no 20-metric rerun, no KB publish (not in scope)
- RFM F dimension collapses to tier 1 on this DW (97% single-purchase customers under same-value-same-tier); reported, not altered — a different tie policy would need a new rule_version
- zero-amount / missing-customer exclusion paths have no live instances on this DW (both 0); they are exercised by control identity and fixture rules only
- direct global-anchor equality is not applicable on this DW at any as_of (8 delivered orders have NULL delivery ts); reconciliation with the exclusion is exact instead

## 副作用
- 真库写入 0；8774/8772 未启停/重配；无 git/安装/全局设置/插件改动；私有 profile 未读/打印/复制/哈希（仅工厂内部 + public_status）；MCP resource 读取 0；ssh 0；模型/HTTP/RF 调用 0。
- 子进程：2 次测试运行（各 600s 硬期限）+ 7 次 CLI 直接调用 + 2 个证据脚本（预检、边界见证）。

证据清单：`evidence_manifest.json`（path → 64hex，无自引用）。合同：`contracts.json` / `contracts.md`。
