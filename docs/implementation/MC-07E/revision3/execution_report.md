# MC-07E/revision3 执行报告 — 闭合 review2 拒收项 R2-B1/R2-B2（真实 knowledge 消费者）+ 测试隔离

- stage：`MC-07E/revision3`；producer_session：`session-b99909a4-f626-4589-ad20-0b92c54829a8`；actual_turn=15；self_approved=false；ready_for_review=true；stopped_writing=true
- scope `3d964eec…`/拒收件 `0a708f46…`/旧字节 manifest `f1e57173…` 匹配；**仅 4 文件**（specialists / runtime / 两个测试）全改；其余 8 源与 KB reader/publisher/selector/namespace 原字节不动；U3 ledger/root 指针未写。零 DB write/ACL/profile/网络/服务/默认激活/git。

## 复现（peer r2 只读；驱动在本批 Temp 重写、输出重定向）
- **R2-B1**：`knowledge_explain` 正常成功检索后无条件读 `k.manifest`；已签 `CommerceKnowledgeV2` 只有 capabilities/pointer/query/rf/state → `AttributeError` 炸轮。
- **R2-B2**：runtime 传播完整 identity `legacy:<pin_sha>` 但 legacy 跳过 preload；`_knowledge()` 只认 `None/'legacy'/'legacy:'` → `KNOWLEDGE_BUNDLE_NOT_LOADED` → **0 次检索**、answer 为降级回执。
- 旧 36/81 测试曾掩盖：只捕获 identity 不断言 turn 结果；检索降级提前返回仍 `action=knowledge`。

## 修复与证据（真实 rt.ask；本地 transport stub；零 HTTP）
| 项 | 修复 | 证据（独立冷进程） |
|---|---|---|
| **R2-B1** | `_verified_entries_for_histogram(k)`：旧 `.manifest['entries']` / V2 `.state['entries']`（load_bundle 验证的真实 released entries）；皆无→[]；不加属性、不伪造、不降级 | kb514 turn：action=knowledge、tool 1 次 `commerce-kb-514-v1`/2 条/`{metric:1,schema:1}`、无 degraded/error；evidence 由 pin；rf_retrieve=2 |
| **R2-B2** | runtime 同一 factory 路径 preload 两个 namespace 并以完整 identity 登记；`_knowledge(identity)`：先查注册表，未命中由**当前 turn contextvar snapshot** 经 `knowledge_for_snapshot` 构造登记；不一致→结构化拒 | legacy turn：action=knowledge、tool 1 次 `commerce-m5-kb-v1`/28 条/`{schema:12,metric:11,method:5}`、rf_retrieve=1（忠实 RF stub 由**真实** legacy manifest+bindings+format_chunk_content 构造，通过全部已签核验）；并发两会话：2 次 tool、两个版本、identity 各自、无 degraded |
| 共享 tool 路径 | 单发 / mixed / supervisor 均经同一 `make_knowledge_explain_tool` | single_shot 1 次 kb514；mixed（路由 stub `task→business_knowledge_agent`）tool≥1 仅 kb514 版本；supervisor（路由 stub）tool≥1 仅 kb514；unexpected=0。无路由 stub 时 supervisor 为 `out_of_scope_supervisor` 诚实拒绝（既有边界，非缺陷） |
| 重启/在途 | — | `test_restart_recovers_bundle_record` / `test_in_flight_owner_not_changed_by_switch` OK |

## 测试隔离（两路径均隔离+计数）
- `agent.unified.model.bounded_post_chat`（知识汇总）与 `BoundedChargedCommerceModel._call_once`（planner）→ 本地有界 stub + 计数；未显式允许 → `unexpected` 并使测试失败；不读 env key、不发请求。
- RF 经已签 `commerce_knowledge_release.make_client` 接缝注入忠实 retrieve stub（按 dataset 分区）。
- negative：`cold_unexpected_transport` 证明未允许传输可被检测。**全部 cold case unexpected=0、charged_call_once=0**；关键正向各在独立冷进程（`python -B`, `PYTHONDONTWRITEBYTECODE=1`, `PYTHONUTF8=1`）执行后再组合。
- 既有 pyc 未删除/覆写（本批触及模块无新 pyc）。

## 测试（实际计数）
新 **19**（assembly 11 + isolation 8）；受影响 legacy + coverage **95**（81 legacy + 14 coverage）；KB/selector 已签 **39**。复用 r2 同 SHA 证据：真实 20 Doris 入口/owner DW（本批 TestClient 20/20 复跑，**零模型传输**）、B1 线程、N1 coverage、N2 窗口、N4 planner hint——不重做全数仓/9CSV/原 48（RC）。

## 纠正
此前“旧全套零模型 HTTP”不成立：actual12/14 的知识/legacy planner 测试实际触达真实传输；本批以两路径隔离+计数纠正并保留该事实。非阻断 N-r2-1/2/3/4/5 照留边界（不改 guard）。

## 并行 KB（观察）
`commerce_kb_514` seq 1、gate open、53 条、manifest `83ec4d1f…`——**KB53 真实发布已 root 签收，非本批**。

## 状态
代码装配：knowledge 消费者 R2-B1/R2-B2 修复并真实路径验证；**真实默认激活=false**；默认 8/20；local_release=false；full_project=false；G4 root gate 未动。已停写，交同一独立 Pro next actual 4 复核；不自行进入默认激活或 M6。
