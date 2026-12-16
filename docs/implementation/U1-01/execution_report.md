# U1-01 执行报告 rev2（B1/B2 修复轮）

- 性质：**交付同一独立 Flash C 复审**；继承 C5 独立 fail（`U1-01_pre_review-1.json`=ed622b71…，verdict=fail），未换审查者。非自我批准。
- 会话 `session-0ff5c6be-7ba1-4503-8ac2-d1902f162c07` 第 **4** 实际回合（前次 CLOSED3=A3 首交付，已封存为 `execution_report.rev1.json/.md`，字节=`9f5996a2…`/`456ca02d…`；root 13 文件源封存实核一致）。

## changed_files（完整清单；非报告文件实 SHA）

**本轮修改/新增**
| 文件 | SHA256 | 变更 |
|---|---|---|
| `services/unified_dispatcher.py` | `1d876f7e…1ab2c73` | **B1+B2 核心**：`_FutureTrackingWorker(CommerceWorker)` 子类登记 per-task future（冻结源零改动）；释放=`PermitReleaseRule.may_release(state, worker_future_done)` 唯一 predicate；admit/idle 同接 future 信号；handle 构建+start+submit 全程受保护，异常自动持久补偿+安全收回；业务已启动让位 |
| `services/unified_commerce_adapter.py` | `16237db3…fd10f7` | wait_settled 增 poll_s 透传（接口缺陷修复，行为不变） |
| `probes/probe_u1_01_core.py` | `c9d86f86…b3524b2` | 保留原 27 断言；T10 改为不经 wait_settled 的 get() 轮询断言 |
| `probes/probe_u1_01_closure_control.py` | `aae698b9…f1e4977` | **新**：C5 反例定向回归 11 项 |
| `probes/probe_u1_01_real_two_conversations.py` | `1fcab969…ccc35ffd` | **新**：真实两会话同问句探针 |
| `probes/evidence/core_result.rev2.json` | `f799a9df…413273fb` | 27 checks 全过 |
| `probes/evidence/closure_control_result.json` | `5aa488b4…2fbedf2` | 11 checks 全过 |
| `probes/evidence/real_two_conversations/20261207T104820/real_two_conversations_result.json` | `7eba36cb…da99b336a` | 7 checks 全过；含 27 文件全树 SHA manifest |
| `…/conversations/conv_c03ea043…/tasks/ct_f87a8378269748fd/report.json` | `de7b6788…634ad1` | 会话A 真实原 Report |
| `…/conversations/conv_8bbd2e66…/tasks/ct_872a79049dbb4830/report.json` | `8beb1737…360361f5` | 会话B 真实原 Report |
| `execution_report.rev1.json/.md` | `9f5996a2…`/`456ca02d…` | A3 原报告等字节归档 |
| `execution_report.json/.md` + `rev2.json/.md` | path-only 不自指 | 当前报告与等字节 rev2 副本 |

**本轮未变（实核一致）**：`unified_tasks.py` `fa153479…`、`probe_u1_01_real_bridge.py` `2d9912e4…`、`core_result.json` `b342c5ae…`、`real_bridge_result.json` `626ae2bf…`、`real_bridge_artifacts/*`（含 `014a6ae7…`）；冻结 `contract.py`=7e4b8078…、`commerce_worker/tasks/tx` 与 645 封存一致；审批/采用/cases 全部无漂移；gate baseline 开工+收口各一次 pass 645。

## 逐发现修复状态

| 发现 | 状态 | 证据 |
|---|---|---|
| **U1-01-PRE-B1**（wrapper-runner finally 提前释放） | **fixed** | 收口=真实 per-task future 完成（含冻结 `_finish` 终态原子落库+checkpoint 连接关闭+work item 出池）。N1 负控：`_finish` 门控窗口内（runner 已返+awaiting 持久+future pending）→ 不释放、槽位保持 1/2 不超发、`may_admit_next_reply=False`；第二会话合法并发恰 2/2；正控：开门→future 完成→`execution_settled` 释放、单次对账。closure N1（7 项） |
| **U1-01-PRE-B2**（submit_created 后失败恒 queued；start 失败掉槽） | **fixed** | 调度器保护路径内自动持久补偿（queued→interrupted+task_interrupted+掩码原因）+安全收回；`get()` 轮询即见 interrupted+`INTERRUPTED_ON_STARTUP`，全程不调 wait_settled。N2=start 失败不掉槽；N3=`_pool_submit` 确定性失败（C5 probe2 同法：task_created+task_interrupted 齐备、无业务执行）；N4=让位正控（业务已启动→`compensation_aborted` 台账、正常收口释放、不误杀不双释放） |
| **ROOT-U1-01-REPORT-SCHEMA**（缺 changed_files） | **fixed** | 本报告顶层完整 changed_files |
| **CANCEL-RACE** | 不修（root 假设已被 probe3b 反证撤回） | 零回退补丁；冻结取消语义零触碰；陈旧 docstring 属 documentation-only 未改 |
| 非阻断 N1/N2/N3 | answered/respected | 27 项 fixture 断言按实际覆盖声明；N1-N4/N6 留 U1-02；FactRef 全量守卫留 U1-04 |

## 真实两会话证据（REAL；各自独占 namespace）

- 会话A `conv_c03ea043…` → `ct_f87a8378269748fd`，Report SHA=`de7b6788…`；会话B `conv_8bbd2e66…` → `ct_872a79049dbb4830`，Report SHA=`8beb1737…`。两次真实 v3 Planner LLM+真实 Doris SQL 全链 succeeded（事件链含 sql_ok）。
- 同会话再提交同题：A/B 均 dedup_existing、同 task_id、事件与 acquire 数不变=**零新 SQL**；不换 namespace、不加 nonce。
- 证据树持久保留（无 rmtree）：`probes/evidence/real_two_conversations/20261207T104820/`（27 文件：两任务 Report JSON/MD、plan、decision、checkpoint.sqlite、checkpoint_reopen.json、任务/事件/links 三库；调度线程关闭后实算全树 SHA manifest 绑定于 result JSON）。

## 真实调用分母（如实）

- **turn3 A3 历史**：4 尝试/3 成功/2 证据完整=**作者自报历史，不可独立复核**（B 审计与 root 采纳同口径）；仅 `ct_10420614167e4e4b`（`014a6ae7…`）留档可独立核；原临时引用悬空作为历史局限如实保留；不删除、不重建。
- **本回合新探针**：真实执行尝试 2、成功 2、业务失败 0；另有 1 次探针自身缺陷（poll_s 形参）导致的无效尝试（2 个已派发任务被提前收场，部分目录已清理不冒充证据）；复用提交 2 次（零新 SQL）。
- **网络分类**：真实调用了既有 LLM 服务与 Doris（真实网络调用发生）；未做网页 research；不以「内网」否认网络调用。

## 门禁核验事实（非阶段审批）

真实桥接=pass；ID 可追溯=pass；并发/FIFO/去重/隔离=pass（27+11 checks 无退化）；真实收口语义=pass（负控/正控/让位全覆盖）；无绕开持久层=pass；提交/失败持久可见=pass。裁决权在独立复审。

**ready_for_review = true**（仅为可送审状态，无自我 pass）。停写，等待同一 Flash C 会话复审；不进 U1-02。
