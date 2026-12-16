# U3-01 执行报告：默认混合请求接入，保留多轮和任务语义

- stage：U3-01　producer_session：session-417bdda1-37df-4c0c-a0fb-7da141c99185（glm-5.4 / pro）
- actual_turn：1。依据=会话公开时间采样「preparing turn 1」；作者不能自读公开 turnBoundary，seq 8325 取自 `docs/implementation/runtime/u3_status.json`，请 root 以派发收据复核。
- ready_for_review：true（未自批）。已停写。
- 机器可读版：[execution_report.json](execution_report.json)

## 做了什么

默认契约 `mode=conversation`、`capability=auto` 不变。`resolve_turn` 增加确定性的能力分解（经营统计 / 口径解释 / 公开背景），纯经营仍走受控快速路径；需要两类以上能力的轮次记为 `mixed`，在 `ConversationSession.ask` 内经持久历史 → `resolve_turn` → 既有两阶段 Supervisor 执行；纯公开背景记为 `research`。

- 预算、绝对 deadline、PhaseGate、task/target 门禁、数值与来源守卫全部复用；未提高预算；能力组合轮失败不整轮重试。
- commerce 子层收到的是经营统计分句（补全问题），`user_utterance` 为用户原话逐字，一次 submit。
- 缺月份的混合请求先澄清（零 submit、零 SQL、零父模型调用），挂起原话；下一轮补月后恢复原混合意图，只提交 1 个 commerce 任务。有基线月份则继承并记 `source_turn`。
- 原话、补全问题、显式/继承条件、任务状态、已验证引用、研究来源逐 turn 写入既有 `unified_turns`。
- 同步 API 未传 `thread_id` 时回显服务端绑定的真实 `thread_id`；非法值 400。
- 显式 `mode=supervisor` 与 `capability=commerce/knowledge/research` 保持可用。

改动文件（均在授权范围内，diff 见 `diffs/`）：`agent/unified/context.py`、`agent/unified/conversation.py`、`agent/unified/specialists.py`（仅原话/补全问题绑定）、`api/unified_router.py`、`services/unified_runtime.py`、`static/unified/app.js`。`static/unified/index.html` 未改。授权外既有文件：零修改。

## 测试结果

### 控制性离线（fixture，非实库成绩）

| 项 | 结果 | 证据 |
|---|---|---|
| `tests/test_u3_01_default_entry.py` | 16 通过 | `output/u3_01/offline/unittest_run.log` |
| 冻结 48 例逐 turn 解析对比（快照 vs 当前，×3 种 force） | 144 run，10 run 有差异 | `output/u3_01/offline/resolver_compat.json` |

10 处差异全部落在冻结通道为显式 supervisor / research / harness 的用例（RT-07/09/10、CE-01/04/05/07、FL-05/06/07）；冻结 conversation-auto 通道零差异。原 48 用例、scorer、runner、正式结果未改未重跑。

离线覆盖：auto 混合经 `resolve_turn` 进 Supervisor 且仅 1 个 commerce 任务、原话/补全问题分列落 links、同题 `dedup_existing`、混合基线换月继承、缺月澄清零 submit → 补月恢复原意图仅 1 任务、thread 隔离、纯研究/纯口径不误澄清、显式 mode/capability 兼容、编排失败落库且不重试、零路由诚实回执、重启 `running→interrupted` 不重放、HTTP `thread_id` 回显续接/400/异步受理落库。

### 真实端到端（glm-5.4 进程参数，Doris 真实值）

服务：pid 42340，数据面 `output/u3_01/**`，启停回执 `start_receipt.json` / `stop_receipt.json`。真实模型重轮次共 4 个。

| 场景 | 结果 |
|---|---|
| 默认页面提交（Playwright chromium，未动下拉框，请求体 `capability=auto`、`mode=conversation`） | 路由 commerce + web_research；任务 `ct_18a3dbd19d734bff` succeeded，guard=published，turn_index=1；m01=856077.86、m02=6099（2018-06） |
| A1「经营概况，并补充同期巴西物流背景」（无 thread_id） | awaiting_clarification，无任务，0.078 s；返回 thread `51cdbdb6-…` |
| A2「2018年6月。」（携回显 thread） | 混合闭环，resolved=「2018年6月经营概况，并补充同期巴西物流背景」；仅 1 个 commerce 任务 `ct_c606191be0aa4523`；m01=856077.86 |
| A3「换成7月呢」 | resolved 换月，继承 source_turn=2；新任务 `ct_6674504405fa4b2d`；m01=867953.46、m02=6159（2018-07） |
| B1 显式 `capability=commerce`（独立 thread） | commerce succeeded，与 A 的 conversation/thread 均不同 |

三任务均 `in_flight.released=true`、`worker_future_done=true`，停服时 active_business=0。

报告与 SQL 指纹：

| 轮次 | report_sha256 | SQL sha256 |
|---|---|---|
| 页面 | `7d6dd904…9b86` | `5114eb39…30d1` |
| A2 | `a5e8694e…a547` | `5114eb39…30d1`（与页面同月同题同 SQL） |
| A3 | `64d99d17…b35a6` | `def78537…a92b` |

来源 URL/日期：响应 `sources` 含 IBGE `https://agenciadenoticias.ibge.gov.br/…/21746-em-maio-setor-de-servicos-cai-3-8-frente-a-abril`，published_at 2018-07-13；页面来源面显示同一 URL。

复算：`output/u3_01/evidence_manifest.json`，17 项检查全真（页面默认契约、路由、数值、来源、澄清零任务、thread 绑定、links 原话/补全问题、换月继承、隔离、worker 收口、运行期生产源码未变）。原件目录 `output/u3_01/real/run1/`。

保留的失败：`api.result.attempt1_error.json`、`api.result.attempt2_error.json`。两次均为取证脚本的元组解包错误，A1–A3 原件从磁盘回放，未重复发起模型请求。

源码清单：`source_manifest_before_real.json` / `source_manifest_after_real.json` / `source_manifest_final.json`。真实运行期间生产源码零变化；前后清单间唯一变化是取证脚本 `u3_01_real_e2e.py` 自身。冻结文件零变化。

## 局限

1. Supervisor 合成正文沿用既有行为：本轮正文称「未包含报表数值，无法转述指标数字」，并把报告路径前缀写成 `output/conversations`（实际 `output/u3_01/conversations`）。数值、SHA、来源以结构化字段为准且全部校验通过。既有合成层缺口，不在本项范围。
2. 显式 `mode=supervisor` 仍是既有直通路径（不经 `resolve_turn`、不写 `unified_turns`），为保持冻结用例行为未改。是否收拢由评审决定。
3. 纯经营统计缺月且无基线月份时，仍由真实 planner 澄清（会产生 awaiting_clarification 任务行）；提交前零 submit 澄清只作用于混合需求。
4. auto 下「宏观/外部统计 + 要来源」类问句会判为 mixed：经营分句交 planner 可能如实失败，背景分句由研究子层交付。
5. 意图分解是确定性词面规则，未覆盖的表述回落既有 commerce 默认路径并由 planner 诚实拒绝。
6. `kind=web` 的来源可能无发布日期。
7. 真实实测规模小（4 个模型重轮次），未做并发与压力。未跑 full48。

## 发现

- 阻断：无。
- 非阻断：上述第 1 条；另外 `_with_guard` 原先在混合轮只有 web 片段来源时不产生 evidence（页面背景来源为空），本次用来源视图生成证据记录，叙述数字授权集仍只取可信 pack。该变化同样作用于显式 supervisor 轮的输出面（新增 evidence，属增量）。

## 收尾

8774 已停止（pid 42340 退出、端口释放），8772 pid 33352 未触碰，无残留 `unified_ui_app` 进程，无悬挂 worker future。未派发下一项，未自派审批。
