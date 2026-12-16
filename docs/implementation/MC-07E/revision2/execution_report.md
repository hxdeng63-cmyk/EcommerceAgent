# MC-07E/revision2 执行报告 — 闭合 review1 root 拒收项 B1/B2（+N1/N2/N4）

- stage：`MC-07E/revision2`；producer_session：`session-b99909a4-f626-4589-ad20-0b92c54829a8`；actual_turn=14；self_approved=false；ready_for_review=true；stopped_writing=true
- scope `e0ebb526…`、拒收件 `90ac6cb2…`、旧字节 manifest `7660a647…` 匹配；12 owned 源中 7 改 5 不变；37 冻结/不可变见证零漂移；未触碰 KB 线程 namespace/current/gate/journal/hosts、原 645、MC C 后端/registry、KB reader-selector-publisher、private profile。零 live API/DB write/ACL/网络/默认激活。

## 复现（peer 脚本只读；驱动在本批 Temp 重写、输出重定向）
- **B1**：`_run_bounded` 的 `threading.Thread` 不继承 contextvars → turn 线程 `TURN_SNAPSHOT=None` → kb514 会话知识/guard 退 legacy（peer：`run_bounded_propagates=false`）。
- **B2**：legacy pin（DW b1bc）下 metric 链静默执行 514 报告、无拒绝无披露；作者 20 测试断言 `bundle=legacy` 却跑 514。
- **N1**：已签 guard 对 coverage.* 只定位不守恒 → peer `atk_cov` 篡改 coverage/labelled/eligible → published 3 rows verified。

## 修复与证据
| 项 | 修复（受管源最小演进） | 证据 |
|---|---|---|
| **B1** | `unified_runtime._run_bounded`：`copy_context().run(fn)`（真正跨线程；无全局 pin；每 turn 冻结 snapshot） | 真实 `rt.ask(knowledge)`：kb514 会话 knowledge runnable 收到 `kb514:c08589e0…`==snapshot；legacy 会话 `legacy:4350b2c8…`；并发两会话两个 identity 不串；在途 snapshot 不受 switch 影响 |
| **B2** | adapter `submit()` 把本 turn snapshot 绑定到 task owner（dispatcher 线程不继承 contextvars → 显式 owner 绑定）；`_effective_runner` 在模型/SQL 前校验 执行 DW==owner DW，不符 `DW_OWNER_MISMATCH`；runner 内 set/reset 同 pin | legacy pin+M02 → `failed/DW_OWNER_MISMATCH: 514423… != b1bc516…`（SQL 前）；kb514 pin（Temp 严格 released，DW 514）→ TestClient **20/20**，报告 DV==owner，bundle=kb514；legacy 问句 → legacy 链；dedup 复用先前失败行为冻结 TaskStore 幂等（非缺陷） |
| **N1** | guard 步骤 10b（仅 coverage 块）：surface.coverage==backend_coverage 独立证词；labelled/eligible 非负整数（bool 拒）、labelled<=eligible、coverage==labelled/eligible（1e-12）、eligible==0→NULL 契约；缺键/换型/假描述/重标拒 | 真实 M19 coverage（278/2672）12/12 攻击 `verification_failed`+0 行；直接 verify 归因 `COVERAGE_NOT_CONSERVED`（非 SHA 副作用）；`TestM19CoverageConservation` 7 用例 + 已签 7 → 14/14 |
| **N2** | `_win_witness_mismatch` 增 dispatch end/metric + metric_code 三证词一致 | dispatch_end/dispatch_metric/plan/envelope metric_code → `verification_failed` |
| **N4** | `build_entry_planner(bundle_snapshot=)`：kb514→已签 V2（released 验证）；legacy→旧 CommerceKnowledge；失败不吞 None，记 `KB_HINTS_UNAVAILABLE` | kb514 hint source=kb514 且 router.legacy_planner.knowledge is V2；legacy→CommerceKnowledge |
| N3 | 保留（非 succeeded published+0 数字边界；未扩大 scope） | `test_cancel_non_succeeded_publishes_zero_numbers` |

## 测试（不相加为 122）
- 新/重写：`test_metric_entry_assembly` **10/10**（TestClient 20/20 kb514 真实链、legacy pin 拒、篡改 8/8、coverage、路由、metrics 端点、取消、跨线程）；`test_bundle_entry_isolation` **12/12**（B1 真实跨线程 identity/并发/在途 owner、switch CAS、draft/gate 漂移、API 400、工具显式绑定检索、KB evidence 由 pin 派生）；`test_metric_fact_guard` **14/14**。
- 受影响 legacy：5 模块 **81/81**（+metric_fact_guard 7 = 88 legacy）；KB/selector 已签 **39/39**（PYTHONUTF8=1）。完整 48 仍 RC。

## 并行真实 KB 状态（观察，非本批发布）
`knowledge/generated/commerce_kb_514`：current.json seq 1、gate open、`commerce-kb-514-v1`、53 条、manifest `83ec4d1f…`；已签 reader `load_bundle` READY。**`kb_published_by_this_batch=false`**；测试对 live 不断言 notready（notready 用 Temp 空 namespace 确定性验证）。

## 对前报告的纠正
`tests/test_commerce_knowledge_v2.py` 为早已签 KB514B revision2 字节（非并行修改）；actual12 报告 427 只查子集，root 实际 690+16 完整核；旧失败 37 与历史原件保留。

## 状态
代码装配：metric entry **在 kb514 pin 下 20/20 真实链（执行 DW==owner）**、legacy8 不变、B1/B2/N1/N2/N4 修复。**真实默认激活=false**；default_chat20_implemented=false；默认 8/20；local_release_approved=false；full_project_complete=false；G4 root gate 未动。已停写，交同一独立 Pro reviewer 下一实际回合复核。
