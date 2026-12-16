# 数据源条目 05 — Webshoppers 2017—2018 行业报告（行业基准知识库）

> 状态：`ready_for_review`（待独立审批，不自行标 approved）。核验日期：**2026-12-02（Asia/Shanghai）**。
> 所有数字为 scripts/data_collection/05_webshoppers.py 实测结果；证据路径均真实存在。

## 1. 来源与获取

官方 iabbrasil.com.br（含 PDF 直链）现被 Cloudflare 拦截（403，未绕过）。两份必得报告经承载镜像/存档获取，**承载与出版分开记录**（出版信息以 PDF 封面/版权页实测为准）：

| slug | 期号/覆盖 | 获取方式 | 承载 | 实测 | SHA256（前缀） |
|---|---|---|---|---|---|
| ws36_2017h1 | **Webshoppers 36ª edição**，1S2017 | live GET 第三方 WordPress 镜像（oscarcasagrande.files.wordpress.com） | 个人 WordPress 镜像（非官方） | **45 页 / 1,959,518 B**，magic %PDF，pypdf 抽取 54,646 字符 | 见收据 |
| ws38_2018h1 | **Webshoppers 38ª edição**，1S2018 | web.archive.org 存档快照 20240416002957（fecomercio.com.br 镜像 ws38_vfinal.pdf） | FECOMERCIO 镜像（存档） | **39 页 / 1,948,954 B**，magic %PDF，抽取 50,865 字符 | 见收据 |

封面实测均含 "WEBSHOPPERS 36ª/38ª EDIÇÃO 2017/2018"、"Ebit"、覆盖期（1º semestre）。出版方标注**按册区分**（F5）：WS36 册内为 **Ebit**（无 Nielsen 标注）；WS38 起为 **Ebit a Nielsen Company**（p8："a Ebit agora é a unidade de e-commerce da Nielsen Brasil"）。

**访问不成/排除（如实记录）**：官方 iabbrasil 36/38 PDF 直链 live 403；fecomercio live 404；**WS37**（官方页 403、Slideshare 需交互抓取）未收；**WS39**（corebiz live 302 无关页、ufc 502、Wayback 快照损坏 pypdf Cannot find Root object）排除 → **2018 全年基准未建**。无登录/错误页被当作 PDF；未伪造文件。

## 2. 行业指标（10 条全部通过页级自动校验）

每条含期号/物理页码（PDF 物理页，与印刷页差异说明见报告）/原文子串校验（自动命中）/原单位/期间/归一化值/口径。汇总：

| # | 指标 | 期号 | 期间 | 原值 | 归一化 | 页 |
|---|---|---|---|---|---|---|
| 1 | 巴西电商销售额 | 36ª | 1S2017 | R$21 bilhões（alta de 7,5%） | 21,000 M BRL | 8 |
| 2 | 客单价 tíquete médio | 36ª | 1S2017 | R$418（+3,5%） | 418 BRL | 8 |
| 3 | 订单量（首次突破 50,000,000） | 36ª | 1S2017 | ultrapassa 50 milhões | >50,000,000 单 | 9 |
| 4 | 消费者支付运费总额 | 36ª | 1S2017 | R$1,03 bilhão | 1,030 M BRL | 9 |
| 5 | 消费者支付运费均值 | 36ª | 1S2017 | R$29,93 | 29.93 BRL | 9 |
| 6 | Digital Commerce 全年销售额（含 B2C/C2C/服务） | 36ª | 2016 全年 | R$93,5 bilhões | 93,500 M BRL | 9 |
| 7 | 巴西电商销售额 | 38ª | 1S2018 | R$ 23,6 bilhões（+12,1% 名义） | 23,600 M BRL | 11 |
| 8 | 2018 全年预期：订单 120 milhões（+8%）/客单 R$445（+4%） | 38ª | 2018 全年（**预期**） | 见左 | 120,000,000 单 / 445 BRL | 8 |
| 9 | 移动端订单量（智能手机/平板 pedidos；约占总订单 32%：54,4M×32%≈17,4M） | 38ª | 1S2018 | 17,4 milhões de pedidos | 17,400,000 单 | 12 |
| 10 | 门店/自提点取货订单占比 | 38ª | **调查期 2018-05-30..2018-07-04**（横跨 1S18 结束与 2S18 初） | 10% de participação no volume de pedidos | 10%（分母=调查样本 n=7,197，p28 方法页） | 9 |

口径纪律：同比变化（+7,5%/+3,5%/+12,1%）不冒充水平数；第 8 条为 Ebit **预期**（estimation=True 标注）非实测；BRL bi→百万换算精确（×1000）；全国行业口径 ≠ Olist 平台数字；覆盖/口径未证 → **不推定 Olist 市场份额**。完整字段见 indicators.json。

## 3. 知识卡

knowledge/staging/reports/webshoppers_2017_2018/cards/：每册 2 张（source 卡：获取/承载/版权/页数/hash；indicators 卡：指向 indicators.json 的核验条目）+ 使用条件（版权归属 Ebit|Nielsen，承载页未声明公开再分发许可；本卡仅自写摘要+指标表，**引文合计≤25 词/报告**；原 PDF 仅本地核查不上传；不声称 RAG 全文授权）。关联级别 A/C（时间/全国行业/品类/支付/物流参考），不伪造实体键；04 项已用过的 Webshoppers 公告页背景引用保持原样未改。

## 4. 复现命令

```powershell
.\.venv\Scripts\python.exe scripts\data_collection\05_webshoppers.py                 # 联网下载+抽取+定位+构建
.\.venv\Scripts\python.exe scripts\data_collection\05_webshoppers.py --validate-only # 离线重建（校验 PDF hash vs 收据+指标页级校验）
```

环境：Python 3.12.2 / pypdf（项目 venv 已有，未新装依赖）。检索定位使用 .env Tavily 官方公开 API（key 只读不打印/不落盘）。retrieved_at/生成时刻分列于收据与报告。

## 5. 局限

1. 官方站点 403；两份 PDF 均经镜像/存档承载（与官方文件的一致性以封面/期号/页数实测为准，承载方非出版方）。
2. WS37 未收、WS39 存档损坏 → 2017/2018 全年基准缺位（仅有 36 册内 2016 全年对照与 38 册 2018 预期）。
3. pypdf 对图表页抽取有限（字符量已记录），指标以可读正文页定位；未做页面视觉渲染核对（任务允许以文本证据交审查者按技能核对）。
4. 行业数据为全国样本口径，不代表 Olist；不能由行业增速反推 Olist 增速。
5. 版权材料：仅本地核查，不上传/不再分发整报告。

## 6. 审批

- 执行代理：ds-pro/pro worker（本会话）。
- 状态：`ready_for_review`，等待独立 pro 审批（原生派发收据将写入 docs/data_sources/runtime/05_pro_review_dispatch.json）；不进入第 06 项。
