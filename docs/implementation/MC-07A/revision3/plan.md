# MC-07A revision3 计划（plan.md）——真实接缝与 DW/KB 配对方案修复（planning_only）

身份：session-5cb03aa6…（lead，pro，yijing/glm-5.3）。actual26。门：Flash34 fail（`c00e7d4f…`）+root 拒收（`65680fbf…`）+explorer 建议（`1bcc90de…`，非授权）复验一致；前两轮文档字节保持。配套：[actual_interface_map.json](actual_interface_map.json)｜[metric_wiring_matrix.json](metric_wiring_matrix.json)｜[source_ownership_proposal.json](source_ownership_proposal.json)｜[commands.json](commands.json)｜[plan.json](plan.json)。

## BLOCK-1 闭合：真实可达 planner→执行器（五新模块版本化链）

- **实测硬接线**：CommercePlanner.knowledge 仅 `_kb_block` RAG 参考（`.query("method",question,top_k=3)`）；schemas.py（`883c44ef…`）双链 Literal+枚举 gate；graph.py:167（`6565899f…`）`run_commerce_graph(question,task_id,*,runtime,planner,knowledge,checkpointer,thread_id,observer,cancel_check,fns,app,out_dir)`——**fns/planner 即真实接缝**；adapter `self.runner` 自定义分支不传 planner（弃用）。
- **新链**：`metric_contracts`（metric_query_v1 契约+validate——独立 schema 不改旧冻结）→ `MetricPlannerRouter`（**同一 BoundedChargedCommerceModel/budget/deadline 原位包装** `_build_planner` 产物；旧意图原样委托）→ `metric_graph`（metric 节点经 fns 注入；state/checkpoint/cancel/observer/out_dir 全复用）→ `commerce_metric_bridge`（snapshot 绑候选 manifest `bba39105…`+M19 fact binding `67078697…`）→ **adapter 装配点**（两处最小演进）。M01/M05/M19 完整 payload/过 gate/结果路径见 interface_map。

## BLOCK-2 闭合：DW/KB 配对（实测清单）

- **KB 实况**（current.json 读取）：`commerce-m5-kb-v1`/release_seq 4/**data_version=b1bc516f…（非 514）**/28 条目（schema12+metric11+method5）+m4_index 800（`b80e9cc0…`）；gate open/manifest 三方过。
- **配对规则（呈 root 批）**：数值层全绑 514（FactRef）；KB=方法论/schema 参考层（b1bc 锚显式映射）；KB 514 重发布+真实检索/embedding（hosts 条件方案）留知识扩容批——未测不写已修；28 与 800 分母独立。
- **候选面实测**（cand_views_probe.json）：514 库=3 M4 视图+基表，**无 D07 视图**。

## core8 三分后端（matrix 20 行修正）

M13/M15/M16=CandClient cand 模板直用；**M01/M02/M04/M10/M11=已签 D07 定义**（`d07_category_monthly.sql c424b0f0…` 等）**→514 基表只读映射**（同过滤改写+对 8772 旧值逐指标等价；不从 ch7 发明）；11=engine v5；M19=m19_query。DDL 仅作 fallback 另批。

## 结果卡与数值治理

`unified_metric_projection`（新）承载 metric FactRef（fact_id/定位器=SQL sha+行位/单位/窗口/filters/来源域 `metric_surface_v1`/DV 514）→ `_with_guard`（runtime `d001f0fa…`）与 `verify_fact`（fact_guard `38a2ebb6…`）两受管源最小扩展——数值校验不绕过；M19 多行/百分比/coverage/月分母均成可校验 fact；报告落盘≠聊天通过。

## 任务包 T1-T6（plan.json：文件/验收/回退）

契约链→m19_query→core8 适配→v5+graph/bridge→装配+投影+guard+GET 面→联调（版本钉住/KB 冒烟/8772 不变/局部回归）。完整 48 留发布候选。

## 披露（如实）

rev1 404 猜测/rev2 knowledge 注册与 15 模板覆盖两错误方案均保留原文；本轮实测 KB b1bc 绑定/候选无 D07 视图为新发现；"Pro26 实施"被本轮取代（不自获写权限）。
