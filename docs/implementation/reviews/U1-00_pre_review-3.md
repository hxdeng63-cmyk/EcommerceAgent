# U1-00 接替审查者 C'（recovery）技术审查报告

- **record**: 独立恢复性技术审查（runtime 闭合原C遗留两项挂起必修）· **非 U1-00 阶段审批** · 未写 U1-00_review 指针 · 未写 stage pass · 正式48例仍未采用
- **审查者**: 接替审查者 C'，全新原生 flash 会话（显式挂载 preset；pwsh 自检通过后才开始工作）
- **本会话/回合**: session-39801f0a-6649-41a9-829c-9761c8871f5c · actual_turn=1 · turnBoundary={openTurnStartSeq=5, lastTurn=1}（读自 session_projcache，只读观察）
- **自有目录**: Temp/u1_review_recovery/U1-00/（本轮全部写入仅在此）

## 1. 原审查者链与接替依据

| 角色 | 会话 | 状态 |
|---|---|---|
| 原审查者 C | session-c9f00221-a892-4dc0-9c4c-2a682e7aa76b (flash) | turn3 pre_review-1: conditional_pass + B1 blocking；turn5 pre_review-2: 两项必修 fixed_at_source_level_pending_independent_runtime_rerun（exec 面丢失，resolved=false）；turn5 后依 U1_native_role_transfer.json 退役 |
| 执行者 A（已退役） | session-68b51077…（closed turn2） | rev2 交付 = execution_report.rev2.json + contract.py（A源停写，本轮字节核验未变） |
| B | 独立 Temp 目录 | 本轮零接触、未审、未绑定 |

接替原因是能力丢失（M4_cold_resume_tools_diagnosis.json 冷恢复丢 exec 面的事实链），**不是因为其负面结论**；旧阻断/条件全部保留。

## 2. 输入指纹（本轮实测重算）

- execution_report.rev2.json = `1bc5eef77e68…431`（与派发值一致）
- contract.py = `7e4b807816d8…8a8`（与派发值一致）
- 原C5脚本 probe_c_rev2_independent.py = `f1b9abaa239d…105`（17722B，读取前字节核验一致；全部编辑后复检仍未变）
- pre_review-1/2（root 副本）= `129f7e538c0e…` / `607de24c100e…`，且分别与C自己 turn3/turn5 产物逐字节一致 → 审查链未被改写
- 合同补充件 = `0584917ff591…`；冻结 rev1 契约 = `6678f19c310c…`；root counterexample result.json = `c77445a291c6…`

## 3. 真实执行与真实退出码

1. 工具自检（pwsh 写/读自有目录）— 通过
2. 34 文件运行前哈希清单 → hash_before_run.json — 0 缺失
3. 字节级复制原C5脚本到自有目录（复制哈希==原哈希）
4. **原样运行（未修复）→ exit 1**：`IdFormatError: invalid turn_id`（原脚本 turn_id 非hex）。失败三件套原样保留于 evidence/original_unfixed_run/
5. 仅在我的副本最小修复（5处，见 §4），原字节不动，无删断言：检查数 0→39→44→50→58 单调上升
6. **修复副本运行 → exit 0，58 checks，0 failures，2s**
7. 我的独立补充探针（自有代码）→ 首跑 exit 1（我自己的 importlib sys.modules 缺陷，就地修复）→ **终跑 exit 0，49 checks，0 failures**
8. 运行后 36 文件哈希核对 → **36/36 逐字节未变**
9. `ops/dsh/u1_gate.py baseline`（只读）→ **exit 0，{baseline: pass, protected_files: 645}**

## 4. 原脚本错误清单（均在我的副本修复、原失败保留、规则零删除）

1. `turn_id` 格式非法（turn_+32hex 要求）→ 改 sha256 派生，"每规则独立实例"语义不变
2. 跨线程断言期望自相矛盾（24线程×3=72次尝试却期望 4成功+20拒绝=24）→ 修正为恰 4 成功、其余 68 全拒（新增 72 全覆盖检查）；其余不变量原样保留
3. EventStore 与 AtomicStore 挂两个不同事件库 → 与 root 复现/A P12 同款接线（同路径 commerce_events.sqlite；case C 的 _stores 补 schema 初始化）
4. `sqlite3.Row` 无 `.get()` → 加 `_state()` 索引帮助函数（与其自身 case A 同语义）
5. fixture 目录跨运行复用污染（陈旧 awaiting 行致 future 不收口）→ 每次运行先 rmtree

## 5. 实测结果（全部 FIXTURE，零业务 LLM/SQL/RAG/外网）

**预算（B1）**：supervisor 第5次在全局余额仍 8 时拒（消息含 global_remaining=8；bucket=4、台账=4、传输=4）；knowledge/research 各 2 次第 3 拒；两个真实 ct_ 子任务各 2 次各第 3 拒、第 3 子任务拒；未知 role/缺 child/坏 ID/nonce 变体全 ValueError 且零消耗、不建桶；合法 4+2+2+2+2=12 用满后无额外传输；24 线程 72 次恰 4 成功 68 拒 0 异常、终余 8 无负余额；无退款 API、失败后扣账保留；contract 内 charge_chat 恰 1 处（无第二套权威）；n>1 整体原子（n=3 超限零部分扣减）。

**生命周期（CLARIFY-PERMIT，真实冻结 Worker+TaskStore+EventStore+AtomicStore × fixture runner）**：
- case A：awaiting_clarification + future 真完成 → 可释放；未退出 → 拒
- case B：runner 仍跑时 held（仍属活跃执行）；退出后释放，状态保持挂起
- case C：queued/running 恒拒；cancelled 未退拒、已退释放
- case D：挂起行不被改写、不被当逻辑终态；may_admit_next_reply=true（父 clarification_pending 不锁会话，后续答复可进）
- 真值表穷举（7 态 × 退出/未退出）与 FIFO 矩阵全对；TERMINAL 四态/TRANSITIONS（6 项）与冻结 rev1 模块及 services/commerce_tasks._TRANSITIONS 值级逐项相同；EXECUTION_SETTLED = 四终态 ∪ awaiting_clarification

**与A证据的关系**：A 的 rev2 运行时证据（71/44/20 checks）所记录值与我的独立实测逐项吻合；A 自身探针未重跑（重跑会覆写 A 证据，禁止），以独立复现代替。

## 6. 发现处置

| 发现 | 处置 |
|---|---|
| U1-00-PRE-B1 | **resolved**（真实独立运行时复现，exit 0） |
| ROOT-U1-00-CLARIFY-PERMIT | **resolved**（真实冻结 Worker 生命周期矩阵 + FIFO 全过） |
| R2-N7 包级导出 | **remaining**（运行时 hasattr 实锤：PermitReleaseRule / EXECUTION_SETTLED 仍未导出；U1-01/U1-02 范围） |
| N1..N6 | **remaining**（原样结转，U1-01/U1-02 范围，本轮不涉及） |

## 7. 边界与限制

- 业务 API 端到端仍归 U1-01/U1-03，本轮全部机制级 FIXTURE 并如实标注，不冒充业务链路
- 未审/未绑定 B 活跃草稿；未代替 root 采用案例；u1_status 台账零写入
- 未 git commit/push、未动依赖/全局配置/服务；未读未输出 env/密钥/私有分析
- 本文档不构成 U1-00 阶段放行；无 U1-00_review 指针；正式 48 例未采用（ready_for_review 阻塞原因 awaiting_root_case_adoption 原样）

## 8. 结论

**技术结论（严格限定范围）：pass** —— 针对两项挂起必修（U1-00-PRE-B1、ROOT-U1-00-CLARIFY-PERMIT）经真实独立运行时复现闭合；其余结转项保持登记。完整审批由 root 在同一 live 上下文另行派发。

—— 审查者 C'（接替）· session-39801f0a · flash · actual_turn=1 · 完成停写，结束实际回合