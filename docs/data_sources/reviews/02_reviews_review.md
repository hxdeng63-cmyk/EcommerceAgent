# DS-02 独立真实性审批（增量复审）

审查者：**dsh-flash / native flash**（沿用 yijing 绑定 MiniMax-M3.1-Flash），会话 `session-cb29e111-7926-459f-96d0-f8ee600fce68`，job `hub-2-mx603tva`（job 标识据 root HANDOFF.md:35 对本次第 02 项复审派发的记载；会话标识与本进程 `DSH_SESSION_ID` 环境变量一致）。本人未参与采集、加工或退修——采集/网上检索/退修由 dsh-pro 承担，root 负责协调与放行。时间：2026-12-02T18:50+08:00。依据：`docs/data_sources/review_policy.md`。

**判定：pass。** R1、R2 两项退修均已修正，且经本次**独立重算**（源级 + 产物级）复核通过；无剩余阻断项。root 可在其门禁核对后启动第 03 项。

## 审查历史

| 审查 | 判定 | 审查者 | 范围 |
|---|---|---|---|
| DS-02-review-1 | fail | `/root/approve_02_reviews` | 独立全量加工复核通过；两处正式说明/统计台账失真须修正 |
| DS-02-review-2 | pass | dsh-flash（native flash） | 增量真实性复审：只核对初审锁定项未变 + R1/R2 修正的独立重算与产物级复核；不重做 190MB 全量验证 |

## 1. 文件指纹核对（本次独立计算 SHA256/字节）

初审锁定的输入与产物**逐字节未变**，可直接引用初审的全量检查结论：

| 路径 | 字节 | SHA256 | 相对初审 |
|---|---:|---|---|
| data/processed/olist_reviews/reviews_context.jsonl | 190,333,318 | `97765bc5ea24dc7abd960ae6109c006983e2a32cc24b7ae4a176732555cb7e50` | 未变 |
| data/processed/olist_reviews/review_key_source_map.jsonl | 19,732,863 | `8b8095fbe1d7206a35ad6bd7f35242b0aeff94d649534e715cb7d67a2a84a85b` | 未变 |
| data/processed/olist_reviews/qa_samples.jsonl | 24,592 | `52f5c9c623793a061c1122ae65692e5ca5a4bd6a0c9ed6e45626f0592a978a44` | 未变 |
| metadata/acquisition.json · kaggle_api_view.json · kaggle_page.html | 740 / 17,017 / 13,595 | `461166ee…` / `6b850992…` / `dc1e7544…` | 未变 |
| big_data 六表（reviews/orders/customers/order_items/products/translation） | — | 见初审 inputs 台账 | 全部未变 |
| scripts/data_collection/02_reviews.py | 36,722 | `afefdd261ebee0eb3249c4f076eb369b1739118573028e63927fe4e6d079f06f` | **已变更**（初审 `58782816…`） |
| data/processed/olist_reviews/validation_report.json | 19,425 | `9632ffedb3b9eab7af46f59901da52ae93fd5ca091bcbb233d763dc08b02d0ee` | **已变更**（初审 `bd03df68…`） |
| docs/data_sources/items/02_reviews.md | 9,703 | `5d4124e50501bf989e23a4d090de0dc3a59fc5a3cd9bcd48e3cf3f3a8461a033` | **已变更**（初审 `9a8d8b65…`） |
| docs/data_sources/catalog.json | 19,389 | `5818d60cf8548652daf4d19d302ddda85896bc17111e6f41d8397cb9a68b9cd9` | **已变更**（共享目录，含 DS-02 条目修正） |

本窗口（初审 15:41:04 之后）仓库内仅 DS-02 范围文件被改动：脚本 15:43:49 → 三个 JSONL 15:45:14–15:45:16（重跑后字节相同）→ validation_report.json 15:45:16 → catalog.json 15:46:33 → 02_reviews.md 15:47:03。另有 root 于 18:46–18:47 更新 review_policy.md / checklist.md / HANDOFF.md（协调与分工文件，非 DS-02 数据，未被本审批改动）。**未把 190MB 全文送入模型**，未下载官方 CSV，未运行任何会重写提交的脚本模式。

## 2. R1 复核：多商家订单评论分布（源级独立重算 + 产物级复核）

独立脚本（标准库 csv，仅写系统临时目录）从 `olist_order_items_dataset.csv` 按 order_id 聚合 distinct seller_id，再从 `olist_order_reviews_dataset.csv` 统计每个订单的评论行数：

| 每单评论行数 | 多商家订单数（源级实测） |
|---:|---:|
| 0 | 14 |
| 1 | 1,251 |
| 2 | 12 |
| 3 | 1 |

多商家订单 **1,278**；其中有评订单 **1,264**；其上评论行 **1,278**（1251×1 + 12×2 + 1×3 = 1,278）。两个 1,278 分母不同、属巧合，非"每单一评"。

产物级独立复核（流式读 reviews_context.jsonl，仅统计）：`seller_ids>1` 的输出行恰 **1,278**，涉及 **1,264** 个订单，其订单上评论行分布 **1,251/12/1**（与源级 1,251/12/1 一致，另 14 单无评因而无输出行）；单订单评论行数最大值 **3**，不存在"每单一评"结构；源 99,224 行 = 主 JSONL 99,224 行 = 映射 99,224 行、review_key 全唯一（重复 0）——即文档所称的无扇出依据（**每条源评论/review_key 恰一行输出**）真实成立。文档 §6 引用的多商家订单 `b18dcdf73be66366873cd26c5724d1dc` 实测 2 sellers / 4 item rows / **仅 1 行输出**。

**一致性**：validation_report.json 键 `joins.items_aggregation.multi_seller_review_distribution_from_source`（histogram 14/1,251/12/1、with_reviews 1,264、total 1,278、coincidence_note）、`fanout_note`、catalog `coverage.multi_seller_review_distribution_from_source` 与 `coverage.no_fanout_check`、文档 §6 三处数值与口径**全部一致**；"每单一评"仅以显式否定形式出现（`不是『每单一评』`）。**R1 已关闭。**

## 3. R2 复核：订单时间列逐列计数（两种粒度独立重算）

源级独立重算（datetime.fromisoformat 严格解析，空白=missing、非空不可解析=invalid）：

| 时间列 | orders 源表粒度（分母 99,441） | 评论上下文粒度（分母 99,224） |
|---|---|---|
| order_purchase_timestamp | valid 99,441 / 缺 0 / 非法 0 | valid 99,224 / 缺 0 / 非法 0 |
| order_delivered_carrier_date | valid 97,658 / 缺 1,783 / 非法 0 | valid 97,468 / 缺 1,756 / 非法 0 |
| order_delivered_customer_date | valid 96,476 / 缺 2,965 / 非法 0 | valid 96,359 / 缺 2,865 / 非法 0 |
| order_estimated_delivery_date | valid 99,441 / 缺 0 / 非法 0 | valid 99,224 / 缺 0 / 非法 0 |

**与报告新增两键逐值相符**：validation_report.json `joins.orders.orders_timestamp_parse_counts_orders_granularity_99441` 与 `joins.orders.review_context_timestamp_counts_reviews_granularity_99224`，并附 `granularity_note`（两粒度分母不同、不互相混用）；catalog `coverage` 同名两键亦逐值相符。产物级复核：主 JSONL 中 order_delivered_carrier_date 为 null 的行 **1,756**、order_delivered_customer_date 为 null 的行 **2,865**、另两列 null **0**，与报告及源级重算三方一致；`timeliness` delay/duration 各 null 2,865 亦符。

**脚本只读审阅**（未执行）：`02_reviews.py` L399–408 用 `parse_ts(orders[col])` 从源 orders 表得 orders 粒度计数并留存非法订单集合；L458–486 以匹配订单的日期逐评论行累计 ctx_missing/ctx_invalid（评论上下文粒度）；L679–684、L698–704 将两粒度计数与分布写入报告字典，L739 落盘 validation_report.json——**确为源计算并持久化，非硬编码**。文档 §5 现只声明实际交付范围并给出报告键名，不再声称未交付的逐行 flag；记录级 flags 实际为 `review_id_duplicated / full_duplicate_row / review_id_conflict_group / order_matched / customer_matched`，时间缺失以 NULL 表达，未虚构示例。**R2 已关闭。**

## 4. 报告/文档/目录日期与数值一致性

- 文档所称 "validate-only 复跑校验时刻 2026-12-02T15:44:05+08:00" 与 validation_report.json `source.download_strategy_used[0].validated_at` **一致**（该次运行的来源证据恢复时刻）；报告 `generated_at=2026-12-02T15:45:16+08:00` 与三个 JSONL 的落盘时刻（15:45:14–15:45:16）一致，两者相差为该次运行写入 190MB 产物的耗时，非冲突。获取时刻 15:23:42/43（acquisition.json）与校验时刻分开记录，文档表述准确。
- 目录 DS-02 条目 `verification_date`=2026-12-02、`status`=ready_for_review、`coverage` 各数值与 validation_report.json 一致；`time_range.context_dates` 已改为"缺失按列计数置 NULL"（与实际交付相符）。
- 独立复核报告与目录其余关键数值：评分分布 11,424/3,151/8,179/19,142/57,328；有标题 11,566、有正文 40,950、双缺 56,537；PII 掩码 `[url]`×3、`[phone]`×5、`[email]`×0、`[cpf]`×0，涉 6 行；金额 null 行 759；未匹配订单 0；QA 样本 12 条（6 完整上下文 / 4 多商家 / 2 空文本）——**全部与报告、目录、初审一致**。
- 目录条目独立 hash（canonical：sort_keys + 紧凑分隔符 + UTF-8）：DS-02 = `a1a88d248b2706af605a7d8d3ad2b944ac9c5c2472961856125ebfe3d26c4959`；DS-01 = `4a5448f37eafdedda0dfff01730422a7c79e67fa4596fc924bd2fbb8577ba9a3`；catalog.json 整文件 = `5818d60cf8548652daf4d19d302ddda85896bc17111e6f41d8397cb9a68b9cd9`（19,389 字节）。初审记录的旧值 `9c28211ec6d0096aac9f5b45b1096c804e0346529ed1ccd3013fe55911682000` 对应修正前条目（其规范化方式未在初审中声明，故不做跨版本数值比对；实质变化以第 2/3 节逐值核对为准）。

## 5. 来源与许可（未变 hash 范围内引用初审独立核查）

三个 metadata 文件字节未变，故初审"匿名打开官方页面 + 官方 datasets/view API、HTTP 200、id 55151、version 2、lastUpdated 2021-10-01T19:08:27.97Z、CC BY-NC-SA 4.0、creatorName=Francisco Magioli 与组织发布者分开记录"的独立核查结论可直接沿用。本次另行直接读取已保存 API 响应（非引用报告）核对文档所引字段：title/id/ref/currentVersionNumber/lastUpdated/licenseName/ownerName/ownerRef/creatorName 全部相符。许可记录仍为条件转述（署名、非商业、相同方式共享），**不构成任何用途的授权保证**；本项未下载归档，输入以六表 hash 台账锁定。

## 6. 第 01 项保护

初审记录的 13 个受保护文件本次逐个重算 SHA256，**全部与初审/DS-01 最终审批一致**（含 order_items/orders/sellers 三表、01 脚本、01 文档、01 报告与 metadata、ZIP、抽取 CSV、01 审批记录 `2ade8811…`）。共享目录仅 DS-02 条目与共享字段变化；DS-01 条目 coverage 数值与其自身未变报告仍逐值相符，未因本次退修而改变。未重审第 01 项全数据。

## 7. 备注（非阻断，不影响本次资料真实性）

1. 文档 §9.3 与目录 limitations_summary 的措辞"均按 NULL/flag 记录"：产物记录级并无独立的逐行时间 flag 字段（缺失时间以 `order_context.*`/`timeliness.*` 的 null 表达）。相关计数（22 单缺译、2,865 行缺送达）已真实交付并经独立重算，建议后续把措辞收紧为"按 NULL 记录"，以免被读作存在未交付的逐行 flag。
2. 文档 §3"已连续两次 `--validate-only` 复跑"：复跑次数本身无运行日志留痕，无法独立复核；其实质结论（重跑后三个 JSONL 字节不变）已由本次哈希核对独立证实。材料性低。
3. 脚本的 `--validate-only` 仍会重写全部产物（报告与三个 JSONL），名称易被误解为只读校验；审批者不应就地执行。属工程改进建议。
4. 报告 `files_inventory` 按设计不含自身 hash（避免自引用），当前哈希以本审批记录为准。

## 8. 边界与未执行的检查

- 未重新下载官方 CSV、未重新联网核验 Kaggle 页面/API（metadata 字节未变，按规则引用初审已独立核查的证据）。
- 未重做 190MB 主 JSONL 的逐字段全量重建（字节与初审完全一致，可引用初审全量结论）；本次仅流式做结构/质量聚合复核，未将正文送入模型。
- **未执行** `scripts/data_collection/02_reviews.py` 的任何模式（任何模式都会重写提交产物）。
- 未验 Doris/RAGFlow 入库、Embedding、下游流程；未验证其余五表与官方新下载的逐字节比对；未扩展为所有未来异常分支的审计。
- 本审批只写 `docs/data_sources/reviews/02_reviews_review.md` 与同名 `.json`；未修改源文件、提交产物、catalog、checklist、HANDOFF 或业务代码；未启动第 03 项。