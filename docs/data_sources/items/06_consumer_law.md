# 数据源条目 06 — 巴西消费者保护法规条款知识库（CDC + Decreto 7.962/2013）

> 状态：`ready_for_review`（DS-06-review-1 fail 退修后按 M1–M5 修正的增量重送版本；待增量复审）。
> 核验日期：**2026-12-02（Asia/Shanghai）**。所有数字为 scripts/data_collection/06_consumer_law.py 实测结果。

## 1. 来源与获取（F4 修正：按收据 live_attempt 如实叙述）

| 规范 | 官方 URL（Planalto） | 本轮 live 实测 | 解析正文版本 |
|---|---|---|---|
| Lei nº 8.078/1990（CDC）整合文本 | www.planalto.gov.br/ccivil_03/leis/l8078compilado.htm | **HTTP 200**（长度达成功阈值） | Wayback 官方页快照 **20250109152615** |
| Decreto nº 7.962/2013 | www.planalto.gov.br/ccivil_03/_ato2011-2014/2013/decreto/d7962.htm | **HTTP 200**（16,589B；仅因脚本 20k 阈值 guard 记为"失败"，页面已完整获取并解析） | Wayback 官方页快照 **20250118083434** |

解析正文统一使用 **Wayback 官方页快照（2025-01 捕获）作为版本边界**；两快照内嵌捕获时间戳与声称一致、无重定向横幅（独立审批已核）。采集前探测曾观察到 HTTPS SSL 失败与 HTTP 80 502——**历史观测，非本轮实测**，如引用须如此标注（本轮报告中已按此标注）。官方题名/DOU/施行条款逐字实测：CDC "LEI Nº 8.078, DE 11 DE SETEMBRO DE 1990"、**DOU de 12.9.1990**、art.118 施行规则（公布后 180 日，derived 生效日 1991-03-11）；Decreto "DECRETO Nº 7.962, DE 15 DE MARÇO DE 2013"、**DOU de 15.3.2013（Edição extra）**、art.9º 施行规则（公布后 60 日，derived 2013-05-14）。公布日/施行规则原文/derived 生效日/采集时刻/hash 各面分列。

## 2. 条文解析（F1/F5 修正：首现锚定 + 引用块排除）

- **CDC：130 个 distinct 条文 key** = 主体 art.1º–119 + 新增字母条款 54-A..54-G、104-A..104-C（Lei 14.181/2021 插入；全文 70 处 "(Incluído pela Lei nº 14.181, de 2021)" 标记落点自洽）。
- **Decreto：9 条**（art.1º–9º 本体；art.8º 引用块内的外来 "Art. 10."（Decreto 5.903/2006 插入条款）**不计入**——收据保留原计数并附校正说明字段）。
- 切分策略：**首现锚定**（真实条文在前、引用块在后）——修复 F1（此前 cdc_art18 卡误取 art.116 内引用的 Lei 7.347/1985 art.18 文本；现取真实 CDC art.18 固有瑕疵连带条款）。

## 3. 条款卡（14 张，art. 级，≥8 达标；F2/F3 修正后）

卡片字段含：官方修订标记明细（marker 全文/类型/law/年份）、分元素 2018 适用判断、source_url/via、text_version、valid_from（norm 级 DOU+施行规则原文+derived）、valid_to=null、retrieved_at/hash、topics、fields/指标映射、自写中文释义（非法律意见）。

| 卡 | 条款 | 业务主题 | 2018 适用（F2 修正） |
|---|---|---|---|
| cdc_art6 | art.6º 基本权利 | 信息披露/基本权利 | **part（分元素）**：caput+I–X ≤2018 已有效（III=2012 措辞）；**XI–XIII 为 Lei 14.181/2021 新增，不倒灌 2018** |
| cdc_art18 | art.18 商品瑕疵连带责任（换/退/减价，30 日修复期） | 商品缺陷/替换退款 | yes（无修订标记，现行文=原文） |
| cdc_art19 | art.19 数量/内容不符 | 数量内容不符 | yes |
| cdc_art20 | art.20 服务瑕疵 | 服务缺陷 | yes |
| cdc_art30 | art.30 服务供应者义务 | 服务供应者义务 | yes |
| cdc_art33 | art.33 展示/信息披露 | 信息披露/商品描述 | **yes（parágrafo único 为 Lei 11.800/2008 Incluído，≤2018）** |
| cdc_art39 | art.39 abusives 禁止清单 | abusivas 行为/客服骚扰 | **yes（修订至 Lei 13.425/2017，≤2018）** |
| cdc_art44 | art.44 投诉受理机构 | 客服/投诉机构 | yes |
| cdc_art48 | art.48 书面约定/预合同约束力 | 预合同/书面约定约束力 | yes（Lei 14.181/2021 未触及 art.48/49） |
| cdc_art49 | **art.49 7 天反思期撤回（含电子渠道）** | 网购撤回/退款时限 | yes（同上） |
| decreto_art1 | Decreto art.1º **适用范围** | 适用范围（电商） | yes |
| decreto_art2 | Decreto art.2º **信息披露义务本体** | 网购信息披露/商品描述 | yes |
| decreto_art3 | Decreto art.3º **团购（compras coletivas）** | 团购 | yes |
| decreto_art4 | Decreto art.4º **电子客服义务** | 客服/投诉 | yes |

主题索引（topics_index.json，21 主题）四面一致（manifest/topics_index/validation_report/catalog）。

## 4. 复现命令

```powershell
.\.venv\Scripts\python.exe scripts\data_collection\06_consumer_law.py                 # live+archive 获取+解析+建卡
.\.venv\Scripts\python.exe scripts\data_collection\06_consumer_law.py --validate-only # 离线重建（快照 hash 对收据校验）
```

## 5. 局限

1. 解析正文使用 Wayback 2025-01 快照（版本边界）；live 本轮实测 200 但未以 live 内容替换快照（一致性已由审批独立验证内嵌捕获时间戳）。
2. 2018 适用按官方修订标记分元素判定；判定为字符串规则推导，非法律意见。
3. CDC 130 key 含字母后缀新增条款；未选中条款（如 art.54/104 系列）未逐条建卡。
4. valid_to 未知=null；visible text 嵌套标记重复行已折叠并注记。
5. 不做全面法律意见；不把 Olist 日期/差评自动判定违法；不编造企业内部制度。

## 6. 审批

- 执行代理：ds-pro/pro worker（本会话）。DS-06-review-1 fail（F1–F5）→ 按 M1–M5 修正（切分首现锚定、宽容修订标记+分元素判定、decreto 卡改正+新增 art2/art4、叙事按收据、decreto 计数 9）；2 快照/2 收据/提取文本原件未动。
- 状态：`ready_for_review`，交同一独立审查者（session-6cf02404…）增量复审；不进入第 07 项。
