# 数据源条目 02 — Olist 原始客户评论（清洗与订单上下文关联）

> 状态：`ready_for_review`（待独立审批，不自行标 approved）。核验日期：**2026-12-02（Asia/Shanghai）**。
> 所有数字为 scripts/data_collection/02_reviews.py 实测结果；证据路径均真实存在。

## 1. 来源核验

| 项 | 结果 | 证据 |
|---|---|---|
| canonical 页面 | https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce | metadata/kaggle_page.html（快照，HTML 动态内容致整页 hash 随抓取变化） |
| 官方 metadata API（匿名） | GET https://www.kaggle.com/api/v1/datasets/view/olistbr/brazilian-ecommerce → HTTP 200 application/json、17,017 字节；title="Brazilian E-Commerce Public Dataset by Olist"、id=55151、ref=olistbr/brazilian-ecommerce、**version 2**、lastUpdated 2021-10-01T19:08:27.97Z、**licenseName=CC BY-NC-SA 4.0**、ownerName=Olist、ownerRef=olistbr；creatorName=Francisco Magioli（数据集创建者，与组织发布者口径分开记录） | metadata/kaggle_api_view.json |
| 发布者 | Organization **Olist**（org olistbr，dataset id 55151） | 页面 JSON-LD creator + API ownerName/ownerRef |
| 获取/校验时刻 | 获取 2026-12-02T15:23:42+08:00（acquisition.json）；validate-only 复跑校验时刻 2026-12-02T15:44:05+08:00（R1/R2 修正后）——两者分开记录 | metadata/acquisition.json、validation_report.json |
| 下载说明 | **本项未下载该数据集**：评论输入是项目既有只读九表内文件（big_data/olist_order_reviews_dataset.csv），内容级比对以输入 hash 台账为准；官方下载端点仅在 canonical_urls 记录未使用 | validation_report.json source |

## 2. 输入台账（只读，SHA256/字节/行数实测）

| 输入 | 字节 | SHA256（前缀） | 行数 |
|---|---:|---|---:|
| olist_order_reviews_dataset.csv | 14,451,670 | `012b61c7593e34f5…797d7`（全值见报告） | 99,224 |
| olist_orders_dataset.csv | 17,654,914 | `8df58ef3d2d7e994…9ecf` | 99,441 |
| olist_customers_dataset.csv | 9,033,957 | `983a422239e1712d…883d2` | 99,441 |
| olist_order_items_dataset.csv | 15,438,671 | `0bc4d068c4fe38cb…e279` | 112,650 |
| olist_products_dataset.csv | 2,379,446 | `3e6569628a17fbc7…8aa9cc` | 32,951 |
| product_category_name_translation.csv | 2,613 | `a81f0d1f27b27e72…86278` | 71 |

## 3. 复现命令

```powershell
.\.venv\Scripts\python.exe scripts\data_collection\02_reviews.py                # 联网核验来源 + 全量构建
.\.venv\Scripts\python.exe scripts\data_collection\02_reviews.py --validate-only # 不联网，来源证据本地恢复
```

已连续两次 `--validate-only` 复跑（最近一次 2026-12-02T15:44:05+08:00，修正 R1/R2 后）：来源元数据（许可/发布者/版本）保留，获取时刻（15:23:42+08:00，见 metadata/acquisition.json）与校验时刻分离，核心统计逐项一致；三个 JSONL 重跑后 SHA256 与初审提交值逐字节相同（reviews `97765bc5…`、映射 `8b8095fb…`、样本 `52f5c9c6…`）——加工数据未因汇总修正而变化。环境：Python 3.12.2 / pandas 3.0.1（复用 01 脚本经审批验证的脱敏/hash/提取函数，未改动 01 文件）。

## 4. review_key 与重复处理（不随机丢记录）

- **review_key = `rk_012b61c7593e34f5_<6位逻辑序号>`**（源文件 SHA256 前 16 位 + 按文件顺序 0 起计序号），可重算；映射文件 `review_key_source_map.jsonl` 逐行保存 review_key→review_id/order_id/序号/重复标记。
- 实测：**99,224 源行 → 99,224 输出行（1:1，排除 0 行）**。
- review_id distinct **98,410**；重复行 **1,603**（789 个重复 id）；789 个 id 全部跨多个订单（即同一 id 出现在不同 order_id 上），**789 个均为同 id 不同内容的冲突组**；完全重复行（全列一致）**0**。
- 处理：全部保留，每源行独立 review_key，仅打标（review_id_duplicated / full_duplicate_row / review_id_conflict_group），未合并、未丢弃。

## 5. 清洗规则与实测

- 规则：Unicode NFC；去首尾空白；`\r\n`→`\n`；连续空格/制表符折叠；**不做翻译/主题/情感推断**。
- 文本存在性：有标题 **11,566** 行、有正文 **40,950** 行、**双缺 56,537 行**；空正文仅表示无文本，**不当中性情感**（字段 note 与样本类 empty_text_not_neutral 显式声明）。
- PII 脱敏（正则内建，`subn` 实计替换次数；顺序 url→email→cpf→phone）：**url×3、phone×5、email×0、cpf×0，共 6 行含脱敏**；输出为 `[url]/[email]/[cpf]/[phone]` 标记，原文不出本脚本、不发送模型。
- 评分：分布 **1★11,424 / 2★3,151 / 3★8,179 / 4★19,142 / 5★57,328**（合计 99,224）；missing 0、invalid 0。
- 时间：评价两时间列 **99,224 全部可解析**（0 缺失、0 非法）。**订单四时间列逐列解析计数已持久化到报告**（两种粒度分母不同、不混用）：orders 源表粒度（99,441 行）——下单 0 缺 / 交承运 **缺 1,783** / 实际送达 **缺 2,965** / 预计 0 缺，四列非法均 0；评论上下文粒度（99,224 行）——对应缺失 **1,756 / 2,865**，非法均 0（报告键 `orders_timestamp_parse_counts_orders_granularity_99441` 与 `review_context_timestamp_counts_reviews_granularity_99224`）。缺失/非法时间置 NULL，不补造日期。
- 待加工字段：`translation/topics/complaint_category` 显式 null（本项不做 Embedding/LLM 分类/RAGFlow 上传）。

## 6. 订单上下文关联（无扇出）

先按 order_id 聚合 order_items，再接订单/客户/商品类别：

| 项 | 实测 |
|---|---|
| reviews 中 distinct order_id | 98,673 |
| 行匹配订单 / 未匹配 | **99,224 / 0**（orders 总数 99,441） |
| 无 items 的订单 | 775（其评论上下文 seller/product/category 为空列表、金额 null） |
| items 聚合 | 98,666 订单消费 112,650 行；单订单最多 21 行 |
| 多商家订单 | **1,278**；其上评论 **1,278 行**——两数相同纯属巧合。源表直算分布（退修 R1）：**14 单 0 评 / 1,251 单 1 评 / 12 单 2 评 / 1 单 3 评**（有评订单 1,264；报告键 `multi_seller_review_distribution_from_source`）。**无扇出证据 = 每条源评论/review_key 恰一行输出（99,224=99,224=99,224），不是"每单一评"** |
| 主 JSONL 无扇出复核 | 行数 99,224；seller_ids>1 的行恰为 1,278 |
| 类别翻译缺口 | 22 个订单（products 类别缺译，计数留痕不臆造） |
| 客户关联 | 99,224 全部匹配（customer_id→customers）；州/城市/邮编前缀均为字符串保真 |
| 金额 | 每单 price/freight 以 Decimal 求和后字符串保真（如样例 `418.70`） |

上下文字段：订单状态、下单/承运/实际/预计送达日期、客户州/城市/邮编、评分、源评价两时间、seller_ids/product_ids/categories_en·pt 列表、item_rows、金额合计；`attribution_note` 声明订单级评价**不归责**具体 seller/product/category。

**时间口径**：`delay_calendar_days` = 实际送达日 − 预计送达日（自然日，正=迟到），**96,359** 行可算 / **2,865** 行缺端点置 NULL；`delivery_duration_hours` = 实际送达 − 下单（秒→小时，3 位小数），同样 96,359 / 2,865。

## 7. 交付物（均在 data/processed/olist_reviews/）

| 文件 | 说明 | 字节 | SHA256（前缀） |
|---|---|---:|---|
| reviews_context.jsonl | 全量 99,224 行，每 review_key 一行：脱敏文本+订单上下文+flags | 190,333,318 | `97765bc5ea24dc7a…7e50` |
| review_key_source_map.jsonl | review_key→源行映射 | 19,732,863 | `8b8095fbe1d7206a…a85b` |
| qa_samples.jsonl | 确定性抽检 12 行：6 完整上下文 + 4 多商家 + 2 空文本（样本内文本截断 200 字符，仅样本如此；无未匹配行故该类为空） | 24,592 | `52f5c9c623793a06…a44` |
| validation_report.json | 统计/质量台账（清单不含自身 hash） | 见文件 | 由外部审批记录保存 |
| metadata/ | kaggle_page.html、kaggle_api_view.json、acquisition.json | — | 见报告清单 |

抽检证明（qa_samples.jsonl + 主文件复核）：多商家订单 `b18dcdf73be66366873cd26c5724d1dc` 2 sellers/4 item rows 仅 1 行输出；脱敏样例如 `Me ligue [phone]`、`…loja americana, no site mostra ser preto [url] …`。

## 8. 许可记录（不含用途保证）

来源标示许可 **CC BY-NC-SA 4.0**（页面 JSON-LD 与官方 API 一致）。条件为署名、非商业、改编再分发相同许可共享；本地研究、引用、再分发、知识库全文收录等每一具体用途是否满足条件需按行为与目的分别核验，本条目不构成任何用途的授权或合规保证。

## 9. 局限

1. 来源核验为元数据级（页面 JSON-LD + 官方 view API）；本项未下载归档做内容级比对，输入以九表 hash 台账锁定。
2. 789 个跨订单重复 review_id 的成因数据不支持解释，仅计数标记，不编造。
3. 22 个订单类别缺译、2,865 行送达时间缺失：均按 NULL/flag 记录，不补造。
4. 订单级粒度限制：多商家/多品类订单的评价不能归责到具体实体。
5. 页面 HTML 动态内容整页 hash 随抓取变化，稳定元数据字段以 API+JSON-LD 双源核对一致为准。
6. 待加工字段（翻译/主题/投诉分类/Embedding）为 null，属后续轮次工作。

## 10. 审批

- 执行代理：ds-pro/pro worker（本会话，即第 01 项原执行会话）。
- 状态：`ready_for_review`，等待 root 另派独立审批；不进入第 03 项。复审可先核对 §2/§7 hash，再以 §3 命令复现重算 §4–§6。
