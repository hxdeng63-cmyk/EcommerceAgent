# MC-07A revision3 执行报告（人读版）——两阻断闭合（planning_only）

- 身份：session-5cb03aa6-a334-4544-8668-8f3db16b5a6b（lead，pro，yijing/glm-5.3）。actual_turn=26。
- 门：Flash34 fail（`c00e7d4f…`）+root 拒收（`65680fbf…`）+explorer 建议（`1bcc90de…`）复验一致；rev1/rev2 字节保持。零源/DB/服务/网络改动（只读 SHOW/GET/文件读）。

## BLOCK-1（chat 接线不可达）✅

实测：knowledge 仅 RAG 参考；schemas 双链 gate；`run_commerce_graph(graph.py:167)` 的 **fns/planner=真实接缝**；adapter `self.runner` 分支不传 planner（弃用）。方案（[actual_interface_map.json](actual_interface_map.json)）：**五新模块版本化链**——`metric_contracts`（metric_query_v1+validate）→`MetricPlannerRouter`（同一 BoundedChargedCommerceModel 原位包装，旧意图委托）→`metric_graph`（fns 注入；checkpoint/cancel/observer/out_dir 复用）→`commerce_metric_bridge`（snapshot 绑 manifest+fact binding）→adapter 两处最小装配。M01/M05/M19 全 payload/结果路径在案。

## BLOCK-2（DW/KB 配对缺失）✅

**KB 实测**：`commerce-m5-kb-v1`/seq4/**data_version=b1bc516f…**/28 条目+800 索引；配对规则呈 root 批（数值全 514/KB=方法论层；重发布+检索/embedding 留知识扩容批）。**候选面实测**（[cand_views_probe.json](../../../Temp/mc_author/MC-07A/revision3/cand_views_probe.json)）：514 库无 D07 视图→[core8 三分后端](metric_wiring_matrix.json)（M13/M15/M16 cand 模板；M01/M02/M04/M10/M11=已签 D07 定义只读映射+等价验收；DDL 仅 fallback 另批）。

## 数值治理

`unified_metric_projection`（新）+`_with_guard`（`d001f0fa…`）/`verify_fact`（`38a2ebb6…`）两受管源最小扩展——FactRef（SQL sha 定位/单位/窗口/来源域/DV）入既有校验链；报告落盘≠聊天通过。

## 所有权与任务包

[proposal](source_ownership_proposal.json)：7 演进（实算 SHA+依据；MC-owned 纠正保持）+13 新增+6 unchanged（含旧 M19 测试零改）。[T1-T6](plan.json) 文件/验收/回退完整；完整 48 留发布候选。

**披露**：rev1 404 猜测/rev2 两错误方案保留；KB b1bc 绑定与候选无 D07 视点为本轮新实测；"Pro26"被取代不自获写权限。

**状态**：planning_only=true、M19 query=false、候选 11、默认 8/20、blocking_findings=[]。清单实算后停写，交同 Flash actual35 复审；过审后 root 归档→Pro27 实施→Flash36 验实施。
