# DS-09 独立审查记录 — 巴西政府投诉公开数据（Consumidor.gov.br 历史数据；活跃 2017=官方完整版）

> **当前判定：`pass`（通过）** — DS-09-review-3 完整性收尾复审，2026-12-03（Asia/Shanghai），与同名 JSON 判定同步。
> **一句话**：活跃 2017 已切换为官方完整版存档（246,706,792 B，sha1-base32 `RTFU7E5U…` 与 CDX 摘要逐字对字）；独立解析 **524,499 完整记录、全 12 月连续（30,038..53,036）、零残行、干净收尾、0 无效日期**，全部聚合独立重算一致；旧截断原件/收据/fail 历史逐字节未覆写并明确降级 excluded/forensic（不作分母）；全部产物叙述一致、无旧断言残留；隐私/许可边界不变。
> **审查者**：同一独立 native pro 子代理会话（收据 `runtime/09_pro_review_dispatch.json`：hub job `hub-11-mx6c4l5v`，session `session-4c69c48c-6fe2-4b15-acc1-7cb9ad0daae5`，tier `pro`，provider `yijing`，model `glm-5.3-flash`）。未参与采集/加工；只写本记录；未开始第 10 项。

## DS-09-review-3（完整性收尾增量复审，(a)–(g) 全项核验）

| # | 核验项 | 结果 |
|---|---|---|
| **a** | 活跃 CSV 对字 | ✅ `files/consumidor_2017_active.csv` 246,706,792 B、sha256=`6e7ab6d8…`（收据/清单一致）、**sha1-base32=`RTFU7E5UDBN5PT4BMITVHUBKOA6ABFUZ` == CDX 摘要逐字匹配**（即 review-1 审查者亲自经 CDX API 取回的 2022/2024 capture 摘要；2025-04 第三次 capture 同摘要，官方文件稳定）；candidate≡active（sha256 相同）；脚本激活流程含 assert 对字拒绝机制 |
| **b** | 完整性 | ✅ 524,499 行**全部宽度 38、零残行**；干净收尾；cp1252/latin-1；38 列；`Data Abertura` **2017-01-01..2017-12-31，全 12 月连续**（01:34,775 / 02:30,038 / 03:42,012 / 04:39,157 / 05:53,036 / 06:44,379 / 07:46,789 / 08:49,068 / 09:45,531 / 10:47,933 / 11:46,739 / 12:45,042，合计=524,499），月幅 30,038..53,036，0 无效 |
| **c** | 聚合抽项 | ✅ Respondida **S=479,723/N=44,776**；Top segmento **电信 230,369/银行金融卡 110,970/注册库 70,043**；area/motivo/UF/avaliação/sexo/problema Top12/nota/全部 null_counts 与 `aggregates.json` 逐项一致；2017_profile 卡数字与独立解析一致；分母=完整记录声明明确 |
| **d** | 旧件未覆写 | ✅ 对 review-1 fingerprints 重算：旧 `consumidor_2017_full.csv=b181478a…`、旧收据=`8c3ba82c…`、4 快照、PDF 全部逐字节未覆写；`excluded_forensic` 于 aggregates 与 report 落盘（22,789 含残行披露、不作分母） |
| **e** | 叙述一致 | ✅ items md 全文改写为活跃叙述，旧"两月/全年未建/utf-8"当前断言无残留（历史披露保留于 excluded/forensic 与历史更正区）；catalog DS-09 更新（active 524,499、2017-01-01..2017-12-31、integrity_upgrade 叙述、无 utf-8 残留）；manifest 8 文件 hash 映射与实测一致 |
| **f** | 2018H2 未变 | ✅ `241f7a1b…` / 162,073,756 B 未变；348,544 与全部数值未变 |
| **g** | 隐私/许可 | ✅ 38 列同结构、`pii_like=[]`、`Nome Fantasia/Cidade` 不复制；聚合/卡片键均为类别值/UF 级，无企业名/城市泄漏；许可证据未变（deed unknown 如实）；不声称零风险/LGPD 授权 |

### 本轮非阻断备注
- **N-a**：active 收据 `http_status=null`（激活=候选校验后复制，非 HTTP 抓取路径；完整性由 CDX 对字补足；候选下载原始 HTTP 记录未单列，未来可补记）。
- **N-b**：items 章节编号跳号（## 5→## 7），格式瑕疵。
- **N-c**：F4（review-1 顺带项）继续挂账——匿名化策略卡仍提及本批不存在列（RazaoSocialRNC/CEP），下次触及产物时更正；脚本 docstring "2017 全年 CSV" 对活跃文件已属正确表述。
- **N-d**：review-2 E1 勘误已随 items 改写消除（关闭）。
- **N-e**：review-1 N1（完整快照）/N2（ts 分列）已由本轮落实（关闭）。2017 全年基准**现已建立**。

### 结论
**通过**。通过引用本轮实测 hash：`consumidor_2017_active.csv=6e7ab6d8…`（sha1-base32 `RTFU7E5U…`）、`consumidor_2018_h2.csv=241f7a1b…`、`aggregates.json=85f39b5e…`；文件再变更则本结论不自动沿用。状态流转由 root 按门禁处理。

---

## 历史区（旧判定完整保留）

### DS-09-review-2 — `pass`（通过），第 2 轮增量复审，2026-12-03

> review-1 三项 must_fix 全部落地并独立核验一致；当时活跃输入仍为旧 2017 截断前缀。通过引用 aggregates=474f4a5b…/两 CSV=b181478a…/241f7a1b…。
- **F1** ✅ 收据范围更正台账：`receipts_period_corrections`（`period_receipt_original="2017 全年（官方）"` 原值保留 + 两月范围更正 + 引用注记 + `filename_semantics_note` 'full' 语义作废）；收据原件未改写（hash 未变）。
- **F2** ✅ 编码：脚本严格解码判定；`aggregates.json`/validation_report/items 全部更正为 cp1252/latin-1。
- **F3** ✅ 尾行披露：csv_2017_tail=22,788 完整+1 残行（27 字符）、csv_2018_tail=348,544 干净；与独立值一致；分母声明清晰。
- **挂账**：E1 勘误（items 末句"已在收据与清单注记"不准确——已随 review-3 items 改写消除）；F4 顺带项（继续挂账，见上 N-c）；N1/N2 备注（已由 review-3 落实关闭）。
- **未变核实**：16 文件 hash 与 review-1 一致；aggregates 数值未变（10,302→10,799B 仅为披露字段）。

### DS-09-review-1 — `fail`（退回修正），第 1 轮初审，2026-12-03

> 当时判定：数据真实性与关键统计独立复核全部成立；范围标注一致性/编码标注/截断披露不合格，必须更正后重审。

- **F1（高）**：收据 period="2017 全年（官方）"、文件名含 "full"，与实测 2017-01..02 两月矛盾。
- **F2（中）**：`encoding_detected="utf-8"` 与 item "UTF-8 可读" 不实（实为 cp1252/latin-1；脚本 `decode('utf-8','ignore')` 恒真缺陷；实际以 latin-1 读取故统计正确）。
- **F3（高）**：2017 文件末尾记录级截断未披露——末行 27 字符残段 "Secretaria de Estado da Jus"，实为 22,788 完整 + 1 残行。
- **F4（低，顺带）**：匿名化策略卡陈旧列名（RazaoSocialRNC/CEP）；脚本 docstring "2017 全年 CSV"。
- **当时通过面**：两 CSV SHA1-base32 与 Wayback CDX 官方摘要逐字节匹配（2017 截断前缀=`HWL3A4…`→2019-02-23 捕获；2018H2=`MPQZRR…`）；live 被拒独立复现（HTTPS 连接重置、HTTP→502）；2017 逐月仅 01=15,232/02=7,556；2018H2 六个月连续 348,544 干净收尾；全部聚合独立重算一致；PII/许可/关联声明核验通过。
- **处置**：F1/F2/F3 由 review-2 关闭；旧截断原件于 review-3 转 excluded/forensic（原件/收据未覆写）；N1（后续完整快照）/N2（ts 分列）由 review-3 落实关闭；F4 继续挂账。
