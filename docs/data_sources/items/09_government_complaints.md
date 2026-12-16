# 数据源条目 09 — 巴西政府投诉公开数据（Consumidor.gov.br 历史数据；活跃 2017=完整版）

> 状态：`ready_for_review`（完整性收尾：活跃 2017 切换为官方完整版候选并通过 CDX 摘要对字；待增量复审）。
> 核验日期：**2026-12-03（Asia/Shanghai）**。所有数字为 scripts/data_collection/09_government_complaints.py 实测结果。

## 1. 来源与获取

官方 dados.mj.gov.br CKAN 数据集 `reclamacoes-do-consumidor-gov-br`（live SSL reset/HTTP 502 未绕过）；经 **web.archive.org 官方文件原件存档**获取。

**活跃 2017 输入（完整性收尾新增）**：
- 文件 `files/consumidor_2017_active.csv`：**246,706,792 B**；Wayback capture **20240628163235**（请求 ts=服务 capture ts，分列收据；CDX 同 digest `RTFU7E5UDBN5PT4BMITVHUBKOA6ABFUZ` 于 20220626020952 / 20240628163235 / 20250404085107 三次 capture——官方文件稳定）。
- **本地 sha1-base32 == CDX 摘要逐字匹配 ✓**（独立于下载通道的完整性证据）。
- 实测：编码 cp1252/latin-1；**38 列**（表头与旧版一致，未预设）；**524,499 行全部完整宽度、零残行、文件干净收尾**；`Data Abertura` **2017-01-01..2017-12-31 全 12 月连续**（月分布 30,038..53,036）、**0 无效日期**。

**2018H2（未变）**：`files/consumidor_2018_h2.csv` 162,073,756 B / 348,544 行 / 2018-07-01..2018-12-31 完整；**原始 hash 未变**。

**旧 2017 截断前缀 → excluded/forensic**：`files/consumidor_2017_full.csv`（2019 存档 10,756,451 B，22,788 完整行+1 截断残段=官方存档本身截断）**原件/收据/fail 历史未覆写**，在报告 excluded_forensic 与历史更正区保留披露；**不构成完整期间基准，不作为任何聚合分母**。

数据字典 PDF v2 与 4 个官方页快照不变。

## 2. 活跃派生层（分母=完整有效投诉记录；数字自实际文件计算）

aggregates.json（已按活跃输入重算；原始行数/无效/排除数量保留）：

| 输入 | 期间 | 完整记录 | 无效日期 | 残行 | Respondida |
|---|---|---:|---:|---:|---|
| consumidor_2017_active | 2017 全年 | **524,499** | 0 | 0 | S=479,723 / N=44,776 |
| consumidor_2018_h2 | 2018-H2 | 348,544 | 0 | 0 | S=313,375 / N=35,169 |

2017 Top segmento：电信 230,369 / 银行金融卡 110,970 / 消费者注册库 70,043（Top12 全量在 aggregates）。多维度（UF/Área/Grupo Problema/Problema Top12/Avaliação/Sexo）同步重算。

## 3. 匿名化与许可（边界不变）

38 列无投诉正文/姓名/CPF/电话/邮箱列；`Nome Fantasia`/`Cidade` 列不复制（non_copy_columns）；不声称重识别零风险；许可=官方页快照 "Creative Commons Atribuição" 提及（deed unknown 如实标注）；原始下载受控本地核查不上传。

## 4. 复现命令

```powershell
.\.venv\Scripts\python.exe scripts\data_collection\09_government_complaints.py --activate-candidate # 完整性收尾（候选已先行下载校验）
.\.venv\Scripts\python.exe scripts\data_collection\09_government_complaints.py --validate-only       # 离线重建（hash 对收据校验）
```

## 5. 局限

1. 活跃 2017 经 Wayback 官方存档原件（capture ts/请求 ts 分列；CDX 摘要对字）；live 未绕过。
2. 旧截断前缀不构成完整期间基准（excluded/forensic）；历史更正区保留其披露。
3. 许可 deed unknown；平台口径≠全市场投诉量；无正文→不建逐案案例；聚合≠真实工单。
4. 与 Olist 九表无共同 order_id，不关联。

## 7. 审批

- 执行代理：ds-pro/pro worker（本会话）。DS-09-review-2 后完整性收尾→新活跃版本；交同一独立审查者（session-4c69c48c…）增量复审（JSON+MD 同步、保留历史）；不自批。
