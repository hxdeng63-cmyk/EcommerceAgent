# U3-03 执行报告（候选 3）：RT-03 / RT-10 数字投影和与真实交付一致的最终文案

- stage：U3-03　候选：3　producer_session：session-417bdda1-37df-4c0c-a0fb-7da141c99185（glm-5.4 / pro）
- actual_turn：9（依据=会话公开采样「preparing turn 9」；上一候选 root 核验 CLOSED8；正式 Flash 仍 CLOSED5，尚未派 actual6 复审，本轮没有新的正式 fail）。
- ready_for_review：true（未自批）。已停写。机器可读版与证据索引：[execution_report.json](execution_report.json)、[evidence_manifest.json](evidence_manifest.json)。

## 候选 3：只修文案与对应漏检

**业务、SQL、页面的真实成绩来自 actual 8（候选 2）。本轮没有调用模型、SQL 或浏览器，也没有启停服务。**

root 在候选 2 的真实 A3 主答复里指出：研究事实的总标题和总引导仍写「研究子层已核来源……仅作同期背景」「见文末『已核来源引用』……仅作同期背景」，把 2024 回顾文档和无日期网页统称成已核、同期；而取证脚本的检查只看标题前 40 个字符，真正的「同期背景」落在截断之后，所以错误地返回 true。

修复（生产文件只有 `services/unified_runtime.py`、`services/unified_response.py`）：

- 总标题改为中性：「背景与研究事实（研究子层返回的来源：本地已核文档与网页片段分列标注；公开资料，非平台数据口径；与上述经营数字相互独立，不作因果结论）」。
- 来源脚注总标题不再把全部 web 称「已核」：「来源引用（……local_verified=已核本地文档，web=网页片段）」。
- 总引导改为「背景与研究来源：见下方研究事实段与文末来源引用（研究子层交付；与经营数字相互独立，是否同期及时效见各条目标注，不作因果结论）」。
- 条目标注不变：本地已核 doc 标识、URL、事件期、发布时间、事实值、limitations（含全国≠Olist）、回顾性资料「非同期」、无日期网页「不作同期依据」。
- 取证脚本去掉 40 字截断，改为对全部来源总标题/总引导整行验收；禁词只针对这些行，条目里的「非同期 / 不作同期依据」不会误拒。

**测试**：U3-03 15 项（候选 2 的 14 项预期未改，新增 1 项：旧标题、旧引导、以及统称出现在 40 字之后的超长标题都被判失败，新标题通过且条目标注不误拒）；U3-01 20 项、U3-02 15 项回归通过，合跑 50。root 四项检查与完整性门禁通过。

**受控重验**（`v3/format_revalidation/format_revalidation.json`）：用候选 2 真实 A3 的原始 HTTP 响应（已核 FactRef、commerce_summary、sources）和真实 `report.json`，沿同一生产拼装路径 `UnifiedRuntime._with_guard` 重新生成主答复。10 项检查全真：候选 2 的旧标题被新检查命中；重验后标题中性；条目标签保留且不被误拒；来源 URL 保留；经营数字与 guard 状态不变；父模型草稿未发布。**这是当前格式代码对既有真实工件的受控重验，不是过去的实测已使用本版。** 记录了输入 SHA 与当前生产源 SHA。

### 页面首轮原件的准确披露（订正候选 2 的表述）

候选 2 取证时我漏设 v2 会话根环境变量，首轮 api/page 的报告收集失败；续采时页面阶段被真实重跑，并覆盖了 `attempt1/page` 里的首轮页面文件。

- **可由服务端状态核验**：提交库里的 4 条提交记录（两次运行各两条，全部 published），以及两个会话目录里的任务行、报告、links、turns、events。run_a 的两个任务 `ct_9fe45b328ba740f0`、`ct_23d9df81d86d40b2` 与 run_b 的两个任务均 succeeded。
- **原始字节已无法恢复**：run_a 的页面截图、页面 DOM 文本、REST 轮询原件。
- **当前真实页面证据是 run_b**（`v2/real_attempt1/page/**`）。我不声称首轮所有原件完整保留；两次运行与首轮 verify 的那 1 项 false 都计入披露，旧 verify 结果未改。盘点见 `v3/page_attempt_recoverability.json`。

局限同候选 2（见下），另：摘要里「背景与研究来源」一行与研究事实段标题紧邻，措辞略重复，本轮未重跑页面。

阻断发现：无。

---

## 候选 2（actual 8，已由 root 归档；业务/SQL/页面真实成绩来源）

- stage：U3-03　候选：2　producer_session：session-417bdda1-37df-4c0c-a0fb-7da141c99185（glm-5.4 / pro）
- actual_turn：8（依据=会话公开采样「preparing turn 8」；上一候选 root 核验 CLOSED7；以 root 下次核验为准）。
- ready_for_review：true（未自批）。已停写。机器可读版与完整证据索引：[execution_report.json](execution_report.json)、[evidence_manifest.json](evidence_manifest.json)。
- 候选 1（actual 7）已被同一 Flash 判 fail（`docs/implementation/reviews/U3-03-review-1.json`，3 项阻断），由 root 归档（报告 sha256 `25bf8227…c84a`）。候选 1 原件 `real_attempt1/` 与 `output/u3_03/**` 未覆盖；下文「候选 1」部分为其原内容，其中「1273 个品类」的表述错误已在本文订正。

## 候选 2：正式审批三项阻断的修复

| 阻断 | 修复 | 证据 |
|---|---|---|
| BLOCK-1　M13 无 component 可改指非 monthly 来源 | 新增按身份的来源域静态核验，放在任何定位器解析之前：只看 (metric_id, component, unit, source_field)，不依赖目标字段是否存在或数值是否匹配。M13 无论 component、指向何处都必须是月度链白名单字段，否则 `M13_SOURCE_DOMAIN_TAMPERED`。删除「非 monthly 或无组件声明则回落通用校验」的分支。cohort 身份同样前置 | root `check_u3_03_source_scope` 全 pass：同值的 `stats.decoy.rate`、`stats.cohort.m16_overall.rate_4dp` 均拒绝，合法 M13 通过；合法 M16 cohort 引用仍通过 |
| BLOCK-2　全期判定不排除额外过滤/日期范围 | `fixed_params` 的键必须恰为 `{n}`，任何其它键（states/window/months/嵌套月份/品类）即不判全期。新增正向 SQL 身份：`execution.sql_sha256` 必须等于受控全期模板按 n 重建的语句指纹，且报告 `sql_refs` 包含该指纹 | root check 三种变体均不判全期；回归覆盖 13 种变体，全部不出行且伪造全期引用被拒 |
| BLOCK-3　把品类月行数写成品类数 | 订正：`COUNT(DISTINCT category)=74`，`COUNT(*)=1273` 是品类×月份行数 | v2 独立 SQL 分列两列 |

root 的补充验收（研究正文在 Flash 初审中列为非阻断）：

- **可读研究事实**：混合轮主答复新增「背景与研究事实」段，由研究子层已验证的结构化来源确定性生成：发布方、URL 或本地 doc 标识、event_period、发布时间、事实值、limitations。回顾性资料标「非同期」，无日期网页标「不作同期依据」，公开资料标「非平台数据口径」，与经营数字相互独立、不作因果结论。不发布父模型草稿，不扩大经营数字白名单。
- **页面品类身份**：核心数字表新增「品类（行）」列，与「品类集合（筛选）」分列。
- **恒真子式**：取证脚本里的 `all(k[3] != "BRL" or True …)` 已移除，换成实际检查。

本轮改动的生产文件只有 `unified_fact_guard.py`、`unified_runtime.py`、`app.js`；投影、response、`catalog_ext.py`、adapter 相对候选 1 未再改。原 SQL、Planner、旧用例/scorer、旧审批均未动。

## 候选 2 测试结果

### 控制性离线（非实库成绩）

| 项 | 结果 |
|---|---|
| U3-03 单测 | 14 通过（候选 1 的 10 项预期未改，新增 4 项） |
| 回归 | U3-01 20 项、U3-02 15 项通过（合跑 49） |
| root 四项检查 | 全 pass |
| 完整性门禁 | 通过 |

新增回归：M13 同值 decoy/cohort 拒绝；全期 13 种元数据/SQL 身份变体拒绝；研究事实段的标识/时间/局限/非同期标注/无因果词；页面品类身份列；混合轮主答复含研究事实。

### 候选 1 真实工件在当前 guard 下重验

69 行核心数字（API 7 轮 + 页面 2 轮的候选 1 原报告与 SHA，未 mock `load_report`）全部通过。**候选 1 的真实请求运行于候选 1 代码**，这只证明同批工件在新版 guard 下逐项通过。

### 真实端到端 v2（新版代码真实重启加载，`output/u3_03/v2/**`）

| 轮次 | 结果 |
|---|---|
| 全期品类 Top10 | `ct_5baefef344e74613`，published，20 行，全部全期且带品类身份；top1 = health_beauty 1233131.72 / 0.0933 |
| 2017年11月配送超时 | `ct_8d597434b3c4491e`，published；904 / 7288 / 0.1240 |
| 混合（超时 + 同期巴西物流背景） | 复用上一任务；经营摘要 + 研究事实段：ABIN 罢工起始（标回顾性、非同期，附局限）、IBGE 服务业 PMS 2018-05/06（URL、事件期、发布时间、事实值，limitations 含「全国口径≠Olist」）、无日期网页标不作同期依据 |
| 同语义重复 Top10 | `dedup_existing`，同一任务 |

默认页面（未动下拉框）：显示 M13 的 904 / 7288 / 0.1240（约 12.40%）；Top10 每行有品类身份（health_beauty 等）、金额、占比，时期「全期」。

独立只读 SQL：Top10 与 API 逐一相等；品类去重 74 个、品类月行 1273、总额 13221498.11；M13 一致。22 项复算全真。SQL 指纹三分不变，无二次哈希。

## 必须披露的失误（候选 2 原文；可恢复范围已在候选 3 部分订正）

收集证据时我漏设 v2 会话根环境变量，首轮 api/page 的报告收集失败。续采时页面阶段被真实重跑了第二次，并覆盖了 `attempt1/page` 内的首轮页面文件。两次页面运行都是真实的默认页面请求，**可恢复的只有服务端提交记录与会话目录里的业务状态**（`v2/page_attempts_recovery.json`，4 次提交全部 published）；首轮页面的截图、DOM 文本与 REST 轮询原件已无法恢复。首轮 verify 因收集失败留有 1 项 false，补齐后的 verify2 全真；原始请求的 HTTP 状态、时延与响应 SHA 保留在证据清单。

## 局限

1. 研究事实段是结构化字段的确定性呈现，不是连贯叙述；event_period 与 limitations 原样带入，个别文本较长。
2. 页面只显示答复前 400 字符（UI 路由既有截断），混合答复在页面上只到首条研究事实；完整答复见 API 响应。
3. 摘要里「背景与研究来源：见文末引用」与研究事实段措辞略重复，未为此重跑。
4. Top-N 占比分母来自模板定义，报告自身无法单独验证。
5. 零分母、部分交付只有控制性验证；小样本，未跑 full48；冻结 RT-03 断言形状不一致仍 fail 保留。

阻断发现：无。

## 收尾

8774 已停止（pid 8228），8772 pid 33352 未触碰，无残留进程。未自批，未推进 U3-04，未改 root 台账与旧审批。

---

## 候选 1（actual 7，已归档）原报告内容

（以下为候选 1 原文，其中「1273 个品类」应为「品类去重 74 个、1273 为品类月行数」，见上方订正。）

- stage：U3-03　producer_session：session-417bdda1-37df-4c0c-a0fb-7da141c99185（glm-5.4 / pro）
- actual_turn：7（候选 1；已被 root 归档）。

## 原失败与修复

| 原件 | 实际失败原因 | 修复 |
|---|---|---|
| RT-03 全期品类 Top10 | 任务成功、报告存在，但品类块列为 `category/flag/amount/share`、`fixed_params={n:10}` 无月份；投影不认作品类块也无月可绑，数值面为空 → `verification_failed` | 只凭 SHA 绑定报告自身元数据判定全期品类块（`fixed_params` 含整数 n 且无任何月份参数；块列含 category/amount/share 且无 ym/month_total）。逐行绑定金额（BRL）与占比（ratio, 4dp），时期=`full_period` |
| RT-10 2017年11月配送超时 | 报告行 `[2017-11, 904, 7288, 0.1240395170]`，API 没有 M13 数字卡 | 新增 M13 投影：分子 `late_orders`、有效分母 `base_orders`（count 组件）、率 `late_rate_raw`（ratio，4dp） |

边界：

- **不缺月就当全期，不退回最大月份**：`fixed_params` 缺失或含月份时不判全期，伪造引用返回 `PERIOD_UNVERIFIABLE`；月度/跨月类别行原有时期防篡改不变。
- **Top-N 不做求和守恒**：占比分母是全部品类总额，不要求 Top-N 之和等于总额；报告自身无法验证这一点，`conservation_ok` 如实为 null。
- **M13 守卫按身份触发**：`(component, unit, source_field)` 必须命中白名单；`late/base` 的 4dp 必须等于率；分母为 0 不发布；声明值必须是 4dp，拒绝更高精度；改指任意非 M13 字段拒绝。只核 M13 自身，不要求 M16 字段；M16 的 cohort 规则不受影响。
- **确定性交付摘要**：主答复只由已验证数字、真实任务状态和分部结果生成。模型转述降为诊断草稿（`model_narrative_draft`），不再作为主答复。摘要本身仍过越界扫描，数字白名单没有扩大。混合轮保留来源 URL/日期，并注明与经营数字相互独立、不作因果结论。

改动：`services/unified_fact_guard.py`、`services/unified_report_projection.py`、`services/unified_runtime.py`、`services/unified_response.py`、`static/unified/app.js`。`catalog_ext.py` 与 `unified_commerce_adapter.py` 未改。原 SQL、指标口径、数仓、Planner、旧用例/scorer 均未动；编码覆盖仍 8/20。

## 测试结果

### 控制性离线（以 U2 真实报告为只读结构夹具；非当前实测）

| 项 | 结果 |
|---|---|
| U3-03 单测 | 10 通过 |
| 回归 | U3-01 20 项、U3-02 15 项通过（合跑 45）；root 三项检查全 pass |
| 完整性门禁 | 通过 |

覆盖：全期 20 行绑定与 top1=1233131.72；改期/改单位/改品类/改值拒绝；元数据缺失或含月不误判全期；M13 的 10 类错误形状拒绝；零分母诚实不发布；M13-only 工件不依赖 M16 字段；摘要替换错误草稿、失败不发布、部分交付如实分列。

### 真实端到端（固定新源码，`output/u3_03/**`，glm-5.4 进程模型）

| 轮次 | 结果 |
|---|---|
| 全期品类 Top10 | 任务 `ct_d0f9e60413554b82`，published，20 行核心数字，时期全部为全期；top1 = health_beauty 1233131.72 BRL / 占比 0.0933 |
| 2017年11月配送超时 | 任务 `ct_b456a9367ee94182`，published；分子 904、有效分母 7288、率 0.1240 |
| 混合（超时 + 同期巴西物流背景） | 同题复用上面的任务；数字与研究来源同轮交付 |
| 同语义重复 Top10 | `dedup_existing`，同一任务，0.095 s |

四轮主答复都是确定性摘要，含对应数字，不含「无法转述 / 未包含 / output/conversations」。混合轮的模型草稿仍写着错误路径和「未附带具体数值」，已降级未发布。

默认页面（未动 mode/capability，全新会话）：第一轮显示 M13 的 904 / 7288 / 0.1240（约 12.40%）及中文标签；第二轮显示全期 Top10，时期列为「全期」。截图在 `real_attempt1/page/page.after.png`。

独立只读 SQL（与生产模板不同写法）：Top10 与 API 20 行逐一相等；品类去重 74 个（1273 为品类×月份行数）、总额 13221498.11，top1 占比的分母是该完整总体；M13 的 904 / 7288 及 4dp 率一致。18 项复算全真（`real_attempt1/verify4/verify.result.json`）。

SQL 指纹三分，无二次哈希：报告 token（Top10 `7c6601e3…`、M13 `1d771672…`）；模板指纹（`e08fe956…`、`95f42dcd…`）；按目录键重建的语句文本 SHA-256 与 token 逐一相等（重建不是恢复旧字节）。独立核验语句记录在 `statements_actually_sent`。

运行期生产源码未变（服务启动后、任何真实请求前绑定 13 个文件）；启动后只改过取证脚本的序列化与键规范化。保留的失败尝试：verify（Decimal 无法序列化）、verify2/verify3（键规范化错误）。

## 需要评审注意

1. **开发期事故已披露**：一次补丁脚本写文件异常，曾把 `unified_fact_guard.py` 截断为 0 字节。当即从 U3-03 pre-dispatch 快照逐字节恢复（SHA 与截断前一致），再用原子写入重新打补丁。期间没有真实运行，也没有服务在跑。
2. **混合轮的研究叙述正文不再进入主答复**，只保留来源脚注；页面不展示模型草稿。这是为避免错误草稿当主答复做的取舍。
3. **「约 N%」只在页面显示**，由已验证的 4dp 值换算；API 和摘要不提供百分比。
4. **冻结 RT-03 断言的 unit 字面是 `ratio（×100=%）` 而值是金额**，与正确类型不一致。原 scorer 未改未跑，没有为分数放宽。
5. 零分母、部分交付等分支只有控制性验证；小样本，未跑 full48。

阻断发现：无。

## 收尾

8774 已停止（pid 23668），8772 pid 33352 未触碰，无残留进程。未自批，未推进 U3-04，未改 root 台账。
