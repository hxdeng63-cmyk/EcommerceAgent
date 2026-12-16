# MC-07A revision2 执行报告（人读版）——六缺口补齐（planning_only）

- 身份：session-5cb03aa6-a334-4544-8668-8f3db16b5a6b（lead，pro，yijing/glm-5.3）。actual_turn=25。
- 门：root 预检拒收（`108a1a28…`）+首轮封存（`89301916…`）复验一致；首轮工件**字节保持**；Flash34 从未派发（非审批 fail，不换人）；M19 事实绑定（`67078697…`）保持不重测。**零源/DB/服务/网络改动。**

## 六缺口闭合（证据见六个交付件）

1. **聊天调用链**（[actual_interface_map.json](actual_interface_map.json)）：八段 path:line+SHA——ask→runtime→adapter(:112/:126/**:140 knowledge 装配点**)→planner(:152)→production_v3(:41)→surface→MonthlyAnalyzer/M4 模板→**D06 active 视图**。M01 卡点=active 非 514；M05 卡点=chat 无 metric 工具；M19 插入点=commerce_knowledge 工具面+router 单条只读 GET。编排/预算/会话治理保留。
2. **所有权**（[source_ownership_proposal.json](source_ownership_proposal.json)）：严格 existing/new 结构；5 演进（本轮实算 SHA）+8 新增；`commerce_metric_expansion` 纠正为 **MC-owned**；首轮二选一已定夺（router 最小 GET+knowledge 工具双最小面）。
3. **core8 复用**（[metric_wiring_matrix.json](metric_wiring_matrix.json)）：**CandClient+DV-02 已签 cand 模板**（15 个，差异仅 `{CAND_DB}` 身份注入，SQL 零发明）；20 行逐指标实际口径/粒度/维度/输出（源码注记引用）；11 候选 CLI 口径不动。
4. **命令与健康**（[commands.json](commands.json)）：`/healthz`（router:190 源核）替代首轮 6 个 404 猜测；8774 当前无监听如实；启停边界=仅自有 8774；8772（pid 33352）不碰。
5. **DW/KB**：DV-04 采纳+`commerce_knowledge.load_state` 接口+两阻断在案（hosts DNS/发布器联调——未测不写已修）；core8+12 同绑 514 禁混 b1bc。
6. **任务包**（[plan.json](plan.json)）：T1-T6 文件/依赖/验收/回退；完整 48 留发布候选。

## 披露（首轮不足如实保留）

6×404 健康路径猜测；§4 父库漏 g 笔误（旧件不改）；二选一悬置；MC-owned 分类错误；Pro25→本轮取代（不自获源写权限）。

**状态**：planning_only=true；M19 query=false；候选 11；默认 8/20；blocking_findings=[]。清单逐项实算后停写，交同 Flash actual34 首次审；过审后 root 归档→Pro26 实施→Flash35 验实施。
