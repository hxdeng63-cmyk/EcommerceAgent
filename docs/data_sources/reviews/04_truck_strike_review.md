# DS-04 独立真实性审批记录 — 2018 巴西卡车司机罢工专题知识库

> 本文件当前为 **DS-04-review-3（终局登记）**；完整历史：review-2 见下节，review-1 见附录 A，并逐字节保留于 [04_truck_strike_review.json](04_truck_strike_review.json)（`review_history[0]`=review-1 原对象、`review_history[1]`=review-2，嵌套已去重）。

## 结论（review-3）：PASS — 终局

- **审查者**：原生 hub 派发的独立 pro 子代理，job `hub-6-mx63braf` / session `session-6db8ed26-27c8-4e34-aa8b-49253f197568`（tier=pro / provider=yijing / model=glm-5.3-flash，身份以[原生收据](../runtime/04_pro_review_dispatch.json)为准）——review-1/2/3 同一独立审查会话，非采集者/root/producer。审查日期：**2026-12-02T21:26:30+08:00**。
- **范围**：仅 review-2 M1–M4 最小清单闭环登记；不重做其他检查，零联网、未重跑 FTS/检索、未重测 RAG、不启动第 05 项。

### M1–M4 闭环核验

| # | 修复 | 结果 |
|---|---|---|
| M1 | items §5 retrieved_at | ✅ 改为直接引用原收据时刻：**2026-12-02T20:08:13 至 20:08:19+08:00**（逐份以 receipt.retrieved_at 与 acquisition_index.json 为准，区间由当前收据实际计算）= review-2 已独立证明的收据实测值；items 全文 20:07 字样消除 |
| M2 | catalog DS-04 format | ✅ "语料 md×8"（=corpus 8 篇，引用 review-2 已证值） |
| M3 | catalog fields.timeline | ✅ "5 条目"（=timeline.json 实际 5 条） |
| M4 | Dutra 拼写 | ✅ "Dutura" 消除，strike_start="…Dutra 高速/RJ" |

### 变化与未变指纹

- **变化文件恰 2 个**：items [04_truck_strike.md](../items/04_truck_strike.md) 8835B/`167524e8…`；[catalog.json](../catalog.json) 39198B/`4a6f0db6…`。
- **未变 19/19**：5 快照、5 收据、ragflow_index.json、ragflow_recheck.json、manifest、facts、timeline、retrieval_validation、local_kb.sqlite、source_metadata_extracted、validation_report、脚本——bytes+SHA256 对照 review-2 指纹逐一复算相同；corpus 8/8 sha=manifest 复确认。
- **DS-04 条目规范化锁**：canonical sha256 = `1bb8079ceb6d0250fb6b0e4a814ca91c304b25620b172bc9c524f0b522031681`（json.dumps sort_keys/separators 配方，同 DS-02 先例）；共享 catalog 后续追加其他条目不影响本锁。

### 残留与放行

- 唯一登记备查（非错误）：catalog `fields.knowledge_card` 字段清单中 "published_at(null)" 外观注记——卡片本体与 manifest 均已正确带值，非统计/来源声明失真，不要求处理。
- **剩余真实阻断项：无。root 可派发第 05–10 项顺序执行。** 本通过仅在 review_history[0]+[1]+本轮锁定 hash 范围内有效；文件变化后原结论不得自动沿用。

---

## 结论（review-2，历史）：PASS — F1–F6 增量复核（DS-04-review-2，2026-12-02T21:04:30+08:00）

- **审查者**：同上（job `hub-6-mx63braf` / session `session-6db8ed26-27c8-4e34-aa8b-49253f197568`，原生收据为准）。
- **核心证明**（全文见 JSON `review_history[1]`）：5 快照+5 收据+ragflow_index.json 与 review-1 指纹逐一相同；IBGE 三日期自本地快照独立确认并回填（13/07/2018 09h00/12h12、14/08/2018 09h00/11h34、11/01/2019 15:12:58，无时区编造、raw_dateline 单列、各时刻分列）；ABIN `duration_days_reported=10` 入档且精确结束日仍 null/待证；CC BY-ND 3.0 分来源许可台账+无合规保证；语料 8=5已证+1待证+timeline+scope 五方一致；重建本地 FTS 3 问独立检索 top1 3/3 正确（-9.5725/-2.7829/-8.1165）；RAGFlow 三时点区分真实（旧索引证据保留 / recheck 20:43:44 单次只读复测 retrieval_ok / review-1 EOF 为历史时点），新语料未刷新 RAG 明确标待刷新，当前可检索最新版由本地 FTS 支撑。
- **当时剩余 M1–M4**（本轮 review-3 已闭环，见上）：items §5 时刻区间、catalog md×7、catalog timeline 4条目、Dutura 拼写。

---

## 附录 A：DS-04-review-1 原记录（逐字保留，判定 pass）

### 结论（review-1）：PASS（DS-04-review-1，首次审批）

- **审查者**：原生 hub 派发的独立 pro 子代理 — job `hub-6-mx63braf`，session `session-6db8ed26-27c8-4e34-aa8b-49253f197568`，tier=pro / provider=yijing / model=glm-5.3-flash；身份以原生派发收据为准。审查日期：**2026-12-02T20:24:13+08:00**。未参与本项采集/加工/检索/退修。
- 结构化记录同目录 04_truck_strike_review.json（现为 review_history[0]）。

#### 独立重算结果（review-1）

| 检查 | 方法 | 结果 |
|---|---|---|
| 5 快照 bytes+SHA256 | hashlib 独立重算 vs manifest | 5/5 一致（maio 63972B/80429323…、junho 66596B/05acf8b1…、ipca 112330B/b5a49d38…、iab 107694B/c3ecb55d…、abin 264339B/797740b5…） |
| 8 篇语料 SHA256 | 同上 vs manifest | 8/8 一致 |
| 收据 vs manifest | 字段级比对 | 5/5 一致 |
| 快照正文关键数字 | 独立正则解析 | 全部命中 |
| 407.2 扫描 | regex `407[.,]2` 于 4 份存档快照 | 0/4 命中 |
| 本地 SQLite FTS5 库 | 只读独立重写 3 问 bigram-OR 查询 | 3/3 top1 与 retrieval_validation.json 一致（BM25 逐位相同） |
| RAGFlow 只读核查 | GET datasets/documents | dataset id/8 docs COMPLETED/9 chunks 与记录一致；3 问检索在审批时点失败（F2） |

#### 官方来源独立打开（review-1，≥2 个不同来源）

1. **ABIN（gov.br，live 200）**：题名/发布更新日期（23/12/2024/26/10/2026）/开始日 2018-05-21/Dutra/RJ/时长 10 天逐项确认；页脚 CC BY-ND 3.0。
2. **IBGE maio（Wayback 20190915055101，200）**：题名/dateline 13/07/2018/-3,8%+罢工归因逐项确认。
3. 快照另核对 junho（sobe 6,6%/queda de 5,0%/dateline 14/08/2018）、ipca（0,15%/3,75%/dateline 11/01/2019）、iab（题名/1S2018/无 407.2）。

#### 事实与边界核验（review-1）

407.2 按 unverified_excluded 未入事实卡；全国口径≠电商≠Olist 逐卡分列；时间线 5 条逐条有源；转引 vs 一手区分如实；8 篇自写摘要 verbatim_quotes=[]；关联级别 A 无 order_id 伪造；无凭据泄露。

#### review-1 F1–F6（review-2 已闭环）与边界、放行原文

F1–F6 清单及处置见 JSON；边界：未检采集脚本重跑/UOL 复测/原站逐字节比对/第 05 项/DS-01–03/全站审计。review-1 verdict=pass，结论仅在 hash 指纹不变范围内有效。
