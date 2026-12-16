# CommerceAgent 数据采集与真实性审批清单

按用户于 2026-12-02 给定顺序执行。按最新分工，采集、网上检索和修正由 dsh-pro 的原生 pro 通道执行，独立审批优先 dsh-flash；flash 不可用时，用户已明确授权改用另一个独立 dsh-pro 会话继续审批，无需再次确认。root 负责分派、跟进和验收门禁；只有审批通过才开始下一项。执行代理不能审批自己的成果。当前 pro 通道沿用已配置的 yijing / glm-5.3-flash，不改动用户模型绑定。第 01 项既有独立审批历史保留，新分工从第 02 项复审生效。

## 执行与审批规则

执行状态依次为待执行、执行中、待独立审批、通过；审批发现缺失时退回修正，来源或实际产物无法核实时记录阻塞。链接、网页说明和预期行数不能代替已下载文件、实际计算及来源证据。

每项保存原始来源及获取时间、文件大小与 SHA256、真实内容/字段检查、复现脚本或命令、使用条件、关联方法及局限。审批 subagent 独立检查原始来源和本地文件，重算关键统计，保存审批记录；未通过的项目不勾选、不启动后续项目。

用户已确认第 08 项范围：先依据现有 MySQL 临时验证库及真实 SQL 结果生成 Schema 与指标文档，明确标注 Doris 待实施；不把设计稿 DDL 当作已建数仓结果。Doris 为最终目标的决策保持有效。

## 用户清单

| 顺序 | 任务 | 当前状态 | 独立审批 |
|---|---|---|---|
| 01 | 下载 Olist Marketing Funnel 两张 CSV，验证 seller_id 关联覆盖率 | 通过 | approve_01_marketing_funnel 最终 pass，保留两次 fail 历史 |
| 02 | 提取原始客户评论，清洗并关联真实订单上下文 | 通过 | dsh-flash 最终 pass，DS-02-review-2，保留初审 fail |
| 03 | 收集 Olist 官方帮助中心文档，优先物流、订单、商品与服务，记录版本 | 通过 | [独立 pro 最终 pass](reviews/03_help_center_review.md)，DS-03-review-2，保留初审 fail |
| 04 | 收集 2018 年卡车司机罢工资料，建立历史事件专题知识库 | 通过 | [独立 pro 最终 pass](reviews/04_truck_strike_review.md)，DS-04-review-3，保留三轮记录 |
| 05 | 下载 Webshoppers 2017–2018 年报告，建立同期行业基准资料 | 通过 | [独立 pro 最终 pass](reviews/05_webshoppers_review.md)，DS-05-review-2，保留初审 fail |
| 06 | 整理巴西消费者保护法规，按条款、业务主题与有效期组织 | 通过 | [独立 pro 最终 pass](reviews/06_consumer_law_review.md)，DS-06-review-4，保留三轮 fail |
| 07 | 收集 TIC Domicilios 调查资料，覆盖支付、消费、物流及投诉 | 通过 | [独立 pro 最终 pass](reviews/07_tic_domicilios_review.md)，DS-07-review-4，保留三轮 fail |
| 08 | 根据实际建设结果生成数据库 Schema 与指标文档 | 通过 | [独立 pro 初审 pass](reviews/08_schema_metrics_review.md)，DS-08-review-1，保留非阻断记录问题 |
| 09 | 采集巴西政府投诉数据，核对字段、授权及匿名化要求 | 通过 | [独立 pro 最终 pass](reviews/09_government_complaints_review.md)，DS-09-review-3；完整 2017 / 2018H2，保留旧件与审批历史 |
| 10 | 使用经验证的 SQL 结果建设真实业务分析案例库 | 通过 | [独立 pro 初审 pass](reviews/10_analysis_cases_review.md)，DS-10-review-1，三案例 SQL/统计独立复现 |

## 当前任务

第 01–10 项当前版本均已独立 pass，退修历史保留。第 08 项实库 DDL、字段、精确计数及 7 条指标 SQL 已独立复现；注册表空字段、清单自引用旧 hash/重复条目和文档数量笔误等非阻断问题保留在审批记录。第 09 项补采完整 2017 文件经 review-3 独立通过：524,499 条完整记录、38 列、全年 12 个月连续、零残行/无效日期；2018H2 348,544 条完整记录保持不变。旧截断件/收据保留为 excluded/forensic，不作统计分母。第 10 项三案例已在 MySQL/SQLite 独立复现。

目录顶层审批汇总已与十份当前 reviews 对齐；[root 收尾记录](runtime/leader_closeout_status.json)仅核对门禁、引用和版本保护，不替代独立真实性审批。原 V1.0 技术方案保持原件，实施进展另见[技术方案同步记录](../../技术文档/技术方案同步记录.md)。资料准备通过不代表 Doris 分层数仓、六库统一接入或 Agent 端到端验收完成。

当前十项产物独立审批通过 10/10。下一阶段补齐 M0 环境与版本基线、M1 九表完整画像，再推进最小 Doris 数仓及月度经营/物流差评两条在线链路。
