# CommerceAgent 下一阶段 DSH 执行与验收方案

版本 V1.0，编制日期 2026-12-03。范围是从已审批的数据准备成果，推进 M0 环境基线、M1 九表画像与指标契约，再建设最小 Doris 数仓和首条经营问答。当前为待实施方案；本轮只读核对接口、仓库和资源，生成下述任务及调用模板，没有派发这些实施任务或启动 Doris。

## 当前基线与本轮目标

十项当前资料均已独立通过，原技术方案 V1.0 保持原件；[当前审批汇总](../docs/data_sources/catalog.json)、[交接记录](../HANDOFF.md)、[技术同步记录](技术方案同步记录.md)为本方案输入。现有 MySQL 8表/7指标和3案例是验证种子，Doris 仍为最终分析数仓。

第一执行批次建议做到 D01—D04：补齐 G0 与 G1。D05—D06 属下一批 M2，必须在前批通过后实施；D07 属 M3 首条经营闭环。本方案给出完整依赖，不能因后续任务文件已存在就提前派发。

批次表示验收边界。若用户授权执行全方案，root在阶段pass后自动推进已授权下一项，不重复向用户要许可；若用户只授权首批，则在D04交付后结束该范围。当前请求为先出方案，因此本轮不派发任何实施任务。

当前机器只读实测：16 个逻辑处理器、31.8 GiB 物理内存，Docker 分配 8 CPU/约19.53 GiB，E盘约330.7 GiB可用。已有RAGFlow、Dify、MySQL及依赖容器运行；这些是编制时快照，D02启动前重新测量资源峰值与余量。

根目录docker-compose.yml会定义另一MySQL并映射3306，而当前RAGFlow的MySQL已占该端口。Doris采用独立Compose项目，保留现有MySQL/RAGFlow/Dify。API端口也以实际代码为准，不照抄README默认值。

## 指挥与职责

| 角色 | 真实调用入口 | 责任 |
|---|---|---|
| root 主指挥 | 当前会话 | 拆分任务、限定写入所有权、派发、读真实结果、冻结待审版本、决定退修/放行、更新交接 |
| 执行 pro | dsh_session_prompt 继续 session-82c25d25-4600-4dba-af08-0bef6fad90ec | 实施当前阶段，生成执行报告与产物，结束回合停等，不自批、不擅自开始下一项 |
| 独立审批 flash | dsh_spawn_worker，tier=flash，新会话 | 独立重算与实测，只维护本阶段审批记录 |
| 独立审批 pro | flash通道不可用时新派tier=pro | 与执行会话分离，不把执行者改名当审批者 |
| 原项目协调会话 | session-d2823714-8344-4ff4-8905-0c45b63cb328 | 阶段通过后只读同步记忆，避免两个会话同时改项目 |

pro/flash是DSH通道；底层provider/model以原生收据为准。dsh_session_prompt继承目标会话自己的模型，不能给它添加不存在的tier参数。既有flash额度失败记录不代表永远不可用；执行时最多做一次可用性判断，仍不可用立即采用用户已授权的独立pro，不反复重试或重复询问。

一个仓库同一时间只有一个执行写入角色。执行回合结束且产物冻结后才派审批；审批者只写自己的reviews，执行者保持闲置。不会为绕过同cwd写入保护设置allow_concurrent_cwd=true；真正纯只读的并行检索另行限定，但不是本方案的必要依赖。

固定循环：pro执行 → ready_for_review并结束回合 → root核对产物 → 独立审批 → fail退修并复审 / pass进入下一阶段。root不以一份“完成总结”替代文件和实测证据。

## 阶段顺序与效果

| D01 | 固定环境与执行基线 | M0 前半 | 后续结果有固定版本可追溯，发现资源或依赖问题时能定位到环境，而不是将其误判为业务逻辑问题。 |
| D02 | 部署并验证最小Doris环境 | M0 后半与 G0 | 项目拥有真实可连接、可持久化的Doris开发环境，并验证了后续导入网络与账户分工。 |
| D03 | 完成九表画像与关联核验 | M1 数据探索 | Doris建模依据真实粒度与关联，不会因地理多对多、支付/评价一对多或重复review_id放大金额和订单数。 |
| D04 | 统一指标与清洗契约 | M1 语义基线与 G1 | 后续Doris和Agent查询共享同一业务定义，避免同名指标不同分母，也避免把旧SQL的结果误当成新口径金标。 |
| D05 | 建立并实测最小Doris模型 | M2 模型 | 得到能承载经营、履约与评价查询的最小数仓结构，模型由数据约束驱动。 |
| D06 | 全量导入并执行质量门禁 | M2 ETL 与 G2 | 查询基础从临时MySQL验证转为真实Doris分层快照，数据质量和可恢复性有实际证据。 |
| D07 | 打通首条经营问答 | M3 首条纵向链路与 G3 | 用户从一个受控经营问题获得真实Doris数字、SQL及解释；后续再扩展物流与评论联合分析。 |

编号表示任务依赖，不是第几个自然日。时间以真实执行、下载和兼容性检查为准，不承诺固定完成时刻。资源不足、来源/环境不可用时如实报告阻塞，不把后续已写好的模板算作进展。

## 每一阶段交给 DSH 的具体工作


### D01 固定环境与执行基线

**我交给pro的工作。** 读取HANDOFF、技术方案同步记录、十项当前审批与原V1.0相关章节。保存当前git状态、已有修改文件hash、原九CSV及已有扩展资料版本指针；不reset/stash/提交或覆写他人修改。记录Windows/Docker可用资源、已有容器与端口、当前Python和依赖版本；磁盘核验覆盖Docker实际数据盘/卷所在文件系统、宿主磁盘和工作区，不能仅用E盘剩余空间代替容器存储预算。建立隔离可复现环境并保存无凭据的依赖锁；锁文件必须在独立环境实际安装、pip check和关键import验证后才标可复现。记录现有RAGFlow镜像实际ID/digest，不拉取nightly替换现有服务。核对上游入口后运行一个受限的小任务：使用非敏感固定输入，完成真实模型调用、原上游基本执行与Markdown产物；只import API不算任务成功。不要将PDF链路作为本项新增强制门禁。RAGFlow使用独立测试dataset做一份小文档的上传、解析、检索闭环，不改已有知识库。若安全运行上游需调整现有业务模块，先提交最小差异和失败证据，由root单独安排修正，不能顺手重写。若需要持久化DSH入口，将现有已核对的原生MCP调用方法保存到ops/dsh，保留UTF-8、真实收据和超时不重复投递行为，不设置provider/model路由。

**负责文件。** docs/implementation/D01/、requirements-commerce.lock.txt、独立.venv-commerce环境、scripts/smoke/upstream_smoke.py；确有需要时新增ops/dsh/入口。不覆盖原.venv、.env或现有业务代码。

**交付物。** environment_report.json、baseline.md、input_sources.json、依赖锁、上游最小任务日志与Markdown、RAGFlow测试检索ID/版本与结果。

**独立审批怎么验。** 环境清单能复核；独立环境依赖无未解释冲突；上游小任务真实完成；RAGFlow能检索测试文档；已批源文件与既有修改未被改写。此时尚未宣告G0通过，Doris存储在D02验证。

**通过后的效果。** 后续结果有固定版本可追溯，发现资源或依赖问题时能定位到环境，而不是将其误判为业务逻辑问题。

完整任务：[执行指令](DSH执行任务/D01_execute.txt) · [审批指令](DSH执行任务/D01_review.txt)。本阶段完成后执行会话结束当前回合，root才派审。

### D02 部署并验证最小Doris环境

**我交给pro的工作。** 依据D01的实测资源与Doris官方文档选择可运行稳定版本，记录官方来源、具体tag、镜像digest和FE/BE节点数，禁止latest。准备独立commerce-doris Compose项目和持久化卷，目标1 FE+1 BE开发环境，不声称多BE分布式加速或高可用。先验证配置和端口，再只启动自己的服务，不停止现有RAGFlow/Dify/MySQL。只绑定必要localhost端口；容器内部端口按固定版本核对。真实执行SELECT VERSION、SHOW FRONTENDS、SHOW BACKENDS。建立ETL与应用只读账户，真实凭据只存忽略的本机配置，示例为空值，不出现在命令、日志或文档。建专用验收表导入少量自制非业务样本，再从应用侧和ETL侧验证查询与导入。必须验证FE到BE的Stream Load网络可达性；Windows主机不能到达重定向的内部BE地址时，使用同网络ETL runner或经实测的localhost BE映射，不盲目转发凭据。只读权限在commerce_dw内专用验收探针表验证，并核对真实GRANT，不能用无关库拒绝写入来冒充业务库只读。重启自有Doris服务后确认验收数据仍在。记录稳态/导入时资源与OOM情况，资源不足如实阻塞，不降低检查或改动他人服务。

**负责文件。** deploy/doris/、config/doris.example.yaml、scripts/smoke/doris_smoke.py、docs/implementation/D02/；不改根目录docker-compose.yml和RAGFlow/Dify的Compose。

**交付物。** 独立Compose、.env.example、版本及镜像锁、脱敏环境说明、FE/BE健康结果、导入响应、只读拒写证据、持久化复查。

**独立审批怎么验。** 1 FE/1 BE实际存活；SQL和小批导入可复现；专用探针写入被只读账户拒绝；重启后数据保留；既有服务未受破坏；D01仍成立才通过G0。

**通过后的效果。** 项目拥有真实可连接、可持久化的Doris开发环境，并验证了后续导入网络与账户分工。

完整任务：[执行指令](DSH执行任务/D02_execute.txt) · [审批指令](DSH执行任务/D02_review.txt)。本阶段完成后执行会话结束当前回合，root才派审。

### D03 完成九表画像与关联核验

**我交给pro的工作。** 对原九类Olist CSV逐一做流式或受控内存的真实画像，记录官方来源/当前来源指针、bytes、SHA256、编码、字段、逻辑行数、缺失、重复、候选键、日期/金额异常。评论含嵌入换行，禁止用物理行数代替记录数。geolocation同时有完整CSV和五个分片：先验证内容关系，选择唯一规范输入集合，清单明确另一个集合excluded，禁止完整文件加分片重复导入。邮编保持字符串及前导零，测量邮编/州/城市/坐标冲突；给出按zip_prefix+state的规范维度候选方案（坐标去重后稳健中心、城市选择确定规则、未知与冲突保留），不可将原多对多地理表直接连事实表。测量customers到customer_unique_id、orders到items/payments/reviews、品类翻译的真实关联基数与孤儿记录。复用DS02稳定review_key和源行映射，不假定review_id唯一。按状态和日期字段给出观察期、尾部稀疏/截尾与月份覆盖；仅看MAX日期不能证明整月业务完整，不将公开样本视作企业全量。扩展营销两表只登记已批覆盖，不改变九表MVP范围。

**负责文件。** etl/profile_sources.py、data/manifests/、docs/implementation/D03/、docs/data_dictionary/；全部源文件只读，不改十项已批资料。

**交付物。** 九表manifest、EDA.md及结构化统计、ER图、键/孤儿/冲突清单、geolocation输入与聚合决策、月份覆盖报告。

**独立审批怎么验。** 九类规范输入各有完整可复核记录；完整geo和分片没有重复选入；核心关联与源行数可独立复算；每种异常都有保留/隔离/解释路径。

**通过后的效果。** Doris建模依据真实粒度与关联，不会因地理多对多、支付/评价一对多或重复review_id放大金额和订单数。

完整任务：[执行指令](DSH执行任务/D03_execute.txt) · [审批指令](DSH执行任务/D03_review.txt)。本阶段完成后执行会话结束当前回合，root才派审。

### D04 统一指标与清洗契约

**我交给pro的工作。** 以V1.0第7章业务定义为目标，建立commerce_metrics_v1命名空间的指标注册表与生成文档。DS08旧编号并不等同V1.0：旧M01_delivered_orders是交付订单数，而V1.0 M01是商品销售额；保留legacy_mysql_validation_v0并写显式业务映射，禁止仅按编号对齐或覆盖旧快照。至少覆盖商品金额、有效订单量、客单价、月度金额及可比环比、配送超时、代表订单评分与全记录评分的粒度区别。记录source_tables实际依赖而非null、日期字段、状态、has_items、自然日规则、单位/精度、分子分母、未知类别、缺失及排除规则、可加性、观察月份与data_version。代表评分采用完整确定性排序，核对DS08的review_id并列规则与V1.0/source review_key规则差异，给受影响订单/指标差异，不静默替换。用实际MySQL只读SQL和源文件独立计算建立参照结果；同定义才要求一致，过滤或排序改动则保存差异和理由。修复旧基线source_tables空字段、自引用/重复清单等问题应体现在新版本，旧已批文件留作历史。不得编造成本/库存/曝光/退款指标。

**负责文件。** config/metrics/、services/metrics_registry.py、warehouse/sql/reference_mysql/、tests/metrics/、docs/implementation/D04/、knowledge/generated/；不覆写DS08旧基线。

**交付物。** 版本化指标注册表、旧新编号/口径映射、清洗契约、MySQL只读参照SQL/真实结果、差异报告、自动生成指标文档。

**独立审批怎么验。** 核心指标每项都有可执行定义及真实结果；数量和金额对账成立；口径变化有定量说明；完整月份与评价排序无隐式假设；结合D03粒度/字典确定后通过G1。

**通过后的效果。** 后续Doris和Agent查询共享同一业务定义，避免同名指标不同分母，也避免把旧SQL的结果误当成新口径金标。

完整任务：[执行指令](DSH执行任务/D04_execute.txt) · [审批指令](DSH执行任务/D04_review.txt)。本阶段完成后执行会话结束当前回合，root才派审。

### D05 建立并实测最小Doris模型

**我交给pro的工作。** 依据D03画像和D04契约，完成并在锁定Doris版本实际执行DDL。逻辑库commerce_dw，按原V1.0分层，先支持两条主线：9张ODS；订单/明细/支付/评价4类事实；物流视图；必要日期/品类/商品/客户/商家/地理维度；订单品类和商家桥表；首批销售月汇总、物流月汇总及对应ADS视图。DWS先满足首批业务，不一次建设全部七类主题或RFM。区分物理快照表与稳定逻辑视图，选择明确版本化staging/发布方案并写ADR。依据实际粒度选Duplicate/Unique Key等，Key列/副本/分桶规则必须以锁定版本实测；开发单BE副本配置为1，不将此作为生产配置。源staging先查重复/冲突，不能靠Unique Key合并后零重复掩盖问题。订单预聚合items/payments/reviews，缺失保留NULL及质量标志；地理维度先规范后关联，评价使用review_key；客户永久地址和商家SCD历史不虚构。小批合法样本实际插入查询，核对事实与桥表行数及金额，不全量导入。

**负责文件。** warehouse/ddl/、warehouse/sql/doris/、docs/implementation/D05/；仅对D02建立的Doris目标及本项staging命名空间操作。

**交付物。** DDL及执行记录、ER/粒度文档、版本发布ADR、模型字典、小样实测SQL/结果、Doris实际表结构。

**独立审批怎么验。** DDL在固定版本执行成功；粒度与D04一致；小样关联无扇出；原始重复不被表模型静默吞掉；实际表与文档一致。

**通过后的效果。** 得到能承载经营、履约与评价查询的最小数仓结构，模型由数据约束驱动。

完整任务：[执行指令](DSH执行任务/D05_execute.txt) · [审批指令](DSH执行任务/D05_review.txt)。本阶段完成后执行会话结束当前回合，root才派审。

### D06 全量导入并执行质量门禁

**我交给pro的工作。** 实现Python/SQL ETL：受控转换到合法CSV或JSONL，保留source_file/source_row_no/batch_id，评论嵌入换行及NULL/空串必须真实验证。按稳定batch+file_hash+chunk_index生成导入label，保存Stream Load返回JSON，核对Status/加载/过滤/拒绝行及错误位置，HTTP200不等于业务成功。Publish Timeout或Label Already Exists先查询原事务/任务状态，禁止换随机label盲目重导；批次manifest承担长期幂等。ODS保留源粒度，DWD/DIM/桥表/DWS依次转换并执行DQ01-07与DQ10：原行数守恒、staging/事实键、孤儿解释、金额到分守恒、DWS对账、日期异常排除、支付差异分布、同快照重跑不变。DQ08评论索引和完整跨系统DQ09在后续索引阶段执行，本项不能标全部十项DQ通过。按D04已批准口径将Doris结果与MySQL/源参照逐项比较；计数零差异、商品金额到分一致，均值比率按注册精度。版本间差异只能按先批准契约解释。验证故障中断、同批重跑和恢复；全部通过后才在维护窗口发布active_data_version和白名单视图。跨表/知识库发布不宣称天然原子事务，失败保留旧活跃版本并验证回退；初次发布失败不开放入口。不改原MySQL、不删原文件或旧验证库。

**负责文件。** etl/、warehouse/dq/、data/warehouse_runs/、docs/implementation/D06/；只读规范源和MySQL参照，仅写自有Doris staging/版本表。

**交付物。** 真实批次manifest、导入响应、分层行数/金额、DQ结果、MySQL/Doris对账、故障恢复与幂等实测、发布/回退记录。

**独立审批怎么验。** 9张ODS源记录可解释，关键事实/汇总与金额守恒；无未处理键冲突；重跑不增量叠加；恢复/回退成功；G2通过前不连接SQL Agent。

**通过后的效果。** 查询基础从临时MySQL验证转为真实Doris分层快照，数据质量和可恢复性有实际证据。

完整任务：[执行指令](DSH执行任务/D06_execute.txt) · [审批指令](DSH执行任务/D06_review.txt)。本阶段完成后执行会话结束当前回合，root才派审。

### D07 打通首条经营问答

**我交给pro的工作。** 仅在G2通过后接入应用只读Doris账户与批准的ADS/DWS视图。优先实现受控月度经营意图到指标模板的查询，固定并实测SQL解析器版本，递归检查CTE/子查询/UNION等，拒绝多语句、写操作、系统/非白名单对象，LIMIT不充当完整只读保护。真实GRANT和同库专用探针共同核验只读权限。由实际DDL和指标注册表生成首批Schema/Metrics文档，小规模接入并记录数据版本，不全量重建六库。构建至少10个受控经营金标，覆盖零分母、不完整月份、缺失/未知类别和连接放大等实际边界；本集合100%通过才放行，不冒称原方案整体自然语言SQL准确率目标达成。示例问题为比较两个经D04判定可比较观察月的商品金额、环比和品类贡献，结果必须含SQL、数据版本、指标版本、排除说明和Markdown证据。通过CLI或薄服务入口真实执行，记录是否调用模型及实际调用链，固定模板演示与自然语言理解测试分列。报告不能只复制旧案例。先不重构完整前端/任务系统，不开放任意自然语言SQL；物流差评和500-1000条评论硬过滤作为后续M4，不在本项冒称通过。

**负责文件。** services/doris_client.py、services/sql_guard.py、services/monthly_analysis.py、scripts/smoke/monthly_query.py、knowledge/generated/、tests/sql_guard/、tests/monthly_analysis/、docs/implementation/D07/；确需修改现有数据库Agent接线时只做最小增量并保留既有修改。

**交付物。** 只读适配器/SQL Guard、模板与金标、真实经营问答执行记录、Markdown报告、Schema/Metrics版本映射。

**独立审批怎么验。** 受控经营金标全过；安全边界场景真实被拒；指标与D04/D06一致；SQL/报告/文档同版本可追溯；G3范围内经营闭环真实可运行。

**通过后的效果。** 用户从一个受控经营问题获得真实Doris数字、SQL及解释；后续再扩展物流与评论联合分析。

完整任务：[执行指令](DSH执行任务/D07_execute.txt) · [审批指令](DSH执行任务/D07_review.txt)。本阶段完成后执行会话结束当前回合，root才派审。


## 实际 DSH 调用命令

以下工具名和参数已按当前本机原生MCP接口核对。命令展示的是实施时的派发方法，当前未调用实施任务。

### 读取调度状态

先读配置和锁，不改模型绑定：

~~~text
dsh_worker_config({})
dsh_worker_status({})
~~~

若同cwd已有写入作业，先辨明真实持有者和会话是否仍活动，不直接覆盖、重复派发或调高并发绕过。

### 派发第一阶段到既有执行会话

工具为dsh_session_prompt，等价参数如下：

~~~json
{
  "session": "session-82c25d25-4600-4dba-af08-0bef6fad90ec",
  "task": "实施D01固定环境与执行基线。工作目录E:/python/code/MultiAgent。完整指令见E:/python/code/MultiAgent/技术文档/DSH执行任务/D01_execute.txt，请先完整读取。只做D01规定工作，保留现有源文件和他人修改，生成docs/implementation/D01/execution_report.json及.md，标ready_for_review后结束本轮。不部署Doris、不自批、不开始D02。",
  "wait_seconds": 120,
  "handoff": false
}
~~~

handoff=false是因为全局HANDOFF由root在真实审批后统一维护。后续D02—D07同样读取对应完整任务文件，并先核对上一阶段当前版本的审批pass。

这里wait_seconds=120只是在调用侧等回执；done=false或已投递都不是任务完成。超时可能已投递，先查真实会话/文件，不能为了得到响应重发同一任务。

### 派发独立审批

执行会话结束后，root读取对应Dxx_review.txt完整文本作为task；以D01为例：

~~~json
{
  "tier": "flash",
  "cwd": "E:/python/code/MultiAgent",
  "task": "你是D01独立审批者，未参与执行。完整要求见E:/python/code/MultiAgent/技术文档/DSH执行任务/D01_review.txt。仅审核docs/implementation/D01的真实执行产物，独立验证环境/上游任务/RAGFlow检索，保留他人修改，只写docs/implementation/reviews/D01_review.json及.md，记录实际身份/文件hash/检查与阻断项。不能自行修执行产物后通过，不能开始D02。"
}
~~~

上面是dsh_spawn_worker的参数。flash通道发生额度/模型不可用等调度故障时，使用同样完整任务，改为tier=pro派发另一独立worker。正常发现数据/代码不合格的fail须先修问题，不能借切换通道跳过发现。

必须保存实际返回的id/sessionId/tier/provider/model及错误。任务包提供flash/pro分别的原生收据路径，不能手填伪造job或用执行者会话冒充审批者。

### 获取作业结果

新spawn必须获取最终结果：

~~~text
dsh_worker_result({"job_id":"<实际返回的job id>","wait_seconds":30})
~~~

返回running就继续跟踪，每轮至多30秒；获取到done仍需核对审批JSON、产物版本和阻断项。job启动响应只证明作业已接收。

若fail，root把blocking_findings原文、定位和实测证据交回执行pro：

~~~text
dsh_session_prompt({
  "session": "session-82c25d25-4600-4dba-af08-0bef6fad90ec",
  "task": "仅修Dxx-review-N列出的阻断项，保留已通过结果和历史；保存差异及新版本，结束本轮停等独立复审，不改reviews，不启动下一项。",
  "wait_seconds": 120,
  "handoff": false
})
~~~

修正后用dsh_session_prompt继续实际审批会话，要求产生Dxx-review-(N+1)，同步JSON/MD并保留旧记录。恢复会话不一定产生新job；旧job的done不能证明新复审结束。应同时看新回合done/会话已结束、最新review_id、pass与当前文件hash。

### 本机 PowerShell 调用入口

[请求模板目录](DSH执行任务/requests)已实际生成，每阶段有execute、flash_review、pro_review三个JSON。外层name/task_file/previous_approval_record/receipt_file是现有本机调用适配脚本的字段，不是原生DSH工具参数。执行请求由task_file读取全文；审批请求已在task中内嵌完整指令及本通道的唯一收据路径，再调用MCP。

~~~powershell
$dshBridge = 'C:\Users\Administrator\AppData\Local\Temp\codex-collection-workflow\call.mjs'
node $dshBridge 'E:\python\code\MultiAgent\技术文档\DSH执行任务\requests\D01_execute.json'
~~~

D01完成、执行回合结束并创建runtime输出目录后再派审：

~~~powershell
New-Item -ItemType Directory -Force -Path 'E:\python\code\MultiAgent\docs\implementation\runtime' | Out-Null
node $dshBridge 'E:\python\code\MultiAgent\技术文档\DSH执行任务\requests\D01_flash_review.json'
~~~

仅在flash通道不可用的回退场景：

~~~powershell
node $dshBridge 'E:\python\code\MultiAgent\技术文档\DSH执行任务\requests\D01_pro_review.json'
~~~

这一适配入口是前轮已使用并在本轮核对存在的临时文件，不是永久部署依赖。D01需要时将审查后的入口保存在ops/dsh并配置真实SDK位置；入口不存在时不盲目运行模板。原生DSH工具直接可用时优先原生调用。D02及以后execute模板带上一阶段审批文件门禁；它只检查顶层pass，root还必须核对版本/回合，防止旧pass错误放行。

## 预期项目命令与成功证据

下列路径是实施阶段将创建的接口，不是当前仓库已实现的脚本；先完成相应阶段产物，再运行它们。最终参数以阶段CLI的help与实际记录为准，不把示例直接记成已执行。

| 阶段 | 拟建立的命令接口 | 真实成功证据 |
|---|---|---|
| D01 | 独立环境python -m pip check；scripts/smoke/upstream_smoke.py | 依赖报告、真实小任务输出、独立RAGFlow测试检索 |
| D02 | docker compose -p commerce-doris -f deploy/doris/compose.yml config / up -d；scripts/smoke/doris_smoke.py | FE/BE存活、版本、导入响应、查询、拒写和持久化 |
| D03 | python -m etl.profile_sources --source-list ... --output ... | 九表manifest、逻辑记录数和关联/冲突证据 |
| D04 | 指标注册表校验与MySQL只读参照查询 | 每指标定义、实际SQL结果、旧新口径差异 |
| D05 | 固定版本DDL执行与小样查询 | Doris实际DDL/列/键/粒度及小样对账 |
| D06 | python -m etl.run --batch-id ...；质量/重跑/回退检查 | ODS到DWS守恒、幂等、故障恢复和发布记录 |
| D07 | python scripts/smoke/monthly_query.py --question ... | 受控问题的真实Doris SQL、数字、版本及Markdown报告 |

Doris官方快速启动支持指定版本，并给出FE/BE状态查询；正式采用的镜像与配置在D02锁定，而非直接拉latest。[官方部署入口](https://doris.apache.org/docs/4.x/getting-started/quick-start/)。

Stream Load通过HTTP导入，需要处理FE到BE的路由并读取业务结果；单批原子性不等于项目跨表/跨知识库发布原子性。[官方Stream Load说明](https://doris.apache.org/docs/4.x/data-operate/import/import-way/stream-load-manual/)。

## 必须先解决的口径和数据问题

- geolocation完整CSV和分片不能累计入仓；原始邮编多对多必须先规范化。
- DS08编号和V1.0编号不等义；新注册表需要命名空间与显式映射，不能凭编号对账。
- 代表评分的并列排序需要固定；口径改动先报告影响，不将旧结果强行做成新结果。
- 缺日期、负时长、无明细、未知品类必须有计入/排除规则；价格与支付额不能强制当作同一指标。
- 月份观察范围与完整性要有依据；公开样本的增长不代表整个Olist企业或巴西市场。
- 十项资料中的格式/元数据备注不是隐去的“零缺陷”；新实现修正时保留旧版和审批历史。
- Marketing Funnel只有380家可关联原商家；外部投诉无共同order_id，二者都不能自动承担订单级因果归因。
- M0/M2只读、DQ与版本要求分别验收；暂未建设的评论索引DQ项明确延后，不把未执行项标pass。

## root 每阶段给用户的回报

| 字段 | 内容 |
|---|---|
| 当前阶段 | Dxx、对应M/G、执行会话与审批会话 |
| 实际动作 | 哪些命令真实运行、哪些文件或自有服务发生变化 |
| 实际结果 | 行数、指标、节点状态、金标通过数及证据路径 |
| 审批结论 | 最新review_id、pass/fail/blocked、阻断与非阻断备注 |
| 版本保护 | 本轮文件hash、数据/指标/模型版本、原已批资料是否未变 |
| 下一步 | 放行下一项或按具体发现退修；不能用计划替代实测 |

每阶段审批记录绑定文件版本。root只汇总与放行，不代替独立真实性审查；阶段未通过时不把相应G门禁写为已完成。

## 如何判断方案带来的效果

D01—D04通过后，得到可复现环境、可用Doris开发集群、九表真实画像、明确指标契约，后续建表和对账有统一依据。D05—D06通过后，Doris中实际存在经过DQ的分层快照，同批重跑不重复、发布能回退。D07通过后，用户可以对受控月度经营问题获得真实Doris结果与SQL证据。

性能收益先不预填百分比。后续在同数据版本、同业务口径下记录查询耗时、P50/P95、资源与结果一致性；单BE开发规模下Doris可能没有速度优势，也应保留真实结果。

D07后的路线：M4先用500—1000条真实评论核验SQL候选过滤、葡语检索、review_key映射和版本；检索组件只支持文档级过滤时不得声称已做片段级硬过滤。之后M5实现显式编排、任务事件和前端证据，再按M6/M7扩展与评估。D01—D04通过并不等同于完整Agent系统上线。
