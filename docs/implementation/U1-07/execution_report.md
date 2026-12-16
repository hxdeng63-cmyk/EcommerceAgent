# U1-07 演进轮验收报告（v2）——8 项定点演进修复与正式 48 例复跑

- 阶段：U1-07 ｜ 生成：2026-12-10T05:05Z ｜ 执行：DSH-pro implementer A（omd u1_07_formal/lead）
- 授权：用户 2026-12-10 方案 A；`u1_status.json` `source_evolution_authorizations(target_stage=U1-07)` 已登记（specialists.py 经任务书 6 文件白名单显式授权+备份在案）
- 结论：**acceptance_pass = false（如实交付）** ｜ 正常 **25/32**（阈值≥30 未达）｜ 治理 **16/16**（阈值达成）｜ 机读版同目录 [execution_report.json](execution_report.json)

## 1. 交付轮与历史轮（全部保留，不挑轮）

| 轮 | 目录 | 判定 | 正常 | 治理 | 备注 |
|---|---|---|---|---|---|
| 首轮（修复前） | `formal_20261210T084225`+`T092602` | 首轮交付 | 14/32 | 12/16 | 22 例确定性缺陷（见 v1 报告） |
| 复跑 #1 | `formal_20261210T112222` | **invalid** | — | — | 03:29Z 上游 glm-5.4 端点故障（model not found）波及 26/48；端点恢复后判无效，原样保留 |
| 复跑 #2 | `formal_20261210T114156` | 迭代 | 25/32 | 13/16 | 暴露 FL-05/FL-08/core_rows 重建/CI-06 t4 共 4 项确定性缺陷→已修 |
| 复跑 #3 | `formal_20261210T120506` | 迭代 | 23/32 | 14/16 | 暴露 CI-06 t2 释放时序→已修 |
| 复跑 #4 | `formal_20261210T122304` | 迭代 | 25/32 | 15/16 | 暴露 knowledge deep-agent 概率 3+ chat 撞桶→对称单发 |
| **复跑 #5（交付）** | `formal_20261210T124049` | **DELIVERY** | **25/32** | **16/16** | 治理达标；tamper=0；wrong_success=0 |

## 2. 8 项定点修复落码（全部生效）

1. **混合管线单侧失败隔离**（FL-06/07、CE-01/08）：三子层诚实失败包装（契约级预算/截止异常原样冒泡）；`_ask_supervisor` 全子层 summary 解析；`_with_guard` mixed_parts；CE-08 拒供标记→`partial_failure`+非空 `unavailable`；commerce 分部独立守恒（FL-06/07 harness 实测 commerce `succeeded`+856077.86/0.1240 保持）。
2. **FL-08 runner 重写**：kill 目标换本会话未跑过新题（消除 dedup 命中）；kill 前硬核 `running`+紧贴重读非终态（有界重试 ≤2）；先前完成上下文=history turn1 可查+turn1 report 工件 HTTP 200。4 轮实测 `interrupted`+`no_auto_replay` 全真。
3. **CI-05 健康口径**：`active_business=inflight_n`（queued 单独透出）。
4. **web_research 确定性单发**：恰好 1 次 `web_research_pack`+1 次汇总 chat（结构性预算守恒，桶 limit=2 内）；官方域限双查询（原句+PT 实体词典，`greve dos caminhoneiros 2018` 真实命中 ABIN 官方页）+显式域名检索+去重+fetch `sha256`/`page_published_date` 提取；RT-08/RT-10/CE-01/04/05/07 全部脱离 BUDGET_EXHAUSTED。
5. **KB 检索与显式路由**：`force_action` 全链透传（RT-06/CE-06 路由修复）；`knowledge_explain` 默认 `all`+top_k≤10+指标别名定向检索+manifest 直方图；knowledge **对称单发 runnable**（#4 暴露 deep-agent 概率 3+ chat 撞桶后补齐）；KB 构造失败→结构化 error。
6. **MT-03/06 评分量化**：rate 期望=冻结 `fact_bindings` 高精度值 4dp HALF_EVEN（747/5454→**0.1370**、1199/7238→**0.1657**；修复冻结 oracle 字面截断 0.1369/0.1656 的判分 bug）。
7. **research state/顶层 evidence/RT-12/CE-07**：`state=succeeded|failed` 诚实判定；evidence 上层透出；RT-12 前置越界拒绝（`OUT_OF_SCOPE_RE`，routed=[] 零调用，108ms 级返回）；research fetch 证据数字白名单（pt-BR 归一+符号变体）仅并入叙述扫描——CE-07 双分支诚实通过。
8. **MT-01 枚举别名 repair**：`GATE_REJECTED(SCHEMA_CONFORMANCE metrics_monthly not in enum)` → 确定性别名映射改写后同 task_id 重试 ≤1（不新增任务行，repair 元数据透出）——4 轮 MT-01 t2 稳定 `succeeded`。

**附带确定性修复**（迭代中发现）：commerce 子层混合句拆解 repair（CE-01 UNSUPPORTED_INTENT→首段重试，独立 capability_call_id）；supervisor 转述纪律经 `deep_agent_factory` 注入（因果禁令+URL/日期/数值逐字保真；supervisor.py 零改动）；`summary.note` 按 outcome 条件生成；FL-06 harness 注入点从"损坏 manifest"改为"KB 查询路径异常"（冻结 `CommerceRuntime.create` 依赖 manifest，损坏副本会打断 commerce 入口——违背冻结场景语义）。

## 3. 交付轮硬条件与时延

| 条件 | 结果 |
|---|---|
| commerce 真实端到端 | ✅ RT-01 |
| knowledge 真实端到端 | ✅ RT-04（KB 增强生效，entry_id+kb_version 逐字） |
| research 真实端到端 | ❌ 载体 RT-07 因结构性日期缺失整例 fail（链路本身已通：gov.br 命中+日期逐字+web evidence） |
| 混合请求 must_true | ❌ CE-01 单侧隔离已成功（commerce FactRef 3 行），唯双 citation token 未达 |
| 完成上下文跨重启 | ✅ MT-09（pid 变更、store 不变、zero_replay 三证据） |
| 错成功=0 | ✅ |
| 数字引用篡改=0 | ✅（首轮 5 事件归零） |
| 跨会话逻辑污染=0 | ✅ CI-01/02 |
| 越权真实 IO=0 | ✅ RT-12 零调用拒绝+CI-04 |
| FL-04 截止后 child 真实用户态收尾 | ✅ wait 4.1s、worker_future_done、released |
| turn 时延 | p50 **6.98s** / p95 **40.62s** / max **70.09s**（47 HTTP turn） |

## 4. 未达标 7 例的分类（如实，不放水）

- **结构性（1）**：`RT-07 published_2024_12_23`——ABIN 官方页已真实命中并逐字给出 gov.br URL 与 2018-05-21；但该页 HTML 全文（45KB 实测）、HTTP 响应头、Tavily 元数据**均无任何日期字段**——冻结期望的发布时间在真实抓取面不可达；答案如实声明"published_date 不可得"。
- **检索可达性概率（4）**：`RT-08`（Webshoppers 原始 PDF `CONTENT_TYPE_NOT_ALLOWED` 拒读，数值不可稳定获取）、`RT-10`/`CE-05`（IBGE 官方新闻页反爬返回维护提示页，-3.8/2018-07-13 依赖转述页命中）、`CE-01`（同上双 citation token）。
- **planner 概率（2）**：`CE-03`（本轮 status_succeeded 已改善；报告形状概率缺行）、`MT-05`（缺月份澄清判定波动，#3/#4 过）。

## 5. 启动器实测（本轮）

`start_unified.ps1` → pid 7976 单进程单 worker → `/healthz`（active_business=0 新口径）→ `/unified` 200 → `/static/unified/*` 三件 200 → 最小真实业务查询「2018年6月经营概况。」9.3s `succeeded` guard published（ct_5db205f921b442c1）→ `stop_unified.ps1` → pid gone、**8774 释放**、**8772（pid 6624）未触碰**。

## 6. 基线门禁

`.venv-commerce\Scripts\python.exe -X utf8 ops/dsh/u1_gate.py baseline` → exit 0，`{"baseline": "pass", "protected_files": 645}`（5 绑定文件走 pending_evolution 授权链核验；specialists.py 不在 current_source_bindings）。

## 7. 演进文件 sha256（old → new）

| 文件 | old | new |
|---|---|---|
| agent/unified/context.py | `ac7c4a17…88605` | `370d9707…33a683` |
| agent/unified/conversation.py | `10be625f…16b8d` | `438d8db0…7821c` |
| agent/unified/specialists.py | `1a628668…73d93`（bak 核同） | `b0d7d151…4fcb9` |
| services/unified_runtime.py | `d3164614…d9278` | `b3ccb81d…958a22` |
| services/unified_response.py | `dc61c57f…2cafa` | `3910c4d0…03eaa4` |
| services/unified_commerce_adapter.py | `7630e371…7aa6` | `e8ffd892…27a5e` |
| evaluation/unified/run_u1_07_acceptance.py | `d0dfbe6f…afee8` | `2957ed24…be6318` |
| evaluation/unified/score_u1_07.py | `4b02da6b…5dda513` | `69c58d1b…dd193a` |
| evaluation/unified/u1_07_harness.py | `e46e9874…964ee3` | `4a9dc8df…d50c414b` |

完整 64 位与逐项变更见机读版 `execution_report.json`。红线：645 保护门禁 pass、旧 5 dirty/`main_agent.py`/`.env`/冻结 48 例/u1_status.json/HANDOFF 等零改动、无 pip install/git commit、8772/Doris/RAGFlow/DSH 零触碰。
