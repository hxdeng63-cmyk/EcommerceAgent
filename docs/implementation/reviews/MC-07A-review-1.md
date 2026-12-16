# MC-07A 首次独立方案审（MC-07A-review-1）— verdict **fail**（chat 接线不可达 + DW-KB 关键依赖缺失）

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`（CLOSED33 保留），本轮实际回合 **34**
- 作者会话：`session-5cb03aa6-a334-4544-8668-8f3db16b5a6b`，CLOSED **25**
- 报告：`docs/implementation/MC-07A/revision2/execution_report.json`
  SHA256 `ab666f7cb9435190c4e9ad3f1b02eeddc382d625ed2732f01fa8e3ec01962d0d`
- 停写清单：`docs/implementation/runtime/MC-07A_stopped_manifest_r2.json`
  SHA256 `f62252fa142e7e8c18a6faf2a413ee347405f2868fd8ecc847ae2bb800593a22`——**34 项逐一实算 0 缺漏**
- ownership proposal：`291f9935…0ab0ab`；pre_review 拒收：`108a1a28…`
- **判定：fail（2 项方案阻断）**。`planning_only=true`、`implementation_started=false`、`m19_query_implemented=false`、`local_default_metric_coverage=8/20`、`local_release_approved=false`、`production_deployment_required=false`。机器可读版：同目录 `MC-07A-review-1.json`（严格唯一键；指纹键为真实相对路径、38 项值全实算纯 64 hex）。
- 说明：首轮作者24 仅 root 送审前拒收、我从未被派发——不称独立 fail。

## 一、核心裁决（root 预检关键待裁决点——我方实码独立核验）

**计划声称**『commerce_knowledge 注册 metric_query（经 adapter:140 既有接缝）进 planner→默认聊天答 M01-M20』。实码追踪结论：**不可达**。

| 环节 | 实码事实 |
|---|---|
| `agent/commerce/planner.py:152` | `knowledge` 仅存为 `self.knowledge`（CommerceKnowledge 实例）——无工具注册机制 |
| `agent/commerce/planner.py:202`（_kb_block） | **唯一消费点**：`self.knowledge.query("method", question, top_k=3)`——纯字符串语义检索（RAG chunks），返回 entries 文本作解释块 |
| `CommerceKnowledge.query` 源码 | KTYPES=("schema","metric","method") 白名单 + ragflow `retrieve()`——**无 metric_query 分发、无工具注册 API** |
| `commerce_planner_policy_v3.build_v3_planner:152` | 仅透传 knowledge 到 CommercePlanner——不创建执行缝 |
| `unified_commerce_adapter._effective_runner:112-140` | production_runner_v3→surface_v2→v1→MonthlyAnalyzer——**链内无工具执行循环**（M01/M05 实走即 core8 面） |
| `agent/commerce/schemas.py` | METRICS_MONTHLY(≤8)/METRICS_LOGISTICS 白名单仍限定 core8；QueryPlan 由 LLM draft+schema 校验生成 |
| `plan.json` 全文检索 | 无 tool_call/工具执行循环/执行机制——『注册工具』后没有任何调用点定义 |

**结论（BLOCK-1）**：注册 metric_query 进 CommerceKnowledge 实例不会让 chat 问句到达 metric 执行器——`_kb_block` 只消费其返回文本。T4 的 accept『默认聊天答 M01-M20』以该声明不可达；新 GET /api/unified/metrics 仅是页面卡，不能视为 chat 覆盖（作者自己也声明不冒充，但方案没有替代的真实接线）。
**修复要求**：方案补真实接线设计（三选一并明示所有权）：①planner/schemas/nodes 侧新增受控工具执行缝（QueryPlan 新 channel 或新 node 调 unified_metric_surface）；②adapter._effective_runner 包装层经 unified_metric_surface 解析 metric 询问；③prompt+schema 白名单扩展走完整 planner 契约。须写明调用点 path:line、函数签名、错误码、负向 factory0，并把真实所需文件（planner/schemas/nodes/adapter 等）与类别增补进 ownership proposal——现 5 演进清单不足以覆盖该接线。

## 二、第二阻断（BLOCK-2：DW-KB 差集缺失）

`kb_dw_bundle_refs` 仅给 `load_state` 名字与 DV-04 采纳声明，**未列 DW-KB 实际 profile/source/index/version 与 514 需要的批准映射/待做差集**（我方独立判定 dw_kb_gap_confirmed=true）。T5『知识联合问答冒烟』依赖该装载但关键依赖缺失——不可派发。
**修复要求**：补实际 bundle 清单（profile/source/index/version/加载参数）与 514 所需映射/差集；或明确 T5 中 KB 冒烟降级为已签只读引用并调整验收（须 root 认可）。

## 三、通过部分（独立核验）

- **chat_call_chain 八段 path:line 实码相符**；7 步 SHA 实算相符（unified_runtime 步为 manifest 实算声明）；monthly_analysis 步 SHA 字段夹带中文字样（NB-1 格式缺陷，实际前缀 a54b93a6b4dc 相符）。
- **ownership**：5 拟演进文件 SHA 我方实算全部相符；类别 MC-owned（auth=各 root adoption）vs U1 受管（router=U1-00）正确、未把候选模块说成 managed12；**M19 测试行 sha 占位（'见本轮 manifest 实算'）**——root 按 c208 冻结清单 93a3ea76… 实核且现字节相符，immutable reference 成立。
- **20 行矩阵**：core8 复用已签 CandClient+DV-02 cand 模板；候选 11 语义不改；M19 行合同=唯一 root binding（67078697…/0b5eedc0ffee/rules_v2）、share 分母=同窗 classified、coverage 分母=eligibility、月窗口交集/提交日/空集/多标签>1、条形表禁归一化饼图、锚=5391/5079/8 主题/June 1428/139/147/rowset 17979475…；无人工 gold/客观投诉率声称。
- **healthz/runtime**：/healthz 确在 router:190（首轮 404 猜测如实纠正）；8774 无监听如实、启停边界仅自有实例；8772 pid 只读观测；commands 当前已核/拟增区分清楚；T1-T6 可派发；planning_only 如实。
- 证据：[independent_adjudication.json](Temp/mc_review/MC-07A/review1/independent_adjudication.json)（脚本 `017202…` 见 fingerprints）

## 局限

- 本审批为方案审（planning_only=true）；不实施、不跑 48/旧 67/32 矩阵、不重扫已签 M19 5391、不重建/模拟 canonical。
- 零写库/DDL/DML/execute/服务启停/active/KB/重嵌/网络/hosts/代理/git；仅安全 GET/--help/只读源核。
- 生产 DNS/部署非本机前提；真实检索与本机恢复仍须未来实测；新旧会话版本钉住/8774 切换/8772 保持为实施批验收点。
- 更早已签 31/39 与历史链按 root 签名复用（未宣称全量重哈希 11342）；无凭据/原评论输出。
- 写入仅 `docs/implementation/reviews/MC-07A-review-1.{json,md}` 与 `Temp/mc_review/MC-07A/review1/**`；JSON 程序生成、严格无重复键、指纹键为真实相对路径、值全实算纯 64 hex。

**verdict=fail，STOP WRITING，CLOSED** —— 交原作者按 MC-07A-BLOCK-1/2 修订（补真实接线设计与 DW-KB 差集，增补 ownership）后由我复审；不替作者修改源码或方案；未过审不派发实施。
