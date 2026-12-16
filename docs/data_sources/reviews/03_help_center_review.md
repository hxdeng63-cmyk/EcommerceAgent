# 数据源审批记录 — 第 03 项：Olist 官方帮助中心文档（首批）

- 条目编号：`DS-03`　｜　当前审批记录编号：`DS-03-review-2`（历史 DS-03-review-1 全文保留于附录 A）
- 独立审查 agent：原生 hub 派发的独立 pro 子代理（job `hub-5-mx61co3f`；session `session-1521a1f7-f45f-4a2f-8dd8-a864c8430e24`；tier pro / provider yijing / model glm-5.3-flash / status done，收据 `runtime/03_pro_review_dispatch.json`；全局模型绑定未改动）
- 审查角色：独立真实性复审者；用户明确授权的 dsh-flash 不可用（quota 503）替代通道；未参与第 03 项采集、加工、网上检索或 R1–R3 退修（采集/退修会话 `session-82c25d25-4600-4dba-af08-0bef6fad90ec`，与本次审批会话分离）
- 审查日期：2026-12-02T19:36:25+08:00（Asia/Shanghai）
- 审查依据：`docs/data_sources/review_policy.md`
- **判定：PASS（最终通过）**

> 复审结论：R1–R3 修正经独立增量复核全部属实（见 §2）；9 快照/9 收据/5 张未涉及卡/index/acquisition_index 共 25 个文件 bytes+SHA256 与首次独立审批指纹逐一相同，数据本体通过结论仅在 hash 不变范围内引用 DS-03-review-1 的独立直连实测。本次审批**零联网请求**、未重抓 7 篇、未运行任何会重写原件的脚本模式。剩余真实阻断项：无。root 可放行第 04 项。

---

## 1. 复审性质与边界（增量，不联网）

- 范围：仅验证 DS-03-review-1 退修项（R1–R3）修正的真实性与未涉及产物的未变性；含 DS-01/DS-02 保护性重算与 checklist 变化原因核对。不审第 04 项、不重抓官方文章、不扩大为全站/全软件审计。
- 方法：32 个对照文件逐一重算 bytes+SHA256 并与 review-1 fingerprints 比对；独立解析 9 份快照检索 pela-transportadora 链接（href+全文两种口径）；7 篇快照独立重算 Atualizado em/Criado em；两篇退修卡对应快照去标签提取可见文本、抽取关键葡语短语与上下文（HTML 实体解码后复查 J&T），亲自逐句对照两卡；四处正式说明（items/catalog/脚本模板/卡片）交叉核对；DS-01 13 保护文件与 DS-02 12 锁定文件按 02 审批记录最终轮清单重算；DS-01/DS-02 catalog 条目按 DS-02-review-2 声明配方复算 canonical sha256。
- 未做：联网复核、执行采集脚本/--validate-only（任何模式都会重写提交产物）、导入执行代理函数。
- 核验脚本：`C:\Users\ADMINI~1\AppData\Local\Temp\dsh-review-03-pro2`（verify_review2*.py / verify_canonical.py + 输出文件），未改动任何被审文件。

## 2. 修正项独立复核

**R1 — URL 变体来源归属 + 证据指针（resolved）**

- 独立检索：栏目页快照含 'pela-transportadora' 的 href 仅 1 条且为尾横线形式；全部 9 快照中无尾横线变体字符串仅 1 处（como-acompanhar-envios.html 正文相关推荐，旧 `/kb/articles/envios/…` 路径）；调研原文 `docs/research/olist_data_sources_research_2026-12-02.txt` 第 153 行候选 URL 实测含尾横线。
- 9 份收据全部 HTTP 200、无 404 收据；items §1 / catalog note / 脚本 url_note / 卡 url_note 四处现均如实声明『来源为 como-acompanhar-envios 正文相关推荐、非栏目页所列；未存 404 收据』。
- 『收据留证/证据见 receipt』指针在 items/catalog/报告/脚本/7 卡中 0 残留（按 review-1 可接受选项删除，未补 404 收据）；items/脚本/卡片明示『本次实测可达…不作跨时间保证』，catalog/报告用『本次实测 200』时点限定——未把单次获取说成永久唯一稳定保证。

**R2 — 日期覆盖统计（resolved）**

- 7 篇快照正文独立重算：Atualizado em **7/7**（与报告 articles[].updated_at 逐篇一致，区间 2025-11-30→2026-11-18）；Criado em/Cadastrado em **0/7** → published_at=null 7/7 成立。
- 报告 limitations 现为『7/7 篇有值』且脚本由 `{n_upd}/{len(real_articles)}` 实际计数生成（无硬编码 6/7）；items §4 与 catalog DS-03 version 同为 7/7，三方一致。
- 获取时刻（收据 retrieved_at 18:59:16–18:59:26，acquisition_index.json 未变）与校验时刻（generated_at 19:11:49）分列，未冒充新采。

**R3 — 两卡超出正文支持范围（resolved）**

- como-acompanhar-envios（可见文本 585 词）：Tracking×2、Etiquetas×1、Em preparação/Coletado/Recebido no CD/Enviado/Em rota de entrega/Entregue、histórico×2、previsão de entrega×1 全部实存；lista de envios=0、lista de entregas=0、filtrar=0。卡与脚本模板现只讲『进入追踪页→Etiquetas 输入追踪码→读状态表与状态历史→侧栏看预计送达』，逐句有正文支撑；『按订单/状态筛选发货单』已消失且正文确无此表述。
- entrega-nao-realizada-transportadora（可见文本 696 词，实体解码）：失败原因（recusa/endereço incorreto/ausência）、『1 tentativa…/Até 3 tentativas…comprador ausente』、改址『passa por análise…exceto para J&T e Anjun』（HTML 实体 `J&amp;T`×2 解码核实）、网点自提『retirada em agência (Correios ou transportadora)…até 10 dias』全部实存；reenviar/reenvio/reentrega/devolver/reagendar=0（相关表述仅『evitar devoluções desnecessárias』一处，非商家动作步骤）。卡不再声称商家『安排退回或再投递』官方步骤；脚本模板与卡一致。

## 3. 指纹与保护核对

- 与 review-1 指纹比对：**25/32 未变**（9 快照+9 收据+5 张未涉及卡+index.json+acquisition_index.json，逐文件 bytes+SHA256 相同）；变化恰为 7 个且全部属 R1–R3 修正/流程记录范围（见同名 JSON fingerprints.changed_vs_review1）。
- 两卡新指纹：como-acompanhar-envios.card.json 2595B `eb23fd02…1895fa`；entrega-nao-realizada-transportadora.card.json 3402B `48d49916…718a6`（全值见 JSON）。
- 报告 files_inventory **26/26** 与磁盘一致、无孤儿；卡/收据/快照三方 **7/7** 一致。
- checklist.md（3176B→3369B）变化原因核对：他人（root）按流程记录两次 flash quota 失败、用户授权切换独立 dsh-pro 复审、DS-03 行改『待独立复审』——属流程状态记录，非数据改动，审批者不回改。
- DS-01 保护文件 **13/13**、DS-02 锁定文件 **12/12** 未变；DS-01/DS-02 catalog 条目规范化 sha256（`4a5448f3…`/`a1a88d24…`）与 DS-02-review-2 记录一致——**条目未实质变**；catalog 27581B→27986B 变化为 DS-03 条目内修正，属共享 catalog 预期路径，按政策不触发已审条目重审。
- 重写前审批记录指纹（历史保全基准）：03_help_center_review.json 70939B `26139d79…56437`；03_help_center_review.md 24224B `6ea5c15a…4f85`。

## 4. 非阻断备注

- N1–N7 继承自 DS-03-review-1（如脚本 h2s[:8] 截断等），不阻断本次通过，未强制扩展修正。
- **N8**：catalog DS-03 provenance_notes 写『validate-only 最近 18:59:53+08:00』，与报告 generated_at=19:11:49 及 items §3 不一致（catalog mtime 19:13:09 晚于报告重生时刻，『最近』值未同步）。时间元数据滞后，不影响数据本体与统计真实性；建议下次触碰 catalog 时同步。
- **N9**：catalog 顶层 note『本文件当前仅登记第 01 条』与 revision_note 未随 DS-02/DS-03 条目累积更新（review-1 时点即存在）。登记元数据外观问题，由 catalog 所有者统一处理。

## 5. 审查者与通道标识（flash 故障替代）

- 通道：native pro 子代理（原生 hub 派发；tier pro / provider yijing / model glm-5.3-flash；用户授权替代，全局绑定未改）。
- 会话/job：session `session-1521a1f7-f45f-4a2f-8dd8-a864c8430e24`；job `hub-5-mx61co3f`（status=done，2026-12-02T11:21:34Z–11:37:41Z；派发/结果收据 `runtime/03_pro_review_dispatch.json`）。主 root 仅做派发/门禁/跟进，未代替执行本审批。
- 失败上下文（`runtime/03_flash_channel_failure.json`）：hub-3-mx60oa2h / session-febdc4ca…（review-1 落盘后 quota 503）；hub-4-mx61383p / session-4be5a8a9…（0 次工具调用，未执行）。本 pass 记录为独立 pro 复审产物，非 flash 残留、非采集方自审。
- **metadata_erratum**（更正依据/时刻详见同名 JSON 同名字段）：初版把本轮审批误叙为『root lead 审批会话／无 hub job id／root 会话直接执行』（DSH_SESSION_ID 推断错误）；经读取原生派发/结果收据 `runtime/03_pro_review_dispatch.json` 核对 actual SID/job/tier/model 后，更正为原生派发独立 pro 子代理（job `hub-5-mx61co3f`）。仅更正身份元数据，核验结果/时间/hash/pass 判定与审核历史均未变。

## 6. 放行门禁

本项最终 verdict=pass（DS-03-review-2），剩余真实阻断项：无；**root 可放行第 04 项**。审查者只写入本文件与同名 JSON；旧 fail 全文见附录 A，未删除未改写。

---

## 附录 A：DS-03-review-1 完整记录（fail，原文保留，未改动）

以下为重写前 `03_help_center_review.md` 全文（24224B / sha256 6ea5c15add5cb62c053741dd5e1556b56e973c3d57f0d235fb122b1457034f85）：

# 数据源审批记录 — 第 03 项：Olist 官方帮助中心文档（首批）

- 条目编号：`DS-03`　｜　审批记录编号：`DS-03-review-1`
- 独立审查 agent：dsh-flash / native flash (session-febdc4ca-7f1c-4d7e-95f2-bc278fbfd11f)
- 审查角色：独立真实性审批 subagent；未参与第 03 项的采集、加工或网上检索（采集/检索/退修归 dsh-pro，root 协调与放行）
- 审查日期：2026-12-02T19:08:05+08:00（Asia/Shanghai）
- 审查依据：`docs/data_sources/review_policy.md`
- **判定：FAIL（退回修正）**

> 退回修正：数据本体（7 篇官方文章的来源、标题、正文、日期、字节/SHA256、主题覆盖、卡片字段与使用条件）经独立重算与官方直连复核均属实；但交付件中存在 3 处与事实不符的表述/统计/卡片流程（见 blocking_findings R1–R3），需 dsh-pro 修正后重送审。修正仅涉文案与 1 处统计，无需重新采集。

> 门禁：本项未通过，**root 不应放行第 04 项**；第 03 项仍为待独立审批状态。审查者未改动任何被审文件，仅新建本记录与同名 JSON。

---

## 1. 审查范围与方法

- 范围：仅第 03 项 Olist 官方帮助中心首批资料：9 份快照、9 份收据、validation_report.json、acquisition_index.json、7 张知识卡 + index.json、catalog DS-03 条目、items/03_help_center.md 的真实性与可复核性；含 DS-01/DS-02 产物未被改动的保护性核对。不审第 04 项、不做全站采集验收、不做完整安全审计。
- 方法：独立重算：对 26 个清单文件与 7 个附加文件逐个重算 bytes + SHA256（标准库 hashlib，1MB 分块）；独立解析 HTML（正则 + 去标签可见文本）核对 title/h1/正文长度/404 标记/语言/Helpjuice question_id/'Atualizado em' 与 'Criado em' 存在性；独立联网复核：对每个文档 URL 发起 1 次官方 GET（无爬取、无全站枚举），比对 HTTP 状态、最终 URL、title/h1/question_id/日期，并计算与本地快照可见文本的 Jaccard 相似度；卡片与收据/磁盘三方字段交叉；葡语 5/8-gram 重合检测判断是否复制原文；凭据模式扫描；DS-01/DS-02 锁定与保护文件重算比对。未执行采集脚本（任何模式都会重写提交产物，审批者不就地执行）。核验脚本全部写在系统临时目录，未改动任何被审文件。
- 未执行的检查：scripts/data_collection/03_help_center.py（任何模式）；未导入执行代理的任何函数
- 核验脚本位置：`C:\Users\ADMINI~1\AppData\Local\Temp\dsh-review-03（verify_a.py / verify_b.py / verify_c.py / verify_d.py / verify_e.py / verify_variants.py / verify_verbatim.py / live_check.py / live_variants.py / verify_fingerprints.py + live_check.json）`

## 2. 实际执行的检查与结果

| 检查项 | 结果 | 关键证据 |
|---|---|---|
| `policy_and_scope_read` | pass（已读 docs/data_sources/review_policy.md、items/03_help_center.md、validation_report.json、catalog.json DS-03、全部收据/卡片/index） | 已读 review_policy.md、items/03_help_center.md、validation_report.json、catalog DS-03、9 份收据、7 张卡、index.json、acquisition_index.json |
| `file_inventory_bytes_sha256_recompute` | pass（files_inventory 26/26 条目 bytes+SHA256 与磁盘完全一致；磁盘快照9+收据9+卡片7=25 个文件全部在清单内，无缺漏、无孤儿文件；index.json 为清单第 26 项） | files_inventory 26/26 条目 bytes+SHA256 与磁盘一致；磁盘 25 个交付文件（9 快照+9 收据+7 卡）全部在清单内，无缺漏/孤儿 |
| `article_snapshot_content_realness` | pass（7/7：<title>/h1 与报告 title_pt/h1 逐字一致；可见正文 475–1373 词；无 'Helpjuice – 404'、无 '404'、无 'não encontrada'；lang=pt_BR；HELPJUICE_QUESTION_ID 与报告 7/7 一致；均为真实文章页而非主页/错误页） | 7/7 为真实文章页：title/h1 与报告逐字一致；正文 475–1373 词；无 404/错误页标记；lang=pt_BR；question_id 一致 |
| `article_dates_evidence` | pass（7/7 正文含 'Atualizado em DD/MM/YYYY' 且与报告 updated_at 一致，区间 2025-11-30 → 2026-11-18；7/7 无 'Criado em/Cadastrado em'，published_at=null 成立；HTTP Date 头在收据中单列，未充当发布日期） | 7/7 含『Atualizado em』且与 updated_at 一致（2025-11-30→2026-11-18）；7/7 无『Criado em』→published_at=null 成立；HTTP Date 单列未当发布日期 |
| `entry_and_section_pages_not_counted_as_articles` | pass（entry-home：title='Central de Ajuda'、h1='Como podemos ajudar?'；section 页为栏目卡片列表；二者仅作证据，报告 entry_section_pages 独立列出，文章计数口径为 7） | 入口页 h1=『Como podemos ajudar?』；栏目页为卡片列表；二者仅作证据，文章计数=7 口径正确 |
| `live_official_source_confirmation` | pass（对 7 个文档 URL 各 1 次官方 GET：全部 HTTP 200，最终 URL 与收据 requested_url 一致，线上 title/h1/question_id/'Atualizado em' 与报告及本地快照一致，与快照可见文本 Jaccard=1.0；覆盖物流/订单/商品/服务四主题各 ≥1） | 7 篇各 1 次官方 GET，全部 200；线上 title/h1/question_id/日期与报告+快照一致；可见文本 Jaccard=1.0；四主题各 ≥1 |
| `topic_coverage_recompute` | pass（由卡片 business_domain 重算 = logistics 4 / orders 1 / products 1 / service 1，与报告 topic_coverage、catalog verified_scale.topic_coverage 三方一致；四主题每类 ≥1） | 由卡片 business_domain 重算 logistics 4 / orders 1 / products 1 / service 1，与报告、catalog 三方一致 |
| `card_vs_receipt_vs_disk_crosscheck` | pass（7/7 卡：content_hash、content_bytes、source_url、title_pt、updated_at、retrieved_at、http_response_date_header、published_at=null 全部与收据及磁盘快照三方一致，必需字段无缺） | 7/7 卡 hash/bytes/url/title/updated_at/retrieved_at/http_date/published_at 与收据及磁盘三方一致，必需字段无缺 |
| `card_summary_vs_article_body` | partial（7 张卡 method_summary 与正文主题逐条核对一致；2 张卡的方法/流程要素超出正文支持范围 → R3） | 7 张卡摘要与正文主题一致；其中 2 张卡的流程要素超出正文支持范围 → R3 |
| `card_not_a_copy_of_source` | pass（卡片自由文本与正文葡语 5-gram/8-gram 重合数 = 0（7/7）；verbatim_quotes_included=[] 且 verbatim_quote_max_words=25） | 卡片自由文本与正文葡语 5/8-gram 重合=0；verbatim_quotes_included=[]，上限 25 词 |
| `usage_conditions_and_license_honesty` | pass（页面未声明内容许可（页脚仅有序号/隐私政策链接）；报告 license_status、catalog license、每卡 usage_conditions 三处一致声明'公开可读≠可再分发或全文入库'、'不声称任何 RAG 全文使用授权'、'直接引文 0 条'、'快照仅本地核查不上传'；未把公开可读当作授权） | 页面未声明许可；三处一致声明『公开可读≠再分发/全文入库』『不声称 RAG 全文授权』『引文 0 条』『快照不上传』 |
| `modern_product_not_2018_store_rules` | pass（每卡 applicability 明示'现代 Olist 产品帮助文档…不认定为 2018 年 Olist Store 内部制度'；catalog/报告同义；未虚构 order_id 级关联，related_source_tables_note 明示'不声称文档能证明具体订单原因'、Doris 表名仅为设计目标引用） | 每卡标注现代产品方法参考、明确不认定为 2018 Olist Store 制度；无 order_id 级伪造 |
| `no_fabricated_order_linkage` | pass（卡内 related_source_tables 均为 orders.*/products.* 字段级流程关联（B 级），无具体订单号、无订单延迟/失败原因断言） | related_source_tables 均为 B 级流程关联，无具体订单号与订单原因断言 |
| `missing_fields_and_doris_design_status` | pass（published_at 缺失一律 null 并说明；缺失目标 Doris 表按设计状态标注，未把设计稿当已建数仓结果） | 缺失字段=null 并说明；Doris 表名仅标为设计目标引用 |
| `script_and_report_key_statistics_recomputable` | partial（关键统计 7 篇 / 4-1-1-1 覆盖 / 26 文件 hash / 7-7 日期 / 0 引文 均可复算且一致；报告 limitations 的日期覆盖统计 6/7 与实测 7/7 不符 → R2） | 关键统计均可复算一致；但报告 limitations 的日期覆盖『6/7』与实测 7/7 不符 → R2 |
| `url_variant_claim_provenance` | fail（'栏目页列出无尾横线变体' 的前提不成立，且'收据留证/证据见 receipt'指针无效 → R1；无尾横线变体 404 本身经独立实测为真） | 『栏目页列出无尾横线变体』前提不成立，『收据留证/证据见 receipt』指针无效 → R1（404 现象本身实测为真） |
| `DS01_DS02_protection` | pass（DS-02 记录的 12 个锁定文件与 DS-01 的 13 个保护文件 bytes+SHA256 全部未变；01/02 审批记录文件哈希与 DS-02 记录一致；共享 catalog 仅新增 DS-03 条目与补记，未改 DS-01/DS-02 数值） | DS-01 保护文件 13/13、DS-02 锁定文件 12/12 未变；01/02 审批记录哈希与 DS-02 记录一致；catalog 仅新增 DS-03 |
| `credential_leak` | pass（收据/卡片/index/报告对 api_key/authorization/bearer/password/token/cookie/credential 等模式 0 命中；快照内的 cookie/password 字样来自公开页自带 cookie 提示与表单样板，非凭据） | 收据/卡片/index/报告 0 命中；快照内 cookie/password 字样为公开页 cookie 提示与表单样板，非凭据 |
| `reviewer_writes_only` | pass（仅新建 docs/data_sources/reviews/03_help_center_review.md 与 .json；未改采集原件、脚本、catalog、checklist、HANDOFF；核验脚本写系统临时目录） | 仅新建两份审批记录；未改采集原件、脚本、catalog、checklist、HANDOFF |

## 3. 逐篇独立复核结果（本地快照 + 官方直连）

| slug | 主题 | 快照字节 | 快照 SHA256（复算） | 收据/报告/catalog 一致 | 线上状态 | 线上 title/h1 一致 | question_id | updated_at（正文『Atualizado em』） | published_at |
|---|---|---|---|---|---|---|---|---|---|
| `cadastro-descricao-produtos` | products | 76,402 | `2c568051215fc90b…` | 一致 | 200 | 一致 | 3629805 | 2026-06-12 | null |
| `canais-de-atendimento` | service | 85,004 | `4c9135906740ed30…` | 一致 | 200 | 一致 | 3605203 | 2026-07-27 | null |
| `como-acompanhar-envios` | logistics | 77,903 | `7def32e7cd5ccfe2…` | 一致 | 200 | 一致 | 3605462 | 2025-12-11 | null |
| `entrega-nao-realizada-transportadora` | logistics | 80,644 | `5fdf2958333d0bb9…` | 一致 | 200 | 一致 | 3605467 | 2026-11-10 | null |
| `pedido-atrasado-o-que-fazer` | logistics | 73,158 | `ab638916b9c3c090…` | 一致 | 200 | 一致 | 3605468 | 2025-11-30 | null |
| `pedidos-status-significado-como-alterar` | orders | 89,363 | `6063745619c8123f…` | 一致 | 200 | 一致 | 4114751 | 2026-11-18 | null |
| `problemas-atualizacao-pacote` | logistics | 77,844 | `9f8d61763f7a03f3…` | 一致 | 200 | 一致 | 3605492 | 2026-03-30 | null |

- 主题覆盖（由卡片重算）：**{'logistics': 4, 'orders': 1, 'products': 1, 'service': 1}**；与报告 `topic_coverage`、catalog `verified_scale.topic_coverage` 三方一致，四类各 ≥1。
- 文件清单重算：**26/26** 条目 bytes+SHA256 与 `validation_report.json → outputs.files_inventory` 一致。
- 日期口径：正文含『Atualizado em』者 **7/7**；`published_at` 为 null 者 **7/7**（页面确无『Criado em/Cadastrado em』标记）。
- 卡片非复制检测：葡语 5-gram/8-gram 与正文重合 = **0 / 0**（7/7 卡），直接原文引文 **0** 条。

## 4. 官方直连独立确认（不重复 pro 报告）

- 请求量：每个文档 URL 1 次 GET，共 7 篇 + 2 证据页 + 3 个 URL 变体核验 = 12 次请求；无爬取、无全站枚举
- 网络可用性：可用（审批时段官方站点可达，HTTP Date 头显示 2026-12-02 11:04Z 一致）
- 快照与线上比对：7/7 可见文本 Jaccard=1.0；线上 SHA256 另存于 fingerprints.live_fetch_fingerprints

| 核验 URL（官方） | 线上状态 | 线上标题 | 说明 |
|---|---|---|---|
| https://ajuda.olist.com/ecommerce-cadastro-de-midias-nos-produtos/ecommerce-cadastro-de-descricao-nos-produtos | 200 | Cadastro de descrição nos produtos — Central de Ajuda | products  |
| https://ajuda.olist.com/canais-de-atendimento | 200 | Canais de atendimento — Central de Ajuda | service  |
| https://ajuda.olist.com/acompanhe-sua-entrega/como-posso-acompanhar-meus-envios | 200 | Como posso acompanhar meus envios — Central de Ajuda | logistics  |
| https://ajuda.olist.com/acompanhe-sua-entrega/o-que-acontece-se-a-entrega-nao-for-realizada-com-sucesso-pela-transportadora- | 200 | O que acontece se a entrega não for realizada com sucesso pela transportadora? — Central de Ajuda | logistics  |
| https://ajuda.olist.com/acompanhe-sua-entrega/o-que-fazer-se-o-pedido-estiver-atrasado | 200 | O que fazer se o pedido estiver atrasado — Central de Ajuda | logistics  |
| https://ajuda.olist.com/pedidos/situacoes-dos-pedidos-status-o-que-significam-e-como-alterar | 200 | Situações dos pedidos (status): o que significam e como alterar — Central de Ajuda | orders  |
| https://ajuda.olist.com/pt_BR/acompanhe-sua-entrega/problemas-com-a-atualizacao-do-seu-pacote | 200 | Problemas com a atualização do seu pacote — Central de Ajuda | logistics  |
| https://ajuda.olist.com/ | 200 | Central de Ajuda | 入口证据页（不计入文章）  |
| https://ajuda.olist.com/acompanhe-sua-entrega | 200 | Acompanhe suas Entregas | 栏目证据页（不计入文章）  |
| https://ajuda.olist.com/acompanhe-sua-entrega/o-que-acontece-se-a-entrega-nao-for-realizada-com-sucesso-pela-transportadora | 404 | Helpjuice – 404 | URL 变体核验（非采集对象） 无尾横线变体实测 404（与尾横线变体 200 相对） |
| https://ajuda.olist.com/kb/articles/envios/acompanhe-sua-entrega/o-que-acontece-se-a-entrega-nao-for-realizada-com-sucesso-pela-transportadora | 404 | Helpjuice – 404 | URL 变体核验（非采集对象） 该链接是 como-acompanhar-envios 文章正文相关推荐中的旧 /kb/articles/ 路径形式，实测 404 |

## 5. 发现与修正要求

### 阻断项（必须修正后重送审）

**R1 — URL 变体来源归属错误 + 证据指针无效（出现在 items 文档、catalog DS-03、1 张卡片三处）**

- 交付件中的表述：
  - items/03_help_center.md §1『栏目页 /acompanhe-sua-entrega 内列出的无尾横线变体实测 404…两者均记录于收据/报告』
  - catalog.json DS-03 original_urls.note『栏目页无尾横线变体实测 404（收据留证）』
  - cards/entrega-nao-realizada-transportadora.card.json source_urls_tried.url_note『栏目页列出的无尾横线变体实测 404（证据见 receipt）』'
- 独立核查到的事实：
  - 栏目页快照 section-acompanhe-sua-entrega.html 中含 'pela-transportadora' 的链接只有 1 条且为尾横线形式（/acompanhe-sua-entrega/o-que-acontece-se-a-entrega-nao-for-realizada-com-sucesso-pela-transportadora-）；不存在无尾横线变体链接
  - 全部 9 份快照中，无尾横线变体字符串仅出现 1 处，位于 como-acompanhar-envios.html 正文相关推荐链接，形式为旧路径 https://ajuda.olist.com/kb/articles/envios/acompanhe-sua-entrega/o-que-acontece-se-a-entrega-nao-for-realizada-com-sucesso-pela-transportadora
  - 收据目录 9 份收据只记录 9 个 HTTP 200 页面，无 404 变体收据；validation_report.json 的 source.network_attempts 为空数组，404 现象仅以文字出现在 limitations
  - 实质结论本身成立：尾横线变体实测 200，无尾横线变体与旧 /kb/articles/ 路径形式实测均 404（标题 'Helpjuice – 404'），已由审批者独立实测确认
- 修正要求：把三处表述改为事实：调研原文候选 URL 即含尾横线（docs/research/olist_data_sources_research_2026-12-02.txt:153），尾横线变体实测可达（HTTP 200，Atualizado 10/11/2026）；无尾横线变体 404 的来源是 como-acompanhar-envios 文章正文中的旧 /kb/articles/ 相关链接，非栏目页所列；并删除『收据留证/证据见 receipt』指针，或补一份记录 404 变体的收据（状态码、最终 URL、页面标题、时间戳，查询值不落盘）。
- 影响：不影响 7 篇文章本身的真实性与可用性；影响交付件的来源叙述与证据可追溯性。

**R2 — validation_report.json 的日期覆盖统计错误（6/7，实测 7/7）**

- 交付件中的表述：
  - data/external/olist_help_center/validation_report.json → limitations[2]『updated_at 取自页面『Atualizado em』，6/7 篇有值』
- 独立核查到的事实：
  - 7 份文章快照正文均含 'Atualizado em DD/MM/YYYY'，且报告 articles[] 7 条 updated_at 全部有值（2025-11-30 / 2025-12-11 / 2026-03-30 / 2026-06-12 / 2026-07-27 / 2026-11-10 / 2026-11-18）
  - 同一交付体系内 items/03_help_center.md §4 与 catalog DS-03 version/time_range 均写 7/7，与报告 limitations 互相矛盾
- 修正要求：将 limitations 该条改为 7/7（或改为不含数量的表述），与 items 文档与 catalog 保持一致。
- 影响：属交付件内的错误统计（虽为保守方向），按审批规则不得随通过一并留存。

**R3 — 2 张知识卡的方法/流程要素超出文章正文支持范围**

- 交付件中的表述：
  - cards/como-acompanhar-envios.card.json：method_summary『…查看发货列表…』、business_steps『按订单/状态筛选发货单』
  - cards/entrega-nao-realizada-transportadora.card.json：method_summary『…商品回流/再投递安排…』、business_steps『按官方流程安排退回或再投递』
- 独立核查到的事实：
  - como-acompanhar-envios 正文讲的是追踪页与 Etiquetas 输入追踪码后的状态表（Em preparação/Coletado/Recebido no CD/Enviado/Em rota de entrega/Entregue/…）与历史记录、侧栏预计送达；无『发货列表』与『按订单/状态筛选发货单』的表述
  - entrega-nao-realizada-transportadora 正文讲投递失败原因（拒收/地址错/客户不在）、1 次或最多 3 次投递、改址需承运商分析（J&T/Anjun 例外）、网点自提（Correios/私有承运商）等；『退回/再投递』在该文仅以相关链接出现，未描述商家『安排退回或再投递』的动作
- 修正要求：按文章正文改写上述 method_summary 与 business_steps，或显式标注该要素为推断/设计性归纳（不得以官方流程口吻表述）。
- 影响：卡为 Business_KB 底稿，将以官方流程参考被后续使用；流程步骤与原文不一致会形成二次失真。

### 重送审最低要求

1. 修正 items/03_help_center.md §1、catalog.json DS-03 original_urls.note、cards/entrega-nao-realizada-transportadora.card.json 的 url_note 三处 URL 变体来源表述，并去掉无据的『收据留证』指针（或补 404 变体收据）。
2. 修正 data/external/olist_help_center/validation_report.json limitations 中日期覆盖 6/7 → 7/7，并确认与 items 文档/catalog 一致。
3. 修正 cards/como-acompanhar-envios.card.json 与 cards/entrega-nao-realizada-transportadora.card.json 的 method_summary/business_steps，使其与文章正文一致或显式标注为推断。
4. 修正后重跑 --validate-only 或等价自检并重送审；需保持本记录中的 7 篇快照 SHA256 不变（若快照变化需重新提交指纹并说明）。
5. 无需重新联网采集：7 篇文章本体已通过独立直连复核。

## 6. 备注（不阻断，建议后续完善）

- **N1 收据 h2 结构被静默截断**：脚本 03_help_center.py 使用 h2s[:8]；canais-de-atendimento 正文实有 9 个 h2（多出末位 'E-commerce'），报告/收据仅存 8 个，文件未声明截断。建议记录全部或显式标注截断。
- **N2 快照字节与线上字节不等**：线上抓取字节小于本地快照字节（HTML 含动态片段），但可见文本 Jaccard=1.0、title/h1/question_id/日期完全一致；建议在报告中说明 hash 的口径为本地快照版本标识。
- **N3 未执行采集脚本**：scripts/data_collection/03_help_center.py 任何模式（含 --validate-only）都会重写提交产物，审批者不就地执行；改为只读审阅 + 独立重算 + 官方直连复核。
- **N4 未做全站枚举与下游映射核对**：未枚举帮助中心其他文章/其他语言版本/Atom feed；未核对卡片 related_source_tables 与原 9 表字段的逐值映射（仅核对字段名与语义存在性）；未核验订单状态与文章状态枚举的完全等价性。
- **N5 快照内 cookie/password 字样非凭据**：凭据模式扫描仅在 9 份快照中命中，来源为公开页面自带的 cookie 提示与表单样板；收据/卡片/index/报告 0 命中。
- **N6 字段名沿用原表拼写**：products.product_description_lenght 保留原始拼写（源表既有），属忠实引用，建议后续统一映射说明以免误判为拼写错误。
- **N7 首批范围表述诚实**：报告 first_batch_scope_note、items §7、catalog note 均声明『首批 7 篇、非全站』，未夸大覆盖面——核验通过，无需修正。

## 7. DS-01 / DS-02 保护性核对

- `ds01_protected_files_unchanged`：13/13（bytes+SHA256 与 DS-02-review-2 记录逐一相符）
- `ds02_locked_files_unchanged`：12/12
- `ds01_review_record_sha256`：2ade88116e0a723a624579b77186e0ccc4be56baf67c229a5368b7c8cda0042d（与 DS-02-review-2 记录一致）
- `catalog_change_scope`：共享 catalog 仅新增 DS-03 条目与补记审批引用，DS-01/DS-02 数值未变；据政策不触发已审条目重审

## 8. 未检查的边界与影响

- 已检查：第 03 项交付件的来源真实性、正文真实性、字节/哈希、日期口径、主题覆盖、卡片字段与摘要依据、使用条件/许可表述、现代文档定位、DS-01/DS-02 保护
- 未检查：帮助中心全站内容与完整性；其他语言版本；下单/退款等未采集主题；与 Olist 订单数据集字段的逐值映射；RAGFlow/知识库入库；下游 SQL 与指标；安全审计与异常路径
- 影响：本次结论仅覆盖首批 7 篇与其交付件；不影响本项资料真实性结论

## 9. 证据与指纹

- 本次审批 JSON：`docs/data_sources/reviews/03_help_center_review.json`（明细：逐文件 bytes+SHA256、线上指纹、重算值、发现清单）
- 报告指纹：`data/external/olist_help_center/validation_report.json` sha256 `088e2e32b3b8cd297f2fdfa3f9c836d161813c41c48a7bc410ef1c74b44e191a`（20,092 B）
- 交付件文档指纹：`docs/data_sources/items/03_help_center.md` sha256 `0951787363c88814defe07b20c39c262c102daf81b9c1a330f91d90188ebca38`
- 采集脚本指纹：`scripts/data_collection/03_help_center.py` sha256 `0e46a17d3cb5c16805a18d2f5442c1d833ef7485bed27db5aa3b700b22672ae9`
- 共享 catalog 指纹（审批时）：`docs/data_sources/catalog.json` sha256 `775f5342a9298c8e5bf64b1ff660578966f1743620f541652ec64b799646e959`
- 快照指纹口径：快照字节与线上字节略有差异（HTML 含动态片段），但可见文本 Jaccard=1.0、title/h1/question_id/日期完全一致；快照 SHA256 作为本地可核验版本标识有效，线上 SHA256 另存于 live_fetch_fingerprints

## 10. 放行门禁

本项 verdict=fail，root 不应放行第 04 项；dsh-pro 完成 R1–R3 修正并重送审后，由独立审批复核。

- 历史记录：本项此前无独立审批记录（docs/data_sources/reviews/ 下仅有 01/02 项记录，均未被本次改动），故 review_history 仅含本次记录，无历史结论需要保留。
- 审查者只写入：docs/data_sources/reviews/03_help_center_review.md, docs/data_sources/reviews/03_help_center_review.json

