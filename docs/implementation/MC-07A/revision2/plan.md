# MC-07A revision2 计划（plan.md）——只读方案补齐（六缺口闭合；planning_only）

身份：session-5cb03aa6…（lead，pro，yijing/glm-5.3）。actual25。门：root 预检拒收 `108a1a28…`+首轮封存 `89301916…` 复验一致；首轮工件字节保持；**Flash34 从未派发（非独立审批 fail，不换人）**。配套：[actual_interface_map.json](actual_interface_map.json)｜[metric_wiring_matrix.json](metric_wiring_matrix.json)｜[source_ownership_proposal.json](source_ownership_proposal.json)｜[commands.json](commands.json)｜[plan.json](plan.json)。

## 1 真实默认聊天调用链（path:line+SHA 全在 interface_map）

`POST /api/unified/ask`（router:76）→ `rt.ask`（runtime:441；预算:454/会话:349/dispatcher cap2:300）→ `CommerceAnalysisCapability.submit`（adapter:196）→ `_effective_runner`（adapter:112→126 `production_runner_v3`，planner=`build_v3_planner`（policy_v3:152），knowledge 装配点 **adapter:140**）→ surface_v2/v1 → `MonthlyAnalyzer`+M4 模板 → **D06 active 视图**。**M01 实走**：月销额=ads_v_sales_overview/dws（active 库）——卡点=与 514 候选不同版本。**M05 实走**：仅 CLI 可达——卡点=chat 工具面无 metric 工具。**M19 插入点**：`commerce_knowledge` 注册 `metric_query`（经 adapter:140 既有接缝进 planner）+router 单条只读 `GET /api/unified/metrics`。编排/预算/会话/证据治理全保留；不新建 REST 端点冒充聊天 20/20；DeepAgents 面保留不动。

## 2 所有权（严格结构见 proposal；全部本轮实算 SHA）

演进 5 件：commerce_knowledge（58a8c674…）/engine（a2ffcb7e…）/catalog（3e7fd7b5…）/cli（4409f008…）/unified_router（ab6450d6…）——均最小改动+字节见证；新增 8 件（unified_metric_surface/m19_query/v5 config/3 测试/MC-07B 文档）。**不改**：原 645 其余（core8 经 CandClient 复用而非改 surface/monthly 链）、旧 67、8772 基线、历史审批。首轮两处纠正（MC-owned 分类/二选一定夺）已披露。

## 3 core8 复用与 20 行矩阵

复用基座=**CandClient（m4_doris_client_cand.py：CAND_DB_RE+manifest 一致+sql_guard 白名单）+services/sql/cand/*.sql（DV-02 已签 15 模板）**——差异仅 `{CAND_DB}=commerce_dw_cand_g514423729791` 身份注入，SQL 零改零发明。20 行矩阵（matrix）逐指标实际口径/粒度/维度/输出形状（含 M10 可比性 policy/M11 分母定义/M13 排除 8 单/M15/M16 全局模板等源码注记引用）；11 候选 CLI 口径枚举不动；M19 沿 S1-S4+唯一绑定。

## 4 命令与健康（commands.json）

已核：`/healthz`（router:190——替代首轮 6 个猜测 404）；8774 启动命令（binding fail-closed；当前无监听如实）；CLI 现参数。新增：v5 CLI/GET 面/默认聊天验收/新测试。启停边界=仅自有 8774；8772（pid 33352）/Doris/RAGFlow/DSH 不碰。

## 5 DW/KB 组合（interface_map.kb_dw_bundle_refs）

DV-04 采纳（54329d3f…；224 文件验证）；KB 栈=commerce_knowledge.load_state+corpus/ragflow transport——按签名复用；两阻断在案（容器侧 embedding DNS hosts/发布器联调）——本机 hosts 条件方案+未测不写已修；core8+12 同绑 514（禁混 b1bc——active 仅 8772 基线内部）。实施批只读核验 KB index/version 对 514 配对差集后列真实验证项。

## 6 任务包 T1-T6（plan.json：文件/依赖/验收/回退）

T1 m19_query+负向测试→T2 core8 等价（CandClient）→T3 v5（catalog/engine/cli 演进）→T4 工具面+GET 路由+20 项聊天/卡/溯源→T5 联调（8774 自有实例/版本钉住/KB 冒烟/8772 不变）→T6 局部回归+报告（完整 48 留发布候选）。失败保留证据停写；回退=字节见证+新文件移除。

**披露**：首轮 404 猜测/§4 漏 g 笔误/二选一/分类错误/Pro25→Pro26 取代——全部保留原文如实。
