# 数据源条目 03 — Olist 官方帮助中心文档（首批：物流/订单/商品/服务）

> 状态：`ready_for_review`（待独立审批，不自行标 approved）。核验日期：**2026-12-02（Asia/Shanghai）**。
> 所有数字为 scripts/data_collection/03_help_center.py 实测结果；证据路径均真实存在。

## 1. 来源与获取

| 项 | 结果 |
|---|---|
| 官方入口 | https://ajuda.olist.com/（Central de Ajuda，平台元标记 **Helpjuice**，`lang=pt_BR`） |
| 首批文章 | **7 篇实际可访问文章**（HTTP 200 + 真实标题/主体识别通过）：物流 4、订单 1、商品 1、服务 1 |
| 入口/栏目页 | `/`（首页）与 `/acompanhe-sua-entrega`（栏目）各存快照+收据，**仅作证据、不计入文章** |
| 抓取方式 | 官方页面 HTTP GET（每篇最多 3 次重试/3s 退避）；无登录、无凭据、无 CAPTCHA 绕过 |
| 识别校验 | 每篇过 `is_real_article` 检查：200 + 非 "Helpjuice – 404" 页 + 非首页路径 + 有标题/主体 h1 |

### 文章清单（原葡语标题保留，日期取自文章页面内容）

| slug（快照/卡文件名） | 原葡语标题 | 更新日期（Atualizado em） | 域 |
|---|---|---|---|
| pedidos-status-significado-como-alterar | Situações dos pedidos (status): o que significam e como alterar | 2026-11-18 | orders |
| pedido-atrasado-o-que-fazer | O que fazer se o pedido estiver atrasado | 2025-11-30 | logistics |
| como-acompanhar-envios | Como posso acompanhar meus envios | 2025-12-11 | logistics |
| entrega-nao-realizada-transportadora | O que acontece se a entrega não for realizada com sucesso pela transportadora? | 2026-11-10 | logistics |
| problemas-atualizacao-pacote | Problemas com a atualização do seu pacote | 2026-03-30 | logistics |
| cadastro-descricao-produtos | Cadastro de descrição nos produtos | 2026-06-12 | products |
| canais-de-atendimento | Canais de atendimento | 2026-07-27 | service |

主题覆盖：物流 4（延迟/追踪/投递失败/状态更新异常）、订单 1（状态语义与变更）、商品 1（描述维护）、服务 1（客服渠道）——**四类每类≥1，共 7 篇，属首批范围，不声称全站完成**。

### URL 变体证据（R1 修正后，如实记录）

- **调研原文候选 URL 即含尾横线**（research txt 帮助中心段落）：本次采集使用该候选 URL 成功获取配送失败文章（200，Atualizado 2026-11-10，本次实测可达，不作跨时间保证）。
- **无尾横线变体与旧 `/kb/articles/envios/…` 路径实测 404**（标题 "Helpjuice – 404"）。其来源为 **como-acompanhar-envios 文章正文的相关推荐链接**，非栏目页所列（栏目页快照中含 'pela-transportadora' 的链接仅 1 条且为尾横线形式）。本次收据体系只存 9 个 200 页面，**未存 404 变体收据**；404 现象出自采集前探测与独立审批实测（DS-03-review-1），不在收据体系内。
- 页面无 canonical/og 标签；最终 URL 以重定向后地址为准，收据中 `final_url` 已脱敏（无查询参数）。

## 2. 交付物与哈希

| 位置 | 内容 |
|---|---|
| data/external/olist_help_center/snapshots/ | 9 份快照：7 文章 + 首页 + 栏目页（原始 HTML，仅本地核查，不上传不公开） |
| data/external/olist_help_center/receipts/ | 9 份收据：脱敏 final_url（查询值不落盘）、HTTP 状态、字节、SHA256、retrieved_at、HTTP Date 头（与采集时刻分列）、标题/h1/语言/日期证据/h2 结构/Helpjuice question_id |
| data/external/olist_help_center/validation_report.json | 各篇状态、真实文章检查、主题覆盖、版本/日期证据、许可状态、文件清单（不含报告自身 hash）、局限 |
| knowledge/staging/business/olist_help_center/cards/ | 7 张知识卡 + index.json（Business_KB 底稿） |

样例（pedido-atrasado）：快照 73,158 B、sha256 `ab638916b9c3c090…`（全值见收据/报告）、updated_at 2025-11-30、published_at null。

## 3. 复现命令

```powershell
.\.venv\Scripts\python.exe scripts\data_collection\03_help_center.py                 # 联网采集+建卡
.\.venv\Scripts\python.exe scripts\data_collection\03_help_center.py --validate-only # 不联网；自快照/收据重建并核对快照hash
```

已执行 validate-only 复跑（最近一次 2026-12-02T19:11:49+08:00，DS-03-review-1 R1–R3 修正后）：`snapshot_hash_verified_all=true`，7/7 真实文章状态不变，卡与 index 由收据确定性重建（retrieved_at 取自收据，不重打时间戳）；本次重建仅 2 张卡（como-acompanhar-envios / entrega-nao-realizada-transportadora）按正文修正，9 快照/9 收据/其余 5 卡逐字节未变；获取时刻见各收据 retrieved_at 与 acquisition_index.json（首次采集 18:59:16–18:59:26），与校验时刻分开。

## 4. 日期与版本口径

- **published_at**：页面无 "Criado em/Cadastrado em" 标记 → 7 篇全部 **null**（如实，不沿用调研或其他来源日期冒充）。
- **updated_at**：取自文章页面内容 "Atualizado em DD/MM/YYYY"（官方内容日期），7/7 篇有值（见 §1 表）。
- **版本**：以内容 SHA256 + 采集时刻（retrieved_at）表达；HTTP 响应 Date 头单独记录，不与内容日期混用。
- 日期均为**现代文档的更新日期**（2025-11 至 2026-11），与 2016–2018 年历史订单不同期。

## 5. 知识卡（Business_KB 底稿）

每卡字段：source_url、publisher（Olist — Central de Ajuda 官方）、language、retrieved_at、published_at/updated_at、content_hash、business_domain、method_summary（执行代理依快照自撰概括，标注依据）、business_steps、原 9 表字段关联（orders.order_status / order_estimated_delivery_date / order_delivered_customer_date / order_delivered_carrier_date / products.product_description_lenght 等，Doris 表名仅为设计目标引用）、applicability、usage_conditions。

**使用条件（每卡明示）**：页面未声明明确内容许可；公开可读≠可再分发或全文入库；卡为**自撰短摘要+链接**，直接原文引文 **0 条**（上限 25 词/篇，机制 `verbatim_quote_max_words=25` 在卡内声明）；不声称已获任意 RAG 全文使用授权；快照仅本地核查不上传。

## 6. 适用性与关联边界

- **适用性**：现代 Olist 产品帮助文档（面向商家的 ERP/物流/电商产品线），仅作**业务处理方法参考**；不认定为 2018 年 Olist Store 内部制度；文档当前日期、官方处理方法与历史订单证据三者分开。
- **关联等级**：业务流程/规则/方法级（B 级），不伪造 order_id 级直接关联，不声称文档能证明某具体订单的延迟/失败原因。

## 7. 局限

1. 首批 7 篇，非全站采集；入口页另含大量其他主题文章未采集（后续批次另行执行）。
2. 无尾横线变体与旧 `/kb/articles/` 路径 404 的平台侧成因不可考，仅记录现象与来源（como-acompanhar-envios 正文相关推荐；本次未存 404 收据）。
3. 页面主体为 JS 渲染门户 + 服务端输出文章内容并存；标题/日期提取基于服务端 HTML 实测，若官方改版需重跑脚本。
4. published_at 缺失使"创建 vs 更新"不可分，版本仅以内容 hash+采集时刻表达。
5. 7 张卡的方法摘要为执行代理概括（已标注依据与日期），复审者可对照本地快照核查；未做全文翻译/主题模型。
6. 复用 01/02 经审批验证的脱敏/异常处理函数；本轮未发现收据泄漏（扫描 0 命中）、清单无自引用。

## 8. 审批

- 执行代理：ds-pro/pro worker（本会话，第 01/02 项原执行会话）。
- DS-03-review-1 判 fail（R1 URL 归属/R2 日期统计/R3 两卡流程超出正文），本版为按退修项修正后的重新提交：仅改 2 张卡、报告 limitations、文档与 catalog 说明；9 快照/9 收据/5 张不受影响卡未动。
- 状态：`ready_for_review`，等待独立复审；不进入第 04 项。
