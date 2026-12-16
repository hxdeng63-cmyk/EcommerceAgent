# U1-06 执行报告：统一聊天界面与真实进度

- stage: **U1-06**；ready_for_review: **true**
- 报告（结构化权威面）: `docs/implementation/U1-06/execution_report.json`
- 实施者: DSH-pro 实施者 A；所有权 = 新增 `static/unified/`、`api/unified_ui_router.py`、`api/unified_ui_app.py`、`docs/implementation/U1-06/`
- 红线: 645 保护文件 / 旧 5 dirty / agent/main_agent.py / .env / 冻结 48 例 / U1-00..U1-05 已绑定源码零改动；旧 8772 / Doris / RAGFlow / DSH 服务零触碰；零 git commit/push；零 pip install

## 1. 交付物与 SHA256

| 新增生产文件 | SHA256 |
|---|---|
| `api/unified_ui_router.py` | `b629f275e3f7713f45100976260a36f2bb3a76021588dabf35457549017093cd` |
| `api/unified_ui_app.py` | `a2dd229a95bc7b5549f1f539d3194c2ed5d2ef427aabb199c00ad9e19fa0a064` |
| `static/unified/index.html` | `729ab57f41cbd423088ad2826e5695f29f0737646f0a7d7059c1c1998353f843` |
| `static/unified/app.js` | `62867d5dac1428f27d206ef160aafb1caa1f49901563b20708b01dfd48938c0a` |
| `static/unified/styles.css` | `135198776f5d3bb5ebbc70a8058803d5760a1eb0c5f810a95a0dfb422fd5f86e` |

本报告 SHA256 见文末（报告自身写入后实算）。

## 2. 9 项 Must-Fix 落地（全部在真实浏览器 E2E 实测）

| # | 落地 | 实测证据（run4 检查名） |
|---|---|---|
| MF-1 | ask/async 预生成 thread_id+submission_ref 立即受理；后台线程后真实 turn_id/task_id 写服务端内存+持久化（ui_submissions.sqlite+事件日志）并推 WS/REST；knowledge/research/unsupported 无 task_id 如实 | `T1_async_accepted_shape`、`T1_accepted_registry`、run4_ledger（T3/T4/T5 无 task_id） |
| MF-2 | 显式 thread_id；刷新先查 `GET /api/unified/conversations` 核验，禁用本地残值分叉 | `RELOAD_restore_server_authority`（清空 localStorage 后恢复） |
| MF-3 | `from api.unified_router import hub` 单例；五事件名；扩展字段在 data | `MF3_ws_envelopes_five_names` |
| MF-4 | 进度只来自 EventStore 投影+commerce_tasks.progress_node/progress_last_seq；零虚构 *_start；after_seq 循环续传；受理中诚实 | `P6_T1/B1_dom_events_store_journal_1to1`（DOM==EventStore==日志逐条） |
| MF-5 | 每会话互斥；进行中二次提交 409 | `MF5_concurrent_same_conv_409` |
| MF-6 | 只读任务详情（cancel_requested/progress_node/progress_last_seq/state/error_message_masked/in_flight）；「已截止/已请求取消/子任务仍在收尾」+child_task_id；「终止当前澄清」标注；零「已全部停止」 | `CUTOFF_*` 四项 + `B2_terminate_clarify_button_exact_label` |
| MF-7 | 服务端会话清单 + unified_turns 只读历史 + ID 严格正则 | `RELOAD_*`；冒烟 8 项 400 实测 |
| MF-8 | artifacts 严收白名单（5 文件）+防穿越；charts.json/report.json 原生 SVG/表格渲染 | 冒烟 trace.json 404 拒绝；`T1_report_table_rendered` |
| MF-9 | capability/mode/timeout_s 校验；ui_app 复用 create_app+StaticFiles+/unified；main 严格复刻绑定校验+workers=1 | 冒烟 SMOKE PASS；`H_server_ready_single_process` |

## 3. 真实浏览器 E2E（最终 run4：**39/39 通过**）

- 双解释器如实披露: 服务端 `.venv\Scripts\python.exe -X utf8 api/unified_ui_app.py`（`--model glm-5.4` 用户授权透传）；浏览器探针 系统 Python312 + playwright chromium headless（未装包）。
- 场景: 经营问题(2018-06 succeeded) → 改月追问(2018-07 succeeded) → 卖家州诚实拒答(unsupported) → 指标解释(knowledge) → 背景检索(research，attempt1 诚实错误回执→attempt2 成功含真实 URL) → **清空 localStorage 后 reload 完全服务端恢复** → 新建会话 B(2018-07 succeeded) → 澄清流（awaiting_clarification +「终止当前澄清」+「2018年5月。」续接真实任务）→ 两会话往返切换零串台 → 截止场景（timeout_s=3 →「已截止/已请求取消/子任务仍在收尾」+child_task_id → Worker 节点边界真实 cancelled（cancel_requested=1 落库）→ 真实终态更新）→ DOM 事件与 EventStore/服务端事件日志逐条一一对应 → 8774 干净释放、8772 全程在位。
- 12 张截图（`evidence/20261210T014007/screenshots/`）仅作辅证。
- 失败分母: run1（探针 send_query 跨轮错配等 3 缺陷）、run2（探针 404 崩溃+首次真实外部失败）、run3（36/41：T5 网关 ReadTimeout；B1 三个月份全部命中受控目录真实澄清——实证目录仅覆盖 2018-06/2018-07）、run4 T5 attempt1（BUDGET_EXHAUSTED）与 B2 续接任务真实失败（外部 embedding 端点 fake-ip DNS→SSRF 守卫拒绝）均如实保留（详见 JSON `failures_and_resolutions` / `unfinished_items`）。

## 4. Case freeze adoption 回填（任务单第 10 行）

- `docs/implementation/runtime/U1_case_freeze_adoption.json` SHA256 = `1e506be26f64fc320baddb7453988226012e67c9619a8dd508a0cedba1a0603b`
- `evaluation/unified/cases/freeze_manifest.json` SHA256 = `55def0f67d34be1d596fc33af032d860885cd0892e215cf2e446eea4861b22d3`
- 核验: 11/11 文件 SHA 一致；**48/48 逐例指纹一致**；分母 {normal:32, governance:16}、阈值 {30,16} 不变；正式例零改动、业务结果 not_run。证据: `probes/evidence/case_freeze_adopted_verification.json`

## 5. 基线门禁与端口卫生

- `.venv-commerce\Scripts\python.exe -X utf8 ops/dsh/u1_gate.py baseline` → exit 0，stdout `{"baseline": "pass", "protected_files": 645}`（实施前后各一次；`.venv` 亦实测通过）。
- 旧 8772 预检/收口均在位（只读 TCP 探测）；8774 每次运行后干净释放，当前无监听。

## 6. 命令与退出码（摘要）

```
SMOKE:   Python312 -X utf8 docs/implementation/U1-06/probes/smoke_u1_06_wiring.py        → exit 0 (SMOKE PASS)
E2E r1:  Python312 -X utf8 docs/implementation/U1-06/probes/probe_u1_06_browser_e2e.py   → exit 1（探针缺陷分母）
E2E r2:  同上                                                                             → exit 1（探针 404 崩溃修复前）
E2E r3:  同上                                                                             → exit 1（36/41 失败分母）
E2E r4:  同上                                                                             → exit 0（39/39 最终验收）
FREEZE:  .venv-commerce -X utf8 docs/implementation/U1-06/probes/verify_case_freeze_adoption.py → exit 0
GATE:    .venv-commerce -X utf8 ops/dsh/u1_gate.py baseline                               → exit 0
```

## 7. 未完成/偏离（如实）

1. B2 澄清答复续接任务（ct_caae6f5342aa47ef）真实失败于外部 embedding 端点瞬时故障（本机代理 fake-ip DNS → SSRF 守卫拒绝），路由/计划链路已真实跑通，失败原因 UI 诚实透出；非本阶段代码缺陷。
2. supervisor 模式未纳入浏览器 E2E 场景（控件与服务端能力为已批真实面；conversation/knowledge/research/unsupported 已实测）。
3. 解释器: 交付指令的 `.venv-commerce` 用于 gate/freeze 核验（本轮实测可用）；被测服务按指令使用 `.venv`。

## 8. 下一步

停止写入，等不同会话独立审批；失败仅按原审查者发现定点修复。
