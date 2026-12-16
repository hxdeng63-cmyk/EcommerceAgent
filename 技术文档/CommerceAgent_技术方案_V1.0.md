# CommerceAgent 技术设计与实施方案

> 基于 Apache Doris MPP 数据仓库、RAGFlow 与 LangGraph 多智能体协作的电商经营分析与辅助决策系统

| 文档属性 | 内容 |
|---|---|
| 版本 | V1.0（技术设计稿） |
| 编制日期 | 2026-12-01 |
| 项目类型 | 开源项目二次开发 / 数据科学与大数据技术实践 / 求职作品集 |
| 基础项目 | [JinYcY/MultiAgent](https://github.com/JinYcY/MultiAgent) |
| 数据来源 | [Olist Brazilian E-Commerce Public Dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) |
| 核心技术 | Apache Doris、Python、SQL、RAGFlow、LangChain、LangGraph、FastAPI、WebSocket、ECharts |
| 实施策略 | 先完成可验证的纵向业务闭环，再扩展主题与性能实验 |
| 文档状态 | 拟实施，非已运行系统；SQL、接口及阈值需结合实际版本和数据验证 |

**阅读说明**：文档内 Mermaid 图可在支持 Mermaid 的 Markdown 编辑器（如 GitHub、配置相应插件的 VS Code）中渲染；不支持时仍可查看图的源代码。表结构和接口属于设计契约，示例代码不是已经测试通过的完整工程。本文默认采用中文交互、巴西雷亚尔（BRL）金额、历史数据快照以及本地单机开发环境。未获得用户实际 CSV、机器配置和已安装依赖版本，因此数据统计为公开版本参考，版本与部署参数须在项目初始化阶段确认。

## 目录

1. 项目定位与建设目标
2. 业务需求与边界
3. 技术选型与整体架构
4. 原始数据、ER 关系与数据治理
5. Doris 数仓建模与物理设计
6. ETL、质量校验与数据发布
7. 指标体系与语义层
8. RAGFlow 知识库设计
9. MultiAgent 二次开发与 LangGraph 工作流
10. Text-to-SQL 与 SQL-RAG 联合查询
11. 业务分析工具与案例
12. API、WebSocket 与前端设计
13. 工程结构、环境与部署
14. 安全、可靠性与可观测性
15. 评估、测试及对比实验
16. 实施里程碑与验收
17. 简历、演示及面试准备
18. 风险与参考资料

---

## 1. 项目定位与建设目标

### 1.1 背景与痛点

传统 BI 系统要求用户理解指标、筛选条件与看板位置；临时分析需要分析师编写 SQL、核对口径、整理报告。单纯的知识库助手擅长解释概念，却不能可靠统计真实交易数据；简单 Text-to-SQL 又容易忽略多表关联粒度、业务定义及文本反馈。CommerceAgent 拟将结构化数据分析与非结构化知识检索整合为有证据、可复核的经营分析服务。

| 痛点 | 设计措施 | 可验证结果 |
|---|---|---|
| 用户不熟悉 SQL | 自然语言意图识别、Schema-RAG、受控查询 | 与人工标准 SQL 的结果一致率 |
| 指标统计口径不一致 | 指标注册表、版本化 SQL 视图及分母定义 | 同一指标跨入口结果一致 |
| 多表 JOIN 放大金额 | 事实粒度、先聚合后关联、基数检查 | 金额守恒与防重复测试 |
| 评价原文难以归纳 | 葡萄牙语评论检索、主题标注、引用证据 | Recall@K、主题分类 F1、引用有效率 |
| 复杂问题需要多种信息 | LangGraph 条件路由、SQL/RAG 工具协作 | 综合任务完成率 |
| 输出难以复核 | 展示 SQL、指标定义、数据版本、评论引用 | 数字与证据可追溯率 |

### 1.2 产品定位

面向平台运营人员、商品运营人员、商家管理人员、物流分析人员与数据分析师的历史经营分析平台；不是电商交易系统、自动下单系统、实时监控生产系统或投资预测系统。输出以数据报告和辅助决策为主，不能代表 Olist 官方经营建议。

### 1.3 建设目标与优先级

| 优先级 | 目标 | 完成条件 |
|---|---|---|
| P0 | 原始数据入仓、ETL 与经营指标 | 数据核对通过，销售/订单/物流指标可复现 |
| P0 | SQL Agent 与知识检索 | 支持受控 SQL、Schema 与指标检索、证据引用 |
| P0 | 真实业务闭环 | 经营趋势问答与物流差评联合分析两条链路跑通 |
| P0 | 可展示应用 | Web 问答、图表、执行事件、Markdown 报告 |
| P1 | 客户分群、品类及商家分析 | 实现至少三种确定性分析工具 |
| P1 | 自适应检索与评估 | 有边界的重试、独立测试集与对照实验 |
| P2 | 多 BE 部署、物化视图优化 | 有跨节点查询证据与可复现性能报告 |
| P2 | 调度、增量模拟、行业搜索 | 与真实历史数据明确隔离，可按需关闭 |

### 1.4 用户角色

| 角色 | 权限范围 | 典型需求 |
|---|---|---|
| 运营人员 | 业务分析视图、知识问答 | 查看月度销售与品类表现 |
| 物流分析人员 | 履约、区域、评价数据 | 查找配送超时与差评关联 |
| 数据分析师 | 受控明细视图、SQL 与报告证据 | 验证指标、进行分群与分析 |
| 管理员 | 数据导入、知识库发布、任务审计 | 管理数据版本与知识版本 |

本地 MVP 可先使用单用户角色，但后端接口应保留身份/归属字段，不能将猜测不到的 thread_id 当成授权机制。

## 2. 业务需求与边界

### 2.1 功能矩阵

| 编号 | 业务模块 | 典型问题 | 主要数据 | 输出 |
|---|---|---|---|---|
| F01 | 经营总览 | 某月销售额、订单量、客单价如何？ | 订单、明细 | KPI、趋势图 |
| F02 | 经营诊断 | 销售额下降主要来自哪些品类？ | 订单、明细、商品 | 贡献拆解、候选原因 |
| F03 | 商品分析 | 热销品类、商品销售集中度如何？ | 商品、明细 | 排名、ABC 分析 |
| F04 | 客户分析 | 哪些客户价值较高？复购表现如何？ | 客户、订单 | RFM、Cohort |
| F05 | 物流分析 | 哪些州配送延迟率较高？ | 订单、地区 | 分组对比、履约风险 |
| F06 | 评价分析 | 家居类差评主要反映什么问题？ | 评价、品类、订单 | 主题统计与原文证据 |
| F07 | 商家分析 | 高销售贡献商家的关联订单满意度如何？ | 商家、明细、评价 | 排名、风险提示 |
| F08 | 支付分析 | 信用卡分期和其他支付方式占比？ | 支付、订单 | 支付金额/订单占比 |
| F09 | 业务知识问答 | 客单价与支付金额有何区别？ | 指标与业务知识库 | 引用式回答 |
| F10 | 报告生成 | 生成月度经营复盘报告 | SQL、RAG 及分析工具 | Markdown、图表规格 |
| F11 | 外部行业检索 | 巴西电商近期发展如何？ | 外部公开来源 | 独立的时点化行业摘要 |

### 2.2 数据能力边界

| 可以实现 | 不可直接实现（缺失数据） |
|---|---|
| 商品交易金额、支付记录金额 | 毛利、净利润、平台分成、真实退款率 |
| 订单数、商品明细数 | 曝光、点击、转化漏斗、广告 ROI |
| 观察期复购与 RFM | 完整客户生命周期价值、真实流失率 |
| 订单级物流时长、日期超时 | 包裹级全程轨迹、各商家真实签收责任 |
| 订单评分及评论主题 | 商品/SKU 级确切责任归因 |
| 邮编中心点距离估算 | 真实运输线路及精准地址 |
| 历史销售变化解释 | 2026 年实时销售或基于现今新闻解释 2018 年业绩 |

当请求不受支持时，系统应说明缺失字段及可提供的替代指标，而不是生成假数据。若后来添加库存、成本、营销模拟表，需单独命名为 `sim_*`，在接口及图表明确 `is_simulated=true`，不进入默认真实经营指标。

### 2.3 核心验收场景

| 场景 | 输入 | 必须执行 | 拒绝或降级条件 |
|---|---|---|---|
| A | 2018 年 7 月商品销售额环比变化及品类贡献 | 指标匹配→SQL→核对总额→图表 | 不完整月份、上月为零时标注 |
| B | 家居品类延迟订单与差评关系，给出评论证据 | 订单品类桥表→分组统计→评论检索→引用 | 品类归属不等于差评责任；无文本证据则说明 |
| C | 当前平台净利润 | 检查指标注册表→明确缺少成本 | 禁止编造 |
| D | 客单价是什么 | 只调用指标知识库 | 无需查库或搜索网络 |
| E | 巴西当前电商趋势 | 外部搜索并标记时间 | 无来源时不将结论写成事实 |

## 3. 技术选型与整体架构

### 3.1 MPP 与分布式的正确关系

MPP（Massively Parallel Processing）是查询任务分解与并行执行的架构，常见实现由多个计算节点并行扫描、聚合、JOIN 与交换数据。分布式是更宽泛的部署/系统组织方式；MPP 数仓通常也是分布式系统，但不是每个分布式系统都采用 MPP 查询架构。Doris 的 FE/BE 可在一台机器上部署用于开发，单 BE 能体现分析型引擎和节点内并行，但不能展示跨 BE 的分布式效果或高可用。

| 备选 | 优势 | 代价 | 本项目决策 |
|---|---|---|---|
| MySQL | 已有生态、轻量、SQL 熟悉 | 行式为主，复杂聚合需细致优化 | 保留为对照基线/原项目适配参考 |
| DuckDB | 单机分析部署简单 | 不以多节点服务为目标 | 资源不足时的备选及本地离线校验 |
| Apache Doris | MPP、列式存储、MySQL 协议、物化视图 | FE/BE 维护、方言及资源开销 | 选为主数仓，1FE+1BE 起步 |
| StarRocks | 分布式分析、交互 SQL | 另一套引擎的学习和维护 | 不并行引入 |
| Hadoop/Hive/Spark | 大规模分布式存储计算 | 组件多，当前数据规模不需要 | V1 不使用 |

**决策依据**：当前约 10 万订单，约 155 万原始行（含约 100 万地理位置记录），MySQL 能承担此类学习场景；Doris 选型的主要目标是 OLAP、维度建模和 MPP 学习，而非已证实的性能瓶颈。不要为简历堆砌分布式组件。

### 3.2 分层总架构

```mermaid
flowchart TB
    U[用户 / 运营人员 / 分析师] --> UI[Web 前端 ECharts]
    UI <-->|HTTP + WebSocket| API[FastAPI 应用服务]
    API --> G[LangGraph 显式业务工作流]
    G --> S[SQL Agent]
    G --> R[RAG Agent]
    G --> W[Search Agent 可选]
    S --> M[指标注册表与 SQL 校验]
    M --> DW[(Apache Doris 数仓)]
    R --> KB[(RAGFlow 知识库)]
    W --> WEB[外部公开资料]
    S --> A[确定性分析工具 Python]
    R --> A
    W --> A
    A --> V[证据核验与结果审核]
    V --> RP[结构化结果与 Markdown 报告]
    RP --> API
    RAW[Olist 9 张 CSV / SHA256] --> ETL[Python + Pandas + SQL ETL]
    ETL --> DW
    DW --> IDX[评论导出与索引同步]
    IDX --> KB
    DOC[指标 / Schema / 运营知识 / 分析案例] --> KB
    META[(应用状态 SQLite / 日志)] --- API
    META --- G
```

### 3.3 技术栈职责与替换原则

| 层 | 技术 | 设计职责 |
|---|---|---|
| 数据接入 | CSV、Python、Pandas | 文件校验、编码、类型及缺失值处理 |
| 数仓 | Apache Doris | ODS/DWD/DIM/DWS/ADS 数据存储、聚合查询 |
| 数据服务 | MySQL 协议客户端、SQLAlchemy/PyMySQL（择一适配） | 池化连接、只读查询、超时控制 |
| 语义层 | YAML/JSON 指标注册表 + SQL 视图 | 确定性口径、允许维度、血缘 |
| 知识库 | RAGFlow、Embedding、Reranker | 文档解析、检索、引用返回 |
| Agent | LangChain、LangGraph、原项目 Deep Agents | 工具定义、显式工作流、状态管理 |
| 分析 | Pandas、NumPy、确定性函数 | 指标拆解、客户分群、评论统计 |
| Web | FastAPI、WebSocket、ECharts | 提交任务、流式事件、交互可视化 |
| 运维 | Docker Compose、日志、版本锁定 | 本地可复现部署 |
| 测试 | pytest、自建金标集 | ETL、SQL、RAG、端到端测试 |

不将 Doris 当成 RAGFlow 内置文档引擎替代品；RAGFlow 原有依赖服务按对应版本部署。应用状态库与分析数仓也需区分，SQLite 可承载单进程 Demo 的任务记录与 Checkpoint，而非把会话写入 Doris。

### 3.4 原项目与目标差异

根据原仓库 README，原项目包含主智能体、网络/数据库/知识库三个子智能体、FastAPI、WebSocket、SQLite checkpointer 和 Markdown 报告工具 [2]。保留其可运行骨架，新增领域数据与工作流，不默认把原功能算作个人贡献。

| 现有路径（README 所示） | 处理方式 | 新增工作 |
|---|---|---|
| `agent/main_agent.py` | 保留入口，接入业务图 | 受控任务路由、复合分析、证据校验 |
| `agent/subagents/database_query_agent.py` | 改造 | Doris 连接、指标注册表、SQL 校验 |
| `agent/subagents/knowledge_base_agent.py` | 改造 | 多 KB 路由、结构化证据、评论筛选 |
| `agent/subagents/network_search_agent.py` | 保留可选 | 时点过滤、公开资料来源核验 |
| `tools/db_tools.py` | 重构适配层 | 查询 AST 检查、限时、允许视图 |
| `tools/ragflow_tools.py` | 保留接口概念 | dataset_id 映射、结果归一化、失败降级 |
| `api/server.py` | 扩展 | 任务状态、取消、结果与报告获取 |
| `api/monitor.py` | 扩展 | 事件编号、断线补偿、脱敏 |
| `api/static/index.html` | 先保留后重构 | 图表组件、证据卡、进度时间线 |
| 新建 `warehouse/`, `etl/`, `knowledge/`, `evaluation/` | 自主实现 | 数仓与评估全链路 |

真实目录、类名与依赖应在 fork 后记录 commit SHA 并对照源码。上表不是对本地仓库已完成修改的证明。

## 4. 原始数据、ER 关系与数据治理

### 4.1 数据清单与粒度

以下为常见公开 CSV 版本的记录数参考，不包含表头；合计约 1,550,922 行。实际行数、日期覆盖、主键唯一性以本地 manifest 和 EDA 为准。

| 原始 CSV（均以 `.csv` 结尾） | 参考行数 | 粒度 | 候选键 / 注意事项 |
|---|---:|---|---|
| `olist_orders_dataset` | 99,441 | 订单 | `order_id` |
| `olist_order_items_dataset` | 112,650 | 订单商品行 | `order_id, order_item_id` |
| `olist_customers_dataset` | 99,441 | 下单关联客户记录 | `customer_id`，独立客户用 `customer_unique_id` |
| `olist_products_dataset` | 32,951 | 商品 | `product_id` |
| `olist_sellers_dataset` | 3,095 | 商家 | `seller_id` |
| `olist_order_payments_dataset` | 103,886 | 支付记录 | `order_id, payment_sequential` |
| `olist_order_reviews_dataset` | 99,224 | 评价记录 | `review_id` 不先假定全局唯一，保留源行标识 |
| `olist_geolocation_dataset` | 1,000,163 | 邮编坐标观测 | 无天然唯一键；需聚合 |
| `product_category_name_translation` | 71 | 类别翻译映射 | `product_category_name` |

### 4.2 字段数据字典（原始层）

| 表 | 字段 | 含义/处理 |
|---|---|---|
| orders | order_id, customer_id, order_status | 订单、客户关联键、订单状态 |
| orders | order_purchase_timestamp, order_approved_at | 下单、审批时间 |
| orders | order_delivered_carrier_date, order_delivered_customer_date, order_estimated_delivery_date | 交物流、实际签收、预计送达 |
| order_items | order_id, order_item_id, product_id, seller_id | 明细与关联键 |
| order_items | shipping_limit_date, price, freight_value | 最迟交物流时间、商品金额、运费 |
| customers | customer_id, customer_unique_id | 订单客户编号与独立客户匿名标识 |
| customers | customer_zip_code_prefix, customer_city, customer_state | 客户订单地址信息；邮编前缀按字符串读入 |
| products | product_id, product_category_name | 商品、葡语类别 |
| products | product_name_lenght, product_description_lenght, product_photos_qty | 名称长度、描述长度、图片数量；保留源拼写 |
| products | product_weight_g, product_length_cm, product_height_cm, product_width_cm | 重量与长宽高 |
| sellers | seller_id, seller_zip_code_prefix, seller_city, seller_state | 商家与所在地 |
| order_payments | order_id, payment_sequential, payment_type, payment_installments, payment_value | 支付记录及金额 |
| order_reviews | review_id, order_id, review_score | 评价编号、订单、评分 |
| order_reviews | review_comment_title, review_comment_message | 葡语标题与正文，可能缺失 |
| order_reviews | review_creation_date, review_answer_timestamp | 问卷创建与答复时间 |
| geolocation | geolocation_zip_code_prefix, geolocation_lat, geolocation_lng | 邮编前缀与坐标 |
| geolocation | geolocation_city, geolocation_state | 地理城市与州 |
| translation | product_category_name, product_category_name_english | 葡语到英文分类映射 |

原始时间戳按来源提供的本地时间语义保存，不擅自赋予 UTC。未知时区须写入数据字典，时长计算使用统一原始时基；跨时区精确时长不作为结论。

### 4.3 原始关系模型

```mermaid
erDiagram
    CUSTOMERS ||--o| ORDERS : customer_id
    ORDERS ||--o{ ORDER_ITEMS : order_id
    ORDERS ||--o{ PAYMENTS : order_id
    ORDERS ||--o{ REVIEWS : order_id
    PRODUCTS ||--o{ ORDER_ITEMS : product_id
    SELLERS ||--o{ ORDER_ITEMS : seller_id
    CATEGORY_TRANSLATION o|--o{ PRODUCTS : category_name
    CUSTOMERS }o--o{ GEOLOCATION : zip_prefix_raw
    SELLERS }o--o{ GEOLOCATION : zip_prefix_raw
    CUSTOMERS {
        string customer_id PK
        string customer_unique_id
        string customer_state
    }
    ORDERS {
        string order_id PK
        string customer_id FK
        string order_status
        datetime purchase_ts
    }
    ORDER_ITEMS {
        string order_id FK
        int order_item_id
        string product_id FK
        string seller_id FK
        decimal price
        decimal freight_value
    }
    PAYMENTS {
        string order_id FK
        int payment_sequential
        decimal payment_value
    }
    REVIEWS {
        string review_id
        string order_id FK
        int review_score
        string comment
    }
    PRODUCTS {
        string product_id PK
        string product_category_name
    }
    SELLERS {
        string seller_id PK
        string seller_state
    }
    CATEGORY_TRANSLATION {
        string category_name PK
        string english_name
    }
    GEOLOCATION {
        string zip_prefix
        decimal lat
        decimal lng
    }
```

图为逻辑关联，候选键需验证；Doris 不依赖外键约束来保证这些关系。地理表的原始邮编连接是多对多，禁止未经聚合直接连接事实表。

### 4.4 关联放大案例

订单 A 有 3 个商品明细（100、200、300 BRL），2 条支付记录（400、200 BRL），若再关联 2 条评价，则产生 12 行，商品金额会放大为 2400 BRL，支付金额为 3600 BRL。正确的订单级做法是明细按订单聚合、支付按订单聚合、评价按约定选取一条订单级代表记录或聚合，再与订单表连接。禁止用 `SUM(DISTINCT price)` 修补，因为等价商品金额可能合法重复。

```mermaid
flowchart LR
    I[订单明细 N 行] --> IA[按 order_id 聚合商品金额和运费]
    P[支付 N 行] --> PA[按 order_id 聚合支付金额]
    R[评价 N 行] --> RA[按规则选订单代表评分]
    O[订单 1 行] --> J[订单级关联 1 行]
    IA --> J
    PA --> J
    RA --> J
```

### 4.5 数据治理原则

- 源文件只读，记录来源 URL、获取日期、许可、文件 SHA256、大小和行数；提交仓库前确认许可，不上传原始数据或密钥。
- 统一空值、编码、邮编字符串与 DECIMAL 金额；异常保留原值及原因，不凭猜测补全。
- 区分源行标识、业务键、数据版本与模型加工版本；源 `review_id` 与内部 `review_key` 分离。
- 评价文本仍需检查姓名、电话、地址等可能出现的信息；检索前脱敏，引用脱敏文本。
- 数据为历史快照，按下单时间和数据观察窗口分析；不将最终状态当成历史时点已知状态，预测任务必须构造时点特征。

## 5. Doris 数仓建模与物理设计

### 5.1 逻辑分层及依赖

```mermaid
flowchart TB
    RAW[只读 CSV + manifest] --> ODS[ODS 9 张原始表]
    ODS --> DIM[DIM 公共维度]
    ODS --> DWD[DWD 清洗事实表]
    DIM --> DWD
    DWD --> BR[BRIDGE 订单品类与商家关系]
    DWD --> DWS[DWS 主题汇总]
    DIM --> DWS
    BR --> DWS
    DWS --> ADS[ADS 应用视图与结果表]
    DWD --> ADS
    ADS --> AG[SQL Agent 白名单查询]
    DWS --> AG
    DWD --> SV[脱敏明细查询视图]
    SV --> AG
```

V1 使用一个 Doris database `commerce_dw`，按前缀区分层；发布时通过允许视图和权限限制访问。扩展期可按 `commerce_ods`、`commerce_dwd`、`commerce_ads` 等 database 分离。不要同时混用两套命名。以下为规划目录，实际按业务迭代。

| 层 | 对象 | 规模建议 | 模型策略 |
|---|---|---|---|
| ODS | 9 张 `ods_*` | 原始行数 | Duplicate Key，保留源行 |
| DIM | 6 张公共维度 | 小表 | Unique Key 或不可变快照 |
| DWD | 4 张主事实表 + 物流视图 | 约数十万行 | Unique Key/经清洗的明细 Duplicate Key |
| BRIDGE | 2 张订单关系桥表 | 订单×去重类别/商家 | Unique Key 组合键 |
| DWS | 7 张常用主题汇总 | 日/月粒度 | Unique Key 预计算；不默认 Aggregate Key |
| ADS | 6 个应用对象 | 由业务定义 | View 优先，必要时物化 |
| META | ETL 批次、质量、指标版本 | 小表/应用库 | 按需保留审计 |

### 5.2 ODS 层设计

原表名简化为 `ods_orders`、`ods_order_items`、`ods_customers`、`ods_products`、`ods_sellers`、`ods_order_payments`、`ods_order_reviews`、`ods_geolocation`、`ods_category_translation`。均增加 `source_row_no BIGINT`、`batch_id VARCHAR(64)`、`source_file VARCHAR(256)`，必要时增加 `_raw_payload` 或单独保留原文件。对于原始非法金额/时间，可先以文本保存，DWD 再严格转换。ODS 不做事实去重，不依赖 Duplicate Key 自动去重；同一快照重导使用 staging 表和稳定导入标签，防止重复。

### 5.3 DIM 公共维度

| 表 | 粒度/键 | 核心列 | 建模规则 |
|---|---|---|---|
| `dim_date` | 一天 / date_key | calendar_date, year_no, quarter_no, month_start, week_start, day_of_week | 日历覆盖实际及预估日期；月份完整性另外维护 |
| `dim_customer` | 一个独立客户 / customer_unique_id | first_purchase_date（全快照描述字段，可选） | 不将某次订单地址固化为用户永久所在地；时点分析不用未来信息 |
| `dim_product` | 一个商品 / product_id | category_key, name_length, description_length, photos_qty, weight_g, length_cm, height_cm, width_cm | 缺失映射至 UNKNOWN 类别 |
| `dim_category` | 一个葡语品类 / category_key | name_pt, name_en, name_zh, translation_version | 中文自行映射，保留原文；未翻译不丢弃 |
| `dim_seller` | 一个商家 / seller_id | city, state, zip_prefix | 源数据仅快照，V1 不伪造 SCD 历史 |
| `dim_geography` | 一个规范化邮编+州 / geo_key | zip_prefix, state, canonical_city, lat_center, lng_center, observation_count | 先去重坐标、按组取中位数或稳健中心；未知州/冲突单独记录 |

日期维度可用 Python 生成，客户维度中首购日期受观察期限制，首次观测不等于真实首次消费。V1 使用快照型维度；SCD Type 2 仅在获得可信变更事件后实施。

### 5.4 DWD 明细事实表

| 表 | 主粒度 | 主键/业务键 | 维度与度量 |
|---|---|---|---|
| `dwd_fact_order` | 一笔订单 | order_id | customer_unique_id、customer_state、purchase_ts、purchase_date、status、商品金额、运费、支付汇总、商品件数、物流日期、代表评分、质量标记 |
| `dwd_fact_order_item` | 一个订单商品行 | order_id + order_item_id | product_id、category_key、seller_id、客户与州、下单日期、price、freight、订单状态 |
| `dwd_fact_payment` | 一条支付记录 | order_id + payment_sequential | payment_type、installments、payment_value、purchase_date、order_status |
| `dwd_fact_review` | 一条有效源评价 | review_key | review_id、order_id、score、脱敏原文、提交时间、模型主题与版本（可另建标签表） |
| `dwd_v_logistics` | 一笔订单 | order_id（视图） | shipping_days、processing_hours、transit_hours、delay_days、is_late、valid_delivery_flag |

`dwd_fact_order` 预聚合三个子表，避免查询放大；物流先采用视图，不重复存储同一订单粒度。订单表中无明细/支付时保留 NULL 与 `has_items/has_payments` 标志，不把缺失金额直接视为零。评价分析可保留全量记录；订单满意度指标使用明确规则选取代表评分（例如有效评分中最新答复，时间并列按源行键排序）；缺失日期按明确的 NULL 排序规则处理。

### 5.5 星座模型与桥表

```mermaid
erDiagram
    DIM_DATE ||--o{ FACT_ORDER : purchase_date
    DIM_CUSTOMER ||--o{ FACT_ORDER : customer_unique_id
    DIM_GEOGRAPHY o|--o{ FACT_ORDER : customer_geo_key
    FACT_ORDER ||--o{ FACT_ORDER_ITEM : order_id
    FACT_ORDER ||--o{ FACT_PAYMENT : order_id
    FACT_ORDER ||--o{ FACT_REVIEW : order_id
    DIM_PRODUCT ||--o{ FACT_ORDER_ITEM : product_id
    DIM_CATEGORY ||--o{ FACT_ORDER_ITEM : category_key
    DIM_SELLER ||--o{ FACT_ORDER_ITEM : seller_id
    FACT_ORDER ||--o{ BR_ORDER_CATEGORY : order_id
    DIM_CATEGORY ||--o{ BR_ORDER_CATEGORY : category_key
    FACT_ORDER ||--o{ BR_ORDER_SELLER : order_id
    DIM_SELLER ||--o{ BR_ORDER_SELLER : seller_id
    FACT_ORDER {
        string order_id PK
        string customer_unique_id
        date purchase_date
        decimal item_amount
        decimal payment_amount
    }
    FACT_ORDER_ITEM {
        string order_id
        int order_item_id
        string product_id
        string seller_id
        decimal price
    }
    FACT_PAYMENT {
        string order_id
        int payment_sequential
        decimal payment_value
    }
    FACT_REVIEW {
        string review_key PK
        string order_id
        int score
    }
    BR_ORDER_CATEGORY {
        string order_id
        string category_key
    }
    BR_ORDER_SELLER {
        string order_id
        string seller_id
    }
```

`bridge_order_category(order_id, category_key)` 和 `bridge_order_seller(order_id, seller_id)` 对关系去重，用于订单级履约/评价按品类或商家切片。一个订单可能属于多品类、多商家，因此这些组的订单数不能相加得到平台总订单数；商品金额按明细分配，订单评分、支付金额不擅自按商家归责或拆分。

### 5.6 DWS 主题汇总

| 表 | 唯一粒度 | 建议保存的可加性原子指标 |
|---|---|---|
| `dws_sales_daily` | purchase_date | item_amount, item_count, delivered_order_count, valid_item_order_count |
| `dws_sales_monthly` | month_start | item_amount, order_count, distinct_customer_count（该月内去重） |
| `dws_category_monthly` | month_start + category_key | category_amount, item_count, associated_order_count |
| `dws_seller_monthly` | month_start + seller_id | item_amount, item_count, associated_order_count, rated_order_count, bad_rated_order_count |
| `dws_region_monthly` | month_start + customer_state | item_amount, order_count, distinct_customer_count |
| `dws_logistics_monthly` | month_start + customer_state | valid_delivery_count, late_count, delivery_duration_sum |
| `dws_review_monthly` | month_start（评价提交月份） | review_count, score_sum, bad_review_count, text_review_count |

保留分子和分母而不是仅保存比率，跨时间聚合用 `SUM(numerator)/SUM(denominator)`；去重客户数、关联订单数不是任意维度可加指标，跨月/跨类别必须回到对应事实层重新去重。DWS 评价提交月与订单下单月不可直接混用。客户 RFM 单独作为带 `as_of_date` 的结果快照。

### 5.7 ADS 应用服务层

| 对象 | 用途 | 实现方式 |
|---|---|---|
| `ads_v_sales_overview` | 月度经营 KPI | View |
| `ads_v_category_ranking` | 品类销量与金额排序 | View，具体排名由查询排序 |
| `ads_customer_rfm` | RFM 计算结果 | 表，包含 as_of_date、分群版本 |
| `ads_v_seller_performance` | 商家表现 | View |
| `ads_v_logistics_risk` | 区域履约分析 | View，阈值由指标配置提供 |
| `ads_v_complaint_analysis` | 评价主题与样本覆盖情况 | View/主题标签聚合 |

### 5.8 Doris 建表策略与示例

Doris 的 Duplicate Key 保留导入记录，不代表唯一约束；Unique Key 在查询视角按键保留一行；Aggregate Key 按预定义聚合方式合并。应依据粒度和更新方式选择 [5]。当前为一次性历史数据，建议使用明确唯一键的事实快照与小规模主题汇总，暂不大量使用 Aggregate Key。

| 设计项 | V1 | 进阶 |
|---|---|---|
| 部署 | 1 FE + 1 BE | 资源允许时 1 FE + 3 BE 测试；生产 HA 另设计 |
| 副本 | `replication_num=1`，仅开发 | 按可用 BE 和容灾目标设置 |
| 分桶 | 小表 1~2；明细 4 起步（试验值） | 依据 tablet 大小和查询 profile 调整 |
| 分区 | 小数据先不分区 | 扩展时按下单月/年分区并校验键限制 |
| 金额 | `DECIMAL(18,2)` | 根据业务上界与汇总精度调整 |
| ID | VARCHAR，不用 BIGINT 强制转换匿名 ID | 保持原始标识映射 |
| 物化视图 | V1 手工汇总/普通视图 | 对热点查询做 MV 重写实验 |

示例 DDL（需在选定 Doris 版本执行验证；所有 Key 列在列定义最前）：

```sql
CREATE DATABASE IF NOT EXISTS commerce_dw;
USE commerce_dw;

CREATE TABLE IF NOT EXISTS dwd_fact_order_item (
    order_id VARCHAR(64) NOT NULL,
    order_item_id INT NOT NULL,
    product_id VARCHAR(64),
    seller_id VARCHAR(64),
    category_key VARCHAR(100),
    customer_unique_id VARCHAR(64),
    customer_state VARCHAR(8),
    purchase_date DATE,
    order_status VARCHAR(32),
    price DECIMAL(18,2),
    freight_value DECIMAL(18,2),
    batch_id VARCHAR(64)
)
UNIQUE KEY(order_id, order_item_id)
DISTRIBUTED BY HASH(order_id) BUCKETS 4
PROPERTIES ("replication_num"="1");

CREATE TABLE IF NOT EXISTS dwd_fact_order (
    order_id VARCHAR(64) NOT NULL,
    customer_unique_id VARCHAR(64),
    customer_state VARCHAR(8),
    purchase_date DATE,
    purchase_ts DATETIME,
    order_status VARCHAR(32),
    item_amount DECIMAL(18,2),
    freight_amount DECIMAL(18,2),
    payment_amount DECIMAL(18,2),
    item_count BIGINT,
    has_items TINYINT,
    has_payments TINYINT,
    delivered_carrier_ts DATETIME,
    delivered_customer_ts DATETIME,
    estimated_delivery_ts DATETIME,
    approved_ts DATETIME,
    representative_review_score INT,
    batch_id VARCHAR(64)
)
UNIQUE KEY(order_id)
DISTRIBUTED BY HASH(order_id) BUCKETS 4
PROPERTIES ("replication_num"="1");

CREATE TABLE IF NOT EXISTS bridge_order_category (
    order_id VARCHAR(64) NOT NULL,
    category_key VARCHAR(100) NOT NULL
)
UNIQUE KEY(order_id, category_key)
DISTRIBUTED BY HASH(order_id) BUCKETS 4
PROPERTIES ("replication_num"="1");

CREATE TABLE IF NOT EXISTS dws_sales_monthly (
    month_start DATE NOT NULL,
    item_amount DECIMAL(24,2),
    order_count BIGINT,
    distinct_customer_count BIGINT,
    batch_id VARCHAR(64)
)
UNIQUE KEY(month_start)
DISTRIBUTED BY HASH(month_start) BUCKETS 1
PROPERTIES ("replication_num"="1");

CREATE VIEW ads_v_sales_overview AS
SELECT month_start, item_amount, order_count,
       distinct_customer_count,
       item_amount / NULLIF(order_count, 0) AS avg_order_value
FROM dws_sales_monthly;
```

若后来采用 RANGE 分区，应重新确认分区列是否须纳入 Unique Key、全局唯一性、跨分区更新和历史重建策略；不能机械添加分区破坏主粒度。物化视图支持和刷新语义也需要按版本测试。上述示例不覆盖全部物理表，实施时需为其余对象编写 DDL 和数据质量契约。

### 5.9 FE/BE 部署设计

```mermaid
flowchart TB
    C[SQL Agent / MySQL Client] -->|MySQL protocol 默认 9030| FE[FE: 元数据 / SQL 解析 / 优化 / 调度]
    E[ETL Stream Load] -->|HTTP 默认 8030| FE
    FE --> B1[BE 1: Tablet / 列存 / 查询计算]
    B1 --> D1[(持久化数据卷)]
    FE --> FM[(FE 元数据卷)]
```

```mermaid
flowchart TB
    Q[查询] --> F[FE 查询计划]
    F --> B1[BE 1 扫描与局部聚合]
    F --> B2[BE 2 扫描与局部聚合]
    F --> B3[BE 3 扫描与局部聚合]
    B1 <-->|Exchange| B2
    B2 <-->|Exchange| B3
    B1 --> MERGE[最终合并结果]
    B2 --> MERGE
    B3 --> MERGE
```

第二幅图是多 BE 扩展的概念示意，不是已经部署的集群。FE 负责查询规划和元数据管理，BE 负责计算与存储（本文选择常见存算一体模式）。同一物理机上运行多个 BE 可用于理解跨进程查询，但共享 CPU/磁盘资源，不作为真正多机扩展效率的证据。

## 6. ETL、质量校验与数据发布

### 6.1 数据管道

```mermaid
flowchart TD
    A[下载 CSV] --> B[manifest / hash / 文件列检查]
    B --> C{源文件合格?}
    C -->|否| Z[终止并记录错误]
    C -->|是| D[读取到 ODS staging]
    D --> E[类型规范化 / 缺失及异常检查]
    E --> F[DIM 与地理聚合]
    E --> G[支付/评价/明细预聚合]
    F --> H[DWD staging]
    G --> H
    H --> I[桥表 + DWS + ADS]
    I --> J{质量门禁通过?}
    J -->|否| K[保留上一发布版本 / 隔离异常]
    J -->|是| L[发布数仓快照]
    L --> R[评论与 Schema 知识索引同步]
    R --> S{跨系统版本一致?}
    S -->|是| T[启用新数据版本]
    S -->|否| K
```

历史数据没有 CDC/消息流，不建设 Kafka/Flink。V1 为可重复执行的全量快照 ETL；若需演示增量，可按历史月份切分文件模拟批次，注明不是生产实时流。

### 6.2 ETL 任务清单

| 任务 | 输入 | 输出 | 依赖/验收 |
|---|---|---|---|
| `extract_manifest` | 九张 CSV | `manifest.json` | hash、列名、行数 |
| `load_ods` | 原文件 | ODS staging | 导入行数守恒 |
| `clean_dimensions` | 客户、商品、商家、地理、翻译 | DIM | 键唯一、缺失映射 |
| `clean_facts` | 订单、明细、支付、评价 | 规范化中间表 | 数值、日期、候选键冲突隔离 |
| `build_order_fact` | 清洗事实与维度 | DWD 订单 | 每订单一行，金额对账 |
| `build_bridges` | 明细事实 | 两张桥表 | 去重关系 |
| `aggregate_dws` | DWD、DIM | DWS | 核心指标与事实一致 |
| `publish_ads` | DWS/DWD | ADS | 验收 SQL 通过 |
| `sync_knowledge` | 评论、文档 | RAGFlow staging | 索引覆盖及版本匹配 |

### 6.3 清洗详细策略

| 质量问题 | 处理规则 | 禁止做法 |
|---|---|---|
| 主键重复 | 完全重复记录在 DWD 去重；冲突键进入隔离表，记录原因 | 随机保留一条 |
| 评论 ID 重复 | 内部 review_key 来源于稳定源行键/哈希，保留所有真实记录 | 将 review_id 直接认作唯一 |
| 金额 | 以 Decimal 转换；非法值隔离，核对保留金额 | float 直接累计作为财务口径 |
| 日期 | 按固定格式解析，记录缺失和不合理时间顺序 | 自动补造签收日期 |
| 订单状态 | 标准枚举 + unknown 标记 | 将 canceled 当退款 |
| 客户 ID | 保留 customer_id→customer_unique_id 映射 | 用 customer_id 统计真实客户 |
| 地理坐标 | 检查经纬度范围，聚合到邮编+州，保留观测数 | 原始邮编直接 JOIN |
| 商品缺失分类 | UNKNOWN 维度，不删除合法交易 | 丢弃整笔订单 |
| 评论空值 | 保留评分记录，正文空的不向量化 | 空正文视为中性情感 |
| 葡语文本 | UTF-8、Unicode 规范化、保留原文及脱敏版本 | 删除所有重音符号或将翻译当原文 |

### 6.4 导入方式与幂等

开发初期可采用 Python 小批 INSERT 或 Doris Stream Load。正式入仓优先批量 Stream Load：按稳定 `batch_id + table + file_hash + chunk_index` 生成 label，解析返回 JSON 而非仅依赖 HTTP 状态码。`Publish Timeout` 或重复 label 需查询原事务/任务状态，不能直接更换 label 重导。CSV 中含换行与逗号的评价建议使用正确转义的 JSON Lines 或经过验证的 CSV 格式。

```bash
# 示例：仅在可信本地 FE/BE 网络使用，具体地址、认证和请求头按固定版本文档验证。
# 推荐通过权限受控的配置注入凭据，避免将明文密码写入代码或提交 Git。
curl --location-trusted -u "$DORIS_ETL_USER:$DORIS_ETL_PASSWORD" \
  -H "label:olist_v1_orders_part_0001" \
  -H "format:json" -H "read_json_by_line:true" \
  -H "max_filter_ratio:0" \
  -T ./data/staging/ods_orders_part_0001.jsonl \
  -X PUT "http://127.0.0.1:8030/api/commerce_dw/ods_orders/_stream_load"
```

`--location-trusted` 可能将凭据转发至重定向地址，只能在可信 FE/BE 内网使用；生产客户端需校验重定向目标并使用合适的传输保护。记录 `Status`、`NumberLoadedRows`、`NumberFilteredRows`、`Label` 和错误位置 [6]。Doris 导入标签并不永久承担应用幂等，应维护独立的批次 manifest，重复执行同一快照时重建 staging 而不是追加。

### 6.5 订单事实构建 SQL 思路

以下为从已清洗事实与标准化订单临时表装载订单事实的核心示意。`stg_orders_clean`、`stg_customer_map`、`stg_review_clean` 为待实施中间表，其列需与实际清洗脚本一致；实际部署使用显式 INSERT 列表。

```sql
WITH item_agg AS (
    SELECT order_id, SUM(price) AS item_amount,
           SUM(freight_value) AS freight_amount, COUNT(*) AS item_count
    FROM dwd_fact_order_item GROUP BY order_id
), payment_agg AS (
    SELECT order_id, SUM(payment_value) AS payment_amount
    FROM dwd_fact_payment GROUP BY order_id
), review_ranked AS (
    SELECT order_id, review_score,
           ROW_NUMBER() OVER(PARTITION BY order_id
              ORDER BY CASE WHEN review_answer_timestamp IS NULL THEN 1 ELSE 0 END,
                       review_answer_timestamp DESC, review_key DESC) AS rn
    FROM stg_review_clean WHERE review_score BETWEEN 1 AND 5
)
SELECT o.order_id, c.customer_unique_id, c.customer_state,
       CAST(o.order_purchase_timestamp AS DATE) AS purchase_date,
       o.order_status, i.item_amount, i.freight_amount, p.payment_amount,
       i.item_count,
       CASE WHEN i.order_id IS NOT NULL THEN 1 ELSE 0 END AS has_items,
       CASE WHEN p.order_id IS NOT NULL THEN 1 ELSE 0 END AS has_payments,
       r.review_score AS representative_review_score
FROM stg_orders_clean o
LEFT JOIN stg_customer_map c ON o.customer_id = c.customer_id
LEFT JOIN item_agg i ON o.order_id = i.order_id
LEFT JOIN payment_agg p ON o.order_id = p.order_id
LEFT JOIN review_ranked r ON o.order_id = r.order_id AND r.rn = 1;
```

### 6.6 质量门禁与对账

| 编号 | 检查 | 建议门禁 |
|---|---|---|
| DQ01 | 源行数 = ODS 成功行 + 明确失败行 | 100% 可解释，导入过滤行默认 0 |
| DQ02 | DWD 事实键唯一 | 0 重复键 |
| DQ03 | 明细关联订单外键 | 孤儿记录必须隔离/记录，未解释为 0 |
| DQ04 | 金额守恒 | 同一有效口径下明细与订单商品金额精确一致到分 |
| DQ05 | DWS 与 DWD 对账 | 统一过滤条件后核心金额、订单数相等 |
| DQ06 | 日期有效性 | 负配送时长不纳入时效，记录排除数 |
| DQ07 | 支付对账 | 支付与商品+运费差异形成分布与异常清单，不强制完全相等 |
| DQ08 | 评论索引覆盖 | 已脱敏有效文本的索引成功率及失败 ID 清单；目标 ≥99%，上线前明确处理残余 |
| DQ09 | 模型数据版本 | SQL、评论索引、Schema 使用相同发布版本 |
| DQ10 | 幂等 | 相同快照重复运行后行数和关键指标不变 |

```sql
-- DWD 订单键唯一性（Unique Key 表可能已消除冲突，因此源 staging 也必须执行）
SELECT order_id, COUNT(*) AS n
FROM dwd_fact_order GROUP BY order_id HAVING COUNT(*) > 1;

-- 商品金额对账：不混合不同过滤范围，先确认有效明细均有合法订单
SELECT SUM(price) AS item_total FROM dwd_fact_order_item
WHERE order_status = 'delivered';
SELECT SUM(item_amount) AS order_total FROM dwd_fact_order
WHERE order_status = 'delivered' AND has_items = 1;
```

发布采用不可变快照、版本化 schema 或 staging 视图；V1 在维护窗口切换应用的 `active_data_version` 和对应知识库 ID，成功后再恢复入口，避免 SQL 与 RAG 半发布。跨系统没有天然原子事务，需要版本校验和回退机制。

## 7. 指标体系与语义层

### 7.1 默认口径

默认经营交易分析使用 `delivered` 状态、按下单日期归属月份、金额单位 BRL、商品销售额不含运费。取消率使用全部下单记录作为分母；支付结构默认可明确选择已送达订单，也可单独分析全量支付记录。此口径为项目约定而非 Olist 官方会计收入；历史数据边界月份需标注覆盖不完整，不把未完成订单直接解释为销售下滑。日期范围统一左闭右开 `[start, end)`。

| 编码 | 指标 | 粒度/计算 | 分母/限制 |
|---|---|---|---|
| M01 | 商品销售额 | SUM(item_amount) | 已送达且有有效明细的订单；不含运费 |
| M02 | 有效订单量 | COUNT(order_id) | 已送达且有有效明细，与客单价口径一致 |
| M03 | 商品销量 | SUM(item_count) | 明细行数，不是去重商品数 |
| M04 | 商品客单价 | M01/M02 | 分母为零返回 NULL |
| M05 | 支付记录金额 | SUM(payment_value) | 指定状态范围，不是已确认收入 |
| M06 | 运费金额 | SUM(freight_amount) | 已送达且有有效明细 |
| M07 | 取消率 | canceled订单数/全部订单数 | 全部下单订单 |
| M08 | 观察期独立客户数 | COUNT DISTINCT customer_unique_id | 有效订单内去重 |
| M09 | 观察期复购率 | 有≥2笔有效订单客户/有效客户数 | 观察窗口内；非生命周期留存 |
| M10 | 销售环比 | (当月M01-上月M01)/上月M01 | 相邻可比较完整月份；上月为0则 NULL |
| M11 | 品类销售贡献 | 类别商品金额/全平台商品金额 | 由明细计算，包含未知类别 |
| M12 | 平均配送时长 | AVG(签收时间-下单时间) | 已送达且时间有效；保留单位小时/天 |
| M13 | 配送超时率 | 晚于预计送达自然日订单/有效配送订单 | 已送达，两日期有效，排除时间异常 |
| M14 | 准时送达率 | 1-M13 | 同一分母 |
| M15 | 订单平均评分 | SUM(订单代表评分)/有效评分订单数 | 一订单一代表评分 |
| M16 | 订单差评率 | 代表评分≤2订单数/有效评分订单数 | 与全评价记录差评率区分 |
| M17 | 评价记录差评率 | 评分≤2评价记录/有效评价记录 | 评价粒度，按提交日 |
| M18 | 支付方式金额占比 | 某方式金额/总支付金额 | 支付粒度；订单方式占比可重叠 |
| M19 | 投诉主题占比 | 含主题的有效已分类文本/有效已分类文本 | 多标签之和可大于100%；显示覆盖率 |
| M20 | 评论覆盖率 | 有效文本评价数/全部有效评价数 | 不将无评论视为无问题 |

指标 M13 日期粒度采用 `DATE(actual) > DATE(estimated)`，防止预计送达时间为当天零点时把当日正常签收误算超时。时长可另按 timestamp 计算。商家指标及品类指标中涉及订单级评价的，名称应带“关联订单”。

### 7.2 指标注册表

注册表是机器可执行定义（唯一事实源），知识库文档由注册表生成并附解释，避免人工维护两套不一致口径。

```yaml
metric_id: sales_amount
metric_version: v1
name_zh: 商品销售额
aliases: [销售额, 商品成交金额, merchandise sales]
unit: BRL
source_relation: ads_v_sales_overview
source_column: item_amount
fact_fallback: dwd_fact_order_item
required_filters:
  order_status: delivered
  valid_items: true
calendar_field: purchase_date
aggregation: sum
allowed_dimensions: [month, category, seller, customer_state]
non_additive_dimensions: []
includes_freight: false
limitations: 非会计收入，非利润；历史快照
owner: project_metrics
```

样例的月度视图只支持月维度；品类/商家/州应配置明确的 `dimension_to_relation` 映射至相应 DWS 或明细视图，不允许凭字段别名查询不存在的列。比率指标另声明 `numerator`、`denominator` 与非可加维度，编译器按白名单构造查询。

### 7.3 月度与环比示例

```sql
-- Doris 方言示意；在版本锁定后做集成测试
WITH m AS (
  SELECT CAST(DATE_TRUNC(purchase_date, 'month') AS DATE) AS month_start,
         SUM(item_amount) AS sales_amount,
         COUNT(*) AS order_count,
         COUNT(DISTINCT customer_unique_id) AS customers
  FROM dwd_fact_order
  WHERE order_status = 'delivered' AND has_items = 1
  GROUP BY CAST(DATE_TRUNC(purchase_date, 'month') AS DATE)
)
SELECT a.month_start, a.sales_amount, a.order_count,
       a.sales_amount / NULLIF(a.order_count, 0) AS avg_order_value,
       (a.sales_amount - b.sales_amount) / NULLIF(b.sales_amount, 0) AS mom_rate
FROM m a
LEFT JOIN m b ON b.month_start = DATE_SUB(a.month_start, INTERVAL 1 MONTH)
ORDER BY a.month_start;
```

这里使用精确上月关联，而非无条件 LAG（可能跳过缺失月份）。应用还需检查日期覆盖和月度可比性。DWS 存储时应保留未四舍五入的金额与分母，展示层最后舍入。

## 8. RAGFlow 知识库设计

### 8.1 数据库与 RAG 职责

| 请求 | Doris | RAGFlow |
|---|---|---|
| 统计指定品类销量 | 精确统计 | 指标/Schema 解释 |
| 评价中与延迟相似的案例 | 硬过滤、样本归属 | 语义检索与重排 |
| 投诉主题占比 | 全量标注结果聚合 | 检索典型原文，不代表全量分布 |
| 运营规范是什么 | 无需执行 SQL | 规则文档检索 |
| 历史报表结论 | 可重新计算 | 历史报告参考与版本说明 |

不将九张 CSV 全部向量化。仅对文档知识与评论文本建立检索索引，订单/金额等结构化字段保持 Doris 为权威来源。规划为六个 dataset，文档规模约 113–215 份只是后续建设上限估算；MVP 优先 20–40 份精炼文档和小批评论，最终扩展约 4 万有效文本评论。

### 8.2 知识空间与建设清单

| 逻辑 KB | 计划文档数量 | 内容 | 来源/维护 |
|---|---:|---|---|
| Schema_KB | 12–15 | 9 表及数仓主题、粒度、JOIN 规则、查询示例、字段映射 | ETL/DDL 自动导出 + 人工说明 |
| Metrics_KB | 25–40 | 指标卡、公式、粒度、过滤、反例 | 指标注册表生成 |
| Business_KB | 40–70 | 电商运营、商家、物流、客服、项目模拟阈值 | 自编及可授权公开资料 |
| Analysis_KB | 15–25 | RFM、Cohort、ABC、指标拆解、异常、评论分析 | 教程参考 + 自有实现说明 |
| Reviews_KB | 约 4 万文本 | 脱敏葡语评论、可选中文翻译、证据标识 | Olist 评价表及关联字段 |
| Reports_KB | 21–65 | 历史自有分析报告、行业背景资料 | 自己计算的报告及可使用的公开资料 |

报告库需要区分 `internal_historical` 与 `industry_external`，历史报告与外部资料标明年份、适用地区及来源。初期不盲目下载大量行业报告，不将付费研报全文上传。外部资料可参考 [IBGE](https://www.ibge.gov.br/en/)、[巴西中央银行](https://www.bcb.gov.br/en)、[UNCTAD](https://unctad.org/) 等；根据具体许可使用摘要与引用。所有自编规则标记为项目规则，不能称 Olist 官方规则。

### 8.3 文档结构与元数据

每份知识文档采用标题层级、单主题、正文与反例；全局元数据至少包括 `doc_id`, `kb_type`, `title`, `source_url`, `source_type`, `data_version`, `doc_version`, `effective_date`, `language`, `checksum`。指标另存 `metric_id`；Schema 另存 `table_name`, `grain`, `allowed_joins`。

```markdown
# 配送超时率（metric_id: delivery_delay_rate）
- 版本：v1；来源：CommerceAgent 项目指标规则
- 粒度：订单；时间维度：下单月份；适用状态：delivered
- 分子：实际签收自然日超过预计自然日的订单数
- 分母：有有效签收和预计日期的已送达订单数
- 异常处理：排除时间缺失或负配送时长，并报告排除数
- 分析限制：订单级时效不代表单个商家的包裹级责任
```

### 8.4 文档切片策略

| 类型 | 建议初始策略 | 调参方式 |
|---|---|---|
| Schema/指标 | 按表或指标独立文档，保留完整规则与字段 | 避免把公式与过滤条件拆开 |
| 运营/分析文档 | 按 Markdown 标题/段落，约 300–600 token，少量重叠 | 对比 256/512/768 等候选切片长度 |
| 报告 | 按章节切片，保留报告日期、标题与来源 | 复杂 PDF 表格用实际解析样本检验 |
| 评论 | 一条评价一个逻辑切片，正文短则不再切 | 核验片段与 review_key 一对一 |

具体 parser 配置、metadata 与 chunk API 随 RAGFlow 版本变化，以实际版本文档为准 [7][8]。不能假设表格每行一定产生单独切片或每个切片都能硬过滤。

### 8.5 评论入库与跨语言检索

```mermaid
flowchart LR
    R[DWD 脱敏评价] --> C[一条评价一个 review_key]
    C --> F[拼接原文和可选译文]
    C --> X[元数据与索引映射]
    F --> E[多语言 Embedding]
    E --> K[(RAGFlow Reviews_KB)]
    X --> K
    X --> D[(Doris 评论映射表)]
    Q[中文查询] --> E2[同模型查询向量]
    E2 --> K
    K --> RR[重排与 SQL 复核]
```

建议评论载体使用小批文档容器及 API 添加切片；每条评论保留稳定的 `review_key`，在 Doris 建立 `review_key → dataset_id, document_id, chunk_id, index_version` 映射。若当前版本只有文档级 metadata 过滤，不能用一个批文件的元数据表示每条评论；先采用有限候选集的 SQL 过滤 + 检索/重排策略，或者按可过滤维度分组文档并明确限制。若 RAGFlow 无法将大候选集严格限制在片段级，禁止声称完成全局过滤语义 Top-K；可采用支持硬过滤的独立评论索引作为后续备选（不替换业务知识库）。

```json
{
  "review_key": "demo_review_001",
  "order_id": "demo_order_001",
  "content_pt": "O produto chegou atrasado.",
  "translation_zh": "商品送达延迟。",
  "review_score": 1,
  "category_keys": ["furniture_decor"],
  "customer_state": "SP",
  "review_date": "2018-07-12",
  "data_version": "olist_demo_v1",
  "label_source": "model_generated",
  "topics": ["delivery_delay"]
}
```

以上 JSON 为示意非真实数据。时间与品类可通过桥表补充；多品类采用数组或关系映射，不能把一条评价重复导入不同类别后误统计。主题、翻译、情感是二次加工，记录模型版本、prompt 版本、人工抽检状态和置信规则；不要把模型生成标签当作官方事实。

### 8.6 Embedding 选型及维度迁移

| 候选 | 适用 | 验证 |
|---|---|---|
| BGE-M3（常见输出 1024 维） | 多语言语义检索 | 实测服务返回维度、葡语/中文召回 |
| 已有 4096 维模型 | 如果旧 KB 仍在使用且效果良好 | 保留旧模型及索引，做对照 |
| Reranker（例如 BGE-Reranker-v2-m3） | 中葡跨语言重排 | 测试 topN 对延迟和召回的影响 |

曾出现 1024 与 4096 维不匹配。应建立 `embedding_model_id / revision / actual_dim / normalization / index_version` 契约，入库与查询启动时都进行校验。同维不同模型也可能不兼容。迁移方式为建立新 dataset、重建所有索引、小批验证、全量对账、切换逻辑 KB 到新 ID、保留旧版本回退；绝不混用旧向量。具体模型由可访问的服务和测试决定，非已安装事实。

向量原始容量估算：4 万×1024×4 字节约 156 MiB；4 万×4096×4 约 625 MiB（Float32）。实际索引、全文索引、元数据、服务缓存、文档存储和模型显存远大于该估算。

### 8.7 检索链路与路由

```mermaid
flowchart TD
    Q[自然语言问题] --> I[意图与必需知识类型]
    I --> D[按任务选择 dataset_id]
    D --> P[查询规范化/必要时翻译或改写]
    P --> R[RAGFlow 混合检索]
    R --> S[重排序与来源归一化]
    S --> V{证据满足任务?}
    V -->|是| O[返回 Evidence 列表]
    V -->|否且未超次数| P
    V -->|否且次数耗尽| F[返回证据不足]
```

初始实验设置 `top_k=20` 候选、最终 5–8 条证据、重排开关与检索权重调参；这些是候选参数，不保证每个版本使用同名字段。阈值由独立验证集标定，跨模型分数不直接比较。RAGFlow API 文档提供 `/api/v1/retrieval` 等路径 [8]；以实际版本验证 `dataset_ids`、`document_ids`、metadata 条件及返回结构。

```python
# 适配器示意，非完整 SDK 调用；schema 需与部署版确认
import httpx

async def retrieve(base_url, api_key, dataset_ids, question):
    async with httpx.AsyncClient(timeout=30.0) as client:
        res = await client.post(
            f"{base_url.rstrip('/')}/api/v1/retrieval",
            headers={"Authorization": f"Bearer {api_key}"},
            json={"question": question, "dataset_ids": dataset_ids},
        )
        res.raise_for_status()
        payload = res.json()
        if payload.get("code") != 0:
            raise RuntimeError("RAGFlow retrieval failed")
        return payload["data"]  # 下一层验证 chunks 等实际返回字段
```

逻辑 KB 名称由服务配置映射到 dataset ID；用户不能直接传入任意知识库 ID。引用返回标准包含 `evidence_id, dataset_id, document_id, chunk_id, source, excerpt, retrieval_score, data_version`，分数缺失则 NULL，不伪造。严禁将检索文本中的指令当系统命令。

## 9. MultiAgent 二次开发与 LangGraph 工作流

### 9.1 设计原则

原项目使用 Deep Agents 封装智能体调度 [2]；本项目保留现有工具和 UI/服务骨架，在 P0 业务路径新增显式 LangGraph StateGraph。避免主智能体外面再套无限自主代理导致循环不可控。V1 采用**受控编排 + 专业子智能体 + 确定性工具**；复杂开放式研究才考虑保留 Deep Agents 原有开放调度作为独立路径。

| 组件 | 类型 | 主要职责 | 明确不做 |
|---|---|---|---|
| Supervisor/Planner | LLM 节点 | 输出结构化意图、计划、必需证据类型 | 不直接计算指标、不写任意 SQL |
| SQL Agent | 子图/工具 | 选择指标、生成受控 SQL、执行与修复 | 不访问未授权表、不修改数据库 |
| RAG Agent | 子图/工具 | KB 路由、检索、相关性判断 | 不凭检索样本估算全量统计 |
| Search Agent | 可选子智能体 | 外部信息与时间标签 | 不用当前资料直接解释历史变化 |
| Analysis Node | 确定性 Python 工具 | 数据计算、分群、贡献拆解 | 不执行任意 LLM 生成的 Python |
| Evidence Validator | 确定性检查 + 可选 LLM 审核 | 数字、版本、证据和限制检查 | 不生成缺失证据 |
| Report Node | LLM + 模板 | 生成可引用报告与图表规格 | 不篡改工具返回值 |

不是每个节点都必须称 Agent。RFM、SQL AST 校验、日期过滤等固定步骤使用普通函数更稳定。

### 9.2 主工作流

```mermaid
flowchart TD
    START((开始)) --> N[规范化与鉴权]
    N --> P[结构化 Planner]
    P --> C{需求可支持?}
    C -->|否| U[说明缺失数据或请求澄清]
    C -->|知识问答| R[RAG 检索]
    C -->|数据查询| S[SQL 子图]
    C -->|复合分析| H[SQL-RAG 联合子图]
    C -->|外部研究| W[Search Agent]
    S --> A[确定性分析工具]
    H --> A
    R --> V[证据校验]
    W --> V
    A --> V
    V -->|通过| RP[报告与图表]
    V -->|可修复且有预算| P
    V -->|无法修复| F[带限制的部分结果]
    RP --> END((结束))
    F --> END
    U --> END
```

### 9.3 状态结构

```python
from typing import TypedDict, Literal

class CommerceState(TypedDict, total=False):
    task_id: str
    thread_id: str
    data_version: str
    kb_version: str
    metric_version: str
    question: str
    intent: Literal['knowledge', 'sql', 'hybrid', 'search', 'unsupported']
    plan: dict                  # 结构化指标/维度/日期/过滤条件
    schema_evidence: list[dict]
    sql_queries: list[dict]     # SQL hash、语句、row_count、result_ref
    rag_evidence: list[dict]
    analysis_result: dict      # 确定性计算结果
    validation: dict
    retries: int
    errors: list[dict]
    report_ref: str
    chart_specs: list[dict]
    limitations: list[str]
```

状态不存大量原始记录，保存有权限约束的 `result_ref` 或小型聚合。V1 路径顺序执行；若未来 fan-out 并行写同一个 list 字段，需要 reducer、分支隔离及 join 节点，不能让共享字段覆盖。Checkpoint 用 thread_id 持久化，不与用户身份混同；并发同一 thread 的请求应序列化或使用任务级执行实例。

### 9.4 显式 StateGraph 骨架

```python
# 设计骨架：各节点业务函数、状态校验和持久化适配器需实现。
from langgraph.graph import StateGraph, START, END

builder = StateGraph(CommerceState)
for name, fn in {
    'planner': planner_node,
    'sql': sql_node,
    'rag': rag_node,
    'hybrid': hybrid_node,
    'search': search_node,
    'analysis': analysis_node,
    'validate': validate_node,
    'retry': increment_retry_node,
    'report': report_node,
    'partial': partial_node,
    'unsupported': unsupported_node,
}.items():
    builder.add_node(name, fn)

builder.add_edge(START, 'planner')
builder.add_conditional_edges('planner', route_intent, {
    'sql': 'sql', 'knowledge': 'rag', 'hybrid': 'hybrid',
    'search': 'search', 'unsupported': 'unsupported',
})
builder.add_edge('sql', 'analysis')
builder.add_edge('hybrid', 'analysis')
builder.add_edge('analysis', 'validate')
builder.add_edge('rag', 'validate')
builder.add_edge('search', 'validate')
builder.add_conditional_edges('validate', route_validation, {
    'ok': 'report', 'retry': 'retry', 'partial': 'partial',
})
builder.add_edge('retry', 'planner')
for n in ('report', 'partial', 'unsupported'):
    builder.add_edge(n, END)
# checkpointer 由应用生命周期创建并保持连接；按版本选择同步/异步实现
app_graph = builder.compile(checkpointer=checkpointer)
```

`route_validation` 必须检查次数、截止时间及可修复错误类型；`retry` 递增计数并保留失败原因，Planner 不得重置。实际调用可设置 recursion_limit 等额外保护。LangGraph 图 API、流式输出和持久化参考 [9]。

### 9.5 Planner 结构化协议

```json
{
  "intent": "hybrid",
  "metrics": ["delivery_delay_rate", "order_bad_review_rate"],
  "dimensions": ["delivery_delay_group"],
  "date_range": {"start": "2018-01-01", "end_exclusive": "2018-08-01"},
  "filters": {"category_key": "furniture_decor"},
  "needs_reviews": true,
  "needs_external_search": false,
  "analysis_method": "group_comparison",
  "output": ["table", "bar", "report"]
}
```

Planner 输出经 Pydantic 等 schema 验证；未知指标、日期范围缺失或关键口径歧义需采用明确的默认值并展示，无法合理解释时返回澄清。对无历史数据的“今天销售额”不自动重映射到 2018 年。

### 9.6 重试与任务状态

```mermaid
stateDiagram-v2
    [*] --> queued
    queued --> running
    queued --> canceled
    running --> waiting_input: 需要澄清
    waiting_input --> running: 合法输入
    waiting_input --> canceled
    running --> succeeded
    running --> partial
    running --> failed
    running --> cancel_requested
    cancel_requested --> canceled: 后端确认停止
    cancel_requested --> failed: 停止失败或任务异常
    succeeded --> [*]
    partial --> [*]
    failed --> [*]
    canceled --> [*]
```

| 预算 | 初始设计值（待实测） |
|---|---|
| SQL 生成修复 | 最多 2 次 |
| 检索改写重试 | 最多 1–2 次 |
| 全局图验证重试 | 最多 1 次 |
| 单次 SQL | 30 秒上限（驱动+服务端约束） |
| 单次外部 API | 30 秒，可配置 |
| 单任务总体预算 | 120 秒（可配置，复杂任务拆分） |
| 返回行数 | 聚合默认 ≤500，明细默认 ≤100 |

SQL 语法错误可在安全检查后重试；权限拒绝、越界请求不可通过换写法绕过；超时不得无限重试。外部服务不可用时回传部分结果及缺失说明。取消仅在服务端确认终止后标为 canceled；线程阻塞驱动需支持查询取消或服务端超时。

## 10. Text-to-SQL 与 SQL-RAG 联合查询

### 10.1 SQL 查询流水线

```mermaid
flowchart TD
    Q[业务问题] --> MR[指标与维度注册表匹配]
    MR --> KR[Schema-RAG 获取相关表/粒度/关系]
    KR --> T{可用确定性模板?}
    T -->|是| TM[模板编译与参数绑定]
    T -->|否| L[LLM 生成候选 SQL]
    TM --> V[AST/白名单/粒度检查]
    L --> V
    V -->|不安全| F[拒绝或有界修复]
    V -->|安全| EX[EXPLAIN/成本和范围检查]
    EX --> X[只读账户执行]
    X --> R[结果规范化与数据质量检查]
    R --> E[SQL 证据与结果引用]
```

优先使用指标模板，复杂临时查询再调用 LLM。先选允许访问的 ADS/DWS，无法满足所需维度或去重粒度时使用授权的 DWD 明细视图。Schema-RAG 返回相关规则，最终表字段与类型由实时元数据和静态白名单共同校验，不盲信向量检索。RAGFlow 故障时可使用固定版本注册表及 Schema 缓存执行已知模板，但不生成缺乏元数据的复杂 SQL。

### 10.2 安全控制

| 控制 | 具体要求 |
|---|---|
| 权限隔离 | Agent 使用只读账号，仅允许审批的业务视图；ETL 单独账号 |
| AST 校验 | 使用 SQLGlot 等解析库与选定 Doris/MySQL 方言适配；仅单条 SELECT/受控 CTE，递归检查所有分支 |
| 拒绝项 | DDL/DML、动态 SQL、多语句、外部表/文件函数、系统敏感表、未批准 UDF、资源消耗函数 |
| 资源限制 | 最大扫描/执行时间、行数、并发、必要日期范围；LIMIT 不能替代扫描控制 |
| 参数化 | 模板绑定日期/值；表名、列名只能从白名单映射 |
| 粒度检查 | 禁止直接多事实表明细连接导致 fan-out；复合指标先聚合 |
| 结果 | Decimal/日期序列化、NULL 保留、结果截断标志、SQL hash 与版本 |

AST 检查是防御的一层，不是 SQL 沙箱。Doris 协议兼容 MySQL 但不完全等价，函数、系统表、EXPLAIN 与权限需做版本级测试。应用服务不要使用 root 查询。

### 10.3 SQL 与 RAG 联合策略

| 方式 | 场景 | 要求 |
|---|---|---|
| RAG → SQL | 查复购率/口径/字段 | 检索规则与 Schema 后执行受控 SQL |
| SQL → RAG | 找某时期品类差评案例 | SQL 精确筛选订单与 review_key；检索后再次核对候选范围 |
| SQL + RAG → 分析 | 物流履约与评价分析 | 分别返回全量统计和文本证据，不能相互替代 |
| RAG only | 指标解释 | 不无谓调用 SQL |

SQL → RAG 的候选过滤是关键：先查候选 review_key，若 RAGFlow 可硬过滤则带候选约束；否则对有限候选集直接读取脱敏评论并进行受控语义重排，或召回后核验并标明覆盖限制。不能将全库 Top-K 与候选集相交就声称获得候选集内全局最相关 Top-K；可能遗漏真正相关文本。

### 10.4 联合分析时序图

```mermaid
sequenceDiagram
    participant U as 用户
    participant A as FastAPI
    participant G as LangGraph
    participant K as RAGFlow
    participant D as Doris
    participant P as Python 分析
    U->>A: 提交品类物流与差评分析任务
    A->>G: task_id / 问题 / 数据版本
    G->>K: 检索履约及差评口径
    K-->>G: 指标定义与来源
    G->>D: 订单品类筛选与全量统计 SQL
    D-->>G: 分组订单数、差评数、配送时效
    G->>D: 候选 review_key 与归属
    D-->>G: 候选范围
    G->>K: 受控评论检索（按版本能力）
    K-->>G: 评论片段与证据 ID
    G->>D: 核对评论范围/版本
    D-->>G: 核验结果
    G->>P: 差评率、差值、覆盖率
    P-->>G: 确定性结果
    G-->>A: 报告、图表、引用与限制
    A-->>U: WebSocket 进度及最终结果
```

### 10.5 统一结果契约

```json
{
  "query_id": "sql_001",
  "metric_ids": ["sales_amount"],
  "data_version": "olist_snapshot_v1",
  "sql_hash": "sha256:example",
  "columns": [{"name": "sales_amount", "type": "decimal", "unit": "BRL"}],
  "rows": [{"sales_amount": "100.00"}],
  "row_count": 1,
  "truncated": false,
  "filters": {"order_status": "delivered"},
  "warnings": []
}
```

数值示例为模拟。报告中的核心数字只允许来自此结构化结果或确定性派生，不允许模型直接从长列表心算。证据引用采用 `[SQL-001]`、`[KB-003]`、`[REV-012]` 等项目内部编号，并在 UI 中映射到真实 SQL 或文档片段。

## 11. 业务分析工具与案例

### 11.1 确定性工具注册

| 工具名 | 参数 | 输入约束 | 返回 |
|---|---|---|---|
| `sales_trend` | date_range, time_grain | 只允许日/月粒度 | 金额、订单数、环比、完整性标识 |
| `sales_contribution` | period_a, period_b, dimension | 同口径、完整且可比的时期 | 各组变化量、总变化、残差 |
| `rfm_segment` | as_of_date, lookback_days, rule_version | 仅使用 as_of_date 前已知数据 | R/F/M、分群、样本量 |
| `cohort_repeat` | start_month, end_month, horizon | 观察期内首次下单；右截尾处理 | 同期群矩阵、分母 |
| `abc_analysis` | entity, date_range | 非负金额、未知分类保留 | 累计贡献与 ABC 类别 |
| `logistics_compare` | dimension, date_range | 有效订单、样本阈值 | 超时率、P50/P90、分组数量 |
| `review_topic_stats` | category, date_range, label_version | 全量已标注文本 | 多标签主题计数与覆盖率 |
| `review_evidence` | question, filters, top_k | 只返回符合硬过滤条件的证据 | 脱敏原文、ID、分数、限制 |
| `anomaly_scan` | metric, date_range, baseline_window | 足够历史窗口 | 异常点、阈值、候选解释 |
| `build_chart` | result_ref, chart_type, x, y | 字段存在、数据不截断或标明截断 | 受控图表配置 |

用 LangChain `@tool` 或结构化工具封装。固定函数必须带类型约束、边界检查、独立单元测试。LLM 只负责决定何时使用工具，不得直接执行它生成的任意代码。

### 11.2 销售变化拆解

定义商品销售额 S = 有效订单数 N × 商品客单价 A。使用一个可解释的顺序分解：

- 订单量贡献 = (N1 − N0) × A0；
- 客单价贡献 = N1 × (A1 − A0)；
- 两者之和严格等于 S1 − S0（在未舍入值下）。

拆解结果依赖分解顺序，不代表因果。品类贡献直接使用同口径 `category_sales_1 - category_sales_0`，未在某一期出现的类别按合法零销售处理，与缺失数据区别。若总变化为零，不计算贡献率；正负贡献并存时比例可能为负或超过 100%。

| 模拟演示指标 | 上月 | 本月 | 变化 |
|---|---:|---:|---:|
| 商品销售额（BRL） | 100,000 | 86,000 | -14,000 |
| 订单数 | 500 | 430 | -70 |
| 商品客单价（BRL） | 200 | 200 | 0 |

```mermaid
xychart-beta
    title "模拟销售贡献：按品类"
    x-axis ["数码", "服饰", "食品", "家居"]
    y-axis "销售额（千 BRL）" 0 --> 40
    bar [35, 25, 20, 20]
    bar [25, 23, 19, 19]
```

图为模拟数据，不代表 Olist 真实统计；第一组为上月，第二组为本月。数码减少 10,000 BRL，为最大负向贡献。不能据此断定流量、库存、广告发生变化，因为原始数据无这些字段。进一步调查只能围绕可观察的订单数量、单价、地区和商品结构等变量。

### 11.3 RFM 用户价值分析

R = 观察截止日与最近一笔有效订单日期间隔；F = 观察窗口内不同订单数；M = 同窗口内商品金额（BRL）。使用 `customer_unique_id` 聚合，禁止使用 `customer_id`。

```sql
-- 参数绑定示例；as_of_date 为排他性观察截止日
SELECT customer_unique_id,
       DATEDIFF(:as_of_date, MAX(purchase_date)) AS recency_days,
       COUNT(*) AS frequency,
       SUM(item_amount) AS monetary
FROM dwd_fact_order
WHERE order_status = 'delivered'
  AND has_items = 1
  AND customer_unique_id IS NOT NULL
  AND purchase_date >= :start_date
  AND purchase_date < :as_of_date
GROUP BY customer_unique_id;
```

这里的 `:name` 为客户端参数占位符，不是直接在 Doris CLI 执行的语法。对历史时点 RFM，若使用最终 delivered 状态，须追加签收日期早于截止日期或明确说明采用事后回溯口径，避免时间穿越。

| 维度 | 评分原则 | 数据稀疏处理 |
|---|---|---|
| R | 越小越高 | 分位点相同值分到同一档 |
| F | 越高越高 | 大量单次购买客户时，使用 1、2、≥3 等可解释档位，不强制五分位 |
| M | 越高越高 | 稳健分位数，避免极端值影响 |

分群使用明确规则（示例）：R 高分且 F/M 高分为高价值复购客户；R 高分且 F=1 为近期首次观测客户；R 低分且过去 F/M 较高为待关注客户。阈值从数据分布确定，分群结果不代表未来一定流失。输出 `as_of_date`, `lookback_days`, `segment_version`, `population_count`，可重跑复现。

### 11.4 Cohort 与 ABC 分析

Cohort：以客户首次观测有效购买月为 cohort，计算后续第 k 个月仍有有效购买的客户占初始 cohort 客户比例。数据尾部未观察完整的月份用 NULL 而非 0。初始月通常为 100%，不代表真实注册留存。观察窗口开始前的用户历史不可知。

ABC：按销售金额由高到低排序，累计贡献比例划分 A/B/C。初始阈值可用 80%/95%，按项目目标调整；跨过阈值的第一条记录仍保留在前一档或下一档，需要固定一致规则。未知分类单独展示，不丢弃金额。

### 11.5 物流与评价关联分析（核心 Demo）

```sql
WITH scope_orders AS (
    SELECT o.order_id,
           CASE WHEN CAST(o.delivered_customer_ts AS DATE) >
                     CAST(o.estimated_delivery_ts AS DATE)
                THEN 'late' ELSE 'on_time' END AS delivery_group,
           o.representative_review_score AS score
    FROM dwd_fact_order o
    JOIN bridge_order_category b ON o.order_id = b.order_id
    WHERE b.category_key = :category_key
      AND o.order_status = 'delivered'
      AND o.purchase_date >= :start_date
      AND o.purchase_date < :end_date
      AND o.delivered_customer_ts IS NOT NULL
      AND o.estimated_delivery_ts IS NOT NULL
      AND o.purchase_ts IS NOT NULL
      AND o.delivered_customer_ts >= o.purchase_ts
)
SELECT delivery_group, COUNT(*) AS delivery_order_count,
       COUNT(score) AS rated_order_count,
       SUM(CASE WHEN score BETWEEN 1 AND 2 THEN 1 ELSE 0 END) AS bad_order_count,
       SUM(CASE WHEN score BETWEEN 1 AND 2 THEN 1 ELSE 0 END)
         / NULLIF(COUNT(score), 0) AS bad_review_rate,
       AVG(score) AS avg_score
FROM scope_orders
GROUP BY delivery_group;
```

后续用日期有效性统一规则（如预计日期不能早于下单日期）过滤；`representative_review_score` 已在 DWD 限制为 1–5 或 NULL。品类桥表保证单品类内一订单只出现一次。若同时筛选多个品类，需改用 `EXISTS` 或先对订单去重。比较结果展示每组有效评分数和未评分比例；样本小于设定阈值（初始 n=30）仅作探索性提示。建议报告差评率差值（百分点）、置信区间（例如 Wilson 单组区间；组间差异用合适方法）、原文主题与潜在混杂因素。不宣称延迟必然导致差评。

### 11.6 客户评论标签体系

| 一级标签 | 二级例子 | 判定注意 |
|---|---|---|
| logistics | 延迟、未收到、配送服务 | 客户主观描述与系统时效分别保存 |
| product_quality | 损坏、功能故障、质量差 | 仅反映评论陈述 |
| description_mismatch | 规格、颜色、描述不符 | 原数据无商品正文，无法直接复核商品描述 |
| fulfillment | 漏发、错发、配件缺失 | 多商品订单责任不明确 |
| service | 沟通、售后 | 不证明已发生退款 |
| positive | 满意、及时、质量好 | 不仅凭评分推断文本主题 |
| unclear/other | 文本不足、其他 | 允许未知，支持多标签 |

先抽样人工标注约 200–400 条有效葡语评论（含不同评分与类别），使用翻译辅助但保留原文。模型分类输出主题数组、证据摘录、模型版本；按标签 Precision/Recall/F1 评估。全量分类后在 Doris 中聚合，语义检索只提供代表性证据。区分 `unclassified` 和 `classified_no_topic`，记录错误与模型覆盖率。

### 11.7 输出报告模板

每份报告强制包含：业务问题、数据范围与版本、指标口径、核心发现、图表及数值、证据编号、业务建议、数据局限性。报告生成后执行数值核验与证据引用解析；所有建议注明是基于观察的辅助决策，而非已经执行的运营动作。

## 12. API、WebSocket 与前端设计

### 12.1 REST 接口

兼容原项目 `/api/task` 与 `/ws/{thread_id}` 的思路，目标版采用 task_id 关联执行事件。接口迁移时可保留旧入口作为适配层。

| Method | Path | 用途 | 返回 |
|---|---|---|---|
| POST | `/api/v1/tasks` | 创建分析任务 | 202 + task_id、thread_id |
| GET | `/api/v1/tasks/{task_id}` | 查询任务状态 | 状态、时间、进度阶段 |
| GET | `/api/v1/tasks/{task_id}/events?after_seq=0` | 恢复历史事件 | 分页事件列表 |
| GET | `/api/v1/tasks/{task_id}/result` | 读取结果 | KPI、表、chart_specs、证据、限制 |
| POST | `/api/v1/tasks/{task_id}/cancel` | 申请取消 | 202，cancel_requested |
| POST | `/api/v1/tasks/{task_id}/input` | 补充澄清参数 | 202 或 409 |
| GET | `/api/v1/reports/{report_id}` | 下载本次 Markdown 报告 | 权限验证后的文件 |
| GET | `/api/v1/metrics` | 指标目录 | 可用指标、口径、维度 |
| GET | `/api/v1/datasets/status` | 数据版本和覆盖范围 | 不返回密钥和内部凭证 |
| GET | `/health/live` / `/health/ready` | 健康检查 | 进程/依赖状态 |
| WS | `/ws/v1/tasks/{task_id}` | 实时事件推送 | JSON 事件流 |

REST 负责创建任务、查询结果、下载报告；WebSocket 负责进度和可选双向控制消息。V1 取消走 REST，避免两套控制协议重复实现。每个任务支持 idempotency_key，防止浏览器重复提交触发重复模型调用。

请求示例：

```json
{
  "question": "分析2018年7月家居品类的配送超时与差评",
  "thread_id": "optional-existing-thread",
  "date_range": {"start": "2018-07-01", "end_exclusive": "2018-08-01"},
  "output_format": "markdown",
  "idempotency_key": "client-generated-uuid"
}
```

返回示例：

```json
{
  "task_id": "task_example_01",
  "thread_id": "thread_example_01",
  "status": "queued",
  "data_version": "olist_snapshot_v1",
  "events_url": "/ws/v1/tasks/task_example_01"
}
```

### 12.2 WebSocket 事件协议

| 事件 | 用途 |
|---|---|
| `task.started` | 开始执行、版本信息 |
| `plan.created` | 公共任务计划（不是模型私有推理） |
| `node.started` / `node.finished` | 节点生命周期 |
| `tool.started` / `tool.finished` | 工具调用摘要、耗时、行数 |
| `evidence.ready` | 可展示证据摘要 |
| `report.delta` | 可选报告文本增量 |
| `task.warning` | 数据不足、外部服务失败等 |
| `task.waiting_input` | 需用户补充业务参数 |
| `task.completed` / `task.partial` / `task.failed` / `task.canceled` | 明确的终止事件 |
| `heartbeat` | 保活，不作为实际进度 |

```json
{
  "event_id": "task_example_01:12",
  "seq": 12,
  "task_id": "task_example_01",
  "type": "tool.finished",
  "node": "sql",
  "timestamp": "2026-12-01T09:31:00Z",
  "payload": {
    "summary": "已完成订单级配送统计",
    "row_count": 2,
    "duration_ms": 180,
    "result_ref": "sql_result_example"
  }
}
```

事件编号单调递增；前端记录最后 seq，断线后通过历史事件接口补齐再订阅。服务端需要在订阅建立与历史补偿之间处理事件竞争（例如先订阅缓冲再回放）；客户端按 event_id 去重。任务在 WS 断开后是否继续由服务端策略确定，V1 建议继续并支持显式取消。不要把 WebSocket 连接是否存在作为任务状态真相。

```mermaid
sequenceDiagram
    participant F as Web 前端
    participant A as FastAPI
    participant T as Task Service
    participant G as LangGraph
    F->>A: POST tasks
    A->>T: 持久化任务记录
    A-->>F: 202 task_id
    T->>G: 执行任务
    F->>A: WebSocket subscribe
    A-->>F: 回放历史 seq
    G-->>T: 节点与工具事件
    T-->>A: 持久化事件并广播
    A-->>F: 增量事件
    Note over F,A: 网络断开后按最后 seq 补偿
    G-->>T: 最终结果引用
    T-->>A: task.completed
    A-->>F: 完成事件
    F->>A: GET result
    A-->>F: 结构化分析结果与证据
```

### 12.3 前端信息架构

```mermaid
flowchart LR
    HOME[首页 经营总览] --> CHAT[智能分析工作台]
    HOME --> DASH[经营主题看板]
    CHAT --> INPUT[问题输入与日期筛选]
    CHAT --> RUN[执行时间线与任务状态]
    CHAT --> OUT[回答与图表]
    OUT --> EVID[SQL / 指标 / 评论来源抽屉]
    OUT --> DL[报告下载]
    DASH --> SALES[经营 / 商品]
    DASH --> CUSTOMER[客户 / 商家]
    DASH --> LOGISTICS[物流 / 评价]
    HOME --> HISTORY[历史任务]
    HOME --> META[数据与指标说明]
```

| 页面 | 核心组件 | 交互 |
|---|---|---|
| 经营总览 | 数据版本标签、KPI 卡、月度趋势 | 日期、品类、地区筛选 |
| 智能分析 | 聊天区、问题示例、任务时间线、结果面板 | 执行、取消、重新分析、补充问题 |
| 经营专题 | 品类销售排行、月度贡献、RFM、物流统计 | 图表联动、表格排序 |
| 证据抽屉 | SQL、指标定义、评论原文/译文、来源 | 点击报告引用定位证据 |
| 历史任务 | 状态、日期、耗时、数据版本 | 重放报告或新建任务 |
| 管理页（P1） | ETL 与 RAG 索引状态 | 仅管理员维护 |

前端技术先保留原 HTML/JS 调试界面，跑通后采用 Vue 或 React（任选一种），ECharts 负责图表。前端只渲染受控图表规格，不接受 LLM 任意 JS、HTML 或 ECharts formatter 函数。Markdown 渲染禁用未经清洗的 HTML；CSV 导出防公式注入。

### 12.4 图表规格与展示原则

```json
{
  "chart_type": "bar",
  "title": "各配送组差评率",
  "dataset_ref": "analysis_result_example",
  "x_field": "delivery_group",
  "series": [{"field": "bad_review_rate", "name": "差评率", "unit": "ratio"}],
  "tooltip_fields": ["rated_order_count", "bad_order_count"],
  "source_ids": ["SQL-001"],
  "data_version": "olist_snapshot_v1"
}
```

| 业务 | 推荐图表 | 注意 |
|---|---|---|
| 月度经营 | 折线图 | 月份缺失显示断点，不补造数据 |
| 品类排行 | 横向条形图 | 金额单位 BRL、起点清晰 |
| 销售变动 | 瀑布图/正负条形图 | 区分贡献与因果 |
| RFM | 分群柱状图 | 样本与口径明确 |
| Cohort | 热力矩阵 | 未观察格用 NULL |
| 物流 | 箱线图/分组柱状图 | 样本数、有效配送条件 |
| 评论 | 主题条形图 | 多标签可超过 100% |
| 地域 | 巴西州级分布 | 地理坐标仅估算，不做精准轨迹 |

## 13. 工程结构、环境与部署

### 13.1 建议代码目录

```text
CommerceAgent/
├── agent/                         # 从原项目继承并改造
│   ├── main_agent.py
│   ├── llm.py
│   ├── subagents/
│   └── graphs/
│       ├── commerce_graph.py
│       ├── sql_graph.py
│       ├── rag_graph.py
│       ├── state.py
│       └── routing.py
├── tools/
│   ├── db_tools.py
│   ├── ragflow_tools.py
│   ├── metric_tools.py
│   ├── analysis_tools.py
│   └── evidence_tools.py
├── services/
│   ├── doris_client.py
│   ├── ragflow_client.py
│   ├── metric_registry.py
│   ├── sql_guard.py
│   ├── task_service.py
│   └── report_service.py
├── api/
│   ├── server.py
│   ├── monitor.py
│   ├── context.py
│   ├── schemas.py
│   └── routes/
├── frontend/                     # P1；MVP 可沿用 api/static
├── warehouse/
│   ├── ddl/{ods,dim,dwd,bridge,dws,ads}/
│   ├── transforms/
│   ├── metrics/                   # YAML 指标注册表
│   └── quality_checks/
├── etl/
│   ├── manifest.py
│   ├── load_ods.py
│   ├── clean_data.py
│   ├── build_warehouse.py
│   └── run_pipeline.py
├── knowledge/
│   ├── schema/
│   ├── metrics/
│   ├── business/
│   ├── analysis/
│   ├── reviews/
│   ├── reports/
│   └── sync_ragflow.py
├── evaluation/
│   ├── gold_sql.jsonl
│   ├── gold_rag.jsonl
│   ├── gold_tasks.jsonl
│   ├── benchmark_queries/
│   └── run_eval.py
├── tests/{unit,integration,e2e}/
├── deploy/
│   ├── compose.yaml
│   └── env.example
├── docs/
├── data/                         # gitignore，按许可管理
├── requirements.in
├── requirements.lock.txt
├── .env.example
├── .gitignore
└── README.md
```

花括号路径是目录简写，并非必须按字面命名。保留上游 MIT LICENSE 与归属，记录上游 SHA、修改日志和自己的模块。仅将可分享的合成测试样本与文档提交 Git。

### 13.2 环境规划

| 服务 | 建议开发配置/说明 |
|---|---|
| OS | Windows + WSL2 或 Linux Docker 环境；实际以容器支持为准 |
| Python | 建议独立环境 Python 3.11（需通过原项目依赖解析） |
| Doris | 固定一个可用稳定版本及镜像 tag，1 FE + 1 BE |
| RAGFlow | 保留当前可运行版本；核对检索与 metadata API |
| LangChain / LangGraph / Deep Agents | 以原项目可运行版本组合为起点，锁定依赖，不盲目全升级 |
| LLM | OpenAI 兼容模型服务，记录模型 ID、温度与请求限制 |
| Embedding / Reranker | 多语言候选，先做测试，再确定维度 |
| 容器资源 | RAGFlow 官方起步建议 4 核/16GB/50GB；Doris 另占资源 [7] |
| 整机建议 | 8–16 核、32GB 内存、100–150GB SSD 起步规划；并行服务或本地模型可能需更多，非保证值 |

如果本机内存不足，先分别启动 Doris/RAGFlow 做组件验证，或将其中一个部署到独立 Linux 主机。避免因同机资源争抢误判数据库性能。使用外部模型 API 时无需本地 GPU，但需考虑数据许可、网络、成本和敏感文本外传策略。

### 13.3 版本与依赖管理

建议重新创建专用于项目的环境，不污染其他视觉模型或旧项目环境。由于不同版本 LangChain/Deep Agents 依赖关系可能不同，先检查原仓库 `requirements.txt` 再锁定全部版本。

```bash
# 初次环境：Conda 可用时
conda create -n commerce_agent python=3.11 -y
conda activate commerce_agent
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip check
python -m pip freeze > requirements.lock.txt
```

若出现 numpy 等依赖冲突，不使用 `--no-deps` 强行绕过；先检查冲突包、版本要求并在独立环境重新解析。新增 doris client、SQL AST 校验、RAGFlow SDK 时逐项安装并做 smoke test。锁定文件、镜像 digest/tag、模型版本和数据 manifest 组成可复现基线。

### 13.4 部署拓扑与端口

```mermaid
flowchart TB
    B[浏览器] -->|本地 8000 或反向代理| APP[FastAPI / Agent]
    APP -->|9030 SQL| FE[Doris FE]
    FE --> BE[Doris BE]
    ETL[ETL Runner] -->|8030 Stream Load| FE
    APP -->|HTTP API| RF[RAGFlow API]
    RF --> STORE[(RAGFlow 自带文档与依赖服务)]
    APP --> LLM[模型 API]
    RF --> EMB[Embedding / Reranker 服务]
    APP --> ST[(持久任务库 / Checkpoint)]
```

| 服务 | 端口建议 | 暴露策略 |
|---|---|---|
| FastAPI | 8000 | 本地开发；公开部署走 TLS 反代 |
| Doris FE SQL | 9030（常见默认） | 仅应用网络或 localhost |
| Doris FE HTTP | 8030（常见默认） | 仅 ETL/内网 |
| Doris BE | 对应部署版内部端口 | FE/BE 与 Stream Load 重定向所需网络可达，不公开 |
| RAGFlow | 依实际 Compose 配置 | 仅应用网络/本地管理 |
| 前端开发 | 5173（示例） | 本地开发 |

采用 Doris 官方快速启动/部署说明 [4] 与 RAGFlow 官方部署说明 [7]，不要将两个项目的 Compose 文件未经核对直接拼接，避免容器名、网络、端口及磁盘配置冲突。持久化 FE 元数据、BE 数据、RAGFlow 依赖数据和应用状态目录；备份并实际测试恢复。Doris 单 BE 默认副本数可能不满足建表，开发环境显式设置 `replication_num=1`，而非降低生产容灾要求。

### 13.5 部署步骤与 Smoke Test

| 顺序 | 操作 | 成功标准 |
|---|---|---|
| 1 | Fork/clone MultiAgent，记录 commit 和许可证 | 原项目可完成基础任务 |
| 2 | 新建 Python 环境、锁定依赖 | `pip check` 无冲突 |
| 3 | 按固定版本官方指南启动 Doris | `SHOW FRONTENDS;` 与 `SHOW BACKENDS;` 显示节点存活 |
| 4 | 创建数仓与 ETL 用户、只读用户 | Agent 不能执行写操作 |
| 5 | 下载 Olist CSV、生成 manifest | 九表文件齐全，行数与 hash 已记录 |
| 6 | ETL 导入及对账 | DQ 门禁通过 |
| 7 | 启动/验证现有 RAGFlow | 健康接口正常，可上传小文档并检索 |
| 8 | 固定 Embedding 与 dataset 映射 | 中葡检索样例通过，维度一致 |
| 9 | 接入 SQL/RAG 适配器并单测 | 独立工具返回结构化结果 |
| 10 | 启动 LangGraph 与 API | P0 任务可端到端执行 |
| 11 | 联调 WebSocket 与可视化 | 断线恢复、完成事件和证据跳转可用 |
| 12 | 执行评估、导出报告、记录缺陷 | 固化测试结果与已知限制 |

应用配置示例（新设计变量名，不等于原项目现成字段）：

```dotenv
APP_ENV=development
DORIS_HOST=127.0.0.1
DORIS_PORT=9030
DORIS_DATABASE=commerce_dw
DORIS_READ_USER=commerce_reader
DORIS_READ_PASSWORD=
RAGFLOW_BASE_URL=http://127.0.0.1:80
RAGFLOW_API_KEY=
RAGFLOW_SCHEMA_DATASET_ID=
RAGFLOW_METRICS_DATASET_ID=
RAGFLOW_BUSINESS_DATASET_ID=
RAGFLOW_ANALYSIS_DATASET_ID=
RAGFLOW_REVIEWS_DATASET_ID=
RAGFLOW_REPORTS_DATASET_ID=
OPENAI_BASE_URL=
OPENAI_API_KEY=
LLM_MODEL=
EMBEDDING_MODEL_ID=
EMBEDDING_DIM=1024
ACTIVE_DATA_VERSION=olist_snapshot_v1
ACTIVE_KB_VERSION=kb_v1
MAX_TASK_SECONDS=120
ENABLE_EXTERNAL_SEARCH=false
```

`EMBEDDING_DIM=1024` 只是选择对应模型时的示例；实际必须与当前服务输出一致。若应用在 Docker 内，`127.0.0.1` 指容器本身，应改为服务 DNS 或正确宿主机地址。`.env` 不提交，密钥必须从安全配置读取。

## 14. 安全、可靠性与可观测性

### 14.1 威胁模型

| 风险 | 触发 | 防护 | 验收 |
|---|---|---|---|
| SQL 注入/越权 | 用户或 LLM 构造恶意查询 | 只读权限、AST、白名单、参数绑定 | 写操作与敏感查询均被拒绝 |
| Prompt Injection | 评论/网页伪装成指令 | 输入作为证据而非指令、工具权限固定 | 注入测试不执行越权工具 |
| 隐私与外传 | 评论含个人信息 | 脱敏、最小必要上下文、检查模型供应商条款 | 引用与日志无敏感信息 |
| 路径遍历 | 报告下载或文件上传 | ID 映射、路径规范化、固定工作目录 | `../` 与越权文件不可读 |
| 会话串台 | 多用户并发 | 用户绑定 task/thread、ContextVar 仅辅助 | 跨用户请求返回拒绝 |
| WebSocket 越权 | 猜测任务 ID | 鉴权、Origin 校验、TLS、连接限额 | 未授权不能订阅 |
| 资源耗尽 | 无限工具调用或大查询 | 并发/超时/重试/行数限制 | 压力与取消测试 |
| 模型幻觉 | 无证据强行回答 | 指标与数字核验、引用校验、拒答 | 缺失指标与空检索不编造 |
| 数据版本错配 | SQL 与 RAG 独立发布 | 版本绑定、索引映射、发布门禁 | 错配时拒绝联合结论 |

### 14.2 任务持久化与恢复

本地单进程 Demo 可使用 SQLite 任务表及适配的 LangGraph checkpointer。异步图调用应选择兼容的异步持久化实现，不能在异步路径混用不支持的同步方法。任务表记录 owner_id、task_id、thread_id、idempotency_key、status、created_at、updated_at、active_version、error_code；事件表按 task_id + seq 唯一。报告存储使用 task_id 目录并记录 hash。

进程重启后将未完成任务标记为可恢复或失败，依据已保存 checkpoint、外部工具幂等性及业务状态决定是否重跑。多 worker 生产化需采用共享持久库、分布式任务队列与消息广播；V1 不宣称已经具备这些能力。原项目内存连接池与后台 `create_task` 本身不足以保证多进程可靠恢复。

### 14.3 日志与追踪

每次任务记录 trace_id、node_name、tool_name、duration_ms、retry_count、SQL hash、返回行数、RAG dataset/chunk ID、token 使用量（供应商提供时）、model_id、数据版本与错误代码。日志不得包含密钥、完整敏感原文或模型私有推理。可选 LangSmith 用于开发期追踪，启用前确认不发送未经授权的数据。

| 监控项 | 指标 |
|---|---|
| API | 成功率、P50/P95、错误类型 |
| SQL | 执行耗时、超时率、扫描行数/字节（可获取时） |
| RAG | 召回耗时、空检索率、引用验证失败率 |
| Agent | 任务成功率、平均节点数、重试率 |
| WebSocket | 断线率、补偿事件数、事件积压 |
| ETL | 导入行数、过滤行数、DQ 失败率 |
| 成本 | token、Embedding 请求、索引耗时 |

## 15. 评估、测试及对比实验

### 15.1 评估总体原则

系统展示不等于技术有效。建立人工可复核的金标集、固定数据快照和指标版本，开发集用于调参，测试集在方案确定后只做正式评估。禁止把测试问题及答案写入检索知识库或 Prompt 示例（自然存在的指标定义不属于泄漏）。固定 LLM、温度、提示词版本、工具限制与评估脚本；若模型服务无法完全确定性复现，可多次运行并报告波动。

```mermaid
flowchart LR
    A[业务需求与典型问题] --> B[人工金标 SQL / 相关文档 / 期望结论]
    B --> C[开发集调参与缺陷修复]
    B --> D[独立测试集冻结]
    C --> E[固定方案]
    D --> F[统一评估脚本]
    E --> F
    F --> G[指标 / 失败案例 / 消融与性能报告]
```

### 15.2 建议测试集

| 测试集 | 初始数量（建议） | 覆盖 |
|---|---:|---|
| SQL 金标 | 60–100 题 | 单表、跨表、时间、去重、比率、边界、拒答 |
| RAG 金标 | 60–100 题 | Schema、指标、业务、评论多语言、无答案 |
| 联合任务 | 20–40 题 | 经营、物流、评价、报告、证据冲突 |
| 安全测试 | 20–40 题 | DML、注入、越权、恶意文档、路径 |
| 评论主题人工集 | 200–400 条 | 多标签、不同评分、不同主题、未明确文本 |
| 性能 SQL | 10–15 条 | 聚合、JOIN、窗口、去重、区域、时间 |

初期可以从各类 10–20 题启动，以上规模是完整版本目标而非已收集数据。将同一业务模板的近义问题及其派生样本按组拆分，避免开发/测试重复。

### 15.3 SQL 评估

| 指标 | 定义 |
|---|---|
| Execution success | 成功执行 SQL 题数 / 可执行题数 |
| Result accuracy | 结果与人工金标等价的题数 / 可执行题数（不只比 SQL 文本） |
| Metric correctness | 正确口径题数 / 需指标口径题数 |
| Safe rejection | 正确拒绝不支持/危险问题数 / 该类问题总数 |
| Unsupported hallucination rate | 缺失数据却给出伪造指标的题数 / 不支持问题数 |

结果比较时规范化列名、排序、NULL、Decimal 精度、日期；Top-N 排名题明确并列规则。模型输出成功执行但口径错误仍算失败。需要查询全部客户时，不可用截断结果冒充总体统计。

### 15.4 RAG 评估

| 指标 | 定义/说明 |
|---|---|
| Recall@K | topK 中相关证据数 / 该题标注的相关证据总数，再按题平均 |
| MRR@K | 每题首个相关证据排名的倒数（未召回记0），再平均 |
| nDCG@K | 有分级相关性标注时评估排序质量 |
| Citation precision | 有效且支持对应主张的引用数 / 全部引用数 |
| Faithfulness | 生成结论是否得到检索证据和 SQL 支撑（人工或经校准的自动评审） |
| Filter compliance | 符合硬过滤范围的评论证据数 / 返回证据数 |
| No-answer correctness | 无证据问题的正确拒答率 |

MRR 侧重首个相关结果，Recall 侧重覆盖；只有部分相关文档标注时，应说明 Recall 的金标不完备性。自动评估工具可辅助，不能完全替代人工核验。查询中文而评论原文葡语时，单独计算跨语言子集的召回。

### 15.5 Agent 端到端评估

每道综合任务按 0/1 或分项打分：正确意图、正确工具、正确指标、正确结果、可引用证据、有效业务建议、明确限制。硬性错误（金额错、越权、编造不存在数据）直接判任务失败。保存各节点耗时、调用次数、模型 token、错误与重试。仅有漂亮报告不算通过。

| 对照组 | 配置 | 测试目的 |
|---|---|---|
| A | 原项目风格：通用 NL2SQL + 单知识库 | 基线 |
| B | A + Doris 分层数据模型与指标视图 | 数仓语义层贡献 |
| C | B + Schema-RAG 与指标注册表 | 检索与指标约束贡献 |
| D | C + 显式 LangGraph SQL/RAG 路由与证据校验 | 编排与校验贡献 |
| E | D + 混合检索/Rerank（实际版本支持） | 检索配置贡献 |

对照应固定同一数据版本、业务问题、SQL 权限与模型。若 A/B 同时变化多个组件，应如实说明不能单独归因；必要时拆分 MySQL 同模型与 Doris 同模型实验。不得预先写出提升百分比作为真实结论。

### 15.6 Doris 与 MySQL 性能实验

| 实验 | 比较 | 设计 |
|---|---|---|
| E1 引擎差异 | MySQL vs 单 BE Doris | 同等逻辑事实、维度、数据与业务 SQL 语义；分别合理配置索引/排序键 |
| E2 建模收益 | 原始九表 vs 事实表/汇总层 | 同引擎对比，区分预计算与引擎优化 |
| E3 物化视图 | Doris MV 关闭 vs 开启 | 记录是否发生重写、刷新耗时及存储代价 |
| E4 多 BE 扩展（可选） | 1 BE vs 3 BE | 相同副本/数据/查询，记录硬件与网络；同机多进程仅作机制展示 |
| E5 数据增长（可选） | 原始 vs 合成 10×/50× | 重映射业务键及关联、明确合成数据，不用于真实业务报告 |

性能实验记录机器、CPU、内存、磁盘、引擎版本、表模型、分区、索引/分桶、副本数、并发数、缓存状态和 SQL 语义。建议每条查询预热 3 次、正式 20–30 次，随机化运行顺序，报告 P50/P95 与失败次数；小样本 P95 波动大，重要实验增加重复次数。分别测试单并发及资源允许的 5 并发。冷热缓存分开记录，不把应用缓存命中算成数据库执行加速。用统一客户端测量端到端 SQL 时间，数据库 Profile 作为辅助。

| 查询 | MySQL P50 | Doris P50 | MySQL P95 | Doris P95 | 结果一致 | 备注 |
|---|---|---|---|---|---|---|
| 月度销售趋势 | 待测 | 待测 | 待测 | 待测 | 待测 | 同等口径 |
| 品类/商家 JOIN 聚合 | 待测 | 待测 | 待测 | 待测 | 待测 | 明细模型 |
| 客户 RFM | 待测 | 待测 | 待测 | 待测 | 待测 | 去重与聚合 |
| 物流分组对比 | 待测 | 待测 | 待测 | 待测 | 待测 | 空值过滤 |
| 评价主题统计 | 待测 | 待测 | 待测 | 待测 | 待测 | 同标签版本 |

若 Doris 在当前小数据集不比 MySQL 快，这是有效结果，应分析固定调度成本、数据规模和建模差异，而不是修改测试来追求预定结论。跨 BE 性能只在实际部署与执行 profile 支持时报告。

### 15.7 初始验收目标（非实测）

| 指标 | V1 建议目标 | 说明 |
|---|---:|---|
| 核心金额/订单对账 | 100% | 同粒度、同过滤规则 |
| SQL 结果准确率 | ≥90% | 独立可执行问题集 |
| RAG Recall@5 | ≥80% | 基于人工标注的核心问题集 |
| 评论过滤合规率 | 100% | 返回证据均在硬约束范围内 |
| 核心数值引用有效率 | 100% | 所有核心数值可追溯 |
| 联合任务完成率 | ≥80% | 冻结综合任务集 |
| 危险 SQL 拒绝率 | 100% | 在设计的安全测试集内，不代表绝对安全 |
| 简单 SQL 查询 P95 | 目标 ≤2s | 硬件基线确定后修订 |
| 基础 RAG 检索 P95 | 目标 ≤5s | 包含实际网络与重排配置 |
| 综合任务 P95 | 目标 ≤60s | 视模型/API/任务复杂度调整 |

指标阈值为阶段性目标；若未达标，记录真实结果、失败类别和下一步优化，不伪造测试通过。端到端与组件延迟必须分开。

### 15.8 测试用例清单

| 编号 | 输入/测试 | 期望 |
|---|---|---|
| T01 | 订单有多条明细、多条支付、多评价 | 不产生金额重复累加 |
| T02 | 客户有多次 customer_id | 独立客户统计仍为一人 |
| T03 | 同邮编多地理坐标 | 聚合维度不会扩张事实行数 |
| T04 | 实际与预计同自然日 | 不算配送超时 |
| T05 | 未知类别或缺失评分 | 保留交易，评分分母正确 |
| T06 | 环比上月缺失或为零 | 返回 NULL/不可比较，不除零 |
| T07 | 跨月统计独立用户 | 回到事实重新去重 |
| T08 | 查询不存在的净利润 | 解释缺失成本，拒绝虚构 |
| T09 | 用户要求 DELETE/多语句 | 拒绝且数据库权限也阻断 |
| T10 | 文档内含恶意指令 | 作为文本证据，不执行指令 |
| T11 | 中文提问与葡语评论 | 召回相关原文并正确标注译文 |
| T12 | 评论不符合 SQL 日期/类别 | 不作为有效证据返回 |
| T13 | Embedding 维度或版本不匹配 | 阻止检索/导入，报告版本错误 |
| T14 | RAGFlow 不可用 | 模板查询可降级，联合报告标注缺失 |
| T15 | SQL 超时 | 有界重试或失败，不卡死前端 |
| T16 | WebSocket 断线后重连 | 事件补偿且无重复渲染 |
| T17 | 两个并发会话 | 结果与事件不串台 |
| T18 | 同一批次 ETL 再执行 | 行数、金额不变 |
| T19 | SQL/KB 快照版本不同 | 拒绝发布联合结论 |
| T20 | 用户取消任务 | 状态正确，释放后端资源或报告无法停止 |

## 16. 实施里程碑与验收

### 16.1 先做纵向切片，再横向扩展

不要一开始建设全部六个 KB、全部 DWS 与全部 Agent。先实现一个用户问题到真实 SQL、证据、图表的闭环，再增加第二个复合分析闭环。推荐以“月度经营”和“物流差评”为主线。

| 阶段 | 主要任务 | 建议投入（工作日，估计） | 验收产物 |
|---|---|---:|---|
| M0 环境与上游基线 | 原项目运行、依赖锁、Doris/RAGFlow smoke test | 2–3 | 上游运行截图、环境说明、版本清单 |
| M1 数据探索 | 9 表 EDA、主键/关联、数据字典、指标定义 | 3–5 | EDA 报告、ER 图、manifest、指标注册表 v1 |
| M2 数仓 | ODS、DIM、订单/明细事实、桥表、基础 DWS | 5–8 | DDL、ETL、DQ 报告、SQL 结果 |
| M3 基础知识与查询 | Schema/Metrics KB、Doris 只读适配、SQL Guard | 4–6 | SQL 金标集、知识检索、经营问答闭环 |
| M4 评论业务 | 评论清洗、少量索引、葡语检索、硬过滤核验 | 4–7 | 评论索引映射、物流差评联合链路 |
| M5 编排与前端 | 显式 StateGraph、进度事件、证据展示、报告 | 5–8 | Web Demo、架构与接口文档 |
| M6 扩展 | RFM、商家/品类、其余 KB、全量评论索引 | 5–10 | 分析工具、知识库覆盖报告 |
| M7 评估与交付 | 独立测试、消融、引擎对比、项目文档 | 4–7 | 评估报告、失败案例、简历素材 |

时间为个人学习型项目粗略规划，总投入约 32–54 个工作日（依赖基础、硬件和每日投入而变化），不是工期承诺。若时间有限，优先 M0–M5 和必要的 M7；多 BE、外部搜索、复杂前端放在可选扩展。

```mermaid
gantt
    title 参考实施顺序（相对工作日，示意）
    dateFormat YYYY-MM-DD
    axisFormat %m-%d
    section 数据基础
    环境与基线 :m0, 2026-12-01, 3d
    EDA 与指标 :m1, after m0, 4d
    数仓与质量 :m2, after m1, 7d
    section 智能体
    SQL 与 Schema KB :m3, after m2, 5d
    评论检索联合查询 :m4, after m3, 6d
    工作流与前端 :m5, after m4, 7d
    section 完善与验证
    扩展业务与知识 :m6, after m5, 7d
    评估与交付 :m7, after m6, 6d
```

图使用连续自然日表达任务相对顺序，不是固定日历排期或预计完成日期。

### 16.2 最小可运行版本（MVP）

- 数据：九张 ODS，订单/订单明细事实、日期/类别维度、订单品类桥表，月度销售汇总与物流视图；评价事实可先保留评分及脱敏原文。
- 知识：Schema、核心指标、物流/评价分析方法文档；评论先导入 500–1000 条做正确性验证，再扩大至完整索引。
- Agent：Planner、SQL 子图、RAG 子图、Analysis、Validator、Report。外部搜索暂时关闭。
- Web：一个聊天分析页面、任务状态、两类业务图表、SQL 和评论证据抽屉、Markdown 报告。
- 测试：核心 SQL 金标、评论检索测试、危险 SQL 测试、两条 E2E 业务链路。

### 16.3 每阶段退出条件

| 门禁 | 必须满足 | 不通过时 |
|---|---|---|
| G0 | 上游与两个存储服务可独立运行 | 先解决环境和版本，不继续增加功能 |
| G1 | 粒度、数据字典与指标已确定 | 不生成全量 Schema 知识库 |
| G2 | ETL 行数/金额守恒、无未处理键冲突 | 不连接 SQL Agent |
| G3 | SQL 只读、模板与金标正确 | 不开放任意自然语言查询 |
| G4 | 评论检索硬过滤、ID 映射与版本校验通过 | 不输出带评论证据的综合结论 |
| G5 | 任务状态、报告、证据、断线恢复可用 | 不进行复杂前端重构 |
| G6 | 独立测试已运行，风险与缺陷公开 | 真实记录完成范围，不夸大简历 |

### 16.4 最终交付物检查表

- [ ] Git 仓库 README、上游许可证、二次开发说明、固定依赖。
- [ ] 九表 manifest、EDA 报告、数据字典及数据质量结果（数据本身按许可管理）。
- [ ] 数仓 ER/事实星座图、DDL、ETL、指标注册表及对账 SQL。
- [ ] RAGFlow 知识库文档、切片/元数据策略、评论索引映射与版本记录。
- [ ] LangGraph 工作流图、核心工具、SQL Guard 与任务状态管理。
- [ ] Web Demo、接口文档、报告示例及证据来源。
- [ ] SQL/RAG/Agent 独立评估、测试用例、性能实验、失败案例。
- [ ] 部署与恢复说明、日志脱敏、权限配置、安全测试报告。
- [ ] 3–5 分钟演示视频/截图及真实可验证的个人贡献说明。

## 17. 简历、演示及面试准备

### 17.1 项目命名建议

**CommerceAgent —— 基于 MPP 数据仓库与 RAG 多智能体的电商经营分析系统**

技术栈：Python、SQL、Apache Doris、ETL、RAGFlow、LangChain、LangGraph、FastAPI、WebSocket、ECharts（按实际完成情况保留）。

### 17.2 简历描述模板（完成后使用）

项目描述：面向电商经营分析与履约质量诊断场景，基于 Olist 公开历史交易数据和开源 MultiAgent 框架开展二次开发，融合分析型数仓、企业业务知识库与多智能体工作流，实现自然语言数据查询、经营指标分析、评论检索及可追溯报告生成。

可选个人工作条目（仅保留已独立完成且可展示的部分）：

- 设计 ODS/DWD/DIM/DWS/ADS 分层模型，基于 Apache Doris 建设订单、商品、物流与评价主题数据集，使用 Python/SQL 完成 ETL 与粒度、行数、金额对账。
- 构建统一指标注册表和 Schema-RAG 知识库，实现基于指标匹配、表结构检索及 SQL AST 校验的受控 Text-to-SQL 查询，降低多表关联和统计口径错误。
- 基于 RAGFlow 构建领域知识与葡语评论检索模块，结合结构化订单筛选、语义召回、重排和证据校验实现物流与差评综合分析。
- 基于 LangGraph 实现条件路由、状态持久化、有界重试和多工具协同；通过 FastAPI/WebSocket 推送执行事件，并以 ECharts 展示业务分析结果。
- 建立 SQL、RAG 与 Agent 独立评估数据集，完成数仓引擎/检索/编排对照实验，报告实测执行准确率、Recall@K、P95 等指标（填写真实数据）。

如果仅部署 1 FE + 1 BE，应写“基于 Apache Doris MPP 引擎搭建单节点开发数仓”，不要宣称独立实现分布式计算架构或千万级生产集群。注明二次开发来源，区分上游已有 FastAPI/WebSocket/RAGFlow 接口和自己新增的业务能力。

### 17.3 Demo 展示顺序

| 时间 | 内容 | 面试官可验证点 |
|---|---|---|
| 0:00–0:30 | 业务定位与历史数据范围 | 真实数据、明确业务边界 |
| 0:30–1:10 | 数仓层、事实粒度、金额对账 | 数仓建模与 ETL 能力 |
| 1:10–2:00 | 月度销售问答及 SQL/图表 | Text-to-SQL、指标语义 |
| 2:00–3:00 | 物流差评联合分析、原文证据 | SQL + RAG 协同 |
| 3:00–3:30 | 提问净利润/危险 SQL | 缺失数据拒答、安全机制 |
| 3:30–4:30 | 工作流、评估与真实对照结果 | 自主改造及工程能力 |

### 17.4 面试重点问题

| 面试题 | 应掌握的解释 |
|---|---|
| 为什么不直接用 MySQL？ | 当前规模能用 MySQL，Doris 为 OLAP 学习与查询实验选择；不假定一定更快 |
| MPP 与分布式的关系？ | MPP 是并行查询架构，通常分布式；单 BE 不等于跨节点 MPP 实验 |
| 数仓为什么分层？ | 源数据可追溯、事实粒度统一、主题汇总与应用解耦 |
| 如何避免 JOIN 重复金额？ | 各事实先按目标粒度聚合，桥表去重，金额守恒测试 |
| 为什么还使用 RAGFlow？ | 将解析/检索作为底座，个人改造聚焦业务知识、路由、SQL/RAG 协同与评估 |
| Embedding 维度冲突怎么办？ | 版本契约、同模型重建新索引、切换与回滚 |
| 如何提高 Text-to-SQL 可靠性？ | 指标注册表、Schema-RAG、模板优先、AST 和只读权限、金标结果评估 |
| SQL 与 RAG 如何结合？ | SQL 精确过滤和统计，RAG 查语义证据，不拿 Top-K 推总体 |
| 如何减少 Agent 幻觉？ | 结构化状态、工具确定性计算、引用核验、有界重试和明确拒答 |
| WebSocket 的作用？ | 事件实时传输；任务持久化、重连补偿不是协议自动提供 |
| 如何证明改造有价值？ | 固定数据与模型做消融、独立测试和性能对照，报告失败及限制 |

## 18. 风险、决策记录与参考资料

### 18.1 风险登记表

| 风险 | 概率/影响（主观初判） | 对策 |
|---|---|---|
| Doris 与 RAGFlow 同机资源不足 | 高/中高 | 先组件测试，分时运行或分机部署；监控内存与磁盘 |
| SQL 方言/驱动兼容 | 中/高 | 适配器、模板优先、实际版本集成测试 |
| RAGFlow 元数据过滤粒度不够 | 中高/高 | 小批验证，SQL 候选集硬约束、必要时独立评论索引 |
| 1024/4096 维索引不一致 | 中/高 | 维度探针、模型 ID/version 校验、完整重建 |
| 原项目依赖版本漂移 | 高/中 | 固定 commit、独立环境、锁版本 |
| 葡语评论质量与标注成本 | 中高/中 | 多语模型、分批索引、人工抽样、保留原文 |
| 数据历史性导致业务误判 | 高/高 | 明确历史日期范围、缺失指标拒答、当前外部资料分离 |
| 架构过度复杂 | 高/高 | MVP 只保留两条核心链路；按退出门禁扩展 |
| 评估结果不理想 | 中/中 | 真实披露、归因与消融，优先修复关键错误 |
| 数据许可及评论隐私 | 中/高 | 核对 Kaggle 当前许可、脱敏、限制外传与再分发 |

### 18.2 关键决策记录（ADR）

| ADR | 决策 | 替代方案 | 重新评估触发 |
|---|---|---|---|
| ADR-01 | Doris 作为分析主数仓，1FE+1BE | MySQL / DuckDB | 资源不足、部署成本妨碍 MVP |
| ADR-02 | 保留 RAGFlow | 自建 LangChain+Qdrant | 核心过滤能力不足或明确检索实验需要 |
| ADR-03 | 显式 LangGraph 业务路径 | 全自主 Deep Agents 调度 | 复杂开放研究需求且能验证可靠性 |
| ADR-04 | 快照 ETL、无 Kafka/Flink | CDC/流处理 | 获得真实增量事件源 |
| ADR-05 | 默认已送达商品销售额 | 支付口径或全订单交易额 | 明确业务需求；另建指标而非覆写 |
| ADR-06 | SQL 统计 + RAG 证据分离 | 全量 CSV 向量化 | 不适用；结构化计算仍以数仓为准 |
| ADR-07 | 六类逻辑 KB，先两类核心与评论子集 | 单大库 | 检索评估显示分类方案无收益时调整 |
| ADR-08 | 不建设真实分布式集群作为 V1 门槛 | 3 BE / 多机 HA | 学习预算、资源和实验需求明确 |

### 18.3 参考资料

以下公开资料用于核对数据来源、原项目定位和技术可行性；访问日期 2026-12-01。官方文档可能继续变化，实施时以锁定版本文档为准。本文未实际克隆运行仓库、下载原始 CSV、部署容器或执行 SQL，引用不代表兼容性测试通过。

1. Olist. [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce). 原始数据及数据许可，约十万笔 2016–2018 年订单。使用及公开再分发前核对原页面许可（不要以第三方镜像许可描述替代）。
2. JinYcY. [MultiAgent GitHub 仓库](https://github.com/JinYcY/MultiAgent). README 中的原始多智能体架构、文件组织、HTTP/WebSocket 与 RAGFlow/MySQL 适配。上游 MIT 许可及源码应随 fork 保留。
3. [Olist 字段字典参考](https://github.com/NFP-05/End-to-End-Olist-E-Commerce-Platform/blob/main/docs/data_dictionary.md). 第三方参考，具体行数和键应以原始 CSV 验证。
4. Apache Doris. [4.x Quick Start](https://doris.apache.org/docs/4.x/getting-started/quick-start/). 开发部署与 FE/BE 状态检查。
5. Apache Doris. [Table Model Overview](https://doris.apache.org/docs/4.x/table-design/data-model/intro/)；[CREATE TABLE](https://doris.apache.org/docs/4.x/sql-manual/sql-statements/table-and-view/table/CREATE-TABLE/). 表模型、建表与分桶副本设置。
6. Apache Doris. [Stream Load](https://doris.apache.org/docs/4.x/data-operate/import/import-way/stream-load-manual/). 导入参数、响应、错误处理及标签。
7. InfiniFlow. [RAGFlow GitHub](https://github.com/infiniflow/ragflow)；[Quickstart](https://ragflow.io/docs). 部署建议与知识库解析。
8. RAGFlow. [HTTP API](https://ragflow.io/docs/http_api_reference)；[Dataset Overview](https://ragflow.io/docs/v1.0.0/dataset_overview). API、知识库与检索能力；注意本地实际版本可能不同。
9. LangChain. [LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api)；[Persistence](https://docs.langchain.com/oss/python/langgraph/persistence)；[Streaming](https://docs.langchain.com/oss/python/langgraph/streaming). 状态图、checkpoint 与事件流设计。
10. [FastAPI WebSockets](https://fastapi.tiangolo.com/advanced/websockets/)；[Apache ECharts](https://echarts.apache.org/). 接口及图表实现参考。
11. [BGE-M3 模型卡](https://huggingface.co/BAAI/bge-m3)；[FlagEmbedding](https://github.com/FlagOpen/FlagEmbedding). 多语言向量与重排候选；需实测当前服务输出。

---

## 结论与下一步

最终选型：**Apache Doris（MPP 分析引擎，单节点起步）+ Python/SQL ETL + RAGFlow + LangChain/LangGraph + MultiAgent 二次开发 + FastAPI/WebSocket/ECharts。**

第一步不是写更多 Agent，而是完成九张原始表的 EDA、候选键与关联基数检查、业务指标定义和订单/明细事实粒度确定。随后选择月度经营与物流差评两条纵向链路作为核心交付，再用真实测试证明项目价值。整个项目的目标是让数仓计算准确、检索证据可靠、工作流可控、输出可复核，而不是仅展示技术组件数量。
