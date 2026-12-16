# U1 方案定点复审 · U1-PLAN-review-2

**verdict = pass**（方案层通过，无新阻断）· **plan_review_only = true** · plan_sha256 `1d57e59c8fdeac5a8b3807801a328b3f8e81f200fda566c9f3ee34ae1d01f515`（实算复现，22870B）· reviewer_session `session-c9f00221-a892-4dc0-9c4c-2a682e7aa76b`（flash，承接初审同一会话）· **actual_review_turn = 2**（公开 turnBoundary `openTurnStartSeq=319, lastTurn=2`）

> 范围：仅定点复审 B1/B2 的 8 处修订与 N1–N7 吸收。**U1 实施仍 0/8；方案通过 ≠ 任何阶段已执行/已审批/已放行**。48 例正式冻结件（`evaluation/unified/cases/`）**本轮尚不存在**（`stages.json` 已标 `case_files_exist_now:false`，方案 §7 亦写明不得伪称已冻结）。本轮未开发 U1、未调用业务 LLM/SQL/RAG/网络、未改计划/任务包/生产代码。初审两件与 root 的 revision_1 归档**全部保留未改**（SHA 仍 `fdf09fb1…`/`cc8e3a81…`，与归档副本逐字节一致）。

## 1. 原阻断逐项裁定

**U1-PLAN-B1 → resolved（4/4）**
- 方案 §3.2：去重键明写为「（conversation_namespace, normalize(resolved_question)）」；会话独占持久 TaskStore（`output/unified/conversations/<服务端生成并校验的conversation_id>/_system/…`）；「namespace 由构造期 SQLite 路径确定，**不是给旧表虚构 namespace 列**」；「不得按 turn 换库/加 nonce」；「新 U1 去重只在同一 conversation 内成立…原 M5 单 store 的全服务去重作用域**不**带入 U1」。
- 跨会话归属：「跨会话同题必须各自新建不同 task_id，各自生成绑定自身 task_id 的完整报告与 report_sha/result_ref，**事实数字允许一致，禁止取用另一会话的任务/引用**」；「原 M5 库与 8772 **只并存回退，不迁移或借用其遗留任务行**」；「所有任务访问先检查其 conversation 归属」。
- U1-01_execute.txt 增 (a)(b)(c)(d) 实测：两会话同问句→不同 task_id/各自报告且事实值可相同；同会话重复→同 task_id 且无新 SQL；固定 store 路径与旧 M5 并存关系；竞争下全局活跃 ≤2、FIFO、**许可不泄漏**。
- U1-03_execute.txt：「**同一 conversation 先前 turn 任务**只能与本轮 resolved_question 匹配复用；不跨 conversation 复用，不借用 M5 遗留任务行」；stages.json U1-01.gate 同步追加「去重限同会话；跨会话同题不同 task/报告归属…有真实并发/许可释放证据」。
- 并发侧：按会话独立 TaskStore+绑定其 Worker（惰性创建/闲置释放，不按 turn 新建）；新 Dispatcher 在**实际 worker.submit 前**取进程级共享容量 2 并维护同会话 FIFO，终态/取消/中断真实收口时释放，重复复用不重复占许可；保留「max_workers=2 仅每实例有效，不代替新全局容量」。

**U1-PLAN-B2 → resolved（4/4）**
- stages.json：U1-00.owner 增「**root 采用 evaluation/unified/cases/ 与 U1_case_freeze_adoption.json**；B 仅 Temp 草案」；U1-00.gate 增「正式 48 例/oracle 落 evaluation/unified/cases/ 并由 manifest 逐例/文件 SHA 及 root 采用记录绑定…端口与单进程绑定已落盘」；顶层增 `case_freeze_anchor`/`case_adoption_record`/`case_files_exist_now:false`。
- U1-00_execute.txt：「root 复核后**必须采用落盘** evaluation/unified/cases/（cases.json、oracle、freeze_manifest.json），由 root 采用记录绑定 manifest SHA 后再调 prompt…**只有 Temp 稿不得放行**」。
- U1-07_execute.txt：「逐例/文件 SHA 与 U1-00 正式 freeze_manifest 和 root 采用记录比对…**不得在本阶段才确定案例**」；U1-01..07 各任务文件统一新增回填句。
- 方案 §7：冻结锚点 = `evaluation/unified/cases/freeze_manifest.json`；含 cases.json/oracle 各文件 SHA、**每例 case_id 及规范化 JSON 的 SHA（明确 UTF-8/sort_keys/分隔符算法）**、版本/责任方/时刻、32+16 分母与 30/32、16/16 阈值、能力归属、正式/开发集分离；采用记录 `U1_case_freeze_adoption.json` **绑定 manifest SHA（manifest 不自指）**；「U1-07 证明执行的就是 U1-00 冻结 48 例」。

## 2. N1–N7 吸收

全部 resolved：N1 §6.1 改「参数全文」并与 `U1-00_spawn_pro.json` 逐项一致（含 output_fields 七项）；N2 两条 HTTP 路径扣同一 turn 账 + 经 `build_v3_planner(model=…)`/`production_runner_v3(planner=…)` 注入新有界适配、不改旧连接器不 monkeypatch；N3 限定单进程/单 worker、多进程先改存储租约；N4 截止后 child 显式用户态（§3.4+§7 新行+U1-06）；N5 三能力各占一例端到端成功 + 各能力失败不伪成功（不扩大 48 分母）；N6 缓存未落盘=边界未知不得判失败，主路径改 receipt+`dsh_worker_result`；N7 如实写 8773 已占用，选择落 `docs/implementation/U1-00/selected_binding.json`，U1-05/07 按 SHA 绑定，不终止占用者。**残留旧措辞扫描命中数均为 0**。

## 3. 本轮新证据：N2 接缝真实可满足

- `services/commerce_planner_policy_v3.py:152` `build_v3_planner(*, model=None, knowledge=None)`；`agent/commerce/planner.py:152` `CommercePlanner.__init__(model=…)`，planner 对模型的**鸭子面仅 2 方法**：`identity()`(:453)、`draft_with_repair(messages, validate)`(:455)。
- `services/commerce_production_v3.py:41-45` `production_runner_v3(..., **kw)` → `kw.pop("planner")`，`:53` 回退 `build_v3_planner(knowledge=…)`；`tests/commerce/test_round3_v3_modules.py:76` 已实测 `planner=` 注入。
- 传输级扣账粒度已存在：`services/commerce_model.py:79-86` `_call_once`「传输层不自行重试」、`attempt_counter += 1  # 调用前计数`、`chat_completion(..., max_attempts=1)`；`draft_with_repair` 最多 2 轮 → 单 invocation ≤2 次真实尝试，与「发送前增量口径」一致。
- **冻结门禁无冲突**：`evaluation/commerce/grader_v3/grader.py` 对 `model_attempts/llm_responses/counters/rule_shortcut` **零引用**（runners 仅记录 `model_identity` 为证据），故新适配器换传输身份不破冻结 grader。`services/commerce_model.py` 在冻结 179 内；`services/m4_llm_client.py` **不在** —— 方案「不改」是主动收严而非冻结强制。

## 4. 新阻断发现

**无**（`new_blocking_findings: []`）。本轮未发现新引入的不可执行命令、循环门禁、伪造完成通道或不可满足约束。

## 5. 本轮新非阻断（建议在 U1-00 探针固化，不阻断派发）

1. **R2-N1 namespace 需覆盖 events 库对**：`services/commerce_tx.py:37-46` `AtomicStore(tasks_db, events_db)` 用 `ATTACH DATABASE ? AS evdb` 做跨库原子事务；计划示例只点名 tasks 库。建议 U1-00 契约写明**每会话 namespace 同时拥有 tasks 与 events 两库**（同 `_system/`），否则 AtomicStore 跨会话成对将破坏隔离。
2. **R2-N2 connect/read 需自持传输**：`services/m4_llm_client.py:262-268,299` `chat_completion(..., timeout_s=30.0)` 用 `httpx.Client(trust_env=False, timeout=timeout_s)`，**单一标量超时**，无法分别表达 connect≤5s/read≤30s。建议探针断言新适配器自建客户端并设 `httpx.Timeout(connect=5.0, read=30.0)`，且不改 `commerce_model.py`/`m4_llm_client.py`。
3. **R2-N3 许可释放观测点未固定**：方案已写死不变量（submit 前取许可、终态/取消/中断真实收口释放、必须验证不泄漏、实际并发 ≤2），但未固定**观测机制**（状态轮询/事件订阅/runner 包装）。建议 U1-00 契约固定一种，U1-01 证据按单一规则判定。
4. **R2-N4 失败路径下每 Commerce 子任务 2 次配额会被 planner 独占**：实测 L-12 `model_attempts=2/llm_responses=0`（draft+一次修复即用满）。建议 U1-02 写明该路径以「**预算耗尽**」显式状态收口，不得记为错误成功或静默丢弃。
5. **R2-N5 U1-00 门禁含 root 侧产物**（cases 采用记录 + `selected_binding.json`）：建议执行报告分列「A 交付」与「root 采用/绑定」，避免把 root 侧缺口记在 A 头上，**但不得因此放宽门禁**。

## 6. 指纹 / 局限 / 放行

当前计划 + 11 个任务包文件的实算 SHA256 见 `review2.json`（不自指、不绑定 root 动态记录 `U1_planning_artifacts.json`）。初审两件未被改动。
**本轮更正声明**：`review2.json` 中 U1-05_execute.txt 的 SHA 曾被我写成 63 字符（漏一个 `0`），已在本回合收尾前改为 64 字符实测值，并逐条复验 12 项指纹全部与实际文件逐字节一致；**该任务包文件本身自 root 修订后未被任何方改动**（root 的 `U1_planning_artifacts.json` 12 项记录亦已逐条复验，与实际文件全部一致）。
局限：方案通过≠阶段执行/审批；48 例冻结件本轮不存在，不判其内容质量；未重跑 M5；未运行 §6 派发命令；未核 flash 后续额度；R2-N1…N2-N5 为基于源码的**未实测建议**，非实测失败。
放行：本方案（`1d57e59c…`）**方案层通过，可按 §6.1 派发 U1-00**；后续阶段仍逐阶段独立审批 + root 核 CLOSED 与当前 SHA。R2-N1…R2-N5 建议写入 U1-00 探针与契约验收项（不构成派发前置）。U1-00 审查须独立核：48 例冻结件真实存在且逐例/文件 SHA 与采用记录一致、`selected_binding.json` 真实落盘、模型注入与传输计数接缝可行、旧基线零漂移。

**独立审查者 C · `session-c9f00221-a892-4dc0-9c4c-2a682e7aa76b` · flash · turn 2 · 结束回合**
