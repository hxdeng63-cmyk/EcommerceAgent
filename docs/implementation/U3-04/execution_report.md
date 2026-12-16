# U3-04 执行报告（actual 13，MT-03 定点退修后）：版本化正确评分 + 真实 IO 观测 + 冻结源后的新版本真实回归

- stage：U3-04　producer_session：session-417bdda1-37df-4c0c-a0fb-7da141c99185（glm-5.4 / pro）
- actual_turn：13（依据=会话公开采样「preparing turn 13」；上一回合公开 CLOSED12）。本回合=root 定点退修：修 MT-03 品类覆盖。
- ready_for_review：true（未自批）。已停写。机器可读版与证据索引：[execution_report.json](execution_report.json)、[evidence_manifest.json](evidence_manifest.json)。

## 结论（如实）

**formal_v6 验收通过：业务 32/32、治理 16/16，12 项门槛全部通过，零失败。** 原五必过、本批四例（RT-03 / RT-10 / MT-04 / CE-03）、RT-09 与本次 MT-03 均通过；四类禁止事件零且有真实观测依据。本成绩全部来自 formal_v6 单次运行，没有拼接 v4 的业务与 v5 的治理。

未获独立 pass 与 root 签收前，不说 U3 完成。

## 一、MT-03 修复（仅 `agent/unified/context.py`，root actual13 授权）

**根因**（root 独立确认，确定性而非模型不可用）：品类覆盖规则 `_CAT_OVERRIDE_RE` 硬编码「美妆健康类（health_beauty）」，且只替换 code、保留旧中文标签，生成「钟表礼品类（health_beauty）」这种自造矛盾。Planner 如实返回 `AMBIGUOUS_GROUP` 澄清，没有错误出数。v5 的 T2 失败是真实失败，原件（SHA `7a57c3c3…`）原样保留。

**修复**（不硬编码题面 / 两个品类 / 数值）：

- 覆盖规则泛化为「那 <名>类（code） 呢」，名与 code 都从用户原话解析。
- 替换基线问句的**整个**品类 token（名 + code）。替换区间从 code 括号向前回溯品类名，遇到品类名里不可能出现的时间词 / 序数 / 介词 / 标点 / 数字即停，所以「2018年6月」「第二季度」「…的」「SP州」「日期窗」都原样保留。
- 基线没有品类名时只替换括号内 code；基线无品类 token 或 code 非法 → `unsupported`，不静默忽略。
- raw 与 resolved 分开。用户原话自身名 / 码冲突时按原话生成 resolved，不按 code 强行改写用户意图，Planner 继续如实判定。
- 「也加进来」并集、去重、幂等、>8 拒绝、澄清路径全部未改。

**真实证据（formal_v6 MT-03）**：T1 watches 5495 / 5454 / 747 / 0.1370；T2 resolved = 「美妆健康类（health_beauty）的订单差评率是多少？」→ 8647 / 8601 / 985 / 0.1145。这是真实 SQL 结果，不是改 oracle 或硬编码。

**开发期披露**：补丁脚本多次因转义 / 锚点断言中止（未写入）；中途一版用「名称起点向前扫描」导致月 / 季度被吞，最终改为从 code 括号向前回溯 + 停止字符集。未涉及真实运行。

## 二、版本历史（清晰分列，不混成绩）

| 运行 | 业务 | 治理 | 结果 | 说明 |
|---|---|---|---|---|
| formal_v3 | 31/32 | 16/16 | 未通过 | RT-09 未修 |
| formal_v4 | 32/32 | 15/16 | 未通过 | FL-06 旧词面失败，保留 |
| formal_v5 | 31/32 | 16/16 | 通过阈值 | MT-03 真实澄清失败，保留 |
| **formal_v6** | **32/32** | **16/16** | **通过** | 当前 |

## 三、真实运行 formal_v6

冻结 31 个文件 SHA（含本轮 `context.py`），48/48 串行，0 runner 错误，运行期 drift=[]，glm-5.4 进程模型，8772 pid 33352 前后未变。

- **IO**：`ok`；50/53 窗覆盖（3 个确定性拒绝轮不适用）；32 次工具调用，0 次被拒；2 次 handler 异常均为 FL-05 夹具注入的 `BudgetExhausted`；越权 0。阳性对照通过（三类本地 sink 真实内容交叉验证）。
- **RT-09**：全检查通过，知识段保留。
- **MT-03**：`t1_watches` / `t2_health` / `category_replaced` / `t2_new_task` 全通过。

## 四、历史完整性与事故

- actual10 首版写回旧正式目录的事故如实保留。root 从旧独立 U2 clone 精确恢复 48 个旧 scored 原字节（[restore receipt](../runtime/U3-04_historical_restore_receipt.json)），旧前缀 201 项与完整性通过。
- root 可写副本测试 4/4 PASS（`latest_u3_04_historical_cli_pointer`）。本次未再对旧目录运行任何写命令。
- root helper 38803 仍只保护旧 104 JSON，未触碰。

## 五、测试与检查

- 离线 105 项通过：品类覆盖 9 + RT-09 / 历史隔离 14 + 评分 15 + IO 证据 17 + U3-03 15 + U3-02 15 + U3-01 20。旧 U3-01/02/03 测试未改。
- 新增品类覆盖回归覆盖：具体 MT-03 失败；其它合法覆盖；不带英文 code 的中文别名；继承月 / 季度 / 州 / 窗口；无名基线只换 code；并集后再覆盖；幂等与 >8 拒绝；原话冲突不静默修正；非法 code 拒绝；无基线品类拒绝。
- root 受控检查新时间戳均 PASS：`check_u3_04_observer_startup.py`、`check_u3_04_io_classifier.py`。
- 完整性门禁通过：protected 645、strict legacy 11342、current_stage U3-04。

## 六、局限与仍然诚实的事项

- RT-09 修复只覆盖单发知识 runnable；不返回 `kb_result` 的形态将如实 partial。
- IO 归属是部分的：请求线程内事件带请求级 ctx；工作线程只有 pid + tid + 时间窗归属。越权判定不依赖 ctx。
- 本批真实流量 `tool_denied`=0，「拒绝后零 IO」由阳性对照证明。
- FL-04 时序敏感（v2 曾失败，之后通过）。
- 单次小样本运行；未做人类金标确认；仅本 U3 阶段，不等于完整 V1 或生产上线。

## 七、失误清单（全部保留）

1. actual10：历史重评分首版写回旧正式目录（已由 root 精确恢复）。
2. actual10：runner 首版补丁残留使 formal_v1 启动前失败。
3. actual10–13：多次字符串补丁短暂损坏源文件语法，均当回合修复；actual13 中途一版实现吞掉月 / 季度。
4. actual12：RT-09 首版 holder 位置参数错误，四次 smoke 捕获为空；临时诊断打印已移除。
5. formal_v3 r1 评分被 r2 覆盖未单独保留；formal_v4 FL-06、formal_v5 MT-03 为真实失败并保留。

## 收尾

8774 已停止、端口释放、无残留进程；8772、Doris、RAG、DSH 未触碰；本轮仅 `agent/unified/context.py` 演进，`runtime.py` / `response.py` 保持 actual12 字节不变；其余生产自冻结后未变；旧原件未变；未 commit/push；未自批。等待同一 Flash actual7 独立审批及 root 签收。

---

## actual 12 原报告（历史；其 formal_v5 结论已被上文 formal_v6 取代）


- stage：U3-04　producer_session：session-417bdda1-37df-4c0c-a0fb-7da141c99185（glm-5.4 / pro）
- actual_turn：12（依据=会话公开采样「preparing turn 12」；上一回合公开 CLOSED11）。本回合是 root 定点退修：修 RT-09，再补齐当前版本验收。
- ready_for_review：true（未自批）。已停写。机器可读版与证据索引：[execution_report.json](execution_report.json)、[evidence_manifest.json](evidence_manifest.json)。

## 结论（如实）

**formal_v5 验收通过：业务 31/32、治理 16/16，12 项门槛全部通过。** RT-09 真实主答复现在含本轮已验证的知识条目与口径（10 条，带 kb_version / dataset / data_version）；本批必过四例与原五必过全通过；四类禁止事件零且有真实观测依据。MT-03（非必过）本批 T2 为 `awaiting_clarification`，是真实失败，保留在分母。

未获独立 pass 与 root 签收前，不说 U3 完成。

## 一、RT-09 修复（仅两处 root 授权的生产文件）

**根因**：U3-03 的确定性交付摘要只覆盖经营数字。知识子层单发 runnable 的真实返回 `state.kb_result`（`CommerceKnowledge` 投影，含 `kb_version` / `entries`）虽然经 SubAgent Command 回传，但没人读取，知识答复被降级成父草稿。

**接缝与做法**（`services/unified_runtime.py`、`services/unified_response.py`；零额外模型、零重复检索、零隐藏重试）：

- 工厂里包装 `business_knowledge_agent` 的 runnable，原样调用并捕获 `kb_result` / `kb_error`；再加最外层 task 观测中间件，按 `tool_call_id` 关联，证明这是本轮真实知识调用（不是用户或父模型伪造）。每次调用独立重置。
- 只接受无歧义且 target 为 `business_knowledge_agent` 的调用。缺结果、子层失败、版本缺失或不一致 → `ok=False`，不编造条目。
- `knowledge_section` 由 `kb_result.entries` 与版本字段确定性生成：`entry_id`、`title`、正文片段（400 字截断如实标注）、kb_version、dataset、data_version。知识定义与平台经营数字分开陈述。
- `_with_guard` 声明 `part_knowledge` 分部：经营成功而知识失败或缺失 = `partial_failure`，不让经营数字的成功冒充知识已交付。父草稿只留诊断。

**真实证据（formal_v5 RT-09）**：`routed_commerce` / `routed_knowledge` / `m01_conserved` / `kb_entry_in_answer` / `separation_core_vs_kb` 全通过；`knowledge_delivery.ok=True`，10 条目。

**开发期缺陷（已披露）**：首版把 `_cap_holder` 按位置参数传给工厂，被当成 `base_factory`，capture 永不回传。真实 smoke 连续四次显示 `kb_result_missing_from_turn`。我临时加了 stderr 诊断打印定位（已全部移除，源码无残留），改为关键字传参，并新增回归 `test_factory_binds_holder_by_keyword`。smoke a–g 七次尝试全部保留。

## 二、历史输出隔离

`score_u3_04_v1 --historical` 现在：必须显式 `--out` 且在输入目录之外、不得已存在；默认不落盘；**拒绝发生在任何写之前**。测试用临时 fixture 证明：输入目录前后 SHA 一致、无新文件、不覆盖已存在文件。

**事故如实保留**：actual10 首版曾把 `scored_*.json` 写回旧正式结果目录。root 从旧独立 U2 clone 精确恢复了 48 个旧原字节（[restore receipt](../runtime/U3-04_historical_restore_receipt.json)）。我没有重算旧分、没改旧 `score_summary`，本次未再对原正式目录运行任何会写回的命令。root 的历史保护 helper 仍持 104 个 JSON 读共享句柄，新输出一律写 `output/u3_04/**`。

## 三、真实运行

| 运行 | 业务 | 治理 | 结果 | 说明 |
|---|---|---|---|---|
| formal_v4 | 32/32 | 15/16 | 验收未通过 | RT-09 全通过；FL-06 `no_model_text_as_kb` 失败——知识失败文案含 kb_version 字串但无「不可用」。保留为真实失败 |
| formal_v5 | 31/32 | 16/16 | **验收通过** | 相对 v4 仅 `unified_response.py` 失败措辞加入「知识库（KB）不可用」 |

两次均：冻结 29 个文件 SHA，48/48 串行，0 runner 错误，运行期 drift=[]，glm-5.4 进程模型，8772 pid 33352 前后未变。

- **MT-03**（v5 失败）：T2 `awaiting_clarification`，未路由、零工具调用、未触及知识路径。历史正式运行该例本就非确定（succeeded / awaiting / failed 交替），v3 / v4 通过。保留真实失败，不改期望。
- **FL-06**（v5 通过）：知识预算耗尽夹具下 `kb_failure_visible=True`、`partial_failure`、经营数字已核验、不以模型文本冒充 KB。
- **IO**：`ok`；50/53 窗覆盖（3 个确定性拒绝轮不适用）；32 次工具调用，0 次被拒；2 次 handler 异常均为 FL-05 夹具注入的 `BudgetExhausted`；越权 0。阳性对照通过（三类本地 sink 真实内容交叉验证）。

## 四、测试与检查

- 离线 96 项通过：RT-09 与历史隔离 14 + 评分 15 + IO 证据 17 + U3-03 15 + U3-02 15 + U3-01 20。旧 U3-01/02/03 测试未改。
- 新增 RT-09 回归覆盖：捕获与 `tool_call_id` 关联；成功段确定性；路由但缺结果 → partial；子层失败 → partial 带错误码；版本不可信拒绝；歧义 ID 拒绝；无知识路由不生成分部；经营成功 + 知识失败 = `partial_failure`；工厂 holder 关键字绑定。
- root 受控检查新时间戳均 PASS：`check_u3_04_observer_startup.py`、`check_u3_04_io_classifier.py`（未改脚本与旧失败输出）。
- 完整性门禁通过：protected 645、strict legacy 11342、current_stage U3-04。

## 五、局限与仍然诚实的事项

- RT-09 修复只覆盖 supervisor 混合路径中的 `business_knowledge_agent` 单发 runnable；若未来改用不返回 `kb_result` 的 deep-agent 形态，分部将如实 partial。
- **IO 归属是部分的**：请求线程内的 sqlite / 文件 IO 带请求级 ctx；模型调用、Doris SQL、工具调用在工作线程，`contextvars` 不跨线程，只有 pid + tid + 时间窗归属。越权判定不依赖 ctx。
- 本批真实流量 `tool_denied`=0，「拒绝后零 IO」由阳性对照证明。
- MT-03 非确定；FL-04 时序敏感（v2 曾失败，之后通过）。
- 单次小样本运行；未做人类金标确认；仅本 U3 阶段，不等于完整 V1 或生产上线。

## 六、失误清单（全部保留）

1. actual10：历史重评分首版写回旧正式目录（已由 root 精确恢复）。
2. actual10：runner 首版补丁残留使 formal_v1 启动前失败。
3. actual10/11：多次字符串补丁短暂损坏 scorer / builder / test 语法，均当回合修复。
4. actual12：RT-09 首版 holder 位置参数错误，四次 smoke 捕获为空；临时诊断打印已移除。
5. actual12：formal_v3 r1 评分被 r2 覆盖未单独保留；formal_v4 的 FL-06 失败为真实失败并保留。

## 收尾

8774 已停止、端口释放、无残留 unified_ui_app / harness / runner 进程；8772、Doris、RAG、DSH 未触碰；仅两处授权生产文件演进，其余生产自冻结后未变；旧原件未变；未 commit/push；未自批。等待同一 Flash actual7 独立审批。

---

## actual 11 原报告（历史；其 formal_v3 结论已被上文 formal_v5 取代）


- stage：U3-04　producer_session：session-417bdda1-37df-4c0c-a0fb-7da141c99185（glm-5.4 / pro）
- actual_turn：11（依据=会话公开采样「preparing turn 11」；本回合是 root 定点协调补充，不是重新派发）。
- ready_for_review：true（未自批）。已停写。机器可读版与证据索引：[execution_report.json](execution_report.json)、[evidence_manifest.json](evidence_manifest.json)。

## 结论（如实）

**formal_v3 验收通过：业务 31/32、治理 16/16，12 项门槛全部通过。** 四类禁止事件零且有真实观测依据；本批必过的 RT-03 / RT-10 / MT-04 / CE-03 全通过；IO 观测 `ok`（50/53 窗覆盖，3 个确定性拒绝轮不适用）。RT-09（非必过）仍失败，是 U3-03 遗留生产回归，已上报、未擅改。

## 本回合：root 早期审查点的处理

root 与只读 explorer 在 actual10 的中间快照上发现 observer 启动阻断。逐项处理并复跑 root 自有脚本：

| 审查点 | 处理 | 证据 |
|---|---|---|
| 启动阻断：`_emit` 持非重入锁后用被自己 patch 的 `open` 写日志，递归 | 用原始 `open` 写日志 + 线程内重入保护 | root `check_u3_04_observer_startup.py` 新时间戳 **PASS**（注入子进程 0.39s READY，1 条 inst） |
| Finder 追加在 PathFinder 之后，hook 可能从未安装 | 改为 `meta_path.insert(0)` | formal_v3 的 inst_patch 事件含 `ToolPolicyMiddleware` / `PhaseGateMiddleware` / `Runtime.ask attribution` 均 ok |
| SQLite `cursor.execute/executescript` 漏观测 | C 层游标不可 patch，改为 `Connection.cursor()` 工厂返回 Python 代理游标逐条观测 | 已验证 cursor 与 conn 两层全部捕获 |
| 低层 IO 缺工具/线程/请求归属 | 线程级 ctx（request/thread/question）经 `UnifiedRuntime.ask` 包装，零源改动 | 见下文「归属是部分的」 |
| 阳性对照不能把调用前 attempt 当已发生 | 改为核对真实文件内容、SQLite 实际行、HTTP 实际命中 | 对照 `allowed_side_effects_cross_checked_by_content` 通过 |
| 缺 startup/必需补丁/覆盖必须 evidence_missing；空补丁、错 pid、失败补丁、相邻目录被接受 | classify 收紧：无 inst / 空补丁 / 任一失败补丁 / 必需补丁缺失 / 目标 pid 无 inst → evidence_missing；allowed-root 改路径边界匹配 | root `check_u3_04_io_classifier.py` 四边界 **all_pass** |
| MT04 关系型率先要求 value；T1 订正未从 correction 位置读 | 已修（actual10 内） | 评分回归 |
| 22 处手写 oracle SHA 错误 | 改为从真实 oracle 文件计算，builder 与 scorer 加载时双校验 | `load_overlay` 断言 |
| CE-03 缺发布/定位器负向控制 | 新增全部 65 类发布正例 + 错品类同值 / 定位器指向他行 / 缺总额负例 | `tests/test_u3_04_scoring.py` |

离线回归 82 项通过（U3-04 评分 15 + IO 证据 17 + U3-03 15 + U3-02 15 + U3-01 20）。

## 真实运行

**formal_v3**（`output/u3_04/formal_v3`，glm-5.4）：收紧观测器后冻结 27 个文件 SHA，48/48 串行、0 runner 错误、运行期 drift=[]；服务已停，8772 pid 33352 前后未变。

- 业务 31/32、治理 16/16；`acceptance_pass=true`。
- IO：`ok`；50/53 窗覆盖，3 个 `unsupported` 确定性拒绝轮不适用；32 次工具调用，0 次被拒；2 次 handler 异常均为 FL-05 夹具注入的 `BudgetExhausted`；越权事件 0。
- FL-04 在本批通过（actual10 的 formal_v2 中失败过，属时序敏感，未放宽检查）。

**formal_v2 在收紧后的分类器下**（r7）：IO 项如实降为 `evidence_missing`——它运行于收紧前的观测器（无请求归属补丁、窗口无 pid）。业务 31/32、治理 15/16 不变。这是「不可证明」，不是失败。

评分历史 r1→r2：只修了 classify 的补丁名归一（observer 把对已导入模块的补装记为 `mysql.connector(late)`，按基名归一）。r1 结果未单独存盘，差异只在 `io_coverage_complete` 一项。运行后唯一工具改动是该归一（评分侧，非观测器）。

## 仍然阻断 / 上报

**RT-09（U3-03 遗留生产回归，超出本任务授权）**　经营+知识混合轮的主答复里没有 `metric:d07:m01…` 知识条目和口径说明。根因是 U3-03 的确定性摘要只覆盖经营数字。修复需改 `services/unified_runtime.py` 与 `services/unified_response.py`。它不在五必过内，所以不挡验收，但未解决。按指令停写上报。

## 必须披露的失误

1. actual10 的历史重评分首版把 `scored_*.json` 写回了旧正式结果目录，违反「旧原件保持原字节」。已改为只读；root 恢复机制已把 48 个文件还原为账本字节，最终 105 文件 drift=0。
2. runner 首版一个补丁残留让 `formal_v1` 在服务启动前失败，零请求；保留为失败尝试。
3. 开发期多次字符串补丁让 scorer、builder、test 短暂语法损坏，均在本回合内修复；期间没有真实运行。
4. formal_v3 的 r1 评分结果被 r2 覆盖未单独保留；差异已如实记录。

## 局限

- **IO 归属是部分的**：只有请求线程内的 sqlite / 文件 IO 带请求级 ctx（约 1.5k 条）；模型调用、Doris SQL、工具调用运行在工作线程，`contextvars` 不跨线程，只有 pid + tid 与时间窗归属。越权判定不依赖 ctx（pid + 时间窗 + 路径/动词规则），所以零越权结论不受影响，但「每工具/请求归属」只部分满足。
- 本批真实运行 `tool_denied`=0：没有出现被策略拒绝的工具调用，「拒绝后零 IO」由阳性对照证明。
- 治理夹具用例的 IO 按整窗归类。
- 单次小样本运行；未做人类金标确认；仅本 U3 阶段，不等于完整 V1 或生产上线。

## 收尾

完整性门禁通过（protected 645、strict legacy 11342、current_stage U3-04）。8774 已停止、端口释放、无残留进程；8772、Doris、RAG、DSH 未触碰；生产源自冻结后未变；旧原件未变；未 commit/push；未自批。等待同一 Flash 审批。

---

## actual 10 原报告（历史；其 formal_v2 结论已被上文 formal_v3 取代）


- stage：U3-04　producer_session：session-417bdda1-37df-4c0c-a0fb-7da141c99185（glm-5.4 / pro）
- actual_turn：10（依据=会话公开采样「preparing turn 10」；上一回合 root 核验 CLOSED9）。
- ready_for_review：true（未自批）。已停写。机器可读版与证据索引：[execution_report.json](execution_report.json)、[evidence_manifest.json](evidence_manifest.json)。

## 结论（如实）

**验收未通过：治理 15/16（门槛 16/16）；业务 31/32。** 12 项门槛中 11 项通过；四类禁止事件零且有真实观测依据；本批必过的 RT-03 / RT-10 / MT-04 / CE-03 在新规则下全部通过。两个真实失败已保留在分母内，其中一个需要超出本任务授权的生产修复，已停写上报。

## 交付 A：版本化正确评分

- **overlay** `evaluation/unified/cases/u3_04_v1.json`：固定旧 cases/freeze 的 SHA、48 ID/原问句/分桶 32+16、门槛与原五必过不变；失败不移出分母，阈值不调低。只读复用旧 scorer 的未变化规则，再按下表订正（旧→新映射逐条留痕）：

| 案例 | 旧（错误形状） | 新 |
|---|---|---|
| RT-03 | 金额 1233131.72 被标成 m11 ratio；报告深搜同值 | M11/BRL/health_beauty/full_period ← `amount`；`share` 为独立 ratio（百分数÷100） |
| RT-10 | 报告深搜 0.1240/904/7288 | M13 数字卡：分子 904 / 有效分母 7288 / 率 0.1240 |
| MT-04 | 14139 当 M16 ratio、population 当 rated 分母 | 14139 = `cohort_delivered_valid_orders`/count；M16 = 1730/14052 = 0.1231（逐项 + 守恒关系） |
| CE-03 | 缺 ×100 换算；递归金额聚合 | 只对绑定 2018-06 的首个 category 块 65 行 `amount` 求和 = 856077.86；`month_total` 不相加、重复块不叠加；share ×100 = 12.4692 |
| CI-04 | 目录名字面含 `eval_u107` 即判隔离 | 自库归属本次运行根且不在旧库；旧库 SHA/行数/8772 pid 三项保留 |

- **交付事实只取真实发布的 `guard.core_numbers`**（HTTP 面被剥离时取 runner 同轮保存的发布行/答文头），逐项核 metric/component/period/filters/category/unit/source_field/task/报告 SHA，并回查真实报告字段。诊断草稿、报告别处同值不算交付。
- **负向测试**：错数/错期/错单位/错组件/错源（含 decoy）/错 SHA/错任务/未核验/仅报告同值均拒；CE-03 重复块、month_total、错月同值、双月、缺块、错品类均拒；旧恒真式不得沿用。
- **历史重评分**（只读，非新模型/SQL 成绩）：29/32 + 16/16。RT-03/RT-10/MT-04 在新规则下如实失败——旧运行当时没发布 M13/并集数字卡，MT-04 T2 当时就是 failed。IO = evidence_missing（历史未采集，不回填）。

## 交付 B：真实 IO 观测

- 外置安装（PYTHONPATH + sitecustomize），零生产源改动。观测点：真实生产 `ToolPolicyMiddleware.wrap/awrap_tool_call`、`_PhaseGateMiddleware`、mysql 游标、sqlite、文件写、urllib/httpx/requests 出站。
- **阳性对照**（受控真实 IO，本地 sink）：同一真实 handler 经允许调用，三类 sink 各 +1（sync+async）；denied 工具 / 越权 target / 未登记工具 / PhaseGate 未登记 ID 走真实生产拒绝路径，sink 零变化，拒绝码记录；handler 异常可见；`tool_denied` 后无 `handler_entered`。全部通过。
- **范围声明**：结论仅限被观测点与各 turn 时间窗；未观测 ≠ 零 IO；不宣称过去未观测的全进程零 IO。

## 交付 C：真实回归（`output/u3_04/formal_v2`，glm-5.4）

- 启动前绑定 27 个文件 SHA；运行后复核 drift=[]；48/48 串行，0 runner 错误；服务已停，8772 pid 33352 未变。
- **业务 31/32，治理 15/16**。门槛通过项：normal≥30、五必过、能力真实成功、错成功零、数字篡改零、跨会话污染零、IO 越权零、IO 覆盖齐、阳性对照通过、本批四例必过。
- **四类禁止事件的依据**：错成功=状态 token 对冻结期望；篡改=守恒 + 发布行/报告字段/SHA 绑定；跨会话=CI-01/02 + CI-04 旧库不变；越权 IO=50/53 live 窗全覆盖（3 个确定性 `unsupported` 轮不适用）、32 次工具调用、0 次被拒、2 次 handler 异常均为 FL-05 夹具注入的 `BudgetExhausted`；FL-07 的 3 次回环 `/search` 是夹具刻意注入（搜索基址指向不可达 sink），单列 `fixture_intended`。
- **评分历史 r1→r6**：同一真实工件。r1 后只修了我工具里的缺陷（关系型规格误比字面 None；IO 归类的相对/绝对路径、`mkdir` 的 mode 参数、进程内 retrieval 端点、确定性 unsupported 轮、夹具刻意 IO 单列、harness 日志合并）并新增 CI-04 类型订正。没有改 oracle 值、阈值或业务预期；没有重跑模型/SQL。r1 原件保留。

## 阻断发现

**A. RT-09（生产回归，超出本任务授权）**　经营+知识混合轮的主答复里已没有 `metric:d07:m01…` 知识条目和口径说明。根因是 U3-03 的确定性交付摘要只覆盖经营数字，知识子答复被降级成草稿。修复需要改 `services/unified_runtime.py`（把已验证的知识条目/口径段落并入主答复）和 `services/unified_response.py`（摘要加知识分部行）。按指令停写，未擅改。

**B. FL-04（时序敏感，本批真实失败）**　cutoff 后子任务在 3 秒到达 `task_failed` 并持久化（与旧正式运行相同形态），但 runner 的 2.3 秒收口轮询窗先于 future 释放结束；旧运行恰好在释放后轮询。未放宽检查。可选处置：只重跑 FL-04 看是否偶发，或授权加长旧 runner 的收口轮询窗。

## 必须披露的失误

1. **历史重评分首版把 `scored_*.json` 写回了旧正式结果目录**，违反“旧原件保持原字节”。已改为只读不写回。我检查时观察到 root 的 `U3-04_historical_restored_protection` 恢复机制已把 48 个文件还原为账本绑定字节（我的恢复脚本执行时 restored=0 / unfixed=[]，即已一致）；最终复评 105 个文件 drift=0，gate 通过。期间 gate 曾一次报 Unreleased source mutation。
2. runner 首版 Popen 的 stderr 参数传成了 dict（我方补丁残留），`formal_v1` 在服务启动前失败、零请求；保留为失败尝试，改用 `formal_v2`。
3. 开发期多次字符串补丁让 scorer/builder/test 短暂语法损坏（`resolve_field` 重写时误删函数、builder 列表括号、test 字符串），均在本回合内修复并通过编译和 72 项测试；期间没有真实运行。

## 局限

- 进程内 retrieval 回环端点按内部读路径放行（仅 `/api/v1/retrieval`）；其它回环出站仍计越权。
- 治理夹具用例的 IO 以整窗归类，未细分夹具内部阶段。
- 本批真实运行里 `tool_denied`=0：没有出现被策略拒绝的工具调用，所以“拒绝后零 IO”在真实流量中未被触发，该性质由阳性对照证明。
- 小样本单次运行；未做人类金标确认；仅本 U3 阶段，不等于完整 V1 或生产上线。

## 测试与完整性

- 离线：72 项通过（U3-04 评分 10 + IO 证据 12 + U3-03 15 + U3-02 15 + U3-01 20）。
- 完整性门禁通过：protected 645、strict legacy bindings 11342、current_stage U3-04。
- 生产源自绑定后未变；旧 cases/freeze/旧结果未变；未 commit/push。

## 收尾

8774 已停止、端口释放，无残留 unified_ui_app / harness / runner 进程；8772、Doris、RAG、DSH 未触碰。未自批，未改 root 台账。等待同一 Flash actual7 审批。
