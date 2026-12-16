# MC-07A 修订方案审（MC-07A-review-2）— verdict **pass**（两阻断真实闭合）

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`（CLOSED34 保留），本轮实际回合 **35**
- 作者会话：`session-5cb03aa6-a334-4544-8668-8f3db16b5a6b`，CLOSED **26**
- 报告：`docs/implementation/MC-07A/revision3/execution_report.json`
  SHA256 `6465df2dba4a0ee96e32f78350af2d7d6240f5f46db18ad7b2443af5f5d49e6d`
- 停写清单：`docs/implementation/runtime/MC-07A_stopped_manifest_r3.json`
  SHA256 `65b023427de5cc21152d28223ffc9bcc2fba6b78875d1c2e64fe2015bc0450cb`——**33 项逐一实算 0 缺漏**
- ownership：`44c58362…737d9`
- **判定：pass（方案足以准确派实现）**。`planning_only=true`、`implementation_started=false`、`m19_query_implemented=false`、`local_default_metric_coverage=8/20`、`local_release_approved=false`、`production_deployment_required=false`。机器可读版：同目录 `MC-07A-review-2.json`（严格唯一键；指纹键为真实相对路径、43 项值全实算纯 64 hex）。

## 一、BLOCK-1（chat 接线不可达）闭合——真实代码接缝核验

我方实读 `run_commerce_graph` 实际签名（含 **fns/planner/knowledge/checkpointer/thread_id/observer/cancel_check/app/out_dir** 全参数）与 `nodes.default_fns` **16 个真实键**（monthly_answer/logistics_*/kb_load_state/require_same/snapshot…）、planner_node 存在——fns 注入为既有机制，**无需独立 app/新节点覆盖**（旧图与 schema frozen 零改）。方案五模块版本化链（metric_contracts→metric_planner→metric_graph→commerce_metric_bridge→unified_metric_projection）讲清新 metric planner 调用 inner 方法链/同一 BoundedChargedCommerceModel 原位包装（计费不重复）/状态与 result 返回链；**self.runner 弃用**（不传 planner 丢预算链）如实；T5=adapter/_runtime/fact_guard 三受管源演进+projection 新+router GET——M01/M05/M19 **全 payload 实走**为验收（非仅 draft）；FactRef 入 `_with_guard`+`verify_fact`（source/id/组件/SQL 定位器/单位/window/filters/DV/manifest/数值不绕过）。

## 二、BLOCK-2（DW-KB 配对）闭合——显式 pending 不冒充

KB 实测（b1bc 绑定/28 条目/800 索引 `b80e9cc0…`/gate open/manifest 三方过）+**配对规则呈 root 批**：数值层全绑 514（FactRef）、KB=方法论/schema 参考层（b1bc 锚显式映射）、KB 514 重发布+真实检索/embedding 留知识扩容批——**commands kb_joint_qa 显式『映射待 root 批』**：未批不冒充已批（符合"root 未批准不接受口头例外"纪律）；"方法论层"不是无条件例外——数值层全 514 由 FactGuard 强制。

## 三、core8 三分后端与逐项映射

候选实测 **26 对象无 D07 ADS**（`cand_views_probe.json`：m4_v_*×3 视图+bridge/dim/dwd 表）；M13/M15/M16 cand 模板直用；M01/M02/M04/M10/M11 **D07 基准映射→对 8772 旧值逐指标等价（含六月）**，失败→DDL 提案另批不擅写；不把旧 b1bc/8772 结果当 514 后端或重写业务定义；20 指标 group/params 契约覆盖矩阵允许内容；M19 示例 measure 与 schema 白名单对齐（T1 契约校验）。

## 四、ownership/commands/钉住/回退

- **7 现有路径 SHA 我方实算全部相符**；类别依据真实（adapter=U1-02 接缝预留 runner/planner 注入+advisory 第 5 条显式装配点；runtime=U1-03/05；fact_guard=U1 数值治理；engine/catalog/cli=MC-02 起各 root adoption；router=U1-00+05）；新 13 文件范围可实现；原 645 不改；author grouped unchanged_refs 由已签 binding 补全为只读引用（非源改授权）。
- **commands**：既有/拟增区分、实际 POST /api/unified/ask 请求体、/healthz、unified_app --host --port fail-closed 启动；20 本机聊天/证据/负向/取消恢复/预算验证分层；完整 48 留 M6/KB 后发布候选。
- **session_version_pinning**=按 Router 委托路径行为定义（旧 conversation 原链、新意图新契约）；**switch_and_rollback**=adapter 装配点单点+三受管源字节见证恢复；8772 pid 33352 全程不动。

## 局限

- 本 pass 为方案审：通过=足以准确派实现；**不签**实现完成/M19 查询/默认 20/20/全项目；KB 配对规则仍 pending——实施批开工前 root 须明确批准或退回（逐文档/指标兼容依据须 root 审批，不因本 pass 视为已闭合）。
- 真实检索与本机恢复须未来实测；生产部署/生产 DNS 非本轮要求；人工确认需真实人员；更早已签链按 root 签名复用（未全量重哈希 11342）。
- 零写库/零服务启停/零网络修改；仅只读源码/文件/安全 SELECT/SHOW；未跑 32/67/48、未重建已签 M19 事实、未跑污染 canonical 的 Fake 脚本。
- 写入仅 `docs/implementation/reviews/MC-07A-review-2.{json,md}` 与 `Temp/mc_review/MC-07A/review2/**`；JSON 程序生成、严格无重复键、指纹键为真实相对路径、值全实算纯 64 hex。

**verdict=pass，STOP WRITING，CLOSED** —— root 归档精确 source 权限并派原 Pro26 实施（T1-T6）；实施后 Flash36 验证（M19 query/默认 20/20 真实接线）；KB 配对规则实施前须 root 批。
