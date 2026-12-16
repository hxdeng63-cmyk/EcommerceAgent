# MC-07E 执行报告 — 默认入口代码装配：已签 20 指标新图链 + 严格 FactRef + 版本化 KB reader/selector 接入统一入口

- stage：`MC-07E`；producer_session：`session-b99909a4-f626-4589-ad20-0b92c54829a8`；actual_turn=12；self_approved=false；ready_for_review=true；stopped_writing=true
- scope `09018571…` 匹配；6 managed 源执行前与归档逐字节一致；427 项不可变见证零漂移；零仓外/旧 645/KB/服务/hosts/git 改动。

## 装配能力（代码层，已验证） vs 真实默认启用（未激活）
| 维度 | 状态 |
|---|---|
| metric entry（新图链接入统一入口） | ✅ 实现；TestClient 真实链 **20/20**（ask→session→capability.submit→dispatcher→entry runner→已签新图→真 Doris final 账号→report→projection→compose/guard） |
| 默认入口激活新版本 | ❌ **未激活**（`default_activated=False`；需后续 root 正式激活 grant；不以 env/请求默认切换用户） |
| 会话 bundle 运行面 | ✅ selector 持久记录 + 产品强 verifier（每 turn 不可变 snapshot；contextvar 贯穿 commerce/knowledge/mixed/supervisor/evidence） |
| kb514 真实请求 | 如实 `BUNDLE_NOT_READY`（真实 namespace 未发布）；隔离测试用 Temp released 样例 + 忠实 RF 替身 |
| metric_coverage | 装配能力 20/20；默认入口 8/20 |

## 实现（受管源最小演进；`conversation.py` 零改动）
- **新 `services/commerce_bundle_runtime.py`**：`resolve_turn_snapshot`（requested 仅 legacy/kb514；已 pin 忽略 requested；kb514 pin 由 `reader.authoritative_tuple` 构造完整 DW/KB/index tuple；draft/gate 关/不一致 → 模型/SQL/检索前拒）；legacy pin 委托已签 `kb514_publish._legacy_pin_from_disk`；knowledge 按 `namespace:pin_sha256` 隔离；KB evidence 由 pin 派生。
- **新 `services/commerce_metric_entry.py`**：`classify`（零 LLM）；`build_entry_planner`（同一 execution-owner 模型 → `MetricPlannerRouter(model, legacy_planner=<同模型 v3>)`）；`entry_runner`（预分类一次→选 app 一次→只规划一次，不重复扣账；metric→`build_metric_graph`+`metric_fns`（真实 f92 工厂）；legacy→`production_runner_v3`；经 `run_commerce_graph` 公开入口透传 checkpointer/observer/out_dir）。
- **adapter**：`_run→entry_runner`；`_build_planner→build_entry_planner(owner_model)`；`planner_factory` 注入与 `self.runner` 旧分支保持；别名 repair 委托 `legacy_planner._assemble`。
- **runtime**：`ask(requested)` 每 turn snapshot → `TURN_SNAPSHOT`；`BUNDLE_NOT_READY` 结构化拒绝（无任务）；`_with_guard` 新 `metric_surface_v1` 分支：三份窗口证词（surface/plan/envelope）+dispatch 参数交叉核对 → 已签 `project_metric_facts(expect_task_id, expect_sha)` → `numeric_expected=True`；异常 fail-closed 且不吞为 published；KB evidence 由 pin 派生。
- **fact_guard**：`verify_fact` 窄分支 `metric_surface_v1.*` → 已签 `verify_metric_fact`（无递归；旧域不变）。
- **specialists**：移除全局 singleton；`_knowledge(bundle_identity)` 隔离；`knowledge_explain` 工具未显式给 identity 时取当前 turn contextvar（supervisor 同 pin）。
- **router**：`ask` 增 `requested` 枚举（非法/自由字段→400）；`GET /api/unified/metrics` 只读（registered20≠默认已可用）。

## 验证（隔离装配验收；零外部模型/RF；真 Doris 只读）
- 新测试：`test_metric_entry_assembly` **8/8**（TestClient 20/20；篡改 6/6 `verification_failed`+0 行；metrics 端点；managed verify_fact 窄路由；legacy 回归；取消零数字）；`test_bundle_entry_isolation` **9/9**（枚举/notready；隔离/继承/重启/alias；draft/gate/manifest 连接前拒；每 turn 重验；CAS switch/rollback；API 400 无任务；pinned kb514 knowledge 同 pin；KB evidence 由 pin 派生）。
- 受影响 legacy 面：**105/105**（u3_01/02/03/04 + metric_fact_guard + 新 17）；KB/selector 已签 **39/39**（PYTHONUTF8=1）。完整 48 集中 RC 未跑。

## 诚实边界
- 默认入口未激活；kb514 未发布（真实请求 notready）。
- 单独篡改 `surface.window` 对已签 verifier 内部自洽 → 本批 `_with_guard` 增交叉核对（已签 verifier/projection 未改）。
- compose 对非 succeeded 状态仍给 published 包装（旧契约，非数字面）——本批保证零数字行。
- `tests/test_commerce_knowledge_v2.py` live SHA `b5b1b407…` ≠ KB514B 归档 `f4df0b04…`：并行 KB 线程修改，非本批；其 `test_entries_tamper…` 在 GBK 控制台预存 UnicodeDecodeError（PYTHONUTF8=1 通过）。

## 状态
code_assembly ✅；real_default_activation=false；kb_published=false；kb514_bundle_ready=false；local_release_approved=false；full_project_complete=false；V1_complete=false。已停写，交同一独立 Flash 下一 actual 10。
