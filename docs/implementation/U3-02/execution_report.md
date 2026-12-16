# U3-02 执行报告（候选 3）：MT-04 多品类并集、类型正确的报告/API 和幂等

- stage：U3-02　候选：3　producer_session：session-417bdda1-37df-4c0c-a0fb-7da141c99185（glm-5.4 / pro）
- actual_turn：6（依据=会话公开采样「preparing turn 6」；上一回合 root 核验 CLOSED5；以 root 下次核验为准）。
- ready_for_review：true（未自批）。已停写。机器可读版：[execution_report.json](execution_report.json)。

## 候选 3：只收紧守卫的来源域（本轮）

**问题**（root 复现 `Temp/u3_root/check_u3_02_noncohort_source.py`）：`_verify_cohort_binding` 靠 `source_field` 是否以 `stats.cohort.` 开头决定是否检查。把 cohort 专属计数 ID 和 M16 率改指 `stats.decoy.*` 并改值后，会回落到通用验证并返回 OK。

**修复**：入口判定改为按 (metric_id, component) 是否属于 cohort 白名单。cohort 专属身份无论指向何处都进入白名单核验；来源不在 `stats.cohort.*` 直接拒绝（`COHORT_SOURCE_DOMAIN_TAMPERED`），不回落通用验证。白名单、单位/值/期间/完整 scope/守恒、其它指标的合法路径都没动，没有新增任何 legacy 放行特例。

唯一生产源变化：`services/unified_fact_guard.py`（+13/-1）。Planner 提示、context、投影、runtime、页面、SQL 模板、渲染器、Planner 及其 prompt 与候选 2 的 SHA 逐一相等（`v3/source_vs_candidate2.json`）。

**验证**

| 项 | 结果 |
|---|---|
| root noncohort 来源检查 | 6 种正确引用通过，6 种改指非 cohort 来源全部拒绝 |
| root scope / canonical 三检查 | 3/3 pass |
| U3-01 root 三检查 | 全 pass |
| U3-02 单测 + U3-01 回归 | 15 + 20 = 35 通过（新增 1 项越界来源回归：六类身份改指 `stats.decoy.*` 与真实非 cohort 字段均拒绝；带 component 的非 cohort 指标拒绝；既有 monthly m01 合法路径仍通过） |
| 真实工件重验（当前 guard） | 读取 v2 的真实 `report.json` 原件与 SHA（未 mock `load_report`），API 7 轮 + 页面 2 轮共 54 行核心数字全部通过；同批引用改指非 cohort 来源全部拒绝 |
| 完整性门禁 | 通过 |

真实重验覆盖两类并集 14139 / 14052 / 1730 / 0.1231 与 SP/月限定 167 / 167 / 20 / 0.1198（完整 scope）。脚本：`evaluation/unified/u3_02_guard_revalidation.py`；结果：`v3/guard_revalidation/guard_revalidation.json`。

**诚实边界**：v2 的真实页面/API 运行于 guard 旧版。本候选没有重跑模型、SQL 或浏览器，只证明同一批真实工件在当前 guard 下仍通过；不声称 v2 跑的是新版 guard。

## 候选 2（actual_turn 5，已由 root 归档）

报告 sha256 `1a6a35f0…885c`，stopped snapshot `docs/implementation/runtime/U3-02_candidate2_stopped_snapshot/manifest.json`（`1a05c886…2cab`）。原件在 `v2/**` 与 `output/u3_02/v2/**`，未覆盖。以下为其内容，仍然有效。
- 首版（候选 1，actual_turn 4）已被 root 完整归档：报告 sha256 `da018dc3…c2df`，stopped snapshot `docs/implementation/runtime/U3-02_candidate1_stopped_snapshot/manifest.json`（`1fe496f8…afd87`）。首版原件 `real_attempt1/` 与 `output/u3_02/**` 未覆盖；其局限见 JSON 的 `retained_first_candidate`。

## root 边界预检的修复

预检发现 4 项（`U3-02_early_readonly_findings.json`），修复后 `Temp/u3_root/check_u3_02_boundaries.py` 3/3 pass（`v2/root_boundaries.json`），第 4 项为静态评审项。预检用的 count10/rated8/bad2 只是控制性数据，不是业务结果。

| 编号 | 修复 | 回归 |
|---|---|---|
| PRE-SCOPE-STATE / WINDOW | cohort 投影完整携带实际作用于统计 SQL 的限定：categories、months→period、states、半开 window（依据 `m4_stats_cohort.sql` 的两个渲染槽）。只用于评论检索的选项和只作用于 late/on_time 分列的 `logistics_groups` 不写入。守卫新增 `COHORT_SCOPE_INCOMPLETE`：声明 scope 必须与报告 applied 统计 scope 完全相等。仅有半开窗口时时期标签为 `window[start,end)`，不再标 full_period | 删 states、清空 filters、改成 RJ 均拒绝；删 window、改窗口端点、清空均拒绝；多声明未应用的 states 拒绝 |
| PRE-CANONICAL | 同一轮追加的多个品类按代码排序，反序输入得到同一 resolved_question/去重键；基线顺序优先（冻结 T2 逐字不变）；成员已在集合内则保留原问句复用任务；不删任何条件 | 正反序同一问句与 filters；原话各自保真；source_turn 保留 |
| PRE-PLANNER-BOUNDARY | 能力提示收窄：只更正既有 M16/物流 cohort 对合法多品类集合的错误拒绝；利润/ROI 等不支持指标、不支持的条件或比较轴、品类非法、超 8 个仍按原规则拒绝 | 文本断言；无任何把 unsupported 改 ready 的程序逻辑 |

源字段/component/unit 白名单与旧 metric 规则未放宽；M16 ratio/count 互换、错字段、借用 M02、改集合、改数、改期仍拒绝。

## 测试结果

### 控制性离线（fixture，非实库成绩）

| 项 | 结果 |
|---|---|
| U3-02 单测 | 14 通过（本回合新增 5 项边界回归） |
| U3-01 回归 | 20 通过（合跑共 34） |
| U3-01 root 三检查 | 全 pass |
| U3-02 root 边界检查 | 3/3 pass |
| 解析器对比 pre-dispatch 快照 | 差异集合与 U3-01 相同 |
| 完整性门禁 `u3_gate.py` | 通过 |

### 真实端到端（固定新源码、服务真实重启，`output/u3_02/v2/**`）

9 次 Planner 调用，请求全部 HTTP 200。

| 场景 | 已送达样本 | 有评分 | 差评 | M16 率 |
|---|---|---|---|---|
| A1 钟表礼品类 | 5495 | 5454 | 747 | 0.1370 |
| A2 加美妆健康类 | **14139** | 14052 | 1730 | 0.1231 |
| A3 同语义重复 | 同一任务 `ct_fa09e212689a4ade`，`dedup_existing`，0.037 s，无新任务 | | | |
| A4 再加家具装饰类 | 20436 | 20303 | 2688 | 0.1324 |
| B2 交换顺序 | 14139 | 14052 | 1730 | 0.1231 |
| S1 圣保罗州 2018年6月（既有能力） | 167 | 167 | 20 | 0.1198 |

S1 的全部核心数字行携带完整 scope `{categories:[watches_gifts], states:[SP], period:2018-06}`。

默认页面（`page2`，只点了「新建会话」，未动 mode/capability）：第一轮 5495 / 5454 / 747 / 0.1370，第二轮 **14139 / 14052 / 1730 / 0.1231**，与 API 一致。

独立 SQL（与生产模板不同写法，M4 只读入口）：单类 5495 / 8647、交集 3、并集 14139、三类 20436，满足 5495+8647−3=14139。17 项复算全真（`v2/real_attempt1/verify2/verify.result.json`）。

SQL 指纹分列、无二次哈希：cohort 报告的 `sql_refs[0].ref` 是完整语句文本，token 等于其 SHA-256（全部任务成立）；两类语句 token `d401be672f26…`（A2=B2）；S1 为 `5ec12444a88b…`；模板指纹 `6983bc85…a7e65`。

保留的部分尝试：首次页面运行（`page`）没点「新建会话」，页面自动接上了服务端最近会话（含 2018-06 月份基线），两轮按既有继承得到 444 / 1234 并正确显示 `period=2018-06`。这是正确的多轮继承，但不是本项要取证的全期原题，故另跑 `page2`；原尝试未覆盖。

运行期源码：生产 6 文件 before / after / final 三方 SHA 相等；服务启动后只改过取证脚本与测试文件。

## 原 MT-04 与原 48

原 scorer、用例、oracle 未改；full48 未跑。冻结 `fact_binding` 把计数 14139 绑在 ratio 指标上，与类型正确绑定不相容，fail 保留，不为分数放宽。

## 局限

1. Planner 稳定性依赖真实模型遵循（收窄后的）说明；本次 9 次均 ready。
2. S1 未另写独立 SQL 复算，仅由报告绑定、scope 完整性与守恒校验保证。
3. 半开 window 只有控制性验证。
4. 规范顺序是「基线优先 + 同轮新增排序」；跨轮交换起始品类仍是不同问句/任务（SQL 相同）。
5. cohort 投影不含 late/on_time 分组与全平台参照。
6. 小样本，未跑 full48。

阻断发现：无。

## 收尾

8774 已停止（pid 58132），8772 pid 33352 未触碰，无残留进程。未自批，未推进 U3-03，未改 root 台账。
