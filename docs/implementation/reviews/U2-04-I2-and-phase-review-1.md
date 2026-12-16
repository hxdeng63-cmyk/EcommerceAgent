# U2-04-I2-and-phase-review-1（原生DSH-flash 独立审批者D，实际第2回合）

- reviewer_session=session-b103872c-dd7e-47b1-961c-579eb8f79e36（与U2-04_D_spawn_receipt.json/重派记录一致，tier=flash）；actual_review_turn=2
- executor_session=session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf；restore_execution_turn=32；phase_source_execution_turn=31；actual_execution_turn=33
- 审批范围：incident_recovery_and_pre_full48_phase；stage_approval=false；本审批仅准进入完整验收（full48），主终审另行派发；不替代原始分母；未运行全量。

## 一、proposal与全部输入绑定核验

- D_review_proposal.json SHA256=67875ed8…e79 实算一致；其bindings 12项逐一实算全部一致（含restore_report_v2=12ab8920…、pre_final48=7e373814…、v5 manifest=d2c343de…）。
- 恢复判定依据原C披露、M5激活记录、B32 v2报告、root观察；全部以D独立实测为准，root观察仅作旁证不作替代。

## 二、恢复专项（recovery_verdict=pass）

1. 原C26披露（SHA=04e1436…与root_observation记录一致）：承认turn26按名滥杀python（Stop-Process -Name python -Force），波及旧8772监听6624与父35008；原C不能自审自身事故。
2. M5激活记录证明原身份：listener 6624/parent 35008、创建UTC=2026-12-06T03:16:50.5748380Z、命令行与数据目录与恢复后完全一致。
3. B32恢复报告v2（16指纹）逐项实算：16/16 SHA+bytes全等；非循环约定成立（本报告JSON/MD不在自身指纹表）。元数据纠正项 listener_started_utc=2026-12-11T07:35:12.418667Z 经D独立 Get-CimInstance 实测完全一致；stdout启动记录07:35:13Z差1s内交叉一致。
4. 进程态实测：14244存活且监听8772、父60464存活（venv shim入口，与报告cmdline_venv_note一致；shim内部未拆解=局限）；stderr日志0字节且被存活进程占用（侧证活性）。未重启/未停止任何服务。
5. 只读HTTP：health 200/15B（a29ee2b1…，与root恢复验证一致）；index/css/js 字节级SHA与M5激活记录完全相等（c72d0525…/156405bf…/3e11ef93…）。
6. SQLite只读：两库integrity ok；events 9=备份9（逐行保留，0新增）、tasks 2=备份2（保留，0新增）、alias 2；无重置无丢失。恢复后无新业务记录需辨别（0差异）。
7. 当前栈实测：DSH=3080(node.exe,PID14068)监听；Doris=8030+9030(com.docker.backend.exe,PID40384)监听；无8773 Python监听——不虚构8773恢复。旧6624/35008为记录性结论（进程已死不可再观测；旁证=8772唯一监听者为14244）。
8. B33报告两项null（http_health、source_archive_v5_18_live_unchanged）不被代填为B33当时证据；本文件中的对应值全部是D本回合独立实测，归属D。

## 三、编排专项（phase_verdict=pass）

1. 22项固定源零漂移：v5实际18路径 live==archive副本==manifest逐条全等；4活动依赖（agent/unified/model.py、budget.py、tool_policy.py、supervisor.py）live==B31停止快照归档==声明全等；B31快照190份归档副本190/190完整；探针运行后22/22复核仍零漂移。
2. C26原证据处置：仅对照不采纳——其P1 normal mixed自测失败（routed=[]）；其P2-P5错误码与D独立结果一致但结论不沿用。
3. D独立受控探针（26/26，real graph+real wrappers，仅传输脚本化+子代理计数Runnable，无真实模型/外网/业务库，faulthandler自退出watchdog+有界async等待+无Barrier+无进程命令）：
   - 正常混合：Commerce/Research各真实进入计数Runnable恰一次；父恰2次；轮1仅暴露task；末阶段无tools；parent_policy真实扣账（commerce 1/research 1）；零拦截。
   - 坏批整批拒绝零子IO：空ID/同ID跨目标/同目标异ID/别名+规范重复/未知目标/批内非task（BATCH_EMPTY_OR_DUP_ID/BATCH_DUPLICATE_TARGET/BATCH_UNKNOWN_TARGET/BATCH_NON_TASK_DENIED）。
   - 消费门：已消费ID复用拒（ALREADY_CONSUMED_DENIED）；同一合法ID async并发consume恰一过；同目标async并发恰一过；未登记/ID-目标不匹配/伪造工具(write_todos/read_file/ls)零handler拒。
   - 两阶段硬帽：轮2伪造task诚实终止（SYNTHESIS_TOOL_CALLS_REFUSED，无额外handler、无第2次登记）；第3次父请求handler前拒（PHASE_CAP_PARENT_REQUEST_DENIED，handler 2/3）。
   - 超期限：policy拒（DEADLINE_EXCEEDED）零扣账；模型层DeadlineExceeded零扣账零HTTP。
   - 已派发后异常：传输失败→恰一handler、model_requests=2、单次tool_allowed、诚实ModelUnavailableError、无自动重启。
   - 计费：真实UnifiedBoundedChatModel预扣——第1笔真实预扣后脚本化MODEL_UNAVAILABLE，第2笔同budget/deadline/owner成功，两笔均入账（used 1→2）、零新begin_turn_budget；supervisor桶满(4/4)后BudgetExhausted零新增HTTP；全程同一TurnBudget对象。
   - 来源身份：真实wrapper identity再推导（read 30s/connect 5s/attempts=1/hidden_retries=False/env files来源）。
4. 既有原件核验未改写：identity v2 11/11、叙述负控6/6、B31 graph fixture 15/15、trio RT10/CE01/FL06 scored passed:true（含真实业务语义：RT10 cohort M13数字仅在Report、CE01 4core=3distinct+m01重复如实分列）；无原始用例/评分变更。
5. source绑定链：turn31_http_binding/pre_http_source_state runtime sha=69a5a565…==v5 entry0==live复核一致。

## 四、判定

- verdict=pass；recovery_verdict=pass；phase_verdict=pass；blocking_findings=[]（无）。
- 两个专项均为独立真实通过后合并判定；本审批仅是进入完整验收（full48）的前置专项，stage_approval=false，主终审另行派发。
- 局限见JSON tests_and_limitations（旧PID死活性为记录性结论、venv shim内部未拆解、B33两null不代填、受控探针声明、图级无重启验证非全runtime回路、D未运行full48）。

## 五、指纹

全部指纹为纯{真实路径:完整64hex}，见JSON同名fingerprints字段（本JSON自身按非循环约定排除；本MD已入表）。证据目录：Temp/u2_review/U2-04/U2-04-I2-and-phase-review-1/

written_at_utc: 2026-12-12T00:55:52Z by D (flash)
