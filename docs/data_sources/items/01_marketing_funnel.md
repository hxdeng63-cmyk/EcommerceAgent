# 数据源条目 01 — Olist Marketing Funnel

> 状态：`ready_for_review`（待独立复审；DS-01-review-1 判 fail 退修，本版为修正后重新提交，不自行标 approved）。
> 核验日期：**2026-12-02（Asia/Shanghai）**。所有数字为 scripts/data_collection/01_marketing_funnel.py 实测结果。
> 修正说明（对应审批退修项）：R1 观察窗口三口径分列；R2 validate-only 恢复来源证据；R3 删除许可保证；R4 删除调研误引；R5 签名参数脱敏；R6 补官方匿名 metadata API 证据；R7 反向覆盖显式化。

## 1. 来源与在线核验

| 项 | 核验结果 | 证据 |
|---|---|---|
| canonical 页面 | https://www.kaggle.com/datasets/olistbr/marketing-funnel-olist | metadata/kaggle_page.html 快照（HTML 动态内容致整页 hash 随抓取变化；稳定元数据字段与独立审批方新抓页面逐字段一致） |
| 官方结构化 metadata API（匿名） | GET https://www.kaggle.com/api/v1/datasets/view/olistbr/marketing-funnel-olist → HTTP 200、application/json、11,920 字节；返回 title/id=78342/ref=olistbr/marketing-funnel-olist/currentVersionNumber=2/licenseName=CC BY-NC-SA 4.0/lastUpdated=2018-11-16T14:00:20.677Z/ownerName=Olist/ownerRef=olistbr；**响应 SHA256 `78352ad314ba56c8ed3ddb852836a11e9638ee1e81a5de8fba4485e0225e4827` 与独立审批方保存的响应逐字节一致**。API 另记 creatorName=Andre Sionek（数据集创建者）与组织发布者 Olist 口径并存，两者区分记录 | metadata/kaggle_api_view.json |
| 匿名下载端点 | https://www.kaggle.com/api/v1/datasets/download/olistbr/marketing-funnel-olist → HTTP 200 → storage.googleapis.com 对象路径 `/kaggle-data-sets/78342/179673/bundle/archive.zip`（持久化记录已脱敏：仅存主机/路径与查询参数名，签名取值不入盘，R5） | metadata/download_http_headers.json |
| 发布者 | Organization **Olist**（Kaggle org `olistbr`，dataset id 78342） | 页面 JSON-LD `creator` + API `ownerName/ownerRef` |
| 版本 | **version 2**，dateModified/lastUpdated 2018-11-16T14:00:20.677Z（页面 JSON-LD 与 API 两个独立官方面一致）；GCS Last-Modified 2019-10-12 | metadata/kaggle_page.html、kaggle_api_view.json |
| 许可 | **CC BY-NC-SA 4.0**（https://creativecommons.org/licenses/by-nc-sa/4.0/ ）——来源标示名称与链接，条件见 §7 | 页面 JSON-LD + API `licenseName` |
| 官方说明 | 8k Marketing Qualified Leads（接触请求窗口 2017-06-01~2018-06-01，**从总量随机抽样**）；真实数据、匿名化且抽样；官方声明可经 `seller_id` 与 Brazilian E-Commerce Public Dataset 关联 | 页面 JSON-LD description 原文（快照内） |
| 大小声明 vs 实际 | JSON-LD contentSize **284,562 bytes** = 实际归档字节数 **284,562** ✓；API totalBytes 875,188 = 两 CSV 字节和（703,836+171,352）✓ | validation_report.json `source.integrity_checks` |

获取方式：官方匿名下载端点与官方匿名 metadata API，均未使用凭据/cookie，未接受新条款，未绕过 CAPTCHA，未使用镜像或合成替代，未保存错误页为 CSV。本次退修未重复下载归档（原件 hash 未变，引用 DS-01-review-1 官方逐字节比对结论）。

## 2. 交付文件与哈希（SHA256）

| 文件 | 字节 | SHA256 |
|---|---|---|
| raw/marketing-funnel-olist.zip（原始归档，与审批方独立下载逐字节相同） | 284,562 | `d476efe8d16ab267ce10535859ed3dd2d6e186bbb50c9d405a1e7bc05c200171` |
| extracted/olist_marketing_qualified_leads_dataset.csv | 703,836 | `5537753b7549ce4068e52e2402c29f2773c5375fc0575520ae8f3f301f666573` |
| extracted/olist_closed_deals_dataset.csv | 171,352 | `1433f402d8fff00ca167579de641d9525f6e846368958c166f699ef1b0c31f3d` |
| metadata/kaggle_page.html（快照，动态内容） | 12,849 | `3c1c5b6c06049254116e977bebe07b114981cea2a15e33ba5d4db13503192192` |
| metadata/kaggle_api_view.json（官方 API 原始响应） | 11,920 | `78352ad314ba56c8ed3ddb852836a11e9638ee1e81a5de8fba4485e0225e4827` |
| metadata/download_http_headers.json（已脱敏） | 1,375 | `d7c0dcf7cf0fcc6644effd116db0402a95223e51f2813a824edbd932029e481c` |
| metadata/archive_listing.json | 159 | `f6f0eae10ffdeb803a3c4d6e18e2b68e1f2e188da5aca8e9bc84f282c236b017` |

归档恰含上述两个 CSV。R5 清洗说明：download_http_headers.json 曾持久化 GCS 临时签名查询值（X-Goog-Credential/X-Goog-Signature 等），已就地移除取值、仅保留参数名与主机/路径；脚本此后持久化前一律脱敏（URL 查询值不入盘、响应头白名单），文件内 `sanitized_at` 与原 `fetched_at` 分离。报告自身 hash 不入 files_inventory（避免自引用），由审批记录保存。

## 3. 复现命令

```powershell
# 采集 + 全量验证（联网刷新元数据；已存在归档/CSV 时不重复下载）
.\.venv\Scripts\python.exe scripts\data_collection\01_marketing_funnel.py
# 仅本地校验（不联网；来源证据自本地已保存官方快照恢复，获取时刻与校验时刻分离）
.\.venv\Scripts\python.exe scripts\data_collection\01_marketing_funnel.py --validate-only
```

环境：Python 3.12.2 / pandas 3.0.1 / requests 2.32.5。修复后已连续执行 `--validate-only` 两次，validation/joins 数字不变，source 的 page_metadata/jsonld/integrity_checks/metadata_api 均保持完整（R2 复验通过）。

## 4. CSV 实测（排除表头的记录数）

### olist_marketing_qualified_leads_dataset.csv — 8,000 行

- 字段（4）：`mql_id, first_contact_date, landing_page_id, origin`
- 候选键：`mql_id` 8,000/8,000 唯一（0 空值、0 重复）→ 可作主键
- 空值：`origin` 60；其余列 0
- 日期范围：`first_contact_date` 2017-06-14 → 2018-05-31（落在官方声明窗口内）；`landing_page_id` distinct 495

### olist_closed_deals_dataset.csv — 842 行

- 字段（14）：`mql_id, seller_id, sdr_id, sr_id, won_date, business_segment, lead_type, lead_behaviour_profile, has_company, has_gtin, average_stock, business_type, declared_product_catalog_size, declared_monthly_revenue`
- 候选键：`mql_id` 与 `seller_id` 各 842/842 唯一 → 二者均 1:1；`sdr_id` distinct 32、`sr_id` distinct 22
- 空值偏多字段：`has_company` 779、`has_gtin` 778、`average_stock` 776、`declared_product_catalog_size` 773、`lead_behaviour_profile` 177、`business_type` 10、`lead_type` 6、`business_segment` 1
- 日期范围：`won_date` 2017-12-05 02:00 → 2018-11-14 18:04

CSV 实际字段以本节实测清单为准。

## 5. 关联覆盖（全部分母显式，方向记法 X_to_Y = 「X 中出现在 Y」，分母恒为 X）

### mql_id：线索 ↔ 成交

| 分母 | 值 |
|---|---|
| leads 行数 / distinct mql_id | 8,000 / 8,000 |
| deals 行数 / distinct mql_id | 842 / 842 |
| 成交 mql_id 匹配到线索（deals→leads 反查完整性） | **842 / 842 = 100%** |
| 未匹配成交 mql_id | 0 |
| 无成交的线索 | 7,158 |
| deals 行数 / leads 行数 | 842/8,000 = 10.525%（样本内行数比，**不是线索成交率定义**） |

### seller_id：三个分母分开声明

| 分母 | 定义 | 值 |
|---|---|---|
| A | closed deals 非空 seller_id distinct | **842** |
| B | big_data/olist_sellers_dataset.csv distinct | **3,095** |
| C | big_data/olist_order_items_dataset.csv distinct | **3,095**（B=C 经独立重算证实） |

| 方向（JSON 字段名） | 分子/分母 | 结果 |
|---|---|---|
| A→B 成交商家在 sellers 表（`A_to_B_…matched_pct_of_A`） | 380/842 | **45.1306%** |
| A→C 成交商家有 order_items（`A_to_C_…matched_pct_of_A`） | 380/842 | **45.1306%** |
| A→B/A→C 未匹配（`unmatched_pct_of_A`） | 462/842 | **54.8694%** |
| B→A 原商家被营销成交覆盖（`B_to_A_…marketing_coverage.matched_pct_of_B`） | 380/3,095 | **12.2779%** |
| C→A items 商家被营销成交覆盖（`C_to_A_…matched_pct_of_C`） | 380/3,095 | **12.2779%** |
| B→C 原 sellers 在 items 有交易（`B_to_C_…presence_only`，**仅出现率，非营销覆盖**） | 3,095/3,095 | 100% |
| C→B items 商家在 sellers 表（`C_to_B_…matched_pct_of_C`） | 3,095/3,095 | 100% |

机器可读字段名与上表一一对应（validation_report.json `joins.seller_coverage`）。调研结论"并非所有成交商家都能匹配原始交易数据"经实测证实：462/842（54.8694%）的成交商家在本项目订单快照中无任何记录；380 个有交易的成交商家全部同时存在于 sellers 表。

### 关联订单规模（matched = 成交商家 ∩ order_items，380 家）

- 关联 order_items 行数：5,044；distinct 订单：**4,512**（orders 关联无缺失）
- 订单状态（按订单去重）：delivered 4,457、shipped 41、canceled 8、invoiced 6
- 关联订单购买时间：2018-01-24 19:13:01 → 2018-08-29 14:52:00
- 每商家 items 行数：min 1 / median 5 / max 578

只读基线文件哈希见 validation_report.json `joins.input_files_read_only`（sellers 174,703 B/3,095 行；order_items 15,438,671 B/112,650 行；orders 17,654,914 B/99,441 行；与审批记录一致）。

## 6. 时间一致性（口径全部显式）

定义：首次可观察销售 = 该 seller 在 order_items→orders 关联后的最早 `order_purchase_timestamp`（数据快照内的首笔，不代表平台真实首单）。won→首销、联系→won 天数均为**完整24小时向下取整**（floor）。分母除特别注明外 = 380 家有交易的成交商家。

| 指标 | 值 |
|---|---|
| won_date ≤ 首次可观察销售 | 380/380 |
| won_date > 首次可观察销售（异常） | 0 |
| won→首销 floor 天数 | min 3 / median 44 / max 220 |
| 首次联系 → won floor 天数（380 家） | min −2 / median 10 / max 369 |
| 联系→won 逆序（异常） | 1 条（mql_id `b91cf8812365f50ff4bda4bcd6206b05`：联系 2018-03-08，won 2018-03-06 19:38:55） |

### 观察窗口三种口径分列（R1 修正，不再混用）

| 口径（JSON 字段） | 定义 | 商家数 |
|---|---|---|
| `exact_zero_seconds_sellers` | 首末购买时刻时差**恰为 0 秒** | **82** |
| `under_24h_sellers` | 时差 **< 86,400 秒**（含 0 秒；数值上等于 floor 天数=0 的集合） | **84** |
| `single_purchase_calendar_day_sellers` | 首末购买落在**同一自然日**（按日历日期比较） | **83** |
| `floor0_but_multi_calendar_day_sellers` | floor=0 且跨自然日（不足24h 但跨日） | 1 |
| `floor0_but_nonzero_seconds_sellers` | floor=0 且时差>0 秒 | 2 |

秒差分布：min 0 / median 4,979,139.5 / max 17,185,059 秒；floor 天数：min 0 / median 57 / max 198。
跨日实例：seller `693660429f9dc4ff704eb3d88dad54d7`（2018-07-22 17:24:17 → 2018-07-23 17:01:07，85,010 秒，跨 2 个自然日而不足 24h）；同日非零实例：seller `ec8463980a4e0ea9f8517aea1ed0c419`（同日相差 21,683 秒）。**floor=0 只说明窗口不足一个完整24小时（84 家），不得解读为"仅一天有单"（83 家）或"时差为 0"（82 家）。**

### 右侧截断（仅计数，不解释成因）

orders 快照最后购买时刻 2018-10-17 17:30:18；全部 842 条成交中 `won_date` 晚于该时刻的有 **17 条**（`deals_won_after_orders_snapshot_end_all_denominator_842`），独立审批证实这 17 家均未匹配交易快照——其可观测窗口被数据集截断。

## 7. 许可记录（不含用途保证）

- 来源标示许可：**CC BY-NC-SA 4.0**（页面 JSON-LD 与官方 API 一致）：https://creativecommons.org/licenses/by-nc-sa/4.0/
- 许可条件（按来源标示的许可文本）：署名（credit、许可链接、改动说明）；**非商业性**；改编材料再分发须以相同许可共享。
- 边界声明：本地研究、引用、再分发、全文知识库收录等**每一具体用途是否满足许可条件，需按该行为与目的分别核验**；本条目与审批均不构成对任何后续用途的授权或合规保证。具体使用/再分发决策前应核对 Creative Commons 许可文本（含法律文本）。

## 8. 数据血缘

```
Kaggle 官方页面 JSON-LD (version 2, CC BY-NC-SA 4.0, Olist)
Kaggle 官方 datasets/view 匿名 API（version 2、同许可、ownerName=Olist；响应 hash 与审批方逐字节一致）
  └─ 匿名下载端点 HTTP 200 → raw/marketing-funnel-olist.zip (284,562 B, sha256 d476…；证据已脱敏 R5)
       └─ 解压 → extracted/*.csv（2 文件，哈希见 §2，与审批方独立下载逐字节相同）
            └─ scripts/data_collection/01_marketing_funnel.py 实测
                 ├─ 只读 big_data/olist_sellers_dataset.csv   (sha256 1f64…)
                 ├─ 只读 big_data/olist_order_items_dataset.csv (sha256 0bc4…)
                 ├─ 只读 big_data/olist_orders_dataset.csv    (sha256 8df5…)
                 └─ → data/external/olist_marketing_funnel/validation_report.json
                      → docs/data_sources/catalog.json（仅第 01 条）
--validate-only：来源块自本地已保存官方证据恢复（kaggle_page.html / kaggle_api_view.json /
  download_http_headers.json / archive_listing.json），获取时刻与校验时刻分开记录，连续两次运行证据不丢。
```

## 9. 局限

1. 版本/许可取自两个匿名可得官方面（页面 JSON-LD + datasets/view API），并经独立审批方新抓取逐字段/逐字节比对；页面 HTML 动态内容致整页 hash 随抓取变化，稳定字段不受影响。对单端点单次访问失败按失败记录，不外推平台能力断言。
2. 官方声明 MQL 为随机抽样（非全量），8,000 是样本规模，不可当平台线索总量；样本内 842/8,000=10.525% 为行数比，不是线索成交率。
3. 关联覆盖以本项目 big_data 原九表快照为基线，仅代表该快照；462 家未匹配不能据此推断未上架、无单或未成交原因。
4. 首次可观察销售为快照内首笔，非平台真实首单；观察窗口右侧截断（orders 快照止于 2018-10-17，17 条成交晚于该时刻），不同商家窗口长短不可比。
5. 观察窗口多口径并存（0 秒/不足 24h/同一自然日），引用时必须指明口径（§6）。
6. geolocation/其他九表事项不在本条目范围。

## 10. 审批

- 执行代理：ds-pro/pro worker（本条目原会话）；DS-01-review-1 判 fail（R1–R6 阻断、R7 建议），本版为按退修项修正后的重新提交。
- 状态：`ready_for_review`，等待独立复审。复审可先核验 §2 原件 hash（未变，可引用 DS-01-review-1 官方逐字节比对），再用 §3 命令复现并重算 §4–§6。审批记录归审批方，不由执行代理书写；原 fail 记录保留于 docs/data_sources/reviews/。
