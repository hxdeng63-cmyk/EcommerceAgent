# C09 统一入口联调、V2 非破坏性修复与回退核查清单

> 状态：离线设计与核查清单已就绪；真实联调与候选冻结须等待前置 **C04（42,687 条全量评论核验）** 与 **C06（六类知识合并独审）** 完成后再按授权启动。

## 1. 两个历史展示缺陷的非破坏性 V2 修复方案

为严格遵守 V1 MC-07F 10 个文件及 C07 45 个 `root_dependencies` 的字节锁定约束，不在原地修改 `services/commerce_bundle_runtime.py`、`api/unified_router.py` 或 `services/unified_metric_fact_guard.py`，而是通过新增包装层 [services/commerce_unified_surface_v2.py](../../../services/commerce_unified_surface_v2.py) 承接展示投影：

| 缺陷项 | V1 现状（字节锁定） | V2 非破坏性方案 | 事实护栏与回退兼容性 |
| --- | --- | --- | --- |
| `/api/unified/metrics` 顶层覆盖度 | 顶层硬编码 `local_default_metric_coverage="8/20"`，仅嵌套 `default_bundle` 显示 `20/20` | `project_metrics_status_v2(base, default_bundle)`：仅当嵌套组合同时满足 `default_active_for_new_conversations`、`default_tuple_ok`、`readonly_ready`、`default_activation_root_approved` 且为 `20/20` 时，才投影顶层 `20/20` 与 `default_activated=true`；否则如实回退 `8/20` | 保留 `legacy_top_level_coverage` 审计字段；回退到 inactive 时自动恢复 `8/20`，零原地修改 |
| M18 (`payment_type_share`) 摘要单位与标签 | 摘要沿用 `ratio` 单位与“品类”维度标签 | `format_metric_summary_v2(surface, raw_summary)`：仅在展示层将 M18 的“品类”映射为“支付方式”，并将分子/分母金额后缀标注为 `BRL`，保留占比 `ratio` | 完全不修改 `surface["unit"]=="ratio"`，100% 满足 `unified_metric_fact_guard.py:139` 强校验 |

## 2. 联调前置核对（开工必检）
1. 核对前置签收：`C04`（42,687/42,687 全量物理对账 + 独审 PASS）、`C06`（93 条 + 42,687 评论六类合并独审 PASS）、`C07`（已完成）、`C08`（V2 组合策略独审 PASS）。
2. 核对 B1、B2、MC-07E、MC-07F 既有签收记录与只读配置 `%LOCALAPPDATA%/CommerceAgent/doris514-readonly.json` 一致性。
3. 核对服务进程：`http://127.0.0.1:8774/healthz` 返回 `ok=true`、`workers=1`、`active_business=0`。

## 3. 真实业务联调核查项（8 工具 + M01–M20 + 六类知识）
- **8 个分析工具**：ABC 品类/商品/卖家、RFM 分层、客群留存（Cohort）、异动扫描、销售拆解、物流差评归因逐一实测，核对报告落盘与图表/证据引用。
- **M01–M20 二十项指标**：核对指标口径、小数精度、去重订单数与 `project_metrics_status_v2` 顶层 `20/20` 投影。
- **重点回归样本**：
  - `RT-03`：核对 SQL 指纹、数值与报告一致性。
  - `MT-04`：核对多轮追问上下文承接与 SQL 指纹。
  - `M16` & `M18`：核对指标数值与 V2 摘要展示（M18 展示“支付方式”与 `BRL` 金额，事实护栏全绿）。
  - `CE-03`：核对跨模块/异常边界与拒答证据。
- **六类知识检索**：`Schema_KB` / `Metrics_KB` / `Analysis_KB` / `Business_KB` / `Reports_KB` / `Reviews_KB` 均命中正确 Top1 与引用，且低相似度（如 `0.24`）无答案对照被 `commerce_knowledge_retrieval_v3.rerank_and_gate` 明确拦截。

## 4. 组合切换、回退、切回与会话韧性演练
1. **停写与盘点**：确认 `active_business=0` 后停服，核对旧会话 pin 与谱系文件 SHA-256。
2. **V2 组合绑定与激活**：按 C08 策略绑定真实元组（Doris DW + `commerce-kb-514-v2` + `kb514_reviews_m6v2` 42,687 + 冻结代码 SHA），经 `Gemini Neon (High)` 独立审核后执行受控激活。
3. **新旧会话隔离**：验证旧会话保持原有 pin 不被强制迁移；新会话默认使用 V2 组合。
4. **断线恢复与取消**：验证任务运行中断线重连、REST 事件补发、任务取消与服务重启后遗留任务转为 `interrupted`。
5. **回退与再切回**：
   - 执行回退至 inactive（保留旧 53 条知识库与旧 800 条评论索引可用性），核对 `/api/unified/metrics` 如实回退显示 `8/20`。
   - 再次切回 V2 组合，复核 2 条真实业务请求（数值 + 知识）与 0 错误后冻结发布候选。
