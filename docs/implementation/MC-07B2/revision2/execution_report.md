# MC-07B2/revision2 执行报告 — core8 候选只读适配器恢复

- stage：`MC-07B2/revision2`；producer_session：`session-b99909a4-f626-4589-ad20-0b92c54829a8`；actual_turn：1
- provider/tier：null（native job 路由会话内不可核，待 root 补证）；model：glm-5.4（harness 声明，未独立核）
- self_approved=false；ready_for_review=true；stopped_writing=true
- 前作者 session-5cb03aa6… CLOSED 29：14 测试 4 error、无正式报告；本批复现 4 error 并修复
- 范围 5 文件 SHA 全部匹配；45 项不可变见证 + 冻结 8 中其余 6 文件 SHA 未变（见 evidence_manifest.json）
- 未做：DDL/DML/导入/建视图/execute/服务启动/网络/KB/激活/git；未动 engine/catalog/cli/adapter；不签默认 20；不重跑旧 32/67/48 或 M19

## 1. 先静态检查（tests 无 live 写路径）
零网络、零 live DB：无 `_real_connect/mysql/socket/requests/subprocess`；所有 `query_core8` 注入 `connect_fn`；CREATE/INSERT 仅作用于 sqlite `:memory:`。唯一不合规：原身份守卫 fixture 写 `Temp/mc_author/MC-07B2/revision_testfixture`（越出 revision2）→ 仅改路径到 `revision2/testfixture_identity`。

## 2. 4 error → 3 个真实代码缺陷（修真实代码/fixture，不弱化断言）
| 测试 | 原错误 | 根因 | 修复 |
|---|---|---|---|
| test_m10_policy / test_m10_gap_not_comparable | `int('400.')` | `_m10_from_series` 假设 `r[0]`=ym，但 M01 月 SQL 列序 `(revenue, ym, orders)`；且序列直接截窗→六月单查无五月基期；full_in_sample 误作恒真 | 按列名取值；序列窗自首月前一自然月起（基期仅作分母）；逐字复用 `m10_sales_mom_pct_comparable.sql` 的 coverage_status（sparse/tail_coverage_unverified/full_in_sample）与 CASE 判定序 |
| test_m11_* | `int('2017-05')` | `num()` 对 str 做 int()；对 Decimal 走 int() 截断（=M01 丢小数根因）；类目过滤 SQL 用 `b.category`（CTE 内别名外层不可见，Doris 同样 Unknown column） | `_num`：Decimal→float、str/None 透传；过滤改 `base.category`，`mt` 先聚合→分母不缩 |
| test_m13_scalar_shape | `no such column: o.order_purchase_timestamp` | 视图真实列为 `purchase_ts/purchase_ym`（cand/m4_order_scope.sql） | M13/M15/M16 直接渲染 services/sql/cand 已批模板 + 窗谓词 `o.purchase_ts` + month 分组 `o.purchase_ym` |

M11 原断言把五月/六月两单当同月 400（原代码在 `num()` 即崩，从未执行到）→ 按原意图改同月两单，断言不变。M10 fixture 五月末日 31/六月末日 30 以满足真实 policy 的 full_in_sample。

## 3. 接口与守卫
`query_core8(metric, start, end, group='scalar', category=None, connect_fn=None) -> dict`（JSON 可序列化；CLI 同参）。身份（绑定 SHA→父 manifest SHA→db/DV 内容→access=readonly）与参数均在连接前拒绝（factory=0）；每条 SQL 经已批 `sql_guard.validate_sql(allowed_views={dwd_fact_order, dwd_fact_order_item, bridge_order_category, m4_v_order_scope}, app_db=父库)` 后执行——生产 APPROVED_VIEWS 不改；连接配置复用 `m4_doris_client_cand.read_cfg`（不改旧 client）。M10/M11 窗须月对齐（D07 整月合同），M15/M16 month 明确拒绝，category 格式白名单。

## 4. 指标矩阵
| 指标 | grain | 单位 | SQL 基准（SHA） | numerator/denominator | NULL/可比 |
|---|---|---|---|---|---|
| M01 | scalar/month | BRL | 基表 delivered∩price_valid=1（dq10 锚 13221498.11） | SUM(price)/— | 空集 NULL |
| M02 | scalar/month | orders | 同口径 COUNT(DISTINCT)（96478） | count/— | 空集 0 |
| M04 | scalar/month | BRL/单 | 先聚合再除（137.041586） | revenue/orders | orders=0→NULL |
| M10 | month | mom_pct\|NULL | M01 月序列 + policy-v2-conservative-tail（a864accd…） | (cur−prev)/prev 仅可比 | 非可比 NULL；尾月/稀疏不可比 |
| M11 | month | share | d07_category_monthly.sql（c424b0f0…）CTE 化 | amount/同月全体 | month_total=0→NULL；UNKNOWN/未译保留 |
| M13 | scalar/month | late_rate | cand/m4_m13_global.sql（d8a56e0f…） | late/SUM(m13_eligible) | base=0→NULL |
| M15 | scalar | avg score | cand/m4_m15_global.sql（104422a7…） | —/orders_with_representative | 空集 NULL |
| M16 | scalar | bad_rate | cand/m4_stats_global_all.sql（a6ff732d…）D04 rep 口径（bad=14494，非旧 max 14437） | bad_1_2/eligible | eligible=0→NULL |

## 5. 验证
- 单测：25/25 OK（原 14 全部保留意图通过 + 新增 11：白名单/月对齐/绑定篡改/基期/尾月/prev_tail/模板 month/guard 接线/Decimal 不截断）— `unittest_run.txt`
- 守卫冒烟：5 种候选形状 SQL 放行；他库/非白名单表/SHOW 拒绝 — `guard_smoke.py`
- 类目白名单：已签 D06/D07 工件 69 类目名零违规 — `category_whitelist_check.json`
- **真实 Doris：阻断**。`127.0.0.1:9030` 无监听（errno 2003/10061）、无 doris/java 进程、Docker Desktop 守护进程未运行；启动服务超出权限。`real_probe.py` 11 负向全部连接前拒绝（factory=0），正向 0 实测 — `real_probe.json`
- 探针自检：合成 sqlite 干跑 22 检查无 Python 级错误，结构性等价（M10==dws oracle、M11 CTE==d07 视图 SQL、基期、分母不缩、M13==模板）通过；干跑抓出并修正探针 oracle 体丢 SELECT 的缺陷 — `probe_dryrun_result.json`（非真实等价证据）

## 6. 阻断与待办
1. **DORIS_FE_UNREACHABLE（blocking）**：root 启动 Doris 后复跑 `real_probe.py`（exit 0/1 落盘）；`pre_probe.py` 可同时核视图真实列、price_valid 定义、类目集、dws_sales_monthly_v1。
2. CATEGORY_WHITELIST_LIVE_UNVERIFIED（minor，fail-closed）。
3. 旧 `equivalence_probe.json` 的 13221498 为旧 probe 自身 `int(Decimal)` 截断；真实 Decimal 字符串待实测（期望 `13221498.11`，不作返回值硬编码）。

## 7. 默认入口状态（本批不改）
local_default_metric_coverage 8/20；catalog 11；M19 新增 12 已签、未接 engine；默认 20 未签；local_release_approved=false；production_deployment_required=false；full_project=false；core8_candidate_adapter_independent_approval_pending=true。交原 Flash38（下一 38）独立审批。
