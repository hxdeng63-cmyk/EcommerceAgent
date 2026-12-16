> **当前有效审批：pass（DS-01-review-3，2026-12-02）。以下保留前两次fail历史；最终审次位于文末。**

# DS-01 Olist Marketing Funnel 独立真实性审批

- 审批编号：`DS-01-review-1`
- 独立审批 agent：`/root/approve_01_marketing_funnel`（未参与本项采集/加工）
- 审查日期：2026-12-02，Asia/Shanghai；具体时刻见同名 JSON。
- **判定：fail（退回修正）。第02项不得据此启动。**
- 依据：`docs/data_sources/review_policy.md`。本审批只验证本项真实性、内容和统计说明，不是数仓/知识库入库验收，也不是全部后续用途已获许可的保证。

## 官方来源复查

审批者以全新匿名 HTTP 会话、`trust_env=False`，独立取得[官方页面](https://www.kaggle.com/datasets/olistbr/marketing-funnel-olist)和[官方匿名归档](https://www.kaggle.com/api/v1/datasets/download/olistbr/marketing-funnel-olist)，均 HTTP 200；未使用账号认证或传入 cookie。

页面 JSON-LD 记录发布组织 Olist、dataset id 78342、version 2、dateModified `2018-11-16T14:00:20.677Z`、许可 `CC BY-NC-SA 4.0`、归档大小284,562字节。原提交 HTML 与新页面的 name/version/license/identifier/creator/dateModified/distribution/description 全部逐字段一致；HTML整体hash不同来自页面动态内容，不影响稳定来源证据。

另独立访问[官方 datasets/view 元数据接口](https://www.kaggle.com/api/v1/datasets/view/olistbr/marketing-funnel-olist)，匿名返回 HTTP 200、`application/json`。它给出 ownerName=Olist、ownerRef=olistbr、version=2、相同许可和更新时刻；API 单独记录 creatorName=Andre Sionek，与页面的组织发布者口径应区分。原始响应11920字节，SHA256=`78352ad314ba56c8ed3ddb852836a11e9638ee1e81a5de8fba4485e0225e4827`。

官方说明确认线索为随机抽样、数据经过匿名化，接触请求声明窗口为2017-06-01至2018-06-01。8,000是样本量，不能当平台全量；462家未匹配也不能据此推断未上架、无单或未成交原因。

## 文件格式、字节与归档一致性

以下三文件与审批者新下载的官方归档及其中成员**逐字节相同**，不是仅核对执行报告。ZIP CRC检查通过，恰含两个CSV；成员解压内容与提交extracted文件相同。UTF-8严格CSV读取成功，每行列数一致，均非登录页/错误页。

| 文件（`data/external/olist_marketing_funnel/`下） | 字节 | SHA256 |
|---|---:|---|
| `raw/marketing-funnel-olist.zip` | 284562 | `d476efe8d16ab267ce10535859ed3dd2d6e186bbb50c9d405a1e7bc05c200171` |
| `extracted/olist_marketing_qualified_leads_dataset.csv` | 703836 | `5537753b7549ce4068e52e2402c29f2773c5375fc0575520ae8f3f301f666573` |
| `extracted/olist_closed_deals_dataset.csv` | 171352 | `1433f402d8fff00ca167579de641d9525f6e846368958c166f699ef1b0c31f3d` |

## CSV独立重算

采用Python标准库csv/hashlib/zipfile/datetime及集合/字典关联，未导入执行脚本的计算函数。同名JSON嵌入全部重算结果、字段、空值与文件清单。

- 线索8,000行、4列；mql_id非空且8,000唯一；origin空60，其余列无空；landing_page_id distinct=495。first_contact_date范围2017-06-14至2018-05-31，所有日期可解析。
- 成交842行、14列；mql_id和seller_id分别842非空且唯一；sdr_id distinct=32、sr_id=22。实际列名为`declared_product_catalog_size`。won_date范围2017-12-05 02:00:00至2018-11-14 18:04:19，所有日期可解析。
- 成交空值：business_segment=1、lead_type=6、lead_behaviour_profile=177、has_company=779、has_gtin=778、average_stock=776、business_type=10、declared_product_catalog_size=773；其他六列均0。
- 成交mql_id→线索匹配842/842=100%；未匹配0；无成交线索7,158。此100%是成交表反查线索的完整性，不是线索成交率；样本内842/8000=10.525%。

## 商家覆盖分母与关联订单

A=成交表842个distinct seller；B=原sellers表3095；C=order_items表3095。独立验证B和C集合完全相同。

| 方向 | 分子/分母 | 结果 |
|---|---|---:|
| 成交商家匹配原sellers | 380/842 | 45.1306% |
| 成交商家匹配order_items | 380/842 | 45.1306% |
| 未匹配成交商家 | 462/842 | 54.8694% |
| 原sellers被营销成交覆盖 | 380/3095 | 12.2779% |
| items商家被营销成交覆盖 | 380/3095 | 12.2779% |
| 原sellers出现在items | 3095/3095 | 100% |

正式文档已正确写未匹配54.87%，并列C→成交12.2779%；执行消息的45.13%错挂不再存在于正式文档。`reverse_sellers_dataset.coverage_pct_vs_B_items=100`的真实分子是sellers∩items，不是营销覆盖，不据此认定计算错误。建议JSON增加显式反向营销覆盖字段，见R7。

380家关联5,044条order_items、4,512个distinct order_id；无缺失orders关联，orders主键唯一。去重订单状态为delivered=4457、shipped=41、canceled=8、invoiced=6；购买时间2018-01-24 19:13:01至2018-08-29 14:52:00；每商家items行数min=1/median=5/max=578，均与正式报告一致。

## 日期与观察窗口

380家有交易商家的won_date和first_contact_date均不晚于首次可观察订单；won晚于首次订单的异常为0。won→首销按完整24小时向下取整min=3/median=44/max=220天。联系→won在这380家中min=-2/median=10/max=369天；全部842家重算为min=-2/median=14/max=427天，同样只有1条逆序（mql_id `b91cf8812365f50ff4bda4bcd6206b05`：联系2018-03-08，won为2018-03-06 19:38:55）。正式380分母明确，本身没有混用全部842家的中位数。

首末订单间隔按`.days`向下取整min=0/median=57/max=198天，其中84家整数天为0。但：**精确时差为0的仅82家；只有一个购买自然日的83家；不足24小时的84家。**seller `693660429f9dc4ff704eb3d88dad54d7`从2018-07-22 17:24:17至2018-07-23 17:01:07，跨两个自然日而不足24小时。另seller `ec8463980a4e0ea9f8517aea1ed0c419`同日首末相差21683秒。

原orders购买范围2016-09-04 21:15:19至2018-10-17 17:30:18；17条won发生在该最大时刻之后，17家均未匹配交易快照。应保留抽样、不同观察窗口和右侧截断限制，不把首条可观察订单称平台真实首单或把未匹配归因为零销售。

## 许可核对

官方原始许可名称和链接正确。[CC许可摘要](https://creativecommons.org/licenses/by-nc-sa/4.0/)及[法律文本](https://creativecommons.org/licenses/by-nc-sa/4.0/legalcode.en)限制非商业用途，并在共享时要求适当署名、许可链接及改动说明，对共享改编材料适用相同许可条件。内部研究、演示、公开引用、再分发和全文知识库需要按具体行为及目的分别判断；本审批不保证其全部合规。正式文档把内部分析/演示直接判为合规，应修正，见R3。

## 元数据认证信息核查

提交响应头未见Set-Cookie、Authorization或账号令牌字段，HTML未检出常见CSRF/XSRF/API key/访问令牌/密码标记。但`metadata/download_http_headers.json`的`final_url`保存了非空X-Goog-Credential和X-Goog-Signature及其他签名查询值，当前有效至2026-12-05 06:35:23 UTC。

这是公开归档对象的临时读取认证信息，未发现用户账号密码或长期API key。按[Google官方文档](https://docs.cloud.google.com/storage/docs/access-control/signed-urls)，持有签名URL的人可在有效期内访问指定对象。审批产物只记录参数名和检查结果，不复制任何签名值。需要清理并防止再次持久化，见R5。

## 退修项

1. **R1（阻断）时间语义错误。** `scripts/data_collection/01_marketing_funnel.py:482,512`使用取整天数；条目文档`:110`把84家描述成仅一天有单，catalog`:66,93`使用易误读的零窗口字段。分别定义精确0、不足24小时、同一自然日并同步脚本、报告、catalog、文档。
2. **R2（阻断）来源证据被覆盖。** 当前validation_report.source只有validate_only_no_network，network_attempts为空，缺page_metadata/jsonld/integrity_checks；文档`:16`却引用source.integrity_checks。脚本`:675`明确每次validate-only重建来源块。保留独立采集清单或持久引用原证据，恢复结构化来源及正确引用；本地重校验不能抹掉原采集血缘。
3. **R3（阻断）无依据的许可保证。** 文档`:116`和catalog`:72`的“内部分析与演示合规/可用”没有事实基础。改为许可条件、用途区分和待按具体目的核验的边界，不输出无条件合法性保证。
4. **R4（阻断）调研误引。** 文档`:58`和catalog`:38`指称研究写declared_product_categories_count。独立全文检索保存的调研txt，这个字符串出现0次，catalog_size也0次。删除“研究文档写错”的无依据归因，保留实际CSV字段即可。
5. **R5（阻断）签名访问参数持久化。** 清理headers JSON的签名值；修正脚本`:199,201`的URL/响应头保存逻辑，对认证、cookie字段脱敏或使用安全白名单。保留canonical URL、无查询的最终对象路径、HTTP状态和内容相关响应头；更新文件哈希。
6. **R6（阻断）匿名API不存在的断言错误。** 文档`:134`、catalog`:90`声称Kaggle无匿名结构化metadata API，已被本次官方datasets/view匿名200 JSON响应证伪。改为本次采用JSON-LD的实际方法，或补已成功接口证据，不作平台级否定断言。
7. **R7（建议，非单独阻断）反向覆盖JSON显式化。** 文档和实测集合已经支持380/3095=12.2779%；建议在report/catalog加入明确分子、分母和方向字段。当前100%是B→C，计算无误，不因缺少一个便利派生字段单独退回。

## 可重复性与当前文件指纹

实际运行了执行脚本`--validate-only --json-out <审批临时目录>/executor_reproduction.json`，退出0；validation和joins与正式报告完全相等。本步骤只把新报告写到临时目录，未覆盖提交文件。独立计算与执行脚本结果相符，并不消除解释、来源和许可问题。

| 其他审查文件 | SHA256 |
|---|---|
| `data/external/olist_marketing_funnel/validation_report.json` | `2810340571393034bc416fc63baa0d461c01abe338f83e07759b5f65cd0aa194` |
| `scripts/data_collection/01_marketing_funnel.py` | `def56f8fadec6268cec361899ab867db80ef97839c66bb3f4c011a58174fc1a4` |
| `docs/data_sources/items/01_marketing_funnel.md` | `6892e5367df745b2ac0e58790274b04807d908d2ef75d2ea607c6c5ff0c11d27` |
| `docs/data_sources/catalog.json` | `6955682247c10158ff8988642543996018640752131f526ce771c5c9a2e33ffd` |
| `metadata/kaggle_page.html` | `4e7b8b71831320e784bb7a4d82c3d628ed3f2e8b88f13927b9d6c80657f82bf2` |
| `metadata/download_http_headers.json` | `a91b64a96dd65cdc9e1d6c86a54989887ee00afbe8a2977d25fac3437b3da147` |
| `metadata/archive_listing.json` | `f6f0eae10ffdeb803a3c4d6e18e2b68e1f2e188da5aca8e9bc84f282c236b017` |
| `big_data/olist_sellers_dataset.csv`（174703字节/3095行） | `1f643d2b950373b85735e7794b20986f528d7a000432e7c6f9bcbb44d0846a0e` |
| `big_data/olist_order_items_dataset.csv`（15438671字节/112650行） | `0bc4d068c4fe38cbb01bd90e8746e3c613fe7b4baef75fab7b0e329701c3e279` |
| `big_data/olist_orders_dataset.csv`（17654914字节/99441行） | `8df58ef3d2d7e9944010f7beecd9b75367f5588ec6e3c91cec19ae3345ef9ecf` |
| 保存的调研txt | `dd6045f748f5fda10ff90cfe4c027044559097864a4a7e9d850b431949e5f8a8` |

metadata相对路径均位于`data/external/olist_marketing_funnel/`下。审批临时证据目录：`C:/Users/ADMINI~1/AppData/Local/Temp/ds01_independent_review_0irol5uq/`；包括独立重算JSON、官方页面、独立下载ZIP、脱敏HTTP记录、官方API原始JSON、复现输出及补充检查。关键结果和完整文件清单已嵌入同名审批JSON，不仅依赖临时路径。

## 审批边界与复审要求

原始文件、官方来源及核心计算已通过此次核对；完整交付因R1—R6不满足准确说明和证据保留要求而fail。未以Catalog其余九项未建立作为本项失败理由；未改采集原件、脚本、Catalog、checklist或基线文件，只写审批记录。

复审应先核验ZIP、两CSV和三基线hash。hash未变时可引用本次官方逐字节比对，无需重复下载；所有修改的脚本/报告/元数据/文档须重查并记录新hash。保留本次fail历史，修正后新增独立复审结论，只有pass才可启动第02项。未进行数仓入库、所有九表全量业务验收或后续全部用途授权。


---

# DS-01-review-2 增量复审（2026-12-02）

**当前判定：fail。仍不得启动第02项。** 审批者仍为 `/root/approve_01_marketing_funnel`。初审fail完整保留；本次只审退修受影响部分，没有重下归档。只有审批记录被修改，测试在隔离副本完成。

## 已通过的修正

- **R1：通过。** 独立重算精确0秒82家、少于24小时84家、同一购买自然日83家、跨日但少于24小时1家、少于24小时但非0秒2家。秒差min/median/max=0/4979139.5/17185059，与脚本、正式report、Catalog和条目文档一致。
- **R2：通过。** 把脚本、提交产物和三基线复制到临时隔离仓库，禁止requests.get联网，连续执行两次`--validate-only`，均退出0。page_metadata/jsonld/integrity_checks/metadata_api/download_evidence_summary保留，排除校验时刻后source相同；validation/joins均与正式报告相等。
- **R3/R4/R6：通过。** 无条件用途合规保证、无依据调研字段错误归因和“无匿名metadata API”断言已删除。新增API原始响应11920字节，SHA256 `78352ad314ba56c8ed3ddb852836a11e9638ee1e81a5de8fba4485e0225e4827`，与审批者初审官方响应指纹相同；API字段与report一致，totalBytes=875188等于两CSV字节和。当前HTML的稳定元数据及description指纹与初审官方证据一致。
- **R7：通过。** 当前report/catalog的成交匹配45.1306%、未匹配54.8694%、原商家营销覆盖12.2779%均显式给出方向和分母，字段逐项相等；B→C的100%独立命名为出现率。
- **清单：通过。** 正式files_inventory恰含raw/extracted/metadata的7个实际文件，无缺项、多项或字节/hash不符。原ZIP、两CSV、三关联基线hash均与初审相同；复用初审官方逐字节比对及未受影响的完整关联重算证据。

## 唯一剩余阻断：R5失败分支仍绕过脱敏

当前提交的headers已脱敏，metadata未检出原始签名查询值；正常成功响应的URL/响应头脱敏也通过假值测试。但脚本仍有两条可复现绕过路径：

1. `scripts/data_collection/01_marketing_funnel.py:419–423`捕获异常后，把`repr(exc)`原样写`download_error.txt`，再放入ATTEMPTS及日志。隔离副本用含假签名参数的ConnectionError注入，假值实际出现在错误文件和ledger。
2. 同脚本`:400–402`把非200响应正文片段原样写`download_error.html`。隔离副本用带假认证字段的HTTP403错误正文注入，假值原样落盘。

以上仅使用人工假值，未访问真实签名URL、未复制任何真实签名取值，也未把测试错误文件写回提交目录。它验证了“脚本持久化前一律脱敏”的声明尚不成立；不表示清洗后的当前headers仍含真实签名。

**最小修正：**把同一安全持久化规则应用到异常文本、非200正文以及由此派生的错误证据/ATTEMPTS/返回detail/控制台日志。可以统一脱敏后写入，也可仅保留异常类型、HTTP状态、canonical endpoint等安全结构化诊断；不要直接持久化可能携带认证URL的repr(exc)或原始错误正文。其他同型网络异常处理应复用这一规则，避免另一路径绕过。修后只需针对正常、异常及非200三种路径做假值复验并更新变更文件指纹，无需重复下载或重算未受影响的全量JOIN。

## 本次审查文件指纹

| 文件 | SHA256 |
|---|---|
| 脚本 `scripts/data_collection/01_marketing_funnel.py` | `912008a960f34dc4169f9b9f2300a9b828596876e34b02ac317a5f5c1b88ff0c` |
| `data/external/olist_marketing_funnel/validation_report.json` | `0d20e1b1b35cc21feda59818089a10acc6fc571f3974e7275d76fbefe6c97fcf` |
| `docs/data_sources/items/01_marketing_funnel.md` | `0352e97da6eecf4bf1d5e674e8ddc97832bf60e1e587b772a84daa70874ef109` |
| `docs/data_sources/catalog.json` | `06d071fabdbeea0a3f62f0f2a09d55d479eaa448ce30114c0bd112a28911c028` |
| `metadata/download_http_headers.json` | `d7c0dcf7cf0fcc6644effd116db0402a95223e51f2813a824edbd932029e481c` |
| `metadata/kaggle_page.html` | `3c1c5b6c06049254116e977bebe07b114981cea2a15e33ba5d4db13503192192` |

metadata位于`data/external/olist_marketing_funnel/`下。API指纹见上文，完整当前文件指纹、断言结果和路径在同名JSON的`DS-01-review-2`中。原始metadata仅按路径引用，不在新审次重复复制全文。

独立测试证据：`C:/Users/ADMINI~1/AppData/Local/Temp/ds01_incremental_review_9oqe99tn/incremental_checks.json`、`cross_file_consistency.json`和两次`isolated_validation_*.json`。审批边界继续为本项真实性与验证，不是入库验收或所有用途授权。


---

# DS-01-review-3 最终增量审批（2026-12-02）

**判定：pass。第01项真实性门禁通过，可由root启动第02项。** 审批者 `/root/approve_01_marketing_funnel`。前两次fail历史完整保留；本审次只复核review-2唯一剩余R5，不扩大为全部软件异常路径安全审计。

## R5定向复验

在当前脚本的隔离临时副本中，独立注入仅含假认证值的ConnectionError，分别触发页面、API、归档下载和kagglehub四处异常处理。错误文件、ATTEMPTS、控制台输出、返回值均未含假认证取值，诊断保留ConnectionError类型。

另以假签名URL/认证响应头/正文构造HTTP403，确认raw.read、text、content、iter_content读取次数均为0；仅产生download_error_http.txt，包含canonical入口、整数403状态及http_non_200类型，不产生原始正文文件。正常成功响应记录的查询值和认证响应头同样移除。**R5已解决，无剩余阻断项。** 测试未使用真实凭据，未改提交目录。

## 当前产物与已审范围

原ZIP、两CSV、三基线hash均未变化，复用review-1官方逐字节匹配和独立核心重算证据；不重复下载或全量JOIN。当前正式report的validation和joins与review-2已审结果完全相同，来源五块（page_metadata/jsonld/metadata_api/integrity_checks/download_evidence_summary）完整保留；files_inventory仍为7项，路径、字节和hash全部成立。review-2已通过的R1/R2/R3/R4/R6/R7继续有效，文档与Catalog内容hash未变。

| 本次有效文件 | 字节 | SHA256 |
|---|---:|---|
| scripts/data_collection/01_marketing_funnel.py | 49546 | `c6fbdaf0fe1cc1c2e4a45e5b41a3438bcac2088466a55ad067f88fccfaa22462` |
| data/external/olist_marketing_funnel/validation_report.json | 22206 | `ef28b9358cd2624bc06c34ad748d9d2bb664827476c2fde162ca7406335570ba` |
| docs/data_sources/items/01_marketing_funnel.md | 14765 | `0352e97da6eecf4bf1d5e674e8ddc97832bf60e1e587b772a84daa70874ef109` |
| docs/data_sources/catalog.json（当前DS-01） | 9377 | `06d071fabdbeea0a3f62f0f2a09d55d479eaa448ce30114c0bd112a28911c028` |

全部当前原始文件与元数据指纹见同名JSON的DS-01-review-3。原始metadata只按现有路径引用，不重复复制全文。定向复验结果：`C:/Users/ADMINI~1/AppData/Local/Temp/ds01_final_review__jcoz1gl/final_incremental_checks.json`。

本pass只覆盖这些文件所支持的第01项来源、内容和统计真实性，不代表Doris/RAGFlow入库完成，也不是后续所有许可用途已获授权。后续本项原始资料、脚本或统计变化需按影响复审；共享Catalog仅追加其他条目不影响本次DS-01结论。
