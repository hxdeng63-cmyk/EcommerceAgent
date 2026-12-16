# U1-00 整合执行报告 rev3（接替者绑定版）

- 性质：**交付独立审查用**；非自我批准，非阶段审批。阶段通过与否则由同一独立 Flash 会话正式审查裁决。
- 阶段：U1-00 契约、工具探针与验收基线
- 写入者：实施A接替者 `session-0ff5c6be-7ba1-4503-8ac2-d1902f162c07`，本会话第 2 实际回合（root 派发绑定+公开 turnBoundary；会话不自见自身 sessionId，不自造）
- 整合规则：rev1 首交付基础 + rev2 两项必修修复 + root 案例采用绑定 + 接替绑定；`changed_files` = rev1.changed_files ∪ rev2.changed_files_this_round ∪ rev2.new_evidence_files，SHA 按当前实际字节填写；报告自身仅以 path 出现、不含自指哈希。

## 1. 版本谱系（原字节全部保留）

| 版本 | 文件 | SHA256 | 说明 |
|---|---|---|---|
| rev1 首交付 | `execution_report.rev1.json` / `.md` | `b92a0699…778d0e5` / `cc19bc2e…9cf7939` | 原首交付等字节归档（本回合复制建立，复制前后一致） |
| rev2 修复交付 | `execution_report.rev2.json` / `.md` | `1bc5eef7…f431` / `8fc1e767…07ef` | 原A 第2回合修复报告，字节未动 |
| rev3 当前 | `execution_report.json` / `.md` | （自指豁免，审查方实算） | 完整整合报告 |
| rev3 副本 | `execution_report.rev3.json` / `.md` | （与当前等字节，审查方实算比对） | 等字节副本 |

## 2. 作者归属（不冒认前人成果）

- **全部生产代码/探针/原始证据作者 = 原实施A** `session-68b51077…`（已退役；turn1=rev1 CLOSED、turn2=rev2 CLOSED）。接替者本回合零代码/探针改动、零重跑。
- **正式48例作者 = 新支持B** `session-a7d460d9…`（closed turn2，报告 `25553ee2…`）；原B `session-a8ce6509…` turns1-4 CLOSED、turns5/6 中断历史原样保留（见 freeze_manifest.authorship）。
- **案例采用 = root**（`U1_case_freeze_adoption.json`）。
- **技术预审链 = 原C** `session-c9f00221…`（turn3 pre_review-1 / turn5 pre_review-2）与**新C'** `session-39801f0a…`（turn1 pre_review-3 运行时收口）。接替者不代审查、不冒认审查成果。

## 3. 接替者本回合实际工作

仅：整合本报告、归档 rev1 原字节、两条只读校验、全部 SHA 实算。命令与证据：

| 命令 | 退出码 | 证据 |
|---|---|---|
| `python -X utf8 Temp/u1_recovery_A/turn2/verify_freeze.py` | 0（34 checks 0 failures） | `Temp/u1_recovery_A/turn2/freeze_manifest_verification.json` |
| `python -X utf8 ops/dsh/u1_gate.py baseline` | 0，`{"baseline": "pass", "protected_files": 645}` | `Temp/u1_recovery_A/turn2/u1_gate_baseline_stdout.txt` |

未重跑任何 rev1/rev2 旧探针；业务 LLM/SQL/RAG/外网调用 = 0。

## 4. changed_files 并集（当前字节 SHA，共 19 项交付物 + 报告自指豁免）

**生产/源（3）**
| 文件 | SHA256 | 字节 | 轮次 |
|---|---|---|---|
| `agent/unified/contract.py` | `7e4b8078…fbc8a8` | 34532 | rev1 新增 → rev2 修订（分桶预算+执行收口+FIFO） |
| `agent/unified/contract_legacy_compat.py` | `abf325e8…3593d0` | 4346 | rev1 新增，未变 |
| `agent/unified/__init__.py` | `2aab9914…028cc2` | 1239 | rev1 新增 → rev2 增导出 |

**文档/绑定（2）**：`selected_binding.json` `a8a6c578…`（8774/单进程，未变）；`ownership_and_budget_seams.md` `48442104…`（rev2 修订）

**探针（5）**：`verify_baseline_fingerprints.py` `995464cd…`、`probe_deepagents_mechanics.py` `2900feb1…`（均 rev1 未变）；`probe_seams.py` `2c02b08d…`、`probe_contract_selfcheck.py` `30fc0427…`（rev2 修订）；`probe_worker_lifecycle_permit.py` `f53329b4…`（rev2 新增）

**原始证据（9）**：rev1 六件未变——`baseline_fingerprints_result.json` `ed849e7a…`、`validate_round4_rerun_stdout.txt` `955500eb…`、`deepagents_mechanics_result.json` `04b20890…`、`seams_probe_result.json` `d57bf43a…`（P6 旧口径已废弃但原字节保留）、`contract_selfcheck_result.json` `2fb04567…`、`port_binding_survey.json` `f2988376…`；rev2 三件——`seams_probe_result.rev2.json` `abf627df…`、`contract_selfcheck_result.rev2.json` `b3933979…`、`worker_lifecycle_permit_result.json` `54495fee…`

**报告**：`execution_report.json/.md`（当前）、`execution_report.rev3.json/.md`（等字节副本）——均 path-only 不自指。

接替者回合证据（自有目录，非生产交付物）：`Temp/u1_recovery_A/turn2/{verify_freeze.py:d2f38a36…, freeze_manifest_verification.json:640dda57…, u1_gate_baseline_stdout.txt:aebabcce…}`；turn1 交接确认 `docs/implementation/U1-00/recovery_executor_ack.json` `f8ee8606…`。

## 5. 交付内容摘要（rev1+rev2 全保留）

- **契约** `commerce_u1/contract@1`：五类ID（conv_/turn_/ut_/ct_/cap_）；Conversation/Turn/CapabilityCall/FactRef/ResponseEnvelope/EventEnvelope；TaskState/TurnState/CapabilityCallState（与 commerce_tasks 常量机械一致，终态不可为源）；rev2 增 `EXECUTION_SETTLED=四终态∪awaiting_clarification`（TERMINAL 与状态机不变）、`PermitReleaseRule=runner真实退出∧持久行状态∈EXECUTION_SETTLED`（单一权威观测点=持久store行）、`TurnFifoRule`（澄清挂起不锁会话，may_admit_next_reply=True）。
- **预算**：chat 总≤12（supervisor4/knowledge2/research2/commerce 每子任务2，复合键 `commerce_analysis:<ct_+16hex>`，COMMERCE_CHILDREN_PER_TURN=2）；发起前预扣、无退款API、失败已扣不退、拒绝零副作用；TurnBudget 为唯一权威实现。
- **框架探针 P1-P12**（FIXTURE 模型/工具 + 真实框架类，全分类标注）：默认工具不可声明删除、CommerceModel 无 bind_tools、父子 middleware 不自动继承、GP 越权 sync/async 双路机械拒绝（金丝=零执行）、端口 8774 绑定、namespace 隔离、自持传输 connect=5/read=30 无 monkeypatch、许可台账双条件释放、P12 真实冻结 Worker 生命周期反例→修复全矩阵。
- **兼容契约**：旧 `/api/task`+WS 五键信封/五事件类型逐字段实读冻结；upload/download/files/旧静态挂载明确越界。

## 6. 案例冻结与采用绑定（root 成果，本回合逐字节实核）

- adoption `1e506be2…`（`business_results="not_run"`、`immutable_inputs_unchanged=true`）→ freeze_manifest `55def0f6…`（u1-freeze-1，self_reference=false，`business_cases_executed_by_adoption=0`）。
- manifest 绑定 11 文件逐件 SHA 实核一致；`oracle/spec_snapshots/contract.py`＝运行源 `7e4b8078…`、legacy 快照＝`abf325e8…`（快照与运行源等字节）。
- **48 例 canonical 指纹逐例实核一致**（算法 `sha256(json.dumps(case, sort_keys=True, ensure_ascii=False, separators=(',',':')))`）；路由12/多轮12/跨能力8/故障8/兼容隔离8；正常32/治理16。
- 阈值：正常 ≥30/32、治理 16/16。**5 硬项** must_true_pass：U1B-RT-01（commerce 真实成功）、U1B-RT-04（knowledge）、U1B-RT-07（research）、U1B-CE-01（混合）、U1B-MT-09（重启后完成上下文续接）。
- **本次只冻结规则：正式48例一例未执行；不声称人工金标；不声称业务端到端通过**（U1-07 才以执行结果对照本冻结集）。

## 7. 技术预审链与结转（各自来源，如实引用）

| 轮次 | 审查者 | 结论 |
|---|---|---|
| pre_review-1（turn3） | 原C `session-c9f00221…` | conditional_pass；blocking U1-00-PRE-B1 + N1..N6 |
| pre_review-2（turn5） | 原C（同会话） | 两必修源级核验通过但 exec 面丢失，`resolved=false` 待独立运行时复现；旧阻断全保留 |
| pre_review-3（turn1，运行时收口） | 新C' `session-39801f0a…`（flash） | **U1-00-PRE-B1 resolved**（独立运行时复现 exit 0，58 checks）；**ROOT-U1-00-CLARIFY-PERMIT resolved**（真实冻结 Worker 全矩阵+FIFO，49 checks 补充）；36/36 文件前后无漂移 |

**结转（remaining，归 U1-01/U1-02）**：R2-N7（`PermitReleaseRule`/`EXECUTION_SETTLED` 未在包级导出——C' runtime hasattr 实证）＋ N1..N6（tool_policy 生产类提升/子层task扩散断言/StateBackend显式断言/真实planner有界传输/去重唯一权威/180s截止复用同预算）。真实调度与澄清续接端到端归 U1-01/U1-03。

## 8. 门禁核验事实（非阶段审批）

| 门禁项 | 本回合核验结果 |
|---|---|
| 契约完整 | 通过（rev1 主体+rev2 修订；P11 rev2 44 checks；C' 独立复现一致） |
| 8阶段指纹/源179无漂移 | 通过（rev1/rev2 P0 各 205 checks + 本回合 gate baseline 645 件 exit 0） |
| 真实框架机械拒绝GP/越权 | 通过（P4/P5 rev1 证据原字节未变；生产类提升归 U1-02） |
| 48例及判据冻结 | **绑定已核**（root 采用落盘+逐例实核一致；仅冻结规则未执行） |
| 兼容边界明确 | 通过（legacy 契约 `abf325e8…` 未变） |
| 端口/单进程绑定 | 通过（`a8a6c578…` 未变；8772/8773 占用未动） |

## 9. 约束遵守与状态

- 未 git commit/push、未改全局模型/权限/插件配置、未升依赖、未重启/终止任何服务、未读取/输出密钥与私有分析、未回滚他人修改、未写 root 台账/案例/审批/生产代码/旧探针、未推进 U1-01。
- 写入面仅限所有权内：`execution_report.json/.md`、新建归档 `execution_report.rev1.json/.md`、等字节副本 `execution_report.rev3.json/.md`、`Temp/u1_recovery_A/turn2/`。
- **ready_for_review = true**：全部前置真实件存在且逐字节核验一致；本状态仅为「可送独立审查」，不构成任何审查结论；不含任何需正式审批才能成立的自我 pass。

---
接替者第 2 实际回合完，停写，等待同一独立 Flash 会话正式 U1-00 审查。
