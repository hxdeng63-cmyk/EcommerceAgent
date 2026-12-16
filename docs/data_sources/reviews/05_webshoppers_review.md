# DS-05 独立真实性审批记录 — Webshoppers 2017—2018 行业报告

> **当前状态（权威记录为 [05_webshoppers_review.json](05_webshoppers_review.json)，本 md 为其可读同步）**：
> 顶层结论 **DS-05-review-2 = pass（通过）**，2026-12-02T22:19:30+08:00；producer 已进入第 06 项。
> DS-05-review-1（fail，退回修正）全文逐字保留于文末历史区。

- **条目**: DS-05（item 05_webshoppers）
- **当前判定**: **pass（通过）** — 增量复审 DS-05-review-2（F1–F8 修正闭环）
- **审查者（两轮同一会话）**: 原生 hub 派发的独立 pro 子代理（job `hub-7-mx66qpli`；session `session-0c0ad0ef-91de-472a-80ab-38739e4d48c4`；tier=pro / provider=yijing / model=glm-5.3-flash 为收据实测值，收据 `docs/data_sources/runtime/05_pro_review_dispatch.json` 亲自读取）。未参与采集/加工；与执行会话（ds-pro/pro worker）不同会话。
- **两轮时间**: review-1（初审 fail）2026-12-02T22:09:18+08:00 → producer 修正 → review-2（复审 pass）2026-12-02T22:19:30+08:00
- **政策**: `docs/data_sources/review_policy.md`

## 一、review-2 复审结论摘要（与 JSON 逐项一致）

**真实阻断项：无。F1–F8 全部闭环，本项放行，root 可派发第 06 项。**

- **未变层（7/7）**：2 PDF（ws36 1,959,518B/`a87327d1…`；ws38 1,948,954B/`9872e7d3…`）、2 收据、2 抽取、locator 的 hash 与 review-1 指纹逐一相同——原始采集层零改动，review-1 的独立实测（字节级重下载、9 页目视、6 组跨册算术）结论直接沿用；按复审指示未重下载、未联网、未重跑验证。
- **F1 闭环**：指标 #9 → `ws38_mobile_orders_1s2018` / metric=mobile_orders / 17,400,000 **单**（persons 字段清除），scope 注明约占总订单 32%（54,4M×32%≈17,4M 自洽；同页图表列名 PEDIDOS）；items §2 行9、catalog coverage 同步。
- **F2 闭环**：指标 #10 → `ws38_pickup_share_survey`，period=调查期 2018-05-30..2018-07-04（横跨 1S18 结束与 2S18 初），denominator=调查样本口径（n=7,197，p28 方法页）非全期订单，value_original 改引 p28 原文；items §2 行10、catalog 同步。
- **F3 闭环**：#1 scope → B2C e Marketplace（somente produtos novos，仅新品）/二手主要计于 C2C 段，与 ws36 p25 图表原文一致。
- **F4–F7 闭环**：源 PDF 瑕疵注记（p9 三处 milhões 应为 bilhões 算术互证；#5 por entrega）、出版方按册区分（ws36=Ebit 无 Nielsen；ws38 起=Ebit a Nielsen Company）、引文台账自洽（对外直接引文 0 条，内部定位词数 45/37 如实分列）、pypdf 列序依赖注记——分别入 validation_report limitations、source 卡、indicators 卡、catalog。
- **F8 闭环**：catalog.json 已追加 DS-05 完整条目且与 manifest/indicators 一致；DS-04 条目规范化 sha256 复算=DS-04-review-3 锁定值 `1bb8079c…` 逐位相同——追加未触碰已审条目。
- **一致性**：validation_report 清单 13/13 hash 与盘上实测相符；manifest editions 6/4、total=10、PDF hash 不变；变化文件恰为声称的加工/登记 8 类+脚本。
- **外观残留 2 处（非数据失真，不阻断）**：items §2「印刷页差异说明见报告」悬空指引（事实为零偏移，review-1 已核明）；items §6 审批段叙述未反映两轮审批进程。

**Gate（review-2）**：本通过仅在 JSON fingerprints 所列 hash 范围内有效；采集层 hash 变化或指标实体内容再变时原结论不得自动沿用，须针对影响范围重审。

## 二、历史区 — DS-05-review-1 首轮审批记录（fail，全文保留，判定已被上方 review-2 取代）

- **条目**: DS-05（item 05_webshoppers）
- **判定**: **fail（退回修正）** — 首轮独立审批（DS-05-review-1）
- **审查者**: 原生 hub 派发的独立 pro 子代理（job `hub-7-mx66qpli`；session `session-0c0ad0ef-91de-472a-80ab-38739e4d48c4`；tier=pro / provider=yijing / model=glm-5.3-flash 为收据实测值，收据 `docs/data_sources/runtime/05_pro_review_dispatch.json` 亲自读取）。未参与采集/加工；与执行会话（ds-pro/pro worker）不同会话。
- **审查日期**: 2026-12-02T22:09:18+08:00
- **政策**: `docs/data_sources/review_policy.md`
- **范围**: 仅第 05 项。root 的 `runtime/05_leader_visual_qa.json` 只是目视记录、不作为证据；其提请裁决的两处已由本轮独立重验。

### 一、来源与文件真实性（全部成立）

| 核验 | 结果 |
|---|---|
| PDF bytes/SHA256 独立重算 | 2/2 与收据/manifest/validation_report 一致（ws36 1,959,518B/`a87327d1…b40fb`；ws38 1,948,954B/`9872e7d3…97f80`；magic %PDF-） |
| 承载 URL 独立重下载 | 2/2 逐字节相同：ws36 镜像 live HTTP 200；ws38 Wayback 快照 20240416002957 HTTP 200 |
| 官方直链状态 | 官方 38 实测 **403 Cloudflare 拦截页**（与记载一致）；官方 36 因本地 curl TLS 握手失败（exit 35）未获状态码，如实记录 |
| 页数/结构 | pdfplumber 实测 45/39 页（与收据一致），抽取字符量级一致 |
| 出版/承载关系 | 封面目视：36ª EDIÇÃO 2017+ebit；38ª EDIÇÃO 2018+elo+「ebit a Nielsen Company」。ws38 p8 正文「a Ebit agora é a unidade de e-commerce da Nielsen Brasil」。IAB Brasil 官网存档页（本会话 web_fetch 200）明示「ESTUDO E-BIT – WEBSHOPPERS 38ª EDIÇÃO 2018」「Realizado pela Ebit desde 2001」，章节描述与本地 PDF 结构一致 |
| 印刷页 vs 物理页 | 全部核验页页脚号=物理序号（3/8/9/11/12/25/28），**零偏移**；封面不编页码 |
| WS37/WS39 缺位 | 如实记载（未收/存档损坏）；按本轮验收范围（36/38 覆盖 2017/2018 数据期）不阻断；2017/2018 全年基准缺位已明示 |

### 二、指标逐条核对（10/10 数值与页码命中；8 条标注完全准确；2 条标注错误）

成立（独立抽取+目视双重确认）：#1 R$21bi+7,5%(p8，p9 期间明示)；#2 R$418+3,5%(p8)；#3 >50M(p9)；#4 R$1,03bi(p9)；#5 R$29,93(p9)；#6 DC2016 R$93,5bi(p9，p8/p25 互证)；#7 R$23,6bi+12,1%(p11)；#8 2018 全年预期 120M/R$445(p8，previsão 语境，estimation 标注正确)。

跨册算术独立重算 6/6 自洽：23,6/1,121=21,05≈21bi；54,4M/1,08=50,37M>50M（与「首次突破 50M、+3,9%」相容）；418×1,038=433,9≈23,6bi/54,4M；93,5×1,2=112,2；15,83×1,624=25,71；p12 移动表内部一致；DC2016 分解 44,4+15,83+29,8+3,5=93,53bi。

### 三、阻断项（退回修正，审批者不代改）

**F1（阻断）指标 #9 语义错标**：`indicators.json` 把 17,4M 标为「移动端**网购人数**/mobile_eshoppers/persons」。原文 p12：「17,4 milhões de **pedidos** foram realizados por meio de smartphones ou tablets」；同页图表列名 **PEDIDOS**（12,4MI→17,4MI，+41%）；54,4M 总订单×32%=17,4M 精确自洽；全册「17,4」仅此一处；全册购物者总数是 27,4M（p9/p13/p14）。
→ 修复：改 mobile_orders / 17,400,000 单 / scope 注明 32%×54,4M；items §2 行9 同步。

**F2（阻断）指标 #10 期间错标**：10% 取货份额被标 period=1S2018、分母「同期全国电商订单」。坐标级分栏抽取证明 p9 OMNICHANNEL 格**无期间词**（「no 1S18」属左栏 ESTREANTES 格 27,4M 购物者）；星号脚注「*Período de 30/maio a 4/julho de 2018.」；p28 方法页：n=7.197、2018-05-30..07-04、「10% de participação no volume de pedidos do comércio online」。
→ 修复：期间改「调查期 2018-05-30..2018-07-04（横跨 1S18 结束与 2S18 初）」、分母改「调查样本口径（n=7,197，p28）」；items §2 行10 同步。

**F3（非阻断，建议同批）**：#1 scope「B2C 新品/二手」与 p25 图表原文「B2C e Marketplace (**somente produtos novos**) R$44,4 BI」不符；二手主要在 C2C 段（R$15,83 BI）。

非阻断备注：F4 源 PDF 自身瑕疵（p9 高亮三处 "milhões" 应为 bilhões，47,7×1,12=53,4 等算术互证；#5 均值为 por entrega 按次交付）；F5 出版方按册区分（ws36 册内零 Nielsen）；F6 引文台账 45/37 词 > 自述 ≤25 词/报告；F7 子串校验依赖 pypdf 列序；F8 catalog 尚无 DS-05 条目（登记面，审批者不改）。

### 四、边界

- 已核：字节级来源闭合、9 页目视、10 条指标逐条、6 组跨册算术、许可/凭据/卡片自写性、root QA 两处提请项独立裁决。
- 未核：未运行 producer 脚本（validate-only 会再生产物，审批保持只读）；WS37/WS39 候选可达性未重试（producer 已如实记载）；官方 36 直链未获状态码（本地 TLS）。
- 本记录仅适用于 JSON 中 fingerprints 所列 hash 范围；文件变化后结论不得自动沿用。修正重审通过前不得放行第 06 项。

核验脚本/渲染/重下载副本均在系统临时目录 `C:\Users\Administrator\AppData\Local\Temp\ds05_review\`，未改任何被审文件。
