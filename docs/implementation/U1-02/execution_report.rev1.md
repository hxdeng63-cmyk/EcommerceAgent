# U1-02 执行报告（统一 Supervisor 与三个专业能力）

- 性质：**交付同一独立 Flash C 审查**；非自我批准。会话 `session-0ff5c6be…` 第 **5** 实际回合。
- 前置已核：U1-01_review=`a9f12ee7…`（2/8 通过）、prior 报告=`ffb3d39e…`、gate baseline 开工+收口各一次 pass 645、contract=`7e4b8078…` 等冻结件零漂移。

## changed_files（完整清单，实 SHA）

**新增模块（5）**
| 文件 | SHA256 | 要点 |
|---|---|---|
| `agent/unified/budget.py` | `50fac867…da4179e` | 契约 TurnBudget 复用/接线/导出；TurnDeadline=唯一 180s 时钟（常量=契约） |
| `agent/unified/model.py` | `52a36a07…6110dd` | UnifiedBoundedChatModel（read30/connect5、attempts=1、HTTP 前扣账、bind_tools 标准）+ BoundedChargedCommerceModel（冻结 CommerceModel 子类，`_call_once` 前原子预扣 `commerce_analysis:<child>`） |
| `agent/unified/tool_policy.py` | `e741b1a1…37afef` | 父层 3 名硬名单（GP 运行前硬拒）/子层禁扩散/denied 双层/sync+async |
| `agent/unified/specialists.py` | `e94da070…813300c` | commerce=确定性桥 CompiledSubAgent；knowledge=真实只读 KB+registry；research=真实 Tavily+SSRF 守卫抓取；子层各自编译+策略+有界模型 |
| `agent/unified/supervisor.py` | `c1575bd6…166b6` | 可注入 create_deep_agent 工厂；每 turn 编译；无 checkpointer |

**授权演进（3 项，root 已归档旧 SHA）**
| 路径 | 旧→新 | 状态 |
|---|---|---|
| `services/unified_tasks.py` | fa153479→fa153479 | **未改**（列入覆盖） |
| `services/unified_dispatcher.py` | 1d876f7e→1d876f7e | **未改**（列入覆盖） |
| `services/unified_commerce_adapter.py` | 16237db3→**d2ec8bff** | 改：增 `turn_budget_provider` 缝 + `_effective_runner` 经 `build_v3_planner(model=BoundedChargedCommerceModel(...))` 注入新有界 Commerce 传输；无 provider 时与已批版行为等价 |

**探针与证据**
- `probes/probe_u1_02_policy_budget.py` `d7b0d5e3…` → 16 checks 全过（[policy_budget_result.json](docs/implementation/U1-02/probes/evidence/policy_budget_result.json) `cfc3b75e…`）
- `probes/probe_u1_02_real_e2e.py` `7f975d12…` → 绑定运行 11 checks 全过（[real_e2e/20261207T113449/real_e2e_result.json](docs/implementation/U1-02/probes/evidence/real_e2e/20261207T113449/real_e2e_result.json) `78623ba7…`，内含 13 文件树 SHA manifest）
- commerce 真实 Report：`ct_5a6b62f298874864` = `115c369b…`（同树 report.md/plan/decision/events/trace/charts/checkpoint+任务/事件/links 三库）
- 当前报告 path-only 不自指。

## 机制证据（fixture 16 checks）

- **GP 硬拒**：task(general-purpose) → POLICY_REJECTED、handler_called=False、GP 零执行；
- **合法路由**：task(commerce_analysis_agent) → 桥子能力真实被调（分派计数+1）；
- **多 tool_calls**：同响应 task(GP)+execute 两调用各自拦截；**execute canary=真实文件零副作用**；StateBackend 虚拟默认断言；
- **子层**：targets=() 任何 task 拒（sync+async），合法工具放行；
- **预算前置**：不可达端点 → MODEL_UNAVAILABLE 且扣账=传输笔数；第 5 次 supervisor / 第 3 个 commerce 子任务 → BudgetExhausted 零副作用零 HTTP；`MODEL_UNAVAILABLE ≠ BUDGET_EXHAUSTED`；
- **180s 截止**（注入短值验证机制，生产=契约 180s）：超时后拒绝发起新请求、不计费零 HTTP；
- **跨线程**：commerce child 构造期显式绑定（2+2 恰用尽、第 3 子拒）。

## 真实 E2E（绑定运行；3 次真实运行史全部保留）

| 能力 | 结果 | 证据 |
|---|---|---|
| commerce | 真实 Graph **succeeded**（14.3s），Report=`115c369b…`，Planner 桶 used=1/2 且 ledger=传输笔数 | ct_5a6b62f298874864 |
| knowledge | 真实 KB（kb_version=`commerce-m5-kb-v1`，28 条）+registry；答案引用 `method:m16_cohort_caliber`/`m15_representative_rule`；chats 2/2 | turns.knowledge |
| research | 真实 Tavily 搜索+公开抓取（URL/HTTP200/检索与抓取时间分字段）；**模型如实声明 2016 页面不得冒充 2018 同期依据**；chats 2/2 | turns.research |
| supervisor | 真实路由 `business_knowledge_agent`（chats 2/4），答案如实转述（margin_rate 无出处=不编造） | turns.supervisor |

**统计口径（承接 NF1，addendum=`a61f3125…` 已附）**：本轮 3 次真实 e2e 运行（含 2 次失败运行全部保留）——task 提交 3、graph 成功 3、失败 0、中断未知 0；真实传输失败 1 笔（run2 research ReadTimeout，如实保留，后续新回合通过=非隐藏重试）；预算拒（发送前）run1 3 笔（分体工具缺陷，已改组合工具；拒绝零副作用实证）；每笔扣账=每笔传输一一对应（逐 run JSON 为准）。**dev 面不冒充正式 48 例成绩。**

## 失败与修复（全部保留）

F1 新代码多轮迭代缺陷（pydantic 字段/middleware name/task description 形参等）；F2 run1 分体工具超桶 → 组合工具设计（非放宽预算）；F3 run2 ReadTimeout 真实失败保留；F4 P2-G 首版误发 4 笔真实调用 → 改实例级不可达端点（零外呼），扣账已计。

## 门禁核验事实（非阶段审批）

三能力真可调用=pass；名单父子全覆盖=pass；GP 不可达=pass；越权无真实 IO=pass（canary=0）；预算请求前生效=pass；无隐藏重试=pass；路由失败不伪装=pass。裁决权在独立复审。

**ready_for_review = true**（仅为可送审状态，无自我 pass）。停写，等待同一 Flash C 审查；不进 U1-03。
