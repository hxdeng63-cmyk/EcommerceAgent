# MC-07A 实施计划（plan.md）——M19 查询+开发机默认入口 20/20（只读盘点产物，planning_only）

身份：session-5cb03aa6…（lead，pro，yijing/glm-5.3）。actual24。门：MC-06B 签收 `aa794efe…`+Flash33 `c392222f…`+**M19_ADOPTED_FACT_BINDING_V1 `67078697…`**+scope `f5322b22…` 复验一致。配套：[metric_wiring_matrix.json](metric_wiring_matrix.json)、[source_ownership_proposal.json](source_ownership_proposal.json)、[Temp readonly_probes](../../../Temp/mc_author/MC-07A/readonly_probes.json)。

## 1 实际入口与能力图（实测/源读）

| 层 | 实际载体 | 状态 |
|---|---|---|
| 旧默认 demo（回退基线） | `scripts/smoke/commerce_api_serve_cohort_v3.py`（port 8772，ns `output/commerce_cohort_v3/_system`）→ `services/commerce_production_v3.py`（VARIANT=commerce_api_cohort_v3） | **监听存活 pid=33352**（只读实测；通用路径 404——精确路由面实施批从源枚举，不猜） |
| 统一面（本批接线目标） | `api/unified_app.py`（127.0.0.1:8774 单进程单 worker；启动绑定 U1-00 selected_binding SHA fail-closed）→ `api/unified_router.py` → `services/unified_runtime.py`（UnifiedRuntime=CommerceAnalysisCapability+GlobalExecutionDispatcher spaces：commerce/knowledge/research） | 源读核验；本轮未启动新进程/未发持久化 POST |
| 原 DeepAgents 面 | `api/server.py`（POST /api/task→run_deep_agent；database_query/network_search/knowledge_base 子代理） | 保留不动 |
| 20 指标 spec 权威 | `services/metrics_registry.py`（validate/generate；`config/metrics/commerce_metrics_v1.json` ch7 M01-M20 全枚举） | 只读 |
| 候选 11 查询 | `services/commerce_metric_expansion/{engine,catalog,cli}.py`（v1-v4 profile；--help 实测） | 独立 CLI——**未接任何默认面** |

**8/20 根因**：8772 cohort v3 仅内置 core8；候选 11 只在独立 CLI；统一面 commerce space 未接 engine/catalog；M19 事实 READY 但缺查询模块/注册/路由/UI。

## 2 20 指标接线（详见 wiring matrix）

core8（M01/M02/M04/M10/M11/M13/M15/M16）= 新 DW 等价复用（engine 重写对 514 库，与 cohort 旧值等价验收）；已签 11 = v5 沿用+统一面注册；M19 = 新查询层（§3）。**统一 provider=engine+SELECT-only 守卫不弱化；结果统一契约含 SQL 溯源；20 项真实路由出指标卡才算 20/20。**

## 3 M19 运行设计（唯一绑定）

模块 `m19_query.py`：装载即校验 `M19_ADOPTED_FACT_BINDING_V1.json` 物理 SHA（`67078697…`），固定 tuple（`…_m19v1`.`dwd_rt_rc2_0b5eedc0ffee`/run `0b5eedc0ffee`/source `rules_v2`/rules `2127d8d5…`/父 DV+manifest）——绝不 glob READY/不用旧 0dd/模拟；错误 source/身份/维度/SQL **连接前拒**。S1-S4（share scalar/month=各主题 DISTINCT 键÷同窗同 source 已分类 DISTINCT，多标签和可>100%；coverage 单列=已分类/全部资格，资格 0→NULL、资格>0 且分类 0→0.0；月分母=窗口∩当月；提交日）。结果带 fact_binding_sha/rules/run/upstream/计数/sql_sha/空约定+「rules_v2 非人工 gold、未识别≠无投诉、无 precision」声明。展示条形/表，禁归一化饼图。已签事实值（5391/5079/8 主题/June 139-147/rowset `17979475…`）按 SHA 作期望锚复用。

## 4 本机数据/知识组合与切换

父库固定 `commerce_dw_cand_514423729791`（DV 514…/manifest `bba39105…`）——core8 与新增 12 同版本，禁混旧 b1bc。KB：按 DV-04 root 采纳（`54329d3f…`）复用既有 M4/KB 绑定与双态工件，最小验证组合=来源/索引/版本三核（实施批只读核验后列差集）；核心 28/800 与有效评论扩容各自分母不合并。hosts 临时方案按已约定**有条件使用**（未来真实向量化/检索通过与恢复手册入 MC-07B 验收）；不把未测网络写成已修；本轮零网络/KB 改动。8772 为回退基线不重启；新 bundle=独立新进程/端口联调（统一面 8774 已绑定），受控默认切换+显式回退点（切换脚本幂等可回退，实施批定义）。

## 5 所有权（详见 proposal）

演进（需字节见证）：engine/catalog/cli/unified_router（或新增 adapter 替代 router 改动——二选一呈 root）。新增：m19_query/core8_legacy_sql/unified_metric_surface/v5 catalog/3 测试模块/MC-07B 文档。**不改**：原 645 其余、旧 67 断言、commerce_metrics_v1.json、两 m19 config、v1-v4 catalog、8772 基线、全部历史审批。治理门禁归 root。

## 6 实施与验收任务包（Pro25 直接可派）

- **T1 绑定与骨架**：新增 m19_query+绑定校验（负向：错 source/rules/run/父身份→连接前具体码）；单测先行。
- **T2 core8 等价**：core8_legacy_sql+engine 注册；对 514 库与 8772 cohort 旧值逐指标等价（窗口抽样含六月）；差异>容差即 fail 修口径。
- **T3 M19 验收**：scalar/month/full 窗（期望=已签值锚）/June（1428/139/147）/空集约定（资格 0→NULL；分类 0→share 零行+coverage 0.0）/多标签和>100% 样例/绑定负向。
- **T4 v5+统一面**：catalog v5（20 项）+unified_metric_surface+路由+指标卡/结果/SQL 溯源；`--profile v5` CLI 回归 11 项值一致。
- **T5 默认切换与回退**：新 bundle 独立进程/端口联调；受控切换+回退演练（8772 全程不动、pid 前后一致）；必要真实知识联合问答冒烟。
- **T6 收口**：局部回归=变更面；完整 48 集中发布候选跑一次；报告/清单/停写交同 Flash35。
- 失败处理：任一步 fail 保留证据停写报 root；回退点=每步前的字节见证+独立新增文件可直接移除。

**边界**：planning_only=true；不塞 Marketing Funnel/持续补采/HA/复杂前端/人工金标（须真实人员）。
