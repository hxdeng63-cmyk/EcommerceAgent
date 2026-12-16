# CommerceAgent U1：统一主 Agent 与多轮编排推进方案 V1.0

日期：2026-12-06（北京时间）。性质：待实施方案，不是已完成记录。本轮只核对代码、准备方案和任务文件；尚未派发U1业务实施，U1进度0/8。沿用用户确定的Doris终态、原生DSH-pro施工/检索、独立DSH-flash审批（不可用则不同pro）分工。

## 1. 当前成果与下一步目标

M3核心知识/M5双场景Web MVP已独立通过8/8；r4经营/物流业务23/24、负向8/8、故障8/8、错误成功0，其中L-12模型不可用仍计入失败分母。这是现有M5证据，不是新U1测试。当前入口为 http://127.0.0.1:8772/static/commerce/index.html 。完整V1尚未完成，不能将本批完成扩大成全项目完成。

旧骨架是 `create_deep_agent` 主Agent+数据库、知识、网络三个子Agent，带对话checkpoint；旧 `api/server.py` 仍走 `run_deep_agent`。当前产品则为独立Commerce Graph：planner→sql→（物流需要retrieve）→analysis→validate→report，并由持久TaskStore/Worker/API/UI承载。Planner使用聊天模型，其余统计、校验、报告是确定性程序；检索仍可能调用向量/嵌入服务。当前没有通用Supervisor动态调度三能力，也没有完整多轮条件继承。施工中的DSH-pro/flash不是产品运行时业务Agent。

下一步先实施U1：一个统一主Agent，连接三个专业能力、持久任务、多轮追问和一个推荐入口；保留当前已验证的业务图。八个U1编号是施工阶段，不能说成八个产品Agent。完成后用户可在同一会话从“2018年6月经营分析”追问“只看SP州”“换成7月”，再问“这个指标怎么算”或要求有来源的背景资料。

原件同步情况：`CommerceAgent_技术方案_V1.0.md`已读取并由同步记录登记，原件保留；本轮以已交付代码和审批事实校正进度，没有重写原方案。数据采集10/10通过并不等于六知识库全量接入。

## 2. 实现方式与范围

```text
统一页面 / 兼容任务API
  → Supervisor（意图、上下文、澄清、有限调度）
      ├ commerce_analysis_agent → TaskStore/全局Dispatcher/Worker → 已验证Commerce Graph
      ├ business_knowledge_agent → 现有核心3类28条知识 + 指标/Schema注册表，只读
      └ web_research_agent → Tavily搜索/允许抓取 → 带来源与时间的背景证据
  → 结构化事实/引用校验 → 原样核心报告 + 独立背景解释 → 会话持久化
```

复用旧骨架的工厂和子Agent协议，新增可注入的统一工厂；不直接调用旧 `get_main_agent` 硬编码的工具组合。分析能力继续进入 `production_runner_v3` 与旧持久任务层，不能在主Agent工具里绕过Worker直接跑Graph，不能用模型任意SQL替代现有语义约束。主Agent负责组织与解释，已验证子图负责数字。

新增独立的有界BaseChatModel，沿用现有provider/model与秘密读取机制，不改全局配置，不复用旧600秒/多层重试实例。现有 `CommerceModel` 是JSON Planner连接器，不具备 `bind_tools`，不能直接当Supervisor模型。

新增统一API兼容旧 `/api/task` 的 `query/thread_id` 和经U1-00核对的必要WebSocket字段/语义；新增启动器和页面。最终推荐入口使用独立空闲端口；只读审查发现8773已占用，U1-00实查后将选择写入 docs/implementation/U1-00/selected_binding.json（时间、端口、占用进程、最终选择及单进程启动形态），U1-05/07按其SHA绑定，不终止占用者。旧server.py本身未迁移，旧8772保留回退；不声称所有历史启动命令已统一。PDF/上传兼容不纳入本批。

不改冻结179个旧源文件、既有8阶段审批绑定件、原V1、旧五个用户修改文件。五件为agent/llm.py、api/server.py、prompt/prompts.yml、tools/db_tools.py、tools/ragflow_tools.py；main_agent.py不在五件内，但本批也不改。新增U1文件允许按阶段演进，必须记录旧SHA→新SHA及影响并覆盖新审查；不得悄悄使旧批准失效。

## 3. 编排必须解决的具体问题

### 3.1 工具权限是自动程序规则

已装DeepAgents会附带虚拟文件/todo工具和general-purpose子Agent；仅传 `tools=[...]` 不能声称删除默认工具。主middleware不会自动继承到子Agent。主层及每个显式子Agent必须分别挂ToolPolicy，覆盖同步/异步调用。

父层 `task` 参数只允许三个指定能力名，运行前拒绝 `general-purpose` 等其他目标；子层拒绝再次分派task。这样默认GP即使仍在框架注册表中也不可达，而不是把它当可用的第四个能力。U1-00必须做真实框架探针；若无法机械拦截，则采用仓库内可控的显式编译组合，报告取舍，不能用prompt约束冒充硬限制。

如保留文件工具，仅允许StateBackend图内虚拟数据；禁止execute、真实任意文件写入、自由SQL、RAG建删管理等未授权能力。正常提问无需逐次人工批准；拒绝产生结构化状态与事件，不靠无限模型重试。

### 3.2 多轮条件、命名空间和隔离

每turn保存 `user_utterance / resolved_question / explicit_filters / inherited_filters及来源turn / pending_clarification / verified_result_refs`。把补齐后的resolved_question作为旧Graph实际question_raw传入，原话保存在父层。明确条件覆盖继承；缺失或冲突就澄清；不支持条件不能静默丢弃后报成功。

去重作用域明确为（conversation_namespace, normalize(resolved_question)）。新服务在会话创建时分配该会话独占的持久TaskStore文件，例如 output/unified/conversations/<服务端生成并校验的conversation_id>/_system/commerce_tasks.sqlite；namespace由构造期SQLite路径确定，不是给旧表虚构namespace列，整个会话生命周期和重启后不变。不得按turn换库/加nonce逃避失败或重做。
新U1去重只在同一conversation内成立：库内仍原样使用create_or_reuse的crid回放→旧列兼容→规范化问句三步及全状态复用；原M5单store的全服务去重作用域不带入U1。跨会话同题必须各自新建不同task_id，各自生成绑定自身task_id的完整报告与report_sha/result_ref，事实数字允许一致，禁止取用另一会话的任务/引用。原M5库与8772只并存回退，不迁移或借用其遗留任务行。所有任务访问先检查其conversation归属。
记录conversation_id、turn_id、parent_task_id、child_task_id、capability_call_id；这不等于本批已实现多租户认证授权。

采用按会话独立TaskStore+绑定该store的Worker，Worker惰性创建并有闲置释放，不为每turn新建实例/namespace。新Dispatcher在实际worker.submit前取得进程级共享容量2并维护同会话turn FIFO，终态/取消/中断真实收口时释放；重复复用不得重复占用许可。必须验证等待、异常、取消都不泄漏许可，实际Graph执行总并发<=2。现有Worker的max_workers=2仅每实例有效，不代替新全局容量。
统一服务启动限定单进程/单worker，启动器与验收记录进程数及全局活跃计数。未来多进程部署须先改为存储层租约，不能把进程内2冒充跨进程2。调度/运行对象不进入checkpoint。

完成turn上下文须在重启后可用于追问；queued/running任务重启标interrupted，不自动重放。有checkpoint不能当作自动恢复业务执行。

### 3.3 数字与背景分离

核心数字报告直接使用已验证子Report。主Agent可写导读与背景，不得修改数字、时间、筛选、粒度和单位；数据库失败不能用网页或模型猜数填补。FactRef绑定metric_id/filters/period/unit/value/source_field/child_task_id/report_sha，不是“答案中的数字在某结果里出现过”就算通过。

网页/KB记录标题、URL或文档ID、版本/生效时间、抓取时间及引用；现代帮助文档不能伪称2018同期规则。相关历史背景不能直接断言导致某订单差评。混合请求部分失败须显示部分失败，不报整体成功。

### 3.4 调用预算与失败

首批每turn专业分派：Commerce<=2、knowledge<=1、research<=1；框架工具调用总<=12。实际chat请求总<=12：Supervisor最多4、knowledge2、research2、每Commerce子任务2。含连接失败等真实请求尝试，在真正发起HTTP前共享扣账，关闭SDK隐藏重试，不能以“成功响应数”计预算。共享预算是每turn一个、进程内注册且跨线程安全的对象；统一层BaseChatModel与Commerce Planner两条HTTP路径必须扣同一turn账，不能只数Supervisor。实现通过现有build_v3_planner(model=...)和production_runner_v3(planner=...)注入本批新增有界Commerce模型适配：沿用draft/repair流程，单次传输前扣账，并保证connect/read上限；不改旧CommerceModel/m4_llm_client，不做全局monkeypatch。U1-00验证模型注入与传输计数接缝；证据对照统一预算、各路径真实请求尝试及失败，不能事后读取响应数冒充预扣。检索/抓取工具耗时另受同一回合截止时间限制。

connect<=5s、read<=30s，回合180s动作/等待截止；截止停止新调用并发协作取消，追踪已提交child。不能承诺远端在途请求瞬间被强停。若子任务仍非终态，用户看到“本回合已截止，已请求取消，子任务仍收尾中”及child引用，后续真实终态再更新；不得伪称已停止或全部成功。状态轮询不耗LLM，但限频、受截止约束；取消、超时、模型不可用、预算耗尽均为明确状态。

## 4. DSH分工

|角色|使用方式|负责|可交付内容|
|---|---|---|---|
|root（我）|领导与放行|范围、分派、当前字节核对、前置审批、风险裁决、交接|协调台账、当前门禁结论|
|实施A|原生DSH-pro，新会话|唯一生产代码写入者，按阶段施工和退修|新增模块、真实集成证据、执行报告|
|支持B|原生DSH-pro，不同会话|框架/网络资料查询、独立验收用例、故障清单|仅Temp支持目录；root采用后再交A接线|
|审查C|原生DSH-flash，不同会话|真实性/完整性/当前SHA核验|独立review与发现；不得代A修代码|

root+A+B+C最多四个角色并行。B仅做不冲突的只读/草稿工作；依赖执行与审批按顺序推进。C审冻结当前产物时，A停止写这些文件。A/B/用例作者不能审批自身成果。

flash仅在真实不可用（额度、服务等）时切不同pro，保存不可用记录及已有负面发现；不能因flash判fail而换审查者求pass。退修仍回原审查上下文，原fail保留。DSH120秒等待到时不是失败，更不是取消。

## 5. 八个阶段、任务与预期效果

|阶段|指挥DSH做什么|用户可见/可验证的效果|放行要求|
|---|---|---|---|
|U1-00|pro A做契约和真实工具探针；pro B独立拟48例；root采用到正式cases目录；flash C核验|契约、工具策略、端口绑定和带SHA的验收基线固定|旧基线不变，探针可行，48例及oracle在固定目录冻结|
|U1-01|A接Commerce能力桥、持久任务、全局并发与FIFO|主层能提交并取回真实报告，任务可追溯/取消/复用|真实Graph链路、去重、隔离、竞争调度通过|
|U1-02|A做Supervisor与三个专业能力、预算/自动ToolPolicy|同一个主Agent能调分析、知识解释、网络检索|三能力真成功；父子越权与GP被机械拒绝；预算有效|
|U1-03|A做条件继承、澄清、会话持久化|“只看SP”“换7月”等追问不必重述；重启后保留已完成上下文|不猜条件、不丢条件、不串会话、不自动重放|
|U1-04|A做数字和引用守卫|回答数字对应原报告，背景带来源，部分失败可见|改数/错单位/错范围/错引用均被拦截|
|U1-05|A接统一API及旧任务/必要WS兼容|统一服务完整处理提交、执行、查结果与事件|经真实主Agent/专家/任务/报告链路验证|
|U1-06|A做统一聊天页和真实进度|同页面多轮、看能力调度、图表、来源、刷新恢复|浏览器行为与真实后端事件对应|
|U1-07|A跑48例及启动交付；C终审；root封账|一个已验证推荐入口、一键启动及明确回退方法|正常>=30/32，治理16/16，硬条件全满足|

每阶段按“执行→停写并结束回合→独立审批→root核CLOSED与当前SHA→下一阶段”。未pass不能先做下一条。后续阶段合法修改本批已批新模块，需归档旧版、说明影响并审当前组合；不要求新文件永远不能改。

## 6. 我将怎样调用DSH

以下是未来实施命令，本轮没有运行它们。无需用户手工操作。任务正文已经落盘，避免在命令行塞长文本；任务包位于 `技术文档/DSH执行任务/U1/`。

### 6.1 首阶段新建实施pro

已准备可用请求 `U1-00_spawn_pro.json`，参数全文（以该JSON文件为实际调用依据）：

```json
{
  "name": "dsh_spawn_worker",
  "arguments": {
    "tier": "pro",
    "cwd": "E:\\python\\code\\MultiAgent",
    "task": ""
  },
  "task_file": "E:\\python\\code\\MultiAgent\\技术文档\\DSH执行任务\\U1\\U1-00_execute.txt",
  "timeout_ms": 180000,
  "output_fields": [
    "id",
    "sessionId",
    "tier",
    "model",
    "provider",
    "status",
    "error"
  ],
  "receipt_file": "E:\\python\\code\\MultiAgent\\docs\\implementation\\runtime\\U1-00_pro_dispatch.json"
}
```

```powershell
Set-Location -LiteralPath 'E:/python/code/MultiAgent'
node ops/dsh/call.mjs 技术文档/DSH执行任务/U1/U1-00_spawn_pro.json
```

真实返回后保存job/session/tier/provider/model/status；不会预先编造session。原有session-d2823714-8344-4ff4-8905-0c45b63cb328已完成交接，仅协调记忆，不作为新批次生产写入者。

### 6.2 以后阶段用 dsh_session_prompt 继续A

以下U1-01示例只有U1-00独立审批通过、root复核实际结束和SHA后才生成运行。Set-Content在旧PowerShell可能写BOM，因此用无BOM UTF-8写请求。

```powershell
$u1Receipt = Get-Content -LiteralPath 'docs/implementation/runtime/U1-00_pro_dispatch.json' -Raw | ConvertFrom-Json
$u1Request = @{
  name = 'dsh_session_prompt'
  arguments = @{ session = $u1Receipt.sessionId; task = ''; wait_seconds = 120; handoff = $false }
  task_file = (Resolve-Path '技术文档/DSH执行任务/U1/U1-01_execute.txt').Path
  previous_approval_record = (Resolve-Path 'docs/implementation/reviews/U1-00_review.json').Path
  timeout_ms = 150000
  output_fields = @('sessionId','delivered','done','waitedSeconds')
}
$u1RequestPath = Join-Path (Get-Location).Path 'docs/implementation/runtime/u1_requests/U1-01_execute_request.json'
[IO.File]::WriteAllText($u1RequestPath, ($u1Request | ConvertTo-Json -Depth 8), [Text.UTF8Encoding]::new($false))
node ops/dsh/call.mjs $u1RequestPath
```

U1-02至07同理，替换为当前阶段任务文件与上一阶段review。桥接脚本previous_approval_record只做基础pass检查；实际作者/审查者回合结束、身份独立、报告绑定与当前SHA门禁由root额外复核，不能仅信文件内一个pass字段。现有m5_gate.py只适配M5，不拿它伪称已经支持U1。

### 6.3 给支持B与审查C的指令

支持B任务：“你仅拥有Temp/u1_support/。核对已装框架和官方接口；独立拟路由12、多轮12、跨能力8、故障8、兼容隔离8共48例，给出oracle来源与判定绑定；不改生产代码/旧件，不审批自己。网络资料优先官方文档并记录URL/版本/时间，未知写未知；你不是唯一在仓库工作的Agent，不得撤销别人修改。”由root用原生dsh_spawn_worker tier=pro另派，会话和任务收据均真实记录。

审查C用 `U1_common_review.txt` 作为规则；派发前root再生成含实际stage/作者session/已结束turn/报告SHA/原始证据SHA/本阶段门槛/旧fail的完整任务文件。派发参数 `dsh_spawn_worker`、`tier:"flash"`、`task_file:实际生成的审查任务`，后续复审用同一session的 `dsh_session_prompt` 与 `wait_seconds:120`。审查任务请求只有真实绑定后才生成，不伪称未来文件已经存在。

flash真实不可用则另派pro；携带不可用凭据与所有负面发现。已有fail仍保留，并由同一原审查者优先复审修复。

### 6.4 等待与防止重复派发

收到delivered=true/done=false只说明已送达仍在执行。外层超时不表示已取消；先核真实job和公开turnBoundary，再决定查询或继续，不能重复提交原任务。原始spawn job done只对应该次初始回合，续接后以最新实际CLOSED为准。只读取公开状态和任务产物，不读私有分析。主路径先查真实dispatch receipt与dsh_worker_result公开状态，再结合公开turnBoundary；原job只反映原始派发，不能代替续接回合结束。watch_session.py依赖本机会话缓存，缓存刚spawn尚未落盘时FileNotFound只代表边界未知，稍后核查；不得判任务失败、批准或重复派发。

```powershell
python -X utf8 C:/Users/Administrator/AppData/Local/Temp/codex-collection-workflow/watch_session.py <实际sessionId> 0
```

预期产物：每阶段docs/implementation/U1-xx/execution_report.json，独立reviews/U1-xx_review.json/.md及每轮存档，运行原始证据；root协调记录写runtime，不能伪装成独立审批。

## 7. 最终效果及怎么证明

|场景|预期行为|证明方式|
|---|---|---|
|“分析2018年6月经营情况”|Supervisor调Commerce，返回实际Doris分析与图表|父子任务映射、真实Graph记录、原Report与页面一致|
|“只看SP州，换成7月”|继承已明确年份/意图，替换州/月；不支持组合明确说明|resolved_question及条件来源turn、实际Plan过滤、结果范围|
|“这个金额/环比怎么算”|knowledge能力按现有注册表解释口径|实际检索记录、metric_id/版本/证据引用|
|“补充当时物流背景及来源”|research给带日期来源，相关与因果区分|真实Tavily/抓取记录、可追溯URL与时间；资料不足明确说明|
|混合经营分析+背景检索|统一组织经验证报告和独立背景段|三类结果分别有来源；失败部分不伪装成功|
|缺年月/有冲突|先澄清，答复后继续同一会话|pending_clarification、前后turn/问题与任务关系|
|回合截止但child仍收尾|明确显示已截止/已请求取消及子任务引用，终态后更新|实际截止、协作取消、子任务终态及页面事件对照；统计turn时延p50/p95/max|
|重复提交/取消/网络失败/重启|同题复用，明确状态；完成上下文仍可追问|持久状态、全局调度、取消事件、真实关闭重开|
|同时开两会话|条件/报告不混用，全局最多2业务执行|实际竞争日志、活跃计数与conversation映射|

冻结48例：路由12、多轮12、跨能力证据8=正常32，至少30/32；故障生命周期8+兼容逻辑隔离8=治理16，必须16/16。每个能力至少一次真实端到端成功；混合请求和完成上下文跨重启必须真通过，不能靠总体分数掩盖某能力始终不可用。

零容忍项：错误成功、错误筛选成功、数字/引用篡改漏检、跨会话逻辑污染、越权真实IO。模型不可用等失败仍计原分母；fixture只证明对应机制，旧证据SHA复用不算本轮新SQL/模型/搜索成功。用例/oracle在调prompt前冻结，开发集分开。B仅在Temp/u1_support/写草案；root在U1-00复核后将正式48例及oracle采用落盘到evaluation/unified/cases/，冻结锚点=evaluation/unified/cases/freeze_manifest.json。manifest包含cases.json与oracle各文件SHA、每例case_id及规范化JSON的SHA（明确UTF-8/sort_keys/分隔符算法）、版本/责任方/时刻、正常32/治理16及30/32和16/16阈值、能力归属、正式/开发集分离。
至少各占一例commerce/knowledge/research真实端到端成功，以及各能力失败不得报整体成功的治理覆盖（可在既有16例中覆盖，不扩大48分母）。root采用记录docs/implementation/runtime/U1_case_freeze_adoption.json绑定manifest SHA（manifest不自指）。U1-01..07的执行报告和审查都比对采用记录、manifest与每例/文件当前SHA；正式案例/判据不因成绩修改，U1-07证明执行的就是U1-00冻结48例。上述正式冻结文件本轮尚未生成，不得伪称已冻结。
本批是Agent辅助验收，不是人工金标/独立盲测。

旧接口确实受影响才按影响扩回归；未变核心不无故重跑全部旧40。旧179和8阶段当前批准指纹每次交接仍核验。多轮跨模块需真实submit→任务→Graph→Report→持久化→返回集成证据，不能只测手写字典。

## 8. 尚未纳入本批的项目工作

原V1剩余12项指标、六库全量、Marketing Funnel入仓、人工金标/完整G5、生产Doris集群、开放式任意SQL、多租户鉴权、PDF/上传全链路仍单独安排。本批不扩大统计口径，不把800条评论索引当800条核心KB，不将28条核心知识说成六库全量。

## 9. 当前准备状态与可行性依据

当前仅方案与任务包就绪，U1实施0/8，尚未调用上述实施请求，也未切换默认入口。独立flash初审U1-PLAN-review-1提出B1去重作用域与B2用例冻结锚点两项阻断；本修订已连同N1-N7吸收，原fail保留，须同一审查会话复审，不能将此修订自称审批通过。本轮原生DSH-pro只读核验会话 `session-2c5c97b3-ef3f-4b3d-924c-96cf3929483b` 已完成第7回合；仅核代码/已装依赖、写Temp审计，没有业务LLM/SQL/网络调用。原feasibility中三处不准确建议已由addendum更正，冲突以补遗及本方案为准，未照单采纳。

依据：
- [现有M3-M5实际交付与技术同步](CommerceAgent_M3-M5_实际交付与技术同步_V1.0.md)
- [已完成M5台账](../docs/implementation/runtime/m5_status.json)
- [只读可行性审计](../Temp/u1_unified_plan_feasibility/audit/feasibility.md)
- [只读补遗：权限继承、全局并发及旧文件名单](../Temp/u1_unified_plan_feasibility/audit/addendum.md)
- [阶段任务索引](DSH执行任务/U1/stages.json)
- [首阶段待执行请求](DSH执行任务/U1/U1-00_spawn_pro.json)
- [通用独立审查规则](DSH执行任务/U1/U1_common_review.txt)

后续实施按本方案八阶段连续推进，各阶段独立审批通过才继续；不需要用户代运行命令或逐条重复确认。
