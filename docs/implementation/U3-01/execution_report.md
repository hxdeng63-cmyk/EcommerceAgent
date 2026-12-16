# U3-01 执行报告（候选 2）：默认混合请求接入，保留多轮和任务语义

- stage：U3-01　候选：2　producer_session：session-417bdda1-37df-4c0c-a0fb-7da141c99185（glm-5.4 / pro）
- actual_turn：2（依据=会话公开采样「preparing turn 2」；上一候选 root 核验 CLOSED1、public open=5；以 root 下次核验为准）。
- ready_for_review：true（未自批）。已停写。机器可读版：[execution_report.json](execution_report.json)。
- 保留的第一回合报告：[retained_attempt1_execution_report.md](retained_attempt1_execution_report.md) / `.json`（sha256 `b84af305…d55a`，与 root 绑定一致）。第一版的真实原件 `output/u3_01/real/run1/**`、`output/u3_01/evidence_manifest.json`、三份源码清单与启停回执均未覆盖。

## root 三项预检的修复

root 预检 `Temp/u3_root/known_risks_20261212T230836.json` 三项全 fail；修复后重跑同一脚本 3/3 pass（`v2/root_known_risks.json`，控制性预检，非独立审批）。

| 编号 | 修复 | 边界回归 |
|---|---|---|
| PRE-01 | 近况澄清规则只在「确含经营统计意图且无研究需求」时触发；「近况+业务名词」计为缺月经营统计 | `test_near_term_boundaries`：纯研究「最近情况」→ research 不澄清；「经营近况+同期物流背景」→ 零 submit 澄清并保存 `deferred_question`，下一轮「2018年6月。」恢复 mixed；MT05 语义不变 |
| PRE-02 | 子任务 `awaiting_clarification` 时持久化 `clarify_pending` 与完整 pending（code、`deferred_question`=原混合意图、needs、child_task_id、state），未验证引用亦保留 | `test_11_…`：真实 TaskStore/dispatcher + 受控 planner 澄清 runner；同月重申幂等复用同一任务，换月产生新任务并恢复 mixed |
| PRE-03 | 编排开始后逃逸的任何异常统一标记，不整轮重试、不再调用编排/submit；失败落库异常不掩盖原错；回执透出 `orchestrated_child_task_id` | `test_12_…`（编排成功后 `_persist` 抛 OperationalError：编排 1 次、submit 1 次、子任务保留）、`test_13_…`（编排与落库同时失败：返回原错） |

未提高预算、未重置 deadline。修复只落在 `agent/unified/context.py`、`agent/unified/conversation.py`、`services/unified_runtime.py`；其余入口文件候选 2 未再改。授权外既有文件零修改；root 脚本及其输出历史未改。

## 测试结果

### 控制性离线（fixture，非实库成绩）

| 项 | 结果 | 证据 |
|---|---|---|
| `tests/test_u3_01_default_entry.py` | 20 通过（候选 1 为 16，新增 4 项边界回归） | `v2/unittest_run.log` |
| root 三检查 | 3/3 pass | `v2/root_known_risks.json` |
| 冻结 48 例逐 turn 解析对比 | 144 run，10 run 有差异，与候选 1 同一组 | `v2/resolver_compat.json` |

10 处差异仍只在冻结通道为显式 supervisor / research / harness 的用例；conversation-auto 通道零差异。原 48 用例、scorer、runner、正式结果未改未重跑。

### 真实端到端（固定新源码、真实重启加载，glm-5.4 进程参数）

数据面 `output/u3_01/v2/**`（独立 conversations / runtime / real）。服务 pid 39628，启停回执 `v2/start_receipt.json`、`v2/stop_receipt.json`。4 个真实模型重轮次，请求全部 HTTP 200，无磁盘回放。

| 场景 | 结果 |
|---|---|
| 默认页面提交（未动下拉框，请求体 `auto` / `conversation`） | 路由 commerce + web_research；`ct_cd725401acf34982` succeeded，guard=published，turn_index=1；m01=856077.86、m02=6099；页面背景来源为 IBGE URL |
| A1「经营概况，并补充同期巴西物流背景」（无 thread_id） | awaiting_clarification，无任务，0.082 s；回显 thread `d2088182-…` |
| A2「2018年6月。」（携回显 thread） | 恢复 mixed，仅 1 个 commerce 任务 `ct_a9f8361449a14f8e`；m01=856077.86 |
| A3「换成7月呢」 | 换月继承（source_turn=2），新任务 `ct_cd10c115d9f148d5`；m01=867953.46、m02=6159 |
| B1 显式 `capability=commerce`（独立 thread） | commerce succeeded，与 A 隔离 |

报告 / SQL 指纹：页面 `62a0bfec…cfec` / `de8795b7…cf42`；A2 `0ccc368b…9489` / `de8795b7…cf42`；A3 `eeea3022…d2a` / `def78537…a92b`。来源 URL 与日期在 `A.A2` / `page.submission.json` 的 sources 中（IBGE，2018-07-13）。

复算：`v2/evidence_manifest.json` 19 项检查全真（含「请求全 200」「无磁盘回放」「运行期生产源码未变」）。原件在 `output/u3_01/v2/real/run1/`。

真实服务上**未**演练的三类（仅有受控证据）：子任务真实澄清后补月恢复 mixed（真实序列中缺月澄清发生在提交前）、落库故障注入、纯研究「最近情况」的真实检索轮。

## 取证脚本修订（v2）

- 会话根不再硬编码：由真实 `result_ref` 定位，无报告时用 `U301_CONVERSATIONS_ROOT`。
- 续采防覆盖、防冒充：只有请求身份一致且 meta 记录原 HTTP=200 的原件才可读取，并标注「replayed-from-disk」为非新实测；本次 v2 无一回放。

## 局限

1. Supervisor 合成正文的既有缺口不变（可能不转述数值、路径前缀失真）；以结构化字段为准。
2. 显式 `mode=supervisor` 仍是直通路径，未改。
3. 纯经营缺月仍由 planner 澄清；提交前澄清只作用于混合需求。
4. PRE-02 同月重申按既有同题幂等复用澄清态任务，换月才新建。
5. thread_B（同步会话路径）任务 `in_flight.released=false`、`worker_future_done=true`，属既有观测形态；停服时 active_business=0。
6. 意图分解为确定性词面规则；真实实测仅 4 个模型重轮次；未跑 full48。

## 发现

- 阻断：无。
- 非阻断：Supervisor 合成正文缺口；`_with_guard` 在仅有 web 片段来源的混合轮新增 evidence（数字授权集未放宽），同样作用于显式 supervisor 轮。

## 收尾

8774 已停止（pid 39628 退出、端口释放），8772 pid 33352 未触碰，无残留 `unified_ui_app` 进程，无悬挂 worker future。未派发下一项，未自派审批，未改 root 台账。
