# U1-02 执行报告 rev3（turn10：glm-5.4 解阻塞尝试轮）

- 继承独立 FAIL：`U1-02-review-1.json`=`e372bcbe…`；同一 Flash C 复审。非自我批准。
- 会话 `session-0ff5c6be…` 第 **10** 实际回合。**用户授权**：`model_override="glm-5.4"` 两步法（先零代码探测）。

## 第一步 探测（零生产代码改动）

[probe_glm54_availability.py](docs/implementation/U1-02/probes/probe_glm54_availability.py)（`9b83b976…`）→ [glm54_probe_result.json](docs/implementation/U1-02/probes/evidence/glm54_probe_result.json)（`d7c0a105…`）：
- glm-5.4 短请求 200 / **2.41s** ✅
- **真实 9.1k planner prompt：200 / 4.72s / 有效 JSON** ✅（read≤30 单次）
- 对照：glm-5.3-flash 同 prompt 此刻已恢复 12.72s（早间为间歇 ReadTimeout/1302）
- 判定 `AVAILABLE_AND_FAST` → 进入第二步。

## 第二步 透传与运行（默认行为 100% 不变）

| 文件 | 新 SHA | 变更 |
|---|---|---|
| `agent/unified/model.py` | `a89da4b0…35049` | NF6 协议转换/逐笔登记表/白名单响应证据面 |
| `agent/unified/tool_policy.py` | `108bfa0b…78581` | 截止/白名单/预算三重门 + TASK_TARGET_ALIASES 确定性别名归一 |
| `agent/unified/specialists.py` | `1a628668…773d93` | topic 清洗/SDK 异常诚实返回/allowed_fetch rev3 显式重试/降级注册面/model_name 透传 |
| `agent/unified/supervisor.py` | `adf25db1…2bc1d9` | 缺省唯一 180s 时钟/显式 StateBackend/description 逐字原文纪律/透传 |
| `services/unified_commerce_adapter.py` | `7630e371…e7aa6` | model_override 透传（prev `1b599fa9…`） |
| `services/unified_tasks.py` / `unified_dispatcher.py` | fa153479 / 1d876f7e | **授权内零改动** |

**探针**：repair_mechanism（20/20 复跑）、real_supervisor_e2e `74b695d3…`（--model/--only/父模型 responses 证据面）、U1-01 回归副本 27+11 全过；gate baseline 收口 pass 645。

## 三能力真实绿证（经 Supervisor 统一工厂，逐项）

| 能力 | 绿证运行 | 要点 |
|---|---|---|
| **commerce** | `20261209T140844`（glm-5.4，4/4 checks） | created→succeeded→verified；planner glm-5.4 单笔 **5.6s** 扣账；Report=`1e380464…`；owner 绑定/links 同 ID 真实可核 |
| **knowledge** | `20261209T135543`（glm-5.4）+ `124808`（默认） | 路由+真实 KB/registry，kb_version=`commerce-m5-kb-v1`（28条） |
| **research** | `20261209T124808`（默认） | 真实 Tavily 搜索+公开抓取，URL/检索/抓取时间分字段 |

## ⚠ 单运行三绿仍被上游突发阻塞（如实）

三 turn 连跑时首 turn（commerce）多次 4 聊内无有效派发→supervisor 桶耗尽（429 族/ReadTimeout 混合、快失败）；research 遇单聊 ReadTimeout 或双派发第 3 次入口拒（NF1 正确行为）。**13 个真实运行目录全部持久保留**（SHA 清单在 JSON rev3），逐笔 charged/attempt 数组完整在案——不再使用≈口径。

今日新增修复记录：T10F1 model_name 语义冲突；T10F2 topic 清洗；T10F3 description 纪律（修后 commerce 绿证）；T10F4 别名归一部分缓解。

## 门禁核验事实（非阶段审批）

机制 20 + U1-01 27+11 于 rev3 生产复跑全绿；三能力各自有工厂路由真实绿证；单运行三绿被外部突发限流阻塞（逐笔在案）。

**ready_for_review = false**——按『不造成功』原则如实报告 root：代码项全部完成；待上游稳定后由 root 再派一轮（同一探针、零新代码）即可补单运行三绿。
