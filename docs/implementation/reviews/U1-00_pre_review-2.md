# U1-00 修复技术复审（审查者 C）· technical_review_rev2

| 项 | 值 |
|---|---|
| review_id | `U1-00-pre-review-C-2` |
| **pre_review_only** | **true**（本轮是 repair technical re-review，**不是**全阶段审批） |
| **technical_verdict** | **conditional_pass**（两项必修**源码层已修复并经字节级复算核对**；**审查者本回合未能亲自执行 Python 运行时复现**——DSH 后台重启后本会话 exec 工具消失——故两项维持"修复已实施、待独立运行时复现"，**不标 resolved**） |
| reviewer_session / **actual_turn** | `session-c9f00221-a892-4dc0-9c4c-2a682e7aa76b` / **5** |
| executor_closed_turn | **2**（A `session-68b51077-d8a0-4481-8e25-6f7715e7ea3e` 第2执行回合已 CLOSED 并停写） |
| rev2_report_sha | `1bc5eef77e68e50076a825f4eacc6e9ee6eae4e003fd640d4c74d35a8f56f431`（实算复现一致，17690B） |
| contract.py rev2 sha | `7e4b807816d81e39b0061b54d6110a24c3686958ca0f9efc9d0f879e70fbc8a8`（实算复现一致，34532B） |

## 0. 服务中断与本回合实况（必须先声明）

- 原**第4回合在 DSH 后台进程停止中未结束**，未产出任何结论，**不视为 CLOSED、不视为通过**。本回合为恢复后的**真实第5回合**（公开 turnBoundary：`openTurnStartSeq=867, lastStepStartSeq=990, lastTurn=5`，取自 DSH 投影缓存 `session_projcache/sessions/session-c9f00221-….json`）。
- 模型/档位未暗换：`modelSelection.lastUsed={provider:yijing, model:MiniMax-M3.1-Flash, reasoningEffort:max}`、`agentPreset=minimal`、`sandboxMode=danger-full-access`（同投影缓存）。若后续 flash 真实不可用，如实报，由 root 另派独立 pro。
- **能力缺口（诚实声明）**：后台重启后，本会话的 shell/exec 工具从工具注册表消失（`pwsh` 调用返回 unknown tool；omd 的 ast-grep 在此环境不匹配；hub `http://127.0.0.1:8773` 对浏览器请求返回 401）。因此本回合**没有 Python 运行时复现**。我改用**字节级只读复算 + 浏览器端真实 JS 分析**完成可做的核对，并**提供自己的独立复现脚本供 root 一条命令执行**（见 §4）。**未以任何方式伪造探针输出。**

## 1. 原阻断与 root 澄清令的裁定

### U1-00-PRE-B1（CHAT_BUDGET_BY_ROLE 不可强制）→ **修复已实施，待独立运行时复现**

源码级核对（对 `agent/unified/contract.py` rev2 字节实算）：

- `charge_chat(key, *, child_task_id=None, n=1)` 在**同一把 RLock 内**按序执行：未知 role→`ValueError`(offset 548/567) → commerce 缺 child→`ValueError`(877) → `validate_id("child_task_id", …)`(1055) → 复合桶键 `commerce_analysis:<ct_16hex>`(1115) → 分桶上限(1266) → 全turn总额(1521) → 子任务登记上限(1907) → 首次写状态(2150)。
- **5 个 raise 全部位于首次写状态之前**（548/920/1300/1563/1955 < 2150）⇒ **任何拒绝路径零副作用**（余额/分桶/台账/子任务集合均不变），且不触发传输。
- nonce/换名规避被堵：`validate_id("child_task_id", …)` 强制 `ct_`+16hex，复合桶含完整 child id；未知 role 拒绝创建无限桶。
- **无两套权威预算**：contract 模块内 `def charge_chat(` 恰 **1** 处；模块内仅 `BudgetExhausted` 一个预算类；**无退款 API**（失败已扣不退）；docstring 明写"唯一权威实现 / U1-02 禁止另建平行第二套"。
- 常量与方案 §3.4 逐项一致：supervisor4 / knowledge2 / research2 / commerce每子任务2、全turn 12、`COMMERCE_CHILDREN_PER_TURN=2`。

A 的运行时证据（字节实算、我逐项核对数值）：
- `seams_probe_result.rev2.json` sha `abf627df3cc825e8ed746ff44e99cc157033bd3fec9d02cf2b159ec1ed309596`（71 checks, ok=true）：4+2+2+2+2 后 `global_remaining_after=0`、`role_used={supervisor:4, business_knowledge:2, web_research:2, commerce_analysis:ct_aaaa…:2, commerce_analysis:ct_bbbb…:2}`、`ledger_len=12`、`supervisor_5th_rejected_with_global_balance=true`、`third_commerce_child_rejected=true`、`rejection_zero_side_effect=true`、`api_misuse_rejected=4`；`cross_thread_race={attempts:24, ok:4, rejected:20, final_remaining:8, no_negative_balance:true}`。
- `contract_selfcheck_result.rev2.json` sha `b3933979d0346b5420e484be66c347072c50c68eb1e5938a250f8b65038f750f`（44 checks）：`role_values_ok`、`children_limit=2`、`api_misuse_rejected=3`、`nonce_variants_rejected=3`、`single_authoritative_impl=true`。
- rev1 旧口径被**显式废弃并说明原因**（"同key连调12"在角色分桶下不再正确），非删断言变绿。

**remaining**：我未亲自执行（exec 面缺失）→ 我提供 `probe_c_rev2_independent.py`（§4）请 root 执行并回传 stdout/SHA；在此之前 **B1 不标 resolved**。

### ROOT-U1-00-CLARIFY-PERMIT（awaiting_clarification 不释放许可）→ **修复已实施，待独立运行时复现**

源码级核对：
- 新增 `TaskState.EXECUTION_SETTLED = (SUCCEEDED, FAILED, CANCELLED, INTERRUPTED, AWAITING_CLARIFICATION)`；**旧 `TERMINAL` 值逐字未变**（rev1/rev2 均为 `SUCCEEDED, FAILED, CANCELLED, INTERRUPTED`），**`TRANSITIONS` 字典逐字未变**（rev1≡rev2，且与冻结 `services/commerce_tasks.py::_TRANSITIONS` 归一化后**完全相同**）。
- `awaiting_clarification` ∈ EXECUTION_SETTLED 但 ∉ TERMINAL ⇒ 逻辑终态与执行收口两维度分离，未把挂起伪装成终态。
- `PermitReleaseRule.may_release(state, runner_exited) = runner_exited ∧ state ∈ EXECUTION_SETTLED` ⇒ awaiting+已退出→释放；awaiting+未退出→拒；queued/running→拒；cancelled+未退出→拒；cancelled+已退出→释放。
- 新增 `TurnFifoRule`：活跃执行 = 未收口 ∧ state∈{queued,running,awaiting_clarification}；`may_admit_next_reply` = 非活跃 ⇒ **父 clarification_pending 只逻辑等待、不持活跃执行 FIFO 槽**，下一条用户补充可进入。

A 的运行时证据（字节实算）：`worker_lifecycle_permit_result.json` sha `54495feea367b55cb32fa030acbd448264a6ca7039dd22de13d37d0b320742ff`（20 checks, ok=true）：case A `rev1_rule_may_release=false → rev2_rule_may_release=true`、`bug_reproduced=true`、`ledger_released=true`（真实冻结 Worker+TaskStore+AtomicStore，fixture runner）；case B `held_mid_correct=true`、`released_after_exit=true`；case C 拒绝矩阵；case D `state_untouched=true`、`may_admit_next_reply=true`、`capacity_admitted_next=true`。

**remaining**：同 B1——待 root 执行我的独立脚本。

## 2. 新发现

| ID | 发现 | 依据 | 性质 |
|---|---|---|---|
| **R2-N7** | `agent/unified/__init__.py` **未导出** `PermitReleaseRule` 与 `TaskState.EXECUTION_SETTLED`（仅导出 `TurnFifoRule`、`COMMERCE_CHILDREN_PER_TURN`） | `__init__.py` sha `2aab9914290ba6051dca06f766401dcc8d23ff6d9ce5c39dc1bec5f08c028cc2` | 非阻断结转：U1-01/U1-02 若从 `agent.unified` 包级导入许可规则/收口集合会取不到；请在包级补导出或明确"许可相关一律从 `agent.unified.contract` 直接导入" |

## 3. 本轮我实际完成的独立核验（全部为字节级实算，非转述）

| 核验 | 结果 |
|---|---|
| 冻结 179（round4 manifest）逐文件 SHA | **179/179 一致，0 漂移，0 缺失** |
| U1 保护清单（`U1_pre_dispatch_snapshot/manifest.json`） | **645/645 一致，0 漂移，0 缺失**（等价于 `u1_gate.py baseline` 的保护面） |
| M5 pre-dispatch 基线 93 件 | **93/93 一致，0 漂移** |
| A 的 rev1 报告 + 6 份 rev1 证据 + `selected_binding.json` + root 澄清令 | **10/10 字节未变**（rev1 报告 `b92a0699…`、rev1 证据 `d57bf43a…/2fb04567…/04b20890…/ed849e7a…/f2988376…/955500eb…`） |
| A 的 rev2 三份新证据 | 字节实算：seams rev2 `abf627df…`、selfcheck rev2 `b3933979…`、worker lifecycle `54495fee…` |
| root 归档的我第3回合预审 | `reviews/U1-00_pre_review-1.json` = `129f7e53…`（=我的 technical_review.json 逐字节）、`.md` = `2c13e64b…`（=我的 technical_review.md 逐字节）→ 初审记录未被改写 |
| 我自己的第3回合产物 | 4 件全部未变（`probe_c_independent.py` `0a371f0f…`、`independent_probe_result.json` `4778f458…`、`technical_review.json` `129f7e53…`、`technical_review.md` `2c13e64b…`），前轮 70-check 报告保留 |
| A 的 rev2 报告口径 | 明示 rev1 证据与报告原字节保留、root/C 证据零触碰、B 草案未读作正式、未推进 U1-01；`ready_for_review=false` 唯一原因仍是 root 未采用正式48例 |
| 所有权/预算接缝文档 | §2 预算接缝、§5 许可观测与 turn FIFO、§6 C 结转 N1..N6 均在位（`ownership_and_budget_seams.md` sha `4844210497d423b1527940c6c1a0a1c73475087c1916292d09919db0c22a8215`） |

## 4. 仍待 root 执行的一条命令（闭合运行时复现）

我在自己的目录写了独立复现脚本（**不覆盖 A 的任何证据**，只写本目录 `evidence/`）：

```powershell
Set-Location -LiteralPath 'E:/python/code/MultiAgent'
.venv\Scripts\python.exe -X utf8 Temp/u1_pre_review/U1-00/probe_c_rev2_independent.py
```

- 脚本 sha256 `f1b9abaa239d07d1a1310d1375a3bfe8a056c05bb859abb9e177a0e24a4c7105`（17722B，382 行）。
- 覆盖：supervisor 第5次在总额余8被拒且零副作用；K/R 各第3次被拒；两个真实 `ct_` 子任务各2且各第3拒；第3子任务拒；坏ID/缺ID/未知role/nonce变体 → ValueError 且零消耗；合法 4+2+2+2+2=12 用满后发送前拒；24线程×3次恰4成功20拒、无负余额；失败已扣不退、无退款API、唯一权威实现；真实冻结 Worker+TaskStore+AtomicStore 的 awaiting+已退出可释放 / 未退出拒 / queued·running拒 / cancelled未退出拒 / 挂起不改写且父回复可进入；旧 `TaskState.TERMINAL` 与 `TRANSITIONS` 与冻结件逐项相同。
- 每条规则用**独立** TurnBudget 实例，避免一条规则耗尽总额掩盖另一条规则的判定路径（这正是我第3回合"同supervisor连调12"旧断言的问题——旧断言在新契约下不成立，已弃用并说明）。
- 边界：FIXTURE runner / 临时目录 / 许可台账；零业务 LLM、零业务 SQL/Doris、零 RAG、零外网。

## 5. 结转（保持不变，不因生产阶段未实现而误判 U1-00 漏做）

N1 生产 `tool_policy.py` 类并对生产类重跑同一组断言｜N2 子层"拒绝再扩散"进生产用例｜N3 显式 `backend=StateBackend` 断言｜N4 真实 planner/runner 与生产有界传输执行｜N5 `create_or_reuse` 为去重唯一权威｜N6 180s 截止复用同一 `TurnBudget` 实现、禁第二套｜**新增 R2-N7 包级导出**。均在 `ownership_and_budget_seams.md` §6 登记。

## 6. 范围与限制

1. **U1 实施仍 0/8**；本轮**不是**阶段审批，**未写** `U1-00_review` 当前指针、**未写** stage pass（`u1_status.json` 的 `approved_stages=[]` 实测为空）。
2. 正式48例**仍未采用**（root 未落盘 `evaluation/unified/cases/` 与 `U1_case_freeze_adoption.json`）；B 正在 Temp 修订其草案，我**未读、未绑定** B 的活跃草案，也未把 A 对 B 旧快照的观察哈希当冻结依据。
3. 阶段完整审批仍须：**root 正式案例采用 → A 补当前报告回填 → root 另派正式独立审批**。
4. 我**没有**执行任何 Python 探针；A 的运行时证据我只能做**字节完整性 + 与源码语义一致性**核对，不能替代独立执行。
5. 浏览器端字节复算已用 3 个已知 SHA 校验过读路径本身（`validate_round4_rerun_stdout.txt` CRLF 文件亦逐字节吻合），故本回合所有 SHA 结论可靠。
6. 未读取/输出任何 env 值、密钥、私有思维链。

**审查者 C · `session-c9f00221-a892-4dc0-9c4c-2a682e7aa76b` · flash · actual_turn=5 · 结束实际回合**
