# U2-04 收口文档：当前统一系统真实边界（as-of 2026-12-11 U2-04）

## 1. 架构真实边界（不夸大）
- **1 Supervisor + 3 能力**：supervisor 路由 commerce_analysis_agent / business_knowledge_agent / web_research_agent（诚实失败包装，单侧失败不炸穿）。
- **Commerce**：原 compiled Graph + 只读固定 SQL 模板桥接（Doris ads_v_* 视图）；**非六库全量**。
- **Knowledge**：单发 knowledge_explain（KB 结构化失败探针诚实回执）。
- **Research**：真实 Tavily 多源 + allowed_fetch（SSRF 白名单/SSRF 禁面不变）+ **有限 7-doc verified source registry**（docs/implementation/U2-03/source_registry.json，逐字段自原件核验、SHA 绑定、白名单 doc_id 读取）；**不是 6KB 全上 RAG、不是 8 个独立业务 Agent**。
- **U2-04 NF1**：研究单发终消息=JSON 信封（answer+本请求结构化 sources）→ supervisor ToolMessage 可解析 → 混合路径 out["sources"] 直达 HTTP（local_verified=registry 引用含 doc_id/原URL/存档URL/contentSHA/发布/更新/事件期/采集/事实定位；web=检索原样不升级）。已交付来源的分部不因叙述诚实短语误判 PART_FAILED（CE08 真失败语义保持）。
- **未完成如实**：剩余 12 指标 / Funnel 入仓 / 完整六库 / 人工 gold / 生产化——full_project_complete=false。

## 2. 启动/回退（当前实际命令）
- 启动：`powershell -File ops/unified/start_unified.ps1 -Model glm-5.4 -ConversationsRoot <dir> -RuntimeDir <dir>` → 127.0.0.1:8774 单进程单 worker，fail-closed 绑定；healthz `/healthz`（pid+监听双核）。
- 停止：`powershell -File ops/unified/stop_unified.ps1`（核 pid gone + 8774 free + 8772 pid 6624 不变）。
- 完整验收：`.venv/Scripts/python.exe -X utf8 evaluation/unified/run_u1_07_acceptance.py --phase formal --model glm-5.4`（runner 自启自停自有 8774 实例+自管 namespace；外部占用则 PORT_CONFLICT fail-closed）。
- 回退：U2 四阶段源演进全部有 root 归档（runtime/u2_source_revisions/U2-01..U2-04/ + U2-03_pre_review1_source_snapshot/53件 + U2-02_pre_* 快照）；按归档字节回拷即回退，无全局配置/依赖变更。

## 3. 已批里程碑与剩余（诚实清单）
- 已过：U2-00 追溯 / U2-01 缺月澄清 / U2-02 品类贡献+期权威 / U2-03 研究证据补强（含 I-1 reviewed-evidence supersession 处置）——各阶段原 flash 独立 PASS + root finish。
- 本阶段：U2-04 NF1 来源透传关闭 + NF2 指纹版本附记 + 原 48 完整新轮（formal_20261211T002446）。
- 原技术 V1 提案原字节不改；新交付/对比骨架/下一步文档在本阶段 docs。

## 4. I-1 永久局限（保留）
U2-01 旧 fixture 文件原 a1c04729… 字节未找回；C23 事件专审（144dcd42…）批准 fresh 39149597… 为当前证据版本（20/20 重新执行，源 f49213dd… 不变）；root 仅一条 current binding 更新，旧 hash/签名不改、checker 不放宽、baseline pass。**不是原件恢复**；不是 Doris 业务原始数据丢失；旧 72 真实 raw 完整。见 runtime/U2-03_I1_recovery/resolution.json。
