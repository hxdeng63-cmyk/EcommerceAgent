# 数据源条目 04 — 2018 巴西卡车司机罢工历史事件专题知识库

> 状态：`ready_for_review`（DS-04-review-1 已 pass；本版为 F1–F6 事实性元数据收尾后的增量修订，待增量复审）。
> 核验日期：**2026-12-02（Asia/Shanghai）**。所有数字为 scripts/data_collection/04_truck_strike.py 实测结果。

## 1. 来源与获取方式

原站 IBGE/IAB/UOL 被 Cloudflare 挑战拦截（403，未绕过）；该 4 候选经 **Internet Archive 存档同一 URL** 获取。**ABIN（gov.br）live 直连 200 可达**。共 **5/5 份获取成功**，权威/一手 **4 份**（IBGE×3 + ABIN×1）。检索定位使用项目 .env 中 Tavily 官方公开 API（key 只读不打印/不落盘）及 web.archive.org/CDX 等公开端点；搜索结果只用于定位，正文以实际抓取快照为准。

| slug | 发布机构 | 类型 | 获取 | 发布/更新（原文日期） | 事件口径 |
|---|---|---|---|---|---|
| ibge_pacs_maio_2018 | IBGE（官方统计） | 权威/一手 | Wayback 20190915055101 | **2018-07-13 09h00 / 更新 12h12**（快照 dateline） | 2018-05 服务业环比 **-3.8%**，官方归因罢工 |
| ibge_pacs_junho_2018 | IBGE | 权威/一手 | Wayback 20190915055358 | **2018-08-14 09h00 / 更新 11h34** | 2018-06 环比 **+6.6%**（"…quando ocorreu a greve"） |
| ibge_ipca_2018 | IBGE | 权威/一手 | Wayback 20190202225110 | **2019-01-11**（Última Atualização 11/01/2019） | **数据覆盖 2018 年、发布于 2019-01**（两者分列）；12 月 0.15%、全年 **3.75%** |
| iab_webshoppers38_page | IAB Brasil（Ebit\|Nielsen） | 行业 | Wayback 20190717031031 | null | 公告页：2018 上半年+物流章节；不含损失数字；整份报告留 05 |
| abin_retrospectiva_2018 | **ABIN（gov.br 官方事件记录）** | **权威/一手** | **live 200（直连）** | **2024-12-23 / 更新 2026-10-26**（页面官方 meta） | **罢工开始日 2018-05-21**（凌晨，Dutra 高速/RJ）；**时长 10 天**（原文 duration_days_reported=10）；回顾性质 |

原始 URL、存档时间戳与 403 现象逐份记录于收据/acquisition_index；页脚/正文日期自本地快照恢复（source_metadata_extracted.json，`extracted_at` 与采集时刻分开）。**收据文件未改动**（原始 hash 保持）。

## 2. 访问不成与待证/排除（不硬抄调研）

UOL/Reuters "R$407.2 mi 电商损失"（2018-06-04）：live 403（Cloudflare）、Wayback amp/非 amp 无存档、CDX 空数组、DDG bot 挑战 → **unverified_excluded**，数字不写入已证事实卡，单列待证卡 `ds04_fact_uol_407_unverified`。四份存档快照内 407.2 字样扫描为零。

## 3. 事件时间线（开始日+时长有官方来源；结束日待证）

1. **2018-05-21**：罢工开始——凌晨起于 Dutra 高速（RJ），货运史上最大规模动员（ABIN 官方回顾；**duration_days_reported=10**，原文 "com duração de 10 dias"）；
2. **2018-05 下旬**：冲击服务业（IBGE 定性，与 ABIN 开始日一致）；
3. **2018-05**：环比 -3.8%（官方归因罢工）；
4. **2018-06**：环比 +6.6% 回升；
5. **2018 全年**：IPCA 3.75%（宏观背景）。

**结束日待证**：时长 10 天为来源报告值，**不据其推算唯一结束日**；首批来源未给出精确结束日（IBGE 仅显示 6 月回升；UOL 报道访问不成）→ `contested_boundaries_note` 明示。

## 4. 专题语料构成（8 篇，实际计数）

**5 张已证事实卡**（开始日 2018-05-21 / PACS 5月 -3.8% / PACS 6月 +6.6% / IPCA 2018 全年 3.75% / Webshoppers 38 范围）**+ 1 张 unverified_excluded 待证卡**（407.2 数字）**+ 1 时间线 + 1 方法卡（事件边界与因果约束）= 8 篇**。全部为自写中文摘要+已核验事实，直接原文引文 0 条（上限 25 词/篇）。

## 5. 元数据口径（published_at / event_period / retrieved_at / version_hash 分列）

- `published_at`：IBGE 三篇自快照 dateline 恢复（**2018-07-13 / 2018-08-14 / 2019-01-11**，原文无时区不编 offset，原始文本单列 `raw_dateline`）；ABIN 取页面官方 meta（2024-12-23）；IAB null。
- `event_period`：2018-05 下旬 / 2018-05 / 2018-06 / 2018 全年 / 1S2018。
- `retrieved_at`：**retrieved_at=2026-12-02T20:08:13 至 20:08:19+08:00（逐份以原始 receipt.retrieved_at 与 data/external/br_truck_strike_2018/acquisition_index.json 为准，本行区间由当前收据实际计算）**，不重打时间戳伪装新采。
- `version_hash`：卡内容 SHA256。语料含元数据更新（时间线/方法卡/事实卡头）→ **corpus md 新版本 hash 见 manifest**；本地 FTS 已随新语料重建并复验 3 问；**RAG 旧索引对应更新前语料版本，标记待刷新**（见 §6），不默认已刷新。

## 6. 知识库双轨与可用性（区分时点）

- **本地 SQLite FTS5**（`local_kb.sqlite`，CJK 二元分词 OR+BM25，确定性无新依赖）：随新语料重建，**3 问 top1 精准命中**（-3.8% 卡 / +6.6% 卡 / 待证数字卡）→ **当前实际可用检索面**。
- **RAGFlow**（专题库 `ds04_br_truck_strike_2018`，dataset `34b4f25a…`，未删库）：
  - 库本体与索引存在：8 docs / **9 chunks**（独立审批已核验）；
  - **采集时点 2026-12-02T20:08:31**：3 问各 3 hits 成功（证据按原时刻保留于 ragflow_index.json，不称当前已独立复现）；
  - **审批时点（DS-04-review-1）**：查询侧 3 问不可独立复现（code 102，上游 siliconflow embedding EOF×3）；
  - **本次元数据收尾只读重测（20:43:44，单次尝试）**：`ragflow_recheck.json` = **retrieval_ok**（9 chunks，3/3 问 ok）；
  - 因语料版本更新而 RAG 内容仍为旧版本：**标记待刷新**；上游不可用时保留现有索引（不删除），不默认已刷新。
- 检索问题 3 个实测：Q1 -3.8% / Q2 +6.6% / Q3 407.2 待证说明卡——两引擎 top1 均正确。

## 7. 许可（分来源，如实记录）

| 来源 | 许可声明 | 说明 |
|---|---|---|
| ABIN（gov.br） | **CC BY-ND 3.0**（页脚："Todo o conteúdo deste site está publicado sob a licença Creative Commons Atribuição-SemDerivações 3.0 Não Adaptada"） | 官方链接 https://creativecommons.org/licenses/by-nd/3.0/deed.pt_BR ；BY 署名 + **ND 禁止演绎**：再分发须原样、不得修改原表达；**自写中文摘要为独立概括表达，非原表达翻译/复制**；全文/翻译再分发受限 |
| IBGE ×3 / IAB | 页面未见许可声明 → **unknown** | 未知仍未知，不作推断 |

不写"兼容全部用途"等许可保证；具体用途需分别核验，本项不构成任何用途授权。

## 8. 复现命令

```powershell
.\.venv\Scripts\python.exe scripts\data_collection\04_truck_strike.py                 # 采集+构建+RAGFlow+验证
.\.venv\Scripts\python.exe scripts\data_collection\04_truck_strike.py --validate-only # 不联网重建+本地检索验证
.\.venv\Scripts\python.exe scripts\data_collection\04_truck_strike.py --ragflow-recheck # RAGFlow 只读重测一次
```

元数据收尾轮：validate-only **2026-12-02T20:45:47+08:00**、ragflow-recheck **20:43:44+08:00**；各时刻角色：retrieved_at=最终采集轮（收据 min 20:08:13 / max 20:08:19，逐份见 receipt 与 acquisition_index）、recheck_at=20:43:44、validate 生成时刻=20:45:47，互不混用。环境：Python 3.12.2 / requests 2.32.5 / sqlite3 FTS5；复用 01 经审批验证的脱敏/异常/hash 函数。

## 9. 关联边界

关联级别 **A（日期/地区/事件）**：不伪造 Olist order_id 级关联；不把全国罢工当任何具体订单延迟原因；行业估计损失≠Olist 损失；本项不生成因果结论/假 SQL。方法卡 `ds04_event_scope` 将上述约束（含 ABIN 时长/许可）写入知识库本体。

## 10. 局限

1. 4 份存档来源与线上最新页面可能有差异（存档时间戳已记录）；ABIN live 直连。
2. R$407.2 mi 待证（unverified_excluded）；结束日待证（开始日 2018-05-21、时长 10 天已由 ABIN 官方来源锁定）。
3. IBGE/ABIN 日期均无时区信息，仅日期+本地时刻，不编 offset。
4. RAG 索引内容对应更新前语料版本 → 待刷新；上游恢复前保留现有索引。
5. Webshoppers 38 完整报告归第 05 项。
6. 统计口径为行业整体服务业/通胀，非电商专项，更非 Olist 平台数字。

## 11. 审批

- 执行代理：ds-pro/pro worker（本会话）。DS-04-review-1 **pass**；本版为 F1–F6 增量收尾（仅元数据/说明/统计，未改 9 快照/5 收据原件与已核验事实正文），交原独立审查者增量核对。
- 状态：`ready_for_review`，不进入第 05 项。
