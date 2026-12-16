# HANDOFF — 电商分析智能体（Olist → Doris）

> 最新（2026-12-16 11:18，北京时间）：原V actual8已closed并交旧r3正式FAIL/5阻断，root107指纹+76/2742/33核过、18原字节归档、prior_review_receipt已更新。原7中断及8恢复分列，71探针含缺陷确认不称功能通过。作者B actual2仍写隔离r4，31文件已齐未停写。下一步先看MC_ROOT_NEXT；B2闭合后运行freeze_m6_b3_isolated_r4.py，再prepare_m6_b3_isolated_r4_review.py，原V actual9完整独审（不可直接旧capture7）。真实IO仍无授权，M7人工延期。

> UI验证已完成（2026-12-16 11:10后，北京时间）：用户授权暂不操作后，Chrome/DSH切换、侧栏导航、菜单开关验证成功，已告知恢复操作。原独审V界面提示进程提前退出/任务已停止，公开边界现closed7，无最终review.json，不推断PASS/FAIL；旧76/2742/33再核一致。已同一V唯一派actual8仅收尾旧r3文书、预算0新测试子进程，补充见M6-B3_execution_review_interruption_recovery_addendum.json；不是r4评审。原作者B actual2继续隔离r4。备用Pro C actual1最小本机IO通过且native模型/closed1/jobdone核验，仅能力备用未替换原独审。下一步先收actual8 delivery与报告，再按新补充更新prior receipt；r4完整独审预计原V actual9。原capture_review7 helper不能直接用于actual8。root没有停止/重启DSH或改模型/配置，真实IO仍未授权。

> 本窗口当前（2026-12-16）：B2已签8 standalone。B3 r3原作者A actual7停写76冻结/18源/2742保护/33仓外均一致，原独审V=session-cc8eb927-dd3c-4f36-b519-df74dcfee266 actual7仍汇总（公开71探针已有入口未接驱动问题，模型长请求等待）。A actual8因6次工具选择偏差closed且31个r4路径全未写，2859/33再核一致，故障原文留。新同模型原生Pro B=session-97d04c99-5270-4a8a-b1b7-a1de45995953 actual1已pwsh/Python最小IO通过，native model yijing/glm-5.4/closed1+jobdone均核；root已重分配r4并唯一派B actual2实现31新路径（11 copy-only），原V独审不换。身份/前瞻串行测试预算6见author_reassignment（不追认旧偏差），旧r3源完全不动；完成后V actual8审。ROOT_TRUST_ANCHOR空，无实际DB/RF/profile/DDL/embedding授权，default/source61/KB53/index800/pin不动。人工标注延期，指南/空副本保留。先看MC_ROOT_NEXT active_tasks与reassignment，不prompt忙会话；V7closed后运行capture_m6_b3_execution_review7.py核指纹并填prior_review_receipt。

> 当前续接（2026-12-16）：按用户2026-12-16要求，M6-B1已独审/追溯补正/root签收后暂停，交接文档：[项目进度交接](E:/python/code/MultiAgent/技术文档/CommerceAgent_项目进度交接_2026-12-16.md)。开发机默认入口正式20/20仍运行；B1五个standalone工具已签（51作者测试/149独立检查/37控制SQL）。作者session-c77b0dfa-e892-458b-9dc0-ae5e717486b6 closed2，独审session-cc8eb927-dd3c-4f36-b519-df74dcfee266 closed2（业务1/指纹补正2）；无B2派发。下一窗口按用户继续指令从B2精确scope启动，后续B3评论扩容/B4六类知识/B5接线RC/M7人工独评消融引擎对照尚待完成。完整V1未最终验收，生产部署不在范围。 M7的12条空白校准样例已由独立Flash通过（33检查/26指纹），root核原生身份并签收、14份字节相同副本入仓；已向实际用户请求标签，待回复，不计人工gold/盲测/M7完成。 生产部署不在本轮范围。见[MC指针](docs/implementation/runtime/MC_ROOT_NEXT.json)、[M7人工指针](docs/implementation/runtime/M7_HUMAN_NEXT.json)。

> 当前交付目标已按用户最新指令改为[开发机可用的 V1.0.0](技术文档/CommerceAgent_V1.0.0_开发机交付与验收约定_2026-12-14.md)。生产服务器部署和生产级 DNS 韧性转入后续扩展；本机真实检索、20 项指标接入默认入口、版本组合与恢复、原 M6/M7 仍须完成。下文历史生产门禁按原范围保留，以本约定和[范围决定](docs/implementation/runtime/DEV_V1_RELEASE_SCOPE_20261214.json)为当前执行依据。当前按 MC 台账续接，不重复派发。

> 执行范围按用户确认的[原 V1.0 必做范围与精简约定](技术文档/CommerceAgent_V1.0_必做范围与精简执行约定_2026-12-13.md)推进。接续 MC-06A，实施与审批继续使用当前原生 DSH 会话。常规状态按约两至三分钟检查，已核且指纹一致的证据复用。剩余暂估 12–18 个满额五小时额度，以 15 个作规划预算。

> DV-01—DV-03 已独立签收，DV-03 修订的诊断与分类缺陷已闭合。生产视图误写曾发生，root 已独立确认九视图及订单计数恢复，原事故和失败保留。DV-04原P1绑定/双态查询、P2journal读门、P3 CLI/守卫/隔离演练工件已由同Flash补正actual16通过，root核验31指纹/224停写/645保护/11342历史绑定并签收（仅工件，非生产就绪）。原首审fail及复审重复键/旧回合文书均留原件，DNS静态ALB依赖与真实生产组合验证仍阻断激活。MC-01已由原Flash actual19完成结构复审，root核25直接指纹/34停写及原保护链并签收：12项合同、11项真实SQL基线、M19可信分类事实前置明确；原M12错误与结构缺口/拒收/pass原件均保留。MC-02已由原Flash actual20独立审批并root签收：交易3指标M03/M05/M06候选模块scalar/month、支付状态变体、版本/日历守卫通过；14相关单测、11独立真实调用，root核28指纹/30停写及保护链。正式入口仍8/20、尚未集成/激活。MC-03已由同Flash actual21首审pass、root补核要求补证后actual22补充通过，root最终签收15补充/22首审指纹、55停写及保护链：M07/M08/M09显式v2候选模块通过，累计新增候选6项。首审缺原始返回/计数错和初版月SQL错误保留，补齐完整provenance、跨月真实反例与精确旧14 SQL模板核对；M09 NULL组语义仅按当前固定DV空键0前提签收，未来版本须隔离或修SQL。最终签收见[MC-03最终采纳](docs/implementation/runtime/MC-03_final_root_adoption.json)。MC-04已由Pro actual14修复后同Flash actual24复审通过，root最终签收34指纹/86停写及原645/11342保护链：精确总秒104672839978、Decimal总天和真实NULL标记闭合，两缺陷与首审pass/root拒收原件保留。四项M12/M14/M17/M20最终计入，累计已签新增候选10项，开发机默认入口仍8/20。见[MC04最终签收](docs/implementation/runtime/MC-04_final_root_adoption.json)。MC-05同Pro actual16修订后由同Flash actual26复审pass（M18首审通过证据复用、M19方案三阻断闭合），root核38指纹/58停写、首42/35不变及原645/11342保护链并最终采纳。M18最终计入，累计已签新增候选11项，开发机默认入口8/20。M19仅方案通过，尚无事实表/DDL/DML/查询实现；原source规则提及与新rules_v2投诉信号分列，原MC01合同不改，后续须新实施绑定契约。执行基线按原始trial+独立复算：40968资格/5079识别键/5391标签对，June1428/139；计划5481为笔误，以[执行条件](docs/implementation/runtime/MC-05_root_execution_conditions.json)为准，词形漏检与重跑公开记录如实保留。当前已唯一派同Pro actual17 MC-06A新增构建器/真实只读dry-run/精确写计划，旧4源与四版catalog/全部旧测试不改，无数据库写权限；同Flash actual27审代码与具体计划后，root按实际清单授权后续本机执行。见[MC05最终采纳](docs/implementation/runtime/MC-05_final_root_adoption.json)。后续按[当前MC台账](docs/implementation/runtime/MC_ROOT_NEXT.json)续接，勿重复派发。见[当前MC台账](docs/implementation/runtime/MC_ROOT_NEXT.json)和[DV-04签收](docs/implementation/runtime/DV-04_root_adoption.json)。本轮DNS试修曾造成约90秒内部解析异常，已恢复、其它请求影响未确证；唯一代理内核重启已记录，错误版本归因已撤回。见[续接台账](docs/implementation/runtime/DV_ROOT_NEXT.json)。

> U3 当前已签收4/4（本批完成，完整V1未完成）。U3-04由同一独立Flash actual7通过，root核验37指纹/原645/历史链并签收；新版完整48例业务32/32、治理16/16，RT09真实知识口径发布已修复，四禁止事件按实际观测与阳性对照验收。历史48成绩覆盖事故已按原签名恢复，旧201绑定一致，临时保护helper已释放；全部失败/局限保留。source/runtime作者CLOSED13、评审CLOSED7，无待办同批调用。继续先读[最终签收](docs/implementation/runtime/U3-04_root_adoption.json)、[清单](docs/implementation/U3_checklist.md)、[续接](docs/implementation/runtime/U3_ROOT_NEXT.json)。后续优先Doris数据版本治理，再补剩12指标；原覆盖仍8/20。

> 最新总体盘点与下一步计划（2026-12-12，北京时间）已记录于[项目盘点文档](技术文档/CommerceAgent_项目盘点与下一阶段计划_2026-12-12.md)。下一批建议先收拢默认混合请求入口、修复 MT-04 多品类并集任务及补齐报表展示，再按依赖推进数仓版本治理、剩余指标、Marketing Funnel、知识扩展与人工金标评估。本次为盘点与规划，新实施任务待启动。



> 会话目标：基于 MultiAgent-Search 骨架 + Olist 巴西电商数据集，构建电商分析智能体。

> 架构基线（**用户明确确认的仅两条**）：**Apache Doris 为最终数仓目标；本轮 MySQL 仅作临时验证阶段**。旧会话"MySQL + NL2SQL = 最终架构"的表述作废。

> 完整技术基线：[CommerceAgent 技术方案 V1.0](技术文档/CommerceAgent_技术方案_V1.0.md)，2020 行、18 个技术章节已逐章读取；详见[技术方案同步记录](技术文档/技术方案同步记录.md)。原共享会话：<https://chatgpt.com/share/6b0f8951-f97c-83e8-9530-c9e805f65ba4>。

> 后续数据源调研结论：[调研原文](docs/research/olist_data_sources_research_2026-12-02.txt)，已原样保存；作为完整 V1.0 的数据来源与业务扩展补充。

> 当前执行：用户授权的十项资料当前版本均已实际取得并独立 pass，2017 投诉完整版本补采亦经 DS-09-review-3 通过。dsh-pro 执行，独立审批优先 dsh-flash、不可用时按用户授权由不同 dsh-pro 会话审批，root 负责分派/跟进/门禁与文档同步。详见[执行及审批清单](docs/data_sources/checklist.md)、[目录与审批汇总](docs/data_sources/catalog.json)。资料准备通过不等于 Doris/Agent 系统验收。

> 当前实施（2026-12-06，北京时间）：D01—D07 7/7、M4 6/6、M3核心知识/M5双场景Web MVP 8/8均已独立通过。最终M5-07-review-3由同一原生DSH-flash终审pass；r4业务23/24（门槛22）、负向8/8、故障8/8、错误成功0；L-12模型不可用真实失败仍计分母。Doris真实只读链路、Graph/API/持久任务/UI已在本批范围内验证；人工金标/原V1完整G5/六库全量/剩12原件指标/Funnel入仓/生产集群仍未完成。详见[实际交付与技术同步](技术文档/CommerceAgent_M3-M5_实际交付与技术同步_V1.0.md)及[本批清单](docs/implementation/M5_checklist.md)。

> 最后更新：当前生产变体cohort_v3，本地入口[http://127.0.0.1:8772/static/commerce/index.html](http://127.0.0.1:8772/static/commerce/index.html)已激活并核HTTP/资源字节；[激活记录](docs/implementation/runtime/M5_demo_cohort_v3_activation.json)。最新完整执行与审批见[报告](docs/implementation/M5-07/execution_report.json)/[审批](docs/implementation/reviews/M5-07_review.md)。历史进度文字按原时点保留，当前状态以本段、M5清单和动态台账为准。



实施中的定点修复与跨阶段派发补充已归档于[指令补充索引](docs/implementation/runtime/dispatch_supplements/index.json)。该目录是root协调记录，不是独立审批；实时门禁仍以实施清单及reviews为准。



> 下一步方案（2026-12-06，仅方案未实施）：[U1统一主Agent与多轮编排推进方案](技术文档/CommerceAgent_U1_统一主Agent与多轮编排推进方案_V1.0.md)已由原生DSH-flash同会话复审[U1-PLAN-review-2](docs/implementation/reviews/U1-PLAN_review-2.json)方案层pass，初审fail保留；root已核CLOSED2与12项当前指纹。用户随后明确“开始执行”，现已启动U1-00：不同原生DSH-pro A实施契约/探针、B起草独立案例；实施独立通过仍0/8，正式48例尚未采用、入口未切换。进度以[U1清单](docs/implementation/U1_checklist.md)与[动态台账](docs/implementation/runtime/u1_status.json)为准；当前M5已完成状态不变。下次执行先读[规划台账及5项探针补充](docs/implementation/runtime/U1_planning_artifacts.json)。

> 当前U1进度（2026-12-07，北京时间）：U1-00、U1-01已独立通过 **2/8**，最新[U1-01-review-2](docs/implementation/reviews/U1-01_review.md)经同一原生DSH-flash实际CLOSED7、实施者CLOSED4及root当前字节门禁通过。Worker真实收尾、提交失败自动持久补偿、容量2/FIFO/隔离已独立复现；两会话真实Doris分析各有完整持久报告和三库映射。独立fail及记录格式拒绝均保留，未更换审查者规避负面发现。[统计补充](docs/implementation/runtime/U1-01_statistical_scope_addendum.json)单列两个已核完成及另两个被早期探针中断的未知任务，不把最终2/2当全体成功率。[48例冻结](evaluation/unified/cases/freeze_manifest.json)与[采用记录](docs/implementation/runtime/U1_case_freeze_adoption.json)固定正常32/治理16及30/32+16/16门槛，正式48例尚未执行。现已派发U1-02：原生pro A第5回合实现Supervisor/三能力/生产ToolPolicy与共享预算，独立pro B第5回合核对实际框架API。三项本批新services模块已逐件归档后获本阶段演进授权；旧645/contract/原V1/案例不变。统一Supervisor/完整多轮/新入口尚未完成，旧8772保留。继续先读[实时续接指引](docs/implementation/runtime/U1_ROOT_NEXT.json)、[U1清单](docs/implementation/U1_checklist.md)和[动态台账](docs/implementation/runtime/u1_status.json)。

> 当前U1进度（2026-12-10，北京时间）：U1 八阶段 **8/8 全部独立通过闭环**，最终 `U1-07` 经同一原生DSH-flash实际CLOSED16 `U1-07-review-1` 正式PASS：治理16/16、错成功/数字篡改/跨会话污染/越权IO全0、正常25/32+5例用户批准外网限制豁免、`MT-09`跨重启续跑与`FL-04` child真实收尾通过、独立启动器与commerce/knowledge/research三能力实测全过、6个演进源文件及8个U1-07新增文件已入动态台账绑定；保留历次fail与豁免裁决记录，未更换审查者规避负面发现。**`U1_complete=true`、`full_project_complete=false`**（原V1全项目尚未全部完成，方案审批不等于全项目验收）。**默认推荐统一入口**：运行 `ops/unified/start_unified.ps1` 后访问 `http://127.0.0.1:8774/unified`，停止用 `ops/unified/stop_unified.ps1`，操作与回退手册见[UNIFIED_LAUNCH_AND_ROLLBACK](docs/implementation/U1-07/UNIFIED_LAUNCH_AND_ROLLBACK.md)；旧 `http://127.0.0.1:8772/static/commerce/index.html` 保留为回退基线，各历史阶段启动命令未做全面迁移、以各自原始记录为准。进度以[U1清单](docs/implementation/U1_checklist.md)与[动态台账](docs/implementation/runtime/u1_status.json)为准。

> 当前 U2 复验（2026-12-12，北京时间）。五项均已独立审批并签收。原 48 项复验正常 30/32、治理 16/16。MT-04 和 CE-03 的原失败项保留。回退服务已恢复，SQLite 文件与恢复前指纹一致。详见[实施报告](docs/implementation/U2-04/execution_report.md)、[独立审批](docs/implementation/reviews/U2-04-review-1.md)、[原评分](evaluation/unified/results/formal_20261212T131922/score_summary.json)、[U2 台账](docs/implementation/runtime/u2_status.json)。完整 V1.0 仍有剩余 12 项指标、Marketing Funnel 入 Doris、六库全量、人工金标和生产化。

## 已完成



### A. 初版真实验证（v1，真实 MySQL 实测，仍然有效的事实）



- **环境验证 5/5**：`.env` 全链路实测通过 — LLM（glm-5.3-flash 经 AxonHub 中转站 `axonhub.yijingcv.cn/v1`）、MySQL（root@127.0.0.1:3306，RAGFlow Docker 栈）、RAGFlow（`http://127.0.0.1`，知识库"电商"+助手"电商助手"）、Tavily、api/server.py import 链。

- **Olist 入库 MySQL（临时验证阶段产物，非最终架构）**：[big_data/load_olist_to_mysql.py](big_data/load_olist_to_mysql.py) 初版将 9 张源表中的 8 张导入 `deep_search` 库，精确 COUNT 对账 8/8 与 CSV 一致：customers/orders 99441、order_items 112650、payments 103886、reviews 99224、products 32951、sellers 3095、translation 71。geolocation 阶段性跳过，九张源 CSV 全部保留在 [big_data/](big_data)。

- **演示表处理**：原 demo `orders` 表改名 `demo_orders_backup`（未删除）。

- **SQL 工具链冒烟 5/5（基于初版 db_tools）**：无 LIMIT 大表查询截断 200 行 ✓ / 自带 LIMIT 不重复包装 ✓ / 2017 年三表 join Top3 品类 ✓ / 表列表 ✓ / 表预览 ✓。

- **未验证（与上条严格区分，至今未变）**：真实 LLM → PDF 端到端全链路（server 启动 + POST /api/task + 报告生成）**从未跑通过验证**。



### B. 本轮协作修正（v2，离线回归通过；**新发布路径尚未实库回归，不得记为已实测**）



- **[tools/db_tools.py](tools/db_tools.py) LIMIT 识别重写**：纯 stdlib 词法 + 括号层级识别**外层** LIMIT，修复初版可被字符串/注释/子查询绕过的问题，覆盖 CTE/UNION 等形态；仅在缺少显式外层 LIMIT 时补 200；显式外层 LIMIT（即使 >200）保留原语义——**不是所有查询统一硬上限**。

- **[big_data/load_olist_to_mysql.py](big_data/load_olist_to_mysql.py) 发布路径重构**：先对八 CSV 做结构/非空预检 → 导暂存表并精确 COUNT + JOIN 冒烟 → 全部成功后**一次 RENAME 原子发布**（适用 MySQL8/InnoDB），demo 备份在同次发布完成；已有表保留为 `_olist_backup_<batch>_<table>`；切换前失败仅清理本轮暂存表、原表不动。批次备份待后续按需管理，本轮不删除。

- **新增离线回归**：[tests/test_db_query_limit.py](tests/test_db_query_limit.py) + [tests/test_olist_loader.py](tests/test_olist_loader.py)。验证命令：`.\.venv\Scripts\python.exe -m unittest discover -s tests -v`；**15 项全部通过**（SQL 5 组、loader 10 项）；四文件 AST 语法检查与 `git diff --check` 通过；真实八 CSV 只读结构/非空预检及行数与初版报告一致。

- **回归边界（如实记录）**：新增回归**未连接真实 MySQL 或 LLM、未重跑 ETL、未启动服务**。因此初版"真实八表入库 8/8 + 冒烟 5/5"与修正版"15 项离线回归"是两份独立证据，**不能混为新路径已实测**。

- **现有集成与本轮 prompt 修改**：[agent/llm.py](agent/llm.py)、[api/server.py](api/server.py)、[tools/ragflow_tools.py](tools/ragflow_tools.py) 的既有工作区修改不归因本轮；它们与 [prompt/prompts.yml](prompt/prompts.yml) 的真实服务联调仍未完成。



### C. 完整技术方案与调研同步



- 用户已提供完整 V1.0 原件，18 个技术章节及结论已读取。新增[技术方案同步记录](技术文档/技术方案同步记录.md)，登记章节索引、设计契约、M0–M7/G0–G6、当前实现差距及后续调研扩展；原技术方案保持原样。

- 当前 D01/D02 的 G0 开发范围、D03 画像与 D04 首批语义 G1 范围均已独立通过。D04 注册9个 metric_id，映射7个已实现的第7章编码，其余13个编码明确未实现；不声称全部20项指标已完成。临时 MySQL 历史验证与本轮 Doris 实施保留独立证据。



### D. 十项数据采集执行与独立审批



- 用户最新分工：dsh-pro 负责采集、网上检索和退修，独立审批优先 dsh-flash；flash 不可用时已明确授权另一个独立 dsh-pro 会话审批继续，无需再次确认。root 分派、跟进和放行。第 02 项由 native flash `session-cb29e111-7926-459f-96d0-f8ee600fce68` 最终通过；第 01 项既有独立审批历史保留。

- 十项资料及实施前段的历史执行会话为原生 ds-pro/pro 的 `session-82c25d25-4600-4dba-af08-0bef6fad90ec`，沿用用户既有 pro 模型绑定 yijing/glm-5.3-flash；通过 dsh_session_prompt 派发单项及退修任务。原项目交接会话 `session-d2823714-8344-4ff4-8905-0c45b63cb328` 仅协调记忆，避免重复采集。

- 第 01 项真实 ZIP/两 CSV 已落盘；独立 subagent 验证官方重下载逐字节一致，8,000/842 行、380 家匹配商家、5,044 条明细及 4,512 笔订单重算一致。退修后获最终 pass，匹配率 380/842=45.1306%，原商家覆盖 380/3095=12.2779%。详见[第 01 项审批历史](docs/data_sources/reviews/01_marketing_funnel_review.md)。

- 第 02 项已获 dsh-flash 最终 pass（DS-02-review-2），99,224 条评论及上下文已核验。第 03 项经独立 pro `session-1521a1f7-f45f-4a2f-8dd8-a864c8430e24` 获最终 pass（DS-03-review-2），保留初审 fail；7 篇官方文章与修正卡片已核验。采集和审批会话不同，未改全局模型配置；当前后续项进度以清单与下方新记录为准。

- 用户已确认第 08 项先依据现有 MySQL 临时验证库与真实 SQL 结果生成 Schema、指标文档，明确标注 Doris 待实施；不以设计 DDL 冒充已建结果。



- 第 04 项已完成 DS-04-review-1/2/3 三轮独立 pro 核验与元数据收尾，最终 pass。5 份原始来源/8 篇语料/新版本地 FTS 真实且可检索；RAGFlow 原索引 8 docs/9 chunks 真实，新元数据语料待同步。查询侧曾因 embedding EOF 失败、后单次重测恢复，时点和版本均单列，不能声称全时可用或旧索引已是新版。4.072 亿 BRL 损失数字仍待证。

- 第 05 项已获独立 pro DS-05-review-2 最终 pass，保留初审 fail；两册原 PDF、10 条指标及统计期/单位/口径/出版关系/引用/目录均核验。第 06 项经 DS-06-review-1/2/3 fail 后修正，DS-06-review-4 最终 pass；14 条款卡/21 主题索引及分条历史适用真实核验，原历史和来源证据保留。两项可读 MD 头部均已同步最终 pass。

- 第 07 项经独立 pro `session-f4a379c5-ffc8-4b05-8c58-ff095fd86970` 四轮审批后 DS-07-review-4 最终 pass；2018 年官方微数据、字典、问卷、方法及发布指标页真实核验。巴西小数逗号权重解析、分母、问卷变量与发布指标编号映射、跨文件标签已闭环；JSON/MD 同步，保留三轮 fail。

- 第 08 项经独立 pro `session-2352c7a9-c289-46c5-83e8-dd8a5506e467` DS-08-review-1 pass；实库 MySQL 8.0.40/deep_search 的 8 表精确计数、DDL/字段与 7 条指标 SQL 均真实复现，备份排除、geolocation 未建、无声明 FK。注册表空字段、清单陈旧自引用 hash/重复条目和数量笔误等非阻断问题保留在审批记录；不据此声称清单全条目一致。Doris/Agent 目标语义层仍未部署。

- 第 09 项经独立 pro `session-4c69c48c-6fe2-4b15-acc1-7cb9ad0daae5` DS-09-review-3 最终 pass，保留 review-1 fail、review-2 首批 pass。turn-15 已补取后续官方完整 2017：524,499 条/38 列/全年 12 个月/零残行与无效日期，CDX 摘要、全部聚合、文档范围、隐私许可及 2018H2 未变均独立核验。旧 22,788 完整记录加 1 残片的截断件/收据保留为 excluded/forensic，不作分母。2018H2 活跃范围仍为 348,544 条；许可完整 deed unknown、无共同 Olist order_id 等边界保留。

- 第 10 项由独立 pro `session-e33fb52a-6725-4847-988d-b7f08e651911` DS-10-review-1 初审 pass；经营与物流评价案例在真实 MySQL 重跑，漏斗案例在 SQLite 对已批 CSV 重跑并以 MySQL 核对卖家存在性，三案例及独立替代计算均一致。SQL/结构化结果/中文报告与证据卡已落盘，具体非阻断报告与工程备注见审批。Reports_KB/Analysis_KB 接入及 Agent 在线生成链路仍待实施。

- 第 05–10 项已授权按预定逐项任务与固定独立审批模板顺序推进；采集会话可原生派发不同 pro 审查者，root 继续监控真实 job/result、维护交接与清单。执行状态记录为 `docs/data_sources/runtime/sequential_05_10_status.json`（非审批）；真实放行以对应 reviews JSON 的 pass 和审批回合结束为准。若同 cwd writer 原生硬门禁拒绝审查派发，采集者须结束回合，由 root 派审，不能绕过。



## 目标方案（完整 V1.0 设计基线与后续调研扩展）



- **数仓终态**：Apache Doris 分层 ODS / DWD / DIM / DWS / ADS；ETL 用 Python/Pandas/SQL。开发期1FE/1BE已部署，D05最小模型28个对象（23表+5视图）及8单小样已独立通过；全量ETL/DQ在D06实施，不宣称生产高可用能力。

- **八层目标架构**（共享方案建议）：九张 CSV 与公开资料 → ETL 及质量/发布 → Doris 分层数仓 → 指标语义层、Schema-RAG、RAGFlow、评论检索 → LangChain/LangGraph/MultiAgent 与 Text-to-SQL → RFM/Cohort/ABC、履约及差评分析 → FastAPI/WebSocket/ECharts → 评估（SQL 准确率、RAG Recall@K、任务完成率、性能）。

- **源表九类**：orders、order_items、customers、products、sellers、order_payments、order_reviews、geolocation、product_category_name_translation。geolocation 邮编不唯一，关联前须先聚合或去重；所有源文件保留。

- **粒度纪律**（共享方案建议）：客户统计/RFM 用 `customer_unique_id`；orders/order_items/payments/reviews 粒度不同，JOIN 前先聚合，防止金额和计数膨胀。

- **RAG 六类目标库**（共享方案建议）：Schema_KB、Metrics_KB、Business_KB、Analysis_KB、Reviews_KB、Reports_KB。结构化数字一律由 SQL 计算，不用九 CSV 整体向量化替代数仓；评论保留关系表+向量检索两份，以 order_id 等元数据关联；葡语→中文召回待验证。

- **业务编排**（V1.0 第 9 章）：结构化 Planner、SQL/RAG 子图、确定性 Analysis、Evidence Validator、Report；Search 为可选路径。目标为显式 StateGraph，当前 `create_deep_agent` 骨架不等于该业务图已实现。

- **指标语义**（V1.0 第 7 章）：[首批注册表](config/metrics/commerce_metrics_v1.json)与生成文档已获D04-review-5通过，旧MySQL编号与原件编码分列。M10采用policy-v2覆盖/cohort门禁，2018-08金额保留而正式环比NULL；D07可选2018-06/07样本内观察月对，不宣称企业全量。D04基线9个metric IDs覆盖7个原件编码；M4-02另增M16后当前覆盖8/20，剩余12个原件编码及默认Agent prompt完整接入尚未完成。

- **查询与证据契约**（V1.0 第 8–10 章）：稳定 review_key、评论索引映射和版本核验；SQL 候选范围约束检索；只读账户、AST/白名单、粒度/超时/并发控制及结构化结果。当前 LIMIT 修正仅是部分基础，设计的聚合默认 500/明细默认 100 尚未配置实施。

- **MVP 范围**（V1.0 第 16 章）：先月度经营、再物流差评，两条纵向链路；Schema/核心 Metrics、物流评价方法和 500–1000 条评论起步，再扩展六库及全量索引。核心报告交付为 Markdown，PDF 兼容链路另行验证，不作为新增的原方案 MVP 退出门槛。

- **能力边界**：九表支持销售、客户、履约、满意度分析；缺成本、库存、曝光点击、广告归因和明确退款记录，不能据此承诺利润、库存周转、营销 ROI、购物车漏斗或退款率。

- **补充数据原则（用户明确要求）**：先联网调研与九表有关联、符合业务故事的数据；实在无合适数据再生成合成数据。业务故事：商家招商 → 入驻商品经营 → 订单支付 → 履约 → 评价投诉 → 经营诊断。



## 建议实施顺序（V1.0 里程碑加后续调研准备任务）



1. 依据用户补充调研建立真实数据源清单（Data Source Catalog），逐项核对来源、可访问性、文件范围、关联方式、使用许可与目标归属。

2. 对通过核验的首批数据做小样下载与关联验证，优先验证 Marketing Funnel 两表及现有订单评论；实测 `mql_id`、`seller_id` 的关联覆盖率和时间一致性。

3. 补齐 M0 环境与版本基线并推进 M1：原九表 manifest、EDA、候选键/关联、字典及指标注册表；新增两表按验证结果扩展，不阻塞原九表 MVP。

4. M2 建最小 Doris 数仓与 DQ，M3 接 Schema/核心 Metrics、只读适配和 SQL Guard，先完成月度经营问答。

5. M4 用小批真实评论验证候选过滤、跨语言检索、映射和版本，完成物流差评联合链路；M5 落地显式业务图、任务/事件、受控图表和 Markdown 报告。

6. M6 按场景扩展其余知识库、RFM/商家/品类与经核验的营销漏斗；M7 完成独立评估、消融、引擎对照及交付。阶段退出条件按 V1.0 第 16.3 节 G0–G6 验收。



## 补充调研的设计范围与证据边界



- **结构化源数据扩展**：原九表加 `olist_marketing_qualified_leads_dataset.csv`、`olist_closed_deals_dataset.csv`，目标由 9 类扩展为 11 类。两张真实 CSV 已经 DS-01 独立审批，8,000 条 MQL / 842 条成交，380/842 家成交商家可匹配原 3,095 家商家（45.1306%，原商家覆盖 12.2779%）。`mql_id`、`seller_id` 的实测覆盖及时间边界见 DS-01；Doris 导入仍待实施。

- **实际资料范围**：Marketing Funnel、99,224 条原始评论及上下文、7 篇官方帮助文章、罢工专题、两册 Webshoppers、法规条款、TIC 2018 调查、现有 MySQL Schema/指标及政府投诉首批均已取得独立 pass，具体期间与使用边界见各项审批。央行支付、IBGE 人口等新增来源仍按场景核验，不能由本轮通过自动推定可用。

- **关联等级**：S 为实体键直接关联，A 为时间/地区/品类/事件关联，B 为流程/规则/分析方法，C 为通用行业背景，D 为真实资料不足时明确标记的模拟资料；采用建议以 S/A 为主、B 为辅。

- **五条候选业务故事**：物流危机与客户满意度诊断；商家获客到经营绩效；商品销售与差评分析；平台经营与行业市场对照；客户投诉与服务风险诊断。具体首个实现范围尚未逐项确认。

- **六库归属**：Schema_KB 来自实际 DDL/字段与 ETL 文档；Metrics_KB 来自项目指标定义及统计口径；Business_KB 来自官方流程与适用法规；Analysis_KB 来自分析方法；Reviews_KB 来自真实评论及订单上下文；Reports_KB 来自同期报告、事件资料及经 SQL 核验的自有分析报告。

- **证据约束**：外部事件只作背景，不预设其导致某笔订单延迟；现代帮助文档不能当作 2018 年的内部制度；外部投诉不能当作 Olist 订单工单。知识元数据需区分实体/时间/地域/品类/指标关联，保留来源、版本、适用时间、证据等级及是否合成。

- **当前状态与证据**：调研后的实际采集及审批以十项清单、catalog 和 reviews 为准；来源文件/收据/实际计算已落盘，目标 Doris 导入、六库统一发布和 Agent 服务接入仍待实施。基于真实结构生成字典、指标定义、翻译、分类与分析报告属于知识加工，不生成虚构交易或工单。



## 当前下一步



1. 本轮D01—D07已经7/7独立通过。可运行 `.\.venv\Scripts\python.exe scripts/smoke/monthly_query.py --question compare_2018_06_07 --out <自选报告路径>`，也可用 `--list` 查看12个受控问题；现有[六月/七月比较报告](docs/implementation/D07/reports/compare_2018_06_07.md)保留SQL、版本与排除说明。原默认MySQL Agent/API入口未接线，不能据此宣称全链迁移。

2. M4六步已全部独立审批通过并由root放行（6/6）：01-review-2、02-review-2、03-review-1、04-review-3、05-review-2、06-review-2。见[本轮交付汇总](docs/implementation/M4_delivery_summary.md)、[物流业务报告](docs/implementation/M4-05/m4_05_analysis_report.md)、[当前评测](docs/implementation/M4-06/m4_06_eval_report.md)。800条真实评论索引、SQL候选硬过滤、原文/ID/hash/版本关联，18/18真实SQL对照及147测试已核。20题代理辅助回归宏Recall@5=85.92%、微=85.00%(51/60)、MRR=1.00；中文宏81.33%/微80%，葡语宏90.50%/微90%，独立第二实现复算一致。非人工金标/非未见过heldout：05已用10个中文query，原件人工80%目标仍未验收。原件编码当前8/20剩12，完整Agent/API/UI尚未接线。

3. 已完成用户授权的[M3核心知识接入与M5双场景Web MVP八阶段方案](技术文档/CommerceAgent_M3-M5_DSH推进方案_V1.0.md)，独立通过8/8（最终M5-07-review-3）。当前[r4结果](docs/implementation/M5-07/formal_round4_results_and_ops.md)：业务23/24、负向8/8、故障8/8、零错误成功；单项模型不可用失败保留，输入/期望/源/前3轮结果均未改。当前[技术同步文档](技术文档/CommerceAgent_M3-M5_实际交付与技术同步_V1.0.md)、[实际入口](http://127.0.0.1:8772/static/commerce/index.html)、[运行台账](docs/implementation/runtime/m5_status.json)已更新。本批不再重复派发00..07；下一完整V1范围仍有人工金标、六库扩展、12指标及Funnel入仓等待推进，不能把MVP通过当全项目完成。

4. D06非阻断后续按[下游证据政策](docs/implementation/runtime/D06_downstream_evidence_policy.json)跟进：模拟round2不得作为FE响应，真实幂等证据run_99850d6c5a8a/txn20364/VISIBLE；后续若新ETL/视图变更须新版本审批。D07元数据默认权限/管理侧DDL校验/命令逐轮来源注记边界保留于审批记录。

5. 原协调会话session-d2823714-8344-4ff4-8905-0c45b63cb328已完成M4事实记忆同步（closed turn18，公开工具调用0；见runtime同步收据），未自动开始M5。本轮M4执行者session-da2c37a1-8b36-4e57-91d3-f82b45f0edfc已closed turn11。旧D01—D07执行者session-d51472b8-38a8-4c2d-af53-d91cbf630cad closed turn6、session-82 closed48和冷恢复失去工具的session-c84均只保留历史，不恢复并行写入。

- 再次运行MySQL导入前，v2 loader原子发布路径仍需实库回归；LLM→PDF全链路也未验证。本轮Doris受控CLI不替代这些验证。



## 待核验项



- **新增仓内字段治理项 DW-REP-SCORE-001**：M4-02独立flash已确认当前D6事实表rep_review_score存储MAX，不能作已批代表评分；M4新视图按D04排序独立重算，原MAX仅诊断。见[字段例外记录](docs/implementation/runtime/M4_warehouse_field_exceptions.json)。修正基础存储须新数仓版本；不追溯篡改既有审批或静默改activeB。



- **资料与目标集成的区别**：第01–10项当前资料已独立通过；Doris最小模型与小样已独立通过，D06全量与真实B回退已按D06-review-2独立通过G2；D07受控G3已按D07-review-3通过；M4评论小样RAG已通过；完整Agent/API仍待实施。六库统一发布、DS04新元数据语料向RAGFlow同步及完整Agent在线接入尚待实施，许可未知部分、时效与样本限制保留。

- **Marketing Funnel by Olist 数据集**：资料采集及关联验证已独立审批通过；Doris 导入仍未执行。

- **Doris 1 FE + 1 BE 部署**：D02-review-4 已独立通过；root/admin 空口令、固定单BE地址等开发环境非阻断边界保留，正式部署需另行处理。

- **V1.0 设计契约的版本级验证**：完整原件已读取；示例 DDL/SQL、接口、StateGraph、模型维度、部署参数与评估阈值仍需按实际环境逐项实施验证。

- **v2 loader 原子发布路径实库回归**：未做（15 项为离线回归）。

- **现有 LLM/RAG/API 与本轮数据库工具、prompt 的真实服务联调**：未做；`agent/llm.py`、`api/server.py`、`tools/ragflow_tools.py` 的既有工作区修改不归因于本轮。

- **`_olist_backup_<batch>_<table>` 批次备份管理**：待按需处理，本轮不删。

- **葡语评论 → 中文检索召回**：M4已通过20题代理辅助回归（中文10/葡语10）与独立复算；中文宏Recall@5=81.33%，葡语90.50%。人工金标、未见过测试集与完整自然语言意图链仍待，不把固定过滤条件的检索成绩当完整问答准确率。

- **LLM → PDF 端到端全链路**：未验证。

- **geolocation 关联口径**：D03已验证完整文件与分片等价并唯一选完整文件；zip_prefix+state规范维度候选方案及冲突统计已批，具体清洗契约与物理建模分别在D04/D05落实。

- 小项：README 端口写 8000，实际 api/server.py 是 8001；RAGFlow 知识库"电商"内的原始 CSV 尚未移出（移出属后续轮次）。



## 新踩的坑（含协作修复对应的教训）



- **初版 LIMIT 检测可被绕过**：字符串字面量/注释/子查询里的 LIMIT 会骗过简单的正则判断（v1 实现），已由 v2 词法+括号层级识别修复——防上下文撑爆的防护必须按"最外层语句"判定。

- **非原子发布风险**：逐表 DROP+CREATE 遇中断会留下半发布状态；v2 改为暂存表 + 单次 RENAME 原子切换（MySQL8/InnoDB），切换前失败仅清本轮暂存、原表不动。

- **Docker Desktop 不自启**：RAGFlow 整栈（mysql/es01/ragflow-cpu/nats/kvrocks/minio）随关机退出后不会自动回来，需手动 `docker start docker-mysql-1 docker-es01-1 docker-ragflow-cpu-1 docker-nats-1 docker-kvrocks-1 docker-minio-1`。ragflow-cpu 起初重启循环是等 es01 健康检查，MySQL 就绪即可入库。

- **DSH db_connect 隧道误判**：对本机 `127.0.0.1:3306` 默认走 SSH 隧道导致握手失败，需 `via_ssh='no'` 强制直连。

- **pandas → MySQL 类型**：全列 `dtype=str` 传参最稳，避免 numpy 标量被 mysql-connector 拒绝；空字段转 None 由 MySQL 做类型转换。

- **行数对账**：`information_schema.table_rows` 是 InnoDB 估算值（误差可达 20%），精确对账必须 `SELECT COUNT(*)`。

