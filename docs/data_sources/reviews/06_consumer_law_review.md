# DS-06 独立审批记录

## 当前状态：DS-06-review-4 = **pass（终局放行）**

- **最终判定**：pass（2026-12-02T23:24:30+0800 时区 +08:00；机器可读版 [06_consumer_law_review.json](06_consumer_law_review.json) 顶层 `DS-06-review-4 / verdict=pass / blocking_findings=[]`，与历史四轮一并保留于 `review_history`）。producer 已进入第 07 项。
- **审查者（实际身份，四轮同一会话）**：原生 hub 派发独立 pro 子代理（job `hub-8-mx6846tb`；session `session-6cf02404-3c45-4718-8d37-569229b976b2`；tier=pro / provider=yijing / model=glm-5.3-flash，身份以亲自读取的 [../runtime/06_pro_review_dispatch.json](../runtime/06_pro_review_dispatch.json) 为准；flash 通道 quota_exhausted 后经用户授权的独立 pro 替代通道）。未参与第 06 项采集/加工，与执行会话不同。原审查时间：review-1 = 2026-12-02T22:48:51+08:00（本文件历史区，原样保留）。
- **规模与索引（终态）**：条款卡 **14 张**（CDC 10 + Decreto 4，≥8 达标）、**21 主题**四面逐键一致（manifest/topics_index/validation_report/catalog）；CDC **130** 个条文 key = 主体 art.1º–119 + 字母后缀新增条文 42-A、54-A..54-G、104-A..104-C（Lei 14.181/2021 插入）；**Decreto 9 条**（art.1º–9º 本体；art.8º 引用块内外来 "Art. 10." 不计）。
- **条号历史适用（终态，全部经独立宽容扫描逐卡核验）**：
  - **part（分元素）**：art.6º——caput+incisos I–X 至 2018 已有效（III 为 Lei 12.741/2012 措辞）；**XI–XIII 为 Lei 14.181/2021 新增，不倒灌 2018**；
  - **yes（≤2018 修订）**：art.33（parágrafo único 为 Lei 11.800/2008 Incluído）、art.39（修订至 Lei 13.425/2017）；
  - **yes（无修订标记，现行文=原文）**：art.18/19/20/30/44/48/49（Lei 14.181/2021 未触及 art.48/49）；decreto art.1º/2º/3º/4º（2013 原文，2018 已有效）。
- **获取记录闭环**：收据 `live_attempt` 两 norm 均 HTTP 200（CDC 达成功阈值；Decreto 200/16,589B 仅因脚本 20k 阈值 guard 记失败、正文完整），全产物获取叙事按收据如实生成；解析正文统一使用 Wayback 官方页快照（2025-01 捕获：`20250109152615`/`20250118083434`）作为版本边界；catalog DS-06 全条目 SSL/502 语境审计干净（9 处命中 = 1 处 sha256 串内 HEX-INERT + 8 处均带"历史观测，非本轮实测"标注，0 裸断言）。
- **非阻断残留（N1–N5，供后续顺手处理，不构成放行条件）**：N1 CDC 130 组成说明漏 42-A；N2 decreto_art1 卡 zh 残留引用块表述；N3 "收据附校正说明字段"未持久化；N4 cosmetic（markers[].law 尾逗号；art.39"客服骚扰"映射与"pressure/骚扰"释义残留，即 review-1 F7）；N5 脚本 docstring 旧叙事。
- **效力**：本通过仅在 JSON fingerprints 锁定的 hash 范围内有效；任何被审文件变化后原结论不得自动沿用。审查期间零网络请求、零 producer 脚本运行；审批者未代改任何产物。

## 审查链一览

| 轮次 | 判定 | 时间（+08:00） | 内容 |
|---|---|---|---|
| DS-06-review-1 | **fail** | 2026-12-02T22:48:51 | 5 项阻断 F1–F5（条文错挂/有效性方法失效/释义错挂/获取叙事矛盾/条数错误）——全文见下方历史区 |
| DS-06-review-2 | **fail** | 2026-12-02T23:10:30 | M1–M5 主体成立（F1/F2/F3本体/F5 闭合），残留 RF1（SSL/502 旧断言存活于 14 卡 source_via、report limitations/norms.retrieved_via、catalog unreachable/planalto_note）+ RF2（catalog coverage.topics 未同步 21 键新映射）；另记录 N1–N5 |
| DS-06-review-3 | **fail** | 2026-12-02T23:14:30 | RF1/RF2 五处清单+topics 全部闭合，但断言面全量抽查补获 RF3（catalog provider 字段"live SSL/502 如实记录"裸断言）+ N6（format"条款卡×12"过时计数） |
| DS-06-review-4 | **pass** | 2026-12-02T23:24:30 | provider/format 两字段逐字核验闭合、SSL/502 语境审计干净（items 仅行尾 LF→CRLF 零语义变化，R1 如实记录）、无回归 → 放行 |

---

# 历史区：DS-06-review-1 fail 全文（原样保留）

## DS-06 独立审批记录（第 1 轮）

- 条目：DS-06 巴西消费者保护法规条款知识库（CDC Lei 8.078/1990 + Decreto 7.962/2013）
- 判定：**fail（退回修正）**，5 项真实阻断
- 审查者：原生 hub 派发独立 pro 子代理（job `hub-8-mx6846tb`；session `session-6cf02404-3c45-4718-8d37-569229b976b2`；tier=pro / provider=yijing / model=glm-5.3-flash，身份以亲自读取的 [../runtime/06_pro_review_dispatch.json](../runtime/06_pro_review_dispatch.json) 为准；flash 通道 quota_exhausted 后经用户授权的独立 pro 替代通道）。未参与第 06 项采集/加工，与执行会话不同。
- 审查日期：2026-12-02T22:48:51+08:00；政策：[review_policy.md](../review_policy.md)
- 机器可读版：[06_consumer_law_review.json](06_consumer_law_review.json)（本文件为其人读摘要，以 JSON 为准）

## 一、核验成立的部分（通过面）

1. **来源本体真实**：两份快照 HTML 内嵌唯一 Wayback 捕获时间戳与声称一致（`20250109152615` / `20250118083434`），无 "nearest version" 重定向横幅；内容为 Planalto 官方页完整结构。
2. **题名/公布/施行条款逐字核实**：`LEI Nº 8.078, DE 11 DE SETEMBRO DE 1990`、`DOU de 12.9.1990`、art.118 "…cento e oitenta dias…"；`DECRETO Nº 7.962, DE 15 DE MARÇO DE 2013`、`DOU de 15.3.2013 - Edição extra`、art.9º "…sessenta dias após a data de sua publicação"、Brasília 签署区（DILMA ROUSSEFF）。
3. **derived 生效日算术正确且标注 derived**：1991-03-11、2013-05-14；公布日/施行规则/采集时刻/hash 分列；valid_to=null 带不永久声明。
4. **文件台账**：validation_report 清单 20 文件 bytes+SHA256 独立复算 20/20 相符（CDC 快照 173,334B/`180ceb74…`；Decreto 快照 18,624B/`53bfb7cc…` 等）。
5. **规模与索引一致**：12 卡（≥8）、19 主题在 manifest / topics_index / validation_report / catalog 四面一致。
6. **6 张卡经实证成立**：art.19/20/30/44/48/49 原文定位正确、零修订标记声称经宽容正则扫描为真、2018 yes 成立；并证实 Lei 14.181/2021 未改 art.48/49（2021 修订落点为 art.4º/5º/6º/51 与新增 54-A..G、104-A..C）。

## 二、阻断项（必须退回修正）

### F1（阻断）cdc_art18 卡条文错挂
卡的 `article_text_head`（"Nas ações de que trata esta lei, não haverá adiantamento de custas…"，328 字符）实为 CDC art.116 修改指令内引用的 **Lei 7.347/1985 art.18**，不是 CDC art.18（真实条文 "Os fornecedores…vícios de qualidade ou quantidade…§ 1º trinta dias…I/II/III" 在快照中存在且完整）。根因：切分器按条号后写覆盖，取到第二次出现的 "Art. 18."（引用块）。

### F2（阻断）有效性判定方法失效 + 2021 内容倒灌 2018
"所选 12 条均无任何修订标记" 为假：art.6 含 4 处标记（1×Redação **12.741/2012** + 3×Incluído **14.181/2021**，后者上下文为新增 incisos XI/XII/XIII）、art.33 含 Incluído **11.800/2008**（parágrafo único）、art.39 含 8.884/1994、9.008/1995、9.870/1999、**13.425/2017** 等 6+ 处——其中 art.33/39 卡的 `article_text_head` 自身文本里就可见标记却计 0。根因：标记正则只匹配长日期格式（"DE 11 DE JUNHO DE 1994"），漏检 Planalto 实际短格式（"de 11.6.1994"/"de 2012"），且未触发其自称的 unverified 回退。art.6 的 2021 新增 incisos 被 "现行整合文=1991 原文；2018 yes" 整卡覆盖，构成 **2018 之后新增倒灌 2018**；art.33/39 标记年份 ≤2018，最终 yes 实体成立但依据字段为假。

### F3（阻断）decreto_art1 / decreto_art3 释义与主题错挂
- art.1º 实为**适用范围条款**（regulamenta CDC para comércio eletrônico，三类 aspectos）；卡的主题/中文释义（"网站须清晰明确披露商品描述/价格/条款——核心义务"）描述的是 **art.2º**（快照实测 "devem disponibilizar…as seguintes informações…"）。
- art.3º 实为 **compras coletivas（团购）特别披露条款**；卡的主题/释义（"提供电子客服渠道处理咨询/投诉"）描述的是 **art.4º**（快照实测 "Para garantir o atendimento facilitado…"）。
- 两卡 `article_text_head` 引用正确，但条号↔义务映射失真，并同步进 items/topics_index/manifest/validation_report/catalog。

### F4（阻断）获取叙事与收据矛盾
acquisition_index / validation_report / catalog / items 及 12 卡 `source_via` 声称 "Planalto live 不可达（HTTPS SSL/10054、HTTP 80 502）——如实记录"；但同轮收据（2026-12-02T22:26:12/24，与 index 一致）实测 `live_attempt` **两 norm 均 http_status=200**（CDC 200 且 >20k 按脚本自身阈值即成功；Decreto 200/16,589B 仅因 20k 阈值记为失败 "http_200_len_16589"）。脚本只对 HTTPS URL 各试 1 次，**"HTTP 80 502" 无任何本轮运行证据**；UNREACHABLE 是脚本硬编码常量而非运行记录。来源获取叙事被一手证据推翻。

### F5（阻断）"Decreto 10 条" 统计错误
Decreto 7.962/2013 实为 **9 条**（art.9º 为末条施行条款，后接签署区）。第 10 个 key 来自 art.8º 内对 **Decreto 5.903/2006** 的引用修订块（"Art. 10. …（点线占位）… Parágrafo único…"），非本 Decreto 条文。错误统计在 items/manifest/validation_report/catalog 同步存在。

## 三、备注（非阻断）

- **F6** 切分器覆盖缺陷波及非选中条：key 54（被 54-A..F 覆盖）、104（被 104-A..C 覆盖）、15/17/21/42 重复出现；CDC 119 条计数因 key 恰为 1º..119 完整而碰巧正确。
- **F7** cdc_art39 释义 "含 pressure/骚扰" 无 art.39 原文依据（"assediar ou pressionar" 属 art.54-C IV，2021）；主题 "客服骚扰→art39" 同样无据。
- **F8** 快照含 70 处 2021 法标记，证明确为 ≥2021 整合版，与 "2025-01 捕获" 声称自洽（边界注记如实）。
- **F9** 仓库无以 DS-06 命名的独立目录；catalog evidence_paths 全部实测存在，非缺件。
- **F10** 审批环境重取两 Wayback URL 均 502、Planalto live ConnectionError——字节级来源复核未完成，来源判定依据内嵌捕获时间戳 + 无重定向横幅 + 官方内容结构三重内部证据（已如实记录）。

## 四、修复要求（M1–M5，命名但不代改）

| # | 位置 | 修复 |
|---|---|---|
| M1 | 06_consumer_law.py | 切分锚定首现真实条文（跳过修改指令/引用块、识别 54-A/104-A 后缀）；标记正则宽容化（大小写不敏感+短日期格式）；unverified 回退落实到字段 |
| M2 | 12 卡 + cards_2018_applicability | art.18 换回真实条文；art.6/33/39 补真实标记与 last_amendment；art.6 分元素表述 2018 适用（XI–XIII 自 2021 起生效，不得作为 2018 规则） |
| M3 | decreto_art1/art3 + 四面索引 | 主题/释义改挂 art.2º/art.4º（或另立卡），art.1º=适用范围、art.3º=compras coletivas |
| M4 | UNREACHABLE 叙事 + source_via | 按收据 live_attempt 如实生成；HTTP 80 502 若保留须显式标注为历史观测非本轮实测 |
| M5 | "Decreto 10 条" | 改 9 条（引用块不计），四面同步 |

## 五、边界与效力

- 未运行 producer 脚本（避免再生产物）；未逐字节重取快照（审批环境 502/ConnectionError）；未审 DS-01–05；不启动 07。
- 本结论仅适用于 JSON fingerprints 锁定的 hash 范围（快照/提取文本/收据/卡/manifest/topics_index/validation_report/acquisition_index/items/脚本/catalog 逐文件 bytes+SHA256 已入档）；任何被审文件变化后原结论不得自动沿用，须针对影响范围重审。
- 修正重审通过前，root 不得开始第 07 项。

—— 独立审批者（native pro，hub-8-mx6846tb）

---

# 历史摘要：DS-06-review-2 / review-3 fail（详情以 JSON `review_history` 为准）

## DS-06-review-2（fail，2026-12-02T23:10:30+08:00）——M1–M5 主体成立，两处残留
- **成立面**：F1 闭合（cdc_art18 卡换回真实条文 "Os fornecedores…vícios de qualidade ou quantidade…"，3,005 字符）；F2 闭合（14 卡 markers 与审者独立宽容扫描逐项相等：art.6=4[2012,2021×3]+part 分元素判定+elements_added_after_2018=3、art.33=1[2008]、art.39=6[1994×3,1995,1999,2017]）；F3 本体闭合（decreto 四卡语义正确：art.1º=适用范围、art.2º=披露本体、art.3º=团购、art.4º=客服）；F5 闭合（Decreto 9 条四面一致）；CDC 130=119 本体+11 后缀条文；未变层 6 文件 hash 相同；inventory 20/20。
- **残留阻断**：RF1——14 卡 source_via、validation_report.limitations[0]/norms[].retrieved_via×2、catalog unreachable/planalto_note 仍为 SSL/502 旧硬断言（与新增 narrative 同文件自相矛盾）；RF2——catalog coverage.topics 仍为旧 19 主题映射（"客服/投诉"→decreto_art3 等），四面不一致。
- **非阻断 N1–N5 首次记录**：N1 组成漏 42-A；N2 decreto_art1 zh 引用块残留；N3 校正字段未持久化；N4 cosmetic（law 尾逗号、F7 骚扰释义）；N5 脚本 docstring。

## DS-06-review-3（fail，2026-12-02T23:14:30+08:00）——RF1/RF2 闭合，断言面抽查补获 RF3
- **闭合确认**：RF2 ✓（catalog topics=21 键四面逐键相等）；RF1 五处清单 ✓（14 卡 source_via、report limitations[0]/norms.retrieved_via×2、catalog unreachable 键删除、planalto_live_blocked 改新叙事）；无回归（CDC 130/Decreto 9/14 卡/inventory 20/20）。
- **残留阻断 RF3（唯一）**：catalog DS-06 `provider` 字段仍为"Planalto（…）；经 Internet Archive 官方页快照获取（live SSL/502 如实记录）"——无历史观测标注的裸断言，与收据 live_attempt=200 矛盾（上轮 grep 面未覆盖 provider 字段，本轮断言面全量上下文抽查补获：9 处命中中 8 处合规、仅此 1 处违规）。
- **非阻断 N6 首次记录**：catalog format 字段"条款卡×12"过时计数（实际 14）。
- **修复要求**：M-R4（provider 新叙事，必做）/ M-R5（format ×14，可一并）——已于本轮（review-4）核验闭合。
